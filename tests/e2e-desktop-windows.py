#!/usr/bin/env python3
"""Desktop window refinement verification (>720px only).

At 1366x768, 1440x900 and 1920x1080: viewer / customer form / document
editor (invoice + credit note) modals fit inside the viewport, related
fields sit side by side, and the sticky action bar is reachable/visible
without the page behind scrolling. Mobile (390px) keeps the stacked
single-column forms.

Run: python3 tests/e2e-desktop-windows.py
"""
import glob
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
from playwright.sync_api import sync_playwright  # noqa: E402

FAILURES = []
RESOLUTIONS = [(1366, 768), (1440, 900), (1920, 1080)]


def check(name, cond, extra=""):
    print(("PASS" if cond else "FAIL"), "-", name, extra, flush=True)
    if not cond:
        FAILURES.append(name)


def rect(page, selector):
    return page.evaluate(
        """(sel) => {
          const el = document.querySelector(sel);
          if (!el) return null;
          const r = el.getBoundingClientRect();
          return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width, height: r.height };
        }""",
        selector,
    )


def label_rect(page, form_sel, input_name):
    return page.evaluate(
        """([formSel, name]) => {
          const input = document.querySelector(`${formSel} [name="${name}"]`);
          const label = input ? input.closest('label') : null;
          if (!label) return null;
          const r = label.getBoundingClientRect();
          return { left: r.left, right: r.right, top: r.top, bottom: r.bottom };
        }""",
        [form_sel, input_name],
    )


def modal_fits(page, w, h):
    m = rect(page, ".modal")
    return m and m["left"] >= -1 and m["top"] >= -1 and m["right"] <= w + 1 and m["bottom"] <= h + 1, m


def scroll_modal_bottom(page):
    page.evaluate("() => { const m = document.querySelector('.modal'); if (m) m.scrollTop = m.scrollHeight; }")
    page.wait_for_timeout(250)


