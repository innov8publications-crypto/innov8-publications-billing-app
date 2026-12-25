// PDF generation.
// Primary: browser print dialog (vector, offline, prints to paper or PDF).
// Direct download: vendored html2canvas + jsPDF (same-origin libs/, no CDN).
// If the vendored libs cannot load, fall back to the print dialog.

import { renderDocumentHTML } from "./docTemplate.js";
import { documentTotal, paidForDocument, creditsForDocument } from "./store.js";

export async function preparePrint(doc, settings, payments, documents) {
  const root = document.getElementById("print-root");
  const creditAgainst = doc.type === "creditNote" && doc.creditAgainst
    ? documents.find((d) => d.id === doc.creditAgainst)
    : null;
  root.innerHTML = renderDocumentHTML(doc, settings, {
    paid: paidForDocument(payments, doc.id),
    credits: creditsForDocument(documents, doc.id),
    creditAgainstNumber: creditAgainst?.number || "",
  });
  return root;
}

export async function printDocument(doc, settings, payments, documents) {
  await preparePrint(doc, settings, payments, documents);
  // Allow the browser to paint the print sheet before printing.
  await new Promise((r) => setTimeout(r, 60));
  window.print();
}

async function loadScript(src) {
  if (document.querySelector(`script[src="${src}"]`)) return;
  await new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = src;
    s.onload = resolve;
    s.onerror = () => reject(new Error(`Could not load ${src}`));
    document.head.appendChild(s);
  });
}

export async function downloadPdf(doc, settings, payments, documents) {
  const root = await preparePrint(doc, settings, payments, documents);
  try {
    await loadScript("libs/html2canvas.min.js");
    await loadScript("libs/jspdf.umd.min.js");
    if (!window.html2canvas || !window.jspdf?.jsPDF) throw new Error("PDF libraries unavailable.");
    // #print-root is display:none on screen (print CSS reveals it only for
    // printing), and html2canvas cannot capture a hidden element — it would
    // return a blank canvas. Render the sheet off-screen, wait for the logo
    // and fonts, capture, then hide it again.
    const sheet = root.firstElementChild;
    const prev = { display: root.style.display, position: root.style.position, left: root.style.left, top: root.style.top, width: root.style.width };
    root.style.display = "block";
    root.style.position = "fixed";
    root.style.left = "-10000px";
    root.style.top = "0";
    root.style.width = "794px";
    try {
      const img = sheet.querySelector("img");
      if (img && !img.complete) {
        await Promise.race([
          new Promise((resolve) => { img.addEventListener("load", resolve, { once: true }); img.addEventListener("error", resolve, { once: true }); }),
          new Promise((resolve) => setTimeout(resolve, 1500)),
        ]);
      }
      await document.fonts?.ready;
      await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      const canvas = await window.html2canvas(sheet, {
        scale: 2,
        useCORS: true,
        backgroundColor: "#ffffff",
        width: sheet.scrollWidth,
        height: sheet.scrollHeight,
      });
      if (canvas.width === 0 || canvas.height === 0) throw new Error("Captured document was empty.");
      return await buildPdfFromCanvas(canvas, doc);
    } finally {
      root.style.display = prev.display;
      root.style.position = prev.position;
      root.style.left = prev.left;
      root.style.top = prev.top;
      root.style.width = prev.width;
    }
  } catch (err) {
    console.warn("Direct PDF download failed, falling back to print dialog:", err);
    window.print();
    return false;
  }
}

