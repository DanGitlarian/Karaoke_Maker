from km_config import SONGS_INPUT
import singers
import lyric_style
import video_layout
import os
import re
import argparse

DEFAULT_ROOT = SONGS_INPUT

def load_config(song_folder=None):
    """ass_settings.json plus the look chosen under Lyrics settings"""
    return lyric_style.ass_config(song_folder)

def format_ass_time(seconds):
    seconds = max(0, seconds)
    hours = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    centiseconds = int(round((seconds % 1) * 100))
    if centiseconds == 100:
        secs += 1
        centiseconds = 0
    return f"{hours}:{mins:02d}:{secs:02d}.{centiseconds:02d}"

def get_kf_text(words, line_start_time):
    kf_parts = []
    current_time = line_start_time

    for idx, w in enumerate(words):
        start = w.get('start', current_time)
        end = w.get('end', start + 0.1)
        word_str = w['word']

        if start > current_time:
            gap_cs = int(round((start - current_time) * 100))
            if gap_cs > 0:
                kf_parts.append(f"{{\\kf{gap_cs}}}")

        dur_cs = max(1, int(round((end - start) * 100)))
        space = " " if idx < len(words) - 1 else ""
        kf_parts.append(f"{{\\kf{dur_cs}}}{word_str}{space}")
        current_time = end

    return "".join(kf_parts)

# --- SEVERAL SINGERS ---
SIDE_MARGIN = 90
SLICE = 0.5
ROW_OFFSET = (1, 0, 2, 3)       # row 0 = line being sung, row 1 = next line below it, 2+ = above


def text_width(text, size):
    """Rough width of bold Arial, only used to shrink lines that would not fit."""
    units = sum(0.3 if c in " ijlI.,'!|:;()ftr" else 0.9 if c in "mwMW@" else 0.72 if c.isupper() else 0.58
                for c in text)
    return units * size * 0.9   # an ASS font size is the line height, letters are ~10% smaller


