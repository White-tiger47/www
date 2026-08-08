"""
AI Classroom Accessibility Assistant
=====================================
Flask backend that powers:
  - Live captioning (handled in-browser via the Web Speech API — free,
    real-time, no server round-trip needed for the live captions).
  - Optional server-side transcription of uploaded audio files, using
    Python's `speech_recognition` library (Google Web Speech free tier).
  - Lecture summarization, translation, Q&A, and note generation —
    all powered by Google's free Gemini API.

Setup
-----
1. pip install -r requirements.txt
2. Get a free Gemini API key: https://aistudio.google.com/app/apikey
3. export GEMINI_API_KEY="your-key-here"
4. python app.py
5. Open http://localhost:5000
"""

import io
import os
import re
from datetime import datetime

import requests
from flask import Flask, render_template, request, jsonify, send_file

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
# gemini-1.5-flash is fast, high free-tier quota — good fit for a live classroom tool.
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-1.5-flash")
GEMINI_URL = (
    f"https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
)


def call_gemini(prompt: str, temperature: float = 0.4) -> str:
    """Send a prompt to the Gemini API and return the text response."""
    if not GEMINI_API_KEY:
        raise RuntimeError(
            "GEMINI_API_KEY is not set. Get a free key at "
            "https://aistudio.google.com/app/apikey and export it as an "
            "environment variable before starting the server."
        )

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature},
    }
    resp = requests.post(GEMINI_URL, json=payload, timeout=60)
    resp.raise_for_status()
    data = resp.json()

    try:
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except (KeyError, IndexError):
        # Most common cause: safety block or empty candidate list.
        reason = data.get("promptFeedback", {}).get("blockReason", "unknown")
        raise RuntimeError(f"Gemini returned no usable content (reason: {reason})")


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------

@app.route("/")
def index():
    return render_template("index.html")


# --------------------------------------------------------------------------
# API: Summarize
# --------------------------------------------------------------------------

@app.route("/api/summarize", methods=["POST"])
def summarize():
    transcript = (request.json or {}).get("transcript", "").strip()
    if not transcript:
        return jsonify({"error": "No transcript provided."}), 400

    prompt = f"""You are an assistant that summarizes classroom lectures for
students, including students who use accessibility tools.

Summarize the following lecture transcript. Use:
- A 2-3 sentence overview at the top.
- Bullet points for the key ideas, in the order they were discussed.
- Plain, clear language.

Transcript:
\"\"\"{transcript}\"\"\"
"""
    try:
        summary = call_gemini(prompt, temperature=0.3)
        return jsonify({"summary": summary})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# --------------------------------------------------------------------------
# API: Translate
# --------------------------------------------------------------------------

@app.route("/api/translate", methods=["POST"])
def translate():
    body = request.json or {}
    text = body.get("text", "").strip()
    target_language = body.get("target_language", "").strip()

    if not text or not target_language:
        return jsonify({"error": "Both 'text' and 'target_language' are required."}), 400

    prompt = (
        f"Translate the following classroom caption text into {target_language}. "
        f"Keep it natural and preserve meaning. Return ONLY the translation, "
        f"nothing else.\n\nText:\n\"\"\"{text}\"\"\""
    )
    try:
        translated = call_gemini(prompt, temperature=0.2)
        return jsonify({"translated": translated})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# --------------------------------------------------------------------------
# API: Ask a question about the lecture
# --------------------------------------------------------------------------

@app.route("/api/ask", methods=["POST"])
def ask():
    body = request.json or {}
    transcript = body.get("transcript", "").strip()
    question = body.get("question", "").strip()

    if not question:
        return jsonify({"error": "No question provided."}), 400

    prompt = f"""You are a helpful teaching assistant for a live classroom.
A student is asking a question about the lecture that has been transcribed
so far. Answer using ONLY information from the transcript when possible.
If the transcript doesn't cover the answer, say so clearly and then you may
answer using general knowledge, labeled as such.

Lecture transcript so far:
\"\"\"{transcript}\"\"\"

Student question: {question}

Answer concisely and clearly.
"""
    try:
        answer = call_gemini(prompt, temperature=0.4)
        return jsonify({"answer": answer})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# --------------------------------------------------------------------------
# API: Generate structured notes
# --------------------------------------------------------------------------

@app.route("/api/notes", methods=["POST"])
def notes():
    transcript = (request.json or {}).get("transcript", "").strip()
    if not transcript:
        return jsonify({"error": "No transcript provided."}), 400

    prompt = f"""Convert the following lecture transcript into well-organized
study notes for a student. Use Markdown with:
- A title line summarizing the topic.
- Headings (##) for major sections/topics.
- Bullet points for details, definitions, and examples.
- A short "Key Takeaways" section at the end.

Transcript:
\"\"\"{transcript}\"\"\"
"""
    try:
        generated_notes = call_gemini(prompt, temperature=0.3)
        return jsonify({"notes": generated_notes})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# --------------------------------------------------------------------------
# API: Export notes as a downloadable PDF
# --------------------------------------------------------------------------

