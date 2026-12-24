"""
Finds and reads lyrics: LRCLIB (free time-synced lyrics database), YouTube captions,
.srt/.lrc files and the project's own word(start)(end) files.

Everything becomes a list of lines:
{"words": [...], "start": sec or None, "end": sec or None, "singer": tag or None (see singers.py)}
"""
import difflib
import json
import os
import re
import urllib.parse
import urllib.request

import singers

CUE = re.compile(r"\b(music|instrumental|applause|cheer\w*|laugh\w*|silence|playing|singing|vocali[sz]ing)\b", re.I)
MAX_LINE_SEC = 8.0


def clean_words(text):
    """Lyric text -> words. Drops sound cues such as [Music]; brackets would break the
    word(start)(end) format, so '(ooh yeah)' becomes 'ooh yeah'."""
    text = re.sub(r"<[^>]+>|\{\\[^}]*\}", "", text).replace("\u200b", "")
    text = re.sub(r"\[[^\]]*\]", " ", text)
    text = re.sub(r"\(([^)]*)\)", lambda m: " " if CUE.search(m[1]) else f" {m[1]} ", text)
    text = re.sub(r"[♪♫#*()\[\]]|>>", " ", text)
    return [w for w in text.split() if re.search(r"\w", w)]


def make_line(text, start=None, end=None):
    """Lyrics sites put backing vocals in brackets: '(Turn around)' becomes a [side] line."""
    singer, text = singers.split_tag(text)
    line = {"words": clean_words(text), "start": start, "end": end, "singer": singer}
    m = re.search(r"\(([^()]*)\)[\s♪.,!?]*$", text)
    if m and not singer and line["words"]:
        echo = clean_words(m[0])
        if len(echo) == len(line["words"]):
            line["singer"] = "side"
        elif echo:
            line["echo"] = len(echo)        # tidy() makes it a line of its own
    return line


def split_echo(line):
    """'I love you (love you)' -> a lead line and a [side] line, timed by letter count."""
    n = line.pop("echo", 0)
    if not n:
        return [line]
    main, echo = line["words"][:-n], line["words"][-n:]
    a, b = line["start"], line["end"]
    cut = None
    if a is not None:
        size = lambda ws: sum(len(w) + 1 for w in ws)
        cut = a + (b - a) * size(main) / size(line["words"])
    return [{**line, "words": main, "end": cut}, {**line, "words": echo, "start": cut, "singer": "side"}]


def tidy(lines):
    """Drop empty lines and fill in missing line ends."""
    lines = [l for l in lines if l["words"]]
    for cur, nxt in zip(lines, lines[1:] + [None]):
        if cur["start"] is None:
            continue
        limit = nxt["start"] if nxt and nxt["start"] is not None else cur["start"] + MAX_LINE_SEC
        if cur["end"] is None:
            cur["end"] = min(limit, cur["start"] + MAX_LINE_SEC)
        elif (nxt and nxt["start"] is not None and cur["start"] < limit < cur["end"]
              and cur.get("singer") == nxt.get("singer")):      # two singers may overlap
            cur["end"] = limit
    return [part for l in lines for part in split_echo(l)]


# ---------------------------------------------------------------- file formats
def _clock(h, m, s):
    return int(h or 0) * 3600 + int(m) * 60 + float(s.replace(",", "."))


def parse_srt(text):
    lines = []
    for block in re.split(r"\r?\n\s*\r?\n", text):
        m = re.search(r"(?:(\d+):)?(\d+):(\d+[.,]\d+)\s*-->\s*(?:(\d+):)?(\d+):(\d+[.,]\d+)", block)
        if m:
            lines.append(make_line(" ".join(block[m.end():].splitlines()[1:]),
                                   _clock(*m.groups()[:3]), _clock(*m.groups()[3:])))
    return tidy(lines)


def parse_lrc(text):
    lines, shift = [], 0.0
    m = re.search(r"\[offset:\s*([+-]?\d+)\]", text)
    if m:
        shift = -int(m[1]) / 1000
    for row in text.splitlines():
        stamps = re.findall(r"\[(\d+):(\d+(?:[.:]\d+)?)\]", row)
        body = re.sub(r"\[[^\]]*\]|<\d+:[\d.]+>", "", row)
        for mm, ss in stamps:
            lines.append(make_line(body, max(0.0, _clock(0, mm, ss.replace(":", ".")) + shift)))
    lines.sort(key=lambda l: l["start"])
    # An empty timed line marks where the previous line stops
    for cur, nxt in zip(lines, lines[1:]):
        if not nxt["words"]:
            cur["end"] = min(nxt["start"], cur["start"] + MAX_LINE_SEC)
    return tidy(lines)


def parse_json3(data):
    """YouTube captions."""
    lines = []
    for ev in data.get("events", []):
        text = "".join(s.get("utf8", "") for s in ev.get("segs") or [])
        if text.strip():
            start = ev["tStartMs"] / 1000
            lines.append(make_line(text.replace("\n", " "), start, start + ev.get("dDurationMs", 3000) / 1000))
    return tidy(lines)


