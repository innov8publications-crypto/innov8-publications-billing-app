// INNOV8 BILLING — application shell and views.
// Vanilla ES modules, no framework. All data stays in IndexedDB (offline-first);
// Google Drive sync is an optional backup/merge layer.

import {
  getDeviceId, getSettings, saveSettings, listCustomers, saveCustomer, deleteCustomer,
  listDocuments, saveDocument, issueDocument, deleteDocument, blankDocument, peekNextNumber,
  saveIssuedEdit, setDocumentProductionCost, EDITABLE_ISSUED_TYPES,
  listPayments, recordPayment, deletePayment, documentTotal, paidForDocument,
  creditsForDocument, outstandingFor, PAYMENT_METHODS, loadSampleData, wipeAllData,
} from "./store.js";
import { DOC_TYPES, DOC_TYPE_ORDER, labelFor } from "./core/numbering.js";
import {
  fmtMoney, fmtGHS, fmtDate, docTotals, paymentStatus, PAYMENT_STATUS_LABEL, todayISO, addDays, round2, monthlyFinancialSummary,
} from "./core/money.js";
import { renderDocumentHTML, escapeHtml } from "./docTemplate.js";
import { printDocument, downloadPdf, printReportHtml, downloadReportPdf } from "./pdf.js";
import { buildMonthlyReport, renderMonthlyReportHTML, REPORT_MONTH_NAMES } from "./report.js";
import { syncNow, getSyncStatus, connectDrive, SyncNotConfiguredError } from "./sync.js";
import {
  normalizeWhatsAppNumber, isUsableEmail, SHARE_TEMPLATES, SHARE_PLACEHOLDERS,
  DEFAULT_SHARE_TEMPLATES, getShareTemplates, renderShareTemplate, buildShareMessage, sampleShareValuesFor,
} from "./share.js";
import { exportBackup, importBackup } from "./backup.js";

const state = {
  view: "dashboard",
  deviceId: null,
  settings: null,
  customers: [],
  documents: [],
  payments: [],
  invFilter: "invoice",
  invSearch: "",
  quotSearch: "",
  receiptSearch: "",
  custSearch: "",
  financialMonth: "",
  sync: null,
  modal: null, // { kind, payload }
};

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

function toast(message, kind = "ok") {
  const wrap = $("#toasts");
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = message;
  wrap.appendChild(el);
  setTimeout(() => el.classList.add("show"), 10);
  setTimeout(() => {
    el.classList.remove("show");
    setTimeout(() => el.remove(), 300);
  }, 4200);
}

async function refreshData() {
  state.settings = await getSettings();
  state.customers = await listCustomers(state.deviceId);
  state.documents = await listDocuments();
  state.payments = await listPayments();
  state.sync = await getSyncStatus().catch(() => null);
  updateSyncPill();
}

function updateSyncPill() {
  const pill = $("#sync-pill");
  if (!pill) return;
  const online = navigator.onLine;
  const s = state.sync || {};
  if (!s.configured) {
    pill.textContent = online ? "● Online — local only" : "● Offline — local only";
    pill.className = "sync-pill local";
  } else if (!online) {
    pill.textContent = "● Offline — will sync later";
    pill.className = "sync-pill offline";
  } else if (s.lastSyncAt) {
    pill.textContent = `● Synced ${new Date(s.lastSyncAt).toLocaleString()}`;
    pill.className = "sync-pill synced";
  } else {
    pill.textContent = "● Drive connected — not synced yet";
    pill.className = "sync-pill local";
  }
  // On narrow screens the pill may ellipsise; keep the full status available.
  pill.title = pill.textContent;
}

function custById(id) {
  return state.customers.find((c) => c.id === id);
}

function statusPill(doc) {
  if (doc.status !== "issued") return `<span class="pill draft">Draft</span>`;
  if (DOC_TYPES[doc.type]?.payable) {
    const st = paymentStatus(documentTotal(doc), paidForDocument(state.payments, doc.id), creditsForDocument(state.documents, doc.id));
    return `<span class="pill ${st}">${PAYMENT_STATUS_LABEL[st]}</span>`;
  }
  return `<span class="pill issued">Issued</span>`;
}

// ---------------- Dashboard ----------------

function viewDashboard() {
  const today = todayISO();
  const month = today.slice(0, 7);
  const issuedInvoices = state.documents.filter(
    (d) => d.status === "issued" && (d.type === "invoice" || d.type === "proforma"),
  );
  const issuedTotal = round2(issuedInvoices.reduce((s, d) => s + documentTotal(d), 0));
  const todaysInvoices = issuedInvoices.filter((d) => d.date === today);
  const todaysTotal = round2(todaysInvoices.reduce((s, d) => s + documentTotal(d), 0));
  const issuedPayable = state.documents.filter((d) => d.status === "issued" && DOC_TYPES[d.type]?.payable);
  const outstanding = round2(issuedPayable.reduce((s, d) => s + outstandingFor(d, state.payments, state.documents), 0));
  const monthPayments = state.payments.filter((p) => p.date?.startsWith(month));
  const receivedMonth = round2(monthPayments.reduce((s, p) => s + p.amount, 0));
  const selectedMonth = /^\d{4}-\d{2}$/.test(state.financialMonth || "") ? state.financialMonth : month;
  const finance = monthlyFinancialSummary(state.payments, state.documents, selectedMonth);
  const financeMonthLabel = new Date(`${selectedMonth}-02T12:00:00`).toLocaleDateString("en-GB", { month: "long", year: "numeric" });
  const financeStatusClass = finance.status === "Profitable" ? "paid" : finance.status === "Loss" ? "unpaid" : "draft";
  const recent = [...state.documents]
    .sort((a, b) => String(b.updatedAt || b.date || "").localeCompare(String(a.updatedAt || a.date || "")))
    .slice(0, 6);

  const icon = (paths) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
  const icons = {
    document: icon('<path d="M6 2h8l4 4v16H6z"/><path d="M14 2v4h4"/>'),
    clock: icon('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'),
    banknote: icon('<rect x="2" y="6" width="20" height="12" rx="2"/><circle cx="12" cy="12" r="3"/>'),
    calendar: icon('<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>'),
    quote: icon('<path d="M6 2h8l4 4v16H6z"/><path d="M14 2v4h4M9 12h6M9 16h4"/>'),
    receipt: icon('<path d="M5 2h14v20l-2.3-1.4L14.4 22l-2.4-1.4L9.6 22l-2.3-1.4L5 22z"/><path d="M9 7h6M9 11h6M9 15h4"/>'),
    user: icon('<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-3.5 4.5-5 8-5s6.5 1.5 8 5"/>'),
  };

  const stats = [
    { label: "Total invoices", value: String(issuedInvoices.length), sub: `${fmtGHS(issuedTotal)} issued in total`, icon: icons.document, tone: "teal" },
    { label: "Total outstanding", value: fmtGHS(outstanding), sub: `${issuedPayable.length} payable document(s)`, icon: icons.clock, tone: "coral" },
    { label: "Payments received", value: fmtGHS(receivedMonth), sub: `this month · ${monthPayments.length} payment(s)`, icon: icons.banknote, tone: "green" },
    { label: "Today's invoices", value: String(todaysInvoices.length), sub: `${fmtGHS(todaysTotal)} issued today`, icon: icons.calendar, tone: "sage" },
  ];

  const quickActions = [
    { label: "Create Invoice", action: "new-document", type: "invoice", icon: icons.document, coral: true },
    { label: "New Quotation", action: "new-document", type: "quotation", icon: icons.quote },
    { label: "New Pro-forma", action: "new-document", type: "proforma", icon: icons.document },
    { label: "New Receipt", action: "new-document", type: "receipt", icon: icons.receipt },
    { label: "Record Payment", action: "nav", view: "payments", icon: icons.banknote },
    { label: "Add Customer", action: "new-customer", icon: icons.user },
  ];

  return `
  <div class="page-head">
    <div>
      <h1>Good ${new Date().getHours() < 12 ? "morning" : new Date().getHours() < 18 ? "afternoon" : "evening"}.</h1>
      <p class="muted welcome-line">${new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" })} · Data is saved on this device and works offline.</p>
    </div>
    <button class="btn coral btn-lg" data-action="new-document" data-type="invoice">+ Create Invoice</button>
  </div>

  <section class="stat-grid" aria-label="Summary">
    ${stats.map((s) => `<div class="stat">
      <div class="stat-top"><span class="stat-icon ${s.tone}">${s.icon}</span><span class="stat-label">${s.label}</span></div>
      <strong class="stat-value">${s.value}</strong>
      <span class="muted">${s.sub}</span>
    </div>`).join("")}
  </section>

  <section class="panel finance-panel" aria-label="Monthly Financial Summary">
    <div class="panel-head finance-head">
      <div>
        <h2>Monthly Financial Summary</h2>
        <p class="muted finance-note">Estimated cash surplus/deficit for ${financeMonthLabel}: payments received in the month minus production/service costs recorded in the month. This is not formal accounting profit.</p>
      </div>
      <div class="finance-head-actions">
        <label class="finance-month">Month <input id="financial-month" type="month" value="${selectedMonth}"></label>
        <button class="btn" type="button" data-action="open-monthly-report">Monthly Report</button>
      </div>
    </div>
    <div class="finance-grid">
      <div class="finance-item"><span class="finance-label">Payments received</span><strong class="finance-value">${fmtGHS(finance.paymentsReceived)}</strong></div>
      <div class="finance-item"><span class="finance-label">Total production/service costs</span><strong class="finance-value">${fmtGHS(finance.productionCosts)}</strong></div>
      <div class="finance-item"><span class="finance-label">Estimated profit/loss</span><strong class="finance-value">${fmtGHS(finance.estimatedProfitLoss)}</strong><span class="pill ${financeStatusClass}">${finance.status}</span></div>
    </div>
  </section>

  <section class="panel">
    <div class="panel-head"><h2>Quick actions</h2></div>
    <div class="quick-grid">
      ${quickActions.map((q) => `<button class="quick-action${q.coral ? " coral" : ""}" data-action="${q.action}"${q.type ? ` data-type="${q.type}"` : ""}${q.view ? ` data-view="${q.view}"` : ""}><span class="stat-icon ${q.coral ? "" : "teal"}">${q.icon}</span>${q.label}</button>`).join("")}
    </div>
  </section>

  <section class="panel">
    <div class="panel-head"><h2>Recent documents</h2>
      <button class="btn" data-action="nav" data-view="invoices">All invoices →</button></div>
    ${recent.length ? `<div class="table-wrap"><table class="table"><thead><tr><th>Type</th><th>Number</th><th>Customer</th><th>Date</th><th class="num">Total</th><th>Status</th><th></th></tr></thead>
    <tbody>${recent.map((d) => `<tr>
      <td>${labelFor(d.type)}</td>
      <td><strong>${escapeHtml(d.number || "— draft")}</strong></td>
      <td>${escapeHtml(d.customerSnapshot?.name || custById(d.customerId)?.name || "—")}</td>
      <td>${fmtDate(d.date)}</td>
      <td class="num">${fmtMoney(documentTotal(d))}</td>
      <td>${statusPill(d)}</td>
      <td><button class="btn small" data-action="open-document" data-id="${d.id}">View</button></td>
    </tr>`).join("")}</tbody></table></div>`
    : `<p class="muted">No documents yet. Tap <strong>Create Invoice</strong> to make your first one.</p>`}
  </section>`;
}

