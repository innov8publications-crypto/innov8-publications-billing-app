"""INNOV8 BILLING v1.0.16 flow test: resizable invoice/quotation editors.

Desktop (>720px) invoice and quotation creation/editing windows only:
- open compact-centred at ~900-950px wide on a 1366px screen
- drag left/right edges (width), top/bottom edges (height), and the
  visible bottom-right corner handle; anchored edges stay put
- sizes clamp to sensible min/max and the window stays on-screen
- resizing never closes the modal or triggers actions; the internal
  split divider remains independently resizable
- live preview refits and the form still saves after resizing
Receipt editor must keep its v1.0.15 size (1180 cap) with no handles.
Mobile (390px) unchanged.
"""
import glob
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 8681

from playwright.sync_api import sync_playwright  # noqa: E402

FAILURES = []


def check(name, cond, extra=""):
    status = "PASS" if cond else "FAIL"
    print(f"[{status}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def modal_rect(page):
    return page.evaluate("""() => {
      const m = document.querySelector('.modal');
      if (!m) return null;
      const r = m.getBoundingClientRect();
      return {x: r.x, y: r.y, w: r.width, h: r.height, right: r.right, bottom: r.bottom,
              cls: m.className, overflowY: getComputedStyle(m).overflowY,
              scrollable: m.scrollHeight > m.clientHeight + 1};
    }""") or {}


def drag(page, selector, dx, dy):
    box = page.locator(selector).bounding_box()
    if not box:
        check(f"drag {selector}: handle has a box", False)
        return
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(cx, cy)
    page.mouse.down()
    page.mouse.move(cx + dx, cy + dy, steps=12)
    page.mouse.up()
    page.wait_for_timeout(400)


def near(a, b, tol=8):
    return abs(a - b) <= tol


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

            page.click('[data-action="nav"][data-view="customers"]')
            page.wait_for_timeout(500)
            page.click('[data-action="new-customer"]')
            page.wait_for_selector("#customer-form")
            page.fill('#customer-form [name="name"]', "Resize Test Customer")
            page.fill('#customer-form [name="phone"]', "0240004444")
            page.click('#customer-form button[type="submit"]')
            page.wait_for_selector("text=Resize Test Customer", timeout=10000)
            toast_clear()

            def open_editor(view, dtype):
                page.click(f'[data-action="nav"][data-view="{view}"]')
                page.wait_for_selector("#view h1")
                page.wait_for_timeout(400)
                page.click(f'[data-action="new-document"][data-type="{dtype}"]')
                page.wait_for_selector("#document-form", timeout=10000)
                page.wait_for_timeout(700)

            def close_editor():
                page.click('#document-form [data-action="modal-close"]')
                page.wait_for_timeout(600)
                toast_clear()

            # ===== INVOICE EDITOR @1366: compact default + centred =====
            open_editor("invoices", "invoice")
            r0 = modal_rect(page)
            check("invoice editor: default width ~900-950px", 900 <= r0["w"] <= 950, f"(w={r0['w']:.0f})")
            check("invoice editor: centred on screen",
                  near(r0["x"], (1366 - r0["w"]) / 2, 4), f"(x={r0['x']:.0f})")
            check("invoice editor: resizable class + split", "doc-resizable" in r0["cls"] and "doc-split" in r0["cls"])
            check("invoice editor: no outer scrolling",
                  r0["overflowY"] == "hidden" and not r0["scrollable"])
            handles_disp = page.evaluate(
                "() => getComputedStyle(document.querySelector('.doc-resize-handles')).display")
            corner_box = page.locator(".doc-resize-se").bounding_box()
            check("invoice editor: handles visible incl. bottom-right corner grip",
                  handles_disp == "block" and corner_box is not None and corner_box["width"] >= 12,
                  f"(display={handles_disp} corner={corner_box})")
            page.screenshot(path="/tmp/resizable-invoice-default-1366.png")

            # --- Drag right edge: width grows, left edge anchored ---
            drag(page, ".doc-resize-r", 120, 0)
            r1 = modal_rect(page)
            check("resize right edge: width +~120, left anchored, still open",
                  near(r1["w"] - r0["w"], 120, 10) and near(r1["x"], r0["x"], 4)
                  and page.locator("#document-form").count() == 1,
                  f"(w {r0['w']:.0f}->{r1['w']:.0f}, x {r0['x']:.0f}->{r1['x']:.0f})")
            # --- Drag left edge: width grows, right edge anchored ---
            drag(page, ".doc-resize-l", -100, 0)
            r2 = modal_rect(page)
            check("resize left edge: width +~100, right anchored",
                  near(r2["w"] - r1["w"], 100, 10) and near(r2["right"], r1["right"], 4)
                  and page.locator("#document-form").count() == 1,
                  f"(w {r1['w']:.0f}->{r2['w']:.0f}, right {r1['right']:.0f}->{r2['right']:.0f})")
            # --- Drag bottom edge: height grows, top anchored ---
            drag(page, ".doc-resize-b", 0, 12)
            r3 = modal_rect(page)
            check("resize bottom edge: height +~12, top anchored",
                  near(r3["h"] - r2["h"], 12, 8) and near(r3["y"], r2["y"], 4),
                  f"(h {r2['h']:.0f}->{r3['h']:.0f})")
            # --- Drag top edge: height grows, bottom anchored ---
            drag(page, ".doc-resize-t", 0, -12)
            r4 = modal_rect(page)
            check("resize top edge: height +~12, bottom anchored",
                  near(r4["h"] - r3["h"], 12, 8) and near(r4["bottom"], r3["bottom"], 4),
                  f"(h {r3['h']:.0f}->{r4['h']:.0f}, bottom {r3['bottom']:.0f}->{r4['bottom']:.0f})")
            # --- Corner handle: both dimensions grow ---
            drag(page, ".doc-resize-se", 70, 10)
            r5 = modal_rect(page)
            check("resize corner handle: width +~70 and height +~10, top-left anchored",
                  near(r5["w"] - r4["w"], 70, 10) and near(r5["h"] - r4["h"], 10, 10)
                  and near(r5["x"], r4["x"], 4) and near(r5["y"], r4["y"], 4),
                  f"(w {r4['w']:.0f}->{r5['w']:.0f}, h {r4['h']:.0f}->{r5['h']:.0f})")
            page.screenshot(path="/tmp/resizable-invoice-enlarged-1366.png")

            # --- Clamps: window must stay on-screen, mins enforced ---
            drag(page, ".doc-resize-r", 3000, 0)
            r6 = modal_rect(page)
            check("clamp: huge right drag keeps window on-screen (right <= 1366-4)",
                  r6["right"] <= 1362, f"(right={r6['right']:.0f})")
            drag(page, ".doc-resize-l", -3000, 0)
            r7 = modal_rect(page)
            check("clamp: huge left drag keeps window on-screen (left >= 4)",
                  r7["x"] >= 4, f"(x={r7['x']:.0f})")
            drag(page, ".doc-resize-r", -5000, 0)
            r7b = modal_rect(page)
            check("clamp: minimum width enforced (~700)", r7b["w"] >= 690, f"(w={r7b['w']:.0f})")
            drag(page, ".doc-resize-b", 0, 3000)
            r8 = modal_rect(page)
            check("clamp: huge bottom drag keeps window on-screen (bottom <= 768-4)",
                  r8["bottom"] <= 764, f"(bottom={r8['bottom']:.0f})")
            check("invoice editor: modal survived all resize drags (never closed)",
                  page.locator("#document-form").count() == 1)

            # --- Layout/functionality after resizing ---
            page.select_option('#document-form [name="customerId"]', label="Resize Test Customer")
            page.fill("#items-body tr [data-field='desc']", "Resized Window Item")
            page.fill("#items-body tr [data-field='unitPrice']", "123")
            page.wait_for_timeout(500)
            prev = page.evaluate("document.querySelector('[data-editor-preview-inner]')?.textContent || ''")
            check("after resize: live preview still updates", "Resized Window Item" in prev)
            foot = page.locator(".doc-split-footer").bounding_box()
            check("after resize: fixed footer visible", foot is not None and foot["y"] + foot["height"] <= 768)
            # Internal divider still independently resizable (enlarge first:
            # at the 700px minimum the left column is pinned at its grid min)
            drag(page, ".doc-resize-r", 400, 0)
            lw0 = page.locator(".doc-edit-fields").bounding_box()["width"]
            div = page.locator("[data-split-divider]").bounding_box()
            page.mouse.move(div["x"] + div["width"] / 2, div["y"] + 60)
            page.mouse.down(); page.mouse.move(div["x"] - 70, div["y"] + 60, steps=8); page.mouse.up()
            page.wait_for_timeout(400)
            lw1 = page.locator(".doc-edit-fields").bounding_box()["width"]
            check("after window resize: internal divider still drags", abs(lw1 - lw0) > 20,
                  f"({lw0:.0f}->{lw1:.0f})")
            page.click('#document-form button[name="mode"][value="draft"]')
            page.wait_for_selector(".pill.draft", timeout=10000)
            check("after resize: save draft still works", True)
            toast_clear()

            # ===== QUOTATION EDITOR @1366 =====
            open_editor("quotations", "quotation")
            q0 = modal_rect(page)
            check("quotation editor: default width ~900-950px", 900 <= q0["w"] <= 950, f"(w={q0['w']:.0f})")
            check("quotation editor: resizable class", "doc-resizable" in q0["cls"])
            drag(page, ".doc-resize-se", 140, 24)
            q1 = modal_rect(page)
            check("quotation editor: corner drag grows both dimensions",
                  near(q1["w"] - q0["w"], 140, 12) and q1["h"] > q0["h"] - 4,
                  f"(w {q0['w']:.0f}->{q1['w']:.0f})")
            check("quotation editor: still open after drag", page.locator("#document-form").count() == 1)
            page.screenshot(path="/tmp/resizable-quotation-1366.png")
            close_editor()

            # ===== RECEIPT EDITOR @1366: UNCHANGED (1180 cap, no handles) =====
            open_editor("receipts", "receipt")
            rc0 = modal_rect(page)
            check("receipt editor: keeps v1.0.15 width (1180 cap)", 1170 <= rc0["w"] <= 1182, f"(w={rc0['w']:.0f})")
            check("receipt editor: not resizable", "doc-resizable" not in rc0["cls"])
            rc_disp = page.evaluate(
                "() => getComputedStyle(document.querySelector('.doc-resize-handles')).display")
            check("receipt editor: resize handles hidden", rc_disp == "none", f"(display={rc_disp})")
            page.screenshot(path="/tmp/resizable-receipt-editor-1366.png")
            close_editor()

            # ===== LARGER SCREENS =====
            for w, h in [(1440, 900), (1920, 1080)]:
                page.set_viewport_size({"width": w, "height": h})
                page.wait_for_timeout(600)
                open_editor("invoices", "invoice")
                rb = modal_rect(page)
                check(f"invoice editor @{w}x{h}: default ~920px centred",
                      910 <= rb["w"] <= 935 and near(rb["x"], (w - rb["w"]) / 2, 5),
                      f"(w={rb['w']:.0f} x={rb['x']:.0f})")
                drag(page, ".doc-resize-se", 200, 40)
                ra = modal_rect(page)
                check(f"invoice editor @{w}x{h}: corner drag grows window",
                      near(ra["w"] - rb["w"], 200, 12) and ra["right"] <= w - 4 and ra["bottom"] <= h - 4,
                      f"(w {rb['w']:.0f}->{ra['w']:.0f})")
                if w == 1920:
                    page.screenshot(path="/tmp/resizable-invoice-enlarged-1920.png")
                close_editor()

            # ===== MOBILE: unchanged =====
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(600)
            open_editor("invoices", "invoice")
            mob_disp = page.evaluate(
                "() => getComputedStyle(document.querySelector('.doc-resize-handles')).display")
            check("mobile editor: resize handles hidden", mob_disp == "none", f"(display={mob_disp})")
            page.select_option('#document-form [name="customerId"]', label="Resize Test Customer")
            page.fill("#items-body tr [data-field='unitPrice']", "55")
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
