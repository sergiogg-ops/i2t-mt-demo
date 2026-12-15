// Backend URL: ?api=http://host:port in the page URL, else config.js.
const API_URL = (
  new URLSearchParams(location.search).get("api") ||
  window.APP_CONFIG?.apiUrl ||
  "http://localhost:8000"
).replace(/\/+$/, "");

const fileInput = document.getElementById("file-input");
const dropZone = document.getElementById("drop-zone");
const preview = document.getElementById("preview");
const dropHint = document.getElementById("drop-hint");
const srcLang = document.getElementById("src-lang");
const tgtLang = document.getElementById("tgt-lang");
const statusEl = document.getElementById("status");
const output = document.getElementById("output");
const copyBtn = document.getElementById("copy-btn");

let currentFile = null;

// Copyright year in the footer: always the current year.
document.getElementById("copyright-year").textContent = new Date().getFullYear();

// Populate the language dropdowns from the backend's allowed list.
async function loadLanguages() {
  try {
    const res = await fetch(`${API_URL}/languages`);
    if (!res.ok) throw new Error(`Server returned ${res.status}`);
    const { languages, default_src, default_tgt } = await res.json();
    for (const [select, def] of [[srcLang, default_src], [tgtLang, default_tgt]]) {
      select.replaceChildren(...languages.map((l) => new Option(l, l, false, l === def)));
    }
  } catch (err) {
    setStatus(`Could not load languages: ${err.message}`, true);
  }
}
loadLanguages();

function setStatus(msg, isError = false) {
  statusEl.textContent = msg;
  statusEl.classList.toggle("error", isError);
}

function selectFile(file) {
  if (!file || !file.type.startsWith("image/")) {
    setStatus("Please choose an image file.", true);
    return;
  }
  currentFile = file;
  if (preview.src) URL.revokeObjectURL(preview.src);
  preview.src = URL.createObjectURL(file);
  preview.hidden = false;
  dropHint.hidden = true;
  translate(); // send immediately on upload
}

// Only the latest request matters: a new upload or language change cancels
// the one in flight so a stale response can't overwrite the newer result.
let inFlight = null;

async function translate() {
  if (!currentFile) return;

  inFlight?.abort();
  const controller = new AbortController();
  inFlight = controller;

  const form = new FormData();
  form.append("image", currentFile);
  form.append("src_lang", srcLang.value);
  form.append("tgt_lang", tgtLang.value);

  output.textContent = "";
  copyBtn.disabled = true;
  setStatus("Translating…");

  try {
    const res = await fetch(`${API_URL}/translate`, {
      method: "POST",
      body: form,
      signal: controller.signal,
    });
    if (!res.ok) throw new Error(`Server returned ${res.status}: ${await res.text()}`);

    // Accept either JSON ({"text": ...}) or a plain-text body.
    const type = res.headers.get("content-type") || "";
    let text;
    if (type.includes("application/json")) {
      const data = await res.json();
      text = typeof data === "string" ? data : data.text ?? JSON.stringify(data, null, 2);
    } else {
      text = await res.text();
    }
    output.textContent = text;
    copyBtn.disabled = !text;
    setStatus("");
  } catch (err) {
    if (err.name === "AbortError") return; // superseded by a newer request
    setStatus(`Error: ${err.message}`, true);
  } finally {
    if (inFlight === controller) inFlight = null;
  }
}

// navigator.clipboard only exists in secure contexts (HTTPS or localhost);
// fall back to execCommand when the page is served over plain HTTP.
async function copyText(text) {
  if (navigator.clipboard && window.isSecureContext) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.setAttribute("readonly", "");
  ta.style.position = "fixed";
  ta.style.opacity = "0";
  document.body.appendChild(ta);
  ta.select();
  try {
    if (!document.execCommand("copy")) throw new Error("copy command failed");
  } finally {
    ta.remove();
  }
}

let copyResetTimer;
copyBtn.addEventListener("click", async () => {
  try {
    await copyText(output.textContent);
    copyBtn.textContent = "Copied!";
  } catch {
    copyBtn.textContent = "Failed";
  }
  clearTimeout(copyResetTimer);
  copyResetTimer = setTimeout(() => (copyBtn.textContent = "Copy"), 1500);
});

fileInput.addEventListener("change", () => selectFile(fileInput.files[0]));
// Re-translate the current image when a language changes.
srcLang.addEventListener("change", translate);
tgtLang.addEventListener("change", translate);

["dragenter", "dragover"].forEach((ev) =>
  dropZone.addEventListener(ev, (e) => {
    e.preventDefault();
    dropZone.classList.add("dragover");
  })
);
["dragleave", "drop"].forEach((ev) =>
  dropZone.addEventListener(ev, (e) => {
    e.preventDefault();
    dropZone.classList.remove("dragover");
  })
);
dropZone.addEventListener("drop", (e) => selectFile(e.dataTransfer.files[0]));
