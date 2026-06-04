const docsEl = document.getElementById("docs");
const outputEl = document.getElementById("output");
const reportEl = document.getElementById("report");
const taskEl = document.getElementById("task");
const filePicker = document.getElementById("filePicker");
const docSummaryEl = document.getElementById("docSummary");

function makeDoc(index, name = `doc_${index + 1}`, text = "") {
  const card = document.createElement("div");
  card.className = "doc-card";
  card.innerHTML = `
    <div class="doc-card-head">
      <div>
        <p class="doc-kicker">Document ${index + 1}</p>
        <h3>Source entry</h3>
      </div>
      <button type="button" class="ghost remove-doc">Remove</button>
    </div>
    <div class="doc-fields">
      <div class="field">
        <label>Document name</label>
        <input type="text" class="doc-name" value="${name}" />
      </div>
      <div class="field">
        <label>Document text</label>
        <textarea class="doc-text" rows="8" placeholder="Paste a messy legal-style document here...">${text}</textarea>
      </div>
    </div>
    <input type="hidden" class="doc-filetype" value="txt" />
    <input type="hidden" class="doc-base64" value="" />
  `;
  return card;
}

function updateDocSummary() {
  const cards = document.querySelectorAll(".doc-card");
  const uploadCount = [...cards].filter((card) => card.querySelector(".doc-base64").value).length;
  docSummaryEl.textContent = `${cards.length} document${cards.length === 1 ? "" : "s"} loaded. ${uploadCount ? `${uploadCount} uploaded file${uploadCount === 1 ? "" : "s"} included.` : "Text-only entries are ready to paste."}`;
}

function readDocs() {
  return [...document.querySelectorAll(".doc-card")].map((card, index) => ({
    document_id: card.querySelector(".doc-name").value.trim() || `doc_${index + 1}`,
    name: card.querySelector(".doc-name").value.trim() || `doc_${index + 1}`,
    text: card.querySelector(".doc-text").value,
    content_base64: card.querySelector(".doc-base64").value,
    source_path: `<ui:${index + 1}>`,
    file_type: card.querySelector(".doc-filetype").value || "txt",
  }));
}

function bytesToBase64(bytes) {
  let binary = "";
  const chunkSize = 0x8000;
  for (let i = 0; i < bytes.length; i += chunkSize) {
    binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunkSize));
  }
  return btoa(binary);
}

async function fileToDocument(file, index) {
  const card = makeDoc(index, file.name.replace(/\.[^.]+$/, "") || `doc_${index + 1}`, "");
  const fileType = (file.name.split(".").pop() || "txt").toLowerCase();
  const base64 = bytesToBase64(new Uint8Array(await file.arrayBuffer()));
  card.querySelector(".doc-filetype").value = fileType;
  card.querySelector(".doc-base64").value = base64;
  if (["txt", "md", "rst", "json", "yaml", "yml"].includes(fileType)) {
    card.querySelector(".doc-text").value = await file.text();
  } else {
    card.querySelector(".doc-text").value = `Loaded ${file.name} (${fileType}); content will be extracted server-side.`;
  }
  return card;
}

async function postJSON(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return await response.json();
}

async function generate() {
  const payload = {
    task: taskEl.value,
    documents: readDocs(),
  };
  const result = await postJSON("/api/draft", payload);
  if (result.error) {
    reportEl.textContent = JSON.stringify(result, null, 2);
    return;
  }
  outputEl.value = result.draft.markdown;
  reportEl.textContent = JSON.stringify(result, null, 2);
}

async function runDemo() {
  const response = await fetch("/api/demo", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  const result = await response.json();
  reportEl.textContent = JSON.stringify(result, null, 2);
  if (result.baseline_output) {
    outputEl.value = "Demo outputs were written to data/outputs/.";
  }
}

document.getElementById("addDoc").addEventListener("click", () => {
  docsEl.appendChild(makeDoc(docsEl.children.length));
  updateDocSummary();
});
filePicker.addEventListener("change", async () => {
  const files = [...filePicker.files];
  if (!files.length) return;
  docsEl.innerHTML = "";
  for (let i = 0; i < files.length; i += 1) {
    docsEl.appendChild(await fileToDocument(files[i], i));
  }
  updateDocSummary();
});
document.getElementById("generate").addEventListener("click", generate);
document.getElementById("demo").addEventListener("click", runDemo);
document.getElementById("copyDraft").addEventListener("click", async () => {
  await navigator.clipboard.writeText(outputEl.value);
});
docsEl.addEventListener("click", (event) => {
  const button = event.target.closest(".remove-doc");
  if (!button) return;
  const card = button.closest(".doc-card");
  if (card) {
    card.remove();
  }
  if (!docsEl.children.length) {
    docsEl.appendChild(makeDoc(0));
  }
  [...docsEl.children].forEach((child, index) => {
    const kicker = child.querySelector(".doc-kicker");
    if (kicker) {
      kicker.textContent = `Document ${index + 1}`;
    }
    const nameInput = child.querySelector(".doc-name");
    if (nameInput && !nameInput.value.trim()) {
      nameInput.value = `doc_${index + 1}`;
    }
    const fileButton = child.querySelector(".remove-doc");
    if (fileButton) {
      fileButton.disabled = docsEl.children.length === 1;
    }
  });
  updateDocSummary();
});

docsEl.appendChild(makeDoc(0, "notice_001", "NOTICE OF DEMAND\nFile: A-1748/24\n\nDate: 12-03-2025\n\nThe tenant has failed to pay rent for January 2025 and February 2025.\nOutstanding amount noted in the file: 72,000 INR."));
docsEl.appendChild(makeDoc(1, "case_notes_002", "CASE NOTES\nRef: A-1748/24\n\n- Meeting summary, 15/03/2025: landlord wants a short internal memo before sending any follow-up.\n- There is uncertainty around the exact late fee calculation."));
updateDocSummary();
