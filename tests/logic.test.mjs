// Unit tests for the pure domain logic (run: node --test tests/)
import { test } from "node:test";
import assert from "node:assert/strict";
import { round2, parseMoney, fmtMoney, fmtGHS, docTotals, balanceOf, paymentStatus, isOverpayment, addDays, fmtDate, normalizeProductionCost, monthlyFinancialSummary } from "../js/core/money.js";
import { formatNumber, counterKey, yearCode, prefixFor } from "../js/core/numbering.js";
import { mergeSnapshots } from "../js/sync.js";
import {
  normalizeWhatsAppNumber, isUsableEmail, buildInvoiceWhatsAppMessage, buildInvoiceEmailMessage,
  getShareTemplates, renderShareTemplate, buildShareMessage, sampleShareValuesFor, DEFAULT_SHARE_TEMPLATES,
} from "../js/share.js";

test("round2 rounds half-up to 2dp and fixes float traps", () => {
  assert.equal(round2(1.005), 1.01);
  assert.equal(round2(2.675), 2.68);
  assert.equal(round2(300 * 18.5), 5550);
  assert.equal(round2("not a number"), 0);
});

test("docTotals matches the reference invoice (300 x 18.50 + 1 x 1000 = 6550)", () => {
  const t = docTotals([
    { qty: 300, unitPrice: 18.5 },
    { qty: 1, unitPrice: 1000 },
  ]);
  assert.deepEqual(t, { subtotal: 6550, discount: 0, total: 6550 });
});

test("docTotals applies discount percentage", () => {
  const t = docTotals([{ qty: 2, unitPrice: 100 }], 10);
  assert.deepEqual(t, { subtotal: 200, discount: 20, total: 180 });
});

test("fmtMoney / parseMoney", () => {
  assert.equal(fmtMoney(6550), "6,550.00");
  assert.equal(fmtMoney(18.5), "18.50");
  assert.equal(parseMoney("GH₵ 1,234.50"), 1234.5);
  assert.equal(parseMoney("18.50"), 18.5);
});

test("paymentStatus derives unpaid / partial / paid and never over-settles", () => {
  assert.equal(paymentStatus(6550, 0), "unpaid");
  assert.equal(paymentStatus(6550, 5240), "partial"); // 80% deposit
  assert.equal(paymentStatus(6550, 6550), "paid");
  assert.equal(paymentStatus(6550, 5240, 1310), "paid"); // deposit + credit note
  assert.equal(balanceOf(6550, 5240), 1310);
  assert.equal(balanceOf(6550, 7000), 0);
  assert.equal(isOverpayment(1311, 5240, 6550), true);
  assert.equal(isOverpayment(1310, 5240, 6550), false);
});

test("numbering format INV-26-0001 and year handling", () => {
  assert.equal(formatNumber("invoice", "2026-06-04", 1), "INV-26-0001");
  assert.equal(formatNumber("receipt", "2026-06-04", 42), "RCP-26-0042");
  assert.equal(formatNumber("quotation", "2026-06-04", 7), "QTN-26-0007");
  assert.equal(formatNumber("proforma", "2027-01-15", 1000), "PFI-27-1000");
  assert.equal(formatNumber("creditNote", "2026-06-04", 3), "CN-26-0003");
  assert.equal(counterKey("invoice", "2026-06-04"), "INV-26");
  assert.equal(yearCode("2026-12-31"), "26");
  assert.equal(prefixFor("invoice"), "INV");
});

test("dates", () => {
  assert.equal(fmtDate("2026-06-04"), "4/6/2026");
  assert.equal(addDays("2026-06-04", 5), "2026-06-09");
});

