// Print/PDF document template — reproduces the house style of the reference
// invoice: original logo (assets/logo.png, untouched), vertical teal banner
// with the document-type word, bill-to block, No./Date, grey-header items
// table, totals box (Amount / TOTAL / Deposit / Bal), terms, MoMo details,
// Manager line and thank-you footer.
//
// This renders into a dedicated #print-root so window.print() prints only
// the document, and html2canvas can rasterise the same node for PDF download.

import { DOC_TYPES, labelFor, bannerFor } from "./core/numbering.js";
import { docTotals, fmtMoney, fmtDate, paymentStatus, PAYMENT_STATUS_LABEL } from "./core/money.js";

export function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

// Banner font size so the rotated word fits inside the banner height
// (header height = logo height, 118px). Short words keep the original
// 20px bold; longer words scale down so the word stays fully visible.
function bannerFontSize(word) {
  const len = String(word).length;
  if (len <= 7) return 20;
  if (len <= 9) return 18;
  if (len <= 12) return 15;
  return 11;
}

function termLines(terms) {
  // Split long red terms into readable lines while preserving the wording.
  return String(terms || "").split("\n").filter(Boolean);
}

export function renderDocumentHTML(doc, settings, { paid = 0, credits = 0, creditAgainstNumber = "" } = {}) {
  const totals = docTotals(doc.items || [], doc.discountPct || 0);
  const snap = doc.customerSnapshot || { name: "", attn: "", address: "" };
  const type = DOC_TYPES[doc.type] || {};
  // A receipt is by definition fully received — never show a phantom balance.
  const effectivePaid = doc.type === "receipt" ? totals.total : paid;
  const status = type.payable ? paymentStatus(totals.total, effectivePaid, credits) : null;
  const balance = Math.max(0, totals.total - effectivePaid - credits);
  const isDraft = doc.status !== "issued";

  const itemRows = (doc.items || []).length
    ? doc.items
        .map(
          (it) => `<tr>
            <td class="qty">${escapeHtml(it.qty)}</td>
            <td class="desc">${escapeHtml(it.desc)}</td>
            <td class="num">${fmtMoney(it.unitPrice)}</td>
            <td class="num">${fmtMoney((Number(it.qty) || 0) * (Number(it.unitPrice) || 0))}</td>
          </tr>`,
        )
        .join("")
    : `<tr><td class="qty"></td><td class="desc"></td><td class="num"></td><td class="num"></td></tr>`;

  // Totals rows: adapts to document type, mirroring Amount / TOTAL / Deposit / Bal.
  // Each row spans exactly the Unit Cost + Total Cost columns (colspan="2"),
  // so its left border meets the Unit Cost column and its right border meets
  // the table's right edge — for any number of item rows above it.
  let totalRows;
  if (doc.type === "quotation") {
    totalRows = [["Amount", fmtMoney(totals.subtotal), false]];
    if (totals.discount) totalRows.push(["Discount", `− ${fmtMoney(totals.discount)}`, false]);
    totalRows.push(["TOTAL", fmtMoney(totals.total), true]);
  } else if (doc.type === "receipt") {
    totalRows = [
      ["Amount Received", fmtMoney(totals.total), false],
      ["TOTAL", fmtMoney(totals.total), true],
    ];
    totalRows.push(
      balance > 0.005
        ? ["Balance", fmtMoney(balance), false]
        : ["Status", status ? PAYMENT_STATUS_LABEL[status] : "Received", false],
    );
  } else if (doc.type === "creditNote") {
    totalRows = [
      ["Credit Amount", fmtMoney(totals.total), false],
      ["TOTAL CREDIT", fmtMoney(totals.total), true],
    ];
  } else {
    // invoice / proforma
    totalRows = [["Amount", fmtMoney(totals.subtotal), false]];
    if (totals.discount) totalRows.push(["Discount", `− ${fmtMoney(totals.discount)}`, false]);
    totalRows.push(["TOTAL", fmtMoney(totals.total), true]);
    totalRows.push(["Deposit", fmtMoney(paid), false]);
    totalRows.push(["Bal", fmtMoney(balance), true]);
    if (status) totalRows.push(["Status", PAYMENT_STATUS_LABEL[status], false]);
  }

  const terms = doc.terms || settings.defaultTerms || "";
  const validityNote =
    doc.type === "quotation"
      ? `This quotation is VALID for ONLY ${doc.validDays || settings.quotationValidityDays || 5} DAYS. We reserve the right to change or maintain prices after ${doc.validDays || settings.quotationValidityDays || 5} days. Any changes to the above specification will affect the cost.`
      : "";

  return `
  <div class="doc-page">
    <header class="doc-header">
      <div class="doc-logo"><img src="assets/logo.png" alt="Innov8 Publications"></div>
      <div class="doc-banner"><span class="banner-word" style="font-size: ${bannerFontSize(bannerFor(doc.type))}px" aria-label="${escapeHtml(bannerFor(doc.type))}">${escapeHtml(bannerFor(doc.type))}</span></div>
      <div class="doc-contact">
        <p class="services">${(settings.services || []).map(escapeHtml).join("<br>")}</p>
        <p class="phones">${escapeHtml(settings.phone1)}<br>${escapeHtml(settings.phone2)}</p>
        <p class="addr"><strong>L:</strong> ${escapeHtml(settings.location)}<br><strong>E:</strong> ${escapeHtml(settings.email)}</p>
        <p class="tagline">${escapeHtml(settings.tagline)}</p>
      </div>
    </header>

    <table class="doc-table">
      <colgroup>
        <col class="c-qty">
        <col class="c-desc">
        <col class="c-unit">
        <col class="c-total">
      </colgroup>
      <tbody>
        <tr class="meta">
          <td colspan="2" class="billto"><p><strong>To:</strong> ${escapeHtml(snap.name)}</p></td>
          <td colspan="2" class="meta-title">${escapeHtml(labelFor(doc.type))}${isDraft ? " — DRAFT" : ""}</td>
        </tr>
        <tr class="meta">
          <td colspan="2" class="billto">${snap.address ? `<p class="billto-addr">${escapeHtml(snap.address)}</p>` : ""}${snap.phone ? `<p class="billto-addr">${escapeHtml(snap.phone)}</p>` : ""}</td>
          <td colspan="2" class="meta-field"><div><span><strong>No.:</strong></span><span>${escapeHtml(doc.number || "—")}</span></div></td>
        </tr>
        <tr class="meta">
          <td colspan="2" class="billto"><p><strong>Attn:</strong> ${escapeHtml(snap.attn)}</p></td>
          <td colspan="2" class="meta-field"><div><span><strong>Date:</strong></span><span>${escapeHtml(fmtDate(doc.date))}</span></div></td>
        </tr>
        ${doc.dueDate ? `<tr class="meta">
          <td colspan="2" class="billto"></td>
          <td colspan="2" class="meta-field"><div><span><strong>Due:</strong></span><span>${escapeHtml(fmtDate(doc.dueDate))}</span></div></td>
        </tr>` : ""}
        ${doc.type === "creditNote" && doc.creditAgainst ? `<tr class="meta">
          <td colspan="2" class="billto"></td>
          <td colspan="2" class="meta-field"><div><span><strong>Against:</strong></span><span>${escapeHtml(creditAgainstNumber || doc.creditAgainst)}</span></div></td>
        </tr>` : ""}
        <tr class="items-head">
          <th class="qty">QTY</th>
          <th class="desc">DESCRIPTION</th>
          <th class="num">Unit Cost <span class="cur">(GH ₵)</span></th>
          <th class="num">Total Cost <span class="cur">(GH ₵)</span></th>
        </tr>
        ${itemRows}
        <tr>
          <td colspan="2" class="doc-notes" rowspan="${totalRows.length}">
            ${validityNote ? `<p class="validity">${escapeHtml(validityNote)}</p>` : ""}
            ${doc.notes ? `<p class="notes">${escapeHtml(doc.notes)}</p>` : ""}
            ${terms ? `<p class="terms">${termLines(terms).map(escapeHtml).join("<br>")}</p>` : ""}
            <div class="signature">
              <div class="sig-line"></div>
              <p class="manager">Manager</p>
            </div>
            <p class="momo">
              MoMo: ${escapeHtml(settings.momoName)} - Merchant ID: ${escapeHtml(settings.momoMerchantId)}.<br>
              Other Networks - ${escapeHtml(settings.otherNetworks)}
            </p>
          </td>
          <td colspan="2" class="totals-row"><div><span>${escapeHtml(totalRows[0][0])}</span><span>${escapeHtml(totalRows[0][1])}</span></div></td>
        </tr>
        ${totalRows.slice(1).map(([label, value, strong]) => `<tr><td colspan="2" class="totals-row${strong ? " strong" : ""}"><div><span>${escapeHtml(label)}</span><span>${escapeHtml(value)}</span></div></td></tr>`).join("")}
      </tbody>
    </table>

    <footer class="doc-footer">THANK YOU FOR DOING BUSINESS WITH US.</footer>
    ${settings.currency ? `<p class="vat-note">Currency: ${escapeHtml(settings.currency)} · VAT: Not registered</p>` : ""}
  </div>`;
}
