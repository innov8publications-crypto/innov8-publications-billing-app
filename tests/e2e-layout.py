#!/usr/bin/env python3
"""Layout-alignment verification for the document table (single-table fix).

Creates invoices with 1, 6 and 12 items, opens each in the viewer and
measures the rendered geometry of the header row, first/last item rows and
the totals rows. Asserts:
  * all four column edges are identical across header and every item row;
  * totals rows start exactly at the Unit Cost column's left edge and end
    exactly at the table's right edge;
  * column edges do not drift with item count;
  * the same alignment holds in print media (#print-root);
  * PDF download still produces a valid PDF for a multi-item invoice.

Run: python3 tests/e2e-layout.py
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


def approx(a, b, tol=1.0):
    return abs(a - b) <= tol


MEASURE_JS = r"""() => {
  const page = document.querySelector('.doc-page');
  const table = page.querySelector('.doc-table');
  const rect = (el) => { const r = el.getBoundingClientRect(); return { x: r.left, right: r.right, w: r.width }; };
  const head = [...table.querySelectorAll('.items-head th')].map(rect);
  const itemRows = [...table.querySelectorAll('tbody tr')].filter((r) => r.querySelector('td.qty'));
  const firstItem = itemRows.length ? [...itemRows[0].children].map(rect) : [];
  const lastItem = itemRows.length ? [...itemRows[itemRows.length - 1].children].map(rect) : [];
  const totals = [...table.querySelectorAll('.totals-row')].map(rect);
  const noCell = table.querySelector('.meta-field'); // first meta-field = No.
  return {
    page: rect(page),
    table: rect(table),
    head, firstItem, lastItem, totals,
    noCell: noCell ? rect(noCell) : null,
    nItems: itemRows.length,
  };
}"""


def assert_geometry(label, m):
    check(f"{label}: header has 4 columns", len(m["head"]) == 4)
    if len(m["head"]) != 4 or not m["firstItem"] or not m["lastItem"] or not m["totals"]:
        return
    for col in range(4):
        check(f"{label}: col {col} header==first item row",
              approx(m["head"][col]["x"], m["firstItem"][col]["x"]) and approx(m["head"][col]["right"], m["firstItem"][col]["right"]))
        check(f"{label}: col {col} header==last item row",
              approx(m["head"][col]["x"], m["lastItem"][col]["x"]) and approx(m["head"][col]["right"], m["lastItem"][col]["right"]))
    for i, t in enumerate(m["totals"]):
        check(f"{label}: totals row {i} starts at Unit Cost left edge",
              approx(t["x"], m["head"][2]["x"]), f"{t['x']} vs {m['head'][2]['x']}")
        check(f"{label}: totals row {i} ends at table right edge",
              approx(t["right"], m["table"]["right"]), f"{t['right']} vs {m['table']['right']}")
    if m["noCell"]:
        check(f"{label}: No. cell spans Unit+Total columns",
              approx(m["noCell"]["x"], m["head"][2]["x"]) and approx(m["noCell"]["right"], m["table"]["right"]))
    check(f"{label}: table spans the page content width",
          approx(m["table"]["x"], m["page"]["x"] + 36) and approx(m["table"]["right"], m["page"]["right"] - 36))


def create_invoice(page, items, expected_number):
    page.click('[data-action="nav"][data-view="invoices"]')
    page.click('[data-action="new-document"][data-type="invoice"]')
    page.wait_for_selector("#document-form")
    page.select_option('#document-form [name="customerId"]', label="Layout Customer")
    page.fill('#document-form [name="date"]', "2026-06-04")
    rows = page.query_selector_all("#items-body tr")
    for i, (desc, qty, price) in enumerate(items):
        while len(rows) <= i:
            page.click('[data-action="add-item-row"]')
            rows = page.query_selector_all("#items-body tr")
        rows[i].query_selector("[data-field='desc']").fill(desc)
        rows[i].query_selector("[data-field='qty']").fill(str(qty))
        rows[i].query_selector("[data-field='unitPrice']").fill(str(price))
    page.click('#document-form button[name="mode"][value="issue"]')
    page.wait_for_selector(f"text={expected_number}", timeout=5000)


def main():
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", "8131", "--directory", str(ROOT)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(1.2)
    try:
        with sync_playwright() as p:
            exe = glob.glob("/opt/playwright/browsers/chromium-*/chrome-linux64/chrome")
            browser = p.chromium.launch(executable_path=exe[0] if exe else None, headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 1000})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto("http://localhost:8131/", wait_until="networkidle")
            page.wait_for_selector("#view h1")
            page.click('[data-action="nav"][data-view="customers"]')
            page.click('[data-action="new-customer"]')
            page.fill('#customer-form [name="name"]', "Layout Customer")
            page.click('#customer-form button[type="submit"]')
            page.wait_for_selector("text=Layout Customer")

            geometries = {}
            # 1 item
            create_invoice(page, [("Single item with a fairly long description that should wrap nicely", 1, 500)], "INV-26-0001")
            page.locator("tr:has-text('INV-26-0001') [data-action='open-document']").first.click()
            page.wait_for_selector(".viewer-scroll .doc-page")
            geometries[1] = page.evaluate(MEASURE_JS)
            assert_geometry("1-item invoice (viewer)", geometries[1])
            page.screenshot(path=SHOT_DIR / "layout-1-item.png")
            page.click('[data-action="modal-close"]')

            # 6 items, mixed widths and a discount
            create_invoice(page, [
                ("Material cost and printing of SACO folders", 300, 18.50),
                ("Service Charge", 1, 1000),
                ("A very long description of a bespoke branded folder design service", 12, 275.75),
                ("x", 1, 0.99),
                ("Delivery and installation across Accra and Tema", 3, 150),
                ("Design retainer (monthly)", 1, 1200.00),
            ], "INV-26-0002")
            page.locator("tr:has-text('INV-26-0002') [data-action='open-document']").first.click()
            page.wait_for_selector(".viewer-scroll .doc-page")
            geometries[6] = page.evaluate(MEASURE_JS)
            assert_geometry("6-item invoice (viewer)", geometries[6])
            check("6-item invoice shows 6 item rows", geometries[6]["nItems"] == 6, str(geometries[6]["nItems"]))
            # Print-media geometry for the 6-item invoice
            page.click('[data-action="print-document"]')
            page.wait_for_timeout(300)
            page.emulate_media(media="print")
            print_geo = page.evaluate(
                "() => { document.querySelector('#print-root .doc-page') && document.querySelector('#print-root').classList.add('probe'); "
                "const old = document.querySelector('.viewer-scroll .doc-page'); return null; }"
            )
            # Measure inside #print-root directly (the JS above targets .doc-page
            # generically; scope it here instead):
            print_geo = page.evaluate(r"""() => {
              const page = document.querySelector('#print-root .doc-page');
              const table = page.querySelector('.doc-table');
              const rect = (el) => { const r = el.getBoundingClientRect(); return { x: r.left, right: r.right, w: r.width }; };
              const head = [...table.querySelectorAll('.items-head th')].map(rect);
              const itemRows = [...table.querySelectorAll('tbody tr')].filter((r) => r.querySelector('td.qty'));
              const lastItem = [...itemRows[itemRows.length - 1].children].map(rect);
              const totals = [...table.querySelectorAll('.totals-row')].map(rect);
              return { head, lastItem, totals, table: rect(table), nItems: itemRows.length };
            }""")
            for col in range(4):
                check(f"print media: col {col} header==last item row",
                      approx(print_geo["head"][col]["x"], print_geo["lastItem"][col]["x"]) and approx(print_geo["head"][col]["right"], print_geo["lastItem"][col]["right"]))
            for i, t in enumerate(print_geo["totals"]):
                check(f"print media: totals row {i} aligned to Unit+Total columns",
                      approx(t["x"], print_geo["head"][2]["x"]) and approx(t["right"], print_geo["table"]["right"]))
            page.emulate_media(media="screen")
            page.click('[data-action="modal-close"]')
            # PDF export for the 6-item invoice
            page.locator("tr:has-text('INV-26-0002') [data-action='open-document']").first.click()
            page.wait_for_selector(".viewer-scroll .doc-page")
            with page.expect_download(timeout=20000) as dl:
                page.click('[data-action="download-pdf"]')
            d = dl.value
            check("6-item PDF download named INV-26-0002.pdf", d.suggested_filename == "INV-26-0002.pdf")
            pdf_path = SHOT_DIR / d.suggested_filename
            d.save_as(str(pdf_path))
            check("6-item PDF is a real PDF", pdf_path.read_bytes()[:4] == b"%PDF", f"{pdf_path.stat().st_size} bytes")
            # Regression guard: the exported PDF must not be blank. A blank
            # capture was only ~3 KB with no embedded image.
            check("6-item PDF is not blank (>10 KB)", pdf_path.stat().st_size > 10_000, f"{pdf_path.stat().st_size} bytes")
            try:
                import pymupdf
                pdf_doc = pymupdf.open(pdf_path)
                check("6-item PDF embeds the rendered document image",
                      len(pdf_doc[0].get_images(full=True)) >= 1, f"{len(pdf_doc[0].get_images(full=True))} image(s)")
            except ImportError:
                print("SKIP - PDF image check (PyMuPDF unavailable)")
            page.click('[data-action="modal-close"]')

            # 12 items — column edges must not drift vs the 1-item invoice
            many = [(f"Item {i+1} description for layout testing", (i % 5) + 1, 10.50 * (i + 1)) for i in range(12)]
            create_invoice(page, many, "INV-26-0003")
            page.locator("tr:has-text('INV-26-0003') [data-action='open-document']").first.click()
            page.wait_for_selector(".viewer-scroll .doc-page")
            geometries[12] = page.evaluate(MEASURE_JS)
            assert_geometry("12-item invoice (viewer)", geometries[12])
            for col in range(4):
                check(f"col {col} edges identical for 1 vs 12 items",
                      approx(geometries[1]["head"][col]["x"], geometries[12]["head"][col]["x"]) and approx(geometries[1]["head"][col]["right"], geometries[12]["head"][col]["right"]))
            page.screenshot(path=SHOT_DIR / "layout-12-item.png")
            page.click('[data-action="modal-close"]')

            check("no uncaught page errors", not errors, "; ".join(errors[:3]))
            browser.close()
    finally:
        server.terminate()

    print("\nRESULT:", "ALL PASS" if not FAILURES else f"{len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1 if FAILURES else 0)


if __name__ == "__main__":
    main()
