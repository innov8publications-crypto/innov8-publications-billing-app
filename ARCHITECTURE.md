# INNOV8 BILLING — Technical Architecture

**Product:** INNOV8 BILLING — offline-first invoicing & receipt management for Innov8 Publications, Accra, Ghana.
**Currency:** GHS · **VAT:** not registered (no tax lines anywhere) · **Login:** none, by requirement.
**Targets:** Windows 11 (Chrome/Edge) and Android (Chrome) as an installable PWA. No paid hosting, no backend server.

---

## 1. Reference invoice analysis (source of truth for design)

Sample examined: `SACO FOLDER_INV 013.pdf` (1 page, created in Excel 2016, author "iNNOV8 Publications").

| Aspect | Finding |
|---|---|
| Header | A single photographic banner (1488×431 px JPEG embedded in the PDF): logo at left, vertical teal **ESTIMATE** bar, services + contacts at right. The banner itself is the artwork — the logo cannot be separated from it without touching pixels. |
| Document identity | Hybrid: header says **ESTIMATE**, the table header box says **Invoice**. The new app resolves this with a dynamic banner word per document type (INVOICE / RECEIPT / QUOTATION / PRO-FORMA INVOICE / CREDIT NOTE). |
| Bill-to block | `To:` customer name + location, `Attn:`, right-hand `No.:` / `Date:` (d/m/yyyy). |
| Items table | `QTY \| DESCRIPTION \| Unit Cost (GH ₵) \| Total Cost (GH ₵)`, grey header row (`#BFBFBF`), thin black gridlines, right-aligned numbers, dash for empty rows. Sample: `300 × 18.50 = 5,550.00`, `1 × 1,000.00`, total **6,550.00**. |
| Totals block | `Amount` / `TOTAL` / `Deposit` (blank) / `Bal` — i.e. deposit + balance tracking is already part of the house style. |
| Terms | Red bold-italic: *"PAYMENT TERMS: 80% deposit on order, balance to be paid on delivery. MONIES PAID ARE NOT REFUNDABLE"*. Quotation validity: **5 days** (small Calibri note). |
| Payment details | `MoMo: Innov8 Publications – Merchant ID: 735005` · `Other Networks – 0530505377`. |
| Footer | Signature line + *Manager*, then **THANK YOU FOR DOING BUSINESS WITH US.** |
| Typography | Mixed Office fonts (Georgia, Source Sans Pro, Calibri, Open Sans). New app uses Georgia for document headings and system sans elsewhere — zero web-font downloads, so printing works fully offline. |
| Brand colours | Teal banner `#07A3B9` (sampled from the banner), logo teal `#30B9C1`, dark slate `#333F4F`. |

### Logo handling (requirement: preserve EXACTLY)

* `assets/header-original.jpg` — byte-for-byte copy of the embedded banner JPEG. Never re-encoded.
* `assets/logo.png` — a **rectangular crop only** (x 145–450, y 60–382) around the logo's detected bounding box (x 160–434, y 72–370), saved as lossless PNG. No pixel values altered, no redraw, no recolouring.
* `assets/icons/*` — the same logo centred on white for PWA icons.
* The print template uses `logo.png` + HTML for the contact block, so each document type gets its own banner word while the logo stays untouched. The black-background signature JPEG was **not** reused (it would print as a black rectangle); the template keeps the signature line + "Manager" instead.

---

## 2. Architecture overview

```
┌─────────────────────────────────────────────────────────────┐
│  PWA shell (index.html + css/app.css) — no build step,       │
│  vanilla ES modules. Same files work on Windows & Android.  │
├─────────────────────────────────────────────────────────────┤
│  UI layer        js/app.js          views: Dashboard,        │
│                                    Documents, Customers,     │
│                                    Payments, Settings        │
│  Document render js/docTemplate.js  A4 print template        │
│                                    (house style above)       │
│  PDF             js/pdf.js          print dialog (primary)   │
│                                    + vendored html2canvas/   │
│                                      jsPDF (download PDF)    │
├─────────────────────────────────────────────────────────────┤
│  Domain (pure, unit-tested)                                 │
│    js/core/money.js      GHS maths, round-to-2dp, balances  │
│    js/core/numbering.js  INV-26-0001 prefixes, counters     │
│    js/sync.js            record merge (last-writer-wins)    │
├─────────────────────────────────────────────────────────────┤
│  Data layer     js/store.js   CRUD + sync envelope           │
│                 js/db.js      IndexedDB promise wrapper      │
│  Persistence    IndexedDB  (offline-first, no server)       │
├─────────────────────────────────────────────────────────────┤
│  Cloud sync     Google Identity Services OAuth2 →            │
│                 Drive API, appDataFolder only                │
│                 (one JSON snapshot, pull → merge → push)    │
│  Backup         js/backup.js  JSON export/import (offline)  │
└─────────────────────────────────────────────────────────────┘
Service worker (sw.js): cache-first app shell → installable, works with no network.
```

