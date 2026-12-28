"""
Writes applet_lyrics.txt (a start and end for every word) for one song folder.

    python time_lyrics.py "<song folder>" [--method best] [--source line_lyrics.txt]

Methods. "Within 0.3 s" was measured on 2,805 human-timed words in 10 songs:
    best                93%   line times + letter-level aligner, unclear words interpolated
    srt+whisperx        69%   WhisperX inside each line, the rest interpolated
    whisperx+interp     63%   WhisperX transcribes, matched to the lyrics, the rest interpolated
    srt                 49%   line times + interpolation. Instant, needs no vocals.wav
    whisperx             -    WhisperX's own words. For songs with no lyrics anywhere
"""
import argparse
import difflib
import glob
import os
import shutil
import sys
import time

import numpy as np

import lyric_aligner as la
import lyric_sources as ls
from km_config import HAS_ALIGNER, HAS_WHISPERX

METHODS = ["best", "srt", "srt+whisperx", "whisperx+interp", "whisperx"]
AVAILABLE = [m for m in METHODS if m == "srt" or (HAS_ALIGNER if m == "best" else HAS_WHISPERX)]
DEFAULT_METHOD = AVAILABLE[0]
LINE_FILES = ["line_lyrics.txt", "timestamped_lyrics.txt", "lyrics.txt"]


# ---------------------------------------------------------------- helpers
def find_sources(folder):
    """-> [(name, lines)]. Lyrics already in the applet win: they may be hand corrected."""
    paths = [os.path.join(folder, "applet_lyrics.txt")]
    paths += sorted(glob.glob(os.path.join(glob.escape(folder), "*.srt")))
    paths += sorted(glob.glob(os.path.join(glob.escape(folder), "*.lrc")))
    paths += [os.path.join(folder, n) for n in LINE_FILES]
    found = []
    for p in paths:
        if os.path.exists(p):
            lines = ls.read_file(p)
            if len(lines) >= 2:
                found.append((os.path.basename(p), lines))
                if p.endswith("applet_lyrics.txt"):
                    break
    return found


def has_times(lines):
    return sum(l["start"] is not None for l in lines) > len(lines) / 2


def load_vocals(folder):
    path = os.path.join(folder, "vocals.wav")
    if not os.path.exists(path):
        return None
    audio = la.load_audio(path)
    # "Cut From Start" trims the video and accompaniment but not vocals.wav
    full, cut = (os.path.join(folder, n) for n in ("accompaniment.wav", "accompaniment_cut.wav"))
    if os.path.exists(full) and os.path.exists(cut):
        audio = audio[max(0, len(la.load_audio(full)) - len(la.load_audio(cut))):]
    return audio


def line_shift(lines, timed):
    """
    Lyrics databases time the album version; a video may have an intro, or an extra scene in
    the middle. Compares where lines were heard with where they were expected.
    -> shift in seconds per line (None = no trustworthy guide there)
    """
    n = len(lines)
    diff = np.full(n, np.nan)
    for i, (line, words) in enumerate(zip(lines, timed)):
        good = [w for w in words if w and w[2] > 0.15]
        if line["start"] is not None and words[0] and len(good) >= max(1, len(words) / 2):
            diff[i] = words[0][0] - line["start"]
    if np.isnan(diff).all():
        return [0.0 if l["start"] is not None else None for l in lines]
    heard = diff[~np.isnan(diff)]
    overall = np.median(heard)
    if np.mean(np.abs(heard - overall) < 0.7) < 0.6:
        overall = None      # no single shift fits the whole song

    out = []
    for i in range(n):
        near = diff[max(0, i - 5):i + 6]
        near = near[~np.isnan(near)]
        shift = overall
        if len(near) >= 3:
            mid = np.median(near)
            agree = np.mean(np.abs(near - mid) < 0.7)
            # Leaving the overall shift takes a clearly different, consistent neighbourhood
            if (overall is None and agree >= 0.6) or (
                    overall is not None and abs(mid - overall) > 2 and len(near) >= 7 and agree >= 0.8):
                shift = mid
        out.append(None if shift is None or lines[i]["start"] is None else float(shift))
    return out


