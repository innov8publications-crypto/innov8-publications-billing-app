#!/usr/bin/env python3
"""Mobile responsiveness verification for INNOV8 BILLING.

Seeds one of every document type at desktop width, then checks at 360,
375, 390, 412 and 430px (plus a desktop pass) that:

  * the header (logo, title, sync pill) has no overlapping elements;
  * navigation fits without horizontal scrolling and does not overlap;
  * dashboard stat cards and quick actions fit and do not overlap;
  * document/customer/payment lists become stacked cards whose cells and
    action buttons stay inside the viewport (no sideways scrolling);
  * customer, document-item, payment and settings forms fit the width;
  * the document preview modal fits, its actions are neat, and the A4
    sheet is scaled (never reflowed) to the viewer width;
  * the desktop presentation is unchanged (tables stay tables).

Run: python3 tests/e2e-responsive.py
"""
import glob
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOT_DIR = Path("/tmp")
from playwright.sync_api import sync_playwright  # noqa: E402

FAILURES = []
WIDTHS = [360, 375, 390, 412, 430]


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


def h_overflow(page):
    return page.evaluate(
        "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
    )


def rects(page, selector):
    return page.evaluate(
        """(sel) => [...document.querySelectorAll(sel)].map((el) => {
          const r = el.getBoundingClientRect();
          return { left: r.left, right: r.right, top: r.top, bottom: r.bottom,
                   width: r.width, height: r.height };
        })""",
        selector,
    )


def overlaps(a, b):
    return a["left"] < b["right"] - 1 and b["left"] < a["right"] - 1 and a["top"] < b["bottom"] - 1 and b["top"] < a["bottom"] - 1


def no_overlaps(boxes):
    return all(not overlaps(boxes[i], boxes[j]) for i in range(len(boxes)) for j in range(i + 1, len(boxes)))


def all_inside_width(page, boxes):
    vw = page.evaluate("() => window.innerWidth")
    return all(b["left"] >= -1 and b["right"] <= vw + 1 for b in boxes)


def content_fits(page, selector):
    """True when no matched element's content exceeds its own box width."""
    return page.evaluate(
        """(sel) => [...document.querySelectorAll(sel)].every(
          (el) => el.scrollWidth <= el.clientWidth + 1)""",
        selector,
    )


def assert_list_cards(page, width, label):
    check(f"{width}px {label}: no page horizontal overflow", h_overflow(page) <= 1, f"overflow={h_overflow(page)}")
    rows = rects(page, "#view .table tbody tr")
    check(f"{width}px {label}: cards inside viewport", bool(rows) and all_inside_width(page, rows))
    check(f"{width}px {label}: cells not clipped", content_fits(page, "#view .table td"))
    buttons = rects(page, "#view .table td:last-child .btn")
    check(f"{width}px {label}: action buttons inside viewport", bool(buttons) and all_inside_width(page, buttons))
    display = page.evaluate("() => getComputedStyle(document.querySelector('#view .table tbody tr')).display")
    check(f"{width}px {label}: rows render as stacked cards", display == "block", display)


def open_preview(page, number):
    if number.startswith("QTN"):
        page.click('[data-action="nav"][data-view="quotations"]')
    elif number.startswith("RCP"):
        page.click('[data-action="nav"][data-view="receipts"]')
    elif number.startswith("PFI"):
        page.click('[data-action="nav"][data-view="invoices"]')
        page.click('[data-action="inv-filter"][data-filter="proforma"]')
    else:
        page.click('[data-action="nav"][data-view="invoices"]')
        page.click('[data-action="inv-filter"][data-filter="invoice"]')
    page.locator(f"tr:has-text('{number}') [data-action='open-document']").first.click()
    page.wait_for_selector(".viewer-scroll .doc-page")