**Why no framework / no bundler?** The app must run on low-end Android phones and a Windows PC with no Node toolchain, and every file must work offline from the same origin. Vanilla ES modules + a hand-rolled IndexedDB wrapper (~200 lines total) remove build failures, CDN outages and dependency risk. PDF libraries are **vendored into `libs/`** (downloaded once at build time), not loaded from a CDN at runtime.

---

## 3. Data model (IndexedDB, database `innov8-billing`)

Every mutable record carries a **sync envelope**: `id` (UUID), `updatedAt` (epoch ms), `version` (monotonic per record), `deviceId`, and `deleted` (tombstone flag — deletions propagate to other devices; records are never hard-deleted).

| Store | Key | Contents |
|---|---|---|
| `customers` | `id` | `name, attn, address, phone, email, notes` + envelope |
| `documents` | `id` | `type, number, status (draft\|issued), date, dueDate, customerId, customerSnapshot` (name/attn/address frozen at issue time — billing records must not change if a customer later edits their details), `items[{desc, qty, unitPrice}]`, `discountPct, notes, terms, validDays, creditAgainst, sourceDocId, paymentId` + envelope |
| `payments` | `id` | `documentId, documentNumber, customerId, date, amount, method, reference, note` + envelope |
| `counters` | `key` | `key = "INV-26"` … `next` sequence. Allocation is transactional with the issue operation. |
| `settings` | `id = "app"` | Business name/address/phones/email, services list, MoMo merchant ID, other-networks number, default payment terms, quotation validity (default 5), `googleClientId`, `syncEnabled`, `currency: "GHS"` |
| `syncMeta` | `id = "app"` | `deviceId, lastSyncAt, lastSyncResult, lastConflicts, remoteRev` |

**Document types & numbering** (per type, per calendar year, never reused — even after deletion):

| Type | Prefix | Example | Payable? |
|---|---|---|---|
| Invoice | `INV` | `INV-26-0001` | Yes |
| Receipt | `RCP` | `RCP-26-0001` | Issued against a payment |
| Quotation | `QTN` | `QTN-26-0001` | No (validity in days, default 5) |
| Pro-forma Invoice | `PFI` | `PFI-26-0001` | Yes |
| Credit Note | `CN` | `CN-26-0001` | Reduces an invoice's balance |

Drafts carry **no number**. Clicking **Issue** allocates the next number and freezes the customer snapshot inside one IndexedDB transaction — two devices racing can therefore never receive the same number *from the same counter file*; cross-device races are resolved by the sync merge (see §5).

**Money rules** (`js/core/money.js`, unit-tested): decimal arithmetic rounded half-up to 2 dp at every line (`round2(qty × unitPrice)`); subtotal → discount % → total. No VAT. Payment status is *derived*, never stored: `paid < total → Unpaid/Partially Paid`, `paid ≥ total → Paid`. Overpayments are rejected. Credit notes linked to an invoice reduce its outstanding balance.

---

## 4. Offline-first & PWA

* All reads/writes hit IndexedDB; the UI never blocks on the network. `navigator.onLine` only affects the sync pill.
* Service worker precaches the entire app shell (HTML, CSS, JS, icons, logo, vendored libs) and serves cache-first. Uncached requests fall back to network, then to the app shell.
* `manifest.webmanifest` + 192/512 icons (from the original logo) → **Install / Add to Home screen** on Windows 11 and Android. No app-store submission needed.
* System fonts only (Georgia / Arial / system sans) — no web-font fetch, so offline rendering is pixel-identical.

---

## 5. Google Drive synchronisation & conflict handling

**Scope:** `https://www.googleapis.com/auth/drive.appdata` — the app can only see its **own** private `appDataFolder`; it cannot list, read or modify the user's other Drive files. This is the least-privilege scope for backup/sync and requires no verification project for a private app.

