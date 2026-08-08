# Deploying to the Web (Render — free)

This turns your local Flask app into a live website with a real URL,
using [Render](https://render.com)'s free tier. Render was chosen because
it needs zero config beyond what's already in this repo (`Procfile`,
`requirements.txt`), auto-deploys on every git push, and gives you free
HTTPS.

> Alternative: **Railway** (railway.com) works almost identically —
> connect the repo, it auto-detects Python + the Procfile, and you set the
> same `GEMINI_API_KEY` environment variable. Use whichever you prefer.

## 1. Push the project to GitHub

```bash
cd classroom-assistant
git init
git add .
git commit -m "Initial commit"
```

Create a new empty repo on GitHub (github.com/new), then:

```bash
git remote add origin https://github.com/<your-username>/<repo-name>.git
git branch -M main
git push -u origin main
```

## 2. Create the Render web service

1. Go to https://render.com and sign up / log in (free, no card required for the free tier).
2. Click **New +** → **Web Service**.
3. Connect your GitHub account and select the repo you just pushed.
4. Render should auto-detect Python. Set these if it doesn't:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn app:app --workers 2 --bind 0.0.0.0:$PORT`
     (this matches the included `Procfile`, so Render may pick it up automatically)
5. Choose the **Free** instance type.

## 3. Add your Gemini API key

Still on the Render service setup page (or afterwards under **Environment**):

- Key: `GEMINI_API_KEY`
- Value: your key from https://aistudio.google.com/app/apikey

Click **Create Web Service**. Render will build and deploy — this takes
a couple of minutes on the first deploy.

## 4. Open your live site

Render gives you a URL like:

```
https://classroom-assistant.onrender.com
```

That's it — that URL is now a real, publicly accessible website. Share it
with students; every push to `main` on GitHub will auto-redeploy it.

## Things to know about the free tier

- **Cold starts:** free Render services spin down after ~15 minutes of no
  traffic and take ~30-50 seconds to wake back up on the next request.
  Fine for a classroom tool used at scheduled times; not ideal if you need
  it instantly available 24/7 (paid tier removes this).
- **Live captions still run in the student's browser** (Web Speech API) —
  hosting doesn't change that part, it just makes the page reachable from
  anywhere instead of only `localhost`.
- **Audio file upload (`/api/transcribe-file`) needs `ffmpeg`** for
  non-WAV files. Render's default Python environment doesn't include it.
  If you need that feature live, either: only accept `.wav` uploads, or
  add a `render.yaml`/Dockerfile that installs `ffmpeg` via apt — ask me
  if you want this set up.
- **No database is used**, so there's nothing to lose on restarts —
  transcripts live in the browser tab, not on the server.
- **Add authentication before real classroom use** — right now anyone
  with the URL can use the app and consume your Gemini quota.

## Custom domain (optional)

Render's free tier supports custom domains. Under the service →
**Settings** → **Custom Domain**, add your domain and point its DNS
(a CNAME record) at the Render URL it gives you.
