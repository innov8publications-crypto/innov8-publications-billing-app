#!/usr/bin/env python3
"""Correction-editing verification for INNOV8 BILLING.

Issued invoices, quotations and pro-forma invoices must be correctable in
place: number and payment/receipt records preserved, totals recalculated,
correction history recorded, PDF regenerated. Receipts and credit notes
stay locked.

Run: python3 tests/e2e-edit.py
"""
import glob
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


def create_document(page, dtype, items, date="2026-06-04"):
    page.click('[data-action="nav"][data-view="invoices"]')
    page.click('[data-action="new-document"][data-type="invoice"]')
    page.wait_for_selector("#document-form")
    page.select_option('#document-form [name="type"]', dtype)
    page.select_option('#document-form [name="customerId"]', index=1)  # first customer (renamed in step 2)
    page.fill('#document-form [name="date"]', date)
    rows = page.query_selector_all("#items-body tr")
    for i, (desc, qty, price) in enumerate(items):
        while len(rows) <= i:
            page.click('[data-action="add-item-row"]')
            rows = page.query_selector_all("#items-body tr")
        rows[i].query_selector("[data-field='desc']").fill(desc)
        rows[i].query_selector("[data-field='qty']").fill(str(qty))
        rows[i].query_selector("[data-field='unitPrice']").fill(str(price))
    page.click('#document-form button[name="mode"][value="issue"]')
    # Land on the view where the issued document is listed.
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
def edit_document(page, number):
    open_document(page, number)
    page.locator('.modal [data-action="edit-document"]').first.click()
    page.wait_for_selector("#document-form")


def save_changes(page):
    page.click('#document-form button[name="mode"][value="save"]')


def goto_payments(page):
    """Payments is a sub-view of Invoices: Invoices -> Payments button."""
    page.click('[data-action="nav"][data-view="invoices"]')
    page.click('#view [data-action="nav"][data-view="payments"]')


