// Monthly Financial Report — pure computation + HTML rendering.
// Internal management report only. It reuses monthlyFinancialSummary()
// from core/money.js for the headline payments/costs/surplus figures so
// the report always agrees with the dashboard Financial Summary, and adds
// the as-at-month-end outstanding calculation plus breakdowns. Internal
// production/service costs appear ONLY here and in the Financial Summary
// — never on customer documents. Currency GHS; VAT not registered.

import { monthlyFinancialSummary, balanceOf, round2, fmtGHS, fmtDate } from "./core/money.js";

export const REPORT_MONTH_NAMES = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

function esc(s) {
  return String(s ?? "")
    .replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}

const isoDate = (d) => String(d || "").slice(0, 10);

/** Last calendar day of "YYYY-MM" as an ISO date string. */
export function monthEndISO(ym) {
  const [y, m] = String(ym).split("-").map(Number);
  const last = new Date(Date.UTC(y, m, 0)).getUTCDate();
  return `${ym}-${String(last).padStart(2, "0")}`;
}

function docTotalOf(doc) {
  const items = Array.isArray(doc?.items) ? doc.items : [];
  const subtotal = round2(items.reduce((s, it) => s + round2((Number(it.qty) || 0) * (Number(it.unitPrice) || 0)), 0));
  const pct = Math.min(100, Math.max(0, Number(doc?.discountPct) || 0));
  return round2(subtotal - round2((subtotal * pct) / 100));
}

// Existing payment methods are ["MTN MoMo", "Telecel Cash", "AT MoMo",
// "Cash", "Bank Transfer", "Other"]; mobile money aggregates the MoMo options.
function methodGroup(method) {
  const m = String(method || "");
  if (/momo|telecel/i.test(m)) return "Mobile Money";
  if (/^cash$/i.test(m)) return "Cash";
  if (/bank/i.test(m)) return "Bank Transfer";
  return "Other";
}
const METHOD_GROUP_ORDER = ["Mobile Money", "Cash", "Bank Transfer", "Other"];

/**
 * Build the monthly report data for "YYYY-MM" from existing records.
 * - Payments received: actual payments dated within the month (partials count).
 * - Production/service costs: the existing summary treatment (each document's
 *   single current cost counts once, in its recording month).
 * - Invoices issued: issued invoices dated within the month.
 * - Outstanding at month end: issued invoices dated on/before month end,
 *   less payments and issued credit notes dated on/before month end.
 */
export function buildMonthlyReport({ documents = [], payments = [], customers = [] } = {}, month = "") {
  const ym = String(month || "").slice(0, 7);
  const summary = monthlyFinancialSummary(payments, documents, ym);
  const start = `${ym}-01`;
  const end = monthEndISO(ym);
  const inMonth = (d) => { const v = isoDate(d); return v >= start && v <= end; };
  const byId = new Map(documents.map((d) => [d.id, d]));
  const custName = (cid) => customers.find((c) => c.id === cid)?.name || "";

  const monthPayments = payments
    .filter((p) => !p.deleted && inMonth(p.date))
    .sort((a, b) => isoDate(a.date).localeCompare(isoDate(b.date)) || String(a.id).localeCompare(String(b.id)))
    .map((p) => {
      const doc = byId.get(p.documentId);
      return {
        date: isoDate(p.date),
        amount: round2(Number(p.amount) || 0),
        method: p.method || "Other",
        documentNumber: p.documentNumber || doc?.number || "—",
        customerName: doc?.customerSnapshot?.name || custName(p.customerId) || "—",
      };
    });

  const groupTotals = new Map();
  for (const p of monthPayments) {
    const g = methodGroup(p.method);
    groupTotals.set(g, round2((groupTotals.get(g) || 0) + p.amount));
  }
  const methodGroups = METHOD_GROUP_ORDER
    .filter((g) => groupTotals.has(g))
    .map((g) => ({ group: g, amount: groupTotals.get(g) }));

  const issuedInvoices = documents.filter(
    (d) => !d.deleted && d.type === "invoice" && d.status === "issued" && inMonth(d.date),
  );
  const issuedValue = round2(issuedInvoices.reduce((s, d) => s + docTotalOf(d), 0));

  let outstandingAtEnd = 0;
  for (const d of documents) {
    if (d.deleted || d.type !== "invoice" || d.status !== "issued") continue;
    if (isoDate(d.date) > end) continue;
    const paid = round2(payments
      .filter((p) => !p.deleted && p.documentId === d.id && isoDate(p.date) <= end)
      .reduce((s, p) => s + (Number(p.amount) || 0), 0));
    const credits = round2(documents
      .filter((c) => !c.deleted && c.type === "creditNote" && c.creditAgainst === d.id
        && c.status === "issued" && isoDate(c.date) <= end)
      .reduce((s, c) => s + docTotalOf(c), 0));
    outstandingAtEnd = round2(outstandingAtEnd + balanceOf(docTotalOf(d), paid, credits));
  }

  const costsList = documents
    .filter((d) => !d.deleted
      && (d.type === "invoice" || d.type === "proforma")
      && Number(d.productionCost || 0) > 0
      && inMonth(d.productionCostDate))
    .sort((a, b) => isoDate(a.productionCostDate).localeCompare(isoDate(b.productionCostDate)))
    .map((d) => ({
      date: isoDate(d.productionCostDate),
      number: d.number || "—",
      customerName: d.customerSnapshot?.name || custName(d.customerId) || "—",
      amount: round2(Number(d.productionCost) || 0),
    }));

  return {
    month: ym,
    start,
    end,
    monthLabel: `${REPORT_MONTH_NAMES[Number(ym.slice(5, 7)) - 1] || ""} ${ym.slice(0, 4)}`,
    paymentsReceived: summary.paymentsReceived,
    productionCosts: summary.productionCosts,
    estimatedProfitLoss: summary.estimatedProfitLoss,
    invoicesIssued: issuedInvoices.length,
    issuedValue,
    outstandingAtEnd,
    monthPayments,
    methodGroups,
    costsList,
  };
}

