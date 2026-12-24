// SPDX-License-Identifier: AGPL-3.0-or-later
function openPdfLayout(id, count) {
  const get = name => document.getElementById(name);
  const dialog = get("pdfLayout");
  const tools = get("pdfLayoutTools");
  const status = get("pdfLayoutStatus");
  const sheet = get("pdfSheet");
  const text = get("pdfReplacement");
  const font = get("pdfFont");
  const shrink = get("pdfShrink");
  const download = get("pdfExport");
  const copy = get("pdfCopy");
  const link = get("pdfCopyLink");
  const saveAs = get("pdfSaveAs");
  let readyPdf = null;
  function clearCopy() {
    if (readyPdf) URL.revokeObjectURL(link.href);
    readyPdf = null;
    link.removeAttribute("href");
    copy.hidden = true;
  }
  const recordPdf = window.StudioHistory?.capture(null);
  let page = 1;
  let blocks = [];
  let selected = null;
  let edits = [];
  let exported = false;
  const undo = [];
  const redo = [];
  let fits = {};

  const current = edit => edit.page === page && edit.block === selected;
  const original = () => blocks[selected].text.replaceAll("\n", " ");
  function pending() {
    if (selected === null) return false;
    const saved = edits.find(current);
    if (!saved) return text.value !== original() || font.value !== "auto";
    return text.value !== saved.text || font.value !== saved.font || shrink.checked !== saved.shrink;
  }
  const discard = () => !pending() || confirm("Discard the unapplied text change?");

  function close() {
    if (tools.disabled) return;
    if ((pending() || (edits.length && !exported)) && !confirm("Close without exporting all changes?")) return;
    dialog.close();
    clearCopy();
    sheet.replaceChildren();
    text.value = "";
    blocks = [];
    edits = [];
    undo.length = redo.length = 0;
    window.removeEventListener("beforeunload", warn);
  }

  function warn(event) {
    if (pending() || (edits.length && !exported)) {
      event.preventDefault();
      event.returnValue = true;
    }
  }

  async function request(action, body) {
    const response = await fetch(`/api/pdf_import/${action}`, {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({id, ...body})
    });
    if (!response.ok) throw new Error((await response.json()).error);
    return response;
  }

  function showFont() {
    const source = font.value === "original" ? blocks[selected] : null;
    const name = source?.font ?? font.value;
    const bold = source?.bold ?? name.includes("Bold");
    const italic = source?.italic ?? /Italic|Oblique/.test(name);
    text.style.fontWeight = bold ? "bold" : "normal";
    text.style.fontStyle = italic ? "italic" : "normal";
    text.style.fontFamily = name.startsWith("Times") ? '"Times New Roman", serif'
      : name.startsWith("Courier") ? '"Courier New", monospace' : 'Helvetica, Arial, sans-serif';
  }
  font.onchange = showFont;

  function select(index) {
    selected = index;
    get("pdfTextPanel").hidden = index === null;
    if (index === null) return;
    const block = blocks[index];
    const [x, y] = block.bounds;
    const lines = block.baselines;
    const spacing = lines.length > 1 ? ` · ${(lines[1] - lines[0]).toFixed(1)} pt line spacing` : "";
    get("pdfTypography").textContent = `${block.font} · ${block.size.toFixed(1)} pt · ${block.color}${spacing} · ${block.tracking} pt tracking · ${block.word_gap} pt extra word spacing · x ${x.toFixed(1)}, y ${y.toFixed(1)} pt`;
    const saved = edits.find(current);
    font.value = saved?.font ?? "auto";
    showFont();
    text.value = saved?.text ?? original();
    shrink.checked = saved?.shrink ?? false;
    const fit = fits[index];
    status.textContent = fit
      ? `Fits in ${fit.lines} line${fit.lines === 1 ? "" : "s"} · ${fit.font} ${fit.size.toFixed(1)} pt${fit.tightened ? " · tighter spacing" : ""}`
      : `Changed blocks: ${edits.length}.`;
    sheet.querySelectorAll("button").forEach((button, i) => button.setAttribute("aria-pressed", i === index));
    text.focus();
  }

  async function preview(number, proposed = edits, index = null, history = null) {
    tools.disabled = true;
    status.textContent = "Rendering PDF…";
    try {
      const response = await request("preview", {page: number, edits: proposed.filter(edit => edit.page === number)});
      const result = await response.json();
      const image = new Image();
      image.alt = `PDF page ${number}`;
      image.src = "data:image/png;base64," + result.image;
      await image.decode();
      if (number !== page) get("pdfViewport").scrollTo(0, 0);
      page = number;
      blocks = result.blocks;
      fits = result.fits;
      if (edits !== proposed) {
        recordPdf?.("PDF page "+number+(history ? " · history restored" : " · edit previewed"));
        clearCopy();
        exported = false;
        if (history) history.pop();
        else redo.length = 0;
        const stack = history === undo ? redo : undo;
        stack.push({edits, page, index});
        if (stack.length > 50) stack.shift();
      }
      get("pdfUndo").disabled = !undo.length;
      get("pdfRedo").disabled = !redo.length;
      edits = proposed;
      sheet.replaceChildren(image);
      blocks.forEach((block, i) => {
        const [x, y, right, bottom] = fits[i]?.bounds ?? block.bounds;
        const button = document.createElement("button");
        button.setAttribute("aria-label", `Edit ${block.text.slice(0, 80)}`);
        Object.assign(button.style, {
          left: `${100 * x / result.width}%`, top: `${100 * y / result.height}%`,
          width: `${100 * (right - x) / result.width}%`, height: `${100 * (bottom - y) / result.height}%`
        });
        button.onclick = () => { if (i !== selected && discard()) select(i); };
        sheet.append(button);
      });
      get("pdfPageCount").textContent = `${page} / ${count}`;
      get("pdfPrevious").disabled = page === 1;
      get("pdfNext").disabled = page === count;
      download.disabled = !edits.length;
      status.textContent = blocks.length
        ? `Select a text block to edit. Changed blocks: ${edits.length}.`
        : "No editable horizontal text on this page.";
      select(index);
    } catch (error) {
      status.textContent = error.message;
    } finally {
      tools.disabled = false;
    }
  }

  function apply(restore = false) {
    const proposed = edits.filter(edit => !current(edit));
    if (!restore && (text.value !== original() || font.value !== "auto")) {
      proposed.push({page, block: selected, text: text.value, font: font.value, shrink: shrink.checked});
    }
    preview(page, proposed, selected);
  }

  saveAs.hidden = typeof window.showSaveFilePicker !== "function";
  saveAs.onclick = async () => {
    if (!readyPdf || tools.disabled) return;
    tools.disabled = true;
    try {
      const handle = await window.showSaveFilePicker({
        suggestedName: link.download,
        types: [{description: "PDF document", accept: {"application/pdf": [".pdf"]}}]
      });
      const stream = await handle.createWritable();
      await stream.write(readyPdf);
      await stream.close();
      exported = true;
      status.textContent = `Saved ${handle.name}.`;
    } catch (error) {
      status.textContent = error.name === "AbortError" ? "Save cancelled. The PDF is still ready." : `Save failed: ${error.message}`;
    } finally {
      tools.disabled = false;
    }
  };
  download.onclick = async () => {
    if (pending()) {
      status.textContent = "Apply your text change before exporting.";
      return;
    }
    tools.disabled = true;
    status.textContent = "Preparing edited copy… Keep this tab open until the PDF is ready.";
    try {
      const response = await request("export", {edits});
      const blob = await response.blob();
      if (await blob.slice(0, 5).text() !== "%PDF-") throw new Error("Export did not return a PDF. Please retry.");
      clearCopy();
      readyPdf = blob;
      link.href = URL.createObjectURL(blob);
      link.download = `${id.slice(0, -33)}-edited.pdf`;
      link.textContent = `Download ${link.download}`;
      copy.hidden = false;
      recordPdf?.("Edited PDF prepared · "+new Set(edits.map(e=>e.page)).size+" pages");
      status.textContent = "PDF ready. Verify the download before closing.";
      link.click();
    } catch (error) {
      status.textContent = error.message;
    } finally {
      tools.disabled = false;
    }
  };
  get("pdfPrevious").onclick = () => { if (discard()) preview(page - 1); };
  get("pdfNext").onclick = () => { if (discard()) preview(page + 1); };
  get("pdfApply").onclick = () => apply();
  get("pdfRestore").onclick = () => apply(true);
  for (const [button, history] of [["pdfUndo", undo], ["pdfRedo", redo]]) {
    get(button).disabled = true;
    get(button).onclick = () => {
      const prior = history.at(-1);
      if (prior && discard()) preview(prior.page, prior.edits, prior.index, history);
    };
  }
  get("pdfLayoutClose").onclick = close;
  dialog.oncancel = event => { event.preventDefault(); close(); };
  window.addEventListener("beforeunload", warn);
  download.disabled = true;
  get("pdfPrevious").disabled = get("pdfNext").disabled = true;
  get("pdfTextPanel").hidden = true;
  get("pdfPageCount").textContent = "";
  dialog.showModal();
  preview(1);
}
