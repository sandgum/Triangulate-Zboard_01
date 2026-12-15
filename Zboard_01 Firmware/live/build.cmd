@echo off
setlocal
cd /d "%~dp0"
if not defined VSCMD_VER call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 exit /b 1
cl /nologo /O2 /MT /fp:fast /arch:AVX2 /std:c11 /DSTEM_STEADY /DSTEM_KARAOKE /DSTEM_DELAYED /DSTEM_REFINED /c separator.c || exit /b 1
cl /nologo /O2 /MT /EHsc /DSTEM_STEADY /DSTEM_KARAOKE /DSTEM_DELAYED /DSTEM_REFINED /std:c++17 /utf-8 /DUNICODE /D_UNICODE %1.cpp separator.obj ole32.lib mmdevapi.lib avrt.lib uuid.lib user32.lib gdi32.lib gdiplus.lib comctl32.lib shell32.lib /Fe:%1.exe
