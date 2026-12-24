"""WhisperX transcription and per-line alignment, used by time_lyrics.py."""
import os
os.environ["TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD"] = "1"

import numpy as np
import torch
import torchaudio

np.NaN = np.nan
if not hasattr(torchaudio, "AudioMetaData"):
    import torchaudio.backend.common
    torchaudio.AudioMetaData = torchaudio.backend.common.AudioMetaData
_original_load = torch.load
torch.load = lambda *args, **kwargs: _original_load(*args, **{**kwargs, "weights_only": False})

import whisperx
from km_config import WHISPER_MODEL_DIR

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
RATE = 16000


def _words(result, offset=0.0):
    return [(w["word"], w["start"] + offset, w["end"] + offset)
            for w in result["word_segments"] if "start" in w and "end" in w and any(c.isalnum() for c in w["word"])]


def _align_model():
    return whisperx.load_align_model(language_code="en", device=DEVICE)


def transcribe(audio):
    """-> [(word, start, end), ...] in WhisperX's own words"""
    if not os.path.exists(os.path.join(WHISPER_MODEL_DIR, "model.bin")):
        raise RuntimeError("The Whisper model is missing. Get it with download_models.bat (whisper).")
    model = whisperx.load_model(WHISPER_MODEL_DIR, DEVICE, language="en",
                                compute_type="float16" if DEVICE == "cuda" else "int8")
    segments = model.transcribe(audio, batch_size=8, language="en")["segments"]
    del model
    torch.cuda.empty_cache()
    return _words(whisperx.align(segments, *_align_model(), audio, DEVICE))


def align_lines(audio, lines):
    """Aligns every line inside its own start/end. -> one [(word, start, end)] list per line"""
    model, meta = _align_model()
    out = []
    for line in lines:
        start = max(0.0, line["start"] - 0.05)
        clip = audio[int(start * RATE):int((line["end"] + 0.05) * RATE)]
        try:
            seg = [{"start": 0.0, "end": len(clip) / RATE, "text": " ".join(line["words"])}]
            out.append(_words(whisperx.align(seg, model, meta, clip, DEVICE), start))
        except Exception:
            out.append([])      # interpolated later
    return out
