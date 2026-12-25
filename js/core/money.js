// Money helpers — pure functions, no I/O. Currency: GHS, VAT not registered.
// All amounts are stored as JS numbers and rounded half-up to 2 decimal places.

export function round2(n) {
  const num = Number(n);
  if (!Number.isFinite(num)) return 0;
  // Epsilon nudge avoids binary-float traps like 1.005 -> 1.00.
  return Math.round((num + 1e-9) * 100) / 100;
}

export function parseMoney(value) {
  if (value === null || value === undefined || value === "") return NaN;
  if (typeof value === "number") return value;
  const cleaned = String(value).replace(/GH₵|GH¢|GH|₵|¢|,|\s/g, "");
  const num = Number(cleaned);
  return num;
}

/** "6550" -> "6,550.00" */
export function fmtMoney(n) {
  const v = round2(Number(n) || 0);
  return v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

/** "GH₵ 6,550.00" */
export function fmtGHS(n) {
  return `GH₵ ${fmtMoney(n)}`;
}

export function lineTotal(qty, unitPrice) {
  return round2(Number(qty || 0) * Number(unitPrice || 0));
}

/**
 * Totals for a document.
 * items: [{ qty, unitPrice }]
 * discountPct: 0-100
 * Returns { subtotal, discount, total }
 */
export function docTotals(items = [], discountPct = 0) {
  const subtotal = round2(
    items.reduce((sum, it) => sum + lineTotal(it.qty, it.unitPrice), 0),
  );
  const pct = Math.min(100, Math.max(0, Number(discountPct) || 0));
  const discount = round2((subtotal * pct) / 100);
  const total = round2(subtotal - discount);
  return { subtotal, discount, total };
}

/** Outstanding = total - paid - credits. Never negative. */
export function balanceOf(total, paid = 0, credits = 0) {
  return Math.max(0, round2(Number(total || 0) - Number(paid || 0) - Number(credits || 0)));
}

/**
 * Normalise an internal production/service cost. Blank means "no cost
 * recorded" and is stored as 0; negative or non-finite values are invalid.
 */
export function normalizeProductionCost(value) {
  if (value === null || value === undefined || value === "") return 0;
  const n = Number(value);
  if (!Number.isFinite(n) || n < 0) {
    throw new Error("Production/Service Cost must be zero or more.");
  }
  return round2(n);
}

/**
 * Simple cash-based monthly summary for internal reporting only.
 * Payments count in the month of their `date`; each document's single
 * production cost counts in the month it was last recorded
 * (`productionCostDate`). Updating a cost replaces — never adds to — the
 * previous amount, and instalment payments never multiply a cost.
 * This is an estimated cash surplus/deficit, not accounting profit.
 */
export function monthlyFinancialSummary(payments = [], documents = [], month = "") {
  const ym = String(month || "").slice(0, 7);
  const paymentsReceived = round2(
    payments
      .filter((p) => !p.deleted && String(p.date || "").slice(0, 7) === ym)
      .reduce((sum, p) => sum + Number(p.amount || 0), 0),
  );
  const productionCosts = round2(
    documents
      .filter((d) => !d.deleted
        && (d.type === "invoice" || d.type === "proforma")
        && Number(d.productionCost || 0) > 0
        && String(d.productionCostDate || "").slice(0, 7) === ym)
      .reduce((sum, d) => sum + Number(d.productionCost || 0), 0),
  );
  const estimatedProfitLoss = round2(paymentsReceived - productionCosts);
  const status = estimatedProfitLoss > 0 ? "Profitable"
    : estimatedProfitLoss < 0 ? "Loss"
    : "Break-even";
  return { month: ym, paymentsReceived, productionCosts, estimatedProfitLoss, status };
}

/** Derived payment status: 'unpaid' | 'partial' | 'paid'. */
export function paymentStatus(total, paid = 0, credits = 0) {
  const t = round2(Number(total) || 0);
  const settled = round2(Number(paid || 0) + Number(credits || 0));
  if (t <= 0) return "paid";
  if (settled <= 0) return "unpaid";
  if (settled + 0.005 >= t) return "paid";
  return "partial";
}

export const PAYMENT_STATUS_LABEL = {
  unpaid: "Unpaid",
  partial: "Partially Paid",
  paid: "Paid",
};

export function isOverpayment(amount, currentPaid, total) {
  return round2(Number(currentPaid || 0) + Number(amount || 0)) > round2(Number(total || 0)) + 0.005;
}

/** "2026-06-04" -> "4/6/2026" (d/m/yyyy, matching the house style). */
export function fmtDate(dateStr) {
  if (!dateStr) return "";
  const [y, m, d] = String(dateStr).split("-").map(Number);
  if (!y || !m || !d) return String(dateStr);
  return `${d}/${m}/${y}`;
}

/** Add N days to an ISO date string, return ISO date string. */
export function addDays(dateStr, days) {
  const d = new Date(`${dateStr}T12:00:00`);
  if (Number.isNaN(d.getTime())) return dateStr;
  d.setDate(d.getDate() + Number(days || 0));
  return d.toISOString().slice(0, 10);
}

export function todayISO() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}