def guide_agreement(lines, timed):
    """Share of lines that were heard where the line times say."""
    shifts = line_shift(lines, timed)
    return np.mean([s is not None and w[0] is not None and abs(w[0][0] - l["start"] - s) < 0.7
                    for l, w, s in zip(lines, timed, shifts)])


def unsung_lines(lines, timed):
    """
    Video edits often skip a verse that the lyrics still list; uploaders then squeeze those
    lines into a second or two. Returns the lines that were not heard and cannot fit.
    """
    heard = [np.mean([w[2] if w else 0 for w in row]) for row in timed]
    skip, i = set(), 0
    while i < len(lines):
        j = i
        while j < len(lines) and ls.crammed(lines[j]) and heard[j] < 0.1:
            j += 1
        if j - i >= 2:
            before = [w[1] for w in timed[i - 1] if w] if i else []
            after = [w[0] for w in timed[j] if w] if j < len(lines) else []
            if before and after and after[0] - before[-1] < 0.15 * sum(len(l["words"]) for l in lines[i:j]):
                skip.update(range(i, j))
        i = max(j, i + 1)
    return skip


def match_words(lines, heard):
    """Finds the lyric words in WhisperX's output, in order. -> times per line, None if not found"""
    flat = [w for l in lines for w in l["words"]]
    out = [None] * len(flat)
    blocks = difflib.SequenceMatcher(None, [la.normalise(w) for w in flat],
                                     [la.normalise(h[0]) for h in heard], False).get_matching_blocks()
    for m in blocks:
        for k in range(m.size):
            out[m.a + k] = heard[m.b + k][1:]
    rows, i = [], 0
    for l in lines:
        rows.append(out[i:i + len(l["words"])])
        i += len(l["words"])
    return rows


def to_rows(lines, times):
    return [[[w, t[0], t[1]] for w, t in zip(l["words"], ts)] for l, ts in zip(lines, times)]


def fill_song(lines, times, duration):
    """Interpolates over the whole song, for lyrics without usable line times."""
    flat = la.interpolate([w for l in lines for w in l["words"]], [t for ts in times for t in ts], (0.0, duration))
    it = iter(flat)
    return [[next(it) for _ in l["words"]] for l in lines]


# ---------------------------------------------------------------- methods
def method_srt(lines):
    if not has_times(lines):
        raise RuntimeError("These lyrics have no line times. Put an .srt in the folder"
                           + (", or use the 'best' method." if HAS_ALIGNER else "."))
    return to_rows(lines, [la.interpolate(l["words"], [None] * len(l["words"]), (l["start"], l["end"]))
                           if l["start"] is not None else [(None, None)] * len(l["words"]) for l in lines])


def keep_timed(folder, lines, rows):
    """Lines of applet_lyrics.txt with a time for every word stay: spreading them evenly would only be worse."""
    from find_singers import read_rows
    done = {(tuple(w[0] for w in r), r[0][1]): [tuple(w) for w in r]
            for _, r in read_rows(os.path.join(folder, "applet_lyrics.txt")) if all(None not in w for w in r)}
    kept = [done.get((tuple(l["words"]), l["start"])) for l in lines]
    if any(kept):
        print(f"✔ {sum(map(bool, kept))} of {len(lines)} lines already had a time for every word, keeping those")
    return [k or r for k, r in zip(kept, rows)]


def overlapping(lines):
    """Lines sung over the one before by someone else. They need a pass of their own."""
    out, last = set(), None
    for i, l in enumerate(lines):
        if l["start"] is None:
            continue
        if last and l.get("singer") != last.get("singer") and l["start"] < last["end"] - 0.3:
            out.add(i)
        else:
            last = l
    return out


def align_over(lines, windows, heard):
    """
    Two voices at once are hard to hear apart. Lines that were heard clearly and near their
    place get real word times, the others are interpolated.
    """
    out = []
    for l, row, (start, end) in zip(lines, la.align([l["words"] for l in lines], *heard, windows), windows):
        ok = [w for w in row if w and w[2] >= la.MIN_SCORE]
        clear = (np.mean([w[2] if w else 0 for w in row]) >= 0.3
                 and abs(ok[0][0] - start) < 0.8 and abs(ok[-1][1] - end) < 0.8)
        out.append(la.interpolate(l["words"], [w[:2] if clear and w in ok else None for w in row], (start, end)))
    return out


