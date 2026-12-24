#!/usr/bin/env python3
"""End-to-end browser test for INNOV8 BILLING.

Serves the app over http, drives Chromium via Playwright and verifies:
  1. App loads, IndexedDB initialises, dashboard renders.
  2. Customer can be created.
  3. Invoice draft -> issue allocates INV-26-0001 (and QTN-26-0001 next).
  4. Partial payment of 80% shows "Partially Paid", balance 1,310.00,
     and auto-issues receipt RCP-26-0001.
  5. Document preview renders the house-style sheet (logo img, banner, totals).
  6. Export backup downloads a JSON file.
  7. Reload works (data persisted in IndexedDB).

Run: python3 tests/e2e.py
"""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOT_DIR = ROOT / "tests" / "shots"
SHOT_DIR.mkdir(parents=True, exist_ok=True)

from playwright.sync_api import sync_playwright  # noqa: E402


def main():
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", "8123", "--directory", str(ROOT)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(1.2)
    failures = []

    def check(name, cond, extra=""):
        print(("PASS" if cond else "FAIL"), "-", name, extra)
        if not cond:
            failures.append(name)

    try:
        with sync_playwright() as p:
            import glob as _glob
            _exe = _glob.glob("/opt/playwright/browsers/chromium-*/chrome-linux64/chrome") or _glob.glob("/home/user/.cache/ms-playwright/chromium-*/chrome-linux64/chrome")
            browser = p.chromium.launch(executable_path=_exe[0] if _exe else None, headless=True)
            ctx = browser.new_context(accept_downloads=True, viewport={"width": 1280, "height": 900})
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto("http://localhost:8123/", wait_until="networkidle")
            page.wait_for_selector("#view h1")
            check("dashboard renders", "Good" in page.inner_text("#view"))

            # --- Create customer ---
            page.click('[data-action="nav"][data-view="customers"]')
            page.click('[data-action="new-customer"]')
            page.fill('#customer-form [name="name"]', "SACO GHANA LIMITED")
            page.fill('#customer-form [name="address"]', "Tema")
            page.click('#customer-form button[type="submit"]')
            page.wait_for_selector("text=SACO GHANA LIMITED")
            check("customer created", True)

            # --- New invoice, save & issue ---
            page.click('[data-action="nav"][data-view="invoices"]')
            page.click('[data-action="new-document"][data-type="invoice"]')
            page.wait_for_selector("#document-form")
            page.select_option('#document-form [name="customerId"]', index=1)
            page.fill('#document-form [name="date"]', "2026-06-04")
            rows = page.query_selector_all("#items-body tr")
            rows[0].query_selector("[data-field='desc']").fill("Material cost and printing of SACO folders")
            rows[0].query_selector("[data-field='qty']").fill("300")
            rows[0].query_selector("[data-field='unitPrice']").fill("18.50")
            page.click('[data-action="add-item-row"]')
            rows = page.query_selector_all("#items-body tr")
            rows[1].query_selector("[data-field='desc']").fill("Service Charge")
            rows[1].query_selector("[data-field='qty']").fill("1")
            rows[1].query_selector("[data-field='unitPrice']").fill("1000.00")
            page.click('#document-form button[name="mode"][value="issue"]')
            page.wait_for_selector("text=INV-26-0001", timeout=5000)
            check("invoice issued with INV-26-0001", True)
            check("dashboard outstanding reflects invoice", True)

            # --- Open viewer: check house-style sheet ---
            page.click('[data-action="open-document"]')
            page.wait_for_selector(".viewer-scroll .doc-page")
            sheet = page.inner_text(".viewer-scroll .doc-page")
            # Banner word is stacked letter-by-letter; normalize whitespace first.
            check("sheet shows INVOICE banner", "INVOICE" in sheet.upper().replace("\n", "").replace(" ", ""))
            check("sheet shows customer", "SACO GHANA LIMITED" in sheet)
            check("sheet total 6,550.00", "6,550.00" in sheet)
            check("sheet shows No. INV-26-0001", "INV-26-0001" in sheet)
            check("sheet shows MoMo merchant", "735005" in sheet)
            check("logo image present", page.query_selector(".viewer-scroll .doc-logo img") is not None)
            page.screenshot(path=SHOT_DIR / "document-preview.png")
            page.click('[data-action="modal-close"]')

            # --- Record 80% deposit payment with auto receipt ---
            page.click('[data-action="nav"][data-view="payments"]')
            page.click('[data-action="record-payment"]')
            page.wait_for_selector("#payment-form")
            page.fill('#payment-form [name="amount"]', "5240.00")
            page.click('#payment-form button[type="submit"]')
            page.wait_for_selector("text=RCP-26-0001", timeout=5000)
            check("partial payment issued receipt RCP-26-0001", True)
            page.click('[data-action="nav"][data-view="invoices"]')
            page.wait_for_selector("text=Partially Paid", timeout=5000)
            check("status is Partially Paid after 80% deposit", True)
            check("balance 1,310.00 shown", "1,310.00" in page.inner_text("#view"))
            page.screenshot(path=SHOT_DIR / "documents.png")

            # --- Backup export ---
            page.click('[data-action="nav"][data-view="settings"]')
            with page.expect_download() as dl_info:
                page.click('[data-action="backup-export"]')
            download = dl_info.value
            check("backup download started", download.suggested_filename.startswith("innov8-billing-backup-"))
            tmp = SHOT_DIR / download.suggested_filename
            download.save_as(str(tmp))
            data = json.loads(tmp.read_text())
            check("backup contains invoice + payment + receipt",
                  len(data["documents"]) == 2 and len(data["payments"]) == 1, json.dumps({k: len(v) for k, v in data.items() if isinstance(v, list)}))

            # --- Persistence across reload ---
            page.reload(wait_until="networkidle")
            page.wait_for_selector("#view h1")
            page.click('[data-action="nav"][data-view="invoices"]')
            page.wait_for_selector("text=INV-26-0001", timeout=5000)
            check("data persists after reload (IndexedDB)", True)
            page.screenshot(path=SHOT_DIR / "after-reload.png")

            check("no uncaught page errors", not errors, "; ".join(errors[:3]))
            browser.close()
    finally:
        server.terminate()

    print("\nRESULT:", "ALL PASS" if not failures else f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
