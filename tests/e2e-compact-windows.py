"""INNOV8 BILLING v1.0.15 flow test: compact desktop document windows.

Exercises the ACTUAL user journey on desktop (>720px):
  Invoices list -> View, Quotations list -> View, Receipts list -> View,
  New invoice, New quotation, New receipt (all six window states).
For each state: window is compact but comfortable (bounded width/height,
readable preview), outer window never scrolls, no scroll container
encloses the preview, title/actions permanently visible, preview scrolls
internally only when needed. Short and long (multi-page) documents.
Mobile (390px) must keep its existing behaviour.
"""
import glob
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 8671

from playwright.sync_api import sync_playwright  # noqa: E402

FAILURES = []


def check(name, cond, extra=""):
    status = "PASS" if cond else "FAIL"
    print(f"[{status}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def audit(page, preview_selector):
    return page.evaluate("""(sel) => {
      const modal = document.querySelector('.modal');
      const backdrop = document.querySelector('.modal-backdrop');
      const preview = document.querySelector(sel);
      const scaler = document.querySelector('.modal .doc-preview-scale');
      const r = (el) => el ? el.getBoundingClientRect() : null;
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
      const actions = [...document.querySelectorAll('.modal .viewer-head .actions .btn')]
        .map((b) => ({label: b.textContent.trim(), rect: b.getBoundingClientRect()}));
      return {
        modalOverflowY: modal ? getComputedStyle(modal).overflowY : null,
        modalScrollable: modal ? modal.scrollHeight > modal.clientHeight + 1 : null,
        modalRect: r(modal),
        backdropScrollable: backdrop ? backdrop.scrollHeight > backdrop.clientHeight + 1 : null,
        previewScrollable: preview ? preview.scrollHeight > preview.clientHeight + 1 : null,
        previewRect: r(preview),
        scalerW: scaler ? scaler.getBoundingClientRect().width : 0,
        enclosingScrollers: enclosing,
        headRect: r(head), footRect: r(foot),
        actions,
        winW: window.innerWidth, winH: window.innerHeight,
        docScrollW: document.documentElement.scrollWidth,
      };
    }""", preview_selector)


def rects_visible(rects, win_h):
    return all(r is not None and r["top"] >= -1 and r["bottom"] <= win_h + 1 and r["height"] > 0
               for r in rects)


def assert_window(title, m, max_w, min_w, max_h, min_h, min_scaler_w):
    mr = m["modalRect"]
    check(f"{title}: compact but comfortable size",
          mr is not None and min_w <= mr["width"] <= max_w and min_h <= mr["height"] <= max_h,
          f"(w={mr['width'] if mr else None:.0f} h={mr['height'] if mr else None:.0f}, "
          f"want w[{min_w:.0f}..{max_w:.0f}] h[{min_h:.0f}..{max_h:.0f}])" if mr else "(no modal)")
    check(f"{title}: no outer scrolling (modal hidden, backdrop still)",
          m["modalOverflowY"] == "hidden" and not m["modalScrollable"] and not m["backdropScrollable"])
    check(f"{title}: no nested scrolling (nothing encloses preview)",
          len(m["enclosingScrollers"]) == 0, f"(chain={m['enclosingScrollers']})")
    check(f"{title}: preview readable (rendered width >= {min_scaler_w}px)",
          m["scalerW"] >= min_scaler_w, f"(scalerW={m['scalerW']:.0f})")
    check(f"{title}: no horizontal overflow", m["docScrollW"] <= m["winW"] + 2)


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

            def toast_clear():
                page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")

            # Customer
            page.click('[data-action="nav"][data-view="customers"]')
            page.wait_for_timeout(500)
            page.click('[data-action="new-customer"]')
            page.wait_for_selector("#customer-form")
            page.fill('#customer-form [name="name"]', "Compact Test Customer")
            page.fill('#customer-form [name="phone"]', "0240003333")
            page.fill('#customer-form [name="email"]', "compact@example.com")
            page.click('#customer-form button[type="submit"]')
            page.wait_for_selector("text=Compact Test Customer", timeout=10000)
            toast_clear()

            def create_issued(view, dtype, items, number):
                page.click(f'[data-action="nav"][data-view="{view}"]')
                page.wait_for_selector("#view h1")
                page.wait_for_timeout(400)
                page.click(f'[data-action="new-document"][data-type="{dtype}"]')
                page.wait_for_selector("#document-form", timeout=10000)
                page.select_option('#document-form [name="customerId"]', label="Compact Test Customer")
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

            def click_actual_view_button(view, number, journey_label):
                """Click the real 'View' button in the document list row."""
                page.click(f'[data-action="nav"][data-view="{view}"]')
                page.wait_for_selector("#view h1")
                page.wait_for_timeout(500)
                btn = page.locator(f"tr:has-text('{number}') [data-action='open-document']").first
                btn.scroll_into_view_if_needed()
                label = btn.text_content().strip()
                check(f"{journey_label}: list button is the actual 'View' button",
                      label == "View", f"(label='{label}')")
                btn.click()
                page.wait_for_selector(".viewer-scroll .doc-page", timeout=10000)
                page.wait_for_timeout(700)

            def close_modal():
                page.click('.modal [data-action="modal-close"]')
                page.wait_for_timeout(600)
                toast_clear()

            # Fixtures: short + long invoice, short quotation, short receipt
            create_issued("invoices", "invoice", [("Compact short item", 2, 300)], "INV-26-0001")
            create_issued("invoices", "invoice",
                          [(f"Long compact item {i + 1}", 1, 10) for i in range(26)], "INV-26-0002")
            create_issued("quotations", "quotation", [("Compact quotation item", 1, 450)], "QTN-26-0001")
            create_issued("receipts", "receipt", [("Compact receipt item", 1, 200)], "RCP-26-0001")

            # Compact bounds at 1366x768: viewer <=960x(<=704); invoice/quotation
            # editors ~920 wide (v1.0.16 resizable default), receipt editor <=1180.
            VMAX_W, VMIN_W, MAX_H, MIN_H = 962, 900, 706, 640
            IQ_MAX_W, IQ_MIN_W, IQ_MIN_SCALER = 952, 900, 440   # invoice/quotation editors
            RC_MAX_W, RC_MIN_W, RC_MIN_SCALER = 1182, 1080, 520  # receipt editor (unchanged)

            # ---- 1. Invoices list -> View (short) ----
            click_actual_view_button("invoices", "INV-26-0001", "Invoices list -> View")
            m = audit(page, ".modal .viewer-scroll")
            assert_window("invoice viewer (short)", m, VMAX_W, VMIN_W, MAX_H, MIN_H, 700)
            check("invoice viewer (short): header + all actions visible",
                  rects_visible([m["headRect"]] + [a["rect"] for a in m["actions"]], m["winH"]),
                  f"(actions={[a['label'] for a in m['actions']]})")
            page.screenshot(path="/tmp/compact-invoice-viewer-1366.png")
            close_modal()

            # ---- 2. Invoices list -> View (long, multi-page) ----
            click_actual_view_button("invoices", "INV-26-0002", "Invoices list -> View (long)")
            m = audit(page, ".modal .viewer-scroll")
            assert_window("invoice viewer (long)", m, VMAX_W, VMIN_W, MAX_H, MIN_H, 700)
            check("invoice viewer (long): preview scrolls internally",
                  m["previewScrollable"])
            head_before = m["headRect"]
            page.evaluate("document.querySelector('.modal .viewer-scroll').scrollTop = 999999")
            page.wait_for_timeout(400)
            m2 = audit(page, ".modal .viewer-scroll")
            check("invoice viewer (long): header stationary at preview bottom",
                  abs(m2["headRect"]["top"] - head_before["top"]) <= 1
                  and rects_visible([a["rect"] for a in m2["actions"]], m2["winH"]))
            page.screenshot(path="/tmp/compact-invoice-viewer-long-1366.png")
            close_modal()

            # ---- 3. Quotations list -> View ----
            click_actual_view_button("quotations", "QTN-26-0001", "Quotations list -> View")
            m = audit(page, ".modal .viewer-scroll")
            assert_window("quotation viewer", m, VMAX_W, VMIN_W, MAX_H, MIN_H, 700)
            check("quotation viewer: header + all actions visible",
                  rects_visible([m["headRect"]] + [a["rect"] for a in m["actions"]], m["winH"]),
                  f"(actions={[a['label'] for a in m['actions']]})")
            page.screenshot(path="/tmp/compact-quotation-viewer-1366.png")
            close_modal()

            # ---- 4. Receipts list -> View ----
            click_actual_view_button("receipts", "RCP-26-0001", "Receipts list -> View")
            m = audit(page, ".modal .viewer-scroll")
            assert_window("receipt viewer", m, VMAX_W, VMIN_W, MAX_H, MIN_H, 700)
            check("receipt viewer: header + all actions visible",
                  rects_visible([m["headRect"]] + [a["rect"] for a in m["actions"]], m["winH"]),
                  f"(actions={[a['label'] for a in m['actions']]})")
            page.screenshot(path="/tmp/compact-receipt-viewer-1366.png")
            close_modal()

            # ---- 5/6. New invoice / quotation / receipt editors ----
            for view, dtype, title, shot, bounds in [
                ("invoices", "invoice", "invoice editor", "/tmp/compact-invoice-editor-1366.png",
                 (IQ_MAX_W, IQ_MIN_W, IQ_MIN_SCALER)),
                ("quotations", "quotation", "quotation editor", "/tmp/compact-quotation-editor-1366.png",
                 (IQ_MAX_W, IQ_MIN_W, IQ_MIN_SCALER)),
                ("receipts", "receipt", "receipt editor", "/tmp/compact-receipt-editor-1366.png",
                 (RC_MAX_W, RC_MIN_W, RC_MIN_SCALER)),
            ]:
                page.click(f'[data-action="nav"][data-view="{view}"]')
                page.wait_for_selector("#view h1")
                page.wait_for_timeout(400)
                btn = page.locator(f'[data-action="new-document"][data-type="{dtype}"]').first
                check(f"{title}: actual New button present", btn.count() == 1)
                btn.click()
                page.wait_for_selector("#document-form", timeout=10000)
                page.wait_for_timeout(700)
                m = audit(page, "[data-editor-preview-scroll]")
                assert_window(title, m, bounds[0], bounds[1], MAX_H, MIN_H, bounds[2])
                check(f"{title}: fixed footer toolbar visible",
                      rects_visible([m["footRect"]], m["winH"]))
                page.screenshot(path=shot)
                close_modal()

            # ---- Larger desktops: widths stay at compact caps ----
            for w, h in [(1440, 900), (1920, 1080)]:
                page.set_viewport_size({"width": w, "height": h})
                page.wait_for_timeout(600)
                click_actual_view_button("invoices", "INV-26-0002", f"Invoice View @{w}")
                m = audit(page, ".modal .viewer-scroll")
                assert_window(f"invoice viewer @{w}x{h}", m, VMAX_W, VMIN_W, h - 62, MIN_H, 700)
                close_modal()
                page.click('[data-action="new-document"][data-type="invoice"]')
                page.wait_for_selector("#document-form", timeout=10000)
                page.wait_for_timeout(600)
                m = audit(page, "[data-editor-preview-scroll]")
                assert_window(f"invoice editor @{w}x{h}", m, IQ_MAX_W, IQ_MIN_W, h - 62, MIN_H, IQ_MIN_SCALER)
                if w == 1920:
                    page.screenshot(path="/tmp/compact-invoice-editor-1920.png")
                close_modal()

            # ---- Mobile: unchanged ----
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(600)
            click_actual_view_button("invoices", "INV-26-0001", "mobile Invoice View")
            mm = audit(page, ".modal .viewer-scroll")
            check("mobile viewer: unchanged (modal scrolls, preview does not)",
                  mm["modalOverflowY"] == "auto")
            check("mobile viewer: no horizontal overflow", mm["docScrollW"] <= mm["winW"] + 2)
            close_modal()
            page.click('[data-action="new-document"][data-type="invoice"]')
            page.wait_for_selector("#document-form", timeout=10000)
            page.wait_for_timeout(500)
            em = audit(page, "[data-editor-preview-scroll]")
            check("mobile editor: split not applied (desktop rules inert)",
                  em["previewRect"] is None or em["previewRect"]["height"] == 0)
            page.select_option('#document-form [name="customerId"]', label="Compact Test Customer")
            page.fill("#items-body tr [data-field='unitPrice']", "60")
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