async function buildPdfFromCanvas(canvas, doc, opts = {}) {
    const { jsPDF } = window.jspdf;
    const pdf = new jsPDF({ unit: "pt", format: "a4", orientation: "portrait" });
    const pageW = pdf.internal.pageSize.getWidth();
    const pageH = pdf.internal.pageSize.getHeight();
    const margin = 24;
    const imgW = pageW - margin * 2;
    const imgH = (canvas.height * imgW) / canvas.width;
    // Optional footer (used by the Monthly Financial Report PDF only;
    // customer document PDFs pass no opts and stay exactly as before).
    const addFooter = (pageNum) => {
      if (!opts.footerText) return;
      pdf.setFontSize(9);
      pdf.setTextColor(110, 122, 135);
      pdf.text(opts.footerText, pageW / 2, pageH - 10, { align: "center" });
      pdf.text(`Page ${pageNum}`, pageW - margin, pageH - 10, { align: "right" });
    };
    if (imgH <= pageH - margin * 2) {
      pdf.addImage(canvas.toDataURL("image/jpeg", 0.98), "JPEG", margin, margin, imgW, imgH);
      addFooter(1);
    } else {
      // Multi-page: slice the canvas into page-sized strips.
      const pxPerPage = Math.floor((canvas.width * (pageH - margin * 2)) / imgH);
      let y = 0;
      let pageIndex = 0;
      while (y < canvas.height) {
        const sliceH = Math.min(pxPerPage, canvas.height - y);
        const slice = document.createElement("canvas");
        slice.width = canvas.width;
        slice.height = sliceH;
        slice.getContext("2d").drawImage(canvas, 0, y, canvas.width, sliceH, 0, 0, canvas.width, sliceH);
        if (pageIndex > 0) pdf.addPage();
        pdf.addImage(slice.toDataURL("image/jpeg", 0.98), "JPEG", margin, margin, imgW, (sliceH * imgW) / canvas.width);
        addFooter(pageIndex + 1);
        y += sliceH;
        pageIndex += 1;
      }
    }
    const name = doc.number ? `${doc.number}.pdf` : `document-${doc.id.slice(0, 8)}.pdf`;
    pdf.save(name);
    return true;
}

// Monthly Financial Report: same print/PDF machinery as customer
// documents, driven by report HTML instead of a document.
export async function printReportHtml(html) {
  const root = document.getElementById("print-root");
  root.innerHTML = html;
  await new Promise((r) => setTimeout(r, 60));
  window.print();
}

export async function downloadReportPdf(html, filename, footerText = "") {
  const root = document.getElementById("print-root");
  root.innerHTML = html;
  try {
    await loadScript("libs/html2canvas.min.js");
    await loadScript("libs/jspdf.umd.min.js");
    if (!window.html2canvas || !window.jspdf?.jsPDF) throw new Error("PDF libraries unavailable.");
    const sheet = root.firstElementChild;
    const prev = { display: root.style.display, position: root.style.position, left: root.style.left, top: root.style.top, width: root.style.width };
    root.style.display = "block";
    root.style.position = "fixed";
    root.style.left = "-10000px";
    root.style.top = "0";
    root.style.width = "794px";
    try {
      const img = sheet.querySelector("img");
      if (img && !img.complete) {
        await Promise.race([
          new Promise((resolve) => { img.addEventListener("load", resolve, { once: true }); img.addEventListener("error", resolve, { once: true }); }),
          new Promise((resolve) => setTimeout(resolve, 1500)),
        ]);
      }
      await document.fonts?.ready;
      await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      const canvas = await window.html2canvas(sheet, {
        scale: 2,
        useCORS: true,
        backgroundColor: "#ffffff",
        width: sheet.scrollWidth,
        height: sheet.scrollHeight,
      });
      if (canvas.width === 0 || canvas.height === 0) throw new Error("Captured report was empty.");
      return await buildPdfFromCanvas(canvas, { number: filename.replace(/\.pdf$/i, ""), id: "report" }, { footerText });
    } finally {
      root.style.display = prev.display;
      root.style.position = prev.position;
      root.style.left = prev.left;
      root.style.top = prev.top;
      root.style.width = prev.width;
    }
  } catch (err) {
    console.warn("Report PDF download failed, falling back to print dialog:", err);
    window.print();
    return false;
  }
}

export { documentTotal };