def assert_preview(page, width, label):
    check(f"{width}px preview {label}: no page horizontal overflow", h_overflow(page) <= 1, f"overflow={h_overflow(page)}")
    modal = rects(page, ".modal")[0]
    check(f"{width}px preview {label}: modal fits viewport width", modal["left"] >= -1 and modal["right"] <= width + 1,
          f"{modal['left']:.0f}..{modal['right']:.0f}")
    actions = rects(page, ".viewer-head .actions .btn")
    check(f"{width}px preview {label}: actions inside viewport", bool(actions) and all_inside_width(page, actions))
    check(f"{width}px preview {label}: actions do not overlap", no_overlaps(actions))
    geo = page.evaluate(
        """() => {
          const pageEl = document.querySelector('.viewer-scroll .doc-page');
          const scroller = document.querySelector('.viewer-scroll');
          const table = pageEl.querySelector('.doc-table');
          const pr = pageEl.getBoundingClientRect();
          const tr = table.getBoundingClientRect();
          return {
            offsetWidth: pageEl.offsetWidth,
            scaledWidth: pr.width,
            scrollerClientWidth: scroller.clientWidth,
            scrollerScrollWidth: scroller.scrollWidth,
            tableInsidePage: tr.left >= pr.left - 1 && tr.right <= pr.right + 1,
          };
        }"""
    )
    check(f"{width}px preview {label}: sheet keeps natural 794px width (scaled, not reflowed)",
          geo["offsetWidth"] == 794, str(geo["offsetWidth"]))
    check(f"{width}px preview {label}: scaled sheet fits viewer width",
          geo["scaledWidth"] <= geo["scrollerClientWidth"] + 1
          and geo["scrollerScrollWidth"] <= geo["scrollerClientWidth"] + 1,
          f"scaled={geo['scaledWidth']:.0f} client={geo['scrollerClientWidth']} scroll={geo['scrollerScrollWidth']}")
    check(f"{width}px preview {label}: table stays inside the sheet", geo["tableInsidePage"])


def close_modal(page):
    page.click('[data-action="modal-close"]')
    page.wait_for_selector(".modal", state="detached")


