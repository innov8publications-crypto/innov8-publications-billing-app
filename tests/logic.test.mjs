// Unit tests for the pure domain logic (run: node --test tests/)
import { test } from "node:test";
import assert from "node:assert/strict";
import { round2, parseMoney, fmtMoney, docTotals, balanceOf, paymentStatus, isOverpayment, addDays, fmtDate } from "../js/core/money.js";
import { formatNumber, counterKey, yearCode, prefixFor } from "../js/core/numbering.js";
import { mergeSnapshots } from "../js/sync.js";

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
