import os
import wave
import tkinter as tk
import customtkinter as ctk

class VocalsVisualizer(ctk.CTkFrame):
    """Frame containing audio waveform level indicators for vocals.wav."""
    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, height=40, bg="#1e1e1e", highlightthickness=0)
        self.canvas.pack(fill="x", expand=True, padx=5, pady=5)
        self.audio_data = None
        self.sample_rate = 44100
        self.num_channels = 2

    def load_wav(self, wav_path):
        """Loads peak envelope data from a WAV file."""
        if not os.path.exists(wav_path):
            return
        try:
            with wave.open(wav_path, 'rb') as wf:
                self.sample_rate = wf.getframerate()
                self.num_channels = wf.getnchannels()
                frames = wf.readframes(wf.getnframes())
                # Extract amplitude samples
                import array
                raw_samples = array.array('h', frames)
                self.audio_data = raw_samples[::self.num_channels]  # Mono mix
        except Exception as e:
            print(f"Error loading WAV for visualizer: {e}")

    def update_meter(self, time_seconds):
        """Draws current volume level bar corresponding to the video timestamp."""
        self.canvas.delete("all")
        if not self.audio_data:
            return

        # Calculate current frame index based on playback position
        sample_idx = int(time_seconds * self.sample_rate)
        chunk_size = int(self.sample_rate * 0.05)  # 50ms chunk
        
        if sample_idx < len(self.audio_data):
            chunk = self.audio_data[sample_idx : sample_idx + chunk_size]
            if chunk:
                peak = max(abs(s) for s in chunk) / 32768.0  # Normalize 0.0 - 1.0
                
                # Draw level bar
                width = self.canvas.winfo_width()
                bar_width = int(width * peak)
                color = "#2fa572" if peak < 0.8 else "#e74c3c"
                
                self.canvas.create_rectangle(0, 5, bar_width, 35, fill=color, outline="")
                self.canvas.create_text(
                    width - 50, 20, 
                    text=f"{int(peak * 100)}%", 
                    fill="white", font=("Arial", 9, "bold")
                )