// Document sharing helpers (WhatsApp / email) — pure functions, no I/O.
//
// No WhatsApp API or external messaging service is used: the app opens a
// wa.me / mailto: link in the user's own app with the message prefilled,
// and the document PDF is downloaded by the existing PDF generator for the
// user to attach. Only customer-facing figures are passed in as template
// values — internal production costs/profit are never included.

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

// ---------- Editable sharing templates (Settings → Sharing Messages) ----------
//
// Six independent templates stored inside the existing settings record
// (settings.shareTemplates), so they persist across reloads/upgrades and
// ride the existing Drive settings snapshot — no schema change. Placeholders:
// {business_name} {customer_name} {document_number} {invoice_number}
// {document_date} {total_amount} {amount_paid} {amount_due} {payment_method}
// plus {valid_until} (quotations), {payment_date}, {due_date} where available.

export const SHARE_TEMPLATES = [
  { key: "invoiceWhatsApp", doc: "invoice", channel: "whatsapp", label: "Invoice — WhatsApp" },
  { key: "invoiceEmail", doc: "invoice", channel: "email", label: "Invoice — Email" },
  { key: "receiptWhatsApp", doc: "receipt", channel: "whatsapp", label: "Receipt — WhatsApp" },
  { key: "receiptEmail", doc: "receipt", channel: "email", label: "Receipt — Email" },
  { key: "quotationWhatsApp", doc: "quotation", channel: "whatsapp", label: "Quotation — WhatsApp" },
  { key: "quotationEmail", doc: "quotation", channel: "email", label: "Quotation — Email" },
];

export const SHARE_PLACEHOLDERS = [
  "business_name", "customer_name", "document_number", "invoice_number",
  "document_date", "total_amount", "amount_paid", "amount_due", "payment_method",
  "valid_until", "payment_date", "due_date",
];

export const DEFAULT_SHARE_TEMPLATES = {
  invoiceWhatsApp: [
    "Hello {customer_name},",
    "",
    "Please find invoice {invoice_number} from {business_name}.",
    "Invoice total: {total_amount}",
    "Amount paid: {amount_paid}",
    "Amount due: {amount_due}",
    "",
    "Thank you for your business.",
    "{business_name}",
  ].join("\n"),
  invoiceEmail: {
    subject: "Invoice {invoice_number} from {business_name} — amount due {amount_due}",
    body: [
      "Dear {customer_name},",
      "",
      "Please find attached invoice {invoice_number} from {business_name}.",
      "Invoice date: {document_date}",
      "Invoice total: {total_amount}",
      "Amount paid: {amount_paid}",
      "Amount due: {amount_due}",
      "",
      "Thank you for your business.",
      "",
      "{business_name}",
    ].join("\n"),
  },
  receiptWhatsApp: [
    "Hello {customer_name},",
    "",
    "Thank you for your payment. Please find receipt {document_number} from {business_name}.",
    "Invoice: {invoice_number}",
    "Amount received: {amount_paid}",
    "Payment method: {payment_method}",
    "Payment date: {payment_date}",
    "Balance on invoice: {amount_due}",
    "",
    "Thank you for your business.",
    "{business_name}",
  ].join("\n"),
  receiptEmail: {
    subject: "Receipt {document_number} from {business_name} — payment received {amount_paid}",
    body: [
      "Dear {customer_name},",
      "",
      "Thank you for your payment. Please find attached receipt {document_number} from {business_name}.",
      "Invoice: {invoice_number}",
      "Receipt date: {document_date}",
      "Amount received: {amount_paid}",
      "Payment method: {payment_method}",
      "Payment date: {payment_date}",
      "Balance on invoice: {amount_due}",
      "",
      "Thank you for your business.",
      "",
      "{business_name}",
    ].join("\n"),
  },
  quotationWhatsApp: [
    "Hello {customer_name},",
    "",
    "Please find quotation {document_number} from {business_name}.",
    "Quotation total: {total_amount}",
    "Valid until: {valid_until}",
    "",
    "Thank you for your business.",
    "{business_name}",
  ].join("\n"),
  quotationEmail: {
    subject: "Quotation {document_number} from {business_name} — valid until {valid_until}",
    body: [
      "Dear {customer_name},",
      "",
      "Please find attached quotation {document_number} from {business_name}.",
      "Quotation date: {document_date}",
      "Quotation total: {total_amount}",
      "Valid until: {valid_until}",
      "",
      "Thank you for your business.",
      "",
      "{business_name}",
    ].join("\n"),
  },
};

