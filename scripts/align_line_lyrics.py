from km_config import SONGS_INPUT
import os
os.environ["TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD"] = "1"

import re
import singers
import gc
import sys
import torch
import numpy as np
import torchaudio
import whisperx

# --- COMPATIBILITY HACKS ---
np.NaN = np.nan 
if not hasattr(torchaudio, 'AudioMetaData'):
    import torchaudio.backend.common
    torchaudio.AudioMetaData = torchaudio.backend.common.AudioMetaData

_original_load = torch.load
torch.load = lambda *args, **kwargs: _original_load(*args, {**kwargs, "weights_only": False})

# --- CONFIGURATION ---
ROOT_DIR = SONGS_INPUT
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
BUFFER_SEC = 0.01  # small buffer before and after line bounds
SAMPLE_RATE = 16000

def parse_line_lyrics(line_lyrics_path):
    """Parses line_lyrics.txt into line items with line-level boundary timestamps."""
    token_pattern = re.compile(r'([^\s\(\)]+)?\(([0-9\.]*)\)\(([0-9\.]*)\)')
    lines_data = []

    with open(line_lyrics_path, 'r', encoding='utf-8') as f:
        raw_lines = f.read().splitlines()

    for line in raw_lines:
        line_str = re.sub(r'nl\s*$', '', line).strip()   # only the marker, not the 'nl' in 'only'
        if not line_str:
            lines_data.append(None)
            continue

        singer, line_str = singers.split_tag(line_str)
        tokens = token_pattern.findall(line_str)
        if not tokens:
            continue

        words = []
        start_time = None
        end_time = None

        for idx, (word, start, end) in enumerate(tokens):
            if word:
                words.append(word.strip())
            if idx == 0 and start:
                start_time = float(start)
            if idx == len(tokens) - 1 and end:
                end_time = float(end)

        lines_data.append({
            "start": start_time,
            "end": end_time,
            "raw_text": " ".join(words),
            "words": words,
            "singer": singer
        })

    return lines_data

def process_single_folder(folder_path, align_model=None, align_metadata=None):
    """Processes word alignment for a single song folder and outputs aligned_lyrics.txt."""
    line_lyrics_path = os.path.join(folder_path, "line_lyrics.txt")
    vocal_path = os.path.join(folder_path, "vocals.wav")
    output_aligned_path = os.path.join(folder_path, "aligned_lyrics.txt")

    if not os.path.exists(line_lyrics_path):
        print(f"Error: Could not find 'line_lyrics.txt' in {folder_path}")
        return False

    if not os.path.exists(vocal_path):
        print(f"Error: Could not find 'vocals.wav' in {folder_path}")
        return False

    # Load alignment model locally if not passed from caller
    model_loaded_here = False
    if align_model is None or align_metadata is None:
        align_model, align_metadata = whisperx.load_align_model(
            language_code="en", device=DEVICE
        )
        model_loaded_here = True

    print(f"\nAligning lyrics for single folder: {folder_path}")
    
    audio_full = whisperx.load_audio(vocal_path)
    audio_duration = len(audio_full) / SAMPLE_RATE

    parsed_lines = parse_line_lyrics(line_lyrics_path)
    output_lines = []

    for line_item in parsed_lines:
        if line_item is None or not line_item["words"]:
            output_lines.append("")
            continue

        line_start = line_item["start"]
        line_end = line_item["end"]
        raw_text = line_item["raw_text"]

        if line_start is None:
            line_start = 0.0
        if line_end is None:
            line_end = audio_duration

        buf_start = max(0.0, line_start - BUFFER_SEC)
        buf_end = min(audio_duration, line_end + BUFFER_SEC)

        start_sample = int(buf_start * SAMPLE_RATE)
        end_sample = int(buf_end * SAMPLE_RATE)
        audio_segment = audio_full[start_sample:end_sample]

        segment_duration = (end_sample - start_sample) / SAMPLE_RATE

        segments = [{
            "start": 0.0,
            "end": segment_duration,
            "text": raw_text
        }]

        try:
            alignment_result = whisperx.align(
                segments,
                align_model,
                align_metadata,
                audio_segment,
                DEVICE,
                return_char_alignments=False
            )

            word_segments = alignment_result.get("word_segments", [])
            formatted_words = []
            num_words = len(line_item["words"])
            step = (line_end - line_start) / max(num_words, 1)

            next_ws = 0     # keeps repeated words apart
            for idx, orig_word in enumerate(line_item["words"]):
                matched = None
                for ws_idx in range(next_ws, len(word_segments)):
                    ws = word_segments[ws_idx]
                    if ws.get("word", "").strip().lower() == orig_word.strip().lower():
                        matched = ws
                        next_ws = ws_idx + 1
                        break

                if matched and "start" in matched and "end" in matched:
                    g_start = round(buf_start + matched["start"], 3)
                    g_end = round(buf_start + matched["end"], 3)
                else:
                    g_start = round(line_start + (idx * step), 3)
                    g_end = round(line_start + ((idx + 1) * step), 3)

                formatted_words.append(f"{orig_word}({g_start})({g_end})")

            output_lines.append(singers.prefix(line_item["singer"]) + " ".join(formatted_words) + "nl")

        except Exception as e:
            print(f"Warning: Failed aligning line '{raw_text}': {e}")
            formatted_words = []
            num_words = len(line_item["words"])
            step = (line_end - line_start) / max(num_words, 1)

            for idx, orig_word in enumerate(line_item["words"]):
                g_start = round(line_start + (idx * step), 3)
                g_end = round(line_start + ((idx + 1) * step), 3)
                formatted_words.append(f"{orig_word}({g_start})({g_end})")

            output_lines.append(singers.prefix(line_item["singer"]) + " ".join(formatted_words) + "nl")

    # Save output specifically to aligned_lyrics.txt
    with open(output_aligned_path, "w", encoding="utf-8") as f:
        f.write("\n".join(output_lines) + "\n")

    print(f"Successfully generated: {output_aligned_path}")

    if model_loaded_here:
        del align_model
        gc.collect()
        torch.cuda.empty_cache()

    return True

if __name__ == "__main__":
    if len(sys.argv) > 1:
        target_folder = sys.argv[1]
        process_single_folder(target_folder)
    else:
        # Fallback bulk execution if run directly without arguments
        if os.path.exists(ROOT_DIR):
            align_model, align_metadata = whisperx.load_align_model(language_code="en", device=DEVICE)
            for folder in os.listdir(ROOT_DIR):
                full_p = os.path.join(ROOT_DIR, folder)
                if os.path.isdir(full_p):
                    process_single_folder(full_p, align_model, align_metadata)
            del align_model
            gc.collect()
            torch.cuda.empty_cache()