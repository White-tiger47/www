# AI Classroom Accessibility Assistant

A Flask app that helps make lectures accessible in real time:

- **Live captions** — runs in the browser via the Web Speech API (free, no
  server round-trip, works continuously through a lecture). Best in
  Chrome or Edge.
- **Optional file transcription** — upload a recorded audio clip and it's
  transcribed server-side with Python's `speech_recognition` library
  (Google's free recognizer).
- **Summarize the lecture**, **translate captions**, **ask questions about
  the lecture**, and **auto-generate notes** — all powered by Google's
  free **Gemini API**.

## 1. Install dependencies

```bash
cd classroom-assistant
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

`pydub` (used for non-WAV file uploads) also needs `ffmpeg` installed on
your system:
- macOS: `brew install ffmpeg`
- Ubuntu/Debian: `sudo apt install ffmpeg`
- Windows: [download ffmpeg](https://ffmpeg.org/download.html) and add it to PATH

## 2. Get a free Gemini API key

1. Go to https://aistudio.google.com/app/apikey
2. Create a key (no cost — the free tier is generous enough for this app).
3. Set it as an environment variable:

```bash
export GEMINI_API_KEY="your-key-here"        # Windows: set GEMINI_API_KEY=your-key-here
```

## 3. Run it

```bash
python app.py
```

Open **http://localhost:5000**, click **Start Captioning**, and allow
microphone access when the browser prompts you.

## How it's put together

| Feature | How it works |
|---|---|
| Live captions | `SpeechRecognition` Web API in `static/script.js` — runs entirely client-side |
| Audio file transcription | `POST /api/transcribe-file` → Python `speech_recognition` + Google recognizer |
| Summary | `POST /api/summarize` → Gemini |
| Translation | `POST /api/translate` → Gemini |
| Q&A | `POST /api/ask` → Gemini, grounded in the transcript so far |
| Notes | `POST /api/notes` → Gemini, formatted as Markdown study notes |

## Notes & next steps

- The Web Speech API requires an internet connection and a supported
  browser (Chrome/Edge/Safari — Firefox support is limited).
- For production use with many concurrent students, consider swapping the
  live captioning for a server-side streaming STT (e.g. Google Cloud
  Speech-to-Text streaming, or Whisper) so it isn't tied to one browser tab.
- Right now translation works on the latest caption chunk — you could
  extend `/api/translate` to translate the whole transcript, or run it as
  a rolling window automatically.
- Add authentication before deploying this to a real classroom, since
  right now anyone with the URL can use it.