def parse_plain(text):
    return tidy([make_line(row) for row in text.splitlines()])


def parse_timed_txt(text):
    """The project's own format: word(start)(end) word(start)(end)nl"""
    lines = []
    for row in text.splitlines():
        singer, row = singers.split_tag(row)
        toks = re.findall(r"([^\s()]+)?\(([0-9.]*)\)\(([0-9.]*)\)", row)
        starts = [float(t[1]) for t in toks if t[1]]
        ends = [float(t[2]) for t in toks if t[2]]
        line = make_line(" ".join(t[0] for t in toks), min(starts, default=None), max(ends, default=None))
        line["singer"] = singer
        lines.append(line)
    return tidy(lines)


def read_file(path):
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        text = f.read()
    ext = os.path.splitext(path)[1].lower()
    if ext == ".srt":
        return parse_srt(text)
    if ext == ".lrc":
        return parse_lrc(text)
    if ext == ".json3":
        return parse_json3(json.loads(text))
    return parse_timed_txt(text) if re.search(r"\([0-9.]*\)\([0-9.]*\)", text) else parse_plain(text)


def write_timed_txt(path, rows, tags=None):
    """rows: [[(word, start, end), ...], ...], tags: the singer of each row"""
    num = lambda v: "" if v is None else f"{v:.3f}"
    with open(path, "w", encoding="utf-8") as f:
        for row, tag in zip(rows, tags or [None] * len(rows)):
            f.write(singers.prefix(tag) + " ".join(f"{w}({num(s)})({num(e)})" for w, s, e in row) + "nl\n")


# ---------------------------------------------------------------- song names
JUNK = (r"official|video|audio|lyrics?|letra|hd|hq|4k|8k|uhd|remaster\w*|visuali[sz]er|explicit|clip|mv|m/v|"
        r"karaoke|with|music|upgrade|version|\d{4}|full|high|quality|restored|vevo")


def split_title(title, channel=""):
    """'Artist - Song (Official Video)' -> (artist, song)"""
    title = re.sub(r"[\(\[\{][^)\]}]*\b(?:" + JUNK + r")\b[^)\]}]*[\)\]\}]", " ", title, flags=re.I)
    title = re.sub(r"\s\|.*$", "", title)
    title = re.sub(r"(\s(?:official|music|lyrics?|video|audio|hd|hq|4k))+\s*$", "", title, flags=re.I)
    parts = re.split(r"\s+[-–—]\s+", " ".join(title.split()), maxsplit=1)
    if len(parts) == 2:
        artist, song = parts
    else:
        artist, song = re.sub(r"\s*-\s*Topic$|VEVO$|\bofficial\b", "", channel or "", flags=re.I).strip(), parts[0]
    song = re.sub(r"\s*[\(\[]?\b(?:feat|ft)\b\.?.*$", "", song, flags=re.I)
    return artist.strip(), song.strip(" \"'“”")


def similar(a, b):
    norm = lambda s: re.sub(r"[^a-z0-9 ]", "", re.sub(r"\(.*?\)", "", s.lower())).strip()
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()


def crammed(line):
    """True if nobody could sing the line in the time given: some uploads are badly timed."""
    return line["start"] is not None and line["end"] - line["start"] < 0.12 * len(line["words"])


def lrclib(artist, song, duration=None, limit=4):
    """-> [(name, lines), ...] differently timed versions, most plausible first. Only the artist and song name are sent."""
    def query(**params):
        req = urllib.request.Request("https://lrclib.net/api/search?" + urllib.parse.urlencode(params),
                                     headers={"User-Agent": "karaoke-maker"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)

    hits = query(track_name=song, artist_name=artist) if artist else []
    hits = hits or query(q=f"{artist} {song}".strip())
    hits = [h for h in hits if similar(h["trackName"], song) > 0.6
            and (not artist or similar(h["artistName"], artist) > 0.5
                 or artist.lower() in h["artistName"].lower())]
    away = lambda h: abs((h.get("duration") or 0) - duration) if duration else 0

    out = []
    synced = sorted((h for h in hits if h.get("syncedLyrics")), key=away)
    if synced:
        versions = {}
        for h in synced:
            lines = parse_lrc(h["syncedLyrics"])
            key = tuple(round(l["start"]) for l in lines)
            if len(lines) >= 4 and key not in versions:
                versions[key] = (away(h) + 2 * sum(map(crammed, lines)), h, lines)
        best = sorted(versions.values(), key=lambda v: v[0])[:limit]
        out += [(f"LRCLIB synced lyrics, {h['duration']:.0f} s version", lines) for _, h, lines in best]
    else:
        plain = sorted((h for h in hits if h.get("plainLyrics")), key=away)
        if plain:
            out.append(("LRCLIB plain lyrics", parse_plain(plain[0]["plainLyrics"])))
    return [c for c in out if len(c[1]) >= 4]
