"""
Works out who sings what and tags the lines of applet_lyrics.txt (see singers.py).

    python find_singers.py "<song folder>"               search YouTube descriptions
    python find_singers.py "<song folder>" --clipboard   use a lyrics page copied from Genius

Lyrics sites name the singers per section: [Verse 2: Nate Ruess & P!nk]. Lyric channels copy
that into the video description. Genius itself also styles the names and their words (plain,
italic, bold), which tells who sings each single line; that survives copy and paste.
"""
import argparse
import difflib
import os
import re
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser

import lyric_aligner as la
import lyric_sources as ls
import singers

PARTS = r"intro|verse|pre-?chorus|chorus|post-?chorus|bridge|refrain|hook|outro|interlude|breakdown|part|spoken"
HEADER = re.compile(r"^\W*\[\s*((?:[\w-]+ ){0,2}?(?:" + PARTS + r")\b[^:\]]*)(?::\s*(.*?))?\s*\]\W*$", re.I)
TOGETHER = re.compile(r"^(both|all|together|duet|everyone)$", re.I)


# ---------------------------------------------------------------- reading lyrics pages
class StyledText(HTMLParser):
    """HTML -> lines of (style, text); style is '', 'i', 'b' or 'bi'"""
    BREAKS = ("br", "div", "p", "li", "h1", "h2", "h3", "tr")

    def __init__(self):
        super().__init__()
        self.lines, self.stack, self.skip = [[]], [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.BREAKS:
            self.lines.append([])
        if tag in ("script", "style"):
            self.skip += 1
        if tag in ("i", "em", "b", "strong"):
            self.stack.append("i" if tag in ("i", "em") else "b")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        if tag in ("i", "em", "b", "strong"):
            kind = "i" if tag in ("i", "em") else "b"
            if kind in self.stack:
                self.stack.remove(kind)
        elif tag in self.BREAKS and tag != "br":
            self.lines.append([])

    def handle_data(self, data):
        if not self.skip:
            for i, part in enumerate(re.split(r"\r?\n", data)):
                if i:
                    self.lines[-1].append(("", " "))
                self.lines[-1].append(("".join(sorted(set(self.stack))), part))


def html_lines(html):
    parser = StyledText()
    parser.feed(html)
    return [l for l in parser.lines if "".join(t for _, t in l).strip()]


def split_names(text):
    return [n.strip(" .()") for n in re.split(r",|&|\+|/|\band\b|\bwith\b", text, flags=re.I) if n.strip(" .()")]


def read_page(lines):
    """
    lines: [[(style, text), ...], ...] -> [{"names": {style: [names]}, "words": [(word, style, in brackets)],
    "loose": True if the header only says that these people are in there somewhere}, ...]
    """
    sections = []
    for line in lines:
        text = "".join(t for _, t in line)
        m = HEADER.match(text.strip())
        if m:
            names, seen = {}, False
            for style, part in line:
                if not seen:
                    if ":" not in part:
                        continue
                    seen, part = True, part.split(":", 1)[1]
                for n in split_names(part.replace("]", "")):
                    names.setdefault(style, []).append(n)
            people = names.get("", [])
            plain = len(names) <= 1
            loose = plain and len(people) > 1 and ("," in (m[2] or "") or any(map(TOGETHER.match, people))
                                                   or "chorus" not in m[1].lower())
            sections.append({"title": m[1], "names": names, "words": [], "loose": loose})
        elif sections:
            depth = 0
            for style, part in line:
                for token in re.findall(r"[()]|[^\s()]+", part):
                    if token in "()":
                        depth = token == "("
                    elif re.search(r"\w", token):
                        sections[-1]["words"].append((la.normalise(token), style, bool(depth)))
    return sections


def people(sections):
    """All singers in order of appearance; spelling variants count as one. -> {name: number}"""
    known, out = [], {}
    for s in sections:
        for names in s["names"].values():
            for n in names:
                if TOGETHER.match(n) or n in out:
                    continue
                same = next((k for k in known if ls.similar(k, n) > 0.8), None)
                if same is None:
                    known.append(n)
                    same = n
                out[n] = known.index(same) + 1
    return out


def word_tags(sections):
    """-> ([(word, tag, sure)], names per tag)"""
    who = people(sections)
    count = len(set(who.values()))
    if count < 2:
        return [], {}

    def tag(names):
        numbers = {who[n] for n in names if n in who}
        if len(numbers) == 1 and not any(map(TOGETHER.match, names)):
            number = numbers.pop()
            return str(number) if number <= 4 else "both"
        return "both" if names else None

    out = []
    for s in sections:
        plain = s["names"].get("", [])
        solo = [n for n in plain if n in who]
        for word, style, bracket in s["words"]:
            if s["loose"]:
                # Only known who takes part. In a verse they usually take turns: the first one named
                # leads, answers in brackets are the other's. A chorus is usually sung together.
                turns = "chorus" not in s["title"].lower() and solo
                pick = tag([solo[1] if bracket and len(solo) > 1 else solo[0]]) if turns else "both"
                out.append((word, pick, False))
            elif style in s["names"]:
                out.append((word, tag(s["names"][style]), True))
            else:
                out.append((word, "side" if bracket else tag(plain), bool(plain)))

    # One singer with a few inserts from somebody else: lead in the middle, inserts on the side
    share = {t: sum(w[1] == t for w in out) for t in ("1", "2", "3", "4", "both")}
    lead = max(("1", "2", "3", "4"), key=share.get)
    others = sum(share[t] for t in ("1", "2", "3", "4") if t != lead)
    if share[lead] > 0.8 * (share[lead] + others + share["both"]):
        out = [(w, None if t in (lead, "both") else "side" if t else None, sure) for w, t, sure in out]
        return out, {"lead": next(n for n, i in who.items() if str(i) == lead)}
    return out, {str(i): n for n, i in reversed(who.items())}


# ---------------------------------------------------------------- applying
def match_share(words, tagged):
    m = difflib.SequenceMatcher(None, words, [t[0] for t in tagged], False)
    return sum(b.size for b in m.get_matching_blocks()) / max(1, len(words))


def apply_tags(lines, tagged):
    """lines: [(tag, [(word, start, end), ...]), ...] -> same, tagged and split where the singer changes,
    plus the numbers of the lines that are a guess"""
    flat = [la.normalise(w[0]) for _, row in lines for w in row]
    found = [None] * len(flat)
    for b in difflib.SequenceMatcher(None, flat, [t[0] for t in tagged], False).get_matching_blocks():
        for k in range(b.size):
            found[b.a + k] = tagged[b.b + k][1:]
    out, unsure, i = [], [], 0
    for old, row in lines:
        tags = found[i:i + len(row)]
        i += len(row)
        known = [t for t in tags if t]
        if not known:
            out.append((old, row))      # not in the source: leave as it was
            unsure.append(len(out))
            continue
        # Words that were not found belong with the word before them
        last = known[0]
        for k, t in enumerate(tags):
            last = tags[k] = t or last
        runs = []
        for word, t in zip(row, tags):
            if runs and runs[-1][0][0] == t[0]:
                runs[-1][1].append(word)
            else:
                runs.append([t, [word]])
        # A single stray word is a mismatch rather than another singer
        while len(runs) > 1 and min(len(r[1]) for r in runs) < 2:
            k = min(range(len(runs)), key=lambda k: len(runs[k][1]))
            n = k - 1 if k and (k == len(runs) - 1 or len(runs[k - 1][1]) >= len(runs[k + 1][1])) else k + 1
            a, b = min(k, n), max(k, n)
            runs[a:b + 1] = [[runs[n][0], runs[a][1] + runs[b][1]]]
        for t, words in runs:
            out.append((t[0], words))
            if not t[1]:
                unsure.append(len(out))
    return out, unsure


def read_rows(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for row in f:
            tag, row = singers.split_tag(row)
            words = [(w, float(s) if s else None, float(e) if e else None)
                     for w, s, e in re.findall(r"([^\s()]+)\(([0-9.]*)\)\(([0-9.]*)\)", row)]
            if words:
                rows.append((tag, words))
    return rows


def ranges(numbers):
    out = []
    for n in numbers:
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in out)


def tag_file(path, sections, source, backup=True):
    """Tags the lines of a timed lyrics file. -> True if it changed"""
    tagged, names = word_tags(sections)
    rows = read_rows(path)
    if not tagged:
        print(f"👥 {source} names fewer than two singers, nothing to separate.")
        return False
    share = match_share([la.normalise(w[0]) for _, r in rows for w in r], tagged)
    if share < 0.6:
        print(f"⚠ {source} does not match these lyrics ({share * 100:.0f}% of the words). Nothing changed.")
        return False
    new, unsure = apply_tags(rows, tagged)
    if backup:
        name = time.strftime("applet_lyrics_backup_%Y%m%d_%H%M%S.txt")
        shutil.copy2(path, os.path.join(os.path.dirname(path), name))
        print(f"💾 Previous lyrics saved as {name}")
    ls.write_timed_txt(path, [r[1] for r in new], [r[0] for r in new])
    print(f"👥 Singers from {source}:")
    if "lead" in names:
        print(f"   {names['lead']} in the middle, {sum(r[0] == 'side' for r in new)} insert lines on the side")
    else:
        for tag, name in sorted(names.items()):
            print(f"   [{tag}] {name}: {sum(r[0] == tag for r in new)} lines")
        print(f"   [both] together: {sum(r[0] == 'both' for r in new)} lines")
    if unsure:
        print(f"   Please check these lines, the source does not say exactly who sings them: {ranges(unsure)}")
        if len(unsure) > 3 and "video" in source:
            print("   More exact: copy the song's Genius page, then 'From Genius page' in Lyrics Sources.")
    return True


# ---------------------------------------------------------------- sources
def search_youtube(artist, song):
    """-> [(channel, sections)] from video descriptions that name at least two singers"""
    import yt_dlp

    class Quiet:
        debug = info = warning = error = staticmethod(lambda msg: None)

    base = {"quiet": True, "logger": Quiet, "skip_download": True}
    with yt_dlp.YoutubeDL({**base, "extract_flat": True}) as ydl:
        hits = ydl.extract_info(f"ytsearch10:{artist} {song} lyrics", download=False)["entries"]

    def read(hit):
        try:
            with yt_dlp.YoutubeDL(base) as ydl:
                text = ydl.extract_info(hit["url"], download=False, process=False).get("description") or ""
            return hit.get("channel") or "YouTube", read_page([[("", l)] for l in text.splitlines() if l.strip()])
        except Exception:
            return None

    with ThreadPoolExecutor(5) as pool:
        found = [r for r in pool.map(read, [h for h in hits if h]) if r]
    return [r for r in found if len(set(people(r[1]).values())) >= 2]


def best_source(found, path):
    words = [la.normalise(w[0]) for _, r in read_rows(path) for w in r]

    def rank(item):
        tagged = word_tags(item[1])[0]
        return match_share(words, tagged) + 0.5 * sum(t[2] for t in tagged) / max(1, len(tagged))
    return max(found, key=rank) if found else None


def clipboard():
    """-> (html or None, text or None)"""
    import ctypes
    from ctypes import wintypes
    u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    u.GetClipboardData.restype = k.GlobalLock.restype = ctypes.c_void_p
    u.GetClipboardData.argtypes = [wintypes.UINT]
    k.GlobalLock.argtypes = k.GlobalUnlock.argtypes = k.GlobalSize.argtypes = [ctypes.c_void_p]
    k.GlobalSize.restype = ctypes.c_size_t
    for _ in range(20):
        if u.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        raise RuntimeError("The clipboard is in use by another program. Try again.")
    try:
        def get(fmt):
            handle = u.GetClipboardData(fmt)
            if not handle:
                return None
            data = ctypes.string_at(k.GlobalLock(handle), k.GlobalSize(handle))
            k.GlobalUnlock(handle)
            return data
        html, text = get(u.RegisterClipboardFormatW("HTML Format")), get(13)
    finally:
        u.CloseClipboard()
    if html:
        html = html.split(b"\0")[0].decode("utf-8", "replace")
        html = html[html.find("<"):]
    return html, text.decode("utf-16-le", "replace").split("\0")[0] if text else None


def from_clipboard():
    html, text = clipboard()
    sections = read_page(html_lines(html)) if html else []
    if not sections and text:
        sections = read_page([[("", l)] for l in text.splitlines() if l.strip()])
    if not sections:
        raise RuntimeError("No lyrics with [Verse: Singer] headers on the clipboard. "
                           "Open the song on Genius, press Ctrl+A and Ctrl+C there, then try again.")
    return sections


def main():
    ap = argparse.ArgumentParser(description="Tag who sings which line")
    ap.add_argument("folder")
    ap.add_argument("--clipboard", action="store_true")
    args = ap.parse_args()
    path = os.path.join(args.folder, "applet_lyrics.txt")
    try:
        if not os.path.exists(path):
            raise RuntimeError("This song has no applet_lyrics.txt yet.")
        if args.clipboard:
            ok = tag_file(path, from_clipboard(), "the copied page")
        else:
            artist, _, song = os.path.basename(os.path.normpath(args.folder)).partition(" - ")
            print(f"🔎 Looking for lyrics that name the singers: {artist} - {song}")
            best = best_source(search_youtube(artist, song), path)
            if not best:
                raise RuntimeError("No video description names the singers. Try 'From Genius page' in Lyrics Sources.")
            ok = tag_file(path, best[1], f"a video description by {best[0]}")
    except Exception as e:
        print(f"❌ {e}")
        sys.exit(1)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
