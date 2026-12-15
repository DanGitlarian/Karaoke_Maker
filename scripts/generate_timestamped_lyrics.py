from km_config import SONGS_INPUT
import os
import re
import json
import argparse

DEFAULT_ROOT = SONGS_INPUT

def clean_token(text):
    return re.sub(r"[^\w]", "", text).lower()

# --- MODE 1: Align from Whisper/JSON ---
def mode_align_json(song_dir):
    json_path = os.path.join(song_dir, "vocals.json")
    if not os.path.exists(json_path):
        json_path = os.path.join(song_dir, "json_lyric.txt")
    lyrics_path = os.path.join(song_dir, "lyrics.txt")
    
    if not os.path.exists(json_path) or not os.path.exists(lyrics_path):
        print(f"Skipping {os.path.basename(song_dir)}: missing input files.")
        return False

    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f) if json_path.endswith('.json') else f.read()

    timed_words = []
    if isinstance(data, dict):
        words_list = data.get("words", [])
        if not words_list and "segments" in data:
            for seg in data["segments"]:
                words_list.extend(seg.get("words", []))
        for w in words_list:
            if "start" in w and "end" in w:
                timed_words.append({
                    "word": w["word"].strip(),
                    "start": f"({w['start']:.3f})",
                    "end": f"({w['end']:.3f})"
                })
    
    with open(lyrics_path, 'r', encoding='utf-8') as f:
        raw_lines = [l.strip() for l in f if l.strip()]

    word_idx = 0
    total_timed = len(timed_words)
    output_lines = []

    for line in raw_lines:
        line_parts = []
        for word in line.split():
            cleaned_target = clean_token(word)
            matched = False
            for lookahead in range(min(5, total_timed - word_idx)):
                curr_idx = word_idx + lookahead
                if clean_token(timed_words[curr_idx]["word"]) == cleaned_target:
                    word_idx = curr_idx
                    line_parts.append(f"{word}{timed_words[word_idx]['start']}{timed_words[word_idx]['end']}")
                    word_idx += 1
                    matched = True
                    break
            if not matched:
                if word_idx < total_timed:
                    line_parts.append(f"{word}{timed_words[word_idx]['start']}{timed_words[word_idx]['end']}")
                    word_idx += 1
                else:
                    line_parts.append(f"{word}()()")
        output_lines.append(" ".join(line_parts) + "nl")

    out_path = os.path.join(song_dir, "timestamped_lyrics.txt")
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(output_lines) + "\n")
    return True

# --- MODE 2: Linear Interpolation Filler ---
def mode_fill_linear(song_dir):
    empty_path = os.path.join(song_dir, "filled_lyrics.txt")
    if not os.path.exists(empty_path):
        empty_path = os.path.join(song_dir, "applet_lyrics.txt")
    
    if not os.path.exists(empty_path):
        print(f"Skipping {os.path.basename(song_dir)}: missing filled_lyrics.txt/applet_lyrics.txt")
        return False

    with open(empty_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    last_known_time = 0.0
    processed_lines = []
    token_pattern = re.compile(r'([^\s(]+)\(([^)]*)\)\(([^)]*)\)')

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        has_nl = stripped.endswith("nl")
        if has_nl:
            stripped = stripped[:-2].strip()

        matches = list(token_pattern.finditer(line))
        if not matches:
            processed_lines.append(line.rstrip('\r\n'))
            continue

        line_tokens = []
        for m in matches:
            word = m.group(1)
            start = float(m.group(2)) if m.group(2).strip() else None
            end = float(m.group(3)) if m.group(3).strip() else None
            line_tokens.append({'word': word, 'start': start, 'end': end, 'span': m.span()})

        segments, current_segment = [], []
        for token in line_tokens:
            current_segment.append(token)
            if token['end'] is not None:
                segments.append(current_segment)
                current_segment = []
        if current_segment:
            segments.append(current_segment)

        for segment in segments:
            start_anchor = segment[0]['start'] if segment[0]['start'] is not None else last_known_time
            end_anchor = segment[-1]['end'] if segment[-1]['end'] is not None else start_anchor + len(segment) * 2.0

            total_weight = sum([len(t['word']) + 1 for t in segment]) + (len(segment) - 1)
            duration = end_anchor - start_anchor
            
            if total_weight > 0 and duration > 0:
                unit_time = duration / total_weight
                curr_time = start_anchor
                for idx, token in enumerate(segment):
                    w_dur = (len(token['word']) + 1) * unit_time
                    if token['start'] is None:
                        token['start'] = round(curr_time, 3)
                    if token['end'] is None:
                        token['end'] = round(curr_time + w_dur, 3)
                    curr_time += w_dur + unit_time

            last_known_time = end_anchor

        rebuilt_line = ""
        last_idx = 0
        for span, token in {t['span']: t for t in line_tokens}.items():
            rebuilt_line += line[last_idx:span[0]]
            s_str = f"({token['start']:.3f})" if token['start'] is not None else "()"
            e_str = f"({token['end']:.3f})" if token['end'] is not None else "()"
            rebuilt_line += f"{token['word']}{s_str}{e_str}"
            last_idx = span[1]

        rebuilt_line += line[last_idx:].rstrip('\r\n')
        if has_nl and not rebuilt_line.endswith("nl"):
            rebuilt_line += "nl"
        processed_lines.append(rebuilt_line)

    out_path = os.path.join(song_dir, "timestamped_lyrics.txt")
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(processed_lines) + "\n")
    return True

# --- MODE 3: Create Empty Blueprint ---
def mode_starter(song_dir):
    lyrics_path = os.path.join(song_dir, "lyrics.txt")
    if not os.path.exists(lyrics_path):
        return False

    with open(lyrics_path, 'r', encoding='utf-8') as f:
        raw_lines = [l.strip() for l in f if l.strip()]

    output_lines = [" ".join([f"{token}()()" for token in line.split()]) + "nl" for line in raw_lines]
    out_path = os.path.join(song_dir, "timestamped_lyrics.txt")
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(output_lines) + "\n")
    return True

# --- MODE 4: Combine Timestamps Helper Function ---
def mode_combine(song_dir):
    # Place logic here to merge primary and secondary sources
    print(f"Combine mode executed for: {song_dir}")
    return True

# --- PROCESSOR ---
def process_folder(folder_path, mode):
    modes = {
        "align_json": mode_align_json,
        "fill_linear": mode_fill_linear,
        "starter": mode_starter,
        "combine": mode_combine
    }
    if mode in modes:
        success = modes[mode](folder_path)
        if success:
            print(f"[{mode}] Output generated -> {os.path.join(folder_path, 'timestamped_lyrics.txt')}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Timestamped Lyrics Generator")
    parser.add_argument("--mode", choices=["align_json", "fill_linear", "starter", "combine"], default="align_json")
    parser.add_argument("--folder", type=str, help="Path to single song folder")
    args = parser.parse_args()

    if args.folder:
        process_folder(args.folder, args.mode)
    else:
        for item in os.listdir(DEFAULT_ROOT):
            song_path = os.path.join(DEFAULT_ROOT, item)
            if os.path.isdir(song_path):
                process_folder(song_path, args.mode)