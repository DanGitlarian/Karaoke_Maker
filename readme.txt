***OPEN APPLET***
Karaoke_Maker.exe   (first time: install.bat - choose Light on a weak PC)
start.bat does the same, with a console window that shows errors

***FAST WAY***
Creator tab: type "Artist - Song" or paste a YouTube link, press Download & Auto-Build.
Gets the video + lyrics, separates vocals and times the words. Then fix what is off in the editor.
Pipeline - for a song you already have: open it, tick the steps you want, press Run ticked steps.
A check mark = this song already has it, and it is skipped. Click a step's name to run only that one. All songs = every song folder.
Manual way below, if something is not found:

***MUSIC VIDEO***
Download music video - ytdlp or [something like https://www.snapyt.app] - this step often gets patched

***SUBTITLES***
Download subtitle (Lyrics) file .srt [https://downsub.com]
Worse option (Genius and copy paste into lyrics.txt)

***Applet***
Put into folder with video renamed to song_video.mp4
Lyrics Sourcers (Top left in applet)
SRT to Line Lyrics
Fill Lines(Top Middle) - this turns the lyrics in each line to be a partial length based on the number of letter in the word.
Apply notepad changes (Top Right)




***Editor panel - Bottom + Right***
***POST EDITING***
Section 0 : Video - with time, repeat, volume
Section 1 : Line Editing
Section 2 : Word Editing
Section 3 : Playhead/bookmark
Section 4 : Timing
!Section 5 : Save! - Most important / complex

**Duets / several singers**
Buttons "Singer: 1 2 Both Side 3 4 None" above the notepad. Select lines in the notepad (or just use the current line) and press one.
1 = left, blue.  2 = right, green.  Both = harmony, middle, yellow.  Side = inserts like (Turn around), own row on the side.
No tag = lead singer, middle, yellow. Lines in (brackets) from the internet become Side by themselves.
Find singers (Lyrics Sources tab) - tags the lines by itself, from lyrics videos that name the singers. Check the lines it lists in the log.
From Genius page - most exact: open the song on genius.com, Ctrl+A, Ctrl+C, then press the button.
Move - gives all lines of one singer, or lines from - to, to another singer (for instance all of 1 become 4).
Scissors - splits the line before the selected word, for when the other singer takes over halfway.

**Lyrics settings** (Lyrics Sources tab)
Opens in place of the notepad: font, size, outline, height, colours, singer colours and sides, and
Shift lyrics - shows all lyrics a bit earlier (-) or later (+) without changing the saved times.
Saved per song. "Use for all songs" makes it the default.

**Section 0 - Video**
Video with subtitles
Play/Pause
!Repeat checkmark - does repetition on song/ line / word 
Volume
Small video (top) - shrinks the video to the top so lyrics are separate from text in the video. Saved per song, also used when rendering.
Cut bars (top) - removes black bars that are part of the video itself. On by default, saved per song.

**Section 1 - Line Editing**
Start line, end line - set Playhead at the start / end of line respectively. (Doesn't play well with STT)
Line Selection - Drop down menu with all lines
Prev and Next - change line selection by +-1 respectively. (Doesn't play well with STT)
!Play line - Sets playhead to start of the line and plays (according to written timing). If Repeat is on in section 0, repeats line over and over.

**Section 2 - Word Editing**
Start word, End word - set Playhead at the start / end of word respectively. (Doesn't play well with STT)
Word Selection - Drop down menu with all words inside of line
Next word - goes to the next word. (Doesn't play well with STT)
!Play words - Sets playhead to start of the word and plays (according to written timing). If Repeat is on in section 0, repeats word over and over.

**Section 3 : Playhead/bookmark**
-1s , +1s  - moves the current time by 1 seconds
<<, >> - moves the current time by 0.1 seconds, also gives you a preview of the sound currently happening.
mark - moves to bookmarked time
Bookmark(mark + time) - changes bookmark time

**Section 4 : Timing**
![] [] - Start and End boxes for timings - This effects what will get saved. !
Current / Curr - Sets the timing box above it to the current time.
<<>> <<>> - Changes the timing box above by 0.02 seconds - mainly useful for words.

**Section 5: Save!!!**
Line - if checkmarked, the saving is for lines SaveW becomes SaveL
Fill - if line is checked, this will fill up the words in the line based on the length of the word compared to the line duration.
SaveW or SaveL - saves word or line to the notepad.
!STT - STT follows the lines and words in the bottom along with the song. Good for orenting yourself, but good to turn off when editing
LET - loads up next word or line after previous one was saved.

