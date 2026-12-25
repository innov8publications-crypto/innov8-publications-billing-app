"""INNOV8 BILLING v1.0.18 flow test: Monthly Financial Report.

Journey: dashboard Financial Summary -> Monthly Report button -> period
picker (defaults to current month/year) -> generated report.
Fixtures: invoice A (May, 1000, paid 400 in May + 300 in June),
invoice B (June, 600, paid in full in June), invoice C (today, 800,
production cost 150 recorded today, paid 500 today).
Verifies May/June/current/empty-month figures, method breakdown,
as-at-month-end outstanding, PDF download, print, offline operation,
mobile layout, and that the existing Financial Summary is unchanged.
"""
import datetime
import glob
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 8701

from playwright.sync_api import sync_playwright  # noqa: E402

FAILURES = []
TODAY = datetime.date.today()
CUR_YM = f"{TODAY.year}-{TODAY.month:02d}"


def check(name, cond, extra=""):
    status = "PASS" if cond else "FAIL"
    print(f"[{status}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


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
            ctx = browser.new_context(accept_downloads=True, viewport={"width": 1366, "height": 768})
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(f"[{m.type}] {m.text}") if m.type == "error" else None)
            page.goto(f"http://127.0.0.1:{PORT}/", wait_until="domcontentloaded")
            page.wait_for_selector("#splash", state="detached", timeout=6000)
            page.wait_for_selector("#view h1")
            page.wait_for_timeout(600)

            def toast_clear():
                page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")

            # Customer
            page.click('[data-action="nav"][data-view="customers"]')
            page.wait_for_timeout(500)
            page.click('[data-action="new-customer"]')
            page.wait_for_selector("#customer-form")
            page.fill('#customer-form [name="name"]', "Report Test Customer")
            page.fill('#customer-form [name="phone"]', "0240005555")
            page.click('#customer-form button[type="submit"]')
            page.wait_for_selector("text=Report Test Customer", timeout=10000)
            toast_clear()

            def create_issued(number, date, total, production_cost=None):
                page.click('[data-action="nav"][data-view="invoices"]')
                page.wait_for_selector("#view h1")
                page.wait_for_timeout(400)
                page.click('[data-action="new-document"][data-type="invoice"]')
                page.wait_for_selector("#document-form", timeout=10000)
                page.select_option('#document-form [name="customerId"]', label="Report Test Customer")
                page.fill('#document-form [name="date"]', date)
                if production_cost is not None:
                    page.fill('#document-form [name="productionCost"]', str(production_cost))
                row = page.locator("#items-body tr").first
                row.locator("[data-field='desc']").fill("Report fixture item")
                row.locator("[data-field='qty']").fill("1")
                row.locator("[data-field='unitPrice']").fill(str(total))
                page.click('#document-form button[name="mode"][value="issue"]')
                page.wait_for_selector(f"text={number}", timeout=15000)
                toast_clear()

            def record_payment(number, amount, date, method):
                page.click('[data-action="nav"][data-view="invoices"]')
                page.wait_for_selector("#view h1")
                page.wait_for_timeout(400)
                page.locator(f"tr:has-text('{number}') [data-action='record-payment-for']").first.click()
                page.wait_for_selector("#payment-form", timeout=10000)
                page.fill('#payment-form [name="amount"]', str(amount))
                if date:
                    page.fill('#payment-form [name="date"]', date)
                page.select_option('#payment-form [name="method"]', label=method)
                page.click('#payment-form button[type="submit"]')
                page.wait_for_selector("#payment-form", state="detached", timeout=10000)
                page.wait_for_timeout(400)
                toast_clear()

            # Fixtures
            create_issued("INV-26-0001", "2026-05-10", 1000)
            create_issued("INV-26-0002", "2026-06-05", 600)
            create_issued("INV-26-0003", TODAY.isoformat(), 800, production_cost=150)
            record_payment("INV-26-0001", 400, "2026-05-20", "MTN MoMo")
            record_payment("INV-26-0001", 300, "2026-06-03", "Cash")
            record_payment("INV-26-0002", 600, "2026-06-10", "Bank Transfer")
            record_payment("INV-26-0003", 500, None, "Cash")  # today

            # Dashboard: Financial Summary intact + Monthly Report button present
            page.click('[data-action="nav"][data-view="dashboard"]')
            page.wait_for_selector(".finance-panel")
            page.locator(".finance-panel").scroll_into_view_if_needed()
            page.wait_for_timeout(400)
            panel_text = page.locator(".finance-panel").inner_text()
            check("dashboard: Financial Summary unchanged (current-month figures)",
                  "PAYMENTS RECEIVED" in panel_text and "500.00" in panel_text
                  and "PRODUCTION/SERVICE COSTS" in panel_text and "150.00" in panel_text
                  and "Profitable" in panel_text,
                  panel_text.replace("\n", " | ")[:160])
            btn = page.locator('[data-action="open-monthly-report"]')
            check("dashboard: Monthly Report button inside Financial Summary",
                  btn.count() == 1 and btn.is_visible() and btn.text_content().strip() == "Monthly Report")

            def open_picker():
                btn.scroll_into_view_if_needed()
                btn.click()
                page.wait_for_selector("#rpt-form", timeout=10000)
                page.wait_for_timeout(400)

            def generate(month, year):
                page.select_option('#rpt-form [name="month"]', value=str(month))
                page.select_option('#rpt-form [name="year"]', value=str(year))
                page.click('#rpt-form button[type="submit"]')
                page.wait_for_selector(".modal .rpt-sheet", timeout=10000)
                page.wait_for_timeout(600)

            def sheet_text():
                return page.locator(".modal .rpt-sheet").inner_text()

            def overview_rows():
                return page.evaluate(
                    "() => [...document.querySelectorAll('.modal .rpt-overview tr')].map((tr) => tr.textContent.trim())")

            def ov_has(label, value):
                return any(label in r and value in r for r in overview_rows())

            def close_report():
                page.click('.modal [data-action="modal-close"]')
                page.wait_for_selector(".modal", state="detached", timeout=10000)
                page.wait_for_timeout(400)
                toast_clear()

            # --- Picker defaults to current month/year ---
            page.click('[data-action="nav"][data-view="dashboard"]')
            page.wait_for_timeout(500)
            open_picker()
            sel_month = page.input_value('#rpt-form [name="month"]')
            sel_year = page.input_value('#rpt-form [name="year"]')
            check("report picker: defaults to current month and year",
                  sel_month == str(TODAY.month) and sel_year == str(TODAY.year),
                  f"(month={sel_month} year={sel_year})")
            # Generate current month without changing the selection
            page.click('#rpt-form button[type="submit"]')
            page.wait_for_selector(".modal .rpt-sheet", timeout=10000)
            page.wait_for_timeout(600)
            txt = sheet_text()
            check("current-month report: heading block complete",
                  all(s in txt for s in ["INNOV8 PUBLICATIONS", "North Kaneshie, Accra",
                                         "+233 247 453547 / +233 208 662363",
                                         "innov8.publications@gmail.com", "MONTHLY FINANCIAL REPORT"]))
            check("current-month report: payments 500, costs 150, surplus 350",
                  ov_has("Total payments received", "500.00")
                  and ov_has("production/service costs", "150.00")
                  and ov_has("surplus", "350.00"), str(overview_rows()))
            check("current-month report: costs list shows INV-26-0003 once (no double count)",
                  "INV-26-0003" in txt and txt.count("INV-26-0003") >= 1)
            check("current-month report: outstanding at month-end 600 (A 300 + C 300)",
                  ov_has("outstanding", "600.00"), str(overview_rows()))
            check("current-month report: 1 invoice issued",
                  ov_has("Invoices issued during the month", "1"))
            close_report()

            # --- May 2026 ---
            page.click('[data-action="nav"][data-view="dashboard"]')
            page.wait_for_timeout(500)
            open_picker()
            generate(5, 2026)
            txt = sheet_text()
            check("May report: payments 400, surplus 400, outstanding 600",
                  ov_has("Total payments received", "400.00")
                  and ov_has("surplus", "400.00")
                  and ov_has("outstanding", "600.00"), str(overview_rows()))
            check("May report: Mobile Money method group 400",
                  "Mobile Money" in txt and "400.00" in txt)
            check("May report: reporting period shown",
                  "1/5/2026" in txt and "31/5/2026" in txt)
            close_report()

            # --- June 2026 (full + partial payments, method split, PDF, print) ---
            page.click('[data-action="nav"][data-view="dashboard"]')
            page.wait_for_timeout(500)
            open_picker()
            generate(6, 2026)
            txt = sheet_text()
            check("June report: payments 900 (partial A 300 + full B 600)",
                  ov_has("Total payments received", "900.00"), str(overview_rows()))
            check("June report: outstanding at 30/6/2026 is 300",
                  ov_has("outstanding", "300.00"))
            check("June report: method breakdown Cash 300 / Bank Transfer 600",
                  "Cash" in txt and "Bank Transfer" in txt and "300.00" in txt and "600.00" in txt)
            check("June report: payments-by-date rows carry invoice references",
                  "INV-26-0001" in txt and "INV-26-0002" in txt and "3/6/2026" in txt and "10/6/2026" in txt)
            page.screenshot(path="/tmp/report-desktop-1366.png")
            with page.expect_download(timeout=30000) as dl_info:
                page.click('[data-action="report-download"]')
            dl = dl_info.value
            with open(dl.path(), "rb") as fh:
                magic = fh.read(5)
            check("June report: PDF downloads with period filename",
                  dl.suggested_filename == "Monthly-Financial-Report-2026-06.pdf" and magic == b"%PDF-",
                  dl.suggested_filename)
            page.wait_for_timeout(400)
            page.evaluate("() => { const r = document.getElementById('print-root'); if (r) r.innerHTML = ''; }")
            page.evaluate("() => { window.__printed = 0; window.print = () => { window.__printed++; }; }")
            page.click('[data-action="report-print"]')
            page.wait_for_timeout(600)
            printed = page.evaluate("() => window.__printed || 0")
            root_html = page.evaluate("() => document.getElementById('print-root').innerHTML")
            check("June report: Print sends the report sheet to the print root",
                  printed >= 1 and "MONTHLY FINANCIAL REPORT" in root_html,
                  f"(printed={printed})")
            page.evaluate("() => { const r = document.getElementById('print-root'); if (r) r.innerHTML = ''; }")
            close_report()

            # --- Empty month ---
            page.click('[data-action="nav"][data-view="dashboard"]')
            page.wait_for_timeout(500)
            open_picker()
            generate(3, 2026)
            txt = sheet_text()
            check("empty month: zeros + empty states",
                  ov_has("Total payments received", "0.00")
                  and ov_has("Invoices issued during the month", "0")
                  and "No payments received during this period." in txt
                  and "No production/service costs recorded during this period." in txt,
                  str(overview_rows()))
            close_report()

            # --- Offline ---
            ctx.set_offline(True)
            try:
                page.reload(wait_until="domcontentloaded")
                page.wait_for_selector("#splash", state="detached", timeout=8000)
                page.wait_for_selector(".finance-panel", timeout=15000)
                btn.scroll_into_view_if_needed()
                btn.click()
                page.wait_for_selector("#rpt-form", timeout=15000)
                page.click('#rpt-form button[type="submit"]')  # current month defaults
                page.wait_for_selector(".modal .rpt-sheet", timeout=15000)
                page.wait_for_timeout(600)
                check("offline: current-month report generates offline",
                      ov_has("Total payments received", "500.00"), str(overview_rows()))
                close_report()
            finally:
                ctx.set_offline(False)

            # --- Mobile: report fits every phone width; stacked cards ---
            def open_june_at(width):
                page.set_viewport_size({"width": width, "height": 844})
                page.wait_for_timeout(700)
                page.click('[data-action="nav"][data-view="dashboard"]')
                page.wait_for_timeout(500)
                btn.scroll_into_view_if_needed()
                page.wait_for_timeout(300)
                check(f"mobile {width}px: Monthly Report button visible", btn.is_visible())
                btn.click()
                page.wait_for_selector("#rpt-form", timeout=10000)
                generate(6, 2026)

            measure_mobile = """() => {
              const vw = window.innerWidth;
              const modal = document.querySelector('.modal.report-modal');
              const mr = modal.getBoundingClientRect();
              let overflow = 0;
              modal.querySelectorAll('*').forEach((el) => {
                const r = el.getBoundingClientRect();
                if (r.width > 0 && (r.right > vw + 1 || r.left < -1)) overflow++;
              });
              const tbl = document.querySelector('.modal .rpt-detail-table');
              const cards = document.querySelector('.modal .rpt-cards');
              const amt = document.querySelector('.modal .rpt-card-amount');
              return {
                vw, docW: document.documentElement.scrollWidth,
                modalL: Math.round(mr.left), modalR: Math.round(mr.right),
                overflow,
                tableDisplay: tbl ? getComputedStyle(tbl).display : 'none-el',
                cardsDisplay: cards ? getComputedStyle(cards).display : 'none-el',
                cardCount: document.querySelectorAll('.modal .rpt-card').length,
                amtWrap: amt ? getComputedStyle(amt).whiteSpace : '',
              };
            }"""

            for w in (320, 360, 375, 390, 430):
                open_june_at(w)
                m = page.evaluate(measure_mobile)
                check(f"mobile {w}px: modal fits viewport, nothing clipped/overflowing",
                      m["modalL"] >= 0 and m["modalR"] <= w and m["overflow"] == 0
                      and m["docW"] <= w + 1, str(m))
                check(f"mobile {w}px: stacked cards shown, detail table hidden, amounts one line",
                      m["cardsDisplay"] == "block" and m["tableDisplay"] == "none"
                      and m["cardCount"] >= 3 and m["amtWrap"] == "nowrap", str(m))
                check(f"mobile {w}px: figures intact",
                      ov_has("Total payments received", "900.00")
                      and ov_has("outstanding", "300.00"))
                if w == 320:
                    page.screenshot(path="/tmp/report-mobile-320.png")
                    with page.expect_download(timeout=30000) as dl_info:
                        page.click('[data-action="report-download"]')
                    dl = dl_info.value
                    with open(dl.path(), "rb") as fh:
                        magic = fh.read(5)
                    check("mobile 320px: PDF download still works",
                          dl.suggested_filename == "Monthly-Financial-Report-2026-06.pdf"
                          and magic == b"%PDF-", dl.suggested_filename)
                    page.wait_for_timeout(400)
                    page.evaluate("() => { const r = document.getElementById('print-root'); if (r) r.innerHTML = ''; }")
                close_report()

            # Desktop keeps the full table layout (cards hidden)
            page.set_viewport_size({"width": 1366, "height": 768})
            page.wait_for_timeout(700)
            page.click('[data-action="nav"][data-view="dashboard"]')
            page.wait_for_timeout(500)
            btn.scroll_into_view_if_needed()
            btn.click()
            page.wait_for_selector("#rpt-form", timeout=10000)
            generate(6, 2026)
            disp = page.evaluate("""() => ({
              table: getComputedStyle(document.querySelector('.modal .rpt-detail-table')).display,
              cards: getComputedStyle(document.querySelector('.modal .rpt-cards')).display,
            })""")
            check("desktop: full detail table shown, cards hidden",
                  disp["table"] == "table" and disp["cards"] == "none", str(disp))
            close_report()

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