function matchesSearch(d, q) {
  if (!q) return true;
  return (d.number || "").toLowerCase().includes(q)
    || (d.customerSnapshot?.name || "").toLowerCase().includes(q)
    || (custById(d.customerId)?.name || "").toLowerCase().includes(q);
}

function invoiceRow(d, { showType = true } = {}) {
  const paid = paidForDocument(state.payments, d.id);
  const bal = DOC_TYPES[d.type]?.payable ? outstandingFor(d, state.payments, state.documents) : 0;
  const canEdit = d.status === "draft" || (d.status === "issued" && EDITABLE_ISSUED_TYPES.includes(d.type));
  return `<tr>
    ${showType ? `<td>${labelFor(d.type)}</td>` : ""}
    <td><strong>${escapeHtml(d.number || "— draft")}</strong></td>
    <td>${escapeHtml(d.customerSnapshot?.name || custById(d.customerId)?.name || "—")}</td>
    <td>${fmtDate(d.date)}</td>
    <td>${d.dueDate ? fmtDate(d.dueDate) : "—"}</td>
    <td class="num">${fmtMoney(documentTotal(d))}</td>
    <td class="num">${DOC_TYPES[d.type]?.payable ? fmtMoney(paid) : "—"}</td>
    <td class="num">${DOC_TYPES[d.type]?.payable ? fmtMoney(bal) : "—"}</td>
    <td>${statusPill(d)}</td>
    <td class="row-actions">
      <button class="btn small" data-action="open-document" data-id="${d.id}">View</button>
      ${canEdit ? `<button class="btn small" data-action="edit-document" data-id="${d.id}">Edit</button>` : ""}
      ${DOC_TYPES[d.type]?.payable && d.status === "issued" && bal > 0.005 ? `<button class="btn small primary" data-action="record-payment-for" data-id="${d.id}">Record Payment</button>` : ""}
    </td></tr>`;
}

// ---------------- Documents ----------------

function viewInvoices() {
  const q = state.invSearch.toLowerCase();
  const types = ["invoice", "proforma", "creditNote"];
  const counts = Object.fromEntries(types.map((tp) => [tp, state.documents.filter((d) => d.type === tp).length]));
  const rows = state.documents.filter((d) => types.includes(d.type) && (state.invFilter === "all" || d.type === state.invFilter) && matchesSearch(d, q));
  const segments = [
    ["invoice", "Invoices"],
    ["proforma", "Pro-forma"],
    ["creditNote", "Credit Notes"],
    ["all", "All"],
  ];
  return `
  <div class="page-head">
    <h1>Invoices</h1>
    <div class="actions">
      <input class="search" type="search" placeholder="Search number or customer…" value="${escapeHtml(state.invSearch)}" data-input="invSearch">
      <button class="btn" data-action="new-document" data-type="proforma">+ Pro-forma</button>
      <button class="btn" data-action="new-document" data-type="creditNote">+ Credit Note</button>
      <button class="btn" data-action="nav" data-view="payments">Payments</button>
      <button class="btn primary btn-lg" data-action="new-document" data-type="invoice">+ New Invoice</button>
    </div>
  </div>
  <div class="segmented" role="tablist" aria-label="Invoice document types">
    ${segments.map(([key, label]) => `<button class="seg-btn ${state.invFilter === key ? "active" : ""}" data-action="inv-filter" data-filter="${key}" role="tab" aria-selected="${state.invFilter === key}">${label} (${key === "all" ? state.documents.filter((d) => types.includes(d.type)).length : counts[key]})</button>`).join("")}
  </div>
  <p class="muted">Credit notes reduce the balance of an invoice. Pro-forma invoices can be paid like invoices.</p>
  ${rows.length ? `<div class="table-wrap"><table class="table"><thead><tr><th>Type</th><th>Number</th><th>Customer</th><th>Date</th><th>Due</th><th class="num">Total</th><th class="num">Paid</th><th class="num">Balance</th><th>Status</th><th></th></tr></thead>
  <tbody>${rows.map((d) => invoiceRow(d)).join("")}</tbody></table></div>`
  : `<p class="muted panel">No ${state.invFilter === "all" ? "invoices" : labelFor(state.invFilter).toLowerCase()} found. Create one with the button above.</p>`}`;
}

function viewQuotations() {
  const q = state.quotSearch.toLowerCase();
  const rows = state.documents.filter((d) => d.type === "quotation" && matchesSearch(d, q));
  return `
  <div class="page-head">
    <h1>Quotations</h1>
    <div class="actions">
      <input class="search" type="search" placeholder="Search number or customer…" value="${escapeHtml(state.quotSearch)}" data-input="quotSearch">
      <button class="btn primary btn-lg" data-action="new-document" data-type="quotation">+ New Quotation</button>
    </div>
  </div>
  <p class="muted">Quotations are valid for the number of days set when created (default ${state.settings.quotationValidityDays}). Issue an invoice when the customer accepts.</p>
  ${rows.length ? `<div class="table-wrap"><table class="table"><thead><tr><th>Number</th><th>Customer</th><th>Date</th><th>Valid until</th><th class="num">Total</th><th>Status</th><th></th></tr></thead>
  <tbody>${rows.map((d) => {
    const validUntil = addDays(d.date, d.validDays || state.settings.quotationValidityDays || 5);
    const expired = d.status === "issued" && validUntil < todayISO();
    return `<tr>
      <td><strong>${escapeHtml(d.number || "— draft")}</strong></td>
      <td>${escapeHtml(d.customerSnapshot?.name || custById(d.customerId)?.name || "—")}</td>
      <td>${fmtDate(d.date)}</td>
      <td>${d.status === "issued" ? fmtDate(validUntil) : "—"}</td>
      <td class="num">${fmtMoney(documentTotal(d))}</td>
      <td>${d.status === "draft" ? `<span class="pill draft">Draft</span>` : expired ? `<span class="pill unpaid">Expired</span>` : `<span class="pill issued">Open</span>`}</td>
      <td class="row-actions">
        <button class="btn small" data-action="open-document" data-id="${d.id}">View</button>
        ${d.status === "draft" || d.status === "issued" ? `<button class="btn small" data-action="edit-document" data-id="${d.id}">Edit</button>` : ""}
      </td></tr>`;
  }).join("")}</tbody></table></div>`
  : `<p class="muted panel">No quotations yet. Create your first quotation.</p>`}`;
}

function viewReceipts() {
  const q = state.receiptSearch.toLowerCase();
  const rows = state.documents.filter((d) => d.type === "receipt" && matchesSearch(d, q));
  return `
  <div class="page-head">
    <h1>Receipts</h1>
    <div class="actions">
      <input class="search" type="search" placeholder="Search number or customer…" value="${escapeHtml(state.receiptSearch)}" data-input="receiptSearch">
      <button class="btn primary btn-lg" data-action="new-document" data-type="receipt">+ New Receipt</button>
    </div>
  </div>
  <p class="muted">Receipts are issued automatically when you record a payment, or create one here for cash received.</p>
  ${rows.length ? `<div class="table-wrap"><table class="table"><thead><tr><th>Number</th><th>Customer</th><th>Date</th><th>Description</th><th class="num">Amount</th><th>Status</th><th></th></tr></thead>
  <tbody>${rows.map((d) => `<tr>
      <td><strong>${escapeHtml(d.number || "— draft")}</strong></td>
      <td>${escapeHtml(d.customerSnapshot?.name || custById(d.customerId)?.name || "—")}</td>
      <td>${fmtDate(d.date)}</td>
      <td>${escapeHtml(d.items?.[0]?.desc || "—")}</td>
      <td class="num">${fmtMoney(documentTotal(d))}</td>
      <td>${statusPill(d)}</td>
      <td><button class="btn small" data-action="open-document" data-id="${d.id}">View</button></td>
    </tr>`).join("")}</tbody></table></div>`
  : `<p class="muted panel">No receipts yet. Record a payment on an invoice to issue one automatically.</p>`}`;
}

// ---------------- Customers ----------------

function viewCustomers() {
  const q = state.custSearch.toLowerCase();
  const rows = state.customers.filter((c) => !q || c.name.toLowerCase().includes(q) || (c.phone || "").toLowerCase().includes(q) || (c.email || "").toLowerCase().includes(q));
  return `
  <div class="panel-head"><h1>Customers</h1>
    <div class="actions">
      <input class="search" type="search" placeholder="Search name, phone or email…" value="${escapeHtml(state.custSearch)}" data-input="custSearch">
      <button class="btn primary" data-action="new-customer">+ New Customer</button>
    </div></div>
  ${rows.length ? `<table class="table"><thead><tr><th>Name</th><th>Attn</th><th>Location</th><th>Phone</th><th>Email</th><th class="num">Outstanding</th><th></th></tr></thead>
  <tbody>${rows.map((c) => {
    const outstanding = state.documents
      .filter((d) => d.customerId === c.id && d.status === "issued" && DOC_TYPES[d.type]?.payable)
      .reduce((s, d) => s + outstandingFor(d, state.payments, state.documents), 0);
    return `<tr><td><strong>${escapeHtml(c.name)}</strong></td><td>${escapeHtml(c.attn || "—")}</td><td>${escapeHtml(c.address || "—")}</td>
      <td>${escapeHtml(c.phone || "—")}</td><td>${escapeHtml(c.email || "—")}</td><td class="num">${fmtMoney(outstanding)}</td>
      <td class="row-actions"><button class="btn small" data-action="edit-customer" data-id="${c.id}">Edit</button>
      <button class="btn small danger" data-action="delete-customer" data-id="${c.id}">Delete</button></td></tr>`;
  }).join("")}</tbody></table>` : `<p class="muted panel">No customers yet. Add your first customer.</p>`}`;
}

// ---------------- Payments ----------------