test("mergeSnapshots: newer record wins, tombstones propagate, counters take max", () => {
  const local = {
    customers: [{ id: "c1", name: "Old", updatedAt: 100, version: 1, deviceId: "A" }],
    documents: [], payments: [], counters: [{ key: "INV-26", next: 5 }], settings: { id: "app", updatedAt: 100, version: 1 },
  };
  const remote = {
    customers: [
      { id: "c1", name: "New", updatedAt: 200, version: 2, deviceId: "B" },
      { id: "c2", name: "Deleted elsewhere", updatedAt: 300, version: 2, deleted: true, deviceId: "B" },
    ],
    documents: [], payments: [], counters: [{ key: "INV-26", next: 9 }, { key: "RCP-26", next: 3 }], settings: { id: "app", updatedAt: 50, version: 1 },
  };
  const { merged, conflicts } = mergeSnapshots(local, remote);
  assert.equal(merged.customers.find((c) => c.id === "c1").name, "New");
  assert.equal(merged.customers.find((c) => c.id === "c2").deleted, true);
  assert.equal(merged.counters.find((c) => c.key === "INV-26").next, 9);
  assert.equal(merged.counters.find((c) => c.key === "RCP-26").next, 3);
  assert.equal(merged.settings.updatedAt, 100); // local settings newer
  assert.equal(conflicts, 1);
});

test("mergeSnapshots preserves schemaVersion (restore validation depends on it)", () => {
  const local = { schemaVersion: 1, deviceId: "A", customers: [], documents: [], payments: [], counters: [], settings: null };
  const remote = { schemaVersion: 1, deviceId: "B", customers: [], documents: [], payments: [], counters: [], settings: null };
  const { merged } = mergeSnapshots(local, remote);
  assert.equal(merged.schemaVersion, 1);
});

test("mergeSnapshots: local newer edit beats older remote copy", () => {
  const local = { customers: [{ id: "c1", name: "Local edit", updatedAt: 500, version: 3, deviceId: "A" }], documents: [], payments: [], counters: [], settings: null };
  const remote = { customers: [{ id: "c1", name: "Stale", updatedAt: 200, version: 2, deviceId: "B" }], documents: [], payments: [], counters: [], settings: null };
  const { merged } = mergeSnapshots(local, remote);
  assert.equal(merged.customers[0].name, "Local edit");
});

test("normalizeProductionCost: blank/zero allowed, negatives rejected", () => {
  assert.equal(normalizeProductionCost(""), 0);
  assert.equal(normalizeProductionCost(undefined), 0);
  assert.equal(normalizeProductionCost(null), 0);
  assert.equal(normalizeProductionCost("1234.5"), 1234.5);
  assert.throws(() => normalizeProductionCost(-1), /zero or more/);
  assert.throws(() => normalizeProductionCost("abc"), /zero or more/);
});

test("monthlyFinancialSummary: cash-based payments minus costs recorded in month", () => {
  const docs = [
    { id: "inv1", type: "invoice", productionCost: 1000, productionCostDate: "2026-06-10" },
    { id: "inv2", type: "invoice", productionCost: 500, productionCostDate: "2026-07-02" },
    { id: "inv3", type: "proforma", productionCost: 250, productionCostDate: "2026-06-20" },
    { id: "inv4", type: "invoice", productionCost: 0, productionCostDate: "" },
    { id: "inv5", type: "invoice", productionCost: 999, productionCostDate: "2026-06-05", deleted: true },
    { id: "q1", type: "quotation", productionCost: 777, productionCostDate: "2026-06-05" },
  ];
  const payments = [
    { date: "2026-06-01", amount: 2000 },
    { date: "2026-06-28", amount: 750.25 },
    { date: "2026-07-01", amount: 5000 },
    { date: "2026-06-15", amount: 999, deleted: true },
  ];
  // June: payments 2750.25; costs recorded in June = 1000 + 250 (each once).
  assert.deepEqual(monthlyFinancialSummary(payments, docs, "2026-06"), {
    month: "2026-06", paymentsReceived: 2750.25, productionCosts: 1250,
    estimatedProfitLoss: 1500.25, status: "Profitable",
  });
  // July: only the July payment and July-recorded cost count.
  assert.deepEqual(monthlyFinancialSummary(payments, docs, "2026-07"), {
    month: "2026-07", paymentsReceived: 5000, productionCosts: 500,
    estimatedProfitLoss: 4500, status: "Profitable",
  });
  // Cost recorded once stays once however many instalments were paid:
  // June profit above uses the single 1000 + 250, not per-payment copies.
  assert.equal(monthlyFinancialSummary([], docs, "2026-06").status, "Loss");
  assert.equal(monthlyFinancialSummary([], [], "2026-06").status, "Break-even");
  assert.equal(monthlyFinancialSummary([{ date: "2026-06-02", amount: 1250 }], docs, "2026-06").status, "Break-even");
});