def part_events(lines, config):
    """
    Dialogue events for duets and lead + inserts. Each singer has a colour and a side. Every
    line gets its own row while it is on screen, so two singers can overlap.

    Events are cut into short slices: after a jump VLC only brings back the newest event, so
    the applet would otherwise miss the other lines until they change.
    """
    info = config.get("ScriptInfo", {})
    width, height = int(info.get("PlayResX", 1920)), int(info.get("PlayResY", 1080))
    size, bottom = config.get("FontSize", 55), config.get("Bottom", 40)
    line_height = round(size * 1.1)
    hold, lead_in = config.get("HoldTime", 0.1), config.get("LeadInTime", 2.5)
    events = []

    def add(line, row, start, end, text=None):
        """text=None shows the line waiting, in the singer's colour"""
        if end - start < 0.01:
            return
        look = singers.style(line["singer"], config)
        color = lyric_style.to_ass(look["color"])
        an, x = {"left": (1, SIDE_MARGIN), "right": (3, width - SIDE_MARGIN)}.get(look["align"], (2, width // 2))
        y = height - bottom - ROW_OFFSET[row] * line_height
        fit = min(1, (width - 2 * SIDE_MARGIN) / max(1, text_width(line["text"], size) * config.get("Stretch", 1)))
        tags = f"\\an{an}\\pos({x},{y})\\q2\\2c{color}" + (f"\\fs{int(size * fit)}" if fit < 1 else "")
        waits = text is None
        if waits:
            tags, text = tags + f"\\1c{color}", line["text"]
        cuts = [start] + [k * SLICE for k in range(int(start / SLICE) + 1, int(end / SLICE) + 1)
                          if start + 0.05 < k * SLICE < end - 0.05] + [end]
        for a, b in zip(cuts, cuts[1:]):
            # A negative \\kf: this much of the sweep has already happened
            gone = "" if waits or a == start else f"{{\\kf-{round((a - start) * 100)}}}"
            events.append((a, not waits, f"Dialogue: 0,{format_ass_time(a)},{format_ass_time(b)},Default,,0,0,0,,"
                                         f"{{{tags}}}{gone}{text}"))

    def schedule(group):
        """'from': when a line takes its singing place, 'until': when it disappears"""
        for i, line in enumerate(group):
            line["until"] = line["end"] + hold
            for prev in group[:i]:      # nearly back to back: make room instead of overlapping
                if line["start"] < prev["until"] and line["start"] > prev["end"] - 0.15:
                    prev["until"] = line["start"]
            busy = max((p["until"] for p in group[:i]), default=0.0)
            line["from"] = min(line["start"], max(line["start"] - lead_in, busy, 0.0))

    ordered = [dict(l) for l in sorted(lines, key=lambda l: l["start"])]
    main = [l for l in ordered if l["singer"] != "side"]
    side = [l for l in ordered if l["singer"] == "side"]
    schedule(main)
    schedule(side)

    def busy_rows(group, time):
        return {l["row"] for l in group if "row" in l and l["until"] > time + 0.001}

    for i, line in enumerate(main):
        before = main[:i]
        shown = before[-1]["from"] if before else 0.0
        # Waits in one of the two normal rows; if two singers fill both, until one is done
        frees = lambda row: max([shown] + [l["until"] for l in before if l["row"] == row])
        waiting = min((1, 0), key=frees)
        shown = min(frees(waiting), line["from"])
        add(line, waiting, shown, line["from"])

        # Long pause: a ~ fills up as a countdown
        silent = max((p["until"] for p in before), default=0.0)
        if line["from"] - silent > (0 if not before else 5 - lead_in - hold):
            fill = int(round((line["from"] - silent) * 100))
            add(line, 0 if waiting else 1, silent, line["from"], f"{{\\kf{fill}}}~")

        taken = busy_rows(before, line["from"])
        line["row"] = next(r for r in (0, waiting, 1, 2, 3, 0) if r not in taken or len(taken) > 3)
        add(line, line["row"], line["from"], line["until"], get_kf_text(line["words"], line["from"]))

    for i, line in enumerate(side):
        taken = {l["row"] for l in main + side[:i] if "row" in l
                 and l["from"] < line["until"] and l["until"] > line["from"] + 0.001}
        line["row"] = next((r for r in (2, 3) if r not in taken), 3)
        add(line, line["row"], line["from"], line["until"], get_kf_text(line["words"], line["from"]))
    return [e[2] for e in sorted(events, key=lambda e: e[:2])]


def write_ass_file(lines, output_path, config):
    if not lines:
        return

    shift = config.get("Shift", 0)
    if shift:       # only moves what is shown, applet_lyrics.txt keeps the real times
        moved = lambda d: {k: max(0.0, v + shift) if k in ("start", "end") else v for k, v in d.items()}
        lines = [{**moved(l), "words": [moved(w) for w in l["words"]]} for l in lines]
    bottom = config.get("Bottom", 40)

    # Build Headers from JSON settings
    header = ["[Script Info]"]
    for k, v in config.get("ScriptInfo", {}).items():
        header.append(f"{k}: {v}")
    
    header.extend([
        "",
        "[V4+ Styles]",
        f"Format: {config.get('StylesFormat')}"
    ])
    for style in config.get("Styles", []):
        header.append(f"Style: {style}")

    events = ["", "[Events]", f"Format: {config.get('EventsFormat')}"]

    if config.get("UseSingers", True) and any(line.get("singer") for line in lines):
        events += part_events(lines, config)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("\n".join(header + events))
        print(f"Generated ASS (several singers) -> {output_path}")
        return

    sec_color = config.get("SecondaryColorTag", "{\\1c&H00FFFF&}")
    hold_time = config.get("HoldTime", 0.1)
    lead_in = config.get("LeadInTime", 2.5)

    first_start = lines[0]['start']
    # Ends when the first line appears; if both are visible, the line gets pushed up the screen
    intro_end = first_start - lead_in
    if intro_end > 0:
        intro_cs = int(round(intro_end * 100))
        intro_text = f"{{\\kf{intro_cs}}}~\\N{{\\r}}{sec_color}{lines[0]['text']}"
        events.append(f"Dialogue: 0,{format_ass_time(0.0)},{format_ass_time(intro_end)},Default,,0,0,{bottom},,{intro_text}")

    for i, current in enumerate(lines):
        appear_time = 0.0 if i == 0 and first_start == 0 else max(0, current['start'] - lead_in)
        if i > 0:
            prev_end = lines[i-1]['end'] + hold_time
            if current['start'] - lines[i-1]['end'] >= 5.0:
                silence_start = lines[i-1]['end'] + hold_time
                silence_end = current['start'] - lead_in
                if silence_end > silence_start:
                    silence_cs = int(round((silence_end - silence_start) * 100))
                    silence_text = f"{{\\kf{silence_cs}}}~\\N{{\\r}}{sec_color}{current['text']}"
                    events.append(f"Dialogue: 0,{format_ass_time(silence_start)},{format_ass_time(silence_end)},Default,,0,0,{bottom},,{silence_text}")
                appear_time = current['start'] - lead_in
            appear_time = max(appear_time, prev_end)

        display_text = get_kf_text(current['words'], appear_time)
        if i + 1 < len(lines):
            display_text += f"\\N{{\\r}}{sec_color}{lines[i+1]['text']}"

        events.append(f"Dialogue: 0,{format_ass_time(appear_time)},{format_ass_time(current['end'] + hold_time)},Default,,0,0,{bottom},,{display_text}")

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(header + events))
    print(f"Generated ASS -> {output_path}")

# --- API FOR EDITOR PANEL ---
def build_ass_from_editor(parsed_lines, output_path, for_vlc=False):
    """Adapts raw editor panel line dictionaries into ASS events."""
    folder = os.path.dirname(output_path)
    config = load_config(folder)
    video = lyric_style.song_video(folder)
    frame = video_layout.shown_size(video) if video else None
    if frame:       # letters take more of the width in a 4:3 video
        config["Stretch"] = 16 / 9 * frame[1] / frame[0]
        if frame != video_layout.frame_size(video):
            # Bars were cut off: same proportions as the picture
            info = config["ScriptInfo"] = dict(config.get("ScriptInfo", {}))
            info["PlayResX"] = round(int(info.get("PlayResY", 1080)) * frame[0] / frame[1])
            config["Stretch"] = 1
            if for_vlc and not video_layout.is_small(folder):
                # VLC draws the letters for the uncut frame and then stretches them to the picture
                full = video_layout.frame_size(video)
                names = [n.strip() for n in config["StylesFormat"].split(",")]
                row = config["Styles"][0].split(",")
                row[names.index("ScaleX")] = f"{100 * full[0] * frame[1] / full[1] / frame[0]:.1f}"
                config["Styles"] = [",".join(row)] + config["Styles"][1:]
    formatted_lines = []
    
    for line in parsed_lines:
        if not line:
            continue
        valid_words = [w for w in line if isinstance(w.get('start'), (int, float)) and isinstance(w.get('end'), (int, float))]
        if not valid_words:
            continue
        
        formatted_lines.append({
            "start": valid_words[0]['start'],
            "end": valid_words[-1]['end'],
            "singer": getattr(line, "singer", None),
            "text": " ".join([w['word'] for w in line]),
            "words": valid_words
        })
        
    write_ass_file(formatted_lines, output_path, config)

# --- CLI FALLBACK ---
def parse_line_from_txt(line):
    line = line.strip()
    if line.endswith("nl"):
        line = line[:-2].strip()
    singer, line = singers.split_tag(line)
    if not line: return None

    matches = re.findall(r"([^\s\(\)]+)\((.*?)\)\((.*?)\)", line)
    words_list = []
    for word_text, start_val, end_val in matches:
        word_entry = {"word": word_text}
        if start_val.strip() and end_val.strip():
            try:
                word_entry["start"] = float(start_val)
                word_entry["end"] = float(end_val)
            except ValueError:
                pass
        words_list.append(word_entry)
        
    if not words_list: return None
    
    timed_starts = [w["start"] for w in words_list if "start" in w]
    timed_ends = [w["end"] for w in words_list if "end" in w]

    return {
        "start": timed_starts[0] if timed_starts else 0.0,
        "end": timed_ends[-1] if timed_ends else 0.0,
        "singer": singer,
        "text": " ".join([w["word"] for w in words_list]),
        "words": words_list
    }

def build_ass_from_txt(song_dir):
    input_path = os.path.join(song_dir, "timestamped_lyrics.txt")
    output_path = os.path.join(song_dir, "lyrics.ass")
    if not os.path.exists(input_path): return

    with open(input_path, 'r', encoding='utf-8') as f:
        lines = [parsed for line in f.readlines() if (parsed := parse_line_from_txt(line))]
    
    write_ass_file(lines, output_path, load_config(song_dir))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Timestamped TXT to ASS Converter")
    parser.add_argument("--folder", type=str, help="Path to single song folder")
    args = parser.parse_args()

    if args.folder:
        build_ass_from_txt(args.folder)
    else:
        for item in os.listdir(DEFAULT_ROOT):
            path = os.path.join(DEFAULT_ROOT, item)
            if os.path.isdir(path):
                build_ass_from_txt(path)