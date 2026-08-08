// ---------------------------------------------------------------------
// Live captioning via the browser's Web Speech API (free, real-time).
// Works best in Chrome/Edge. Falls back gracefully if unsupported.
// ---------------------------------------------------------------------

const startBtn = document.getElementById("startBtn");
const stopBtn = document.getElementById("stopBtn");
const clearBtn = document.getElementById("clearBtn");
const recStatus = document.getElementById("recStatus");
const liveCaption = document.getElementById("liveCaption");
const transcriptBox = document.getElementById("transcript");

let recognition = null;
let listening = false;
let latestInterim = "";

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

function setupRecognition() {
  if (!SpeechRecognition) {
    liveCaption.textContent =
      "Your browser doesn't support live speech recognition. Try Chrome or Edge, " +
      "or use the audio file upload option below.";
    startBtn.disabled = true;
    return null;
  }

  const rec = new SpeechRecognition();
  rec.continuous = true;
  rec.interimResults = true;
  rec.lang = "en-US";

  rec.onresult = (event) => {
    let interim = "";
    let finalChunk = "";

    for (let i = event.resultIndex; i < event.results.length; i++) {
      const transcriptPiece = event.results[i][0].transcript;
      if (event.results[i].isFinal) {
        finalChunk += transcriptPiece + " ";
      } else {
        interim += transcriptPiece;
      }
    }

    if (finalChunk) {
      transcriptBox.textContent += finalChunk;
      transcriptBox.scrollTop = transcriptBox.scrollHeight;
      latestInterim = finalChunk.trim();
    }

    liveCaption.textContent = interim || finalChunk || "…";
  };

  rec.onerror = (e) => {
    console.error("Speech recognition error:", e.error);
    if (e.error === "no-speech") return; // benign, keep listening
    recStatus.textContent = "● Error: " + e.error;
  };

  rec.onend = () => {
    // Auto-restart if the user hasn't explicitly stopped it — the
    // Web Speech API silently ends sessions after periods of silence.
    if (listening) {
      rec.start();
    }
  };

  return rec;
}

startBtn.addEventListener("click", () => {
  if (!recognition) recognition = setupRecognition();
  if (!recognition) return;

  listening = true;
  recognition.start();
  startBtn.disabled = true;
  stopBtn.disabled = false;
  recStatus.textContent = "● Listening";
  recStatus.className = "status status-on";
});

stopBtn.addEventListener("click", () => {
  listening = false;
  if (recognition) recognition.stop();
  startBtn.disabled = false;
  stopBtn.disabled = true;
  recStatus.textContent = "● Not listening";
  recStatus.className = "status status-off";
  liveCaption.textContent = "Captions will appear here once you start.";
});

clearBtn.addEventListener("click", () => {
  transcriptBox.textContent = "";
  document.getElementById("summaryOut").textContent = "";
  document.getElementById("notesOut").textContent = "";
  document.getElementById("translationOut").textContent = "";
  document.getElementById("askOut").textContent = "";
});

// ---------------------------------------------------------------------
// Helpers for talking to the Flask backend
// ---------------------------------------------------------------------

function getTranscript() {
  return transcriptBox.textContent.trim();
}

function setOutput(el, text, mode) {
  el.textContent = text;
  el.className = "output-box" + (mode ? " " + mode : "");
}

async function postJSON(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "Request failed");
  return data;
}

// ---------------------------------------------------------------------
// Summarize
// ---------------------------------------------------------------------

document.getElementById("summarizeBtn").addEventListener("click", async () => {
  const out = document.getElementById("summaryOut");
  const downloadBtn = document.getElementById("downloadSummaryBtn");
  const transcript = getTranscript();
  if (!transcript) return setOutput(out, "Nothing to summarize yet — start captioning first.", "error");

  downloadBtn.disabled = true;
  setOutput(out, "Summarizing…", "loading");
  try {
    const data = await postJSON("/api/summarize", { transcript });
    setOutput(out, data.summary);
    downloadBtn.disabled = false;
  } catch (e) {
    setOutput(out, "Error: " + e.message, "error");
  }
});

document.getElementById("downloadSummaryBtn").addEventListener("click", () => {
  const text = document.getElementById("summaryOut").textContent;
  downloadPdf(text, "Lecture Summary");
});

