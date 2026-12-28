@echo off
rem Builds ..\Karaoke_Maker.exe with the C# compiler that is part of Windows.
cd /d "%~dp0"
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /optimize /win32icon:karaoke.ico /r:System.Windows.Forms.dll /out:..\Karaoke_Maker.exe Karaoke_Maker.cs
if errorlevel 1 pause
