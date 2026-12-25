// Domain store: CRUD over IndexedDB with the sync envelope, plus
// transactional document issuing (number allocation) and payment logic.
// All functions are async and work fully offline.

import { tx, getAll, getById, put } from "./db.js";
import { DOC_TYPES, counterKey, formatNumber, labelFor } from "./core/numbering.js";
import { docTotals, round2, balanceOf, todayISO, normalizeProductionCost } from "./core/money.js";
import { DEFAULT_SHARE_TEMPLATES } from "./share.js";

export function uid() {
  if (crypto?.randomUUID) return crypto.randomUUID();
  return `id-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

/** Attach/refresh the sync envelope on a record. */
export function touch(record, deviceId) {
  const now = Date.now();
  record.updatedAt = now;
  record.version = (record.version || 0) + 1;
  record.deviceId = deviceId;
  return record;
}

export async function getDeviceId() {
  const meta = await getById("syncMeta", "app").catch(() => null);
  if (meta?.deviceId) return meta.deviceId;
  const id = uid();
  await put("syncMeta", { id: "app", deviceId: id, lastSyncAt: 0, lastSyncResult: "", lastConflicts: 0, remoteRev: 0 }).catch(() => {});
  return id;
}

export async function getSettings() {
  const saved = await getById("settings", "app").catch(() => null);
  return { ...DEFAULT_SETTINGS, ...(saved || {}) };
}

export async function saveSettings(patch, deviceId) {
  const current = await getSettings();
  const next = touch({ id: "app", ...current, ...patch }, deviceId);
  await put("settings", next);
  return next;
}

export const DEFAULT_SETTINGS = {
  id: "app",
  businessName: "Innov8 Publications",
  tagline: "passion for creativity...",
  services: ["GRAPHIC DESIGN", "WEB DESIGN", "PRINTING", "BRANDING"],
  location: "North Kaneshie, Accra",
  phone1: "+233 247 453547",
  phone2: "+233 208 662363",
  email: "innov8.publications@gmail.com",
  momoName: "Innov8 Publications",
  momoMerchantId: "735005",
  otherNetworks: "0530505377",
  defaultTerms: "PAYMENT TERMS: 80% deposit on order, balance to be paid on delivery. MONIES PAID ARE NOT REFUNDABLE",
  quotationValidityDays: 5,
  googleClientId: "",
  syncEnabled: false,
  shareTemplates: DEFAULT_SHARE_TEMPLATES,
  currency: "GHS",
};

// ---------- Customers ----------

export async function listCustomers(deviceId) {
  const all = await getAll("customers");
  return all
    .filter((c) => !c.deleted)
    .sort((a, b) => a.name.localeCompare(b.name));
}

export async function saveCustomer(data, deviceId) {
  const existing = data.id ? await getById("customers", data.id) : null;
  const record = touch(
    {
      ...(existing || {}),
      id: data.id || uid(),
      name: (data.name || "").trim(),
      attn: (data.attn || "").trim(),
      address: (data.address || "").trim(),
      phone: (data.phone || "").trim(),
      email: (data.email || "").trim(),
      notes: (data.notes || "").trim(),
      createdAt: existing?.createdAt || Date.now(),
      deleted: false,
    },
    deviceId,
  );
  await put("customers", record);
  return record;
}

export async function deleteCustomer(id, deviceId) {
  const record = await getById("customers", id);
  if (!record) return;
  record.deleted = true;
  touch(record, deviceId);
  await put("customers", record);
}

// ---------- Documents ----------

export async function listDocuments() {
  const all = await getAll("documents");
  return all
    .filter((d) => !d.deleted)
    .sort((a, b) => (b.date || "").localeCompare(a.date || "") || (b.createdAt || 0) - (a.createdAt || 0));
}

export function blankDocument(type = "invoice") {
  return {
    id: uid(),
    type,
    number: "",
    status: "draft",
    date: todayISO(),
    dueDate: "",
    customerId: "",
    customerSnapshot: { name: "", attn: "", address: "", phone: "" },
    items: [{ desc: "", qty: 1, unitPrice: 0 }],
    discountPct: 0,
    notes: "",
    terms: "",
    validDays: 5,
    creditAgainst: "",
    sourceDocId: "",
    paymentId: "",
    productionCost: 0,
    productionCostDate: "",
    createdAt: Date.now(),
  };
}

/**
 * Internal production/service cost fields for a document record.
 * Only invoices/pro-formas carry a cost. Undefined input preserves the
 * stored cost (internal callers that don't touch costing); an explicitly
 * supplied blank/zero clears it. A changed positive amount is stamped
 * with today's date — the month the monthly summary counts it in.
 */
function productionCostFields(existing, data, type) {
  const previousCost = round2(Number(existing?.productionCost || 0));
  const previousDate = existing?.productionCostDate || "";
  if (type !== "invoice" && type !== "proforma") {
    return { productionCost: 0, productionCostDate: "" };
  }
  if (data.productionCost === undefined) {
    return { productionCost: previousCost, productionCostDate: previousDate };
  }
  const cost = normalizeProductionCost(data.productionCost);
  return {
    productionCost: cost,
    productionCostDate: cost > 0
      ? (cost === previousCost && previousDate ? previousDate : todayISO())
      : "",
  };
}

export async function saveDocument(data, deviceId) {
  const existing = data.id ? await getById("documents", data.id) : null;
  if (existing?.status === "issued") {
    throw new Error("Issued documents are locked. Record a payment or issue a credit note instead.");
  }
  const items = (data.items || [])
    .filter((it) => (it.desc || "").trim() !== "" || Number(it.qty) > 0 || Number(it.unitPrice) > 0)
    .map((it) => ({ desc: String(it.desc || "").trim(), qty: Number(it.qty) || 0, unitPrice: round2(Number(it.unitPrice) || 0) }));
  const record = {
    ...(existing || {}),
    id: data.id || uid(),
    type: data.type,
    date: data.date || todayISO(),
    dueDate: data.dueDate || "",
    customerId: data.customerId || "",
    items: items.length ? items : [{ desc: "", qty: 1, unitPrice: 0 }],
    discountPct: Math.min(100, Math.max(0, Number(data.discountPct) || 0)),
    notes: data.notes || "",
    terms: data.terms || "",
    validDays: Number(data.validDays) || 5,
    creditAgainst: data.creditAgainst || "",
    sourceDocId: data.sourceDocId || "",
    paymentId: data.paymentId || "",
    status: existing?.status || "draft",
    number: existing?.number || "",
    createdAt: existing?.createdAt || Date.now(),
    deleted: false,
    ...productionCostFields(existing, data, data.type),
  };
  // Freeze customer snapshot at issue time (or refresh while still draft).
  if (data.customerId && record.status === "draft") {
    const c = await getById("customers", data.customerId).catch(() => null);
    if (c) record.customerSnapshot = { name: c.name, attn: c.attn, address: c.address, phone: c.phone || "" };
  }
  touch(record, deviceId);
  await put("documents", record);
  return record;
}

/**
 * Issue a draft: allocate the next number and freeze the customer snapshot
 * atomically. Drafts have no number; issued documents are immutable in number.
 */
export async function issueDocument(id, deviceId) {
  return tx(["counters", "documents", "customers"], "readwrite", async (api) => {
    const doc = await api.get("documents", id);
    if (!doc || doc.deleted) throw new Error("Document not found.");
    if (doc.status === "issued") return doc;
    if (!doc.customerId) throw new Error("Choose a customer before issuing.");
    const hasItem = (doc.items || []).some((it) => (it.desc || "").trim() && Number(it.qty) > 0 && Number(it.unitPrice) > 0);
    if (!hasItem) throw new Error("Add at least one item with a description, quantity and unit cost before issuing.");
    if (docTotals(doc.items || [], doc.discountPct || 0).total <= 0) {
      throw new Error("The document total must be greater than zero before issuing.");
    }
    const key = counterKey(doc.type, doc.date);
    const counter = await api.get("counters", key);
    const seq = counter?.next || 1;
    await api.put("counters", { key, next: seq + 1, updatedAt: Date.now(), deviceId });
    if (doc.customerId) {
      const c = await api.get("customers", doc.customerId);
      if (c) doc.customerSnapshot = { name: c.name, attn: c.attn, address: c.address, phone: c.phone || "" };
    }
    doc.number = formatNumber(doc.type, doc.date, seq);
    doc.status = "issued";
    touch(doc, deviceId);
    await api.put("documents", doc);
    return doc;
  });
}

export async function deleteDocument(id, deviceId) {
  const record = await getById("documents", id);
  if (!record) return;
  record.deleted = true;
  touch(record, deviceId);
  await put("documents", record);
}

/**
 * Record or update the single internal production/service cost on an
 * invoice/pro-forma, independently of payments and customer corrections.
 * Storing one amount per document means instalment payments can never
 * multiply the cost, and updating replaces (never adds to) the old amount.
 * Returns { record, changed }.
 */
export async function setDocumentProductionCost(id, value, deviceId) {
  const doc = await getById("documents", id);
  if (!doc || doc.deleted) throw new Error("Document not found.");
  if (doc.type !== "invoice" && doc.type !== "proforma") {
    throw new Error("Production/Service Cost can only be recorded against an invoice or pro-forma invoice.");
  }
  const cost = normalizeProductionCost(value);
  if (cost === round2(Number(doc.productionCost || 0))) {
    return { record: doc, changed: false };
  }
  doc.productionCost = cost;
  doc.productionCostDate = cost > 0 ? todayISO() : "";
  touch(doc, deviceId);
  await put("documents", doc);
  return { record: doc, changed: true };
}

/** Document types that may be corrected after issue (ordinary admin fixes). */
export const EDITABLE_ISSUED_TYPES = ["invoice", "quotation", "proforma"];

function normalizeItems(items) {
  return (items || [])
    .filter((it) => (it.desc || "").trim() !== "" || Number(it.qty) > 0 || Number(it.unitPrice) > 0)
    .map((it) => ({ desc: String(it.desc || "").trim(), qty: Number(it.qty) || 0, unitPrice: round2(Number(it.unitPrice) || 0) }));
}

/**
 * Correct an issued invoice, quotation or pro-forma invoice.
 * The number, status and all payment/receipt records are preserved; totals
 * are recalculated from the corrected items and every change is appended
 * to the document's `corrections` history. Returns { record, changed,
 * previousTotal, newTotal }.
 */
export async function saveIssuedEdit(data, deviceId, { updateCustomer = false } = {}) {
  const existing = await getById("documents", data.id);
  if (!existing || existing.deleted) throw new Error("Document not found.");
  if (existing.status !== "issued") throw new Error("Only issued documents use correction editing. Use the draft editor instead.");
  if (!EDITABLE_ISSUED_TYPES.includes(existing.type)) {
    throw new Error("Receipts and credit notes cannot be edited after issue — they are payment records.");
  }
  const snap = data.snapshot || {};
  const name = (snap.name || "").trim();
  if (!name) throw new Error("Customer name cannot be empty.");
  const items = normalizeItems(data.items);
  if (!items.some((it) => it.desc && it.qty > 0 && it.unitPrice > 0)) {
    throw new Error("Add at least one item with a description, quantity and unit cost.");
  }
  const discountPct = Math.min(100, Math.max(0, Number(data.discountPct) || 0));
  if (docTotals(items, discountPct).total <= 0) throw new Error("The document total must be greater than zero.");

  const oldSnap = existing.customerSnapshot || {};
  const newSnap = {
    name,
    attn: (snap.attn || "").trim(),
    address: (snap.address || "").trim(),
    phone: (snap.phone || "").trim(),
  };
  const changes = [];
  const track = (field, from, to) => {
    if (String(from ?? "") !== String(to ?? "")) changes.push({ field, from: String(from ?? ""), to: String(to ?? "") });
  };
  track("Customer name", oldSnap.name, newSnap.name);
  track("Attn", oldSnap.attn, newSnap.attn);
  track("Billing address", oldSnap.address, newSnap.address);
  track("Telephone", oldSnap.phone, newSnap.phone);
  track("Date", existing.date, data.date || existing.date);
  track("Due date", existing.dueDate || "", data.dueDate || "");
  if (existing.type === "quotation") track("Valid days", String(existing.validDays || ""), String(Number(data.validDays) || existing.validDays || ""));
  track("Discount (%)", String(existing.discountPct || 0), String(discountPct));
  track("Notes", existing.notes || "", data.notes || "");
  track("Terms", existing.terms || "", data.terms || "");
  const previousTotal = documentTotal(existing);
  const newTotal = docTotals(items, discountPct).total;
  if (JSON.stringify(normalizeItems(existing.items)) !== JSON.stringify(items)) {
    changes.push({
      field: "Items",
      from: `${(existing.items || []).length} line(s) — total GH₵ ${fmtTotal(previousTotal)}`,
      to: `${items.length} line(s) — total GH₵ ${fmtTotal(newTotal)}`,
    });
  }

  if (!changes.length && round2(previousTotal) === round2(newTotal)) {
    return { record: existing, changed: false, previousTotal, newTotal };
  }

  const record = {
    ...existing,
    date: data.date || existing.date,
    dueDate: data.dueDate || "",
    items,
    discountPct,
    notes: data.notes || "",
    terms: data.terms || "",
    ...(existing.type === "quotation" ? { validDays: Number(data.validDays) || existing.validDays || 5 } : {}),
    customerSnapshot: newSnap,
    corrections: [
      ...(existing.corrections || []),
      {
        at: Date.now(),
        deviceId,
        changes,
        previousTotal,
        newTotal,
        customerRecordUpdated: !!(updateCustomer && existing.customerId),
      },
    ],
  };
  touch(record, deviceId);
  await put("documents", record);

  if (updateCustomer && existing.customerId) {
    const customer = await getById("customers", existing.customerId).catch(() => null);
    if (customer) {
      // Update only the corrected contact fields; email/notes stay untouched.
      await saveCustomer(
        { id: customer.id, name: newSnap.name, attn: newSnap.attn, address: newSnap.address, phone: newSnap.phone, email: customer.email || "", notes: customer.notes || "" },
        deviceId,
      );
    }
  }
  return { record, changed: true, previousTotal, newTotal };
}

function fmtTotal(n) {
  return Number(n || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

/** Peek at the next number a draft would receive (display only, no allocation). */
export async function peekNextNumber(type, dateStr) {
  const key = counterKey(type, dateStr);
  const counter = await getById("counters", key).catch(() => null);
  return formatNumber(type, dateStr, counter?.next || 1);
}

export function documentTotal(doc) {
  return docTotals(doc.items || [], doc.discountPct || 0).total;
}

// ---------- Payments ----------

export const PAYMENT_METHODS = ["MTN MoMo", "Telecel Cash", "AT MoMo", "Cash", "Bank Transfer", "Other"];

export async function listPayments() {
  const all = await getAll("payments");
  return all
    .filter((p) => !p.deleted)
    .sort((a, b) => (b.date || "").localeCompare(a.date || "") || (b.createdAt || 0) - (a.createdAt || 0));
}

export function paidForDocument(payments, documentId) {
  return round2(payments.filter((p) => p.documentId === documentId).reduce((s, p) => s + Number(p.amount || 0), 0));
}

export function creditsForDocument(documents, documentId) {
  return round2(
    documents
      .filter((d) => d.type === "creditNote" && d.creditAgainst === documentId && d.status === "issued")
      .reduce((s, d) => s + documentTotal(d), 0),
  );
}

/** Outstanding balance of a payable document given all payments/credit notes. */
export function outstandingFor(doc, payments, documents) {
  return balanceOf(documentTotal(doc), paidForDocument(payments, doc.id), creditsForDocument(documents, doc.id));
}

export async function recordPayment(data, deviceId, { issueReceipt = false } = {}) {
  const doc = await getById("documents", data.documentId);
  if (!doc || doc.status !== "issued") throw new Error("Payments can only be recorded against an issued document.");
  if (!DOC_TYPES[doc.type]?.payable) throw new Error("Payments can only be recorded against an invoice or pro-forma invoice.");
  const payments = await listPayments();
  const allDocs = await listDocuments();
  const amount = round2(Number(data.amount) || 0);
  if (amount <= 0) throw new Error("Enter an amount greater than zero.");
  // Balance already accounts for payments AND issued credit notes.
  const outstanding = outstandingFor(doc, payments, allDocs);
  if (amount > outstanding + 0.005) {
    throw new Error(`Overpayment: ${amount.toFixed(2)} would exceed the outstanding balance of GH₵ ${outstanding.toFixed(2)}.`);
  }
  const payment = touch(
    {
      id: uid(),
      documentId: data.documentId,
      documentNumber: doc.number,
      customerId: doc.customerId,
      date: data.date || todayISO(),
      amount,
      method: data.method || "MTN MoMo",
      reference: (data.reference || "").trim(),
      note: (data.note || "").trim(),
      createdAt: Date.now(),
      deleted: false,
    },
    deviceId,
  );
  await put("payments", payment);

  let receipt = null;
  if (issueReceipt) {
    const receiptDoc = blankDocument("receipt");
    receiptDoc.customerId = doc.customerId;
    receiptDoc.date = payment.date;
    receiptDoc.items = [{ desc: `Payment received — ${labelFor(doc.type)} ${doc.number}`, qty: 1, unitPrice: amount }];
    receiptDoc.notes = payment.reference ? `Ref: ${payment.reference} · ${payment.method}` : payment.method;
    receiptDoc.paymentId = payment.id;
    receiptDoc.sourceDocId = doc.id;
    receipt = await saveDocument(receiptDoc, deviceId);
    receipt = await issueDocument(receipt.id, deviceId);
  }
  return { payment, receipt };
}

export async function deletePayment(id, deviceId) {
  const record = await getById("payments", id);
  if (!record) return;
  record.deleted = true;
  touch(record, deviceId);
  await put("payments", record);
}

// ---------- Sample data (SACO example from the reference invoice) ----------

export async function loadSampleData(deviceId) {
  const customers = await listCustomers(deviceId);
  let saco = customers.find((c) => c.name.toLowerCase().includes("saco"));
  if (!saco) {
    saco = await saveCustomer(
      { name: "SACO GHANA LIMITED", attn: "", address: "Tema", phone: "", email: "", notes: "Sample from reference invoice INV 013." },
      deviceId,
    );
  }
  const docs = await listDocuments();
  const exists = docs.some((d) => d.customerId === saco.id && d.type === "quotation" && d.items.some((i) => i.desc.includes("SACO folders")));
  if (exists) return { customer: saco, created: false };
  const doc = blankDocument("quotation");
  doc.customerId = saco.id;
  doc.date = "2026-06-04";
  doc.validDays = 5;
  doc.items = [
    { desc: "Material cost and printing of SACO folders", qty: 300, unitPrice: 18.5 },
    { desc: "Service Charge", qty: 1, unitPrice: 1000 },
  ];
  doc.terms = "PAYMENT TERMS: 80% deposit on order, balance to be paid on delivery. MONIES PAID ARE NOT REFUNDABLE";
  const saved = await saveDocument(doc, deviceId);
  const issued = await issueDocument(saved.id, deviceId);
  return { customer: saco, document: issued, created: true };
}

export async function wipeAllData(deviceId) {
  return tx(["customers", "documents", "payments", "counters", "settings", "syncMeta"], "readwrite", async (api) => {
    for (const store of ["customers", "documents", "payments", "counters", "settings", "syncMeta"]) {
      const rows = await api.all(store);
      for (const r of rows) await api.remove(store, r.id ?? r.key);
    }
  });
}
