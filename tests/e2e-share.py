#!/usr/bin/env python3
"""Invoice sharing verification (WhatsApp / Email) — invoices only.

Checks: viewer shows both buttons on an issued invoice only; WhatsApp opens
wa.me with the customer's saved number and a message containing invoice
number/total/amount due/customer (never the internal production cost) and
downloads the invoice PDF; Email opens a mailto: with saved recipient,
subject and body and downloads the PDF; missing phone/email fails cleanly
with no download; quotations have no share buttons.

Run: python3 tests/e2e-share.py
"""
import glob
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
from playwright.sync_api import sync_playwright  # noqa: E402

FAILURES = []
PORT = 8163


def check(name, cond, extra=""):
    print(("PASS" if cond else "FAIL"), "-", name, extra, flush=True)
    if not cond:
        FAILURES.append(name)


def create_customer(page, name, phone="", email=""):
    page.click('[data-action="nav"][data-view="customers"]')
    page.click('[data-action="new-customer"]')
    page.wait_for_selector("#customer-form")
    page.fill('#customer-form [name="name"]', name)
    if phone:
        page.fill('#customer-form [name="phone"]', phone)
    if email:
        page.fill('#customer-form [name="email"]', email)
    page.click('#customer-form button[type="submit"]')
    page.wait_for_selector(f"text={name}")
    page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")


def create_document(page, view, dtype, customer_label, number):
    page.click(f'[data-action="nav"][data-view="{view}"]')
    page.wait_for_selector("#view h1")
    page.click(f'[data-action="new-document"][data-type="{dtype}"]')
    page.wait_for_selector("#document-form")
    page.select_option('#document-form [name="customerId"]', label=customer_label)
    page.fill('#document-form [name="date"]', "2026-06-04")
    row = page.query_selector("#items-body tr")
    row.query_selector("[data-field='desc']").fill("Design work")
    row.query_selector("[data-field='qty']").fill("10")
    row.query_selector("[data-field='unitPrice']").fill("250")
    page.click('#document-form button[name="mode"][value="issue"]')
    page.wait_for_selector(f"text={number}", timeout=10000)
    page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")


def open_viewer(page, number):
    page.locator(f"tr:has-text('{number}') [data-action='open-document']").first.click()
    page.wait_for_selector(".viewer-scroll .doc-page")
    page.wait_for_timeout(300)


def pdf_header(path):
    with open(path, "rb") as fh:
        return fh.read(5) == b"%PDF-"


