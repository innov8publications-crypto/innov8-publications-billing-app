# INNOV8 BILLING

Offline-first invoicing & receipt management for **Innov8 Publications**, Accra, Ghana.
Installable PWA for Windows 11 and Android. No login. No paid services. No backend server.

## Run it (development)

```bash
cd innov8-billing
python3 -m http.server 8000
# open http://localhost:8000  (must be served over http(s) — file:// blocks modules & service workers)
```

## Install

* **Windows 11:** open in Chrome/Edge → address-bar install icon → *Install INNOV8 BILLING*.
* **Android:** Chrome → ⋮ → *Add to Home screen* / *Install app*.

The app then works with no connection. Data lives in IndexedDB on the device.

## What works now (v1.0.0 — Stage 2 release)

* Five document types — Invoice, Receipt, Quotation, Pro-forma Invoice, Credit Note
* Automatic numbering on issue: `INV-26-0001`, `RCP-26-0001`, `QTN-26-0001`, `PFI-26-0001`, `CN-26-0001` (never reused)
* Customers with bill-to snapshot frozen at issue time
* Partial / full payments, derived Unpaid → Partially Paid → Paid, overpayment protection, optional auto-receipt
* Dashboard: outstanding, received this month, open quotations, overdue
* Print / PDF in the house style from the reference invoice (original logo preserved exactly)
* JSON backup export / merge-import (offline disaster recovery)
* Google Drive sync engine (private `appDataFolder` only) — needs a free Google OAuth Client ID in **Settings** (see `ARCHITECTURE.md` §8)

## Tests

```bash
node --test tests/                       # money, numbering, sync-merge unit tests
python3 tests/e2e.py                     # Playwright browser test (IndexedDB, issue, payment, print sheet)
```

## Project layout

```
index.html  manifest.webmanifest  sw.js
css/app.css                 app UI + A4 document template styles
js/app.js                   views & routing
js/store.js                 IndexedDB domain services (customers, documents, payments, issuing)
js/db.js                    IndexedDB promise wrapper
js/docTemplate.js           print/PDF document template (house style)
js/pdf.js                   print dialog + vendored html2canvas/jsPDF download
js/sync.js                  Drive appDataFolder sync + last-writer-wins merge
js/backup.js                JSON export/import
js/core/money.js            GHS maths (unit-tested)
js/core/numbering.js        prefixes & sequence format (unit-tested)
assets/logo.png             original logo — rectangular crop only, pixels untouched
assets/header-original.jpg  byte-for-byte copy of the banner embedded in the sample PDF
libs/                       vendored jsPDF + html2canvas (no runtime CDN dependency)
ARCHITECTURE.md             design, sync model, limitations, roadmap
```

## Business details (editable in Settings)

Innov8 Publications · North Kaneshie, Accra · +233 247 453547 · +233 208 662363 ·
innov8.publications@gmail.com · MoMo Merchant ID 735005 · Other Networks 0530505377.
Currency GHS · VAT not registered.
