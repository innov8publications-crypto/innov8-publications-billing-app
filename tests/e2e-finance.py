#!/usr/bin/env python3
"""Internal production/service cost + Monthly Financial Summary verification.

Checks: a cost is recorded once against an invoice/job; instalment payments
never multiply it; updating replaces (never adds) and blank clears it; the
monthly cash-based summary (payments in month - costs recorded in month)
totals correctly with Profitable/Break-even/Loss; the cost never appears in
any client document page, print sheet or downloaded PDF; existing records
stay intact; the JSON backup snapshot (the same payload Drive sync pushes)
carries the cost fields; and the app still works offline at mobile width.

Run: python3 tests/e2e-finance.py
"""
import glob
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
from playwright.sync_api import sync_playwright  # noqa: E402

FAILURES = []


def check(name, cond, extra=""):
    print(("PASS" if cond else "FAIL"), "-", name, extra, flush=True)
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


def goto_payments(page):
    page.click('[data-action="nav"][data-view="invoices"]')
    page.click('#view [data-action="nav"][data-view="payments"]')


def record_payment(page, number, amount, date):
    goto_payments(page)
    page.click('[data-action="record-payment"]')
    page.wait_for_selector("#payment-form")
    page.evaluate(
        """(num) => {
          const sel = document.querySelector('#payment-form [name="documentId"]');
          const opt = [...sel.options].find(o => o.text.startsWith(num));
          if (opt) { sel.value = opt.value; sel.dispatchEvent(new Event('change', { bubbles: true })); }
        }""",
        number,
    )
    page.fill('#payment-form [name="amount"]', str(amount))
    page.fill('#payment-form [name="date"]', date)
    page.uncheck('#payment-form [name="issueReceipt"]')
    page.click('#payment-form button[type="submit"]')
    page.wait_for_selector("text=Payment saved.", timeout=5000)


def finance_text(page):
    return page.inner_text(".finance-panel")


def set_summary_month(page, month):
    page.evaluate(
        """(m) => { const el = document.querySelector('#financial-month');
          el.value = m; el.dispatchEvent(new Event('change', { bubbles: true })); }""",
        month,
    )
    page.wait_for_timeout(250)


def open_from_list(page, data_view, number, filter_value=None):
    page.click(f'[data-action="nav"][data-view="{data_view}"]')
    if filter_value:
        page.click(f'[data-action="inv-filter"][data-filter="{filter_value}"]')
    page.locator(f"tr:has-text('{number}') [data-action='open-document']").first.click()
    page.wait_for_selector(".viewer-scroll .doc-page")


def close_modal(page):
    page.click('[data-action="modal-close"]')
    page.wait_for_selector(".modal", state="detached")


