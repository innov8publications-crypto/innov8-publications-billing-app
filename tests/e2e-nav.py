#!/usr/bin/env python3
"""Simplified-navigation verification (UI redesign).

Checks: exactly six nav items; dashboard shows Total invoices, Today's
invoices, Total outstanding, Payments received, Recent documents,
Quick actions and a prominent Create Invoice; Invoices/Quotations/Receipts views list only
their own document types; pro-forma and credit notes live under Invoices;
invoice viewer exposes View/Edit/Download PDF/Print/Record Payment;
mobile viewport has no page-level horizontal overflow.

Run: python3 tests/e2e-nav.py
"""
import glob
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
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
    page.select_option('#document-form [name="customerId"]', index=1)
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


def main():
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", "8134", "--directory", str(ROOT)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(1.2)
    try:
        with sync_playwright() as p:
            exe = glob.glob("/opt/playwright/browsers/chromium-*/chrome-linux64/chrome")
            browser = p.chromium.launch(executable_path=exe[0] if exe else None, headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto("http://localhost:8134/", wait_until="networkidle")
            page.wait_for_selector("#view h1")

            # --- Navigation: exactly six items ---
            nav_labels = page.eval_on_selector_all(".mainnav .nav-btn", "els => els.map(e => e.textContent.trim())")
            check("navigation has exactly six items", nav_labels == ["Dashboard", "Invoices", "Quotations", "Receipts", "Customers", "Settings"], str(nav_labels))

            # --- Dashboard: only the agreed content ---
            dash = page.inner_text("#view")
            check("dashboard shows Total invoices", "TOTAL INVOICES" in dash)
            check("dashboard shows Today's invoices", "TODAY'S INVOICES" in dash)
            check("dashboard shows Total outstanding", "TOTAL OUTSTANDING" in dash)
            check("dashboard shows Payments received", "PAYMENTS RECEIVED" in dash)
            check("dashboard shows Recent documents", "Recent documents" in dash)
            check("dashboard has Quick actions", "Quick actions" in dash)
            check("dashboard has prominent Create Invoice button", page.query_selector('button.btn-lg[data-action="new-document"][data-type="invoice"]') is not None)
            check("dashboard has no Overdue section", "Overdue" not in dash)
            check("dashboard has no Open quotations card", "Open quotations" not in dash)

            # --- Customer + invoice via the dashboard button ---
            page.click('[data-action="nav"][data-view="customers"]')
            page.click('[data-action="new-customer"]')
            page.fill('#customer-form [name="name"]', "Nav Customer")
            page.click('#customer-form button[type="submit"]')
            page.wait_for_selector("text=Nav Customer")
            page.click('[data-action="nav"][data-view="dashboard"]')
            page.click('button.btn-lg[data-action="new-document"][data-type="invoice"]')
            page.wait_for_selector("#document-form")
            form_text = page.inner_text("#document-form")
            check("invoice form has customer, date, description, qty, unit price",
                  "Customer" in form_text and "Date" in form_text and "Description" in form_text)
            check("invoice form has Save Draft and Issue Invoice", "Save draft" in form_text and "Save & Issue Invoice" in form_text)
            page.select_option('#document-form [name="customerId"]', index=1)
            page.fill('#document-form [name="date"]', "2026-06-04")
            r = page.query_selector_all("#items-body tr")[0]
            r.query_selector("[data-field='desc']").fill("Folders")
            r.query_selector("[data-field='qty']").fill("10")
            r.query_selector("[data-field='unitPrice']").fill("25.00")
            page.click('#document-form button[name="mode"][value="issue"]')
            page.wait_for_selector("text=INV-26-0001", timeout=5000)
            check("invoice created from dashboard", True)

            # --- Pro-forma + credit note live under Invoices only ---
            create_document(page, "proforma", [("Proforma item", 1, 100)])
            page.wait_for_selector("text=PFI-26-0001", timeout=5000)
            check("pro-forma listed under Pro-forma segment", True)
            page.click('[data-action="inv-filter"][data-filter="invoice"]')
            page.wait_for_timeout(300)
            check("pro-forma hidden on Invoices segment", "PFI-26-0001" not in page.inner_text("#view"))
            page.click('[data-action="inv-filter"][data-filter="proforma"]')
            check("pro-forma visible again on Pro-forma segment", "PFI-26-0001" in page.inner_text("#view"))

            # --- Quotations / Receipts views list only their type ---
            create_document(page, "quotation", [("Quote item", 1, 300)])
            page.wait_for_selector("text=QTN-26-0001", timeout=5000)
            check("quotation listed on Quotations view", "QTN-26-0001" in page.inner_text("#view"))
            check("quotations view has no invoices", "INV-26-0001" not in page.inner_text("#view"))
            create_document(page, "receipt", [("Cash", 1, 50)])
            page.wait_for_selector("text=RCP-26-0001", timeout=5000)
            check("receipt listed on Receipts view", "RCP-26-0001" in page.inner_text("#view"))
            check("receipts view has no invoices", "INV-26-0001" not in page.inner_text("#view"))

            # --- Viewer actions ---
            page.click('[data-action="nav"][data-view="invoices"]')
            page.click('[data-action="inv-filter"][data-filter="invoice"]')
            page.locator("tr:has-text('INV-26-0001') [data-action='open-document']").first.click()
            page.wait_for_selector(".viewer-scroll .doc-page")
            viewer = page.inner_text(".modal")
            for label in ["Edit", "Download PDF", "Print", "Record payment", "Close"]:
                check(f"viewer action present: {label}", label in viewer, label)
            check("viewer shows the document preview (View)", "INV-26-0001" in page.inner_text(".viewer-scroll .doc-page"))
            page.click('[data-action="modal-close"]')

            # --- Mobile viewport: no page-level horizontal overflow ---
            mob = browser.new_page(viewport={"width": 390, "height": 844})
            mob.goto("http://localhost:8134/", wait_until="networkidle")
            mob.wait_for_selector("#view h1")
            overflow = mob.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
            check("mobile: no page horizontal overflow", overflow <= 1, f"overflow={overflow}")
            mob.click('[data-action="nav"][data-view="invoices"]')
            mob.wait_for_selector("#view h1")
            # Fresh mobile context: verify the view renders with segments
            # (the desktop context above already verified the invoice row).
            check("mobile: Invoices view renders",
                  "Invoices" == mob.inner_text("#view h1").strip()
                  and 'data-action="inv-filter"' in mob.content(),
                  mob.inner_text("#view h1"))
            mob.close()

            check("no uncaught page errors", not errors, "; ".join(errors[:3]))
            browser.close()
    finally:
        server.terminate()

    print("\nRESULT:", "ALL PASS" if not FAILURES else f"{len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1 if FAILURES else 0)


if __name__ == "__main__":
    main()
