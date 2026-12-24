// Document numbering — pure functions. Format: INV-26-0001
// Sequence is per (document type, calendar year) and is never reused.

export const DOC_TYPES = {
  invoice:   { prefix: "INV", label: "Invoice",          banner: "INVOICE",          payable: true,  countable: true  },
  receipt:    { prefix: "RCP", label: "Receipt",          banner: "RECEIPT",          payable: false, countable: true  },
  quotation:  { prefix: "QTN", label: "Quotation",        banner: "QUOTATION",        payable: false, countable: true  },
  proforma:   { prefix: "PFI", label: "Pro-forma Invoice", banner: "PRO-FORMA INVOICE", payable: true, countable: true  },
  creditNote: { prefix: "CN",  label: "Credit Note",      banner: "CREDIT NOTE",      payable: false, countable: true  },
};

export const DOC_TYPE_ORDER = ["invoice", "receipt", "quotation", "proforma", "creditNote"];

export function prefixFor(type) {
  return DOC_TYPES[type]?.prefix || "DOC";
}

export function labelFor(type) {
  return DOC_TYPES[type]?.label || type;
}

export function bannerFor(type) {
  return DOC_TYPES[type]?.banner || type.toUpperCase();
}

/** Two-digit year from an ISO date string ("2026-06-04" -> "26"). */
export function yearCode(dateStr) {
  const y = Number(String(dateStr || "").slice(0, 4));
  if (!y) return String(new Date().getFullYear()).slice(-2);
  return String(y).slice(-2);
}

/** Counter store key, e.g. "INV-26". */
export function counterKey(type, dateStr) {
  return `${prefixFor(type)}-${yearCode(dateStr)}`;
}

/** formatNumber('invoice', '2026-06-04', 1) -> "INV-26-0001" */
export function formatNumber(type, dateStr, seq) {
  const n = Math.max(1, Math.floor(Number(seq) || 1));
  return `${prefixFor(type)}-${yearCode(dateStr)}-${String(n).padStart(4, "0")}`;
}