// ---------------------------------------------------------------------
// Notes
// ---------------------------------------------------------------------

document.getElementById("notesBtn").addEventListener("click", async () => {
  const out = document.getElementById("notesOut");
  const downloadBtn = document.getElementById("downloadNotesBtn");
  const transcript = getTranscript();
  if (!transcript) return setOutput(out, "Nothing to take notes on yet — start captioning first.", "error");

  downloadBtn.disabled = true;
  setOutput(out, "Generating notes…", "loading");
  try {
    const data = await postJSON("/api/notes", { transcript });
    setOutput(out, data.notes);
    downloadBtn.disabled = false;
  } catch (e) {
    setOutput(out, "Error: " + e.message, "error");
  }
});

document.getElementById("downloadNotesBtn").addEventListener("click", () => {
  const text = document.getElementById("notesOut").textContent;
  downloadPdf(text, "Lecture Notes");
});

// ---------------------------------------------------------------------
// PDF export helper — sends content to /api/export-pdf and opens the
// result in a new browser tab (using the browser's built-in PDF viewer)
// instead of silently downloading it. The user can save/print from there.
// ---------------------------------------------------------------------

async function downloadPdf(content, title) {
  if (!content || !content.trim()) return;

  // Open the tab immediately (before the await) so browsers don't treat
  // it as a popup and block it.
  const newTab = window.open("", "_blank");
  if (newTab) {
    newTab.document.write("<p style='font-family:sans-serif;padding:20px;color:#555'>Generating PDF…</p>");
  }

  try {
    const res = await fetch("/api/export-pdf", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content, title }),
    });

    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.error || "PDF export failed");
    }

    const blob = await res.blob();
    const url = window.URL.createObjectURL(blob);

    if (newTab) {
      newTab.location.href = url;
    } else {
      // Popup was blocked — fall back to opening in the current tab.
      window.open(url, "_blank");
    }
  } catch (e) {
    if (newTab) newTab.close();
    alert("Couldn't open PDF: " + e.message);
  }
}

// ---------------------------------------------------------------------
// Translate (translates the most recent finalized caption chunk)
// ---------------------------------------------------------------------

document.getElementById("translateBtn").addEventListener("click", async () => {
  const out = document.getElementById("translationOut");
  const targetLang = document.getElementById("targetLang").value;
  const text = latestInterim || getTranscript().split(/(?<=[.?!])\s+/).slice(-3).join(" ");

  if (!text) return setOutput(out, "No captions to translate yet.", "error");

  setOutput(out, "Translating…", "loading");
  try {
    const data = await postJSON("/api/translate", { text, target_language: targetLang });
    setOutput(out, data.translated);
  } catch (e) {
    setOutput(out, "Error: " + e.message, "error");
  }
});

// ---------------------------------------------------------------------
// Ask a question
// ---------------------------------------------------------------------

document.getElementById("askBtn").addEventListener("click", async () => {
  const out = document.getElementById("askOut");
  const question = document.getElementById("questionInput").value.trim();
  const transcript = getTranscript();

  if (!question) return setOutput(out, "Type a question first.", "error");

  setOutput(out, "Thinking…", "loading");
  try {
    const data = await postJSON("/api/ask", { transcript, question });
    setOutput(out, data.answer);
  } catch (e) {
    setOutput(out, "Error: " + e.message, "error");
  }
});

document.getElementById("questionInput").addEventListener("keydown", (e) => {
  if (e.key === "Enter") document.getElementById("askBtn").click();
});

// ---------------------------------------------------------------------
// Upload + transcribe an audio file
// ---------------------------------------------------------------------

document.getElementById("uploadBtn").addEventListener("click", async () => {
  const fileInput = document.getElementById("audioFile");
  const status = document.getElementById("uploadStatus");

  if (!fileInput.files.length) {
    status.textContent = "Choose a file first.";
    return;
  }

  const formData = new FormData();
  formData.append("audio", fileInput.files[0]);

  status.textContent = "Transcribing…";
  try {
    const res = await fetch("/api/transcribe-file", { method: "POST", body: formData });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Transcription failed");

    transcriptBox.textContent += (transcriptBox.textContent ? " " : "") + data.transcript;
    status.textContent = "Done — added to transcript.";
  } catch (e) {
    status.textContent = "Error: " + e.message;
  }
});
