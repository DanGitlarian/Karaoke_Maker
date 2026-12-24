import os
import re
import json
import shutil
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from lyric_sources import clean_words, make_line
import singers


class FilledLyricsHandler:
    @staticmethod
    def _srt_timestamp_to_seconds(ts_str):
        """Converts SRT timestamp '00:00:02,066' to float seconds '2.066'."""
        try:
            ts_str = ts_str.strip().replace(',', '.')
            parts = ts_str.split(':')
            if len(parts) == 3:
                hours = float(parts[0])
                minutes = float(parts[1])
                seconds = float(parts[2])
                total = hours * 3600 + minutes * 60 + seconds
                return round(total, 3)
        except Exception:
            pass
        return None

    @classmethod
    def _convert_srt_to_line_lyrics(cls, source_path, target_path):
        """Parses SRT subtitle entries and formats line-level timestamps into line_lyrics.txt."""
        try:
            with open(source_path, "r", encoding="utf-8") as f:
                content = f.read()

            blocks = re.split(r'\n\s*\n', content)
            out_lines = []
            time_pattern = re.compile(r'(\d{2}:\d{2}:\d{2}[\,\.]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[\,\.]\d{3})')

            for block in blocks:
                lines = [l.strip() for l in block.splitlines() if l.strip()]
                if not lines:
                    continue

                time_match = None
                text_lines = []
                for line in lines:
                    match = time_pattern.search(line)
                    if match:
                        time_match = match
                    elif not line.isdigit():
                        cleaned_line = re.sub(r'^[-\s♪]+|[♪\s]+$', '', line).strip()
                        if cleaned_line:
                            text_lines.append(cleaned_line)

                if time_match and text_lines:
                    start_sec = cls._srt_timestamp_to_seconds(time_match.group(1))
                    end_sec = cls._srt_timestamp_to_seconds(time_match.group(2))

                    start_str = f"{start_sec:g}" if start_sec is not None else ""
                    end_str = f"{end_sec:g}" if end_sec is not None else ""

                    full_text = " ".join(text_lines)
                    words = clean_words(full_text)   # brackets would break word(start)(end)
                    if not words:
                        continue

                    formatted_words = []
                    for idx, w in enumerate(words):
                        w_start = start_str if idx == 0 else ""
                        w_end = end_str if idx == len(words) - 1 else ""
                        formatted_words.append(f"{w}({w_start})({w_end})")

                    out_lines.append(singers.prefix(make_line(full_text)["singer"]) + " ".join(formatted_words) + "nl")

            with open(target_path, "w", encoding="utf-8") as f:
                f.write("\n".join(out_lines) + "\n")
            return True

        except Exception as e:
            print(f"Error converting SRT {source_path}: {e}")
            return False

    @classmethod
    def convert_to_applet_lyrics(cls, source_path, target_path):
        """Reads source file (JSON, SRT, or TXT) and formats it into intermediate or applet lyrics files."""
        if not os.path.exists(source_path):
            return False

        ext = os.path.splitext(source_path)[1].lower()

        if ext == ".srt":
            return cls._convert_srt_to_line_lyrics(source_path, target_path)

        if ext == ".json":
            try:
                with open(source_path, "r", encoding="utf-8") as f:
                    data = json.load(f)

                out_lines = []
                lines_list = (
                    data.get("lines") or data.get("segments") or []
                    if isinstance(data, dict)
                    else (data if isinstance(data, list) else [])
                )

                for line_entry in lines_list:
                    words = line_entry.get("words", []) if isinstance(line_entry, dict) else []
                    word_strs = []

                    for w in words:
                        w_text = w.get("word", "").strip()
                        if not w_text:
                            continue

                        start_val = w.get("start")
                        end_val = w.get("end")

                        s_str = f"{start_val:.3f}".rstrip('0').rstrip('.') if start_val is not None else ""
                        e_str = f"{end_val:.3f}".rstrip('0').rstrip('.') if end_val is not None else ""

                        word_strs.append(f"{w_text}({s_str})({e_str})")

                    if word_strs:
                        out_lines.append(" ".join(word_strs) + "nl")
                    else:
                        out_lines.append("")

                with open(target_path, "w", encoding="utf-8") as f:
                    f.write("\n".join(out_lines) + "\n")
                return True

            except Exception as e:
                print(f"Error converting JSON {source_path}: {e}")
                return False

        else:
            try:
                with open(source_path, "r", encoding="utf-8") as f:
                    content = f.read()

                if "()()" in content or re.search(r'\(\d+(\.\d+)?\)\(\d+(\.\d+)?\)', content):
                    shutil.copyfile(source_path, target_path)
                    return True

                lines = content.splitlines()
                out_lines = []
                for line in lines:
                    line_str = line.strip()
                    if not line_str:
                        out_lines.append("")
                        continue

                    singer, line_str = singers.split_tag(line_str)
                    words = line_str.split()
                    word_strs = [f"{w}()()" for w in words]
                    out_lines.append(singers.prefix(singer) + " ".join(word_strs) + "nl")

                with open(target_path, "w", encoding="utf-8") as f:
                    f.write("\n".join(out_lines) + "\n")
                return True

            except Exception as e:
                print(f"Error converting TXT {source_path}: {e}")
                return False

    @staticmethod
    def parse_filled_lyrics(filepath):
        """Parses word timestamps from applet_lyrics.txt into logical lines."""
        if not os.path.exists(filepath):
            return []

        lines = []
        token_pattern = re.compile(r'([^\s\(\)]+)?\(([0-9\.]*)\)\(([0-9\.]*)\)')

        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()

        raw_lines = content.splitlines()
        for raw_line in raw_lines:
            singer, raw_line = singers.split_tag(raw_line)
            tokens = token_pattern.findall(raw_line)
            line_words = singers.Line()
            line_words.singer = singer
            for word_text, start, end in tokens:
                line_words.append({
                    "word": word_text.strip() if word_text else "",
                    "start": float(start) if start else None,
                    "end": float(end) if end else None
                })
            if line_words:
                lines.append(line_words)

        return lines

    @staticmethod
    def save_filled_lyrics(filepath, lines_data):
        """Saves edited line structures back into applet_lyrics.txt format."""
        out_lines = []
        for line in lines_data:
            word_strs = []
            for w in line:
                s_str = f"{w['start']:.3f}".rstrip('0').rstrip('.') if w.get('start') is not None else ""
                e_str = f"{w['end']:.3f}".rstrip('0').rstrip('.') if w.get('end') is not None else ""
                word_strs.append(f"{w['word']}({s_str})({e_str})")
            tag = singers.prefix(getattr(line, "singer", None))
            out_lines.append(tag + " ".join(word_strs) + "nl" if word_strs else "")

        with open(filepath, 'w', encoding='utf-8') as f:
            f.write("\n".join(out_lines) + "\n")

    @classmethod
    def cut_lyrics_start(cls, song_folder, cut_seconds):
        """Shifts all timestamps in applet_lyrics.txt back by cut_seconds without using regex."""
        if not song_folder or not os.path.exists(song_folder):
            return False, f"Folder does not exist: {song_folder}"

        applet_path = os.path.join(song_folder, "applet_lyrics.txt")
        if not os.path.exists(applet_path):
            return False, f"applet_lyrics.txt not found in {song_folder}"

        with open(applet_path, "r", encoding="utf-8") as f:
            lines = f.readlines()

        new_lines = []
        cut_sec_float = float(cut_seconds)

        for line in lines:
            # Split line by '(' to isolate numbers inside parentheses
            parts = line.split("(")
            reconstructed_line = parts[0]

            for part in parts[1:]:
                if ")" in part:
                    num_str, rest = part.split(")", 1)
                    try:
                        val = float(num_str.strip())
                        if val > 0:
                            # Subtract cut seconds (e.g. 28.92 - 20.0 = 8.92)
                            new_val = max(0.0, val - cut_sec_float)
                            reconstructed_line += f"({round(new_val, 3):g}){rest}"
                        else:
                            reconstructed_line += f"({num_str}){rest}"
                    except ValueError:
                        reconstructed_line += f"({num_str}){rest}"
                else:
                    reconstructed_line += "(" + part

            new_lines.append(reconstructed_line)

        # Drop leading lines that contain no positive timestamps or only zero timestamps
        first_valid_index = 0
        for i, line in enumerate(new_lines):
            # Check if line has any timestamp greater than 0
            has_positive_time = False
            for chunk in line.split("(")[1:]:
                if ")" in chunk:
                    val_str = chunk.split(")")[0]
                    try:
                        if float(val_str) > 0:
                            has_positive_time = True
                            break
                    except ValueError:
                        pass
            if has_positive_time:
                first_valid_index = i
                break

        final_content = "".join(new_lines[first_valid_index:])

        with open(applet_path, "w", encoding="utf-8") as f:
            f.write(final_content)

        return True, f"Trimmed {cut_seconds}s from applet_lyrics.txt"