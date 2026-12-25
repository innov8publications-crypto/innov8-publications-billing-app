#!/usr/bin/env python3
"""Desktop sidebar navigation verification.

On desktop widths the brand block + nav must form a fixed left sidebar with
a vertical menu; the workspace must be offset so it never sits underneath
the sidebar, including after scrolling. Mobile (<721px) must keep the
existing sticky top bar + 3x2 nav grid.

Run: python3 tests/e2e-desktop-nav.py
"""
import glob
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
from playwright.sync_api import sync_playwright  # noqa: E402

FAILURES = []
DESKTOP_WIDTHS = [800, 1024, 1280, 1440, 1920]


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
          const cs = getComputedStyle(el);
          return { left: r.left, right: r.right, top: r.top, bottom: r.bottom,
                   width: r.width, height: r.height, position: cs.position,
                   display: cs.display, flexDirection: cs.flexDirection };
        }""",
        selector,
    )


def nav_rects(page):
    return page.evaluate(
        """() => [...document.querySelectorAll('.mainnav .nav-btn')].map((el) => {
          const r = el.getBoundingClientRect();
          return { label: el.textContent.trim(), left: r.left, right: r.right,
                   top: r.top, bottom: r.bottom, width: r.width, height: r.height };
        })"""
    )


def overlaps(a, b):
    return a["left"] < b["right"] - 1 and b["left"] < a["right"] - 1 and \
        a["top"] < b["bottom"] - 1 and b["top"] < a["bottom"] - 1


def main():
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", "8160", "--directory", str(ROOT)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(1.2)
    errors = []
    try:
        with sync_playwright() as p:
            exe = glob.glob("/opt/playwright/browsers/chromium-*/chrome-linux64/chrome")
            browser = p.chromium.launch(executable_path=exe[0] if exe else None, headless=True)

            for width in DESKTOP_WIDTHS:
                ctx = browser.new_context(viewport={"width": width, "height": 800})
                page = ctx.new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto("http://localhost:8160/", wait_until="networkidle")
                page.wait_for_selector("#view h1")
                # Tall probe inside the workspace so the page really scrolls.
                page.evaluate(
                    "() => document.querySelector('#view')"
                    ".insertAdjacentHTML('beforeend', '<div style=\"height:1800px\">scroll probe</div>')"
                )
                page.wait_for_timeout(200)

                side = rect(page, ".sidebar")
                nav = rect(page, ".mainnav")
                buttons = nav_rects(page)
                main = rect(page, "#view")
                overflow = page.evaluate(
                    "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
                )
                check(f"{width}px: sidebar is a fixed left rail",
                      side and side["position"] == "fixed" and abs(side["left"]) < 2
                      and 228 <= side["width"] <= 264 and abs(side["height"] - 800) < 3,
                      str(side))
                check(f"{width}px: nav is vertical inside the sidebar (not a sticky top bar)",
                      nav and nav["position"] == "static" and nav["flexDirection"] == "column"
                      and len(buttons) == 6
                      and all(buttons[0]["left"] - 2 <= b["left"] <= buttons[0]["left"] + 2 for b in buttons)
                      and all(buttons[i]["top"] < buttons[i + 1]["top"] for i in range(len(buttons) - 1))
                      and not any(overlaps(buttons[i], buttons[i + 1]) for i in range(len(buttons) - 1)),
                      f"pos={nav['position'] if nav else None} dir={nav['flexDirection'] if nav else None} n={len(buttons)}")
                check(f"{width}px: workspace starts clear of the sidebar",
                      main and main["left"] >= side["right"] + 4 and overflow <= 1,
                      f"mainLeft={main['left']:.0f} sideRight={side['right']:.0f} overflow={overflow}")

                # Scroll: sidebar + nav stay exactly put; workspace still clear.
                before_side = rect(page, ".sidebar")
                before_btn = nav_rects(page)[0]
                page.evaluate("window.scrollTo(0, 900)")
                page.wait_for_timeout(250)
                after_side = rect(page, ".sidebar")
                after_btn = nav_rects(page)[0]
                after_main = rect(page, "#view")
                check(f"{width}px: sidebar stationary while main content scrolls",
                      abs(before_side["top"] - after_side["top"]) < 1
                      and abs(before_side["left"] - after_side["left"]) < 1
                      and abs(before_btn["top"] - after_btn["top"]) < 1
                      and abs(before_btn["left"] - after_btn["left"]) < 1
                      and after_main["left"] >= after_side["right"] + 4,
                      f"btnTop {before_btn['top']:.0f}->{after_btn['top']:.0f} mainLeft={after_main['left']:.0f}")
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(200)
                end_side = rect(page, ".sidebar")
                end_main = rect(page, "#view")
                check(f"{width}px: no overlap at maximum scroll",
                      abs(end_side["top"]) < 1 and end_main["left"] >= end_side["right"] + 4)

                # Navigation still works from the sidebar, with active state.
                page.evaluate("window.scrollTo(0, 0)")
                page.click('[data-action="nav"][data-view="invoices"]')
                page.wait_for_selector("#view h1")
                inv_active = page.evaluate(
                    "() => document.querySelector('.nav-btn[data-view=\"invoices\"]').classList.contains('active')"
                )
                check(f"{width}px: sidebar nav navigates + active state",
                      page.inner_text("#view h1").strip() == "Invoices" and inv_active)
                page.click('[data-action="nav"][data-view="settings"]')
                page.wait_for_selector("#sync-form")
                check(f"{width}px: sidebar nav reaches Settings", True)
                ctx.close()

            # Print: the whole app frame (incl. sidebar) is hidden.
            ctx = browser.new_context(viewport={"width": 1280, "height": 800})
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto("http://localhost:8160/", wait_until="networkidle")
            page.wait_for_selector("#view h1")
            page.emulate_media(media="print")
            page.wait_for_timeout(150)
            side_disp = page.evaluate("() => getComputedStyle(document.querySelector('.sidebar')).display")
            root_disp = page.evaluate("() => getComputedStyle(document.querySelector('#print-root')).display")
            check("print: sidebar hidden, print sheet shown", side_disp == "none" and root_disp == "block",
                  f"sidebar={side_disp} printRoot={root_disp}")
            ctx.close()

            # Mobile unchanged: transparent wrapper, sticky top bar + grid nav.
            ctx = browser.new_context(viewport={"width": 390, "height": 844})
            mob = ctx.new_page()
            mob.on("pageerror", lambda e: errors.append(str(e)))
            mob.goto("http://localhost:8160/", wait_until="networkidle")
            mob.wait_for_selector("#view h1")
            mob.wait_for_timeout(300)
            side_disp = mob.evaluate("() => getComputedStyle(document.querySelector('.sidebar')).display")
            top_pos = mob.evaluate("() => getComputedStyle(document.querySelector('.topbar')).position")
            nav_disp = mob.evaluate("() => getComputedStyle(document.querySelector('.mainnav')).display")
            mbtns = nav_rects(mob)
            m_overflow = mob.evaluate(
                "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
            )
            same_row = len(mbtns) == 6 and all(
                abs(mbtns[i]["top"] - mbtns[0]["top"]) < 2 for i in range(3)
            ) and mbtns[3]["top"] > mbtns[0]["bottom"] - 2
            check("mobile: layout unchanged (contents wrapper, sticky bar, 3x2 grid nav)",
                  side_disp == "contents" and top_pos == "sticky" and nav_disp == "grid"
                  and same_row and m_overflow <= 1,
                  f"sidebar={side_disp} topbar={top_pos} nav={nav_disp} overflow={m_overflow}")
            mob.click('[data-action="nav"][data-view="settings"]')
            mob.wait_for_selector("#sync-form")
            check("mobile: nav still navigates", True)
            ctx.close()

            check("no uncaught page errors", not errors, "; ".join(errors[:3]))
            browser.close()
    finally:
        server.terminate()

    print("\nRESULT:", "ALL PASS" if not FAILURES else f"{len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1 if FAILURES else 0)


if __name__ == "__main__":
    main()