function viewPayments() {
  return `
  <div class="page-head"><h1>Payments</h1>
    <div class="actions">
      <button class="btn" data-action="nav" data-view="invoices">← Invoices</button>
      <button class="btn primary" data-action="record-payment">+ Record Payment</button>
    </div></div>
  ${state.payments.length ? `<table class="table"><thead><tr><th>Date</th><th>Document</th><th>Customer</th><th>Method</th><th>Reference</th><th class="num">Amount</th><th></th></tr></thead>
  <tbody>${state.payments.map((p) => `<tr>
    <td>${fmtDate(p.date)}</td><td><strong>${escapeHtml(p.documentNumber || "—")}</strong></td>
    <td>${escapeHtml(custById(p.customerId)?.name || "—")}</td><td>${escapeHtml(p.method)}</td><td>${escapeHtml(p.reference || "—")}</td>
    <td class="num">${fmtMoney(p.amount)}</td>
    <td><button class="btn small danger" data-action="delete-payment" data-id="${p.id}">Delete</button></td></tr>`).join("")}</tbody></table>
  <p class="muted">Total recorded: <strong>${fmtGHS(round2(state.payments.reduce((s, p) => s + p.amount, 0)))}</strong></p>`
  : `<p class="muted panel">No payments recorded yet. Record a payment against an issued invoice or pro-forma invoice.</p>`}`;
}

// ---------------- Settings ----------------

function sharePreviewText(meta, templates) {
  const values = sampleShareValuesFor(meta.doc, state.settings.businessName);
  const rendered = buildShareMessage({ docType: meta.doc, channel: meta.channel, templates, values });
  return meta.channel === "email" ? `Subject: ${rendered.subject}\n\n${rendered.body}` : rendered;
}

function updateSharePreview(container) {
  if (!container) return;
  const meta = SHARE_TEMPLATES.find((t) => t.key === container.dataset.template);
  if (!meta) return;
  const get = (field) => container.querySelector(`[data-share-field="${field}"]`)?.value || "";
  const own = meta.channel === "email"
    ? { [meta.key]: { subject: get("subject"), body: get("body") } }
    : { [meta.key]: get("body") };
  const templates = { ...getShareTemplates(state.settings), ...own };
  const preview = container.querySelector("[data-share-preview]");
  if (preview) preview.textContent = sharePreviewText(meta, templates);
}

function readShareTemplatesFromForm(form) {
  const templates = getShareTemplates(state.settings);
  for (const meta of SHARE_TEMPLATES) {
    const container = form.querySelector(`.share-template[data-template="${meta.key}"]`);
    if (!container) continue;
    const get = (field) => container.querySelector(`[data-share-field="${field}"]`)?.value || "";
    if (meta.channel === "email") {
      templates[meta.key] = { subject: get("subject").trim(), body: get("body").trim() };
    } else {
      templates[meta.key] = get("body").trim();
    }
  }
  return templates;
}

function viewShareTemplates(s) {
  const templates = getShareTemplates(s);
  const blocks = SHARE_TEMPLATES.map((meta) => {
    const fields = meta.channel === "email"
      ? `<label>Email subject <input name="tpl_${meta.key}_subject" data-share-field="subject" value="${escapeHtml(templates[meta.key].subject)}"></label>
         <label>Message <textarea name="tpl_${meta.key}_body" data-share-field="body" rows="6">${escapeHtml(templates[meta.key].body)}</textarea></label>`
      : `<label>Message <textarea name="tpl_${meta.key}" data-share-field="body" rows="6">${escapeHtml(templates[meta.key])}</textarea></label>`;
    return `
    <div class="share-template" data-template="${meta.key}" data-doc="${meta.doc}" data-channel="${meta.channel}">
      <div class="share-template-head">
        <h3>${escapeHtml(meta.label)}</h3>
        <button class="btn small" type="button" data-action="share-template-reset" data-template="${meta.key}">Restore default</button>
      </div>
      ${fields}
      <h4>Preview (sample information)</h4>
      <pre class="share-preview" data-share-preview>${escapeHtml(sharePreviewText(meta, templates))}</pre>
    </div>`;
  }).join("");
  const placeholders = SHARE_PLACEHOLDERS.map((p) => `{${p}}`).join("  ");
  return `
  <form id="share-form" class="panel form">
    <h2>Sharing Messages <span class="muted">(WhatsApp &amp; email, per document type)</span></h2>
    <p class="muted">Edit each template, check the live preview, then save. Placeholders are replaced with the actual document details when you share; anything unavailable is left out cleanly. Templates are saved on this device and sync with your Google Drive settings.</p>
    <p class="small muted">Available placeholders: ${escapeHtml(placeholders)}</p>
    ${blocks}
    <div class="actions"><button class="btn primary" type="submit">Save sharing messages</button></div>
  </form>`;
}

function viewSettings() {
  const s = state.settings;
  const sync = state.sync || {};
  return `
  <h1>Settings</h1>
  <form id="settings-form" class="panel form">
    <h2>Business details <span class="muted">(printed on every document)</span></h2>
    <div class="grid2">
      <label>Business name <input name="businessName" value="${escapeHtml(s.businessName)}"></label>
      <label>Location <input name="location" value="${escapeHtml(s.location)}"></label>
      <label>Phone 1 <input name="phone1" value="${escapeHtml(s.phone1)}"></label>
      <label>Phone 2 <input name="phone2" value="${escapeHtml(s.phone2)}"></label>
      <label>Email <input name="email" value="${escapeHtml(s.email)}"></label>
      <label>Tagline <input name="tagline" value="${escapeHtml(s.tagline)}"></label>
      <label>Services (one per line)<textarea name="services" rows="4">${escapeHtml((s.services || []).join("\n"))}</textarea></label>
      <label>Quotation validity (days) <input name="quotationValidityDays" type="number" min="1" value="${s.quotationValidityDays}"></label>
    </div>
    <h2>Payment details</h2>
    <div class="grid2">
      <label>MoMo account name <input name="momoName" value="${escapeHtml(s.momoName)}"></label>
      <label>MoMo merchant ID <input name="momoMerchantId" value="${escapeHtml(s.momoMerchantId)}"></label>
      <label>Other networks number <input name="otherNetworks" value="${escapeHtml(s.otherNetworks)}"></label>
      <label>Default payment terms<textarea name="defaultTerms" rows="3">${escapeHtml(s.defaultTerms)}</textarea></label>
    </div>
    <button class="btn primary" type="submit">Save settings</button>
  </form>

  <form id="sync-form" class="panel form">
    <h2>Google Drive sync</h2>
    <p class="muted">Syncs a private backup snapshot to your Google Drive <em>app data folder</em> only — the app cannot see your other Drive files. Works on any device with the same Google account. The app works fully offline without this.</p>
    <label>Google OAuth Client ID (Web application)
      <input name="googleClientId" value="${escapeHtml(s.googleClientId)}" placeholder="xxxx.apps.googleusercontent.com" autocomplete="off">
    </label>
    <label class="check"><input name="syncEnabled" type="checkbox" ${s.syncEnabled ? "checked" : ""}> Enable automatic sync (every 10 minutes + when back online)</label>
    <p class="muted">Status: ${sync.configured ? `Configured. ${sync.lastSyncAt ? `Last sync: ${new Date(sync.lastSyncAt).toLocaleString()} — ${escapeHtml(sync.lastSyncResult || "")}` : "Not synced yet."}` : "Not configured."}</p>
    <div class="actions">
      <button class="btn" type="button" data-action="drive-connect">Connect Google Drive</button>
      <button class="btn primary" type="button" data-action="drive-sync">Sync now</button>
    </div>
    <p class="muted small">Setup: Google Cloud Console → enable Drive API → OAuth 2.0 Client ID (Web) → add this site's exact origin, <strong>${escapeHtml(window.location.origin)}</strong>, under Authorised JavaScript origins (scheme + host + port only, no path — for local testing that is http://localhost:8000). See ARCHITECTURE.md.</p>
  </form>

  ${viewShareTemplates(s)}

  <section class="panel">
    <h2>Backup &amp; data</h2>
    <p class="muted">Export a full JSON backup (customers, documents, payments, settings). Import merges by newest version — safe to restore on another device.</p>
    <div class="actions">
      <button class="btn" data-action="backup-export">Export backup (JSON)</button>
      <label class="btn file-btn">Import backup (JSON)<input type="file" accept="application/json,.json" hidden data-action-file="import-backup"></label>
      <button class="btn" data-action="load-sample">Load SACO sample data</button>
      <button class="btn danger" data-action="wipe-data">Erase all local data…</button>
    </div>
  </section>`;
}

// ---------------- Modals ----------------

function openModal(html, extraClass = "") {
  state.modal = true;
  $("#modal-root").innerHTML = `<div class="modal-backdrop" data-action="modal-backdrop"><div class="modal ${extraClass}" role="dialog" aria-modal="true">${html}</div></div>`;
}

function closeModal() {
  state.modal = null;
  $("#modal-root").innerHTML = "";
}

// Fit the on-screen document preview to the viewer width by scaling the
// fixed 794px sheet (CSS transform only). The sheet itself — column
// widths, wrapping, banner, typography — is never reflowed, and the
// separate #print-root sheet behind Print/PDF download is unaffected.
function fitDocumentPreview() {
  const scroller = $(".viewer-scroll");
  const scaler = $(".doc-preview-scale");
  const inner = $(".doc-preview-inner");
  const page = $(".doc-preview-inner .doc-page");
  if (!scroller || !scaler || !inner || !page) return;
  const naturalWidth = 794;
  const available = Math.max(1, scroller.clientWidth);
  const scale = Math.min(1, available / naturalWidth);
  scaler.style.width = `${Math.round(naturalWidth * scale)}px`;
  scaler.style.height = `${Math.ceil(page.offsetHeight * scale)}px`;
  inner.style.transform = `scale(${scale})`;
}
window.addEventListener("resize", fitDocumentPreview);

async function customerEditor(customer = null) {
  openModal(`
    <h2>${customer ? "Edit customer" : "New customer"}</h2>
    <form id="customer-form" class="form">
      <label>Name * <input name="name" required value="${escapeHtml(customer?.name || "")}"></label>
      <label>Attn <input name="attn" value="${escapeHtml(customer?.attn || "")}"></label>
      <label>Location / Address <input name="address" value="${escapeHtml(customer?.address || "")}"></label>
      <label>Phone <input name="phone" value="${escapeHtml(customer?.phone || "")}"></label>
      <label>Email <input name="email" type="email" value="${escapeHtml(customer?.email || "")}"></label>
      <label>Notes <textarea name="notes" rows="2">${escapeHtml(customer?.notes || "")}</textarea></label>
      <div class="actions"><button class="btn" type="button" data-action="modal-close">Cancel</button>
      <button class="btn primary" type="submit">${customer ? "Save changes" : "Add customer"}</button></div>
    </form>`);
  $("#customer-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    try {
      await saveCustomer({ id: customer?.id, name: f.get("name"), attn: f.get("attn"), address: f.get("address"), phone: f.get("phone"), email: f.get("email"), notes: f.get("notes") }, state.deviceId);
      closeModal();
      await refreshData();
      render();
      toast("Customer saved.");
    } catch (err) { toast(err.message, "error"); }
  });
}

