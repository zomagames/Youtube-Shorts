@echo off
REM Same as run.bat, but turns the PC off 2 minutes after the job is finished and pushed.
cd /d %~dp0
call venv\Scripts\activate.bat
python animate.py --loop --shutdown
pause