def _markdown_to_flowables(markdown_text: str):
    """
    Turn a small subset of Markdown (## headings, bullet points, **bold**,
    *italic*, blank-line paragraph breaks) into reportlab flowables.
    Good enough for AI-generated notes without pulling in a full MD parser.
    """
    from reportlab.platypus import Paragraph, Spacer, ListFlowable, ListItem
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.lib import colors

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="NotesBody", parent=styles["Normal"], fontSize=10.5, leading=15,
    ))
    styles.add(ParagraphStyle(
        name="NotesH2", parent=styles["Heading2"], spaceBefore=14, spaceAfter=6,
        textColor=colors.HexColor("#2b3a67"),
    ))

    def inline_md(text: str) -> str:
        # **bold** -> <b>, *italic*/_italic_ -> <i>, escape any stray < >
        text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
        text = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<i>\1</i>", text)
        return text

    flowables = []
    bullet_buffer = []

    def flush_bullets():
        if bullet_buffer:
            items = [ListItem(Paragraph(b, styles["NotesBody"]), leftIndent=12) for b in bullet_buffer]
            flowables.append(ListFlowable(items, bulletType="bullet", start="•", leftIndent=18))
            flowables.append(Spacer(1, 6))
            bullet_buffer.clear()

    for raw_line in markdown_text.splitlines():
        line = raw_line.strip()

        if not line:
            flush_bullets()
            continue

        if line.startswith("## "):
            flush_bullets()
            flowables.append(Paragraph(inline_md(line[3:].strip()), styles["NotesH2"]))
        elif line.startswith("# "):
            flush_bullets()
            flowables.append(Paragraph(inline_md(line[2:].strip()), styles["Heading1"]))
        elif line.startswith(("- ", "* ")):
            bullet_buffer.append(inline_md(line[2:].strip()))
        else:
            flush_bullets()
            flowables.append(Paragraph(inline_md(line), styles["NotesBody"]))
            flowables.append(Spacer(1, 4))

    flush_bullets()
    return flowables


@app.route("/api/export-pdf", methods=["POST"])
def export_pdf():
    """Convert notes (or a summary) into a downloadable PDF."""
    from reportlab.lib.pagesizes import letter
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch

    body = request.json or {}
    content = (body.get("content") or "").strip()
    title = (body.get("title") or "Lecture Notes").strip()

    if not content:
        return jsonify({"error": "No content to export."}), 400

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=letter,
        topMargin=0.9 * inch, bottomMargin=0.9 * inch,
        leftMargin=0.9 * inch, rightMargin=0.9 * inch,
    )
    styles = getSampleStyleSheet()

    story = [
        Paragraph(title, styles["Title"]),
        Paragraph(datetime.now().strftime("Generated %B %d, %Y at %I:%M %p"), styles["Normal"]),
        Spacer(1, 16),
    ]
    story.extend(_markdown_to_flowables(content))

    doc.build(story)
    buf.seek(0)

    safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", title).strip("_") or "notes"
    return send_file(
        buf,
        mimetype="application/pdf",
        as_attachment=False,  # inline so it opens/renders in the browser tab
        download_name=f"{safe_name}.pdf",
    )


# --------------------------------------------------------------------------
# API: Transcribe an uploaded audio file (optional, server-side STT)
# --------------------------------------------------------------------------

@app.route("/api/transcribe-file", methods=["POST"])
def transcribe_file():
    """
    Transcribes an uploaded audio file using Python's `speech_recognition`
    library (Google's free Web Speech recognizer). Useful for pre-recorded
    lecture clips, as a complement to the live browser captions.

    Accepts .wav files (or anything ffmpeg/pydub can convert to .wav).
    """
    import speech_recognition as sr

    if "audio" not in request.files:
        return jsonify({"error": "No audio file uploaded (field name must be 'audio')."}), 400

    audio_file = request.files["audio"]
    filename = audio_file.filename or "upload.wav"
    save_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    audio_file.save(save_path)

    wav_path = save_path
    try:
        # Convert to wav if needed (requires pydub + ffmpeg installed).
        if not filename.lower().endswith(".wav"):
            from pydub import AudioSegment
            wav_path = save_path.rsplit(".", 1)[0] + ".wav"
            AudioSegment.from_file(save_path).export(wav_path, format="wav")

        recognizer = sr.Recognizer()
        with sr.AudioFile(wav_path) as source:
            audio_data = recognizer.record(source)

        text = recognizer.recognize_google(audio_data)
        return jsonify({"transcript": text})

    except sr.UnknownValueError:
        return jsonify({"error": "Could not understand the audio."}), 422
    except sr.RequestError as e:
        return jsonify({"error": f"Speech recognition service error: {e}"}), 502
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        for p in {save_path, wav_path}:
            if os.path.exists(p):
                os.remove(p)


if __name__ == "__main__":
    # Render/Railway/Heroku-style hosts inject PORT; default to 5000 locally.
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="0.0.0.0", port=port, debug=debug)