test("mergeSnapshots carries internal production cost fields with the document", () => {
  const local = { customers: [], payments: [], counters: [], settings: null,
    documents: [{ id: "inv1", type: "invoice", number: "INV-26-0001", productionCost: 2345.67, productionCostDate: "2026-06-15", updatedAt: 500, version: 4, deviceId: "A" }] };
  const remote = { customers: [], payments: [], counters: [], settings: null,
    documents: [{ id: "inv1", type: "invoice", number: "INV-26-0001", updatedAt: 200, version: 2, deviceId: "B" }] };
  const { merged } = mergeSnapshots(local, remote);
  assert.equal(merged.documents[0].productionCost, 2345.67);
  assert.equal(merged.documents[0].productionCostDate, "2026-06-15");
});

test("mergeSnapshots exact divergence: PC subset + phone superset converge both ways", () => {
  const inv1Pc = { id: "doc-inv1", type: "invoice", number: "INV-26-0001", status: "issued", productionCost: 0, productionCostDate: "", updatedAt: 1000, version: 2, deviceId: "pc" };
  const inv1Phone = { ...inv1Pc, productionCost: 2345.67, productionCostDate: "2026-12-20", updatedAt: 2000, version: 3, deviceId: "phone" };
  const inv2 = { id: "doc-inv2", type: "invoice", number: "INV-26-0002", status: "issued", customerId: "c2", updatedAt: 3000, version: 2, deviceId: "phone" };
  const inv3 = { id: "doc-inv3", type: "invoice", number: "INV-26-0003", status: "issued", customerId: "c3", updatedAt: 4000, version: 2, deviceId: "phone" };
  const pc = { customers: [{ id: "c1", name: "One", updatedAt: 1000, version: 2, deviceId: "pc" }],
    documents: [inv1Pc], payments: [{ id: "p1", documentId: "doc-inv1", documentNumber: "INV-26-0001", amount: 100, updatedAt: 1100, version: 1, deviceId: "pc" }],
    counters: [{ key: "INV-26", next: 2 }], settings: null };
  const phone = { customers: [{ id: "c1", name: "One Ltd", updatedAt: 2000, version: 3, deviceId: "phone" },
      { id: "c2", name: "Two", updatedAt: 3000, version: 1, deviceId: "phone" },
      { id: "c3", name: "Three", updatedAt: 4000, version: 1, deviceId: "phone" }],
    documents: [inv1Phone, inv2, inv3],
    payments: [{ id: "p2", documentId: "doc-inv2", documentNumber: "INV-26-0002", amount: 200, updatedAt: 3100, version: 1, deviceId: "phone" },
               { id: "p3", documentId: "doc-inv3", documentNumber: "INV-26-0003", amount: 300, updatedAt: 4100, version: 1, deviceId: "phone" },
               pc.payments[0]],
    counters: [{ key: "INV-26", next: 4 }], settings: null };

  for (const [a, b] of [[pc, phone], [phone, pc]]) {
    const { merged } = mergeSnapshots(a, b);
    assert.deepEqual(merged.documents.map((d) => d.id).sort(), ["doc-inv1", "doc-inv2", "doc-inv3"]);
    assert.deepEqual(merged.customers.map((c) => c.id).sort(), ["c1", "c2", "c3"]);
    assert.deepEqual(merged.payments.map((x) => x.documentNumber).sort(), ["INV-26-0001", "INV-26-0002", "INV-26-0003"]);
    const inv1 = merged.documents.find((d) => d.id === "doc-inv1");
    assert.equal(inv1.version, 3);
    assert.equal(inv1.productionCost, 2345.67);
    assert.equal(inv1.productionCostDate, "2026-12-20");
    assert.equal(merged.counters.find((c) => c.key === "INV-26").next, 4);
  }

  // Idempotent: merging the converged set with either side again changes nothing.
  const { merged } = mergeSnapshots(pc, phone);
  const ids = (snap) => ["customers", "documents", "payments"].map((s) => snap[s].map((r) => r.id).sort().join(",")).join("|");
  assert.equal(ids(mergeSnapshots(merged, pc).merged), ids(merged));
  assert.equal(ids(mergeSnapshots(merged, phone).merged), ids(merged));
  assert.equal(mergeSnapshots(merged, merged).merged.documents.length, 3);
});

