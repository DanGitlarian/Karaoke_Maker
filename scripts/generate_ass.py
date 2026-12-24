from km_config import SONGS_INPUT
import os
import re
import json
import argparse

DEFAULT_ROOT = SONGS_INPUT
CONFIG_PATH = os.path.join(os.path.dirname(__file__), "ass_settings.json")

def load_config():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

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

def write_ass_file(lines, output_path, config):
    if not lines:
        return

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
    
    sec_color = config.get("SecondaryColorTag", "{\\1c&H00FFFF&}")
    hold_time = config.get("HoldTime", 0.1)
    lead_in = config.get("LeadInTime", 2.5)

    first_start = lines[0]['start']
    # Ends when the first line appears; if both are visible, the line gets pushed up the screen
    intro_end = first_start - lead_in
    if intro_end > 0:
        intro_cs = int(round(intro_end * 100))
        intro_text = f"{{\\kf{intro_cs}}}~\\N{{\\r}}{sec_color}{lines[0]['text']}"
        events.append(f"Dialogue: 0,{format_ass_time(0.0)},{format_ass_time(intro_end)},Default,,0,0,40,,{intro_text}")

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
                    events.append(f"Dialogue: 0,{format_ass_time(silence_start)},{format_ass_time(silence_end)},Default,,0,0,40,,{silence_text}")
                appear_time = current['start'] - lead_in
            appear_time = max(appear_time, prev_end)

        display_text = get_kf_text(current['words'], appear_time)
        if i + 1 < len(lines):
            display_text += f"\\N{{\\r}}{sec_color}{lines[i+1]['text']}"

        events.append(f"Dialogue: 0,{format_ass_time(appear_time)},{format_ass_time(current['end'] + hold_time)},Default,,0,0,40,,{display_text}")

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(header + events))
    print(f"Generated ASS -> {output_path}")

# --- API FOR EDITOR PANEL ---
def build_ass_from_editor(parsed_lines, output_path):
    """Adapts raw editor panel line dictionaries into ASS events."""
    config = load_config()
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
            "text": " ".join([w['word'] for w in line]),
            "words": valid_words
        })
        
    write_ass_file(formatted_lines, output_path, config)

# --- CLI FALLBACK ---
def parse_line_from_txt(line):
    line = line.strip()
    if line.endswith("nl"):
        line = line[:-2].strip()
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
        "text": " ".join([w["word"] for w in words_list]),
        "words": words_list
    }

def build_ass_from_txt(song_dir):
    input_path = os.path.join(song_dir, "timestamped_lyrics.txt")
    output_path = os.path.join(song_dir, "lyrics.ass")
    if not os.path.exists(input_path): return

    with open(input_path, 'r', encoding='utf-8') as f:
        lines = [parsed for line in f.readlines() if (parsed := parse_line_from_txt(line))]
    
    write_ass_file(lines, output_path, load_config())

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