async function documentEditor(docInput = null) {
  const isEdit = !!docInput;
  const doc = docInput || blankDocument(state._newType || "invoice");
  const isIssuedEdit = isEdit && doc.status === "issued";
  if (isIssuedEdit && !EDITABLE_ISSUED_TYPES.includes(doc.type)) {
    toast("Receipts and credit notes cannot be edited after issue — they are payment records.", "error");
    return;
  }
  const nextNo = await peekNextNumber(doc.type, doc.date).catch(() => "");
  const customerOptions = state.customers
    .map((c) => `<option value="${c.id}" ${c.id === doc.customerId ? "selected" : ""}>${escapeHtml(c.name)}</option>`)
    .join("");
  const creditOptions = state.documents
    .filter((d) => d.type === "invoice" || d.type === "proforma")
    .filter((d) => d.status === "issued")
    .filter((d) => !doc.customerId || d.customerId === doc.customerId)
    .map((d) => `<option value="${d.id}" ${d.id === doc.creditAgainst ? "selected" : ""}>${escapeHtml(d.number)} — ${escapeHtml(d.customerSnapshot?.name || "")}</option>`)
    .join("");
  const snap = doc.customerSnapshot || {};
  state._editorBaseDoc = doc;
  openModal(`
    <div class="doc-split-head">
    <h2>${isIssuedEdit ? `Correct issued ${labelFor(doc.type)} — ${escapeHtml(doc.number)}` : isEdit ? `Edit ${labelFor(doc.type)}` : `New ${labelFor(doc.type)}`}</h2>
    <p class="muted">Number: <strong id="next-number-label">${escapeHtml(doc.number || `Next on issue: ${nextNo}`)}</strong> · Status: ${doc.status}${isIssuedEdit ? " · Corrections keep the number and all payment/receipt records; the change is recorded in the correction history." : ""}</p>
    </div>
    <div class="doc-split-body">
    <form id="document-form" class="form doc-edit-panel">
      <div class="doc-edit-fields">
      <div class="grid2">
        <label>Type
          <select name="type" ${isEdit ? "disabled" : ""}>
            ${DOC_TYPE_ORDER.map((t) => `<option value="${t}" ${t === doc.type ? "selected" : ""}>${labelFor(t)}</option>`).join("")}
          </select>
        </label>
        ${isIssuedEdit ? `
        <label>Customer name * <input name="snapName" required value="${escapeHtml(snap.name || "")}"></label>
        <label>Attn <input name="snapAttn" value="${escapeHtml(snap.attn || "")}"></label>
        <label>Billing address <input name="snapAddress" value="${escapeHtml(snap.address || "")}"></label>
        <label>Telephone <input name="snapPhone" value="${escapeHtml(snap.phone || "")}"></label>
        <label class="check span2"><input name="updateCustomer" type="checkbox" checked> Also update this customer's record with these details</label>
        ` : `<label>Customer * <select name="customerId" required><option value="">— select —</option>${customerOptions}</select></label>`}
        <label>Date <input name="date" type="date" required value="${doc.date}"></label>
        <label>Due date <input name="dueDate" type="date" value="${doc.dueDate || ""}"></label>
        <label id="production-cost-field" hidden>Production/Service Cost (GH₵) <span class="muted">(internal only — never printed)</span> <input name="productionCost" type="number" min="0" step="0.01" inputmode="decimal" placeholder="0.00" value="${doc.productionCost ? escapeHtml(doc.productionCost) : ""}"></label>
        <label id="valid-days-field" hidden>Valid for (days) <input name="validDays" type="number" min="1" value="${doc.validDays || state.settings.quotationValidityDays || 5}"></label>
        <label id="credit-against-field" hidden>Credit against (invoice / pro-forma)<select name="creditAgainst" id="credit-against-select"><option value="">— none —</option>${creditOptions}</select></label>
      </div>
      <h3>Items</h3>
      <table class="items-editor"><thead><tr><th>Qty</th><th>Description</th><th>Unit cost (GH₵)</th><th>Line total</th><th></th></tr></thead>
      <tbody id="items-body">
        ${doc.items.map(itemRow).join("")}
      </tbody></table>
      <button class="btn small" type="button" data-action="add-item-row">+ Add item</button>
      <div class="grid2">
        <label>Discount (%) <input name="discountPct" type="number" step="0.01" min="0" max="100" value="${doc.discountPct || 0}"></label>
        <label>Notes <textarea name="notes" rows="2">${escapeHtml(doc.notes || "")}</textarea></label>
        <label class="span2">Payment terms <textarea name="terms" rows="2">${escapeHtml(doc.terms || state.settings.defaultTerms)}</textarea></label>
      </div>
      <p class="muted">Total preview: <strong id="doc-total-preview">${fmtMoney(documentTotal(doc))}</strong></p>
      ${isIssuedEdit ? `<p class="issued-warning" id="issued-warning" hidden></p>` : ""}
      </div>
      <div class="actions doc-split-footer">
        <button class="btn" type="button" data-action="modal-close">Cancel</button>
        ${isIssuedEdit
          ? `<button class="btn primary" type="submit" name="mode" value="save">Save Changes</button>`
          : `<button class="btn" type="submit" name="mode" value="draft">Save draft</button>
             <button class="btn primary" type="submit" name="mode" value="issue">Save &amp; Issue ${labelFor(doc.type)}</button>`}
      </div>
    </form>
    <div class="doc-split-divider" data-split-divider role="separator" aria-orientation="vertical" tabindex="0" title="Drag to resize the editing and preview panels"></div>
    <aside class="doc-preview-panel" aria-label="Live document preview">
      <div class="doc-preview-toolbar">
        <span class="muted small"><strong>Live preview</strong></span>
        <button class="btn small" type="button" data-preview-act="out" title="Zoom out">−</button>
        <span class="small muted" data-preview-zoom>Fit</span>
        <button class="btn small" type="button" data-preview-act="in" title="Zoom in">+</button>
        <button class="btn small" type="button" data-preview-act="fit">Fit</button>
        <button class="btn small" type="button" data-preview-act="prev" title="Previous page">‹</button>
        <span class="small muted" data-preview-pages>Page 1 of 1</span>
        <button class="btn small" type="button" data-preview-act="next" title="Next page">›</button>
      </div>
      <div class="viewer-scroll doc-preview doc-editor-preview" data-editor-preview-scroll>
        <div class="doc-preview-scale"><div class="doc-preview-inner" data-editor-preview-inner></div></div>
      </div>
    </aside>
    </div>
    <div class="doc-resize-handles" aria-hidden="true">
      <div class="doc-resize doc-resize-l" data-win-resize="l" title="Drag to resize"></div>
      <div class="doc-resize doc-resize-r" data-win-resize="r" title="Drag to resize"></div>
      <div class="doc-resize doc-resize-t" data-win-resize="t" title="Drag to resize"></div>
      <div class="doc-resize doc-resize-b" data-win-resize="b" title="Drag to resize"></div>
      <div class="doc-resize doc-resize-se" data-win-resize="br" title="Drag to resize"></div>
    </div>`, `${SHAREABLE_TYPES.includes(doc.type) ? "doc-split" : ""} ${RESIZABLE_TYPES.includes(doc.type) ? "doc-resizable" : ""}`.trim());
  const form = $("#document-form");
  if (isIssuedEdit) {
    form.dataset.issuedEdit = "1";
    form.dataset.paid = String(paidForDocument(state.payments, doc.id));
  }
  // Type-specific fields are always in the DOM; visibility follows the type,
  // so switching type mid-edit keeps working (previously they vanished).
  const syncTypeFields = async () => {
    const type = form.type.value;
    // Split workspace applies to invoice/quotation/receipt editors only;
    // switching to pro-forma/credit-note restores the single-column window.
    $(".modal")?.classList.toggle("doc-split", SHAREABLE_TYPES.includes(type));
    // Compact default + manual window resizing: invoice/quotation only.
    // Switching away clears any pixel-pinned resize styles so the standard
    // centred modal (e.g. receipt at its usual width) is restored.
    const resizableModal = $(".modal");
    resizableModal?.classList.toggle("doc-resizable", RESIZABLE_TYPES.includes(type));
    if (resizableModal && !RESIZABLE_TYPES.includes(type)) {
      resizableModal.style.position = "";
      resizableModal.style.left = "";
      resizableModal.style.top = "";
      resizableModal.style.width = "";
      resizableModal.style.height = "";
      resizableModal.style.maxHeight = "";
      resizableModal.style.margin = "";
    }
    $("#valid-days-field").hidden = type !== "quotation";
    $("#credit-against-field").hidden = type !== "creditNote" || isIssuedEdit;
    $("#production-cost-field").hidden = !(type === "invoice" || type === "proforma") || isIssuedEdit;
    refreshEditorPreview();
    if (!isEdit) {
      const n = await peekNextNumber(type, form.date.value).catch(() => "");
      const label = $("#next-number-label");
      if (label && n) label.textContent = `Next on issue: ${n}`;
    }
  };
  const refreshCreditOptions = () => {
    const select = $("#credit-against-select");
    if (!select) return;
    const keep = select.value;
    select.innerHTML = `<option value="">— none —</option>` + state.documents
      .filter((d) => (d.type === "invoice" || d.type === "proforma") && d.status === "issued" && (!form.customerId?.value || d.customerId === form.customerId.value))
      .map((d) => `<option value="${d.id}" ${d.id === keep ? "selected" : ""}>${escapeHtml(d.number)} — ${escapeHtml(d.customerSnapshot?.name || "")}</option>`)
      .join("");
  };
  form.type.addEventListener("change", syncTypeFields);
  form.date.addEventListener("change", syncTypeFields);
  if (form.customerId) form.customerId.addEventListener("change", refreshCreditOptions);
  syncTypeFields();
  // Live preview (desktop split): initial render, zoom/page controls,
  // panel refit on resize, and a draggable divider between the panels.
  refreshEditorPreview();
  const previewScroll = $("[data-editor-preview-scroll]");
  previewScroll?.addEventListener("scroll", () => updateEditorPreviewPages(), { passive: true });
  $$("[data-preview-act]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const info = editorPreviewPageInfo();
      if (!info) return;
      const act = btn.dataset.previewAct;
      if (act === "fit") editorPreviewZoom = 0;
      else if (act === "in") editorPreviewZoom = Math.min(2, (editorPreviewZoom || info.scale) * 1.25);
      else if (act === "out") editorPreviewZoom = Math.max(0.3, (editorPreviewZoom || info.scale) / 1.25);
      else if (act === "prev" || act === "next") {
        const target = Math.min(info.pages, Math.max(1, info.cur + (act === "next" ? 1 : -1)));
        info.scroller.scrollTo({ top: (target - 1) * info.pageH, behavior: "smooth" });
        return;
      } else return;
      fitEditorPreview();
    });
  });
  const divider = $("[data-split-divider]");
  const splitBody = $(".doc-split-body");
  if (divider && splitBody) {
    const setSplit = (clientX) => {
      const r = splitBody.getBoundingClientRect();
      if (!r.width) return;
      const pct = Math.min(62, Math.max(38, ((clientX - r.left) / r.width) * 100));
      splitBody.style.setProperty("--split-left", `${pct}%`);
      fitEditorPreview();
    };
    let dragging = false;
    divider.addEventListener("pointerdown", (e) => {
      dragging = true;
      try { divider.setPointerCapture(e.pointerId); } catch { /* noop */ }
      setSplit(e.clientX);
    });
    divider.addEventListener("pointermove", (e) => { if (dragging) setSplit(e.clientX); });
    divider.addEventListener("pointerup", () => { dragging = false; });
    divider.addEventListener("pointercancel", () => { dragging = false; });
    divider.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      e.preventDefault();
      const cur = parseFloat(getComputedStyle(splitBody).getPropertyValue("--split-left")) || 46;
      splitBody.style.setProperty("--split-left", `${Math.min(62, Math.max(38, cur + (e.key === "ArrowRight" ? 2 : -2)))}%`);
      fitEditorPreview();
    });
  }
  // Manual window resize (invoice/quotation editors; no-op for others).
  const splitModalEl = $(".modal.doc-split");
  if (splitModalEl) attachEditorWindowResize(splitModalEl);
  window.removeEventListener("resize", fitEditorPreview);
  window.addEventListener("resize", fitEditorPreview);
  form.addEventListener("input", updateTotalPreview);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const submittedMode = e.submitter?.value || "draft";
    const f = new FormData(form);
    const items = $$("#items-body tr").map((tr) => ({
      qty: Number(tr.querySelector("[data-field='qty']").value) || 0,
      desc: tr.querySelector("[data-field='desc']").value,
      unitPrice: Number(tr.querySelector("[data-field='unitPrice']").value) || 0,
    }));
    try {
      if (isIssuedEdit) {
        const result = await saveIssuedEdit(
          {
            id: doc.id,
            date: f.get("date"),
            dueDate: f.get("dueDate"),
            validDays: Number(f.get("validDays")) || doc.validDays || 5,
            items,
            discountPct: Number(f.get("discountPct")) || 0,
            notes: f.get("notes"),
            terms: f.get("terms"),
            snapshot: {
              name: f.get("snapName"),
              attn: f.get("snapAttn"),
              address: f.get("snapAddress"),
              phone: f.get("snapPhone"),
            },
          },
          state.deviceId,
          { updateCustomer: !!f.get("updateCustomer") },
        );
        closeModal();
        await refreshData();
        render();
        if (!result.changed) {
          toast("No changes to save — the document is unchanged.");
        } else {
          toast(`Changes saved on ${result.record.number}. Print or Download PDF to regenerate.`);
        }
        return;
      }
      const data = {
        id: isEdit ? doc.id : undefined,
        type: form.type.value,
        customerId: f.get("customerId"),
        date: f.get("date"),
        dueDate: f.get("dueDate"),
        validDays: Number(f.get("validDays")) || (state.settings.quotationValidityDays || 5),
        creditAgainst: f.get("creditAgainst") || "",
        productionCost: f.get("productionCost"),
        items,
        discountPct: Number(f.get("discountPct")) || 0,
        notes: f.get("notes"),
        terms: f.get("terms"),
      };
      const saved = await saveDocument(data, state.deviceId);
      const issued = submittedMode === "issue" ? await issueDocument(saved.id, state.deviceId) : saved;
      closeModal();
      await refreshData();
      render();
      toast(submittedMode === "issue" ? `${labelFor(data.type)} issued: ${issued.number}.` : "Draft saved.");
    } catch (err) { toast(err.message, "error"); }
  });
}

