# NexxoCaps Shorts bot

Posts one 3D-style "interesting fact" YouTube Short per day, fully automatic, on GitHub Actions.

**Pipeline:** OpenRouter (free model) writes the script, then a second pass fact-checks it
→ edge-tts voice (free) → 6 AI images in 3D style (Cloudflare Workers AI, Pollinations as backup)
→ ffmpeg adds camera moves + word-by-word captions → upload to YouTube.

The visuals are animated stills (zoom/pan), not true AI video. Real AI animation can be added later.

## Setup (about 30 minutes, once)

### 1. GitHub repo
Create a new repo (public = unlimited Actions minutes; private = 2,000 free min/month, each run is roughly 5-10 min).
Upload everything in this folder, including the hidden `.github` folder.
The daily run commits `data/history.json`, which also stops GitHub from pausing the schedule after 60 idle days.

### 2. OpenRouter
Create a key at openrouter.ai. Free models (names ending in `:free`) cost nothing but are rate-limited.
Secret: `OPENROUTER_API_KEY`.
Free model names change. If runs fail with "All OpenRouter models failed", set a repository **variable**
(not secret) `OPENROUTER_MODELS` to a comma-separated list of current `:free` models from openrouter.ai/models.

### 3. Cloudflare images
Cloudflare dashboard → My Profile → API Tokens → Create token → template **Workers AI**.
Secrets: `CF_API_TOKEN` and `CF_ACCOUNT_ID` (the account id is on the dashboard home right sidebar).
Workers AI has a daily free allowance (see Cloudflare's Workers AI pricing page). If it runs out,
the bot falls back to Pollinations.

### 4. YouTube upload
1. console.cloud.google.com → new project → **APIs & Services → Library → YouTube Data API v3 → Enable**.
2. **OAuth consent screen** → External → fill the basics, add yourself as a test user, add the
   `youtube` and `youtube.upload` scopes. Then click **Publish app** (status "In production").
   If you leave it on "Testing", the token expires after 7 days and the bot stops.
3. **Credentials → Create credentials → OAuth client ID → Desktop app** → download the JSON as `client_secret.json`.
4. On your computer: `pip install google-auth-oauthlib`, then `python tools/get_refresh_token.py client_secret.json`.
   Sign in with the Google account that owns NexxoCaps and pick the NexxoCaps channel if asked.
   Google will warn the app is unverified: Advanced → continue.
5. Add the three printed values as secrets: `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`.

### Is the YouTube audit needed?
Probably not. Google's docs say uploads from unverified projects are not forced to private, and the default
quota allows about 6 uploads a day. But an older help article says new API projects can be locked to private.
Check the first real upload in YouTube Studio -> Content -> Visibility. If it says "Private" with a note about
an unverified API project, apply for the free "YouTube API Services - Audit and Quota Extension" form.
The test upload can be made safe: Actions -> Daily Short -> Run workflow -> action `post`, privacy `unlisted`.

### 5. First run
Actions tab → **Daily Short** → Run workflow → `dry-run`. Download the `short` artifact and watch it.
When it looks good, run `post` once, then leave it. It runs daily at 15:00 UTC (edit the cron in
`.github/workflows/daily.yml`).

## Daily use
- **Delete a bad one:** Run workflow → `delete-last`.
- **Delete and post a new one:** Run workflow → `repost`.
- Deleted topics stay in `data/history.json`, so they won't come back.

## Debugging
Every run saves 10-12 small preview frames, the caption file and the script to `previews/` in the repo,
so you can check how a video looks without downloading it. Dry runs also keep the full video as an Artifact for 3 days.

## Optional
- Background music: put royalty-free `.mp3` files in `assets/music/` (only music you have the rights to).
- Caption font: `fonts/Anton-Regular.ttf` (open licence, loaded automatically). Caption look is in `src/captions.py`.
- Different voice: set variable `EDGE_VOICE` (e.g. `en-GB-RyanNeural`) and `EDGE_RATE`.

## Known limits
- AI scripts can still get details wrong. The fact-check pass helps but is not perfect. Skim the channel regularly.
- YouTube may demonetize channels that look mass-produced. The bot marks videos as AI-generated (required disclosure).
- Tested here: the ffmpeg assembly and captions. Not tested here (no internet in the build sandbox):
  OpenRouter, edge-tts, Cloudflare, YouTube. Expect to fix small things on the first `dry-run`.
