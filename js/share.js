// Invoice sharing helpers (WhatsApp / email) — pure functions, no I/O.
//
// No WhatsApp API or external messaging service is used: the app opens a
// wa.me / mailto: link in the user's own app with the message prefilled,
// and the invoice PDF is downloaded by the existing PDF generator for the
// user to attach. Only customer-facing invoice figures are included here —
// internal production costs/profit are never passed in.

/**
 * Normalise a saved phone number to wa.me international digits (no "+").
 * Handles "+233 24 745 3547", "0247453547" (Ghana local), "233247453547"
 * and "00233..." forms. Returns "" when the number is unusable.
 */
export function normalizeWhatsAppNumber(raw) {
  let digits = String(raw || "").replace(/\D/g, "");
  if (!digits) return "";
  if (digits.startsWith("00")) digits = digits.slice(2);
  if (digits.startsWith("0") && digits.length === 10) {
    // Ghana local format 0XXXXXXXXX -> international 233XXXXXXXXX.
    digits = `233${digits.slice(1)}`;
  } else if (digits.length === 9 && /^[25]/.test(digits)) {
    // Ghana national number without trunk 0 or country code.
    digits = `233${digits}`;
  }
  return digits.length >= 9 && digits.length <= 15 ? digits : "";
}

export function isUsableEmail(raw) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(raw || "").trim());
}

function greeting(name, formal) {
  const who = String(name || "").trim() || "Customer";
  return formal ? `Dear ${who},` : `Hello ${who},`;
}

function figureLines({ totalLabel, paidLabel, amountDueLabel }) {
  const lines = [];
  if (totalLabel) lines.push(`Invoice total: ${totalLabel}`);
  if (paidLabel) lines.push(`Amount paid: ${paidLabel}`);
  if (amountDueLabel) lines.push(`Amount due: ${amountDueLabel}`);
  return lines;
}

export function buildInvoiceWhatsAppMessage({
  businessName = "Innov8 Publications",
  customerName = "",
  invoiceNumber = "",
  totalLabel = "",
  paidLabel = "",
  amountDueLabel = "",
} = {}) {
  return [
    greeting(customerName, false),
    "",
    `Please find invoice ${invoiceNumber} from ${businessName}.`,
    ...figureLines({ totalLabel, paidLabel, amountDueLabel }),
    "",
    "Thank you for your business.",
    businessName,
  ].join("\n");
}

export function buildInvoiceEmailMessage({
  businessName = "Innov8 Publications",
  customerName = "",
  invoiceNumber = "",
  totalLabel = "",
  paidLabel = "",
  amountDueLabel = "",
} = {}) {
  const subject = `Invoice ${invoiceNumber} from ${businessName}`
    + (amountDueLabel ? ` — amount due ${amountDueLabel}` : "");
  const body = [
    greeting(customerName, true),
    "",
    `Please find attached invoice ${invoiceNumber} from ${businessName}.`,
    ...figureLines({ totalLabel, paidLabel, amountDueLabel }),
    "",
    "Thank you for your business.",
    "",
    businessName,
  ].join("\n");
  return { subject, body };
}