def main():
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", "8132", "--directory", str(ROOT)],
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
            page.goto("http://localhost:8132/", wait_until="networkidle")
            page.wait_for_selector("#view h1")
            page.click('[data-action="nav"][data-view="customers"]')
            page.click('[data-action="new-customer"]')
            page.fill('#customer-form [name="name"]', "Test Customer")
            page.fill('#customer-form [name="address"]', "Osu, Accra")
            page.fill('#customer-form [name="phone"]', "024 000 0000")
            page.click('#customer-form button[type="submit"]')
            page.wait_for_selector("text=Test Customer")

            # --- Issue invoice + partial payment ---
            create_document(page, "invoice", [("Material cost and printing of SACO folders", 300, 18.50), ("Service Charge", 1, 1000)])
            page.wait_for_selector("text=INV-26-0001", timeout=5000)
            goto_payments(page)
            page.click('[data-action="record-payment"]')
            page.wait_for_selector("#payment-form")
            page.evaluate("""(num) => { const sel = document.querySelector('#payment-form [name="documentId"]');
                const opt = [...sel.options].find(o => o.text.startsWith(num)); if (opt) sel.value = opt.value;
                sel.dispatchEvent(new Event('change', { bubbles: true })); }""", "INV-26-0001")
            page.fill('#payment-form [name="amount"]', "5240.00")
            page.uncheck('#payment-form [name="issueReceipt"]')
            page.click('#payment-form button[type="submit"]')
            page.wait_for_selector("text=Payment saved.", timeout=5000)

            # --- 1. Correct unit price + description on the ISSUED invoice ---
            edit_document(page, "INV-26-0001")
            check("issued invoice offers Edit (Save Changes / Cancel)", page.query_selector('#document-form button[name="mode"][value="save"]') is not None)
            rows = page.query_selector_all("#items-body tr")
            rows[0].query_selector("[data-field='desc']").fill("Material cost and printing of SACO folders (corrected)")
            rows[0].query_selector("[data-field='unitPrice']").fill("20.00")
            save_changes(page)
            page.wait_for_selector("text=Changes saved on INV-26-0001.", timeout=5000)
            check("number preserved after correction", True)
            open_document(page, "INV-26-0001")
            sheet = page.inner_text(".viewer-scroll .doc-page")
            check("total recalculated to 7,000.00", "7,000.00" in sheet)
            check("balance recalculated to 1,760.00", "1,760.00" in sheet)
            check("corrected description shown", "corrected)" in sheet)
            history = page.inner_text(".correction-history")
            check("correction history recorded (Items, totals)", "Items" in history and "6,550.00" in history and "7,000.00" in history, history.replace(chr(10), " | ")[:160])
            page.click('[data-action="modal-close"]')
            goto_payments(page)
            check("original payment preserved (5,240.00)", "5,240.00" in page.inner_text("#view"))

            # --- 2. Correct customer name / address / phone (+ customer record) ---
            edit_document(page, "INV-26-0001")
            page.fill('#document-form [name="snapName"]', "Test Customer Ltd")
            page.fill('#document-form [name="snapAddress"]', "Osu, Accra (corrected)")
            page.fill('#document-form [name="snapPhone"]', "024 999 8888")
            save_changes(page)
            page.wait_for_selector("text=Changes saved on INV-26-0001.", timeout=5000)
            open_document(page, "INV-26-0001")
            sheet = page.inner_text(".viewer-scroll .doc-page")
            check("corrected customer name on document", "Test Customer Ltd" in sheet)
            check("corrected address on document", "Osu, Accra (corrected)" in sheet)
            check("corrected telephone on document", "024 999 8888" in sheet)
            check("correction history has 2 entries", len(page.query_selector_all(".correction-entry")) == 2)
            page.click('[data-action="modal-close"]')
            page.click('[data-action="nav"][data-view="customers"]')
            check("customer record updated with corrected phone", "024 999 8888" in page.inner_text("#view"))

            # --- 3. Cancel discards changes ---
            edit_document(page, "INV-26-0001")
            page.query_selector_all("#items-body tr")[0].query_selector("[data-field='qty']").fill("999")
            page.click('#document-form button[data-action="modal-close"]')
            open_document(page, "INV-26-0001")
            check("cancel keeps original quantity (300)", "300" in page.inner_text(".viewer-scroll .doc-page"))
            page.click('[data-action="modal-close"]')

            # --- 4. Save with no changes ---
            edit_document(page, "INV-26-0001")
            save_changes(page)
            page.wait_for_selector("text=No changes to save", timeout=5000)
            check("no-change save reports no changes", True)
            open_document(page, "INV-26-0001")
            check("history still 2 entries after no-change save", len(page.query_selector_all(".correction-entry")) == 2)
            page.click('[data-action="modal-close"]')

            # --- 5. Total corrected below amount already paid ---
            edit_document(page, "INV-26-0001")
            page.query_selector_all("#items-body tr")[0].query_selector("[data-field='unitPrice']").fill("13.00")
            page.wait_for_selector("#issued-warning:not([hidden])", timeout=5000)
            check("editor warns when new total is below amount paid", "already recorded" in page.inner_text("#issued-warning"))
            save_changes(page)
            page.wait_for_selector("text=Changes saved on INV-26-0001.", timeout=5000)
            open_document(page, "INV-26-0001")
            check("viewer flags payments exceeding total", "Payments of GH₵ 5,240.00 exceed" in page.inner_text(".modal"))
            check("balance clamped to 0.00 when overpaid", "0.00" in page.inner_text(".viewer-scroll .doc-page"))
            page.click('[data-action="modal-close"]')
            goto_payments(page)
            check("payment record still preserved after overpayment correction", "5,240.00" in page.inner_text("#view"))
            # Restore the original price
            edit_document(page, "INV-26-0001")
            page.query_selector_all("#items-body tr")[0].query_selector("[data-field='unitPrice']").fill("18.50")
            save_changes(page)
            page.wait_for_selector("text=Changes saved on INV-26-0001.", timeout=5000)

            # --- 6. PDF regeneration after correction ---
            open_document(page, "INV-26-0001")
            with page.expect_download(timeout=20000) as dl:
                page.click('[data-action="download-pdf"]')
            d = dl.value
            check("PDF regenerated with corrected number", d.suggested_filename == "INV-26-0001.pdf")
            pdf_path = SHOT_DIR / d.suggested_filename
            d.save_as(str(pdf_path))
            check("regenerated PDF is not blank", pdf_path.stat().st_size > 10_000, f"{pdf_path.stat().st_size} bytes")
            page.click('[data-action="modal-close"]')

            # --- 7. Quotation correction ---
            create_document(page, "quotation", [("Brand design", 1, 1500)])
            page.wait_for_selector("text=QTN-26-0001", timeout=5000)
            edit_document(page, "QTN-26-0001")
            page.query_selector_all("#items-body tr")[0].query_selector("[data-field='qty']").fill("2")
            save_changes(page)
            page.wait_for_selector("text=Changes saved on QTN-26-0001.", timeout=5000)
            open_document(page, "QTN-26-0001")
            check("quotation total recalculated to 3,000.00", "3,000.00" in page.inner_text(".viewer-scroll .doc-page"))
            page.click('[data-action="modal-close"]')

            # --- 8. Pro-forma correction ---
            create_document(page, "proforma", [("Printing run", 2, 1000)])
            page.wait_for_selector("text=PFI-26-0001", timeout=5000)
            edit_document(page, "PFI-26-0001")
            page.query_selector_all("#items-body tr")[0].query_selector("[data-field='desc']").fill("Printing run (corrected)")
            save_changes(page)
            page.wait_for_selector("text=Changes saved on PFI-26-0001.", timeout=5000)
            open_document(page, "PFI-26-0001")
            check("pro-forma description corrected", "Printing run (corrected)" in page.inner_text(".viewer-scroll .doc-page"))
            page.click('[data-action="modal-close"]')

            # --- 9. Receipts stay locked ---
            create_document(page, "invoice", [("Small job", 1, 500)])
            page.wait_for_selector("text=INV-26-0002", timeout=5000)
            goto_payments(page)
            page.click('[data-action="record-payment"]')
            page.wait_for_selector("#payment-form")
            page.evaluate("""(num) => { const sel = document.querySelector('#payment-form [name="documentId"]');
                const opt = [...sel.options].find(o => o.text.startsWith(num)); if (opt) sel.value = opt.value;
                sel.dispatchEvent(new Event('change', { bubbles: true })); }""", "INV-26-0002")
            page.fill('#payment-form [name="amount"]', "500.00")
            page.click('#payment-form button[type="submit"]')
            page.wait_for_selector("text=RCP-26-0001", timeout=5000)
            open_document(page, "RCP-26-0001")
            check("issued receipt has no Edit button", page.query_selector('[data-action="edit-document"]') is None)
            page.click('[data-action="modal-close"]')

            check("no uncaught page errors", not errors, "; ".join(errors[:3]))
            browser.close()
    finally:
        server.terminate()

    print("\nRESULT:", "ALL PASS" if not FAILURES else f"{len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1 if FAILURES else 0)


if __name__ == "__main__":
    main()
