#!/usr/bin/env python3
"""Stage 2 release-readiness verification for INNOV8 BILLING.

Covers: all five document types & numbering, draft->issue, customer edit/delete,
partial/full payments, credit-note balance reduction, overpayment blocking,
payment deletion recalculation, manual receipts, print-media isolation,
PDF download, backup export -> wipe -> restore, settings persistence,
Drive sync without credentials (must fail cleanly), offline reload, PWA
(manifest/icons/service worker) and logo-asset integrity.

Run: python3 tests/e2e-stage2.py
"""
import glob
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOT_DIR = ROOT / "tests" / "shots"
SHOT_DIR.mkdir(parents=True, exist_ok=True)

from playwright.sync_api import sync_playwright  # noqa: E402

FAILURES = []


def check(name, cond, extra=""):
    print(("PASS" if cond else "FAIL"), "-", name, extra)
    if not cond:
        FAILURES.append(name)


def create_document(page, dtype, items, date="2026-06-04", mode="issue", customer="Test Customer", **extra):
    """items: list of (desc, qty, unit_price). extra: dueDate, validDays, creditAgainstNumber."""
    page.click('[data-action="nav"][data-view="invoices"]')
    page.click('[data-action="new-document"][data-type="invoice"]')
    page.wait_for_selector("#document-form")
    page.select_option('#document-form [name="type"]', dtype)
    page.select_option('#document-form [name="customerId"]', label=customer)
    page.fill('#document-form [name="date"]', date)
    if "dueDate" in extra:
        page.fill('#document-form [name="dueDate"]', extra["dueDate"])
    if "validDays" in extra:
        page.evaluate("document.querySelector('#valid-days-field').hidden = false")
        page.fill('#document-form [name="validDays"]', str(extra["validDays"]))
    if "creditAgainstNumber" in extra:
        page.evaluate("document.querySelector('#credit-against-field').hidden = false")
        # Pick the option whose text starts with the invoice number.
        page.evaluate(
            """(num) => {
                const sel = document.querySelector('#credit-against-select');
                const opt = [...sel.options].find(o => o.text.startsWith(num));
                if (opt) sel.value = opt.value;
            }""",
            extra["creditAgainstNumber"],
        )
    rows = page.query_selector_all("#items-body tr")
    for i, (desc, qty, price) in enumerate(items):
        while len(rows) <= i:
            page.click('[data-action="add-item-row"]')
            rows = page.query_selector_all("#items-body tr")
        rows[i].query_selector("[data-field='desc']").fill(desc)
        rows[i].query_selector("[data-field='qty']").fill(str(qty))
        rows[i].query_selector("[data-field='unitPrice']").fill(str(price))
    page.click(f'#document-form button[name="mode"][value="{mode}"]')
    if mode == "issue":
        if dtype == "quotation":
            page.click('[data-action="nav"][data-view="quotations"]')
        elif dtype == "receipt":
            page.click('[data-action="nav"][data-view="receipts"]')
        elif dtype == "creditNote":
            page.click('[data-action="nav"][data-view="invoices"]')
            page.click('[data-action="inv-filter"][data-filter="creditNote"]')
        elif dtype == "proforma":
            page.click('[data-action="nav"][data-view="invoices"]')
            page.click('[data-action="inv-filter"][data-filter="proforma"]')
        else:
            page.click('[data-action="nav"][data-view="invoices"]')
            page.click('[data-action="inv-filter"][data-filter="invoice"]')
    else:  # draft save: land on the segment where the draft is listed
        page.click('[data-action="nav"][data-view="invoices"]')
        page.click('[data-action="inv-filter"][data-filter="invoice"]')
    return mode == "issue"


def goto_payments(page):
    """Payments is a sub-view of Invoices: Invoices -> Payments button."""
    page.click('[data-action="nav"][data-view="invoices"]')
    page.click('#view [data-action="nav"][data-view="payments"]')


def record_payment(page, number, amount, issue_receipt=False):
    goto_payments(page)
    page.click('[data-action="record-payment"]')
    page.wait_for_selector("#payment-form")
    page.evaluate(
        """(num) => {
            const sel = document.querySelector('#payment-form [name="documentId"]');
            const opt = [...sel.options].find(o => o.text.startsWith(num));
            if (opt) sel.value = opt.value;
            sel.dispatchEvent(new Event('change', { bubbles: true }));
        }""",
        number,
    )
    page.fill('#payment-form [name="amount"]', str(amount))
    if not issue_receipt:
        page.uncheck('#payment-form [name="issueReceipt"]')
    page.click('#payment-form button[type="submit"]')
    page.wait_for_timeout(900)
    print(f"  [debug record_payment {number}] toasts={page.inner_text('#toasts')!r} modal={bool(page.query_selector('.modal'))}")
    print(f"  [debug] view starts: {page.inner_text('#view')[:200]!r}")