def method_best(sources, audio):
    heard = la.compute_emissions(audio)
    over = overlapping(sources[0][1]) if len(sources) == 1 else set()
    if not over:
        return align_song(sources, heard, len(audio) / la.SAMPLE_RATE)

    name, lines = sources[0]
    print(f"👥 {len(over)} lines overlap another singer")
    first, rows = align_song([(name, [l for i, l in enumerate(lines) if i not in over])], heard,
                             len(audio) / la.SAMPLE_RATE)
    second = [l for i, l in enumerate(lines) if i in over]
    windows = [(l["start"], l["end"]) for l in second]
    times = align_over(second, windows, heard)
    both = list(zip(first, rows)) + list(zip(second, la.add_tails(to_rows(second, times))))
    both.sort(key=lambda p: p[1][0][1])
    return [p[0] for p in both], [p[1] for p in both]


def align_song(sources, heard, duration):
    emissions, vocab, frame = heard
    ranked, done = [], {}
    for name, lines in sources:
        words = tuple(tuple(l["words"]) for l in lines)
        if words not in done:
            done[words] = la.align([l["words"] for l in lines], emissions, vocab, frame)
        timed = done[words]
        scores = [w[2] if w else 0 for row in timed for w in row]
        # Expected number of words really sung; made-up or misheard words cost a little
        ranked.append((sum(scores) - 0.1 * len(scores), np.mean(scores), name, lines, timed))
        if len(sources) > 1:
            print(f"   {name}: {len(scores)} words, match {np.mean(scores) * 100:.0f}%")
    # Same words, different line times: take the version that agrees best with what was heard
    top = max(r[0] for r in ranked)
    _, match, name, lines, timed = max((r for r in ranked if r[0] >= top - 0.02 * abs(top)),
                                       key=lambda r: guide_agreement(r[3], r[4]))
    print(f"🎯 Using {name} (match {match * 100:.0f}%)")
    if match < 0.12:
        print("⚠ Weak match. Fine for rough or shouted vocals, otherwise check that these are the right lyrics.")

    windows = [None] * len(lines)
    if has_times(lines):
        shifts = line_shift(lines, timed)
        known = [s for s in shifts if s is not None]
        if known and abs(np.median(known)) > 0.3:
            print(f"↔ Line times moved by {np.median(known):+.1f} s to fit this video")
        if sum(s is None for s in shifts):
            print(f"   {sum(s is None for s in shifts)} lines had no reliable line time; placed by ear")
        windows = [None if s is None or ls.crammed(l) else (l["start"] + s, l["end"] + s) for l, s in zip(lines, shifts)]
        timed = la.align([l["words"] for l in lines], emissions, vocab, frame, windows)
        skip = unsung_lines(lines, timed)
        if skip:
            print(f"✂ Left out {len(skip)} lines that this video does not sing "
                  f"(lines {min(skip) + 1}-{max(skip) + 1} of the lyrics)")
            lines = [l for i, l in enumerate(lines) if i not in skip]
            windows = [w for i, w in enumerate(windows) if i not in skip]
            timed = la.align([l["words"] for l in lines], emissions, vocab, frame, windows)

    times = [[w[:2] if w and w[2] >= la.MIN_SCORE else None for w in row] for row in timed]
    unsure = sum(t is None for row in times for t in row)
    if unsure:
        print(f"   {unsure} unclear words were interpolated")
    # Unclear words stay inside their line, and between the heard words on either side
    filled = []
    for i, (l, ts, win) in enumerate(zip(lines, times, windows)):
        if win and None in ts:
            before = next((t[1] for row in reversed(times[:i]) for t in reversed(row) if t), 0.0)
            after = next((t[0] for row in times[i + 1:] for t in row if t), win[1])
            win = (max(win[0], before), min(win[1], after))
            if win[1] - win[0] < 0.1 * len(ts):
                win = (before, after)
            ts = la.interpolate(l["words"], ts, win, before)
        filled.append(ts)
        times[i] = ts
    times = filled
    return lines, la.add_tails(to_rows(lines, fill_song(lines, times, duration)))