def main():
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", "8146", "--directory", str(ROOT)],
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
            page.goto("http://localhost:8146/", wait_until="networkidle")
            page.wait_for_selector("#view h1")

            # --- Seed data at desktop width ---
            page.click('[data-action="nav"][data-view="customers"]')
            page.click('[data-action="new-customer"]')
            page.fill('#customer-form [name="name"]', "Ama Serwaa Responsive Customer Ltd")
            page.fill('#customer-form [name="attn"]', "Procurement Manager")
            page.fill('#customer-form [name="address"]', "14 Independence Avenue, North Kaneshie, Accra")
            page.fill('#customer-form [name="phone"]', "+233 20 123 4567")
            page.fill('#customer-form [name="email"]', "procurement@responsive-customer.example-ghana.com")
            page.click('#customer-form button[type="submit"]')
            page.wait_for_selector("text=Ama Serwaa Responsive Customer Ltd")

            create_document(page, "invoice", [
                ("Material cost and printing of bespoke branded folders for the national conference",
                 300, 18.50),
                ("Service Charge", 1, 1000),
            ])
            page.wait_for_selector("text=INV-26-0001", timeout=5000)
            create_document(page, "quotation", [("Brand design quotation", 1, 1500)])
            page.wait_for_selector("text=QTN-26-0001", timeout=5000)
            create_document(page, "proforma", [("Printing run", 2, 1000)])
            page.wait_for_selector("text=PFI-26-0001", timeout=5000)
            create_document(page, "receipt", [("Cash received for services rendered", 1, 250)])
            page.wait_for_selector("text=RCP-26-0001", timeout=5000)
            create_document(page, "creditNote", [("Goodwill adjustment", 1, 100)])
            page.wait_for_selector("text=CN-26-0001", timeout=5000)

            goto_payments(page)
            page.click('[data-action="record-payment"]')
            page.wait_for_selector("#payment-form")
            page.evaluate(
                """() => {
                  const sel = document.querySelector('#payment-form [name="documentId"]');
                  const opt = [...sel.options].find(o => o.text.startsWith('INV-26-0001'));
                  if (opt) { sel.value = opt.value; sel.dispatchEvent(new Event('change', { bubbles: true })); }
                }"""
            )
            page.fill('#payment-form [name="amount"]', "100.00")
            page.uncheck('#payment-form [name="issueReceipt"]')
            page.click('#payment-form button[type="submit"]')
            page.wait_for_selector("text=Payment saved.", timeout=5000)
            # Seeding produced several stacked toasts; clear them so the
            # responsive screenshots show the underlying layouts.
            page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")

            # --- Desktop regression: tables stay tables ---
            page.click('[data-action="nav"][data-view="invoices"]')
            page.wait_for_selector("#view .table tbody tr")
            disp = page.evaluate("() => getComputedStyle(document.querySelector('#view .table tbody tr')).display")
            check("desktop: invoice rows remain table rows", disp == "table-row", disp)

            # --- Mobile widths ---
            for width in WIDTHS:
                page.set_viewport_size({"width": width, "height": 844})
                page.wait_for_timeout(250)
                page.click('[data-action="nav"][data-view="dashboard"]')
                page.wait_for_selector("#view h1")
                page.wait_for_timeout(300)  # let nav transitions settle
                page.evaluate("window.scrollTo(0, 0)")

                check(f"{width}px dashboard: no page horizontal overflow", h_overflow(page) <= 1, f"overflow={h_overflow(page)}")
                brand = rects(page, ".brand")[0]
                pill = rects(page, "#sync-pill")[0]
                check(f"{width}px header: brand and sync pill inside viewport",
                      brand["left"] >= -1 and pill["right"] <= width + 1,
                      f"brand {brand['left']:.0f}..{brand['right']:.0f} pill ..{pill['right']:.0f}")
                check(f"{width}px header: logo/title and sync pill do not overlap", not overlaps(brand, pill))
                nav = rects(page, ".mainnav .nav-btn")
                check(f"{width}px nav: all six buttons inside viewport", len(nav) == 6 and all_inside_width(page, nav))
                check(f"{width}px nav: buttons do not overlap", no_overlaps(nav))
                stats = rects(page, ".stat")
                check(f"{width}px dashboard: stat cards inside viewport", len(stats) == 4 and all_inside_width(page, stats))
                check(f"{width}px dashboard: stat cards do not overlap", no_overlaps(stats))
                check(f"{width}px dashboard: stat content not clipped", content_fits(page, ".stat"))
                quick = rects(page, ".quick-action")
                check(f"{width}px dashboard: quick actions inside viewport and tappable",
                      len(quick) == 6 and all_inside_width(page, quick) and all(b["height"] >= 44 for b in quick))
                check(f"{width}px dashboard: quick actions do not overlap", no_overlaps(quick))
                page.screenshot(path=SHOT_DIR / f"responsive-{width}-dashboard.png")

                page.click('[data-action="nav"][data-view="invoices"]')
                page.wait_for_selector("#view .table tbody tr")
                segs = rects(page, ".seg-btn")
                check(f"{width}px invoices: segments inside viewport without overlap",
                      all_inside_width(page, segs) and no_overlaps(segs))
                assert_list_cards(page, width, "invoices")
                page.screenshot(path=SHOT_DIR / f"responsive-{width}-invoices.png")

                page.click('[data-action="nav"][data-view="quotations"]')
                page.wait_for_selector("#view .table tbody tr")
                assert_list_cards(page, width, "quotations")

                page.click('[data-action="nav"][data-view="receipts"]')
                page.wait_for_selector("#view .table tbody tr")
                assert_list_cards(page, width, "receipts")

                page.click('[data-action="nav"][data-view="customers"]')
                page.wait_for_selector("#view .table tbody tr")
                assert_list_cards(page, width, "customers")
                if width == 360:
                    page.screenshot(path=SHOT_DIR / "responsive-360-customers.png")

                goto_payments(page)
                page.wait_for_selector("#view .table tbody tr")
                assert_list_cards(page, width, "payments")

                page.click('[data-action="nav"][data-view="settings"]')
                page.wait_for_selector("#settings-form")
                check(f"{width}px settings: no page horizontal overflow", h_overflow(page) <= 1, f"overflow={h_overflow(page)}")
                fields = rects(page, "#view form input, #view form textarea, #view form select")
                check(f"{width}px settings: fields inside viewport", bool(fields) and all_inside_width(page, fields))
                sbuttons = rects(page, "#sync-form .actions .btn")
                check(f"{width}px settings: sync buttons inside viewport", bool(sbuttons) and all_inside_width(page, sbuttons))
                if width == 360:
                    page.screenshot(path=SHOT_DIR / "responsive-360-settings.png")

                # Customer form modal
                page.click('[data-action="nav"][data-view="customers"]')
                page.click('[data-action="new-customer"]')
                page.wait_for_selector("#customer-form")
                cfields = rects(page, "#customer-form input, #customer-form textarea")
                check(f"{width}px customer form: modal fields inside viewport",
                      bool(cfields) and all_inside_width(page, cfields) and h_overflow(page) <= 1)
                if width == 360:
                    page.screenshot(path=SHOT_DIR / "responsive-360-customer-form.png")
                close_modal(page)

                # Document (item) editor modal
                page.click('[data-action="nav"][data-view="invoices"]')
                page.click('[data-action="new-document"][data-type="invoice"]')
                page.wait_for_selector("#document-form")
                ifields = rects(page, "#document-form input, #document-form select, #document-form textarea")
                check(f"{width}px document form: fields inside viewport",
                      bool(ifields) and all_inside_width(page, ifields) and h_overflow(page) <= 1)
                idisplay = page.evaluate("() => getComputedStyle(document.querySelector('#items-body tr')).display")
                desc_w = page.evaluate("() => document.querySelector(\"#items-body [data-field='desc']\").getBoundingClientRect().width")
                check(f"{width}px document form: item rows stack as cards", idisplay == "block" and desc_w >= 220,
                      f"display={idisplay} desc={desc_w:.0f}px")
                if width == 360:
                    page.evaluate("document.querySelector('.items-editor').scrollIntoView({ block: 'start' })")
                    page.wait_for_timeout(150)
                    page.screenshot(path=SHOT_DIR / "responsive-360-document-form.png")
                close_modal(page)

                # Payment form modal
                goto_payments(page)
                page.click('[data-action="record-payment"]')
                page.wait_for_selector("#payment-form")
                pfields = rects(page, "#payment-form input, #payment-form select")
                check(f"{width}px payment form: fields inside viewport",
                      bool(pfields) and all_inside_width(page, pfields) and h_overflow(page) <= 1)
                if width == 360:
                    page.screenshot(path=SHOT_DIR / "responsive-360-payment-form.png")
                close_modal(page)

                # Document previews: every type scales to fit, unreflowed
                for number, label in [("INV-26-0001", "invoice"), ("QTN-26-0001", "quotation"),
                                      ("PFI-26-0001", "pro-forma"), ("RCP-26-0001", "receipt")]:
                    open_preview(page, number)
                    assert_preview(page, width, label)
                    if width in (360, 390):
                        page.screenshot(path=SHOT_DIR / f"responsive-{width}-preview-{label}.png")
                    close_modal(page)

            # --- Desktop preview regression ---
            page.set_viewport_size({"width": 1280, "height": 900})
            page.wait_for_timeout(250)
            open_preview(page, "INV-26-0001")
            geo = page.evaluate(
                """() => {
                  const el = document.querySelector('.viewer-scroll .doc-page');
                  const r = el.getBoundingClientRect();
                  return { offsetWidth: el.offsetWidth, renderedWidth: r.width };
                }"""
            )
            check("desktop preview: sheet renders at natural 794px width",
                  geo["offsetWidth"] == 794 and abs(geo["renderedWidth"] - 794) <= 1, str(geo))
            close_modal(page)

            check("no uncaught page errors", not errors, "; ".join(errors[:3]))
            browser.close()
    finally:
        server.terminate()

    print("\nRESULT:", "ALL PASS" if not FAILURES else f"{len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1 if FAILURES else 0)


if __name__ == "__main__":
    main()
