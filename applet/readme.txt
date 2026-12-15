# Karaoke Maker Applet Architecture & README

## Overarching Philosophy

The **Karaoke Maker Applet** is designed as a modular **GUI Control Hub & Alignment Workbench** built on top of `CustomTkinter` and `python-vlc`. Instead of performing heavy audio processing or Whisper AI transcribing directly within the main thread, the applet acts as an orchestrator:

1. **Automation Pipeline Execution:** It triggers external background scripts via subprocessing, keeping the interface responsive while executing long-running CLI tools.


2. **Data Normalization:** It standardizes varying timing format outputs (JSON, TXT, timestamped lines) into a unified internal format (`applet_lyrics.txt`).


3. **Interactive Inspection & Alignment:** It embeds a VLC media player alongside real-time line/word dropdown controls to allow fine-tuning of word timestamps.



---

## Visual UI Layout Diagram

```
+----------------------------------------------------------------------------------------------------+
|                                    KaraokeMakerApplet (main.py)                                    |
+--------------------------------------------------+-------------------------------------------------+
| LEFT CONTAINER (320px)                           | RIGHT PANEL (Flexible)                          |
|                                                  |                                                 |
| +----------------------------------------------+ | +---------------------------------------------+ |
| | Global Folder Selector                       | | | EditorPanel (editor_panel.py)              | |
| | [📁 Select Song Folder]                      | | |                                             | |
| | Selected Folder Label                        | | | - Header: Media Source Selectors & Speed    | |
| +----------------------------------------------+ | | - Embedded VLC Canvas Player                | |
| | Tabs: [ Creator ]  [ Lyrics Sources ]        | | | - Playback Transport Deck & Timeline        | |
| | +------------------------------------------+ | | - Real-Time Timing & Alignment Controls       | |
| | | Tab 1: CreatorPanel                      | | |   (Line & Word Dropdowns, Start/End, LET/STT) | |
| | | - Action 1: Separate Vocals              | | +---------------------------------------------+ |
| | | - Action 2: Transcribe Lyrics            | |                                                 |
| | | - Action 3: Align Lyrics                 | |                                                 |
| | | - Action 4: Organize Songs               | |                                                 |
| | | - Live Console Log Window                | |                                                 |
| | +------------------------------------------+ |                                                 |
| | | Tab 2: LyricsSourcePanel                 | |                                                 |
| | | - Source File Buttons (lyrics.txt,       | |                                                 |
| | |   vocal_chunks.json, vocals2.json, etc.)  | |                                                 |
| | | - [ Create / Overwrite applet_lyrics.txt]| |                                                 |
| | +------------------------------------------+ |                                                 |
| +----------------------------------------------+ |                                                 |
+--------------------------------------------------+-------------------------------------------------+

```

---

## File Breakdown & Responsibilities

### Core Application & GUI Shell

* **`main.py`**

* **Role:** The application entry point and root window (`ctk.CTk`).


* **Function:** Mounts the global **Folder Selector** at the top of the left column. It routes folder selection updates down to `LyricsSourcePanel` and `EditorPanel`.




* **`creator_panel.py`**

* **Role:** The action menu for launching batch creation pipeline tasks.


* **Function:** Renders execution buttons for separate stages and streams continuous CLI output into an embedded `CTkTextbox` console log window.




* **`lyrics_source_panel.py`**

* **Role:** The source inspector and converter launcher.


* **Function:** Scans the active song directory for generated lyric files (`lyrics.txt`, `vocal_chunks.json`, `vocals2.json`, `subtitles.txt`, `timestamped_lyrics.txt`). Available files turn **Green**, missing ones turn **Red**. Clicking **Create main lyrics file** converts the selected source into `applet_lyrics.txt`.




* **`editor_panel.py`**

* **Role:** Interactive playback preview & real-time word alignment editor.


* **Function:** Integrates a native VLC instance (`python-vlc`) embedded onto a `tkinter.Canvas`. Loads media items (`song_video.mp4`, `vocals.wav`, etc.), parses `applet_lyrics.txt`, provides fine-grained timing adjusters, and features **STT** (Scroll Through Time) and **LET** (Last Ending Time) convenience controls.





---

### Utility & Backend Components

* **`script_runner.py`**

* **Role:** Asynchronous background subprocess runner.


* **Function:** Spawns external Python scripts located in `..\scripts` using `threading.Thread` and `subprocess.Popen`. Reads `stdout` line-by-line and streams it back to the `CreatorPanel` log window without freezing the Tkinter GUI thread.




* **`filled_lyrics_handler.py`**

* **Role:** Data parser and normalizer.


* **Function:** Converts JSON structures (`vocal_chunks.json`, `vocals2.json`) or timestamped text files into the standard `applet_lyrics.txt` format (`Word(start)(end) nl`). Also parses this format into memory objects for `EditorPanel`.




* **`audio_visualizer.py`**

* **Role:** Amplitude peak meter component.


* **Function:** Loads raw audio sample data directly from `vocals.wav` and renders a dynamic volume percentage bar on a canvas corresponding to playback timestamps.




* **`ui_components.py`**

* **Role:** Reusable UI elements.


* **Function:** Provides lightweight hover tooltips (`ToolTip`) attached to widgets for contextual instructions.




* **`karaoke_app.py`**

* **Role:** Legacy monolithic prototype.


* **Note:** Retained for reference; superseded by the modular panel architecture (`main.py`, `editor_panel.py`, `creator_panel.py`, etc.).





---

## Pipeline Script Integration (`..\scripts` Folder)

The `CreatorPanel` triggers external scripts inside `..\scripts` using `ScriptRunner`:

| UI Button in `CreatorPanel` | Script Called in `..\scripts` | Function / Purpose |
| --- | --- | --- |
| **1. Separate Vocals** | `separator.py`<br> | Extracts vocal tracks (`vocals.wav`) and instrumental tracks from the source song audio. |
| **2. Transcribe Lyrics** | `transcribe_lyrics.py`<br> | Runs Whisper / WhisperX model engines against `vocals.wav` to create raw or forced transcription files (`vocals2.json` / `vocal_chunks.json`). |
| **3. Align Lyrics** | `timestamp_starter.py`<br>

<br>→ `timestamp_filler.py`<br>

<br>→ `assign_lyrics.py`<br> | **Sequential Execution Chain:**<br>

<br>1. Prepares timestamp anchors.<br>

<br>2. Interpolates gap timings.<br>

<br>3. Assigns lyrics to precise audio alignments. |
| **4. Organize Songs** | `organize_songs.py`<br> | Cleans up workspace folders and organizes rendered outputs into dedicated song directories. |