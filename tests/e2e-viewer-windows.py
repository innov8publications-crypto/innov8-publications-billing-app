"""INNOV8 BILLING v1.0.14 flow test: document viewer/editor window scrolling.

For invoices, quotations and receipts (creation/editing windows AND
issued-document viewers) at desktop widths (>720px):
- the outer modal fits the viewport and never scrolls (overflow hidden,
  no scrollable backdrop)
- there is never an outer-modal scrollbar combined with an inner
  document-preview scrollbar (the preview's ancestor chain contains
  exactly one scroll container: the preview itself)
- viewer title + action buttons sit in a fixed header that stays put
  while the preview scrolls; editor actions sit in the fixed footer
- long/multi-page documents scroll inside the preview area only
- Print/Download/WhatsApp/Email/Delete/Close remain present and usable
Mobile (390px) must keep its existing single-column behaviour.
"""
import glob
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 8661

from playwright.sync_api import sync_playwright  # noqa: E402

FAILURES = []


def check(name, cond, extra=""):
    status = "PASS" if cond else "FAIL"
    print(f"[{status}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def audit(page, preview_selector):
    """Measure scrolling architecture of the currently open modal."""
    return page.evaluate("""(sel) => {
      const modal = document.querySelector('.modal');
      const backdrop = document.querySelector('.modal-backdrop');
      const preview = document.querySelector(sel);
      const r = (el) => el ? el.getBoundingClientRect() : null;
      // Scroll containers enclosing the preview (excluding the preview itself):
      const enclosing = [];
      let n = preview ? preview.parentElement : null;
      while (n && n !== document.documentElement) {
        const cs = getComputedStyle(n);
        if (n.scrollHeight > n.clientHeight + 1 && /(auto|scroll)/.test(cs.overflowY)) {
          enclosing.push((n.className || n.tagName) + '');
        }
        n = n.parentElement;
      }
      const head = document.querySelector('.modal .viewer-head');
      const foot = document.querySelector('.modal .doc-split-footer');
      const actionBtns = [...document.querySelectorAll('.modal .viewer-head .actions .btn')]
        .map((b) => ({label: b.textContent.trim(), rect: b.getBoundingClientRect()}));
      const ch = document.querySelector('.correction-history');
      return {
        modalOverflowY: modal ? getComputedStyle(modal).overflowY : null,
        modalScrollable: modal ? modal.scrollHeight > modal.clientHeight + 1 : null,
        modalRect: r(modal),
        backdropScrollable: backdrop ? backdrop.scrollHeight > backdrop.clientHeight + 1 : null,
        previewOverflowY: preview ? getComputedStyle(preview).overflowY : null,
        previewScrollable: preview ? preview.scrollHeight > preview.clientHeight + 1 : null,
        previewScrollH: preview ? preview.scrollHeight : 0,
        previewClientH: preview ? preview.clientHeight : 0,
        previewRect: r(preview),
        enclosingScrollers: enclosing,
        headRect: r(head), footRect: r(foot),
        actions: actionBtns,
        correctionsRect: r(ch),
        winW: window.innerWidth, winH: window.innerHeight,
        docScrollW: document.documentElement.scrollWidth,
      };
    }""", preview_selector)


def assert_no_nesting(title, m):
    check(f"{title}: modal does not scroll (overflow hidden, fits viewport)",
          m["modalOverflowY"] == "hidden" and not m["modalScrollable"],
          f"(overflowY={m['modalOverflowY']} scrollable={m['modalScrollable']})")
    check(f"{title}: backdrop does not scroll", not m["backdropScrollable"])
    check(f"{title}: no scroll container encloses the preview",
          len(m["enclosingScrollers"]) == 0, f"(chain={m['enclosingScrollers']})")
    check(f"{title}: no horizontal overflow", m["docScrollW"] <= m["winW"] + 2,
          f"({m['docScrollW']} vs {m['winW']})")


def rects_visible(rects, win_h):
    return all(r is not None and r["top"] >= -1 and r["bottom"] <= win_h + 1 and r["height"] > 0
               for r in rects)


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
            page.on("console", lambda msg: errors.append(f"[{msg.type}] {msg.text}") if msg.type == "error" else None)

            page.goto(f"http://127.0.0.1:{PORT}/", wait_until="networkidle")
            page.wait_for_selector("#view h1")
            page.wait_for_timeout(800)

            # Customer
            page.click('[data-action="nav"][data-view="customers"]')
            page.wait_for_timeout(500)
            page.click('[data-action="new-customer"]')
            page.wait_for_selector("#customer-form")
            page.fill('#customer-form [name="name"]', "Viewer Test Customer")
            page.fill('#customer-form [name="phone"]', "0240002222")
            page.fill('#customer-form [name="email"]', "viewer@example.com")
            page.click('#customer-form button[type="submit"]')
            page.wait_for_selector("text=Viewer Test Customer", timeout=10000)
            page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")

            def toast_clear():
                page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")

            def create_issued(view, dtype, items, number):
                """items: list of (desc, qty, price). Issues from the editor."""
                page.click(f'[data-action="nav"][data-view="{view}"]')
                page.wait_for_selector("#view h1")
                page.wait_for_timeout(400)
                page.click(f'[data-action="new-document"][data-type="{dtype}"]')
                page.wait_for_selector("#document-form", timeout=10000)
                page.select_option('#document-form [name="customerId"]', label="Viewer Test Customer")
                page.wait_for_timeout(300)
                for i, (desc, qty, price) in enumerate(items):
                    if i > 0:
                        page.click('[data-action="add-item-row"]')
                        page.wait_for_timeout(80)
                    row = page.locator("#items-body tr").nth(i)
                    row.locator("[data-field='desc']").fill(desc)
                    row.locator("[data-field='qty']").fill(str(qty))
                    row.locator("[data-field='unitPrice']").fill(str(price))
                page.wait_for_timeout(300)
                page.click('#document-form button[name="mode"][value="issue"]')
                page.wait_for_selector(f"text={number}", timeout=15000)
                toast_clear()

            def open_viewer(number):
                page.locator(f"tr:has-text('{number}') [data-action='open-document']").first.click()
                page.wait_for_selector(".viewer-scroll .doc-page", timeout=10000)
                page.wait_for_timeout(700)

            def viewer_audit(title, number, screenshot, expect_actions):
                open_viewer(number)
                m = audit(page, ".modal .viewer-scroll")
                assert_no_nesting(title, m)
                check(f"{title}: header visible", rects_visible([m["headRect"]], m["winH"]))
                labels = [a["label"] for a in m["actions"]]
                for want in expect_actions:
                    check(f"{title}: '{want}' action present + visible",
                          want in labels and rects_visible(
                              [a["rect"] for a in m["actions"] if a["label"] == want], m["winH"]),
                          f"(have {labels})")
                check(f"{title}: preview has usable height", m["previewRect"] is not None
                      and m["previewRect"]["height"] >= 240,
                      f"(h={m['previewRect']['height'] if m['previewRect'] else None})")
                page.screenshot(path=screenshot)
                return m

            def close_modal():
                page.click('.modal [data-action="modal-close"]')
                page.wait_for_timeout(600)
                toast_clear()

            # ===== SHORT INVOICE: viewer, then correction, then viewer again =====
            create_issued("invoices", "invoice",
                          [("Short invoice item", 2, 300)], "INV-26-0001")
            m = viewer_audit("invoice viewer (short)", "INV-26-0001",
                             "/tmp/viewer-invoice-1366.png",
                             ["Print", "Download PDF", "Send via WhatsApp", "Send via Email", "Delete", "Close"])
            close_modal()

            # Correct the issued invoice (creates correction history in viewer)
            page.locator("tr:has-text('INV-26-0001') [data-action='edit-document']").first.click()
            page.wait_for_selector("#document-form", timeout=10000)
            page.wait_for_timeout(500)
            page.fill("#items-body tr [data-field='qty']", "3")
            page.wait_for_timeout(300)
            page.click('#document-form button[name="mode"][value="save"]')
            page.wait_for_selector("text=INV-26-0001", timeout=15000)
            toast_clear()
            m = viewer_audit("invoice viewer (corrected)", "INV-26-0001",
                             "/tmp/viewer-invoice-corrected-1366.png",
                             ["Download PDF", "Close"])
            check("invoice viewer (corrected): correction history visible within viewport",
                  m["correctionsRect"] is not None and m["correctionsRect"]["bottom"] <= m["winH"] + 1,
                  f"(rect={m['correctionsRect']})")
            close_modal()

            # ===== LONG (multi-page) INVOICE viewer: preview scrolls, header fixed =====
            long_items = [(f"Long invoice item {i + 1}", 1, 10) for i in range(26)]
            create_issued("invoices", "invoice", long_items, "INV-26-0002")
            m = viewer_audit("invoice viewer (long)", "INV-26-0002",
                             "/tmp/viewer-invoice-long-1366.png",
                             ["Print", "Download PDF", "Delete", "Close"])
            check("invoice viewer (long): preview itself scrolls",
                  m["previewScrollable"] and m["previewScrollH"] > m["previewClientH"] + 100,
                  f"(scrollH={m['previewScrollH']} clientH={m['previewClientH']})")
            head_before = m["headRect"]
            page.evaluate("document.querySelector('.modal .viewer-scroll').scrollTop = 999999")
            page.wait_for_timeout(400)
            m2 = audit(page, ".modal .viewer-scroll")
            check("invoice viewer (long): header stationary while preview scrolls",
                  abs(m2["headRect"]["top"] - head_before["top"]) <= 1
                  and rects_visible([a["rect"] for a in m2["actions"]], m2["winH"]))
            page.screenshot(path="/tmp/viewer-invoice-long-scrolled-1366.png")
            # Download PDF still works from the fixed header
            with page.expect_download(timeout=30000) as dl_info:
                page.click('[data-action="download-pdf"]')
            with open(dl_info.value.path(), "rb") as fh:
                magic = fh.read(5)
            check("invoice viewer (long): PDF downloads from fixed header", magic == b"%PDF-")
            close_modal()

            # ===== QUOTATION viewer (short) =====
            create_issued("quotations", "quotation",
                          [("Short quotation item", 1, 450)], "QTN-26-0001")
            viewer_audit("quotation viewer", "QTN-26-0001",
                         "/tmp/viewer-quotation-1366.png",
                         ["Print", "Download PDF", "Send via WhatsApp", "Send via Email", "Delete", "Close"])
            close_modal()

            # ===== RECEIPT viewer (short) =====
            create_issued("receipts", "receipt",
                          [("Short receipt item", 1, 200)], "RCP-26-0001")
            viewer_audit("receipt viewer", "RCP-26-0001",
                         "/tmp/viewer-receipt-1366.png",
                         ["Print", "Download PDF", "Send via WhatsApp", "Send via Email", "Delete", "Close"])
            close_modal()

            # ===== EDITORS at 1366 (new invoice / quotation / receipt) =====
            for view, dtype, title, shot in [
                ("invoices", "invoice", "invoice editor", "/tmp/editor-invoice-1366.png"),
                ("quotations", "quotation", "quotation editor", "/tmp/editor-quotation-1366.png"),
                ("receipts", "receipt", "receipt editor", "/tmp/editor-receipt-1366.png"),
            ]:
                page.click(f'[data-action="nav"][data-view="{view}"]')
                page.wait_for_selector("#view h1")
                page.wait_for_timeout(400)
                page.click(f'[data-action="new-document"][data-type="{dtype}"]')
                page.wait_for_selector("#document-form", timeout=10000)
                page.wait_for_timeout(600)
                m = audit(page, "[data-editor-preview-scroll]")
                assert_no_nesting(title, m)
                check(f"{title}: fixed footer toolbar visible",
                      rects_visible([m["footRect"]], m["winH"]))
                check(f"{title}: preview is the only preview scroller",
                      m["previewOverflowY"] == "auto")
                modal_class = page.evaluate("document.querySelector('.modal').className")
                check(f"{title}: split class present", "doc-split" in modal_class)
                page.screenshot(path=shot)
                close_modal()

            # ===== OTHER DESKTOP WIDTHS: long invoice viewer + editor =====
            for w, h in [(1440, 900), (1920, 1080)]:
                page.set_viewport_size({"width": w, "height": h})
                page.wait_for_timeout(600)
                page.click('[data-action="nav"][data-view="invoices"]')
                page.wait_for_selector("#view h1")
                page.wait_for_timeout(400)
                m = viewer_audit(f"invoice viewer (long) @{w}x{h}", "INV-26-0002",
                                 f"/tmp/viewer-invoice-long-{w}.png", ["Download PDF", "Close"])
                check(f"invoice viewer (long) @{w}x{h}: preview scrolls, header fixed",
                      m["previewScrollable"])
                close_modal()
                page.click('[data-action="new-document"][data-type="invoice"]')
                page.wait_for_selector("#document-form", timeout=10000)
                page.wait_for_timeout(500)
                m = audit(page, "[data-editor-preview-scroll]")
                assert_no_nesting(f"invoice editor @{w}x{h}", m)
                check(f"invoice editor @{w}x{h}: footer visible", rects_visible([m["footRect"]], m["winH"]))
                close_modal()

            # ===== MOBILE: unchanged single-column behaviour =====
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(600)
            page.click('[data-action="nav"][data-view="invoices"]')
            page.wait_for_selector("#view h1")
            page.wait_for_timeout(400)
            page.locator("tr:has-text('INV-26-0001') [data-action='open-document']").first.scroll_into_view_if_needed()
            page.locator("tr:has-text('INV-26-0001') [data-action='open-document']").first.click()
            page.wait_for_selector(".viewer-scroll .doc-page", timeout=10000)
            page.wait_for_timeout(800)
            mm = audit(page, ".modal .viewer-scroll")
            check("mobile viewer: modal keeps its scroll behaviour (unchanged)",
                  mm["modalOverflowY"] == "auto", f"(overflowY={mm['modalOverflowY']})")
            check("mobile viewer: preview does not scroll (unchanged)",
                  mm["previewOverflowY"] == "hidden", f"(overflowY={mm['previewOverflowY']})")
            check("mobile viewer: no horizontal overflow", mm["docScrollW"] <= mm["winW"] + 2)
            page.screenshot(path="/tmp/viewer-invoice-mobile.png")
            close_modal()
            page.click('[data-action="new-document"][data-type="invoice"]')
            page.wait_for_selector("#document-form", timeout=10000)
            page.wait_for_timeout(500)
            em = audit(page, "[data-editor-preview-scroll]")
            check("mobile editor: split not applied", em["previewOverflowY"] == "hidden",
                  f"(overflowY={em['previewOverflowY']})")
            page.select_option('#document-form [name="customerId"]', label="Viewer Test Customer")
            page.fill("#items-body tr [data-field='unitPrice']", "75")
            page.click('#document-form button[name="mode"][value="draft"]')
            page.wait_for_selector(".pill.draft", timeout=10000)
            check("mobile editor: still saves", True)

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
