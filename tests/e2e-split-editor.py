"""INNOV8 BILLING v1.0.13 flow test: desktop split-screen document editors.

For invoice, quotation and receipt editors at desktop widths (>720px):
- .modal.doc-split is present and visible, with controls left / preview right
- the modal itself does not scroll (overflow hidden; single panel scroll areas)
- no horizontal overflow
- live preview updates on edit (customer/date/amount changes appear)
- zoom + page controls work, divider resizes panels
- fixed bottom toolbar has Cancel / Save / Issue actions visible
- save draft, issue, and PDF download still work from the split editor
For pro-forma/credit-note editors (out of scope): no split (single column).
On mobile (390px): no split, preview hidden, editor still functional.
"""
import glob
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 8651

from playwright.sync_api import sync_playwright  # noqa: E402

FAILURES = []


def check(name, cond, extra=""):
    status = "PASS" if cond else "FAIL"
    print(f"[{status}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def split_metrics(page):
    return page.evaluate("""() => {
      const modal = document.querySelector('.modal');
      const formPanel = document.querySelector('.doc-edit-fields');
      const previewPanel = document.querySelector('.doc-preview-panel');
      const footer = document.querySelector('.doc-split-footer');
      const r = (el) => el ? el.getBoundingClientRect() : null;
      return {
        split: modal ? modal.classList.contains('doc-split') : false,
        modalOverflowY: modal ? getComputedStyle(modal).overflowY : null,
        modalScrollH: modal ? modal.scrollHeight : 0,
        modalClientH: modal ? modal.clientHeight : 0,
        editRect: r(formPanel), previewRect: r(previewPanel), footerRect: r(footer),
        previewVisible: previewPanel ? getComputedStyle(previewPanel).display !== 'none' : false,
        docScrollW: document.documentElement.scrollWidth,
        winW: window.innerWidth,
        bodyGridCols: document.querySelector('.doc-split-body')
          ? getComputedStyle(document.querySelector('.doc-split-body')).gridTemplateColumns : null,
        previewText: document.querySelector('[data-editor-preview-inner]')?.textContent || '',
        zoomText: document.querySelector('[data-preview-zoom]')?.textContent || '',
        pagesText: document.querySelector('[data-preview-pages]')?.textContent || '',
      };
    }""")


def main():
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(PORT), "--directory", str(ROOT)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(1.2)
    try:
        with sync_playwright() as p:
            exe = glob.glob("/opt/playwright/browsers/chromium-*/chrome-linux64/chrome") or \
                  glob.glob("/home/user/.cache/ms-playwright/chromium-*/chrome-linux64/chrome")
            browser = p.chromium.launch(executable_path=exe[0] if exe else None, headless=True)
            ctx = browser.new_context(accept_downloads=True, viewport={"width": 1366, "height": 768})
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(f"[{m.type}] {m.text}") if m.type == "error" else None)

            page.goto(f"http://127.0.0.1:{PORT}/", wait_until="networkidle")
            page.wait_for_selector("#view h1")
            page.wait_for_timeout(800)

            # --- Create a customer (same flow as e2e-share.py) ---
            page.click('[data-action="nav"][data-view="customers"]')
            page.wait_for_timeout(500)
            page.click('[data-action="new-customer"]')
            page.wait_for_selector("#customer-form")
            page.fill('#customer-form [name="name"]', "Split Test Customer")
            page.fill('#customer-form [name="phone"]', "0240001111")
            page.fill('#customer-form [name="email"]', "split@example.com")
            page.click('#customer-form button[type="submit"]')
            page.wait_for_selector("text=Split Test Customer", timeout=10000)
            page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")
            check("setup: customer created", True)

            VIEW_FOR = {"invoice": "invoices", "proforma": "invoices", "creditNote": "invoices",
                        "quotation": "quotations", "receipt": "receipts"}

            def open_new_doc(vtype, title):
                page.click(f'[data-action="nav"][data-view="{VIEW_FOR[vtype]}"]')
                page.wait_for_selector("#view h1")
                page.wait_for_timeout(400)
                page.click(f'[data-action="new-document"][data-type="{vtype}"]')
                page.wait_for_selector("#document-form", timeout=10000)
                check(f"{title}: editor open", True)
                check(f"{title}: editor header", page.locator(".modal h2", has_text=title).count() >= 1)

            def assert_split(title):
                m = split_metrics(page)
                check(f"{title}: split present", m["split"] and m["previewVisible"])
                check(f"{title}: modal does not overflow itself",
                      m["modalOverflowY"] == "hidden" and m["modalScrollH"] <= m["modalClientH"] + 2,
                      f"(scrollH={m['modalScrollH']} clientH={m['modalClientH']})")
                check(f"{title}: no horizontal overflow", m["docScrollW"] <= m["winW"] + 2,
                      f"({m['docScrollW']} vs {m['winW']})")
                e, pv, ft = m["editRect"], m["previewRect"], m["footerRect"]
                check(f"{title}: preview right of controls",
                      e is not None and pv is not None and pv["x"] > e["x"] + 100)
                check(f"{title}: footer below panels, visible",
                      ft is not None and ft["y"] > e["y"] and ft["height"] > 0)
                return m

            def close_editor():
                page.click('#document-form [data-action="modal-close"]')
                page.wait_for_timeout(600)
                page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")

            # ===== INVOICE =====
            open_new_doc("invoice", "New Invoice")
            m = assert_split("invoice")
            check("invoice: initial preview renders (has pages label)", "of" in m["pagesText"], f"({m['pagesText']})")
            page.select_option('#document-form [name="customerId"]', label="Split Test Customer")
            page.wait_for_timeout(700)
            m = split_metrics(page)
            check("invoice: preview updates on customer pick", "Split Test Customer" in m["previewText"],
                  repr(m["previewText"][:160]))
            page.fill("#items-body tr [data-field='desc']", "Split Editor Design Service")
            page.fill("#items-body tr [data-field='qty']", "2")
            page.fill("#items-body tr [data-field='unitPrice']", "750")
            page.wait_for_timeout(600)
            m = split_metrics(page)
            check("invoice: preview updates on item edit", "Split Editor Design Service" in m["previewText"])
            check("invoice: preview total updates", "1,500.00" in m["previewText"],
                  repr(m["previewText"][-200:]))
            page.click('[data-preview-act="in"]')
            page.wait_for_timeout(400)
            m = split_metrics(page)
            check("invoice: zoom in works", "%" in m["zoomText"], f"({m['zoomText']})")
            page.click('[data-preview-act="fit"]')
            page.wait_for_timeout(300)
            # Divider drag resizes the panels
            box = page.locator("[data-split-divider]").bounding_box()
            before = split_metrics(page)["editRect"]["width"]
            page.mouse.move(box["x"] + box["width"] / 2, box["y"] + 60)
            page.mouse.down()
            page.mouse.move(box["x"] + 90, box["y"] + 60, steps=8)
            page.mouse.up()
            page.wait_for_timeout(400)
            after = split_metrics(page)["editRect"]["width"]
            check("invoice: divider resizes panels", abs(after - before) > 20, f"({before:.0f} -> {after:.0f})")
            page.screenshot(path="/tmp/split-invoice-1366.png")
            close_editor()

            # Save draft from the split editor
            open_new_doc("invoice", "New Invoice")
            page.select_option('#document-form [name="customerId"]', label="Split Test Customer")
            page.wait_for_timeout(400)
            page.fill("#items-body tr [data-field='desc']", "Draft Item 113")
            page.fill("#items-body tr [data-field='unitPrice']", "100")
            page.click('#document-form button[name="mode"][value="draft"]')
            page.wait_for_selector(".pill.draft", timeout=10000)
            check("invoice: save draft from split editor", True)
            page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")

            # Issue from the split editor, then download the PDF from the viewer
            open_new_doc("invoice", "New Invoice")
            page.select_option('#document-form [name="customerId"]', label="Split Test Customer")
            page.wait_for_timeout(400)
            page.fill("#items-body tr [data-field='desc']", "Issued Split Item")
            page.fill("#items-body tr [data-field='qty']", "1")
            page.fill("#items-body tr [data-field='unitPrice']", "200")
            page.click('#document-form button[name="mode"][value="issue"]')
            page.wait_for_selector("text=INV-26-0001", timeout=10000)
            check("invoice: issued from split editor", True)
            page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")
            page.locator("tr:has-text('INV-26-0001') [data-action='open-document']").first.click()
            page.wait_for_selector(".viewer-scroll .doc-page")
            page.wait_for_timeout(400)
            with page.expect_download(timeout=30000) as dl_info:
                page.click('[data-action="download-pdf"]')
            saved = dl_info.value.path()
            with open(saved, "rb") as fh:
                magic = fh.read(5)
            check("invoice: PDF still downloads (%PDF-)", magic == b"%PDF-")
            page.click('[data-action="modal-close"]')
            page.wait_for_timeout(600)

            # ===== QUOTATION (1920x1080) =====
            page.set_viewport_size({"width": 1920, "height": 1080})
            page.wait_for_timeout(600)
            open_new_doc("quotation", "New Quotation")
            m = assert_split("quotation")
            page.select_option('#document-form [name="customerId"]', label="Split Test Customer")
            page.wait_for_timeout(600)
            page.fill("#items-body tr [data-field='desc']", "Quotation Split Item")
            page.fill("#items-body tr [data-field='unitPrice']", "320")
            page.wait_for_timeout(600)
            m = split_metrics(page)
            check("quotation: preview updates", "Quotation Split Item" in m["previewText"]
                  and "Split Test Customer" in m["previewText"], repr(m["previewText"][:160]))
            page.screenshot(path="/tmp/split-quotation-1920.png")
            page.click('#document-form button[name="mode"][value="draft"]')
            page.wait_for_selector(".pill.draft", timeout=10000)
            check("quotation: saved from split editor", True)
            page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")

            # ===== RECEIPT (1440x900) =====
            page.set_viewport_size({"width": 1440, "height": 900})
            page.wait_for_timeout(600)
            open_new_doc("receipt", "New Receipt")
            m = assert_split("receipt")
            page.select_option('#document-form [name="customerId"]', label="Split Test Customer")
            page.wait_for_timeout(600)
            page.fill("#items-body tr [data-field='desc']", "Receipt Split Payment")
            page.fill("#items-body tr [data-field='unitPrice']", "150")
            page.wait_for_timeout(600)
            m = split_metrics(page)
            check("receipt: preview updates", "Receipt Split Payment" in m["previewText"],
                  repr(m["previewText"][:160]))
            page.screenshot(path="/tmp/split-receipt-1440.png")
            page.click('#document-form button[name="mode"][value="draft"]')
            page.wait_for_selector(".pill.draft", timeout=10000)
            check("receipt: saved from split editor", True)
            page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")

            # ===== OUT OF SCOPE: pro-forma + credit note must NOT split =====
            page.set_viewport_size({"width": 1366, "height": 768})
            page.wait_for_timeout(500)
            for vtype, title in [("proforma", "New Pro-Forma"), ("creditNote", "New Credit Note")]:
                open_new_doc(vtype, title)
                m = split_metrics(page)
                check(f"{vtype}: no split (single column preserved)", not m["split"] and not m["previewVisible"])
                pv_display = page.evaluate(
                    "() => getComputedStyle(document.querySelector('.doc-preview-panel')).display")
                check(f"{vtype}: preview panel hidden", pv_display == "none")
                close_editor()

            # Type switching inside an invoice editor: pro-forma drops the split
            open_new_doc("invoice", "New Invoice")
            m = split_metrics(page)
            check("type-switch: invoice starts split", m["split"])
            page.select_option('#document-form [name="type"]', value="proforma")
            page.wait_for_timeout(700)
            m = split_metrics(page)
            check("type-switch: pro-forma removes split", not m["split"] and not m["previewVisible"])
            page.select_option('#document-form [name="type"]', value="invoice")
            page.wait_for_timeout(700)
            m = split_metrics(page)
            check("type-switch: back to invoice restores split", m["split"] and m["previewVisible"])
            close_editor()

            # ===== MOBILE: untouched =====
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(600)
            open_new_doc("invoice", "New Invoice")
            m = split_metrics(page)
            # The .doc-split class may be present but every split rule lives
            # inside @media (min-width: 721px), so on mobile the body must
            # compute to a plain block (no grid columns) and stay single-column.
            check("mobile: no split layout applied", m["bodyGridCols"] in (None, "none"),
                  f"(grid={m['bodyGridCols']})")
            check("mobile: preview hidden", not m["previewVisible"])
            check("mobile: no horizontal overflow", m["docScrollW"] <= m["winW"] + 2,
                  f"({m['docScrollW']} vs {m['winW']})")
            page.select_option('#document-form [name="customerId"]', label="Split Test Customer")
            page.wait_for_timeout(400)
            page.fill("#items-body tr [data-field='unitPrice']", "50")
            page.click('#document-form button[name="mode"][value="draft"]')
            page.wait_for_selector(".pill.draft", timeout=10000)
            check("mobile: invoice editor still saves", True)

            check("no page errors", len(errors) == 0, str(errors[:3]) if errors else "")
            browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except Exception:
            server.kill()

    print()
    if FAILURES:
        print(f"FAILURES ({len(FAILURES)}):")
        for f in FAILURES:
            print(" -", f)
        sys.exit(1)
    print("ALL PASS")


if __name__ == "__main__":
    main()
