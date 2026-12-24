"""
Word timing for sung lyrics when the text is already known.

Whisper is never asked what is being sung. A speech model scores which letter is heard in
every 20 ms of the vocals, and one Viterbi pass then places ALL the lyrics in order over the
whole song. Known line times (from LRC / SRT) are used as a soft guide: a line may move
a little, but it cannot drift away or steal the words of a neighbouring line.
"""
import re
import subprocess
import unicodedata

import numpy as np

from km_config import FFMPEG

SAMPLE_RATE = 16000
CHUNK_SEC, CONTEXT_SEC = 20, 2
MODEL = "WAV2VEC2_ASR_LARGE_LV60K_960H"   # 1.2 GB, downloaded on first use
MIN_SCORE = 0.02                          # below this the word was not really heard: interpolate it
WORD_TAIL = 0.15                          # the model hears where letters begin; sung words ring on a little


def load_audio(path):
    raw = subprocess.run([FFMPEG, "-v", "error", "-i", path, "-f", "f32le", "-ac", "1",
                          "-ar", str(SAMPLE_RATE), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def compute_emissions(audio, bundle_name=MODEL):
    """-> (log-probs [frames, labels], {char: index}, seconds per frame)"""
    import torch
    import torchaudio
    bundle = getattr(torchaudio.pipelines, bundle_name)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    is_mms = bundle_name == "MMS_FA"
    model = (bundle.get_model(with_star=False) if is_mms else bundle.get_model()).to(device).eval()
    labels = bundle.get_labels(star=None) if is_mms else bundle.get_labels()

    hop = 320
    chunk, ctx = CHUNK_SEC * SAMPLE_RATE, CONTEXT_SEC * SAMPLE_RATE
    parts = []
    with torch.inference_mode():
        for pos in range(0, len(audio), chunk):
            lo, hi = max(0, pos - ctx), min(len(audio), pos + chunk + ctx)
            wav = audio[lo:hi]
            n_out = int(np.ceil((min(pos + chunk, len(audio)) - pos) / hop))
            wav = np.pad(wav, (0, max(0, 400 + hop * 2)))
            x = torch.from_numpy(wav)[None].to(device)
            if not is_mms and bundle._normalize_waveform:
                x = torch.nn.functional.layer_norm(x, x.shape)
            out = torch.log_softmax(model(x)[0][0], -1).float().cpu().numpy()
            skip = (pos - lo) // hop
            parts.append(out[skip:skip + n_out])
    del model
    if device == "cuda":
        torch.cuda.empty_cache()
    return np.concatenate(parts), {c.lower(): i for i, c in enumerate(labels)}, hop / SAMPLE_RATE


def normalise(word):
    word = unicodedata.normalize("NFKD", word.lower().replace("’", "'"))
    return re.sub(r"[^a-z']", "", word).strip("'")


def align(lines, emissions, vocab, frame_sec, windows=None, tolerance=0.6, slope=4.0):
    """
    lines:   [[word, ...], ...]
    windows: optional [(start, end) or None, ...] per line, in seconds.
    Returns [[(start, end, score) or None, ...], ...] in the same shape as lines.
    """
    T = len(emissions)
    # "star" = something is sung that is not in the lyrics (ad-libs, bleed). It costs a bit
    # more than the best letter, so real words are still preferred.
    best = emissions.max(1)
    star = best - 1.2

    tokens, owner = [], []          # token id (-1 = star), (line, word)
    for li, words in enumerate(lines):
        tokens.append(-1); owner.append((li, None))
        for wi, w in enumerate(words):
            for ch in normalise(w):
                if ch in vocab:
                    tokens.append(vocab[ch]); owner.append((li, wi))
            if "|" in vocab and tokens[-1] != -1:
                tokens.append(vocab["|"]); owner.append((li, None))
    tokens.append(-1); owner.append((len(lines), None))

    # States: blank0 tok0 blank1 tok1 ... blankN
    N = len(tokens)
    S = 2 * N + 1
    tok = np.array(tokens)
    is_star = tok == -1
    line_of = np.array([o[0] for o in owner])
    blank = vocab["-"]

    lo = np.full(S, -np.inf); hi = np.full(S, np.inf)
    if windows:
        for j in range(N):
            if owner[j][1] is None:
                continue
            w = windows[line_of[j]]
            if w:
                lo[2 * j + 1], hi[2 * j + 1] = w[0] - tolerance, w[1] + tolerance

    # Skipping is allowed from tok j to tok j+1 (different letters), and over a star.
    can_skip = np.zeros(S, bool)
    can_skip[3::2] = tok[1:] != tok[:-1]
    star_skip = np.zeros(S, bool)            # blank before star -> blank after star
    star_skip[2::2] = is_star

    NEG = -1e9
    score = np.full(S, NEG); score[0] = emissions[0, blank]; score[1] = star[0]; score[2] = emissions[0, blank]
    back = np.zeros((T, S), np.uint8)
    for t in range(1, T):
        c = np.stack([score,
                      np.concatenate(([NEG], score[:-1])),
                      np.where(can_skip | star_skip, np.concatenate(([NEG, NEG], score[:-2])), NEG)])
        b = c.argmax(0)
        back[t] = b
        em = np.empty(S)
        em[0::2] = emissions[t, blank]
        em[1::2] = np.where(is_star, star[t], emissions[t, np.maximum(tok, 0)])
        if windows:
            now = t * frame_sec
            em -= slope * frame_sec * 5 * (np.maximum(0, lo - now) + np.maximum(0, now - hi))
        score = c[b, np.arange(S)] + em

    s = S - 1 if score[S - 1] >= score[S - 2] else S - 2
    path = np.empty(T, int)
    for t in range(T - 1, -1, -1):
        path[t] = s
        s -= int(back[t, s])

    result = [[None] * len(w) for w in lines]
    for t in range(T):
        if path[t] % 2:
            j = path[t] // 2
            li, wi = owner[j]
            if wi is not None:
                p = float(emissions[t, tok[j]])
                r = result[li][wi]
                result[li][wi] = [t, t + 1, p, 1] if r is None else [r[0], t + 1, r[2] + p, r[3] + 1]
    return [[None if r is None else (r[0] * frame_sec, r[1] * frame_sec, float(np.exp(r[2] / r[3]))) for r in w]
            for w in result]


def interpolate(words, times, window, floor=0.0):
    """Fills in None entries between their timed neighbours, by letter count.
    floor: end of whatever was sung before these words."""
    times, i = list(times), 0
    while i < len(words):
        if times[i]:
            i += 1
            continue
        j = i
        while j < len(words) and not times[j]:
            j += 1
        a = times[i - 1][1] if i else (min(window[0], times[j][0]) if j < len(words) else window[0])
        b = times[j][0] if j < len(words) else max(window[1], a + 0.1)
        need = 0.1 * (j - i)
        if j < len(words) and b - a < need:     # no room: borrow some from the word before
            if i:
                start, end = times[i - 1]
                a = min(a, max((start + b) / 2, b - need))
                times[i - 1] = (start, min(end, a))
            else:
                a = min(a, max(floor, b - need))
        weight = np.array([len(w) + 1 for w in words[i:j]], float)
        cuts = a + np.r_[0, np.cumsum(weight)] / weight.sum() * max(b - a, 0.02)
        for k in range(i, j):
            times[k] = (float(cuts[k - i]), float(cuts[k - i + 1]))
        i = j
    return times


def add_tails(rows):
    """Lets each word ring on slightly, but never into the next one."""
    flat = [w for row in rows for w in row]
    for cur, nxt in zip(flat, flat[1:]):
        nxt[1] = max(nxt[1], cur[1] + 0.02)     # never before the previous word
        nxt[2] = max(nxt[2], nxt[1] + 0.02)
    for cur, nxt in zip(flat, flat[1:] + [None]):
        end = max(cur[2] + WORD_TAIL, cur[1] + 0.05)
        cur[2] = max(cur[1] + 0.02, min(end, nxt[1])) if nxt and nxt[1] > cur[1] else end
    return rows