function itemRow(it = { qty: 1, desc: "", unitPrice: 0 }) {
  return `<tr>
    <td data-label="Quantity"><input data-field="qty" type="number" step="0.01" min="0" aria-label="Quantity" value="${it.qty}"></td>
    <td data-label="Description"><input data-field="desc" aria-label="Description" value="${escapeHtml(it.desc)}"></td>
    <td data-label="Unit cost (GH₵)"><input data-field="unitPrice" type="number" step="0.01" min="0" aria-label="Unit cost (GH₵)" value="${it.unitPrice}"></td>
    <td class="line-total num" data-label="Line total">${fmtMoney(round2((Number(it.qty) || 0) * (Number(it.unitPrice) || 0)))}</td>
    <td><button class="btn small danger" type="button" data-action="remove-item-row" aria-label="Remove item">✕</button></td></tr>`;
}

// ---- Editor live preview (desktop split workspace; hidden on mobile) ----
let editorPreviewZoom = 0; // 0 = fit-to-panel width

function editorDraftFromForm() {
  const form = $("#document-form");
  if (!form) return null;
  const base = state._editorBaseDoc || {};
  const f = new FormData(form);
  const items = $$("#items-body tr").map((tr) => ({
    qty: Number(tr.querySelector("[data-field='qty']")?.value) || 0,
    desc: tr.querySelector("[data-field='desc']")?.value || "",
    unitPrice: Number(tr.querySelector("[data-field='unitPrice']")?.value) || 0,
  }));
  const customerId = f.get("customerId") || base.customerId || "";
  let customerSnapshot;
  if (form.dataset.issuedEdit === "1") {
    customerSnapshot = {
      name: f.get("snapName") || "", attn: f.get("snapAttn") || "",
      address: f.get("snapAddress") || "", phone: f.get("snapPhone") || "",
    };
  } else {
    const c = state.customers.find((x) => x.id === customerId);
    customerSnapshot = c
      ? { name: c.name || "", attn: c.attn || "", address: c.address || "", phone: c.phone || "" }
      : (base.customerSnapshot || { name: "", attn: "", address: "", phone: "" });
  }
  return {
    ...base,
    type: form.type?.value || base.type || "invoice",
    customerId,
    customerSnapshot,
    date: f.get("date") || base.date || todayISO(),
    dueDate: f.get("dueDate") || "",
    validDays: Number(f.get("validDays")) || base.validDays || 5,
    creditAgainst: f.get("creditAgainst") || "",
    items,
    discountPct: Number(f.get("discountPct")) || 0,
    notes: f.get("notes") || "",
    terms: f.get("terms") || "",
  };
}

function editorPreviewPageInfo() {
  const scroller = $("[data-editor-preview-scroll]");
  const inner = $("[data-editor-preview-inner]");
  if (!scroller || !inner || scroller.clientWidth < 10) return null;
  const scale = editorPreviewZoom > 0 ? editorPreviewZoom : scroller.clientWidth / 794;
  const pageH = 794 * (297 / 210) * scale;
  const pages = Math.max(1, Math.ceil(inner.scrollHeight / (794 * (297 / 210))));
  const cur = Math.min(pages, Math.floor(scroller.scrollTop / pageH) + 1);
  return { scroller, scale, pageH, pages, cur };
}

function updateEditorPreviewPages() {
  const info = editorPreviewPageInfo();
  const el = $("[data-preview-pages]");
  if (el && info) el.textContent = `Page ${info.cur} of ${info.pages}`;
}

function fitEditorPreview() {
  const scroller = $("[data-editor-preview-scroll]");
  const inner = $("[data-editor-preview-inner]");
  if (!scroller || !inner || scroller.clientWidth < 10) return;
  const scaler = scroller.querySelector(".doc-preview-scale");
  const scale = editorPreviewZoom > 0 ? editorPreviewZoom : scroller.clientWidth / 794;
  inner.style.transform = `scale(${scale})`;
  if (scaler) {
    scaler.style.width = `${794 * scale}px`;
    scaler.style.height = `${inner.scrollHeight * scale}px`;
  }
  const zoomEl = $("[data-preview-zoom]");
  if (zoomEl) zoomEl.textContent = editorPreviewZoom > 0 ? `${Math.round(editorPreviewZoom * 100)}%` : "Fit";
  updateEditorPreviewPages();
}

function refreshEditorPreview() {
  const inner = $("[data-editor-preview-inner]");
  const form = $("#document-form");
  if (!inner || !form) return;
  const draft = editorDraftFromForm();
  if (!draft) return;
  const base = state._editorBaseDoc || {};
  const paid = base.status === "issued" && base.id ? paidForDocument(state.payments, base.id) : 0;
  const creditAgainst = draft.creditAgainst
    ? state.documents.find((d) => d.id === draft.creditAgainst) : null;
  inner.innerHTML = renderDocumentHTML(draft, state.settings, {
    paid,
    credits: draft.type === "creditNote" ? creditsForDocument(state.documents, draft.id) : 0,
    creditAgainstNumber: creditAgainst?.number || "",
  });
  const img = inner.querySelector("img");
  if (img && !img.complete) img.addEventListener("load", () => fitEditorPreview(), { once: true });
  requestAnimationFrame(fitEditorPreview);
}