def group_words(words, max_words=8, max_gap=0.8):
    lines, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or w[1] - cur[-1][2] > max_gap):
            lines.append(cur)
            cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    return [{"words": [w[0].strip() for w in l], "start": l[0][1], "end": l[-1][2], "timed": l} for l in lines]


def run(folder, method="best", sources=None, keep_edits=None):
    """keep_edits: text of applet_lyrics.txt we are allowed to replace; if it changed, don't."""
    t0 = time.time()
    if method not in AVAILABLE:
        raise RuntimeError(f"The '{method}' timing needs the full install. Run install.bat and choose Full.")
    target = os.path.join(folder, "applet_lyrics.txt")
    sources = sources if sources is not None else find_sources(folder)
    audio = None if method == "srt" else load_vocals(folder)
    if method != "srt" and audio is None:
        raise RuntimeError("vocals.wav is missing. Run '1. Separate vocals' first.")
    if method == "srt" and sources:
        sources = [s for s in sources if has_times(s[1])] or sources

    if not sources and method in ("best", "whisperx+interp", "srt+whisperx"):
        print("No lyrics found. WhisperX writes them instead; expect wrong words.")
        import whisperx_timing
        sources = [("WhisperX transcription", group_words(whisperx_timing.transcribe(audio)))]
        method = "best"
    if not sources and method == "srt":
        raise RuntimeError("No .srt, .lrc or line_lyrics.txt with line times in this folder.")

    print(f"⏱ Timing words, method: {method}")
    if method == "srt":
        lines, rows = sources[0][1], method_srt(sources[0][1])
        if sources[0][0] == "applet_lyrics.txt":
            rows = keep_timed(folder, lines, rows)
    elif method == "best":
        lines, rows = method_best(sources, audio)
    elif method == "whisperx":
        import whisperx_timing
        lines = group_words(whisperx_timing.transcribe(audio))
        rows = [[list(w) for w in l["timed"]] for l in lines]
    else:
        import whisperx_timing
        lines = sources[0][1]
        if method == "srt+whisperx":
            if not has_times(lines):
                raise RuntimeError("These lyrics have no line times. Use the 'best' method.")
            lines = [l for l in lines if l["start"] is not None]
            times = [la.interpolate(l["words"], match_words([l], h)[0], (l["start"], l["end"]))
                     for l, h in zip(lines, whisperx_timing.align_lines(audio, lines))]
        else:
            times = fill_song(lines, match_words(lines, whisperx_timing.transcribe(audio)),
                              len(audio) / la.SAMPLE_RATE)
        rows = to_rows(lines, times)

    if not any(rows):
        raise RuntimeError("No words could be timed.")
    if os.path.exists(target):
        with open(target, encoding="utf-8") as f:
            current = f.read()
        if keep_edits is not None and current != keep_edits:
            target = os.path.join(folder, "aligned_lyrics.txt")
            print("✋ applet_lyrics.txt was edited meanwhile, so it was left alone.")
        elif keep_edits is None and current.strip():
            backup = os.path.join(folder, time.strftime("applet_lyrics_backup_%Y%m%d_%H%M%S.txt"))
            shutil.copy2(target, backup)
            print(f"💾 Previous lyrics saved as {os.path.basename(backup)}")
    ls.write_timed_txt(target, rows, [l.get("singer") for l in lines])
    if target.endswith("applet_lyrics.txt"):
        import run_pipeline
        run_pipeline.mark_timed(folder, method)     # so that the pipeline can skip it next time
    print(f"✅ {os.path.basename(target)}: {len(rows)} lines, {sum(map(len, rows))} words "
          f"in {time.time() - t0:.0f} s")
    return target


def main():
    ap = argparse.ArgumentParser(description="Word timing for one song folder")
    ap.add_argument("folder")
    ap.add_argument("--method", choices=METHODS, default=DEFAULT_METHOD)
    ap.add_argument("--source", help="lyrics file to use instead of searching the folder")
    args = ap.parse_args()
    try:
        src = None
        if args.source:
            path = args.source if os.path.exists(args.source) else os.path.join(args.folder, args.source)
            src = [(os.path.basename(path), ls.read_file(path))]
        run(args.folder, args.method, src)
    except (RuntimeError, OSError) as e:
        print(f"❌ {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