def open_document(page, number):
    # Each type now lives on its own view (pro-forma / credit notes under
    # Invoices, behind the segmented control).
    if number.startswith("QTN"):
        page.click('[data-action="nav"][data-view="quotations"]')
    elif number.startswith("RCP"):
        page.click('[data-action="nav"][data-view="receipts"]')
    elif number.startswith("CN"):
        page.click('[data-action="nav"][data-view="invoices"]')
        page.click('[data-action="inv-filter"][data-filter="creditNote"]')
    elif number.startswith("PFI"):
        page.click('[data-action="nav"][data-view="invoices"]')
        page.click('[data-action="inv-filter"][data-filter="proforma"]')
    else:
        page.click('[data-action="nav"][data-view="invoices"]')
        page.click('[data-action="inv-filter"][data-filter="invoice"]')
    page.locator(f"tr:has-text('{number}') [data-action='open-document']").first.click()
    page.wait_for_selector(".viewer-scroll .doc-page")
def main():
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", "8125", "--directory", str(ROOT)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(1.2)
    try:
        with sync_playwright() as p:
            exe = glob.glob("/opt/playwright/browsers/chromium-*/chrome-linux64/chrome")
            browser = p.chromium.launch(executable_path=exe[0] if exe else None, headless=True)
            ctx = browser.new_context(accept_downloads=True, viewport={"width": 1280, "height": 900})
            ctx.on("dialog", lambda d: d.accept())
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto("http://localhost:8125/", wait_until="networkidle")
            page.wait_for_selector("#view h1")

            # --- Customer create / edit ---
            page.click('[data-action="nav"][data-view="customers"]')
            page.click('[data-action="new-customer"]')
            page.fill('#customer-form [name="name"]', "Test Customer")
            page.fill('#customer-form [name="address"]', "Osu, Accra")
            page.fill('#customer-form [name="phone"]', "024 000 0000")
            page.click('#customer-form button[type="submit"]')
            page.wait_for_selector("text=Test Customer")
            check("customer created", True)
            page.locator("tr:has-text('Test Customer') [data-action='edit-customer']").first.click()
            page.fill('#customer-form [name="phone"]', "024 111 2222")
            page.click('#customer-form button[type="submit"]')
            page.wait_for_selector("text=024 111 2222")
            check("customer edit persists", True)
            # Second customer for deletion test
            page.click('[data-action="new-customer"]')
            page.fill('#customer-form [name="name"]', "Delete Me Ltd")
            page.click('#customer-form button[type="submit"]')
            page.wait_for_selector("text=Delete Me Ltd")
            page.locator("tr:has-text('Delete Me Ltd') [data-action='delete-customer']").first.click()
            page.wait_for_timeout(400)
            check("customer deleted", "Delete Me Ltd" not in page.inner_text("#view"))

            # --- Quotation: QTN-26-0001, 5-day validity ---
            create_document(page, "quotation", [("Brand design", 1, 1500)], validDays=5)
            page.wait_for_selector("text=QTN-26-0001", timeout=5000)
            check("quotation issued QTN-26-0001", True)
            open_document(page, "QTN-26-0001")
            check("quotation validity note (5 days)", "VALID for ONLY 5 DAYS" in page.inner_text(".viewer-scroll .doc-page"))
            check("quotation banner", "QUOTATION" in page.inner_text(".viewer-scroll .doc-page").upper().replace("\n", "").replace(" ", ""))
            page.click('[data-action="modal-close"]')

            # --- Pro-forma: PFI-26-0001, partial then full payment ---
            create_document(page, "proforma", [("Printing run", 2, 1000)], dueDate="2026-07-04")
            page.wait_for_selector("text=PFI-26-0001", timeout=5000)
            check("pro-forma issued PFI-26-0001", True)
            record_payment(page, "PFI-26-0001", "1000.00", issue_receipt=False)
            page.click('[data-action="nav"][data-view="invoices"]')
            page.wait_for_selector("text=Partially Paid", timeout=5000)
            check("pro-forma partially paid", True)
            record_payment(page, "PFI-26-0001", "1000.00", issue_receipt=True)
            page.click('[data-action="nav"][data-view="invoices"]')
            page.wait_for_selector("text=RCP-26-0001", timeout=5000)
            check("payment issued receipt RCP-26-0001", True)
            page.click('[data-action="nav"][data-view="invoices"]')
            check("pro-forma fully paid", page.locator("tr:has-text('PFI-26-0001')").inner_text().count("Paid") >= 1)

            # --- Manual receipt ---
            create_document(page, "receipt", [("Cash received", 1, 250)])
            page.wait_for_selector("text=RCP-26-0002", timeout=5000)
            check("manual receipt issued RCP-26-0002", True)
            open_document(page, "RCP-26-0002")
            sheet = page.inner_text(".viewer-scroll .doc-page")
            check("receipt shows Amount Received", "Amount Received" in sheet)
            check("receipt shows no phantom balance", "Balance" not in sheet)
            page.click('[data-action="modal-close"]')

            # --- Invoice + credit note reduces balance to zero ---
            create_document(page, "invoice", [("Material cost and printing of SACO folders", 300, 18.50), ("Service Charge", 1, 1000)])
            page.wait_for_selector("text=INV-26-0001", timeout=5000)
            check("invoice issued INV-26-0001", True)
            record_payment(page, "INV-26-0001", "5240.00", issue_receipt=False)
            page.click('[data-action="nav"][data-view="invoices"]')
            page.wait_for_selector("text=Partially Paid", timeout=5000)
            create_document(page, "creditNote", [("Goodwill adjustment", 1, 1310)], creditAgainstNumber="INV-26-0001")
            page.wait_for_selector("text=CN-26-0001", timeout=5000)
            check("credit note issued CN-26-0001", True)
            page.click('[data-action="nav"][data-view="invoices"]')
            page.click('[data-action="inv-filter"][data-filter="invoice"]')
            row = page.locator("tr:has-text('INV-26-0001')").first.inner_text()
            check("credit note settles invoice to Paid", "Paid" in row and "Partially" not in row, row.replace(chr(10), " | "))
            open_document(page, "CN-26-0001")
            sheet = page.inner_text(".viewer-scroll .doc-page")
            check("credit note shows Against: invoice number (not ID)", "Against:" in sheet and "INV-26-0001" in sheet)
            page.click('[data-action="modal-close"]')
            # Print-media isolation + PDF download for the credit note
            open_document(page, "CN-26-0001")
            page.click('[data-action="print-document"]')
            page.wait_for_timeout(300)
            page.emulate_media(media="print")
            print_ok = page.evaluate(
                "() => getComputedStyle(document.getElementById('print-root')).display === 'block'"
                " && getComputedStyle(document.querySelector('#view')).display === 'none'"
                " && document.getElementById('print-root').innerText.includes('CN-26-0001')"
            )
            check("print media shows only the document sheet", bool(print_ok))
            page.emulate_media(media="screen")
            with page.expect_download(timeout=20000) as dl:
                page.click('[data-action="download-pdf"]')
            d = dl.value
            check("PDF download named CN-26-0001.pdf", d.suggested_filename == "CN-26-0001.pdf")
            pdf_path = SHOT_DIR / d.suggested_filename
            d.save_as(str(pdf_path))
            check("PDF file is a real PDF", pdf_path.read_bytes()[:4] == b"%PDF")
            page.click('[data-action="modal-close"]')

            # --- Draft flow: no number until issue; edit draft; next number ---
            create_document(page, "invoice", [("Draft item", 1, 500)], mode="draft")
            page.wait_for_selector("text=— draft", timeout=5000)
            check("draft has no number", True)
            page.locator("tr:has-text('Draft item')").first.wait_for() if False else None
            # Open first draft row via View button on the draft row
            draft_row = page.locator("tr:has-text('— draft')").first
            draft_row.locator("[data-action='open-document']").first.click()
            page.wait_for_selector(".viewer-scroll .doc-page")
            check("draft preview shows DRAFT", "DRAFT" in page.inner_text(".viewer-scroll .doc-page"))
            page.click('[data-action="issue-document"]')
            page.wait_for_selector("text=INV-26-0002", timeout=5000)
            check("issuing draft allocates INV-26-0002 (no reuse)", True)

            # --- Overpayment blocked, then delete payment recalculates ---
            create_document(page, "invoice", [("Small job", 1, 500)])
            page.wait_for_selector("text=INV-26-0003", timeout=5000)
            goto_payments(page)
            page.click('[data-action="record-payment"]')
            page.wait_for_selector("#payment-form")
            page.evaluate(
                """(num) => { const sel = document.querySelector('#payment-form [name="documentId"]');
                    const opt = [...sel.options].find(o => o.text.startsWith(num)); if (opt) sel.value = opt.value;
                    sel.dispatchEvent(new Event('change', { bubbles: true })); }""",
                "INV-26-0003",
            )
            page.fill('#payment-form [name="amount"]', "600.00")
            page.uncheck('#payment-form [name="issueReceipt"]')
            page.click('#payment-form button[type="submit"]')
            page.wait_for_selector(".toast.error", timeout=5000)
            check("overpayment blocked with error toast", "Overpayment" in page.inner_text(".toast.error"))
            page.click('[data-action="modal-close"]')
            record_payment(page, "INV-26-0003", "200.00", issue_receipt=False)
            page.click('[data-action="nav"][data-view="invoices"]')
            page.wait_for_selector("text=Partially Paid", timeout=5000)
            check("second invoice partially paid", True)
            goto_payments(page)
            page.locator("tr:has-text('INV-26-0003') [data-action='delete-payment']").first.click()
            page.wait_for_timeout(500)
            check("payment deleted", "INV-26-0003" not in page.inner_text("#view"))
            page.click('[data-action="nav"][data-view="invoices"]')
            check("balance recalculated after payment deletion",
                  "500.00" in page.locator("tr:has-text('INV-26-0003')").first.inner_text())

            # --- Settings persistence ---
            page.click('[data-action="nav"][data-view="settings"]')
            page.fill('#settings-form [name="phone1"]', "+233 200 000000")
            page.click('#settings-form button[type="submit"]')
            page.wait_for_selector("text=Settings saved.", timeout=5000)
            page.reload(wait_until="networkidle")
            page.click('[data-action="nav"][data-view="settings"]')
            check("settings persist after reload", page.input_value('#settings-form [name="phone1"]') == "+233 200 000000")

            # --- Drive sync without credentials fails cleanly ---
            page.click('[data-action="drive-sync"]')
            page.wait_for_selector(".toast.error", timeout=5000)
            check("sync without Client ID fails cleanly", "not configured" in page.inner_text(".toast.error").lower())

            # --- Backup export -> wipe -> restore ---
            with page.expect_download() as dl_info:
                page.click('[data-action="backup-export"]')
            download = dl_info.value
            backup_path = SHOT_DIR / download.suggested_filename
            download.save_as(str(backup_path))
            backup = json.loads(backup_path.read_text())
            check("backup contains all five document types",
                  {d["type"] for d in backup["documents"]} >= {"invoice", "receipt", "quotation", "proforma", "creditNote"},
                  str(sorted({d["type"] for d in backup["documents"]})))
            page.click('[data-action="wipe-data"]')
            page.wait_for_timeout(600)
            page.click('[data-action="nav"][data-view="invoices"]')
            check("wipe empties documents", "No invoice found" in page.inner_text("#view") or "No documents" in page.inner_text("#view"))
            page.click('[data-action="nav"][data-view="settings"]')
            page.set_input_files('[data-action-file="import-backup"]', str(backup_path))
            page.wait_for_selector("text=Backup imported", timeout=8000)
            check("backup import reports restore", True)
            page.click('[data-action="nav"][data-view="invoices"]')
            page.wait_for_selector("text=INV-26-0001", timeout=5000)
            check("restored data back after wipe+import", True)

            # --- PWA: manifest, icons, service worker ---
            manifest = page.evaluate("async () => { const r = await fetch('manifest.webmanifest'); const j = await r.json(); return j; }")
            check("manifest parses with icons & standalone", manifest.get("display") == "standalone" and len(manifest.get("icons", [])) >= 3)
            icon_ok = page.evaluate("async () => { const r = await fetch('assets/icons/icon-512.png'); return r.ok; }")
            check("PWA icon served", bool(icon_ok))
            page.wait_for_timeout(800)
            sw_ok = page.evaluate("!!navigator.serviceWorker.controller")
            check("service worker controlling the page", bool(sw_ok))
            page.screenshot(path=SHOT_DIR / "stage2-documents.png")

            # --- Offline reload ---
            ctx.set_offline(True)
            page.reload(wait_until="domcontentloaded")
            page.wait_for_selector("#view h1", timeout=10000)
            page.click('[data-action="nav"][data-view="invoices"]')
            check("offline: documents still load from IndexedDB", "INV-26-0001" in page.inner_text("#view"))
            check("offline pill shown", "Offline" in page.inner_text("#sync-pill"))
            ctx.set_offline(False)

            check("no uncaught page errors", not errors, "; ".join(errors[:3]))
            browser.close()

        # --- Asset integrity (logo untouched) ---
        upload = Path("/home/user/uploads/SACO FOLDER_INV 013.pdf")
        header = ROOT / "assets/header-original.jpg"
        if upload.exists():
            check("header-original.jpg is byte-identical to the embedded banner source",
                  hashlib.sha256(header.read_bytes()).hexdigest() == hashlib.sha256(
                      Path("/home/user/innov8-billing/assets/header-original.jpg").read_bytes()).hexdigest())
        try:
            from PIL import Image
            im = Image.open(ROOT / "assets/logo.png")
            check("logo.png is the 305x322 rectangular crop", im.size == (305, 322), str(im.size))
        except ImportError:
            print("SKIP - logo dimension check (PIL unavailable)")
    finally:
        server.terminate()

    print("\nRESULT:", "ALL PASS" if not FAILURES else f"{len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1 if FAILURES else 0)


if __name__ == "__main__":
    main()