// Manual window resizing for invoice/quotation editors (v1.0.16): the
// modal's edges and bottom-right corner can be dragged; the internal
// split divider stays independent. The modal normally sits flex-centred,
// so on the first grab it is pinned to absolute pixels at its current
// rect — then the grabbed edge tracks the pointer exactly. Sizes clamp
// to sensible minima/maxima and the window always stays on-screen.
// pointerdown is preventDefault-ed and the backdrop-close handler only
// fires for the backdrop itself, so dragging never closes the modal.
function attachEditorWindowResize(modal) {
  const MIN_W = 700, MIN_H = 400, MARGIN = 8;
  let drag = null;
  const dims = () => ({
    vw: document.documentElement.clientWidth,
    vh: document.documentElement.clientHeight,
  });
  const ensureAbsolute = () => {
    if (modal.style.position === "absolute") return;
    const r = modal.getBoundingClientRect();
    modal.style.position = "absolute";
    modal.style.left = `${r.left}px`;
    modal.style.top = `${r.top}px`;
    modal.style.width = `${r.width}px`;
    modal.style.height = `${r.height}px`;
    modal.style.maxHeight = "none";
    modal.style.margin = "0";
  };
  const applyRect = (rc) => {
    modal.style.left = `${rc.x}px`;
    modal.style.top = `${rc.y}px`;
    modal.style.width = `${rc.w}px`;
    modal.style.height = `${rc.h}px`;
    fitEditorPreview();
  };
  modal.querySelectorAll("[data-win-resize]").forEach((handle) => {
    handle.addEventListener("pointerdown", (e) => {
      if (!modal.classList.contains("doc-resizable")) return;
      e.preventDefault();
      ensureAbsolute();
      const r = modal.getBoundingClientRect();
      drag = { id: handle.dataset.winResize, sx: e.clientX, sy: e.clientY, x: r.left, y: r.top, w: r.width, h: r.height };
      try { handle.setPointerCapture(e.pointerId); } catch { /* noop */ }
    });
    handle.addEventListener("pointermove", (e) => {
      if (!drag || drag.id !== handle.dataset.winResize) return;
      const dx = e.clientX - drag.sx;
      const dy = e.clientY - drag.sy;
      const { vw, vh } = dims();
      const rc = { x: drag.x, y: drag.y, w: drag.w, h: drag.h };
      if (drag.id.includes("l")) {
        const right = drag.x + drag.w;
        rc.w = Math.min(Math.max(drag.w - dx, MIN_W), right - MARGIN);
        rc.x = right - rc.w;
      } else if (drag.id.includes("r")) {
        rc.w = Math.min(Math.max(drag.w + dx, MIN_W), vw - MARGIN - drag.x);
        rc.x = drag.x;
      }
      if (drag.id.includes("t")) {
        const bottom = drag.y + drag.h;
        rc.h = Math.min(Math.max(drag.h - dy, MIN_H), bottom - MARGIN);
        rc.y = bottom - rc.h;
      } else if (drag.id.includes("b")) {
        rc.h = Math.min(Math.max(drag.h + dy, MIN_H), vh - MARGIN - drag.y);
        rc.y = drag.y;
      }
      applyRect(rc);
    });
    const endDrag = () => { if (drag && drag.id === handle.dataset.winResize) drag = null; };
    handle.addEventListener("pointerup", endDrag);
    handle.addEventListener("pointercancel", endDrag);
  });
  // If the browser window itself shrinks, keep the pinned window on-screen.
  window.addEventListener("resize", () => {
    if (!modal.isConnected || modal.style.position !== "absolute") return;
    const { vw, vh } = dims();
    const r = modal.getBoundingClientRect();
    applyRect({
      x: Math.min(Math.max(r.left, MARGIN), Math.max(MARGIN, vw - MARGIN - r.width)),
      y: Math.min(Math.max(r.top, MARGIN), Math.max(MARGIN, vh - MARGIN - r.height)),
      w: Math.min(r.width, vw - MARGIN * 2),
      h: Math.min(r.height, vh - MARGIN * 2),
    });
  });
}

function updateTotalPreview() {
  const rows = $$("#items-body tr").map((tr) => ({
    qty: Number(tr.querySelector("[data-field='qty']").value) || 0,
    unitPrice: Number(tr.querySelector("[data-field='unitPrice']").value) || 0,
  }));
  const discount = Number($("#document-form [name='discountPct']").value) || 0;
  $$("#items-body .line-total").forEach((td, i) => {
    td.textContent = fmtMoney(round2(rows[i].qty * rows[i].unitPrice));
  });
  const el = $("#doc-total-preview");
  if (el) el.textContent = fmtMoney(docTotals(rows, discount).total);
  // Correcting an issued document below what was already paid: warn live.
  const warn = $("#issued-warning");
  if (warn && $("#document-form")?.dataset.issuedEdit === "1") {
    const paid = Number($("#document-form").dataset.paid || 0);
    const total = docTotals(rows, discount).total;
    if (paid > total + 0.005) {
      warn.hidden = false;
      warn.textContent = `Payments of GH₵ ${fmtMoney(paid)} are already recorded — this new total (GH₵ ${fmtMoney(total)}) is lower. The payment and receipt records are kept; the outstanding balance will become GH₵ 0.00 and GH₵ ${fmtMoney(paid - total)} will be overpaid.`;
    } else {
      warn.hidden = true;
      warn.textContent = "";
    }
  }
  refreshEditorPreview();
}

// ---- Document sharing (WhatsApp / email) ----
// Issued invoices, receipts and quotations. Uses the customer's saved
// contact details, the editable Settings templates (js/share.js) and the
// existing PDF download; no external messaging API and nothing is sent
// automatically. A wa.me/mailto link cannot attach files by itself, so the
// PDF is downloaded on this device for the user to attach in WhatsApp/their
// mail app before sending. Internal production costs are never included.
const SHAREABLE_TYPES = ["invoice", "receipt", "quotation"];
// Invoice/quotation editors additionally get the compact default width and
// manual window drag-resizing (v1.0.16); receipts keep the standard window.
const RESIZABLE_TYPES = ["invoice", "quotation"];
const shareDownloadsInFlight = new Set();

function shareValuesFor(doc) {
  const customer = custById(doc.customerId);
  const total = documentTotal(doc);
  const values = {
    business_name: state.settings.businessName || "Innov8 Publications",
    customer_name: customer?.name || doc.customerSnapshot?.name || "Customer",
    document_number: doc.number || "",
    invoice_number: "",
    document_date: doc.date ? fmtDate(doc.date) : "",
    due_date: doc.dueDate ? fmtDate(doc.dueDate) : "",
    total_amount: fmtGHS(total),
    amount_paid: "",
    amount_due: "",
    payment_method: "",
    payment_date: "",
    valid_until: "",
  };
  if (doc.type === "invoice") {
    const paid = paidForDocument(state.payments, doc.id);
    const pays = state.payments.filter((p) => !p.deleted && p.documentId === doc.id);
    values.invoice_number = doc.number || "";
    if (paid > 0.005) values.amount_paid = fmtGHS(paid);
    values.amount_due = fmtGHS(outstandingFor(doc, state.payments, state.documents));
    values.payment_method = [...new Set(pays.map((p) => p.method).filter(Boolean))].join(", ");
    const last = pays.length ? pays.reduce((a, b) => (String(a.date || "") >= String(b.date || "") ? a : b)) : null;
    values.payment_date = last?.date ? fmtDate(last.date) : "";
  } else if (doc.type === "receipt") {
    const payment = state.payments.find((p) => p.id === doc.paymentId)
      || state.payments.find((p) => !p.deleted && p.documentId === doc.sourceDocId);
    const source = doc.sourceDocId ? state.documents.find((d) => d.id === doc.sourceDocId) : null;
    values.invoice_number = source?.number || "";
    values.amount_paid = fmtGHS(payment ? payment.amount : total);
    values.amount_due = source ? fmtGHS(outstandingFor(source, state.payments, state.documents)) : "";
    values.payment_method = payment?.method || "";
    values.payment_date = payment?.date ? fmtDate(payment.date) : (doc.date ? fmtDate(doc.date) : "");
  } else if (doc.type === "quotation") {
    const days = Number(doc.validDays) || Number(state.settings.quotationValidityDays) || 5;
    values.valid_until = doc.date ? fmtDate(addDays(doc.date, days)) : "";
  }
  return { customer, values };
}

function downloadPdfForShare(doc, attachInLabel) {
  // One download per share click: a double-click while the PDF is being
  // generated joins nothing new and cannot double-download.
  const key = `${doc.id}:${labelFor(doc.type)}`;
  if (shareDownloadsInFlight.has(key)) return;
  shareDownloadsInFlight.add(key);
  downloadPdf(doc, state.settings, state.payments, state.documents)
    .then((ok) => {
      if (ok !== false) toast(`${labelFor(doc.type)} PDF downloaded. Attach it in ${attachInLabel}, then send.`);
    })
    .catch((err) => toast(err.message, "error"))
    .finally(() => shareDownloadsInFlight.delete(key));
}

function shareableDoc(doc, channelLabel) {
  if (!doc || !SHAREABLE_TYPES.includes(doc.type) || doc.status !== "issued") {
    toast(`${channelLabel} sharing is available for issued invoices, receipts and quotations only.`, "error");
    return false;
  }
  return true;
}

function shareDocumentViaWhatsApp(doc) {
  if (!shareableDoc(doc, "WhatsApp")) return;
  const { customer, values } = shareValuesFor(doc);
  const phone = normalizeWhatsAppNumber(customer?.phone || doc.customerSnapshot?.phone || "");
  if (!phone) {
    toast(`No valid WhatsApp number saved for ${values.customer_name}. Add the customer's phone in Customers, then try again.`, "error");
    return;
  }
  const text = buildShareMessage({
    docType: doc.type, channel: "whatsapp", templates: getShareTemplates(state.settings), values,
  });
  const url = `https://wa.me/${phone}?text=${encodeURIComponent(text)}`;
  // Open synchronously inside the click so popup blockers allow it, then
  // start the PDF download for attachment. Nothing is sent automatically.
  const popup = window.open(url, "_blank", "noopener");
  downloadPdfForShare(doc, "WhatsApp");
  if (!popup) toast("WhatsApp popup was blocked. Allow popups for this site, then try again.", "error");
}