test("mergeSnapshots counter never falls behind an existing issued number", () => {
  const local = { customers: [], payments: [], counters: [{ key: "INV-26", next: 2 }], settings: null,
    documents: [{ id: "a", type: "invoice", number: "INV-26-0003", status: "issued", updatedAt: 10, version: 1, deviceId: "A" }] };
  const remote = { customers: [], payments: [], counters: [], settings: null,
    documents: [{ id: "b", type: "receipt", number: "RCP-26-0007", status: "issued", updatedAt: 10, version: 1, deviceId: "B" }] };
  const { merged } = mergeSnapshots(local, remote);
  assert.equal(merged.counters.find((c) => c.key === "INV-26").next, 4);
  assert.equal(merged.counters.find((c) => c.key === "RCP-26").next, 8);
});

test("mergeSnapshots: blank remote Client ID never overwrites a populated local one", () => {
  const local = { customers: [], documents: [], payments: [], counters: [],
    settings: { id: "app", businessName: "Local", googleClientId: "local-client.apps.googleusercontent.com", updatedAt: 100, version: 1 } };
  const remote = { customers: [], documents: [], payments: [], counters: [],
    settings: { id: "app", businessName: "Remote newer", googleClientId: "", updatedAt: 200, version: 2 } };
  const { merged } = mergeSnapshots(local, remote);
  assert.equal(merged.settings.businessName, "Remote newer"); // newest settings still win…
  assert.equal(merged.settings.googleClientId, "local-client.apps.googleusercontent.com"); // …but the populated ID survives
});

test("normalizeWhatsAppNumber: wa.me international digits", () => {
  assert.equal(normalizeWhatsAppNumber("+233 24 745 3547"), "233247453547");
  assert.equal(normalizeWhatsAppNumber("0247453547"), "233247453547");
  assert.equal(normalizeWhatsAppNumber("233247453547"), "233247453547");
  assert.equal(normalizeWhatsAppNumber("00233 247 453 547"), "233247453547");
  assert.equal(normalizeWhatsAppNumber("+1 (555) 010-2030"), "15550102030");
  assert.equal(normalizeWhatsAppNumber(""), "");
  assert.equal(normalizeWhatsAppNumber("123"), "");
  assert.equal(normalizeWhatsAppNumber("not a phone"), "");
});

test("invoice share messages: number, amounts and customer; never internal cost", () => {
  const fields = {
    businessName: "Innov8 Publications", customerName: "SACO Ghana",
    invoiceNumber: "INV-26-0001", totalLabel: fmtGHS(6550), paidLabel: fmtGHS(1000),
    amountDueLabel: fmtGHS(5550),
    // Even if a caller passes a whole document, cost fields are ignored:
    productionCost: 987654, productionCostDate: "2026-06-15",
  };
  const wa = buildInvoiceWhatsAppMessage(fields);
  assert.match(wa, /Hello SACO Ghana/);
  assert.match(wa, /invoice INV-26-0001/);
  assert.match(wa, /Invoice total: GH₵ 6,550\.00/);
  assert.match(wa, /Amount due: GH₵ 5,550\.00/);
  assert.ok(!wa.includes("987654") && !wa.includes("987,654") && !/cost|profit/i.test(wa));

  const mail = buildInvoiceEmailMessage(fields);
  assert.match(mail.subject, /INV-26-0001/);
  assert.match(mail.subject, /amount due GH₵ 5,550\.00/);
  assert.match(mail.body, /Dear SACO Ghana/);
  assert.match(mail.body, /Amount paid: GH₵ 1,000\.00/);
  assert.ok(!mail.body.includes("987654") && !/cost|profit/i.test(mail.body));

  assert.equal(isUsableEmail("a@b.co"), true);
  assert.equal(isUsableEmail("not-an-email"), false);
  assert.equal(isUsableEmail(""), false);
});