/** Professional report sheet HTML (screen, print and PDF all use this). */
export function renderMonthlyReportHTML(report, settings = {}) {
  const business = (settings.businessName || "Innov8 Publications").toUpperCase();
  const location = settings.location || "North Kaneshie, Accra";
  const phones = [settings.phone1, settings.phone2].filter(Boolean).join(" / ")
    || "+233 247 453547 / +233 208 662363";
  const email = settings.email || "innov8.publications@gmail.com";
  const surplus = report.estimatedProfitLoss;
  const surplusLabel = surplus < 0 ? "Estimated cash deficit" : "Estimated cash surplus";
  const money = (n) => esc(fmtGHS(n));

  const overviewRows = [
    ["Total payments received", money(report.paymentsReceived)],
    ["Total production/service costs (internal)", money(report.productionCosts)],
    [surplusLabel, money(surplus)],
    ["Invoices issued during the month", `${report.invoicesIssued}`],
    ["Total value of invoices issued", money(report.issuedValue)],
    [`Total outstanding balances at ${fmtDate(report.end)}`, money(report.outstandingAtEnd)],
  ].map(([label, value]) => `<tr><td>${esc(label)}</td><td class="num">${value}</td></tr>`).join("");

  const paymentsRows = report.monthPayments.length
    ? report.monthPayments.map((p) => `<tr>
        <td>${esc(fmtDate(p.date))}</td>
        <td>${esc(p.documentNumber)}</td>
        <td>${esc(p.customerName)}</td>
        <td>${esc(p.method)}</td>
        <td class="num">${money(p.amount)}</td>
      </tr>`).join("")
      + `<tr class="rpt-total"><td colspan="4">Total payments received</td><td class="num">${money(report.paymentsReceived)}</td></tr>`
    : `<tr><td colspan="5" class="rpt-empty">No payments received during this period.</td></tr>`;

  // Mobile stacked-card versions of the payments-by-date table (same data;
  // shown only on narrow screens inside the report modal — the table above
  // remains the desktop, print and PDF layout).
  const paymentsCards = report.monthPayments.length
    ? report.monthPayments.map((p) => `<div class="rpt-card">
        <div class="rpt-card-top"><span class="rpt-card-date">${esc(fmtDate(p.date))}</span><span class="rpt-card-amount">${money(p.amount)}</span></div>
        <div class="rpt-card-row"><span class="rpt-card-label">Invoice</span><span class="rpt-card-value">${esc(p.documentNumber)}</span></div>
        <div class="rpt-card-row"><span class="rpt-card-label">Customer</span><span class="rpt-card-value">${esc(p.customerName)}</span></div>
        <div class="rpt-card-row"><span class="rpt-card-label">Method</span><span class="rpt-card-value">${esc(p.method)}</span></div>
      </div>`).join("")
      + `<div class="rpt-card rpt-card-total"><span>Total payments received</span><span class="rpt-card-amount">${money(report.paymentsReceived)}</span></div>`
    : `<p class="rpt-empty">No payments received during this period.</p>`;

  const methodRows = report.methodGroups.length
    ? report.methodGroups.map((g) => `<tr><td>${esc(g.group)}</td><td class="num">${money(g.amount)}</td></tr>`).join("")
      + `<tr class="rpt-total"><td>Total</td><td class="num">${money(report.paymentsReceived)}</td></tr>`
    : `<tr><td colspan="2" class="rpt-empty">No payments received during this period.</td></tr>`;

  const costRows = report.costsList.length
    ? report.costsList.map((c) => `<tr>
        <td>${esc(fmtDate(c.date))}</td>
        <td>${esc(c.number)}</td>
        <td>${esc(c.customerName)}</td>
        <td class="num">${money(c.amount)}</td>
      </tr>`).join("")
      + `<tr class="rpt-total"><td colspan="3">Total production/service costs</td><td class="num">${money(report.productionCosts)}</td></tr>`
    : `<tr><td colspan="4" class="rpt-empty">No production/service costs recorded during this period.</td></tr>`;

  // Mobile stacked-card versions of the internal costs table (same data;
  // shown only on narrow screens inside the report modal).
  const costCards = report.costsList.length
    ? report.costsList.map((c) => `<div class="rpt-card">
        <div class="rpt-card-top"><span class="rpt-card-date">${esc(fmtDate(c.date))}</span><span class="rpt-card-amount">${money(c.amount)}</span></div>
        <div class="rpt-card-row"><span class="rpt-card-label">Invoice</span><span class="rpt-card-value">${esc(c.number)}</span></div>
        <div class="rpt-card-row"><span class="rpt-card-label">Customer</span><span class="rpt-card-value">${esc(c.customerName)}</span></div>
      </div>`).join("")
      + `<div class="rpt-card rpt-card-total"><span>Total production/service costs</span><span class="rpt-card-amount">${money(report.productionCosts)}</span></div>`
    : `<p class="rpt-empty">No production/service costs recorded during this period.</p>`;

  return `<div class="rpt-sheet" data-report-month="${esc(report.month)}">
    <div class="rpt-head">
      <img class="rpt-logo" src="assets/logo.png" alt="">
      <div class="rpt-business">
        <div class="rpt-name">${esc(business)}</div>
        <div class="rpt-line">${esc(location)}</div>
        <div class="rpt-line">${esc(phones)} · <a href="mailto:${esc(email)}">${esc(email)}</a></div>
      </div>
    </div>
    <h1 class="rpt-title">MONTHLY FINANCIAL REPORT</h1>
    <p class="rpt-period">Reporting period: ${esc(fmtDate(report.start))} – ${esc(fmtDate(report.end))} (${esc(report.monthLabel)})</p>

    <h2 class="rpt-h">Financial Overview</h2>
    <table class="rpt-table rpt-overview">${overviewRows}</table>

    <h2 class="rpt-h">Payments Received by Date</h2>
    <table class="rpt-table rpt-detail-table">
      <thead><tr><th>Date</th><th>Invoice</th><th>Customer</th><th>Method</th><th class="num">Amount (GH₵)</th></tr></thead>
      <tbody>${paymentsRows}</tbody>
    </table>
    <div class="rpt-cards">${paymentsCards}</div>

    <h2 class="rpt-h">Payments by Method</h2>
    <table class="rpt-table">
      <thead><tr><th>Method</th><th class="num">Amount (GH₵)</th></tr></thead>
      <tbody>${methodRows}</tbody>
    </table>

    <h2 class="rpt-h">Internal Production/Service Costs</h2>
    <p class="rpt-note">Internal only — production/service costs are never shown on customer documents, prints or PDFs.</p>
    <table class="rpt-table rpt-detail-table">
      <thead><tr><th>Date recorded</th><th>Invoice</th><th>Customer</th><th class="num">Cost (GH₵)</th></tr></thead>
      <tbody>${costRows}</tbody>
    </table>
    <div class="rpt-cards">${costCards}</div>

    <div class="rpt-foot">
      <span>INNOV8 BILLING · Monthly Financial Report · ${esc(report.monthLabel)}</span>
      <span>Currency: GHS · VAT not registered</span>
    </div>
  </div>`;
}
