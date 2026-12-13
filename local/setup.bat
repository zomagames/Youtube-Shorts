@echo off
REM One-time setup on your Windows PC. Needs: Python 3.10+, Git, ffmpeg (all installable with winget).
cd /d %~dp0
echo Starting setup. This window stays open when it finishes or fails.
where git >nul 2>nul || (echo Git is missing. Run:  winget install Git.Git   then open a NEW terminal and run this again. & pause & exit /b 1)
where ffmpeg >nul 2>nul || (echo ffmpeg is missing. Run:  winget install Gyan.FFmpeg   then open a NEW terminal and run this again. & pause & exit /b 1)
py -3.12 --version >nul 2>nul || (echo Python 3.12 is missing. Run:  winget install Python.Python.3.12   then open a NEW terminal and run this again. & pause & exit /b 1)
if exist venv rmdir /s /q venv
py -3.12 -m venv venv || pause & exit /b 1
call venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install torch==2.5.1 torchvision==0.20.1 --index-url https://download.pytorch.org/whl/cu121 || pause & exit /b 1
pip install "diffusers==0.31.0" "transformers==4.46.3" "huggingface_hub<0.26" accelerate pillow "numpy<2" || pause & exit /b 1
echo.
echo Now log in to Hugging Face (needed once to download the video model).
echo Create a token at https://huggingface.co/settings/tokens (type "Read") and paste it when asked.
huggingface-cli login
echo.
echo Setup finished. Next: run local\run.bat
pause
