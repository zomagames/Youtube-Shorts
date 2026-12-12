@echo off
REM Leave this window open: it checks every 10 minutes for a new video job and animates it.
cd /d %~dp0
call venv\Scripts\activate.bat
python animate.py --loop
pause
