"""
How the lyrics look, set in the applet under Lyrics Sources > Lyrics settings.

ass_settings.json holds the built-in look, lyrics_defaults.json (git-ignored) your own
defaults, and <song folder>/layout.json what was changed for that song only.
"""
import copy
import json
import os

import singers

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(SCRIPTS, "ass_settings.json")
USER_DEFAULTS = os.path.join(SCRIPTS, "lyrics_defaults.json")
LAYOUT_FILE = "layout.json"


def read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def update_layout(folder, **changes):
    """Changes some keys of the song's layout.json and keeps the rest. None removes a key."""
    path = os.path.join(folder, LAYOUT_FILE)
    data = {**read_json(path), **changes}
    write_json(path, {k: v for k, v in data.items() if v is not None})


def song_video(folder):
    for name in ("song_video_cut.mp4", "song_video.mp4"):
        if os.path.exists(os.path.join(folder, name)):
            return os.path.join(folder, name)
    return None


# ---------------------------------------------------------------- colours
def to_ass(color):
    """'#RRGGBB' -> '&HBBGGRR&'"""
    c = color.lstrip("#")
    return f"&H{c[4:6]}{c[2:4]}{c[0:2]}&".upper()


def from_ass(color):
    c = color.strip().strip("&Hh").rjust(8, "0")[-6:]
    return f"#{c[4:6]}{c[2:4]}{c[0:2]}".upper()


# ---------------------------------------------------------------- settings
def _style_fields(config):
    names = [f.strip() for f in config.get("StylesFormat", "").split(",")]
    return names, (config.get("Styles") or [""])[0].split(",")


def builtin():
    config = read_json(CONFIG_PATH)
    row = dict(zip(*_style_fields(config)))
    return {
        "font": row.get("Fontname", "Arial"),
        "size": int(float(row.get("Fontsize", 55))),
        "outline": float(row.get("Outline", 3)),
        "bottom": 40,                       # distance from the bottom edge, of 1080
        "sung": from_ass(row.get("PrimaryColour", "&H00FFFFFF")),
        "waiting": from_ass(row.get("SecondaryColour", "&H0000FFFF")),
        "outline_color": from_ass(row.get("OutlineColour", "&H00000000")),
        "shift": 0.0,                       # seconds; the saved word times are not changed
        "lead_in": float(config.get("LeadInTime", 2.5)),
        "use_singers": True,
        "singers": {tag: singers.style(tag, config) for tag in singers.TAGS},
    }


def merge(base, changes):
    out = copy.deepcopy(base)
    for key, value in changes.items():
        if key == "singers":
            for tag, look in value.items():
                out["singers"].setdefault(tag, {}).update(look)
        elif key in out:
            out[key] = value
    return out


def load(folder=None):
    style = merge(builtin(), read_json(USER_DEFAULTS))
    return merge(style, read_json(os.path.join(folder, LAYOUT_FILE)).get("lyrics", {})) if folder else style


def difference(style, base):
    out = {k: v for k, v in style.items() if k != "singers" and v != base[k]}
    people = {t: {k: v for k, v in look.items() if v != base["singers"].get(t, {}).get(k)}
              for t, look in style["singers"].items()}
    people = {t: d for t, d in people.items() if d}
    return {**out, "singers": people} if people else out


def save_song(folder, style):
    """Stores only what differs from the defaults, so later default changes still apply."""
    update_layout(folder, lyrics=difference(style, load()) or None)


def reset_song(folder):
    update_layout(folder, lyrics=None)


def save_default(style):
    write_json(USER_DEFAULTS, difference(style, builtin()))


def ass_config(folder=None):
    """ass_settings.json with the settings above applied, for generate_ass.py"""
    config, s = read_json(CONFIG_PATH), load(folder)
    names, values = _style_fields(config)
    row = dict(zip(names, values))
    row.update(Fontname=s["font"], Fontsize=s["size"], Outline=f"{s['outline']:g}",
               PrimaryColour="&H00" + to_ass(s["sung"])[2:-1], SecondaryColour="&H00" + to_ass(s["waiting"])[2:-1],
               OutlineColour="&H00" + to_ass(s["outline_color"])[2:-1])
    config["Styles"] = [",".join(str(row[n]) for n in names)] + config.get("Styles", [])[1:]
    config.update(SecondaryColorTag=f"{{\\1c{to_ass(s['waiting'])}}}", LeadInTime=s["lead_in"], Singers=s["singers"],
                  FontSize=s["size"], Bottom=s["bottom"], Shift=s["shift"], UseSingers=s["use_singers"])
    return config