**Flow** (GIS token client, `js/sync.js`):

1. **Pull** the snapshot `innov8-billing-sync.json` from `appDataFolder` (if any).
2. **Merge** record-by-record (see below). Local records with `updatedAt` newer than `lastSyncAt` are *pending changes*.
3. **Push** the merged snapshot back. Sync is also triggered manually, on `online` events, and on a 10-minute interval while the app is open.
4. `syncMeta.lastSyncAt` / `lastConflicts` drive the header sync pill.

**Merge rule (last-writer-wins per record):** compare `updatedAt`; ties broken by higher `version`, then by higher `deviceId` (deterministic). Tombstones (`deleted: true`) merge the same way, so a deletion on one device wins over an older edit on another. Counters merge by taking the **maximum** `next` per key — numbers can never be re-issued after a merge. Conflicts are counted and shown ("3 conflicts resolved — newest version kept"), never silently lost without a trace.

**Important limitation — OAuth tokens:** the GIS token flow gives a ~1-hour access token and **no refresh token** in a pure browser app. The app therefore tries a silent re-authorisation on sync and, if the user must approve again, shows a clear "Reconnect Google Drive" prompt. **The app remains fully usable offline**; sync is a backup/merge layer, not a dependency. A full JSON backup export/import (`js/backup.js`) works with no Google account at all and is the recommended disaster-recovery path.

---

## 6. PDF generation & printing

* **Primary: the browser print dialog** (`window.print()` with a print-only A4 stylesheet). The template reproduces the house style from the sample (logo, teal banner, grey table header, totals box, red terms, MoMo block, Manager line). Works offline, prints to paper or "Save as PDF" on both platforms.
* **Direct download:** vendored `html2canvas` + `jsPDF` render the same template to a PDF file (`INV-26-0001.pdf`) without opening the print dialog. If the libs are unavailable for any reason, the app falls back to the print dialog automatically.

---

## 7. Development roadmap

| Stage | Scope | Status |
|---|---|---|
| **1 — Foundation (this build)** | IndexedDB data layer, customers, all 5 document types (draft → issue → numbering), payments incl. partial/full + receipt-on-payment, dashboard, print/PDF, PWA shell, JSON backup/restore, sample data, unit tests | ✅ Built & browser-tested |
| **2 — Google Drive sync** | GIS OAuth + appDataFolder snapshot sync, merge/conflict handling, sync status UI | ✅ Implemented in this build; **needs your Google OAuth Client ID to go live** (see §8) |
| **3 — Field polish** | Receivables ageing report, WhatsApp/share document, encrypted backups, product catalogue (frequent items), multi-device field testing on Windows 11 + Android | Planned |
| **4 — Hardening** | Audit trail export, accessibility pass, performance on large data sets | Planned |

---

## 8. What needs Google credentials / your configuration

Nothing in the app *requires* Google to work — offline use is complete. For Drive sync, you must (once, ~10 minutes, free):

1. Google Cloud Console → create a project → enable the **Google Drive API**.
2. Create an **OAuth 2.0 Client ID** (type: Web application). Add authorised JavaScript origins: `http://localhost:8000` and `http://localhost` for testing and the deployed site's exact origin (scheme + host + port, no path — shown in Settings) for production. **PWA install and real OAuth require HTTPS** (localhost is exempt for testing).
3. Paste the Client ID into **Settings → Google Drive sync**, then **Connect Google Drive**.

Also confirm in Settings: the second phone number shown in the sample banner (`+233 233 233087`) differs from the brief (`+233 208 662363`) — the app ships with the brief's numbers, all editable.

## 9. Known limitations (accepted, with mitigations)

* **No login / single user by design** — anyone with the unlocked device can use it. Mitigation: local-first data + JSON backups; encryption is Stage 3.
* **Last-writer-wins** may discard an older offline edit if the same record is edited on two devices. Mitigation: conflict counter + per-record timestamps; deletions use tombstones.
* **GIS has no silent long-lived refresh token** in browsers — occasional re-approval. Mitigation: app fully works without sync.
* **PDF via rasterisation** (html2canvas) is not vector text — acceptable for house documents; the print path is fully selectable/vector.
* **Counters are per-device-merged by max** — if two devices issue the same number offline, the merge keeps both documents and the next counter is safely ahead; a one-time renumber check is flagged in the sync result. (Stage 3 can add automatic de-duplication.)
