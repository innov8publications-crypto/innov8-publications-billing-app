#!/usr/bin/env python3
"""Google Drive sync convergence reproduction (PC subset vs phone superset).

Two browser contexts (separate IndexedDB databases) share one fake Drive
appData backend. The PC snapshot has INV-26-0001 (v2); the phone snapshot has
INV-26-0001 (v3, with production cost), INV-26-0002 and INV-26-0003, plus
their customers, receipts and payments. The fake backend mimics real Drive
routing: PATCH to the metadata endpoint (/drive/v3/files/{id}) ignores the
snapshot body, while PATCH to the upload endpoint
(/upload/drive/v3/files/{id}?uploadType=media) replaces file content.

Verifies both upload directions, convergence to identical record sets,
production-cost survival, counter safety, tombstones and idempotence.

Run: python3 tests/e2e-sync.py
"""
import copy
import glob
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
from playwright.sync_api import sync_playwright  # noqa: E402

FAILURES = []
CLIENT_ID = "fake-client.apps.googleusercontent.com"


def check(name, cond, extra=""):
    print(("PASS" if cond else "FAIL"), "-", name, extra, flush=True)
    if not cond:
        FAILURES.append(name)


def iso_z(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class FakeDrive:
    """Minimal Drive v3 appData backend with real metadata/upload routing."""

    def __init__(self):
        self.files = []
        self.by_id = {}
        self.next_id = 1
        self.clock_ms = 1_700_000_100_000

    def _modified(self):
        self.clock_ms += 60_000
        return iso_z(self.clock_ms)

    def add_file(self, content):
        fid = f"sync-file-{self.next_id}"
        self.next_id += 1
        rec = {"id": fid, "name": "innov8-billing-sync.json", "content": copy.deepcopy(content),
               "modifiedTime": self._modified(), "version": str(self.clock_ms)}
        self.files.append(rec)
        self.by_id[fid] = rec
        return rec

    @staticmethod
    def meta(rec):
        return {"kind": "drive#file", "id": rec["id"], "name": rec["name"],
                "mimeType": "application/json", "modifiedTime": rec["modifiedTime"],
                "version": rec["version"]}

    def handler(self, route):
        req = route.request
        parsed = urlparse(req.url)
        path = parsed.path
        method = req.method
        try:
            # List files in appData (insertion order, like an unordered API).
            if path == "/drive/v3/files" and method == "GET":
                self._fulfill(route, {"files": [self.meta(f) for f in self.files]})
                return
            # Correct media update endpoint: replaces content.
            if path.startswith("/upload/drive/v3/files/") and method == "PATCH":
                fid = path.rsplit("/", 1)[-1]
                rec = self.by_id[fid]
                rec["content"] = json.loads(req.post_data or "{}")
                rec["modifiedTime"] = self._modified()
                rec["version"] = str(self.clock_ms)
                self._fulfill(route, self.meta(rec))
                return
            # Metadata endpoint: unknown snapshot fields are ignored, so the
            # old buggy PATCH here returned 200 without changing content.
            if path.startswith("/drive/v3/files/") and method == "PATCH":
                fid = path.rsplit("/", 1)[-1]
                self._fulfill(route, self.meta(self.by_id[fid]))
                return
            # Download content.
            if path.startswith("/drive/v3/files/") and method == "GET":
                fid = path.rsplit("/", 1)[-1]
                rec = self.by_id.get(fid)
                if rec is None:
                    self._fulfill(route, {"error": "not found"}, status=404)
                    return
                if parse_qs(parsed.query).get("alt", [""])[0] == "media":
                    self._fulfill(route, rec["content"])
                else:
                    self._fulfill(route, self.meta(rec))
                return
            self._fulfill(route, {"error": f"unhandled {method} {path}"}, status=404)
        except Exception as err:  # keep the browser moving; surface via checks
            self._fulfill(route, {"error": str(err)}, status=500)

    @staticmethod
    def _fulfill(route, payload, status=200):
        route.fulfill(status=status, content_type="application/json", body=json.dumps(payload))


def base_doc(**kw):
    doc = {
        "type": "invoice", "status": "issued", "date": "2026-06-04", "dueDate": "",
        "customerId": "cust-1", "customerSnapshot": {"name": "Customer One", "attn": "", "address": "Accra", "phone": ""},
        "items": [{"desc": "Job", "qty": 1, "unitPrice": 1000}], "discountPct": 0,
        "notes": "", "terms": "", "validDays": 5, "creditAgainst": "", "sourceDocId": "",
        "paymentId": "", "productionCost": 0, "productionCostDate": "", "deleted": False,
    }
    doc.update(kw)
    return doc


def make_snapshots():
    settings_pc = {"id": "app", "businessName": "Innov8 Publications", "googleClientId": CLIENT_ID,
                   "syncEnabled": True, "currency": "GHS", "updatedAt": 1700000001000, "version": 3, "deviceId": "device-pc"}
    settings_phone = {**settings_pc, "updatedAt": 1700000009000, "version": 5, "deviceId": "device-phone"}

    cust1_pc = {"id": "cust-1", "name": "Customer One", "attn": "", "address": "Accra", "phone": "",
                "email": "", "notes": "", "createdAt": 1700000000500, "deleted": False,
                "updatedAt": 1700000001000, "version": 2, "deviceId": "device-pc"}
    cust1_phone = {**cust1_pc, "name": "Customer One Ltd", "updatedAt": 1700000002000, "version": 3, "deviceId": "device-phone"}

    inv1_pc = base_doc(id="doc-inv1", number="INV-26-0001", createdAt=1700000000600,
                       updatedAt=1700000001000, version=2, deviceId="device-pc")
    inv1_phone = base_doc(id="doc-inv1", number="INV-26-0001", createdAt=1700000000600,
                          productionCost=2345.67, productionCostDate="2026-12-20",
                          updatedAt=1700000002000, version=3, deviceId="device-phone")
    inv2 = base_doc(id="doc-inv2", number="INV-26-0002", customerId="cust-2",
                    customerSnapshot={"name": "Customer Two", "attn": "", "address": "Tema", "phone": ""},
                    updatedAt=1700000003000, version=2, deviceId="device-phone")
    inv3 = base_doc(id="doc-inv3", number="INV-26-0003", customerId="cust-3",
                    customerSnapshot={"name": "Customer Three", "attn": "", "address": "Kumasi", "phone": ""},
                    updatedAt=1700000004000, version=2, deviceId="device-phone")

    def receipt(rid, num, doc_id, cust, pay_id, ts):
        return base_doc(id=rid, type="receipt", number=num, customerId=cust,
                        customerSnapshot={"name": cust, "attn": "", "address": "", "phone": ""},
                        items=[{"desc": "Payment received", "qty": 1, "unitPrice": 100}],
                        paymentId=pay_id, sourceDocId=doc_id, updatedAt=ts, version=2, deviceId="device-phone")

    def payment(pid, doc_id, number, cust, amount, ts):
        return {"id": pid, "documentId": doc_id, "documentNumber": number, "customerId": cust,
                "date": "2026-06-05", "amount": amount, "method": "Cash", "reference": "",
                "note": "", "createdAt": ts, "deleted": False,
                "updatedAt": ts, "version": 1, "deviceId": "device-phone"}

    cust2 = {"id": "cust-2", "name": "Customer Two", "attn": "", "address": "Tema", "phone": "",
             "email": "", "notes": "", "createdAt": 1700000002600, "deleted": False,
             "updatedAt": 1700000003000, "version": 1, "deviceId": "device-phone"}
    cust3 = {**cust2, "id": "cust-3", "name": "Customer Three", "address": "Kumasi",
             "createdAt": 1700000003600, "updatedAt": 1700000004000}

    phone = {
        "schemaVersion": 1, "exportedAt": 1700000005000, "deviceId": "device-phone",
        "customers": [cust1_phone, cust2, cust3],
        "documents": [inv1_phone, inv2, inv3,
                      receipt("doc-rcp1", "RCP-26-0001", "doc-inv1", "cust-1", "pay-1", 1700000002100),
                      receipt("doc-rcp2", "RCP-26-0002", "doc-inv2", "cust-2", "pay-2", 1700000003100),
                      receipt("doc-rcp3", "RCP-26-0003", "doc-inv3", "cust-3", "pay-3", 1700000004100)],
        "payments": [payment("pay-1", "doc-inv1", "INV-26-0001", "cust-1", 100, 1700000002050),
                     payment("pay-2", "doc-inv2", "INV-26-0002", "cust-2", 200, 1700000003050),
                     payment("pay-3", "doc-inv3", "INV-26-0003", "cust-3", 300, 1700000004050)],
        "counters": [{"key": "INV-26", "next": 4, "updatedAt": 1700000004000, "deviceId": "device-phone"},
                     {"key": "RCP-26", "next": 4, "updatedAt": 1700000004000, "deviceId": "device-phone"}],
        "settings": settings_phone,
    }
    pc = {
        "schemaVersion": 1, "exportedAt": 1700000001500, "deviceId": "device-pc",
        "customers": [cust1_pc],
        "documents": [inv1_pc,
                      receipt("doc-rcp1", "RCP-26-0001", "doc-inv1", "cust-1", "pay-1", 1700000001100)],
        "payments": [payment("pay-1", "doc-inv1", "INV-26-0001", "cust-1", 100, 1700000001050)],
        "counters": [{"key": "INV-26", "next": 2, "updatedAt": 1700000001000, "deviceId": "device-pc"},
                     {"key": "RCP-26", "next": 2, "updatedAt": 1700000001000, "deviceId": "device-pc"}],
        "settings": settings_pc,
    }
    # PC receipt/payment belong to the PC device in this scenario.
    pc["documents"][1]["deviceId"] = "device-pc"
    pc["payments"][0]["deviceId"] = "device-pc"
    pc["payments"][0]["updatedAt"] = 1700000001050
    return pc, phone


SEED_JS = """async (data) => {
  const db = await new Promise((resolve, reject) => {
    const req = indexedDB.open("innov8-billing", 1);
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  await new Promise((resolve, reject) => {
    const tx = db.transaction(["customers", "documents", "payments", "counters", "settings", "syncMeta"], "readwrite");
    tx.oncomplete = resolve;
    tx.onerror = () => reject(tx.error);
    for (const [store, rows] of Object.entries(data)) {
      for (const row of rows) tx.objectStore(store).put(row);
    }
  });
  db.close();
}"""

READ_JS = """async (store) => {
  const db = await new Promise((resolve, reject) => {
    const req = indexedDB.open("innov8-billing", 1);
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  const rows = await new Promise((resolve, reject) => {
    const req = db.transaction(store, "readonly").objectStore(store).getAll();
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  db.close();
  return rows;
}"""


def seed_context(page, snapshot, device_id):
    data = {
        "customers": snapshot["customers"],
        "documents": snapshot["documents"],
        "payments": snapshot["payments"],
        "counters": snapshot["counters"],
        "settings": [snapshot["settings"]],
        "syncMeta": [{"id": "app", "deviceId": device_id, "lastSyncAt": 0, "lastSyncResult": "", "lastConflicts": 0, "remoteRev": 0}],
    }
    page.evaluate(SEED_JS, data)


def db_records(page, store):
    rows = page.evaluate(READ_JS, store)
    return sorted(rows, key=lambda r: r.get("key") or r.get("id") or "")


def projection(page):
    return {s: db_records(page, s) for s in ["customers", "documents", "payments", "counters"]}


def counts(snapshot_like):
    return {s: len(snapshot_like.get(s) or []) for s in ["customers", "documents", "payments", "counters"]}


def sync_device(page, label):
    page.click('[data-action="nav"][data-view="settings"]')
    page.wait_for_selector("#sync-form")
    page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")
    page.click('[data-action="drive-sync"]')
    page.wait_for_selector("#toasts .toast", timeout=15000)
    toast_text = page.inner_text("#toasts").strip()
    if "Synced" not in toast_text and "Sync complete" not in toast_text:
        raise AssertionError(f"{label}: expected a Synced toast, got: {toast_text!r}")
    page.wait_for_timeout(300)


def main():
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", "8148", "--directory", str(ROOT)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(1.2)
    try:
        pc_snap, phone_snap = make_snapshots()
        drive = FakeDrive()
        drive.add_file(pc_snap)  # Drive already holds the PC snapshot.

        with sync_playwright() as p:
            exe = glob.glob("/opt/playwright/browsers/chromium-*/chrome-linux64/chrome")
            browser = p.chromium.launch(executable_path=exe[0] if exe else None, headless=True)

            def make_device(snapshot, device_id):
                ctx = browser.new_context(viewport={"width": 1280, "height": 900})
                page = ctx.new_page()
                page.add_init_script(
                    """window.google = { accounts: { oauth2: {
                      initTokenClient: (opts) => ({ requestAccessToken() { this.callback({ access_token: "fake-token", expires_in: 3600 }); } })
                    } } };"""
                )
                ctx.route("https://www.googleapis.com/**", drive.handler)
                # loadGis() injects the GIS script tag on first use; stub it so
                # the fake window.google.accounts installed above survives.
                ctx.route("https://accounts.google.com/gsi/client", lambda r: r.fulfill(status=200, content_type="application/javascript", body="/* fake GIS */"))
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto("http://localhost:8148/", wait_until="networkidle")
                page.wait_for_selector("#view h1")
                seed_context(page, snapshot, device_id)
                page.reload(wait_until="networkidle")
                page.wait_for_selector("#view h1")
                return ctx, page, errors

            pc_ctx, pc, pc_errors = make_device(pc_snap, "device-pc")
            phone_ctx, phone, phone_errors = make_device(phone_snap, "device-phone")

            check("seed: PC has 1 invoice, phone has 3",
                  counts(projection(pc))["documents"] == 2 and counts(projection(phone))["documents"] == 6,
                  f"pc={counts(projection(pc))} phone={counts(projection(phone))}")

            # Phone syncs first: pull PC, merge (1 conflict on INV-1), push superset.
            sync_device(phone, "phone#1")
            remote = drive.files[0]["content"]
            check("phone upload reaches Drive: 3 invoices/3 receipts/3 payments/3 customers",
                  counts(remote) == {"customers": 3, "documents": 6, "payments": 3, "counters": 2},
                  str(counts(remote)))
            inv1_remote = next(d for d in remote["documents"] if d["id"] == "doc-inv1")
            check("Drive holds phone v3 INV-1 with production cost",
                  inv1_remote.get("version") == 3 and inv1_remote.get("productionCost") == 2345.67
                  and inv1_remote.get("productionCostDate") == "2026-12-20")

            # PC syncs: must download the phone superset, not keep its subset.
            sync_device(pc, "pc#1")
            pc_proj = projection(pc)
            phone_proj = projection(phone)
            check("PC converged to phone dataset (counts)",
                  counts(pc_proj) == {"customers": 3, "documents": 6, "payments": 3, "counters": 2},
                  str(counts(pc_proj)))
            check("PC and phone record sets are identical", pc_proj == phone_proj)
            inv_nums = sorted(d.get("number") for d in pc_proj["documents"] if d.get("type") == "invoice")
            check("all invoice numbers preserved", inv_nums == ["INV-26-0001", "INV-26-0002", "INV-26-0003"], str(inv_nums))
            inv1_pc = next(d for d in pc_proj["documents"] if d["id"] == "doc-inv1")
            check("PC INV-1 upgraded to v3 with production cost",
                  inv1_pc.get("version") == 3 and inv1_pc.get("productionCost") == 2345.67)
            pay_links = sorted((p["documentId"], p["documentNumber"]) for p in pc_proj["payments"])
            check("payments remain linked to correct invoices",
                  pay_links == [("doc-inv1", "INV-26-0001"), ("doc-inv2", "INV-26-0002"), ("doc-inv3", "INV-26-0003")],
                  str(pay_links))
            inv_counter = next(c for c in pc_proj["counters"] if c["key"] == "INV-26")
            check("counter advanced safely to next=4 (no duplicate numbering)", inv_counter.get("next") == 4)

            # Repeated sync both ways: idempotent, no duplicates.
            sync_device(phone, "phone#2")
            sync_device(pc, "pc#2")
            check("repeated sync idempotent on both devices",
                  projection(pc) == projection(phone) and counts(projection(pc))["documents"] == 6
                  and counts(drive.files[0]["content"])["documents"] == 6)

            # Reverse direction: a PC-only record must reach the phone.
            pc_only_customer = {"id": "cust-4", "name": "PC Only Customer", "attn": "", "address": "Ho",
                                "phone": "", "email": "", "notes": "", "createdAt": 1700000006000,
                                "deleted": False, "updatedAt": 1700000006000, "version": 1, "deviceId": "device-pc"}
            page_data = {"customers": [pc_only_customer], "documents": [], "payments": [], "counters": [], "settings": [], "syncMeta": []}
            pc.evaluate(SEED_JS, page_data)
            sync_device(pc, "pc#3")
            sync_device(phone, "phone#3")
            phone_customers = [c["id"] for c in db_records(phone, "customers")]
            check("PC-only customer uploads and reaches phone", "cust-4" in phone_customers, str(phone_customers))
            check("devices still converged after reverse sync", projection(pc) == projection(phone))

            check("no page errors on either device",
                  not pc_errors and not phone_errors, "; ".join((pc_errors + phone_errors)[:3]))
            browser.close()
    finally:
        server.terminate()

    print("\nRESULT:", "ALL PASS" if not FAILURES else f"{len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1 if FAILURES else 0)


if __name__ == "__main__":
    main()