function shareDocumentViaEmail(doc) {
  if (!shareableDoc(doc, "Email")) return;
  const { customer, values } = shareValuesFor(doc);
  const email = String(customer?.email || "").trim();
  if (!isUsableEmail(email)) {
    toast(`No valid email saved for ${values.customer_name}. Add the customer's email in Customers, then try again.`, "error");
    return;
  }
  const { subject, body } = buildShareMessage({
    docType: doc.type, channel: "email", templates: getShareTemplates(state.settings), values,
  });
  const mailto = `mailto:${encodeURIComponent(email)}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
  downloadPdfForShare(doc, "your email");
  window.location.href = mailto;
}

async function documentViewer(id) {
  const doc = state.documents.find((d) => d.id === id);
  if (!doc) return;
  const creditAgainst = doc.type === "creditNote" && doc.creditAgainst
    ? state.documents.find((d) => d.id === doc.creditAgainst)
    : null;
  const html = renderDocumentHTML(doc, state.settings, {
    paid: paidForDocument(state.payments, doc.id),
    credits: creditsForDocument(state.documents, doc.id),
    creditAgainstNumber: creditAgainst?.number || "",
  });
  const payable = DOC_TYPES[doc.type]?.payable;
  const balance = payable ? outstandingFor(doc, state.payments, state.documents) : 0;
  const paid = paidForDocument(state.payments, doc.id);
  const canEdit = doc.status === "draft" || (doc.status === "issued" && EDITABLE_ISSUED_TYPES.includes(doc.type));
  const overpaid = payable && doc.status === "issued" && paid > documentTotal(doc) + 0.005;
  const corrections = doc.corrections || [];
  const hasInternalCost = doc.type === "invoice" || doc.type === "proforma";
  openModal(`
    <div class="viewer-head">
      <h2>${escapeHtml(doc.number || "Draft")} — ${labelFor(doc.type)}</h2>
      <div class="actions">
        ${doc.status === "draft" ? `<button class="btn primary" data-action="issue-document" data-id="${doc.id}">Issue document</button>` : ""}
        ${payable && doc.status === "issued" && balance > 0.005 ? `<button class="btn primary btn-lg" data-action="record-payment-for" data-id="${doc.id}">Record payment</button>` : ""}
        <button class="btn" data-action="print-document" data-id="${doc.id}">Print</button>
        <button class="btn" data-action="download-pdf" data-id="${doc.id}">Download PDF</button>
        ${SHAREABLE_TYPES.includes(doc.type) && doc.status === "issued" ? `
        <button class="btn" data-action="share-whatsapp" data-id="${doc.id}">Send via WhatsApp</button>
        <button class="btn" data-action="share-email" data-id="${doc.id}">Send via Email</button>` : ""}
        ${canEdit ? `<button class="btn" data-action="edit-document" data-id="${doc.id}">Edit</button>` : ""}
        <button class="btn danger" data-action="delete-document" data-id="${doc.id}">Delete</button>
        <button class="btn" data-action="modal-close">Close</button>
      </div>
    </div>
    ${overpaid ? `<p class="issued-warning">Payments of GH₵ ${fmtMoney(paid)} exceed this document's total of GH₵ ${fmtMoney(documentTotal(doc))} by GH₵ ${fmtMoney(paid - documentTotal(doc))}. Payment and receipt records are preserved; consider issuing a credit note or refund.</p>` : ""}
    <div class="viewer-scroll doc-preview"><div class="doc-preview-scale"><div class="doc-preview-inner">${html}</div></div></div>
    ${hasInternalCost ? `
    <section class="internal-cost-panel">
      <div>
        <h3>Internal only</h3>
        <p>Production/Service Cost: <strong>${fmtGHS(doc.productionCost || 0)}</strong>${doc.productionCostDate ? ` · recorded ${fmtDate(doc.productionCostDate)}` : " · Not recorded"}<br><span class="muted">Never shown on customer documents, prints or PDFs.</span></p>
      </div>
      <button class="btn" data-action="edit-production-cost" data-id="${doc.id}">Record/Edit cost</button>
    </section>` : ""}
    ${corrections.length ? `
    <section class="correction-history">
      <h3>Correction history (${corrections.length})</h3>
      ${[...corrections].reverse().map((c) => `
        <div class="correction-entry">
          <strong>${new Date(c.at).toLocaleString()}</strong>
          <span class="muted">Total: GH₵ ${fmtMoney(c.previousTotal)} → GH₵ ${fmtMoney(c.newTotal)}${c.customerRecordUpdated ? " · Customer record updated" : ""}</span>
          <ul>${c.changes.map((ch) => `<li><strong>${escapeHtml(ch.field)}:</strong> ${escapeHtml(ch.from || "—")} → ${escapeHtml(ch.to || "—")}</li>`).join("")}</ul>
        </div>`).join("")}
    </section>` : ""}`, "viewer-modal");
  fitDocumentPreview();
  const logo = $(".doc-preview-inner .doc-logo img");
  if (logo && !logo.complete) logo.addEventListener("load", fitDocumentPreview, { once: true });
  requestAnimationFrame(fitDocumentPreview);
}

async function productionCostForm(id) {
  const doc = state.documents.find((d) => d.id === id);
  if (!doc) return;
  if (doc.type !== "invoice" && doc.type !== "proforma") {
    toast("Production/Service Cost can only be recorded against an invoice or pro-forma invoice.", "error");
    return;
  }
  openModal(`
    <h2>Internal production/service cost</h2>
    <p class="muted">${escapeHtml(doc.number || "Draft")} — ${escapeHtml(doc.customerSnapshot?.name || "")}. Internal only: this amount is never shown on customer documents, prints or PDFs, and recording instalment payments never changes it.</p>
    <form id="production-cost-form" class="form">
      <label>Production/Service Cost (GH₵) <input name="productionCost" type="number" min="0" step="0.01" inputmode="decimal" placeholder="0.00" value="${doc.productionCost ? escapeHtml(doc.productionCost) : ""}"></label>
      <p class="muted small">Leave blank or enter 0 to clear the recorded cost. Updating the amount replaces the previous figure — it is counted once, in the month it is saved.</p>
      <div class="actions"><button class="btn" type="button" data-action="modal-close">Cancel</button>
      <button class="btn primary" type="submit">Save cost</button></div>
    </form>`);
  $("#production-cost-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    try {
      const result = await setDocumentProductionCost(id, f.get("productionCost"), state.deviceId);
      closeModal();
      await refreshData();
      render();
      toast(result.changed ? "Internal production cost saved." : "Production cost unchanged.");
      await documentViewer(id);
    } catch (err) { toast(err.message, "error"); }
  });
}

// Monthly Financial Report (internal): period picker, then a branded
// report sheet with Download PDF / Print actions. Figures come from
// buildMonthlyReport(), which reuses the Financial Summary calculation.
function monthlyReportWindow() {
  const now = new Date();
  const curYear = now.getFullYear();
  const curMonth = now.getMonth() + 1;
  const monthOpts = REPORT_MONTH_NAMES
    .map((n, i) => `<option value="${i + 1}" ${i + 1 === curMonth ? "selected" : ""}>${n}</option>`).join("");
  const yearOpts = [];
  for (let y = curYear + 1; y >= curYear - 5; y--) {
    yearOpts.push(`<option value="${y}" ${y === curYear ? "selected" : ""}>${y}</option>`);
  }
  openModal(`
    <h2>Monthly Financial Report</h2>
    <p class="muted">Choose a month and year to generate the internal financial report for that period.</p>
    <form id="rpt-form" class="form">
      <div class="grid2">
        <label>Month <select name="month">${monthOpts}</select></label>
        <label>Year <select name="year">${yearOpts.join("")}</select></label>
      </div>
      <div class="actions">
        <button class="btn" type="button" data-action="modal-close">Cancel</button>
        <button class="btn primary" type="submit">Generate Report</button>
      </div>
    </form>`, "report-modal");
  $("#rpt-form")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    const ym = `${f.get("year")}-${String(f.get("month")).padStart(2, "0")}`;
    showMonthlyReport(ym);
  });
}

function showMonthlyReport(ym) {
  const report = buildMonthlyReport(
    { documents: state.documents, payments: state.payments, customers: state.customers }, ym,
  );
  const html = renderMonthlyReportHTML(report, state.settings || {});
  openModal(`
    <div class="rpt-view-head">
      <div>
        <h2>Monthly Financial Report</h2>
        <p class="muted">${escapeHtml(report.monthLabel)} · ${escapeHtml(fmtDate(report.start))} – ${escapeHtml(fmtDate(report.end))}</p>
      </div>
      <div class="actions">
        <button class="btn" type="button" data-action="modal-close">Close</button>
        <button class="btn" type="button" data-action="report-print">Print Report</button>
        <button class="btn primary" type="button" data-action="report-download">Download PDF</button>
      </div>
    </div>
    <div class="rpt-body">${html}</div>`, "report-modal");
}

async function paymentForm(prefillDocId = "") {
  const open = state.documents.filter((d) => d.status === "issued" && DOC_TYPES[d.type]?.payable && outstandingFor(d, state.payments, state.documents) > 0.005);
  if (!open.length) {
    toast("No issued invoices/pro-forma invoices with a balance. Issue a document first.", "error");
    return;
  }
  const options = open.map((d) => `<option value="${d.id}" ${d.id === prefillDocId ? "selected" : ""}>${escapeHtml(d.number)} — ${escapeHtml(d.customerSnapshot?.name || "")} (balance ${fmtMoney(outstandingFor(d, state.payments, state.documents))})</option>`).join("");
  openModal(`
    <h2>Record payment</h2>
    <form id="payment-form" class="form">
      <label>Document <select name="documentId" required>${options}</select></label>
      <label>Amount (GH₵) * <input name="amount" type="number" step="0.01" min="0.01" required></label>
      <label>Date <input name="date" type="date" required value="${todayISO()}"></label>
      <label>Method <select name="method">${PAYMENT_METHODS.map((m) => `<option>${m}</option>`).join("")}</select></label>
      <label>Reference / MoMo ID <input name="reference" placeholder="e.g. MoMo transaction ID"></label>
      <label>Note <input name="note"></label>
      <label class="check"><input name="issueReceipt" type="checkbox" checked> Also issue a receipt (RCP) for this payment</label>
      <p class="muted">Balance preview: <strong id="pay-balance"></strong></p>
      <div class="actions"><button class="btn" type="button" data-action="modal-close">Cancel</button>
      <button class="btn primary" type="submit">Save payment</button></div>
    </form>`);
  const form = $("#payment-form");
  const syncBalance = () => {
    const d = state.documents.find((x) => x.id === form.documentId.value);
    const bal = d ? outstandingFor(d, state.payments, state.documents) : 0;
    $("#pay-balance").textContent = fmtMoney(bal);
    if (!form.amount.dataset.touched) form.amount.value = bal.toFixed(2);
  };
  form.documentId.addEventListener("change", syncBalance);
  form.amount.addEventListener("input", () => { form.amount.dataset.touched = "1"; });
  syncBalance();
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(form);
    try {
      const { payment, receipt } = await recordPayment(
        { documentId: f.get("documentId"), amount: f.get("amount"), date: f.get("date"), method: f.get("method"), reference: f.get("reference"), note: f.get("note") },
        state.deviceId,
        { issueReceipt: !!f.get("issueReceipt") },
      );
      closeModal();
      await refreshData();
      render();
      toast(receipt ? `Payment saved. Receipt issued: ${receipt.number}.` : "Payment saved.");
    } catch (err) { toast(err.message, "error"); }
  });
}

// ---------------- Render & routing ----------------

// Mobile list cards need a visible label for every value. Copy each column
// header into the cells below it as data-label (used only by the <=720px
// CSS, which presents .table rows as stacked cards). The desktop table is
// rendered exactly as before.
function annotateResponsiveTables(root) {
  root.querySelectorAll(".table").forEach((table) => {
    const headers = [...table.querySelectorAll("thead th")].map(
      (th) => (th.textContent || "").replace(/\s+/g, " ").trim() || "Actions",
    );
    if (!headers.length) return;
    table.querySelectorAll("tbody tr").forEach((row) => {
      [...row.children].forEach((cell, i) => {
        if (headers[i]) cell.dataset.label = headers[i];
      });
    });
  });
}

function render() {
  const navView = state.view === "payments" ? "invoices" : state.view;
  $$(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.view === navView));
  const view = $("#view");
  if (state.view === "dashboard") view.innerHTML = viewDashboard();
  else if (state.view === "invoices") view.innerHTML = viewInvoices();
  else if (state.view === "quotations") view.innerHTML = viewQuotations();
  else if (state.view === "receipts") view.innerHTML = viewReceipts();
  else if (state.view === "customers") view.innerHTML = viewCustomers();
  else if (state.view === "payments") view.innerHTML = viewPayments();
  else if (state.view === "settings") view.innerHTML = viewSettings();
  annotateResponsiveTables(view);
  bindViewEvents();
}

// Re-render the current list view after a search keystroke, keeping focus.
function renderListAndRefocus(input) {
  const key = input.dataset.input;
  const pos = input.selectionStart;
  if (key === "invSearch") state.invSearch = input.value;
  else if (key === "quotSearch") state.quotSearch = input.value;
  else if (key === "receiptSearch") state.receiptSearch = input.value;
  else if (key === "custSearch") state.custSearch = input.value;
  render();
  const next = $(`[data-input="${key}"]`);
  if (next) { next.focus(); if (pos != null) next.setSelectionRange(pos, pos); }
}

function bindViewEvents() {
  const financialMonth = $("#financial-month");
  if (financialMonth) {
    financialMonth.addEventListener("change", () => { state.financialMonth = financialMonth.value; render(); });
  }
  const form = $("#settings-form");
  if (form) {
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const f = new FormData(form);
      try {
        await saveSettings(
          {
            businessName: f.get("businessName"), location: f.get("location"),
            phone1: f.get("phone1"), phone2: f.get("phone2"), email: f.get("email"), tagline: f.get("tagline"),
            services: String(f.get("services") || "").split("\n").map((s) => s.trim()).filter(Boolean),
            quotationValidityDays: Number(f.get("quotationValidityDays")) || 5,
            momoName: f.get("momoName"), momoMerchantId: f.get("momoMerchantId"),
            otherNetworks: f.get("otherNetworks"), defaultTerms: f.get("defaultTerms"),
          },
          state.deviceId,
        );
        await refreshData();
        toast("Settings saved.");
      } catch (err) { toast(err.message, "error"); }
    });
  }
  const syncForm = $("#sync-form");
  if (syncForm) {
    syncForm.addEventListener("submit", async (e) => e.preventDefault());
    // Persist the Client ID / enable toggle as soon as they change, so a
    // "Sync now" or page reload never loses the configuration.
    syncForm.addEventListener("change", async (e) => {
      if (e.target.name !== "googleClientId" && e.target.name !== "syncEnabled") return;
      const f = new FormData(syncForm);
      await saveSettings(
        { googleClientId: String(f.get("googleClientId") || "").trim(), syncEnabled: !!f.get("syncEnabled") },
        state.deviceId,
      ).catch((err) => toast(err.message, "error"));
      state.settings = await getSettings();
      state.sync = await getSyncStatus().catch(() => null);
      updateSyncPill();
    });
  }
  const shareForm = $("#share-form");
  if (shareForm) {
    shareForm.addEventListener("input", (e) => {
      if (e.target.matches("[data-share-field]")) updateSharePreview(e.target.closest(".share-template"));
    });
    shareForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await saveSettings({ shareTemplates: readShareTemplatesFromForm(shareForm) }, state.deviceId);
        await refreshData();
        render();
        toast("Sharing messages saved.");
      } catch (err) { toast(err.message, "error"); }
    });
  }
  $$("[data-input]").forEach((input) => {
    input.addEventListener("input", () => renderListAndRefocus(input));
  });
}

document.addEventListener("click", async (e) => {
  const target = e.target.closest("[data-action]");
  if (!target) return;
  const action = target.dataset.action;
  const id = target.dataset.id;

  switch (action) {
    case "nav": state.view = target.dataset.view; render(); break;
    case "inv-filter": state.invFilter = target.dataset.filter; render(); break;
    case "modal-close": closeModal(); break;
    case "modal-backdrop":
      // Only close when the backdrop itself was clicked, not its children.
      if (target === e.target) closeModal();
      break;
    case "share-template-reset": {
      const container = target.closest(".share-template");
      const meta = SHARE_TEMPLATES.find((t) => t.key === target.dataset.template);
      if (container && meta) {
        const def = DEFAULT_SHARE_TEMPLATES[meta.key];
        const set = (field, value) => {
          const el = container.querySelector(`[data-share-field="${field}"]`);
          if (el) el.value = value;
        };
        if (meta.channel === "email") { set("subject", def.subject); set("body", def.body); }
        else set("body", def);
        updateSharePreview(container);
        toast("Template restored to the original default. Click Save sharing messages to keep it.");
      }
      break;
    }
    case "new-customer": customerEditor(); break;
    case "edit-customer": customerEditor(state.customers.find((c) => c.id === id)); break;
    case "delete-customer":
      if (confirm("Delete this customer? Their documents and history stay. This syncs to other devices.")) {
        await deleteCustomer(id, state.deviceId); await refreshData(); render(); toast("Customer deleted.");
      }
      break;
    case "new-document": state._newType = target.dataset.type || "invoice"; documentEditor(); break;
    case "edit-document": {
      const d = state.documents.find((x) => x.id === id);
      if (!d) break;
      // Issued invoices, quotations and pro-forma invoices can be corrected
      // in place (number and payments preserved). Receipts and credit
      // notes remain payment records and cannot be edited after issue.
      if (d.status === "issued" && !EDITABLE_ISSUED_TYPES.includes(d.type)) {
        toast("Receipts and credit notes cannot be edited after issue — they are payment records.", "error");
        break;
      }
      documentEditor(d);
      break;
    }
    case "open-document": documentViewer(id); break;
    case "edit-production-cost": productionCostForm(id); break;
    case "issue-document": {
      try {
        const issued = await issueDocument(id, state.deviceId);
        closeModal(); await refreshData(); render();
        toast(`Issued: ${issued.number}.`);
      } catch (err) { toast(err.message, "error"); }
      break;
    }
    case "delete-document":
      if (confirm("Delete this document? This syncs to other devices. The number is never reused.")) {
        await deleteDocument(id, state.deviceId); closeModal(); await refreshData(); render(); toast("Document deleted.");
      }
      break;
    case "open-monthly-report": monthlyReportWindow(); break;
    case "report-print": {
      const sheet = $(".rpt-body .rpt-sheet");
      if (sheet) await printReportHtml(sheet.outerHTML);
      break;
    }
    case "report-download": {
      const sheet = $(".rpt-body .rpt-sheet");
      if (sheet) {
        const ym = sheet.dataset.reportMonth || "period";
        await downloadReportPdf(
          sheet.outerHTML,
          `Monthly-Financial-Report-${ym}.pdf`,
          `INNOV8 BILLING — Monthly Financial Report — ${ym}`,
        );
      }
      break;
    }
    case "print-document": {
      const d = state.documents.find((x) => x.id === id);
      await printDocument(d, state.settings, state.payments, state.documents);
      break;
    }
    case "download-pdf": {
      const d = state.documents.find((x) => x.id === id);
      await downloadPdf(d, state.settings, state.payments, state.documents);
      break;
    }
    case "share-whatsapp": {
      shareDocumentViaWhatsApp(state.documents.find((x) => x.id === id));
      break;
    }
    case "share-email": {
      shareDocumentViaEmail(state.documents.find((x) => x.id === id));
      break;
    }
    case "record-payment": paymentForm(); break;
    case "record-payment-for": paymentForm(id); break;
    case "delete-payment":
      if (confirm("Delete this payment? Balances will be recalculated.")) {
        await deletePayment(id, state.deviceId); await refreshData(); render(); toast("Payment deleted.");
      }
      break;
    case "add-item-row": {
      const tbody = $("#items-body");
      if (tbody) tbody.insertAdjacentHTML("beforeend", itemRow());
      break;
    }
    case "remove-item-row": {
      const rows = $$("#items-body tr");
      if (rows.length > 1) target.closest("tr").remove();
      updateTotalPreview();
      break;
    }
    case "drive-connect": {
      try {
        const f = new FormData($("#sync-form"));
        await saveSettings({ googleClientId: String(f.get("googleClientId") || "").trim(), syncEnabled: !!f.get("syncEnabled") }, state.deviceId);
        await connectDrive();
        toast("Google Drive connected. Use Sync now to push your data.");
        await refreshData(); render();
      } catch (err) { toast(err.message, "error"); }
      break;
    }
    case "drive-sync": {
      try {
        const f = new FormData($("#sync-form"));
        await saveSettings({ googleClientId: String(f.get("googleClientId") || "").trim(), syncEnabled: !!f.get("syncEnabled") }, state.deviceId);
        const result = await syncNow({ force: true, interactive: true });
        if (result.skipped) toast(result.reason, "error");
        else { toast(result.conflicts ? `Sync complete — ${result.conflicts} conflict(s) resolved (newest kept).` : "Sync complete."); await refreshData(); render(); }
      } catch (err) { toast(err.message, "error"); }
      break;
    }
    case "backup-export":
      try { await exportBackup(); toast("Backup exported."); } catch (err) { toast(err.message, "error"); }
      break;
    case "load-sample":
      try {
        const r = await loadSampleData(state.deviceId);
        toast(r.created ? `Sample loaded: ${r.document.number} for ${r.customer.name}.` : "Sample data already loaded.");
        await refreshData(); render();
      } catch (err) { toast(err.message, "error"); }
      break;
    case "wipe-data":
      if (confirm("Erase ALL local customers, documents, payments and settings? This cannot be undone. Export a backup first.")) {
        await wipeAllData(state.deviceId);
        state.deviceId = await getDeviceId();
        await refreshData(); render(); toast("Local data erased.");
      }
      break;
  }
});

document.addEventListener("change", async (e) => {
  const fileInput = e.target.closest('[data-action-file="import-backup"]');
  if (fileInput?.files?.length) {
    try {
      const r = await importBackup(fileInput.files[0]);
      toast(`Backup imported: ${r.counts.customers} customers, ${r.counts.documents} documents, ${r.counts.payments} payments.`);
      await refreshData(); render();
    } catch (err) { toast(err.message, "error"); }
  }
});

window.addEventListener("online", () => {
  updateSyncPill();
  if (state.settings?.syncEnabled && state.settings?.googleClientId) syncNow().catch(() => {});
});
window.addEventListener("offline", updateSyncPill);

async function init() {
  try {
    state.deviceId = await getDeviceId();
    await refreshData();
  } catch (err) {
    document.getElementById("view").innerHTML = `
      <div class="panel">
        <h1>Could not open local storage</h1>
        <p>INNOV8 BILLING stores data in this browser's IndexedDB. ${escapeHtml(err.message)}</p>
        <p class="muted">Try closing other INNOV8 BILLING tabs and reloading. If the problem persists, check that browser storage is not blocked for this site.</p>
      </div>`;
    return;
  }
  render();
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("sw.js").catch((err) => console.warn("Service worker registration failed:", err));
  }
  setInterval(() => {
    if (navigator.onLine && state.settings?.syncEnabled && state.settings?.googleClientId) {
      syncNow().catch(() => {});
    }
  }, 10 * 60 * 1000);
}

init();
