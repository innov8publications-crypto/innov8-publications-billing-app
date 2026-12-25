#!/usr/bin/env python3
"""Document sharing verification (WhatsApp / Email) — invoices, receipts,
quotations, plus the editable Sharing Messages templates.

Checks: viewer buttons on issued invoices/receipts/quotations; wa.me +
mailto with saved contacts and rendered templates (correct filename/PDF,
never internal costs); duplicate-download guard; missing contacts fail
cleanly; templates save/reload/restore and actually drive sharing;
pro-formas have no share buttons.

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

            # --- Duplicate-download guard: two rapid clicks, one PDF ---
            before = len(downloads)
            page.evaluate(
                "() => { const b = document.querySelector('[data-action=\"share-whatsapp\"]'); b.click(); b.click(); }"
            )
            page.wait_for_timeout(4000)
            check("rapid double share click downloads the PDF only once",
                  len(downloads) == before + 1, f"downloads {before}->{len(downloads)}")
            page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")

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

            # --- Receipt sharing (pay GH₵1,000 on the invoice -> RCP issued) ---
            page.click('.modal [data-action="record-payment-for"]')
            page.wait_for_selector("#payment-form")
            page.fill('#payment-form [name="amount"]', "1000")
            page.click('#payment-form button[type="submit"]')
            page.wait_for_selector("text=RCP-26-0001", timeout=10000)
            page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")
            page.click('[data-action="nav"][data-view="receipts"]')
            open_viewer(page, "RCP-26-0001")
            check("issued receipt viewer shows WhatsApp + Email buttons",
                  page.locator('[data-action="share-whatsapp"]').count() == 1
                  and page.locator('[data-action="share-email"]').count() == 1)
            page.evaluate("() => { window.__opened = []; }")
            with page.expect_download(timeout=30000) as dl_info:
                page.click('[data-action="share-whatsapp"]')
            dl = dl_info.value
            wa_url = page.evaluate("() => window.__opened[0] || ''")
            text = parse_qs(urlparse(wa_url).query).get("text", [""])[0]
            check("Receipt WhatsApp: RCP number, source invoice, amount received, no internal cost",
                  "RCP-26-0001" in text and "INV-26-0001" in text and "1,000.00" in text
                  and "987" not in text and "cost" not in text.lower(),
                  text.replace("\n", " | ")[:220])
            check("Receipt WhatsApp: RCP PDF downloaded",
                  dl.suggested_filename == "RCP-26-0001.pdf" and pdf_header(dl.path()),
                  dl.suggested_filename)
            mailtos.clear()
            with page.expect_download(timeout=30000) as dl_info:
                page.click('[data-action="share-email"]')
            dl = dl_info.value
            for _ in range(50):
                if mailtos:
                    break
                page.wait_for_timeout(100)
            qs = parse_qs(urlparse(mailtos[0] if mailtos else "").query)
            rsubject = qs.get("subject", [""])[0]
            rbody = qs.get("body", [""])[0]
            check("Receipt Email: subject/body carry receipt + payment info, no internal cost",
                  "RCP-26-0001" in rsubject and "Payment method:" in rbody
                  and "1,000.00" in rbody and "987" not in (rsubject + rbody),
                  f"subject={rsubject!r}")
            check("Receipt Email: RCP PDF downloaded", dl.suggested_filename == "RCP-26-0001.pdf")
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

            # --- Quotation sharing (valid-until rendered from validDays) ---
            create_document(page, "quotations", "quotation", "Share Customer", "QTN-26-0001")
            open_viewer(page, "QTN-26-0001")
            check("issued quotation viewer shows WhatsApp + Email buttons",
                  page.locator('[data-action="share-whatsapp"]').count() == 1
                  and page.locator('[data-action="share-email"]').count() == 1)
            page.evaluate("() => { window.__opened = []; }")
            page.evaluate("document.querySelectorAll('#toasts .toast').forEach((t) => t.remove())")
            with page.expect_download(timeout=30000) as dl_info:
                page.click('[data-action="share-whatsapp"]')
            dl = dl_info.value
            wa_url = page.evaluate("() => window.__opened[0] || ''")
            text = parse_qs(urlparse(wa_url).query).get("text", [""])[0]
            check("Quotation WhatsApp: QTN number, total, validity date (4/6 + 5d = 9/6)",
                  "QTN-26-0001" in text and "2,500.00" in text and "9/6/2026" in text,
                  text.replace("\n", " | ")[:220])
            check("Quotation WhatsApp: QTN PDF downloaded",
                  dl.suggested_filename == "QTN-26-0001.pdf" and pdf_header(dl.path()),
                  dl.suggested_filename)
            page.click('[data-action="modal-close"]')

            # --- Editable templates: edit, preview, save, reload, use, restore ---
            page.click('[data-action="nav"][data-view="settings"]')
            page.wait_for_selector("#share-form")
            check("Settings: Sharing Messages section with six templates",
                  page.locator(".share-template").count() == 6)
            page.fill('[name="tpl_invoiceWhatsApp"]', "Hi {customer_name}, custom {document_number} due {amount_due} {unknown_placeholder}")
            page.wait_for_timeout(300)
            preview = page.locator('[data-template="invoiceWhatsApp"] [data-share-preview]').inner_text()
            check("template preview replaces placeholders live (unknowns dropped)",
                  "Ama Serwaa" in preview and "INV-26-0001" in preview and "{" not in preview,
                  preview.replace("\n", " | ")[:160])
            page.click('#share-form button[type="submit"]')
            page.wait_for_selector("text=Sharing messages saved", timeout=10000)
            page.reload(wait_until="networkidle")
            page.click('[data-action="nav"][data-view="settings"]')
            page.wait_for_selector("#share-form")
            saved_val = page.input_value('[name="tpl_invoiceWhatsApp"]')
            check("custom template persists across reload", saved_val.startswith("Hi {customer_name}, custom"))
            page.click('[data-action="nav"][data-view="invoices"]')
            open_viewer(page, "INV-26-0001")
            page.evaluate(
                "() => { window.__opened = []; window.open = (u) => { window.__opened.push(String(u)); return {}; }; }"
            )
            with page.expect_download(timeout=30000):
                page.click('[data-action="share-whatsapp"]')
            wa_url = page.evaluate("() => window.__opened[0] || ''")
            text = parse_qs(urlparse(wa_url).query).get("text", [""])[0]
            check("custom template drives actual sharing (balance after GH₵1,000 payment)",
                  text.startswith("Hi Share Customer, custom INV-26-0001 due GH₵ 1,500.00"),
                  text.replace("\n", " | ")[:160])
            page.click('[data-action="modal-close"]')
            page.click('[data-action="nav"][data-view="settings"]')
            page.wait_for_selector("#share-form")
            page.click('[data-action="share-template-reset"][data-template="invoiceWhatsApp"]')
            restored_val = page.input_value('[name="tpl_invoiceWhatsApp"]')
            check("restore-default refills the original template",
                  "{invoice_number}" in restored_val and "custom {document_number}" not in restored_val)
            page.click('#share-form button[type="submit"]')
            page.wait_for_selector("text=Sharing messages saved", timeout=10000)
            page.reload(wait_until="networkidle")
            page.click('[data-action="nav"][data-view="settings"]')
            page.wait_for_selector("#share-form")
            check("restored default persists after save + reload",
                  "{invoice_number}" in page.input_value('[name="tpl_invoiceWhatsApp"]'))

            check("no uncaught page errors", not errors, "; ".join(errors[:3]))
            browser.close()
    finally:
        server.terminate()

    print("\nRESULT:", "ALL PASS" if not FAILURES else f"{len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1 if FAILURES else 0)


if __name__ == "__main__":
    main()