def main():
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(PORT), "--directory", str(ROOT)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(1.2)
    errors = []
    mailtos = []
    downloads = []
    try:
        with sync_playwright() as p:
            exe = glob.glob("/opt/playwright/browsers/chromium-*/chrome-linux64/chrome")
            browser = p.chromium.launch(executable_path=exe[0] if exe else None, headless=True)
            ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda r: mailtos.append(r.url) if r.url.startswith("mailto:") else None)
            page.on("download", lambda d: downloads.append(d.suggested_filename))
            page.goto(f"http://localhost:{PORT}/", wait_until="networkidle")
            page.wait_for_selector("#view h1")

            create_customer(page, "Share Customer", "+233 24 745 3547", "share@example.com")
            create_document(page, "invoices", "invoice", "Share Customer", "INV-26-0001")
            open_viewer(page, "INV-26-0001")

            check("issued invoice viewer shows WhatsApp + Email buttons",
                  page.locator('[data-action="share-whatsapp"]').count() == 1
                  and page.locator('[data-action="share-email"]').count() == 1)

            # Record a distinctive internal cost; it must never be shared.
            page.click('[data-action="edit-production-cost"]')
            page.wait_for_selector("#production-cost-form")
            page.fill('#production-cost-form [name="productionCost"]', "987654")
            page.click('#production-cost-form button[type="submit"]')
            page.wait_for_selector('[data-action="share-whatsapp"]')
            page.wait_for_timeout(300)

            # --- WhatsApp ---
            page.evaluate(
                "() => { window.__opened = []; window.open = (u) => { window.__opened.push(String(u)); return {}; }; }"
            )
            page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")
            with page.expect_download(timeout=30000) as dl_info:
                page.click('[data-action="share-whatsapp"]')
            dl = dl_info.value
            saved = dl.path()
            opened = page.evaluate("() => window.__opened")
            wa_url = opened[0] if opened else ""
            text = parse_qs(urlparse(wa_url).query).get("text", [""])[0]
            check("WhatsApp: opens wa.me with saved number normalised",
                  wa_url.startswith("https://wa.me/233247453547?text="), wa_url[:80])
            check("WhatsApp: message has number/customer/total/amount due, no internal cost",
                  "INV-26-0001" in text and "Share Customer" in text
                  and "2,500.00" in text and "Amount due" in text
                  and "987" not in text and "cost" not in text.lower() and "profit" not in text.lower(),
                  text.replace("\n", " | ")[:220])
            check("WhatsApp: invoice PDF downloaded for attachment",
                  dl.suggested_filename == "INV-26-0001.pdf" and pdf_header(saved),
                  dl.suggested_filename)
            page.wait_for_selector("text=Attach it in WhatsApp", timeout=10000)
            check("WhatsApp: attach-instruction toast shown", True)

            # --- Email ---
            mailtos.clear()
            page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")
            with page.expect_download(timeout=30000) as dl_info:
                page.click('[data-action="share-email"]')
            dl = dl_info.value
            for _ in range(50):
                if mailtos:
                    break
                page.wait_for_timeout(100)
            mail_url = mailtos[0] if mailtos else ""
            parsed = urlparse(mail_url)
            qs = parse_qs(parsed.query)
            subject = qs.get("subject", [""])[0]
            body = qs.get("body", [""])[0]
            check("Email: mailto opens with saved recipient",
                  unquote(parsed.path) == "share@example.com", mail_url[:120])
            check("Email: subject/body have invoice number, amount due, customer; no internal cost",
                  "INV-26-0001" in subject and "2,500.00" in subject and "Share Customer" in body
                  and "Amount due" in body and "987" not in (subject + body)
                  and "cost" not in body.lower() and "profit" not in body.lower(),
                  f"subject={subject!r}")
            check("Email: invoice PDF downloaded for attachment",
                  dl.suggested_filename == "INV-26-0001.pdf" and pdf_header(dl.path()),
                  dl.suggested_filename)
            page.wait_for_selector("text=Attach it in your email", timeout=10000)
            check("Email: attach-instruction toast shown", True)
            page.click('[data-action="modal-close"]')

            # --- Missing contact details fail cleanly, no PDF download ---
            create_customer(page, "No Contact Ltd")
            create_document(page, "invoices", "invoice", "No Contact Ltd", "INV-26-0002")
            open_viewer(page, "INV-26-0002")
            before = len(downloads)
            page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")
            page.click('[data-action="share-whatsapp"]')
            page.wait_for_selector("text=No valid WhatsApp number", timeout=10000)
            page.click('[data-action="share-email"]')
            page.wait_for_selector("text=No valid email", timeout=10000)
            page.wait_for_timeout(800)
            check("missing phone/email: clean error, no download attempted", len(downloads) == before,
                  f"downloads {before}->{len(downloads)}")
            page.click('[data-action="modal-close"]')

            # --- Invoices only: quotations have no share buttons ---
            create_document(page, "quotations", "quotation", "Share Customer", "QTN-26-0001")
            open_viewer(page, "QTN-26-0001")
            check("quotation viewer has no share buttons (invoices only)",
                  page.locator('[data-action="share-whatsapp"]').count() == 0
                  and page.locator('[data-action="share-email"]').count() == 0
                  and page.locator('[data-action="download-pdf"]').count() == 1)

            check("no uncaught page errors", not errors, "; ".join(errors[:3]))
            browser.close()
    finally:
        server.terminate()

    print("\nRESULT:", "ALL PASS" if not FAILURES else f"{len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1 if FAILURES else 0)


if __name__ == "__main__":
    main()