/** Saved templates merged over the defaults, piece by piece. */
export function getShareTemplates(settings) {
  const saved = settings?.shareTemplates || {};
  const out = {};
  for (const { key, channel } of SHARE_TEMPLATES) {
    if (channel === "whatsapp") {
      const v = saved[key];
      out[key] = typeof v === "string" && v.trim() ? v : DEFAULT_SHARE_TEMPLATES[key];
    } else {
      const v = saved[key] || {};
      out[key] = {
        subject: typeof v.subject === "string" && v.subject.trim() ? v.subject : DEFAULT_SHARE_TEMPLATES[key].subject,
        body: typeof v.body === "string" && v.body.trim() ? v.body : DEFAULT_SHARE_TEMPLATES[key].body,
      };
    }
  }
  return out;
}

/**
 * Replace {placeholders} with values. Unavailable values become "" and any
 * line left as a dangling label ("Amount due:") is dropped entirely, so no
 * broken placeholders or empty labels ever reach the customer.
 */
export function renderShareTemplate(template, values = {}) {
  const replaced = String(template || "").replace(/\{([a-zA-Z0-9_]+)\}/g, (_m, k) => {
    const v = values[k];
    return v === undefined || v === null ? "" : String(v);
  });
  const lines = [];
  for (const raw of replaced.split("\n")) {
    let line = raw.replace(/[ \t]+/g, " ").trim();
    if (!line) { lines.push(""); continue; }
    if (/:$/.test(line)) continue; // label whose value was unavailable
    if (/^[\s:—\-–·,;.]+$/.test(line)) continue;
    line = line.replace(/\s+:/g, ":").replace(/\(\s*\)/g, "").trim();
    if (line) lines.push(line);
  }
  // Collapse 3+ blank lines to one blank line; trim outer blanks.
  const out = [];
  for (const line of lines) {
    if (!line && (out.length === 0 || out[out.length - 1] === "")) continue;
    out.push(line);
  }
  while (out.length && out[out.length - 1] === "") out.pop();
  return out.join("\n");
}

const SHARE_KEY = {
  invoice: { whatsapp: "invoiceWhatsApp", email: "invoiceEmail" },
  receipt: { whatsapp: "receiptWhatsApp", email: "receiptEmail" },
  quotation: { whatsapp: "quotationWhatsApp", email: "quotationEmail" },
};

/** Render one template for a document type/channel. Email returns {subject, body}. */
export function buildShareMessage({ docType, channel, templates, values } = {}) {
  const keys = SHARE_KEY[docType] || SHARE_KEY.invoice;
  const all = templates || DEFAULT_SHARE_TEMPLATES;
  const tpl = all[keys[channel]] || DEFAULT_SHARE_TEMPLATES[keys[channel]];
  if (channel === "email") {
    return {
      subject: renderShareTemplate(tpl.subject, values),
      body: renderShareTemplate(tpl.body, values),
    };
  }
  return renderShareTemplate(typeof tpl === "string" ? tpl : tpl.body, values);
}

/** Sample values for the Settings previews (one set per document type). */
export function sampleShareValuesFor(docType, businessName = "Innov8 Publications") {
  const base = {
    business_name: businessName || "Innov8 Publications",
    customer_name: "Ama Serwaa",
    document_date: "4/6/2026",
    payment_method: "",
    payment_date: "",
    due_date: "18/6/2026",
    valid_until: "",
    amount_paid: "",
    amount_due: "",
    invoice_number: "",
  };
  if (docType === "receipt") {
    return {
      ...base, document_number: "RCP-26-0001", invoice_number: "INV-26-0001",
      total_amount: "GH₵ 1,000.00", amount_paid: "GH₵ 1,000.00", amount_due: "GH₵ 5,550.00",
      payment_method: "MTN MoMo", payment_date: "4/6/2026",
    };
  }
  if (docType === "quotation") {
    return {
      ...base, document_number: "QTN-26-0001",
      total_amount: "GH₵ 6,550.00", valid_until: "9/6/2026",
    };
  }
  return {
    ...base, document_number: "INV-26-0001", invoice_number: "INV-26-0001",
    total_amount: "GH₵ 6,550.00", amount_paid: "GH₵ 1,000.00", amount_due: "GH₵ 5,550.00",
    payment_method: "MTN MoMo", payment_date: "4/6/2026",
  };
}