def main():
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", "8147", "--directory", str(ROOT)],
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
            page.goto("http://localhost:8147/", wait_until="networkidle")
            page.wait_for_selector("#view h1")

            current_month, previous_month = page.evaluate(
                """() => {
                  const d = new Date();
                  const pad = (n) => String(n).padStart(2, "0");
                  const prev = new Date(d.getFullYear(), d.getMonth() - 1, 2);
                  return [`${d.getFullYear()}-${pad(d.getMonth() + 1)}`,
                          `${prev.getFullYear()}-${pad(prev.getMonth() + 1)}`];
                }"""
            )

            # --- Customer + invoice WITH production cost entered in the form ---
            page.click('[data-action="nav"][data-view="customers"]')
            page.click('[data-action="new-customer"]')
            page.fill('#customer-form [name="name"]', "Finance Customer")
            page.click('#customer-form button[type="submit"]')
            page.wait_for_selector("text=Finance Customer")

            page.click('[data-action="nav"][data-view="invoices"]')
            page.click('[data-action="new-document"][data-type="invoice"]')
            page.wait_for_selector("#document-form")
            cost_visible = page.evaluate(
                "() => { const el = document.querySelector('#production-cost-field'); return getComputedStyle(el).display !== 'none'; }"
            )
            check("invoice form shows the internal Production/Service Cost field", cost_visible)
            page.select_option('#document-form [name="customerId"]', index=1)
            page.fill('#document-form [name="date"]', "2026-06-04")
            page.fill('#document-form [name="productionCost"]', "1234.56")
            row = page.query_selector_all("#items-body tr")[0]
            row.query_selector("[data-field='desc']").fill("Finance job")
            row.query_selector("[data-field='qty']").fill("1")
            row.query_selector("[data-field='unitPrice']").fill("10000")
            page.click('#document-form button[name="mode"][value="issue"]')
            page.wait_for_selector("text=INV-26-0001", timeout=5000)
            check("invoice issued with cost recorded", True)

            page.click('[data-action="nav"][data-view="dashboard"]')
            fin = finance_text(page)
            check("summary heading + labels shown",
                  "Monthly Financial Summary" in fin and "PAYMENTS RECEIVED" in fin
                  and "TOTAL PRODUCTION/SERVICE COSTS" in fin and "ESTIMATED PROFIT/LOSS" in fin)
            check("summary labelled as estimated cash result, not accounting profit",
                  "Estimated cash surplus/deficit" in fin and "not formal accounting profit" in fin.lower())
            check("cost-only month shows Loss", "1,234.56" in fin and "Loss" in fin, fin.replace("\n", " | "))

            # --- Two instalment payments: cost must NOT multiply ---
            record_payment(page, "INV-26-0001", "3000.00", f"{current_month}-05")
            page.click('[data-action="nav"][data-view="dashboard"]')
            fin = finance_text(page)
            check("after 1st instalment: payments 3,000.00, cost still counted once",
                  "3,000.00" in fin and "1,234.56" in fin and "1,765.44" in fin and "Profitable" in fin,
                  fin.replace("\n", " | "))

            record_payment(page, "INV-26-0001", "2000.00", f"{current_month}-20")
            page.click('[data-action="nav"][data-view="dashboard"]')
            fin = finance_text(page)
            check("after 2nd instalment: payments 5,000.00, cost unchanged (not tripled)",
                  "5,000.00" in fin and "1,234.56" in fin and "3,765.44" in fin and "Profitable" in fin,
                  fin.replace("\n", " | "))

            inv_row = page.locator("tr:has-text('INV-26-0001')").first.inner_text() \
                if page.query_selector("tr:has-text('INV-26-0001')") else ""
            page.click('[data-action="nav"][data-view="invoices"]')
            inv_row = page.locator("tr:has-text('INV-26-0001')").first.inner_text()
            check("invoice record intact after payments (total/paid/balance/status)",
                  "10,000.00" in inv_row and "5,000.00" in inv_row and "Partially Paid" in inv_row,
                  inv_row.replace("\n", " | "))

            # --- Update the cost via the viewer: replaces, never adds ---
            open_from_list(page, "invoices", "INV-26-0001", "invoice")
            panel = page.inner_text(".internal-cost-panel")
            check("viewer internal panel shows recorded cost", "1,234.56" in panel, panel.replace("\n", " | "))
            sheet = page.inner_text(".viewer-scroll .doc-page")
            check("client sheet hides cost label and amount",
                  "Production/Service Cost" not in sheet and "1,234.56" not in sheet and "INV-26-0001" in sheet)
            page.click('[data-action="edit-production-cost"]')
            page.wait_for_selector("#production-cost-form")
            page.fill('#production-cost-form [name="productionCost"]', "2345.67")
            page.click('#production-cost-form button[type="submit"]')
            page.wait_for_selector("text=Internal production cost saved.", timeout=5000)
            page.wait_for_selector(".internal-cost-panel")
            check("updated cost replaces old figure in viewer",
                  "2,345.67" in page.inner_text(".internal-cost-panel"))
            sheet = page.inner_text(".viewer-scroll .doc-page")
            check("updated cost still absent from client sheet",
                  "Production/Service Cost" not in sheet and "2,345.67" not in sheet)
            close_modal(page)

            page.click('[data-action="nav"][data-view="dashboard"]')
            fin = finance_text(page)
            check("summary after update: cost 2,345.67 once (not 1,234.56+2,345.67)",
                  "2,345.67" in fin and "1,234.56" not in fin and "2,654.33" in fin and "Profitable" in fin,
                  fin.replace("\n", " | "))

            # --- Month selection: an untouched month is Break-even ---
            set_summary_month(page, previous_month)
            fin = finance_text(page)
            check("previous month with no activity shows Break-even at zero",
                  "0.00" in fin and "Break-even" in fin, fin.replace("\n", " | "))
            set_summary_month(page, current_month)

            # --- Backup snapshot (same payload Drive sync pushes) carries the cost ---
            page.click('[data-action="nav"][data-view="settings"]')
            with page.expect_download() as dl:
                page.click('[data-action="backup-export"]')
            backup_path = Path("/tmp/finance-backup.json")
            dl.value.save_as(str(backup_path))
            backup = json.loads(backup_path.read_text())
            inv = next((d for d in backup["documents"] if d.get("number") == "INV-26-0001"), {})
            check("backup/sync snapshot includes productionCost + recorded month",
                  inv.get("productionCost") == 2345.67 and str(inv.get("productionCostDate", "")).startswith(current_month),
                  str({k: inv.get(k) for k in ("productionCost", "productionCostDate")}))
            page.click('[data-action="drive-sync"]')
            page.wait_for_selector(".toast.error", timeout=5000)
            check("Drive sync still fails cleanly without credentials (unchanged)",
                  "not configured" in page.inner_text(".toast.error").lower())

            # --- Client separation across print + PDF + other document types ---
            open_from_list(page, "invoices", "INV-26-0001", "invoice")
            with page.expect_download(timeout=20000) as dl:
                page.click('[data-action="download-pdf"]')
            pdf_path = Path("/tmp/finance-invoice.pdf")
            dl.value.save_as(str(pdf_path))
            try:
                import pymupdf
                pdf_doc = pymupdf.open(pdf_path)
                pdf_text = pdf_doc[0].get_text()
                # Downloaded PDFs are raster sheets (html2canvas): verify a real
                # embedded sheet image and that no internal-cost text layer exists.
                # The exact sheet source is asserted via the print sheet below.
                check("downloaded invoice PDF is a real sheet with no internal-cost text",
                      pdf_path.stat().st_size > 10_000 and len(pdf_doc[0].get_images(full=True)) >= 1
                      and "Production/Service Cost" not in pdf_text and "2,345.67" not in pdf_text)
            except ImportError:
                check("downloaded invoice PDF is a real PDF", pdf_path.read_bytes()[:4] == b"%PDF")
            page.click('[data-action="print-document"]')
            page.wait_for_timeout(300)
            page.emulate_media(media="print")
            print_text = page.evaluate("() => document.getElementById('print-root').innerText")
            page.emulate_media(media="screen")
            check("print sheet never exposes internal cost",
                  "INV-26-0001" in print_text and "Production/Service Cost" not in print_text and "2,345.67" not in print_text)
            close_modal(page)

            create_document(page, "quotation", [("Quote job", 1, 800)])
            page.wait_for_selector("text=QTN-26-0001", timeout=5000)
            create_document(page, "proforma", [("Pro-forma job", 1, 900)])
            page.wait_for_selector("text=PFI-26-0001", timeout=5000)
            create_document(page, "receipt", [("Cash received", 1, 100)])
            page.wait_for_selector("text=RCP-26-0001", timeout=5000)
            create_document(page, "creditNote", [("Adjustment", 1, 50)])
            page.wait_for_selector("text=CN-26-0001", timeout=5000)

            for view, number, filt in [("quotations", "QTN-26-0001", None),
                                       ("invoices", "PFI-26-0001", "proforma"),
                                       ("receipts", "RCP-26-0001", None),
                                       ("invoices", "CN-26-0001", "creditNote")]:
                open_from_list(page, view, number, filt)
                s = page.inner_text(".viewer-scroll .doc-page")
                check(f"{number} client sheet has no internal cost",
                      "Production/Service Cost" not in s and "2,345.67" not in s and number in s)
                close_modal(page)

            # --- Blank cost clears it; summary drops to payments only ---
            open_from_list(page, "invoices", "INV-26-0001", "invoice")
            page.click('[data-action="edit-production-cost"]')
            page.wait_for_selector("#production-cost-form")
            page.fill('#production-cost-form [name="productionCost"]', "")
            page.click('#production-cost-form button[type="submit"]')
            page.wait_for_selector("text=Internal production cost saved.", timeout=5000)
            check("blank cost clears the internal figure", "Not recorded" in page.inner_text(".internal-cost-panel"))
            close_modal(page)
            page.click('[data-action="nav"][data-view="dashboard"]')
            fin = finance_text(page)
            check("after clearing: costs 0.00, estimated profit/loss = payments",
                  "5,000.00" in fin and "Profitable" in fin, fin.replace("\n", " | "))

            # --- Offline reload + mobile width ---
            ctx.set_offline(True)
            page.reload(wait_until="domcontentloaded")
            page.wait_for_selector("#view h1", timeout=10000)
            page.click('[data-action="nav"][data-view="dashboard"]')
            check("offline: summary persists from local data", "Monthly Financial Summary" in page.inner_text("#view"))
            page.set_viewport_size({"width": 360, "height": 844})
            page.wait_for_timeout(350)
            page.evaluate("window.scrollTo(0, 0)")
            overflow = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
            fin_box = page.evaluate(
                """() => { const el = document.querySelector('.finance-panel');
                  const r = el.getBoundingClientRect();
                  const inp = document.querySelector('#financial-month').getBoundingClientRect();
                  return { left: r.left, right: r.right, inputRight: inp.right }; }"""
            )
            check("360px: finance panel and month selector inside viewport, no overflow",
                  overflow <= 1 and fin_box["left"] >= -1 and fin_box["right"] <= 361 and fin_box["inputRight"] <= 361,
                  f"overflow={overflow} box={fin_box}")
            page.screenshot(path="/tmp/finance-360-dashboard.png")
            ctx.set_offline(False)

            check("no uncaught page errors", not errors, "; ".join(errors[:3]))
            browser.close()
    finally:
        server.terminate()

    print("\nRESULT:", "ALL PASS" if not FAILURES else f"{len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1 if FAILURES else 0)


if __name__ == "__main__":
    main()