test("share templates: defaults merge, placeholders replace, blanks drop cleanly", () => {
  const defs = getShareTemplates({});
  assert.match(defs.invoiceWhatsApp, /\{invoice_number\}/);
  assert.match(defs.receiptEmail.subject, /\{document_number\}/);
  assert.match(defs.quotationEmail.body, /\{valid_until\}/);

  // A partial saved set falls back per-piece to defaults.
  const merged = getShareTemplates({ shareTemplates: {
    invoiceWhatsApp: "Hi {customer_name} — balance {amount_due}",
    receiptEmail: { subject: "Custom subject", body: "" },
  } });
  assert.equal(merged.invoiceWhatsApp, "Hi {customer_name} — balance {amount_due}");
  assert.equal(merged.invoiceEmail.subject, DEFAULT_SHARE_TEMPLATES.invoiceEmail.subject);
  assert.equal(merged.receiptEmail.subject, "Custom subject");
  assert.equal(merged.receiptEmail.body, DEFAULT_SHARE_TEMPLATES.receiptEmail.body);

  // Unavailable values leave no broken placeholders or dangling labels.
  const rendered = renderShareTemplate(
    "Hello {customer_name},\nAmount due: {amount_due}\nMethod: {payment_method}\nRef {unknown_thing} end\nBye",
    { customer_name: "Ama" },
  );
  assert.ok(!rendered.includes("{"), rendered);
  assert.ok(!rendered.includes("Amount due") && !rendered.includes("Method"), rendered);
  assert.match(rendered, /Hello Ama/);

  // Sample previews render fully for all three document types.
  for (const [doc, num] of [["invoice", "INV-26-0001"], ["receipt", "RCP-26-0001"], ["quotation", "QTN-26-0001"]]) {
    const values = sampleShareValuesFor(doc, "Innov8 Publications");
    const wa = buildShareMessage({ docType: doc, channel: "whatsapp", templates: defs, values });
    const mail = buildShareMessage({ docType: doc, channel: "email", templates: defs, values });
    assert.ok(!wa.includes("{") && !mail.subject.includes("{") && !mail.body.includes("{"), doc);
    assert.match(wa + mail.body, new RegExp(num.replace("-", "\\-")));
  }
  const q = buildShareMessage({ docType: "quotation", channel: "whatsapp", templates: defs, values: sampleShareValuesFor("quotation") });
  assert.match(q, /Valid until: 9\/6\/2026/);
  const r = buildShareMessage({ docType: "receipt", channel: "email", templates: defs, values: sampleShareValuesFor("receipt") });
  assert.match(r.body, /MTN MoMo/);
  assert.match(r.body, /Amount received: GH₵ 1,000\.00/);
});

test("mergeSnapshots: local share templates survive a newer remote settings without them", () => {
  const local = { customers: [], documents: [], payments: [], counters: [],
    settings: { id: "app", updatedAt: 100, shareTemplates: { invoiceWhatsApp: "mine" } } };
  const remote = { customers: [], documents: [], payments: [], counters: [],
    settings: { id: "app", businessName: "Remote", updatedAt: 200 } };
  const { merged } = mergeSnapshots(local, remote);
  assert.equal(merged.settings.businessName, "Remote");
  assert.equal(merged.settings.shareTemplates.invoiceWhatsApp, "mine");
});

test("mergeSnapshots tombstone for one record never drops unrelated records", () => {
  const local = { customers: [], payments: [], counters: [], settings: null, documents: [
    { id: "keep", type: "invoice", number: "INV-26-0002", status: "issued", updatedAt: 100, version: 1, deviceId: "A" },
    { id: "gone", type: "invoice", number: "INV-26-0001", status: "issued", updatedAt: 100, version: 1, deviceId: "A" }] };
  const remote = { customers: [], payments: [], counters: [], settings: null, documents: [
    { id: "gone", type: "invoice", number: "INV-26-0001", status: "issued", deleted: true, updatedAt: 200, version: 2, deviceId: "B" }] };
  const { merged } = mergeSnapshots(local, remote);
  assert.equal(merged.documents.length, 2);
  assert.equal(merged.documents.find((d) => d.id === "gone").deleted, true);
  assert.equal(merged.documents.find((d) => d.id === "keep").deleted, undefined);
});
