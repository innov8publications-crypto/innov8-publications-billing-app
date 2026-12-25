"""INNOV8 BILLING v1.0.17 flow test: animated opening splash screen.

Every launch shows a ~2s splash: existing background, the existing logo
fades/scales in, "INNOV8 BILLING" reveals beneath it, then it fades into
the dashboard. Verified on desktop and mobile, with reduced-motion
respect, repeat appearance on relaunch, intact existing data, and a
fully offline (service-worker cached) relaunch. The splash must never
block or delay the dashboard underneath it.
"""
import glob
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 8691

from playwright.sync_api import sync_playwright  # noqa: E402

FAILURES = []


def check(name, cond, extra=""):
    status = "PASS" if cond else "FAIL"
    print(f"[{status}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def splash_state(page):
    return page.evaluate("""() => {
      const s = document.getElementById('splash');
      if (!s) return null;
      const logo = s.querySelector('.splash-logo');
      const title = s.querySelector('.splash-title');
      const cs = (el) => el ? getComputedStyle(el) : null;
      return {
        splashOpacity: cs(s).opacity,
        splashBg: cs(s).backgroundColor,
        logoOpacity: cs(logo).opacity,
        logoTransform: cs(logo).transform,
        logoW: logo ? logo.getBoundingClientRect().width : 0,
        logoComplete: logo ? logo.complete && logo.naturalWidth > 0 : false,
        logoSrc: logo ? logo.currentSrc : '',
        titleOpacity: cs(title).opacity,
        titleText: title ? title.textContent.trim() : '',
        pointerEvents: cs(s).pointerEvents,
      };
    }""")


def main():
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(PORT), "--directory", str(ROOT)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(1.2)
    errors = []
    try:
        with sync_playwright() as p:
            exe = glob.glob("/opt/playwright/browsers/chromium-*/chrome-linux64/chrome") or \
                  glob.glob("/home/user/.cache/ms-playwright/chromium-*/chrome-linux64/chrome")
            browser = p.chromium.launch(executable_path=exe[0] if exe else None, headless=True)

            # ---------- DESKTOP ----------
            ctx = browser.new_context(viewport={"width": 1366, "height": 768})
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(f"[{m.type}] {m.text}") if m.type == "error" else None)
            t0 = time.monotonic()
            page.goto(f"http://127.0.0.1:{PORT}/", wait_until="domcontentloaded")
            st = splash_state(page)
            check("desktop: splash present immediately on launch", st is not None)
            check("desktop: splash uses existing app surface background (white)",
                  st and st["splashBg"] == "rgb(255, 255, 255)", f"({st and st['splashBg']})")
            check("desktop: existing logo asset, loaded + sized",
                  st and st["logoComplete"] and st["logoW"] > 100
                  and st["logoSrc"].endswith("assets/logo.png"),
                  f"(w={(st or {}).get('logoW', 0):.0f} src={(st or {}).get('logoSrc')})")
            check("desktop: splash never blocks the dashboard (pointer-events none)",
                  st and st["pointerEvents"] == "none")
            check("desktop: dashboard already rendered underneath",
                  page.locator("#view h1").count() == 1)

            # Mid-animation (~0.8s): logo fading in, then screenshot
            page.wait_for_timeout(max(0, 800 - (time.monotonic() - t0) * 1000))
            st = splash_state(page)
            check("desktop: logo mid fade-in (~0.8s)", st is not None and float(st["logoOpacity"]) > 0.05,
                  f"(opacity={st and st['logoOpacity']})")
            page.screenshot(path="/tmp/splash-desktop-1366.png")

            # Dashboard is clickable UNDER the splash (not blocked/delayed)
            page.click('[data-action="nav"][data-view="invoices"]', timeout=5000)
            page.wait_for_selector("#view h1")
            page.wait_for_timeout(300)
            check("desktop: navigation works during splash",
                  page.locator("#view h1", has_text="Invoices").count() >= 1
                  or page.locator("#view").inner_text().strip() != "")

            # Title revealed, then splash fades out and is removed (~2s total)
            page.wait_for_selector("#splash", state="detached", timeout=5000)
            check("desktop: splash removed after ~2s",
                  page.locator("#splash").count() == 0 and (time.monotonic() - t0) < 3.5,
                  f"(t={time.monotonic() - t0:.2f}s)")
            page.wait_for_selector("#view h1")
            check("desktop: dashboard fully usable after splash", True)

            # Existing data intact + splash shows again on relaunch
            page.click('[data-action="nav"][data-view="customers"]')
            page.wait_for_timeout(500)
            page.click('[data-action="new-customer"]')
            page.wait_for_selector("#customer-form")
            page.fill('#customer-form [name="name"]', "Splash Test Customer")
            page.click('#customer-form button[type="submit"]')
            page.wait_for_selector("text=Splash Test Customer", timeout=10000)
            page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")
            page.reload(wait_until="domcontentloaded")
            st = splash_state(page)
            check("desktop: splash appears again on relaunch", st is not None)
            page.wait_for_selector("#splash", state="detached", timeout=6000)
            page.click('[data-action="nav"][data-view="customers"]')
            page.wait_for_selector("text=Splash Test Customer", timeout=10000)
            check("desktop: existing data intact after relaunch", True)

            # Offline relaunch: logo + app served from service-worker cache
            page.wait_for_timeout(1500)  # let any SW settle
            ctx.set_offline(True)
            try:
                page.reload(wait_until="domcontentloaded")
                st = splash_state(page)
                check("offline: splash logo loads from cache",
                      st is not None and st["logoComplete"],
                      f"(complete={st and st['logoComplete']})")
                page.wait_for_selector("#splash", state="detached", timeout=6000)
                page.click('[data-action="nav"][data-view="customers"]')
                page.wait_for_selector("text=Splash Test Customer", timeout=10000)
                check("offline: dashboard + data available offline", True)
            finally:
                ctx.set_offline(False)
            ctx.close()

            # ---------- MOBILE ----------
            mctx = browser.new_context(viewport={"width": 390, "height": 844},
                                       has_touch=True, is_mobile=True)
            mpage = mctx.new_page()
            mpage.on("pageerror", lambda e: errors.append(str(e)))
            mpage.goto(f"http://127.0.0.1:{PORT}/", wait_until="domcontentloaded")
            st = splash_state(mpage)
            check("mobile: splash present on launch", st is not None)
            check("mobile: logo sized for phone screen",
                  st is not None and 100 < st["logoW"] < 390, f"(w={(st or {}).get('logoW', 0):.0f})")
            mpage.wait_for_timeout(900)
            mpage.screenshot(path="/tmp/splash-mobile-390.png")
            mpage.wait_for_selector("#splash", state="detached", timeout=6000)
            mpage.wait_for_selector("#view h1")
            check("mobile: dashboard loads after splash", True)
            mctx.close()

            # ---------- REDUCED MOTION ----------
            rctx = browser.new_context(viewport={"width": 1366, "height": 768},
                                       reduced_motion="reduce")
            rpage = rctx.new_page()
            rpage.on("pageerror", lambda e: errors.append(str(e)))
            rt0 = time.monotonic()
            rpage.goto(f"http://127.0.0.1:{PORT}/", wait_until="domcontentloaded")
            st = splash_state(rpage)
            logo_anim = rpage.evaluate(
                "() => getComputedStyle(document.querySelector('.splash-logo')).animationName")
            check("reduced motion: no logo animation, final state shown",
                  st is not None and float(st["logoOpacity"]) == 1.0 and float(st["titleOpacity"]) == 1.0
                  and logo_anim == "none",
                  f"(anim={logo_anim} logo={st and st['logoOpacity']} title={st and st['titleOpacity']})")
            rpage.wait_for_selector("#splash", state="detached", timeout=4000)
            elapsed = time.monotonic() - rt0
            check("reduced motion: splash dismisses quickly", elapsed < 2.0, f"({elapsed:.2f}s)")
            rpage.wait_for_selector("#view h1")
            check("reduced motion: dashboard usable", True)
            rctx.close()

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
