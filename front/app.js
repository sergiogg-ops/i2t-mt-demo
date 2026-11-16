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
const translateBtn = document.getElementById("translate-btn");
const srcLang = document.getElementById("src-lang");
const tgtLang = document.getElementById("tgt-lang");
const statusEl = document.getElementById("status");
const output = document.getElementById("output");

let currentFile = null;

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
  translateBtn.disabled = false;
  translate(); // send immediately on upload
}

async function translate() {
  if (!currentFile) return;

  const form = new FormData();
  form.append("image", currentFile);
  form.append("src_lang", srcLang.value);
  form.append("tgt_lang", tgtLang.value);

  translateBtn.disabled = true;
  output.textContent = "";
  setStatus("Translating…");

  try {
    const res = await fetch(`${API_URL}/translate`, { method: "POST", body: form });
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
    setStatus("");
  } catch (err) {
    setStatus(`Error: ${err.message}`, true);
  } finally {
    translateBtn.disabled = false;
  }
}

fileInput.addEventListener("change", () => selectFile(fileInput.files[0]));
translateBtn.addEventListener("click", translate);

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
