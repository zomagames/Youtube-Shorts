# Local AI video (runs on your Windows PC)

GitHub writes the script, voice and first-frame images. This PC turns every image into a moving clip with
Stable Video Diffusion. GitHub then builds and uploads the Short. No secrets are stored on your PC.

## One-time setup
1. Install: `winget install Git.Git` and `winget install Gyan.FFmpeg` and `winget install Python.Python.3.12` (PyTorch does not support very new Python versions, so 3.12 is installed next to yours). Open a NEW terminal after.
2. Accept the video model licence (free): https://huggingface.co/stabilityai/stable-video-diffusion-img2vid-xt  -> "Agree and access repository".
3. Download this repo (`git clone https://github.com/zomagames/Youtube-Shorts.git`), open the `local` folder, double click `setup.bat`.
   It asks for a Hugging Face token (huggingface.co/settings/tokens, type Read).
4. The first push asks you to sign in to GitHub in the browser (the account that owns the repo).

## Every day
Double click `run.bat` and leave it open. When GitHub has a new job it animates it (about 30-80 minutes) and pushes the clips.
