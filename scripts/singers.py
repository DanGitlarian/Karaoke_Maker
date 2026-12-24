"""
Who sings a line. A tag at the start of a line in applet_lyrics.txt says so:

    [1] First singer: left, blue           [both] Together / harmony: middle, yellow
    [2] Second singer: right, green        [side] Insert or backing line: own row on the side
    [3] Third singer: left, orange         [4]    Fourth singer: right, pink

Lines without a tag are the lead singer: middle, yellow. A song without any tags looks
exactly as it did before. Colours and sides can be changed in the applet (Lyrics settings).
"""
import re

TAGS = ("1", "2", "3", "4", "both", "side")
TAG = re.compile(r"^\s*\[([1-4]|both|side)\]\s*", re.I)
DEFAULTS = {
    "1": {"color": "#4DB2FF", "align": "left"},
    "2": {"color": "#5CE65C", "align": "right"},
    "3": {"color": "#FFA64D", "align": "left"},
    "4": {"color": "#FF8AD8", "align": "right"},
    "both": {"color": "#FFFF00", "align": "center"},
    "side": {"color": "#4DB2FF", "align": "left"},
}


class Line(list):
    """A list of word dicts that also knows its singer (None = untagged)."""
    singer = None


def split_tag(text):
    """'[1] Hello' -> ('1', 'Hello')"""
    m = TAG.match(text)
    return (m[1].lower(), text[m.end():]) if m else (None, text)


def prefix(singer):
    return f"[{singer}] " if singer else ""


def style(singer, config=None):
    key = singer or "both"
    return {**DEFAULTS[key], **((config or {}).get("Singers", {}).get(key) or {})}
