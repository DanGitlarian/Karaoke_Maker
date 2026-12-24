***OPEN APPLET***
start.bat   (first time: install.bat, then download_models.bat for the models)

***FAST WAY***
Creator tab: type "Artist - Song" or paste a YouTube link, press Download & Auto-Build.
Gets the video + lyrics, separates vocals and times the words. Then fix what is off in the editor.
Auto-time lyrics - redo the word timing for a song you already have (keeps a backup)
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

**Section 0 - Video**
Video with subtitles
Play/Pause
!Repeat checkmark - does repetition on song/ line / word 
Volume
Small video (top) - shrinks the video to the top so lyrics are separate from text in the video. Saved per song, also used when rendering.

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