def main():
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", "8165", "--directory", str(ROOT)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(1.2)
    errors = []
    try:
        with sync_playwright() as p:
            exe = glob.glob("/opt/playwright/browsers/chromium-*/chrome-linux64/chrome")
            browser = p.chromium.launch(executable_path=exe[0] if exe else None, headless=True)

            for (w, h) in RESOLUTIONS:
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto("http://localhost:8165/", wait_until="networkidle")
                page.wait_for_selector("#view h1")
                page.click('[data-action="nav"][data-view="settings"]')
                page.click('[data-action="load-sample"]')
                page.wait_for_timeout(900)

                # Viewer (quotation with share buttons)
                page.click('[data-action="nav"][data-view="quotations"]')
                page.locator("tr:has-text('QTN-26-0001') [data-action='open-document']").first.click()
                page.wait_for_selector(".viewer-scroll .doc-page")
                page.wait_for_timeout(400)
                fits, m = modal_fits(page, w, h)
                head = rect(page, ".viewer-head")
                share = rect(page, '[data-action="share-whatsapp"]')
                check(f"{w}x{h} viewer: modal fits viewport, header + share actions visible",
                      fits and head and head["top"] >= -1 and share and share["top"] >= -1 and share["bottom"] <= h + 1,
                      f"modal={m} headTop={head['top'] if head else None}")
                if (w, h) == (1366, 768):
                    page.screenshot(path="/tmp/desktop-window-viewer-1366.png")
                page.click('[data-action="modal-close"]')
                page.wait_for_selector(".modal", state="detached")

                # Customer form: side-by-side fields, fits, actions reachable
                page.click('[data-action="nav"][data-view="customers"]')
                page.click('[data-action="new-customer"]')
                page.wait_for_selector("#customer-form")
                page.wait_for_timeout(250)
                fits, m = modal_fits(page, w, h)
                name_lb = label_rect(page, "#customer-form", "name")
                attn_lb = label_rect(page, "#customer-form", "attn")
                check(f"{w}x{h} customer form: modal fits, Name|Attn side by side",
                      fits and name_lb and attn_lb
                      and abs(name_lb["top"] - attn_lb["top"]) < 6 and attn_lb["left"] > name_lb["right"] - 4,
                      f"modalW={m['width']:.0f} nameTop={name_lb['top']:.0f} attnTop={attn_lb['top']:.0f}")
                scroll_modal_bottom(page)
                submit = rect(page, '#customer-form button[type="submit"]')
                check(f"{w}x{h} customer form: save button visible in viewport",
                      submit and submit["top"] >= -1 and submit["bottom"] <= h + 1,
                      f"submitBottom={submit['bottom']:.0f}" if submit else "missing")
                page.click('[data-action="modal-close"]')
                page.wait_for_selector(".modal", state="detached")

                # Document editor (invoice): side-by-side top fields, sticky actions
                page.click('[data-action="nav"][data-view="invoices"]')
                page.click('[data-action="new-document"][data-type="invoice"]')
                page.wait_for_selector("#document-form")
                page.wait_for_timeout(300)
                fits, m = modal_fits(page, w, h)
                type_lb = label_rect(page, "#document-form", "type")
                cust_lb = label_rect(page, "#document-form", "customerId")
                check(f"{w}x{h} invoice editor: modal fits, Type|Customer side by side",
                      fits and type_lb and cust_lb
                      and abs(type_lb["top"] - cust_lb["top"]) < 6 and cust_lb["left"] > type_lb["right"] - 4,
                      f"modalW={m['width']:.0f} typeTop={type_lb['top']:.0f} custTop={cust_lb['top']:.0f}")
                scroll_modal_bottom(page)
                issue = rect(page, '#document-form button[name="mode"][value="issue"]')
                check(f"{w}x{h} invoice editor: actions visible after contained modal scroll",
                      issue and issue["top"] >= -1 and issue["bottom"] <= h + 1,
                      f"issueBottom={issue['bottom']:.0f}" if issue else "missing")
                if (w, h) == (1366, 768):
                    page.screenshot(path="/tmp/desktop-window-editor-1366.png")
                # Credit-note variant fits too
                page.select_option('#document-form [name="type"]', "creditNote")
                page.wait_for_timeout(400)
                fits2, m2 = modal_fits(page, w, h)
                check(f"{w}x{h} credit-note editor: modal fits viewport", bool(fits2), f"modal={m2}")
                page.click('#document-form [data-action="modal-close"]')
                page.wait_for_selector(".modal", state="detached")
                ctx.close()

            # Mobile unchanged: stacked single-column customer form
            ctx = browser.new_context(viewport={"width": 390, "height": 844})
            mob = ctx.new_page()
            mob.on("pageerror", lambda e: errors.append(str(e)))
            mob.goto("http://localhost:8165/", wait_until="networkidle")
            mob.wait_for_selector("#view h1")
            mob.click('[data-action="nav"][data-view="customers"]')
            mob.click('[data-action="new-customer"]')
            mob.wait_for_selector("#customer-form")
            mob.wait_for_timeout(300)
            fits, m = modal_fits(mob, 390, 844)
            name_lb = label_rect(mob, "#customer-form", "name")
            attn_lb = label_rect(mob, "#customer-form", "attn")
            check("mobile: customer form still stacked + modal within viewport",
                  fits and name_lb and attn_lb and attn_lb["top"] >= name_lb["bottom"] - 2,
                  f"nameBottom={name_lb['bottom']:.0f} attnTop={attn_lb['top']:.0f}")
            ctx.close()

            check("no uncaught page errors", not errors, "; ".join(errors[:3]))
            browser.close()
    finally:
        server.terminate()

    print("\nRESULT:", "ALL PASS" if not FAILURES else f"{len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1 if FAILURES else 0)


if __name__ == "__main__":
    main()
