# INNOV8 BILLING — Release Notes

## v1.0.19 — Mobile Monthly Financial Report layout

**The Monthly Financial Report now fits small phone screens properly.**
On narrow screens the report window previously ran wider than the phone:
the payments-by-date and internal-costs tables are wide five/four-column
tables whose minimum width (~443px) exceeded every phone viewport, so
their columns were clipped on the right with horizontal scrolling, and
the financial overview figures were squeezed at the edge. The report
modal now fits the phone viewport exactly with comfortable side margins,
and the breakdowns are redesigned for phones rather than merely shrunk:

- **Stacked transaction cards** replace the payments-by-date and
  internal production/service costs tables on phones. Each card shows
  the date, the amount received (prominent, right-aligned, one line),
  invoice reference, customer and payment method — followed by a
  highlighted total card.
- **Financial overview** becomes neat stacked label/value rows: long
  labels wrap naturally and every amount stays complete on one line.
- **Heading** is centred and compact: business name, location, phone
  numbers and email wrap cleanly at any width (320px and up) instead of
  forcing the sheet wider.
- **Actions** (Close / Print Report / Download PDF) stay large and
  reachable, wrapping full-width on narrow screens.

Verified at 320px, 360px, 375px, 390px and 430px: the whole report is
visible within the screen, nothing is clipped, and there is no
horizontal scrolling — including the page itself at 320px (the header
sync pill also ellipsizes cleanly on very narrow phones now).

**Desktop, print and PDF are unchanged.** Wider screens keep the full
table layout exactly as in v1.0.18, and downloaded PDFs and printed
reports always use the professional table layout at any viewport width
(the phone card layout is screen-only). All report figures and
calculations are identical — this is a presentation fix only.
Invoices, receipts, quotations, sharing, synchronisation, offline
behaviour and the database (schema v1) are untouched.

## v1.0.18 — Monthly Financial Report

**A printable monthly financial record for the business.** The dashboard's
existing **Monthly Financial Summary** panel now has a **Monthly Report**
button beside its month selector. It opens a clean period picker —
month and year selectors defaulting to the current month and year — and a
**Generate Report** button produces the report for any month: a branded
business document headed *INNOV8 PUBLICATIONS, North Kaneshie, Accra*
with both phone numbers and the business email, the title *MONTHLY
FINANCIAL REPORT*, and the selected reporting period.

The report's **Financial Overview** shows total payments received during
the month (actual payments, including part payments — never invoice
values), total internal production/service costs for the month, the
estimated cash surplus/deficit, the number (and value) of invoices issued
during the month, and total outstanding invoice balances **as at the end
of the reporting month** — payments or credit notes dated after month-end
never reduce a historical month's outstanding figure. Below the overview:
payments received by date with invoice references and payment methods, a
payment-method breakdown, and the internal production/service costs
recorded in the month.

**Export.** *Download PDF* saves a clean branded PDF
(`Monthly-Financial-Report-YYYY-MM.pdf`) with the reporting period on it
and page numbers in the footer; *Print Report* prints the same sheet.
The report works for months with no transactions at all (clean zeroed
figures and empty-state notes), fully offline, on desktop and phone
alike.

**Strict scope.** The report reuses the existing financial-summary
calculation logic as its single source of truth, reads only the existing
records, and changes no data: no database migration (schema v1), no new
calculation rules, and internal production costs remain internal — they
appear only in the Financial Summary and this report, never on
customer-facing documents. The existing Financial Summary panel,
dashboard, navigation, document windows, invoice functionality, PDF
output, sharing and Google Drive synchronisation are all unchanged.

## v1.0.17 — Animated opening splash screen

**A professional animated opening screen on every launch.** When the app
opens or is relaunched, INNOV8 BILLING now plays a brief (~2 second)
splash: the existing app surface appears, the existing Innov8
Publications logo fades in while gently scaling to its final size, the
text "INNOV8 BILLING" reveals beneath it, and the splash fades smoothly
into the dashboard. The logo is the exact existing asset — colours and
proportions untouched, no glow, halo or added effects (the splash uses
the app's white surface colour, which is also the logo's own background,
so it sits seamlessly). The animation is pure CSS with a tiny inline
timer — no libraries or external services — works fully offline (the
logo was already service-worker precached), and never blocks the
dashboard underneath (it is pointer-transparent and finishes within
~2s). Users with reduced-motion settings see the final branding
statically and the splash dismisses in about half a second. The layout
adapts to desktop and phone screens alike.

**Nothing else changes.** Dashboard, navigation, document windows,
invoice functionality, calculations, PDF output, sharing, synchronisation
and the database (schema v1, no migration) are untouched, as is all
existing branding.

## v1.0.16 — Resizable invoice & quotation editor windows

**One focused desktop adjustment.** The **invoice and quotation**
creation/editing windows now open at a smaller default width (~920px,
centred on screen — down from 1180px) and can be **manually resized by
dragging**: the left and right edges adjust width, the top and bottom
edges adjust height, and a visible grip in the bottom-right corner does
both. Sensible minimum/maximum sizes are enforced (700×400 minimum) and
the window always stays within the screen; resizing never triggers
buttons or closes the window. The layout adapts live — the split-screen
editing panel and faithful live preview refit as you drag — and the
internal editor/preview divider remains independently resizable. All
form fields, the live preview and the fixed bottom action toolbar are
unchanged.

**Strict scope.** Only invoice and quotation *editing* windows change.
Receipt windows keep their exact v1.0.15 size and behaviour, as do the
invoice/quotation/receipt View windows and everything else: dashboard,
navigation, lists, mobile/Android interface, branding, colours, fonts,
calculations, numbering, PDF output, sharing, synchronisation, records
and database (schema v1, no migration) are all untouched. Switching the
document type inside an editor moves resizing with the type
(invoice/quotation on; receipt/pro-forma/credit note off).

## v1.0.15 — Compact desktop document windows

**Final compact-window correction, built on v1.0.14.** All six document
windows — invoice, quotation and receipt creation/editing windows and the
screens opened by **View** in the Invoices, Quotations and Receipts lists —
are now slightly smaller and more compact on desktop, with consistent
sizing: editing windows cap at 1180px wide, viewers at 960px wide, and both
fit the viewport height with comfortable margins (at 1366×768 the windows
measure 1180×704 and 960×704 instead of sprawling to ~1326×736 / 1040×736).
Fields, previews and buttons stay readable — nothing is cramped — and on
larger screens the widths hold at these balanced sizes. Everything v1.0.13
and v1.0.14 established is preserved: split-screen editors with live
preview and fixed bottom toolbar, viewers whose title/actions never move,
no outer-window scrolling and no nested scrollbars, preview-only scrolling
for long documents (now with a guaranteed minimum preview height so the
correction-history panel can never crush the document). Mobile/Android
layouts, list tables and View/Edit buttons, colours, fonts, branding,
numbering, calculations, PDF templates, sharing/templates, Drive sync,
IndexedDB (schema v1, no migration) and all permissions/business rules are
unchanged.

## v1.0.14 — Desktop document viewer scrolling correction

**Focused correction to the document windows.** v1.0.13 fixed the
invoice/quotation/receipt *editing* windows, but the *issued-document
viewers* still nested two scrollbars: the viewer modal scrolled, and the
document preview scrolled again inside it, squeezing the title and action
buttons. The viewers for **invoices, quotations and receipts** are now
corrected to the same standard as the editors. On desktop (>720px) the
viewer window fits the viewport and never scrolls; the document title and
all action buttons (Print, Download PDF, WhatsApp, Email, Edit, Delete,
Close, Record payment where applicable) sit in a fixed header that never
moves; and the document preview is the **only** scroll container, taking
all remaining space. Long/multi-page documents navigate by scrolling
inside the preview only — the document keeps its correct proportions and
readable size, and PDF/print output is unchanged. The internal
cost panel and correction history stay visible below the preview in the
fixed area (correction history bounded so it can never push the preview
or actions off-screen).

**Nothing else changes.** The v1.0.13 split-screen editors (controls left,
live preview right, fixed bottom toolbar, no outer-modal scrolling) are
preserved exactly — they were re-audited and already comply. Mobile/
Android layouts, dashboard/sidebar/navigation, colours, fonts, branding,
numbering, calculations, PDF templates, WhatsApp/email sharing and Sharing
Messages templates, Google Drive sync, IndexedDB (schema v1, no migration)
and all permissions/business rules are untouched.

## v1.0.13 — Desktop split-screen document editors

**One focused desktop improvement.** On screens wider than 720px, the
**invoice, quotation and receipt** creation/editing windows are now a
spacious split-screen workspace: editing controls on the left, a **live
preview** on the right. The preview uses the exact same HTML as the
viewer/print/PDF output, so what you see while typing is what prints —
page proportions included. It updates immediately on every edit
(customer, dates, items, discount, notes/terms). The centre divider can
be dragged (or nudged with the arrow keys) to resize the panels, and the
preview has zoom (Fit / + / −) plus page navigation for multi-page
documents instead of shrinking everything unreadably.

**No more nested scrolling.** The editor modal itself no longer scrolls;
each panel owns a single scroll area, and the important actions sit in a
fixed bottom toolbar (Cancel, Save draft, Save & Issue … — or
Save Changes when correcting an issued document) that is always visible.
Receipts keep their simpler workflow: receipt details left, live receipt
preview right.

**Nothing else changes.** This applies only to the invoice, quotation
and receipt editors on desktop. Pro-forma/credit-note editors, the
dashboard, sidebar, settings, customer directory and every other window
are untouched, and the mobile/Android layout is byte-for-byte the same
behaviour as before (single column, preview hidden). Colours, fonts,
branding/logo, numbering, calculations, PDF templates, WhatsApp/email
sharing and Sharing Messages templates, Google Drive sync and the
IndexedDB schema (still v1, no migration) are all preserved exactly.

## v1.0.12 — Extended sharing, message templates & desktop windows

**Part 1 — Sharing for invoices, receipts and quotations.** The viewer
WhatsApp/Email buttons (v1.0.11) now cover **issued invoices, issued
receipts and issued quotations** (pro-formas/credit notes/drafts excluded).
Each uses the customer's saved phone (Ghana numbers normalised to
international `wa.me` digits) or saved email, opens WhatsApp/`mailto:` with
a prefilled professional message, and downloads the existing PDF with the
correct filename (`INV-26-0001.pdf`, `RCP-26-0001.pdf`, `QTN-26-0001.pdf`)
for manual attachment — a toast confirms this, nothing is sent
automatically, and a per-document guard prevents duplicate downloads from
rapid repeat clicks. Missing/invalid contacts fail cleanly with guidance.
Internal production costs/profit are never included.

**Part 2 — Editable Sharing Messages.** Settings gains a **Sharing
Messages** section with six independent templates (Invoice/Receipt/
Quotation × WhatsApp/Email; email templates have editable subject + body),
live sample previews, Save, and per-template Restore-default. Placeholders:
`{business_name} {customer_name} {document_number} {invoice_number}
{document_date} {total_amount} {amount_paid} {amount_due} {payment_method}`
plus `{valid_until}` (quotations, from the validity days), `{payment_date}`
and `{due_date}` where available. Unavailable values are dropped cleanly —
no broken placeholders or dangling labels. Receipt templates receive real
payment information (amount received, method, date, source invoice and its
remaining balance). Templates live inside the existing settings record
(`settings.shareTemplates` in IndexedDB schema v1 — no restructuring), so
they persist across reloads/upgrades and synchronise with the existing
Google Drive settings snapshot; a merge guard stops an older remote
settings snapshot from wiping locally saved templates.

**Part 3 — Desktop window refinement (>720px only).** Modals (document
create/edit for invoices, receipts, quotations, pro-formas, credit notes;
customer and payment forms; viewers) now fit the viewport
(`max-height: calc(100dvh - 2rem)`, width capped at 840px), use tighter
padding/spacing, lay related fields side by side (customer/payment forms
become two-column; document forms already were), and keep action bars
visible via sticky footers/headers with scrolling contained inside the
window. Mobile/Android layouts, navigation and form behaviour are
untouched; visual identity, PDF designs, numbering, payments/financial
summaries, records and Drive sync are unchanged.

Verified: unit 21/21 (incl. template merge/render/placeholder cleanup and
sync-guard tests) · extended `tests/e2e-share.py` (all three document
types, correct filenames and `%PDF` downloads, receipt payment info,
quotation validity, duplicate-download guard, no internal-cost leakage,
missing contacts, template edit/preview/save/reload/use/restore) ·
new `tests/e2e-desktop-windows.py` at 1366×768, 1440×900, 1920×1080
(modals fit viewport, side-by-side fields, visible actions) + mobile
stacked-form check · full regression (Stage 1/2, Navigation, Layout,
Correction editing, Responsive, Finance, desktop sidebar, two-device
sync) all pass. Service-worker cache v13 -> v14. Drop-in replacement
for v1.0.11.

## v1.0.11 — Invoice sharing via WhatsApp & Email

Two simple buttons on the viewer for **issued invoices only**:

- **Send via WhatsApp** — uses the customer's saved phone number (normalised
  to international digits for `wa.me`), opens WhatsApp/WhatsApp Web with a
  professional prefilled message (invoice number, total, amount paid where
  applicable, amount due), and downloads the existing invoice PDF
  (`INV-26-0001.pdf`) on this device for attachment.
- **Send via Email** — uses the customer's saved email address, opens the
  default mail app via `mailto:` with recipient, subject (invoice number +
  amount due) and body prefilled, and downloads the same PDF for attachment.

Notes:

- Invoices only this release — quotations/receipts/pro-formas/credit notes
  and drafts do not show the buttons. No WhatsApp API, paid service, or
  external messaging account is involved; everything runs in the browser
  and works offline (the wa.me/mail client hands off when online/a handler
  exists).
- A `wa.me`/`mailto:` link cannot attach files itself, so after clicking,
  attach the downloaded PDF inside WhatsApp/your email before sending
  (the app confirms with a toast). Missing/invalid phone or email stops
  cleanly with a message to add it under Customers — no silent failure.
- Internal production costs/profit are never included: share text is built
  only from customer-facing figures (number, total, paid, due). Templates,
  numbering, payments, records, settings and Drive sync are unchanged;
  IndexedDB schema remains v1. Mobile/desktop layouts are undisturbed
  (the buttons join the viewer's existing wrapping actions).

Verified: unit 19/19 (incl. phone normalisation + message builders) ·
new `tests/e2e-share.py` (wa.me URL + message contents, mailto recipient/
subject/body, PDF `%PDF` download for both, no internal cost leaked even
with a cost recorded, missing-contact handling, quotation exclusion) ·
full regression (Stage 1/2, Navigation, Layout, Correction editing,
Responsive, Finance, desktop-sidebar, two-device sync) all pass.
Service-worker cache v12 -> v13. Drop-in replacement for v1.0.10.

## v1.0.10 — Desktop fixed sidebar navigation

**Problem.** On desktop the horizontal navigation row was sticky under the
top bar, so dashboard cards/text could slide underneath it while scrolling.

**Fix (desktop/PC only, `>720px`).**

- The brand block and the six nav items (Dashboard, Invoices, Quotations,
  Receipts, Customers, Settings) now form a **fixed left sidebar** with a
  vertical menu. The sidebar does not scroll with the page.
- The sticky horizontal nav bar is removed on desktop (nav `position:
  static` inside the rail; same labels, colours, active gradient and
  `data-action="nav"` behaviour).
- The workspace is offset by the sidebar width (228–264px) plus padding, so
  main cards/text always sit beside the rail — never underneath it — at
  every scroll position. The sync pill moves under the brand block inside
  the rail.
- **Mobile/Android is unchanged:** below 721px the sidebar wrapper is
  transparent (`display: contents`), keeping the existing sticky top bar
  and 3×2 nav grid exactly as before.
- Print/PDF output is unchanged (the whole app frame, including the
  sidebar, is hidden in print).

No changes to business logic, IndexedDB schema (v1), records/settings,
Google Drive sync, or document generation. Only `index.html` framing and
`css/app.css` layout rules changed (plus this note, VERSION, cache bump).

Verified: new `tests/e2e-desktop-nav.py` at 800/1024/1280/1440/1920px —
fixed rail, vertical nav, workspace clear of the sidebar at top/mid/maximum
scroll, nav + active state work, print hides the sidebar, mobile layout
unchanged; full regression (unit 17/17, Stage 1/2, Navigation, Layout,
Correction editing, Responsive, Finance, two-device sync) all pass.
Service-worker cache v11 -> v12. Drop-in replacement for v1.0.9.

## v1.0.9 — “Sync now” sign-in repair (no credential changes)

**Investigation.** v1.0.8 did not change OAuth initialisation, scopes, or how
the Client ID is read/saved (`js/app.js` was byte-identical; `js/sync.js`
GIS/token code was unchanged — diff-verified). The “Setup: …” paragraph in
Settings is static help text, not an error. Two app defects could nevertheless
produce a setup-style failure even with a correct Client ID populated on both
devices:

1. **Deferred, misreported sign-in popup.** Manual Sync now first fell through
   to `ensureToken()` only after loading the local snapshot and starting Drive
   calls, and it tried a silent request first. Google’s token flow expects a
   user-gesture popup; when the browser blocks that popup GIS returns
   `popup_failed_to_open`, which the old error mapping wrongly reported as
   “Check the Client ID and authorised JavaScript origins.”
2. **Blank remote Client ID could overwrite a populated local one.** Settings
   merged newest-wins with no guard: a newer remote settings snapshot carrying
   an empty `googleClientId` replaced the local value when the merged snapshot
   was applied, after which the upload step threw “not configured” even though
   the ID was visible/populated in Settings.

**Fix.**

- Manual **Sync now** is now an interactive sync: it obtains/refreshes the
  Drive token first (prompt `consent`, inside the click) before snapshot
  building or any Drive transfer. Background/online sync remains silent-only
  and never opens a surprise popup.
- Token handling uses stable GIS config callbacks (`callback` /
  `error_callback`), a single in-flight token promise, and a single in-flight
  sync run (timer + manual clicks can no longer clobber each other). A cached
  token is discarded when the configured Client ID changes. OAuth callback
  errors (`access_denied`, `origin_mismatch`, `invalid_client`, …) are now
  reported distinctly; a blocked popup says so and no longer blames setup.
- Settings merge preserves a populated local Client ID: if the winning remote
  settings carry a blank ID, the local ID is kept (other newest settings
  fields still win). All IndexedDB records are preserved — apply remains
  additive puts-by-ID, never a clear/reset.
- Settings help now prints this site’s exact `location.origin` to copy into
  Authorised JavaScript origins (scheme + host + port, no trailing path).
  No Google project or Client ID recreation is required.
- No changes to IndexedDB schema (v1), sync schema (v1), Drive scope
  (`drive.appdata`), numbering, payments, documents or templates.

**Deployment.** Deploy to the same GitHub Pages URL, hard-refresh / reopen on
PC and phone so cache v11 replaces v10, keep local data untouched, then run
**Sync now** on each device. If Google ever reports an origin problem, compare
the exact origin now shown in Settings character-for-character under the same
Web client’s Authorised JavaScript origins (no path); allow popups if the
blocked-popup message appears.

Verified: unit 17/17 (incl. blank-Client-ID merge guard) · Stage 1 17/17 ·
Navigation 26/26 · Stage 2 41/41 · Layout all pass · Correction editing 24/24 ·
Responsive · Finance · two-device sync suite all pass · token-error mapping
checks (blocked popup / origin mismatch / denied) · HTTPS
GitHub-Pages-style origin sync converged with no page errors.

## v1.0.8 — Urgent Google Drive sync repair

**Root cause.** The pure snapshot merge was sound, but updating an existing
Drive sync file sent the merged snapshot to the Drive *metadata* endpoint
(`PATCH /drive/v3/files/{id}?uploadType=media`). Google treats that endpoint
as a File-properties update, ignores the snapshot body and returns success
without replacing the file content. So the phone merged locally (hence
"1 conflict(s) resolved") but Drive kept the PC snapshot; the PC then
downloaded its own unchanged snapshot and correctly reported "Synced OK".
Records created on the phone never left the phone.

**Fix (only `js/sync.js` changed).**

- Existing sync files are now updated through the correct media endpoint
  (`PATCH /upload/drive/v3/files/{id}?uploadType=media`), and every upload is
  verified by reading the file back and comparing record sets before sync is
  reported as successful. A silent no-op upload can no longer look like a
  successful sync.
- All candidate sync files in appData are listed deterministically
  (most recently modified first), merged together before merging with the
  local database, and the most recent becomes the canonical upload target —
  so accidental duplicate sync files converge instead of stranding records.
- Merge hardening: key-less rows are skipped instead of colliding; counters
  still take the maximum `next` and are additionally advanced past any
  issued document number already present in the merged set, so numbering can
  never re-issue a number. Per-record newest-wins (updatedAt, then version,
  then deviceId), tombstones, payment->invoice links and production-cost
  fields/changes are preserved exactly as before. `applySnapshot` remains
  additive puts-by-ID only — it never clears IndexedDB.
- No changes to IndexedDB schema (still v1), sync snapshot schema (still v1),
  OAuth scope/configuration, store logic, UI, or document templates.

**Deployment / recovery (important).**
Deploy v1.0.8 to the same GitHub Pages URL and hard-refresh (or close and
reopen) on phone and PC so the v10 service-worker cache replaces v9. Do NOT
wipe, reset, or import one device's backup over the other. With both
devices' local data intact: run Sync now on the PHONE first (it holds the
superset and latest production cost), then Sync now on the PC. The PC should
then show all invoices/receipts/payments/customers and the updated INV-26-0001.
Optionally export backups from both afterwards to confirm identical counts.
If an upload-verification error ever appears, do not wipe anything — records
remain safe locally; run Sync now again and note the exact message.

Verified: unit 16/16 · Stage 1 17/17 · Navigation 26/26 · Stage 2 41/41 ·
Layout: all pass · Correction editing 24/24 · Responsive 358 checks ·
Finance 27 checks · new two-device sync suite 13 checks (exact PC-subset vs
phone-superset divergence, both upload directions, convergence, payment
links, counter safety, production-cost survival, idempotent re-sync).
Service-worker cache moves v9 -> v10. Drop-in replacement for v1.0.7.

## v1.0.7 — Internal production/service cost & monthly summary

A small internal-only enhancement. No customer document design, calculation,
numbering, payment handling, authentication or OAuth behaviour changes.

- Each invoice/pro-forma job can carry ONE internal Production/Service Cost
  (GHS). It can be entered when the document is created/saved as a draft, and
  recorded or updated later from the document viewer's "Internal only"
  panel — independently of customer payments and corrections. Blank or zero
  means no cost recorded.
- The amount is stored once on the job record (`productionCost`,
  `productionCostDate`). Instalment payments never multiply it; updating it
  replaces the previous figure and counts it in the month it was last saved.
- Dashboard adds **Monthly Financial Summary** with a month selector:
  payments received in the selected month, production/service costs recorded
  in that month, and the estimated profit/loss (Profitable / Break-even /
  Loss). It is labelled an estimated cash surplus/deficit, not formal
  accounting profit. No budgets, expense categories or accounting module.
- Strict separation: the cost lives outside the print/PDF document sheet and
  `js/docTemplate.js` is byte-for-byte unchanged, so invoices, receipts,
  quotations, pro-formas and credit notes never show internal costs,
  expenditure or profit figures in preview, print or downloaded PDFs.
- Storage: no IndexedDB migration was required — the `innov8-billing`
  database (schema v1) stores schemaless records, so the two optional fields
  are purely additive and existing records without them read as 0 / not
  recorded. Google Drive sync and JSON backup snapshots already carry whole
  document records, so the cost fields travel with the job (`sync.js` and
  the snapshot schema are unchanged). Offline behaviour is unchanged.
- Drop-in replacement for v1.0.6; existing customers/documents/payments open
  intact. Service-worker cache moves v8 -> v9.

Verified: unit 13/13 · Stage 1 17/17 · Navigation 26/26 · Stage 2 41/41 ·
Layout: all pass · Correction editing 24/24 · Responsive 358 checks ·
Finance suite 27 checks (single-cost/instalments/update/blank clearing,
monthly totals and statuses, print + PDF separation for all document types,
backup/sync payload, offline reload and 360px dashboard).

## v1.0.6 — Mobile responsiveness refinement

On screens up to 720px wide the app now presents itself as a native-feeling
mobile interface, while the desktop experience is retained. No business
logic, calculations, numbering, IndexedDB schema/records, OAuth/Drive sync
code or printable document layouts were changed.

- Header fits on one compact row: logo, app name and the sync-status pill no
  longer overlap, and the pill ellipsises safely (full status in its title
  tooltip) instead of pushing into content.
- Navigation becomes a clean 3 x 2 grid pinned directly under the header;
  the active pill can no longer slide under or overlap other elements.
- Dashboard: full-width Create Invoice, and Total invoices, Total
  outstanding, Payments received, Today's invoices and the quick actions
  lay out in two tappable columns on phones without clipped labels/values.
- Document, customer and payment lists become stacked cards on mobile —
  type, number, customer, date, amount, status and actions are all readable
  with no horizontal scrolling. Desktop keeps the original tables.
- Forms stack to one column with full-width controls; each item row becomes
  a labelled card (Quantity, Description, Unit cost, Line total, remove),
  and type-specific fields (validity days, credit-against) only appear for
  the types they belong to.
- Document preview modal fits the viewport with a neat two-column action
  grid (Print / Download PDF / Edit / Delete / Close). The A4 sheet keeps
  its exact 794px proportions and is scaled — never reflowed — to fit the
  viewer width, with comfortable vertical scrolling in the modal. The
  separate print/PDF sheet is untouched, so printed and downloaded
  documents are pixel-for-pixel the approved design.
- Toasts stretch edge-to-edge above the bottom safe area on mobile.
- Drop-in replacement: same IndexedDB database (innov8-billing, schema v1),
  existing records open unchanged. Service-worker cache moves v7 -> v8.

Verified: unit 10/10 · Stage 1 17/17 · Navigation 26/26 · Stage 2 41/41 ·
Layout: all pass · Correction editing 24/24 · new responsive suite 358
checks at 360/375/390/412/430px plus desktop, with visual inspection of the
dashboard, lists, forms, settings and invoice/quotation/pro-forma/receipt
previews.

## v1.0.5 — Final UI refinement

The interface is polished for daily use, with the same six sections
(Dashboard, Invoices, Quotations, Receipts, Customers, Settings).
Pro-forma invoices and credit notes remain accessible under Invoices;
payments remain a sub-view of Invoices.

- Soft mint/sage-green background and a large white workspace with
  generously rounded corners and subtle shadows.
- Rounded pill navigation (teal active state), rounded buttons,
  cards, panels and input fields; teal/green primary accent with
  soft coral highlights for important actions such as Create Invoice.
- Dashboard: welcoming header, prominent Create Invoice, Total
  invoices, Total outstanding, Payments received and Today's invoices
  as rounded information panels, Quick actions (quotation, pro-forma,
  receipt, payment, customer) and Recent documents across all types.
- Restrained hover transitions; comfortable spacing; responsive on
  Windows and Android.
- Invoice and receipt banners verified again in preview, print and
  downloaded PDFs: INVOICE and RECEIPT each appear as one complete
  word rotated 90 degrees, centred in the teal banner.
- No functionality, calculation, numbering, IndexedDB or document
  design changes. Offline operation and Google Drive sync unchanged.
- Drop-in replacement: same IndexedDB database (schema v1), no data
  migration. Service-worker cache moves v6 → v7.

Verified: unit 10/10 · Stage 1 17/17 · Navigation 26/26 · Stage 2
41/41 · Layout: all pass · Correction editing 24/24, plus visual
checks of the dashboard and both banner types in PDF exports.

## v1.0.4 — Invoice banner word fix

The document-type word in the teal vertical banner (INVOICE,
QUOTATION, RECEIPT, PRO-FORMA INVOICE, CREDIT NOTE) is now rendered
as **one complete horizontal text string rotated 90 degrees**,
centred vertically and horizontally in the banner — exactly as in
the original header. This replaces the previous per-letter stacked
rendering. The fix is in the shared document template, so previews,
print output and PDF downloads all show the same banner. Banner
dimensions, colour, position, logo, business details and layout are
unchanged; long words (e.g. PRO-FORMA INVOICE) scale down slightly
so they fit inside the banner.

Drop-in replacement: same IndexedDB database (schema v1), no data
migration. Service-worker cache moves v5 → v6.

Verified visually in preview, print media and a downloaded PDF, plus
the full regression: unit 10/10 · Stage 1 17/17 · Navigation 26/26 ·
Stage 2 41/41 · Layout: all pass · Correction editing 24/24.

## v1.0.3 — Simplified interface

The interface is now plain and straightforward for everyday use, with
**exactly six sections**: Dashboard, Invoices, Quotations, Receipts,
Customers and Settings. Pro-forma invoices and credit notes live under
Invoices as tabs, and payments are a sub-view of Invoices. Nothing was
removed: all document types, correction editing, PDF generation,
offline operation and Google Drive sync work exactly as before, and
existing records open unchanged.

- **Dashboard** shows only what matters today: Today's invoices,
  Total outstanding, Payments received this month, Recent invoices,
  and a large **Create Invoice** button.
- **Invoices** uses a segmented control (Invoices / Pro-forma /
  Credit Notes / All) with search. Opening a document shows View,
  Edit, Download PDF, Print and Record Payment.
- **New Invoice** is a straightforward form: customer, date,
  description, quantity and unit price, with auto-calculated totals
  and **Save Draft** / **Issue Invoice**.
- Clean, spacious white layout with large readable buttons and simple
  icons, comfortable on Windows and Android. The invoice PDF design
  and the original logo are unchanged.
- Drop-in replacement: same IndexedDB database (schema v1); no data
  migration. Service-worker cache moves v4 → v5.

Verified by the new `tests/e2e-nav.py` (26 checks) plus the full
regression: unit 10/10 · Stage 1 17/17 · Stage 2 41/41 · Layout:
all pass · Correction editing 24/24.

## v1.0.2 — Correction editing for issued documents

Ordinary mistakes can now be corrected in place on **issued invoices,
quotations and pro-forma invoices** — no credit note needed for
typographical or data-entry fixes. The document number, status and all
payment/receipt records are preserved; totals recalculate automatically
and every correction is recorded in a visible correction history.

- Viewer shows an **Edit** button for issued invoices/quotations/
  pro-forma invoices; the editor offers **Save Changes** and **Cancel**.
- Correctable: customer name, attn, billing address, telephone (with an
  option to update the customer record too), date, due date, validity
  days, item descriptions, quantities, unit prices, discount, notes, terms.
- If a correction lowers the total below what was already paid, the
  editor warns live and the viewer flags the overpayment; payments and
  receipts are never deleted or altered.
- Receipts and credit notes remain locked after issue (payment records).
- Drop-in replacement: same IndexedDB database (schema v1); the
  `corrections` field is additive, so existing records need no migration.
  Service-worker cache moves v3 → v4.

Verified by `tests/e2e-edit.py` (24 checks) plus the full regression:
unit 10/10 · Stage 1 17/17 · Stage 2 41/41 · Layout: all pass.

## v1.0.1 — Invoice table / totals layout correction

Targeted layout correction only — no business logic, calculations,
branding, colours, typography or logo changes. **Drop-in replacement:**
same IndexedDB database (`innov8-billing`, schema v1) — existing
customers, documents, payments and settings are preserved; no fresh
database is required. Only the service-worker cache version moves
(v2 → v3) so installed copies pick up the corrected files.

### Changed files

| File | Change |
|---|---|
| `js/docTemplate.js` | Document rebuilt as a single `<table>` with a fixed `<colgroup>` (QTY 64px, DESCRIPTION flexible, Unit Cost 130px, Total Cost 130px). Bill-to/No./Date rows and each totals row share the same column edges. Banner word built from stacked letters instead of `writing-mode` + rotate. |
| `css/app.css` | Single-table rules: `table-layout: fixed`, `border-collapse: collapse`; removed the old flex meta/totals styles. |
| `js/pdf.js` | PDF capture now renders the print sheet off-screen before html2canvas (it previously captured a blank canvas because `#print-root` is `display:none` on screen). Capture is split into `buildPdfFromCanvas`. |
| `sw.js` | Cache version v2 → v3. |
| `tests/e2e-layout.py` | **New.** Measures header/item/totals geometry for invoices with 1, 6 and 12 items, in viewer and print media, plus a non-blank PDF guard. |
| `tests/e2e.py`, `tests/e2e-stage2.py` | Banner assertions updated for the letter-stacked banner. |

### Verified

- Geometry: all four column edges identical across header, first/last
  item rows and totals, within 1px; totals start exactly at the Unit
  Cost edge and end at the table edge; edges do not drift with item count.
- PDF export of a 6-item invoice: 362 KB, embedded image present
  (previously blank, 3 KB).
- Full regression: unit 10/10 · Stage 1 17/17 · Stage 2 41/41 · Layout suite: all pass.

## v1.0.0 — Stage 2 release (release-ready, installable)

First installable release. All five document types, offline-first operation,
payments, PDF/print, backup/restore and the Google Drive sync engine are in
place. No paid services. No login.

### Verified in this release

| Area | Evidence |
|---|---|
| All five document types issue with correct prefixes | `tests/e2e-stage2.py`: QTN-26-0001, PFI-26-0001, RCP-26-0001, INV-26-0001, CN-26-0001 |
| Numbering never reused; drafts carry no number | Draft → issue allocates INV-26-0002; counter merge takes maximum |
| Partial / full payments, balances | 80% deposit → *Partially Paid*, balance 1,310.00; credit note settles invoice to *Paid* |
| Overpayment protection (incl. credit notes) | Payment above outstanding balance is rejected with an error |
| Receipt generation | Auto-receipt on payment + manual receipts; no phantom balance on receipts |
| PDF & printing | Real PDF download (valid `%PDF`); print media shows only the document sheet |
| Original logo integrity | `assets/header-original.jpg` byte-identical to the banner embedded in the sample PDF (SHA-256 below); `assets/logo.png` is a rectangular crop only — no pixel altered, no redraw, no recolour |
| Backup export → wipe → restore | Export contains all five types; restore after a full wipe verified |
| Data persistence | IndexedDB survives reload and offline reload (service worker) |
| PWA | Manifest (standalone, 192/512 + maskable icons), service worker controlling the page |
| Google Drive sync without credentials | Fails cleanly with a "not configured" message; merge/conflict logic unit-tested. **Live sync needs your free Google OAuth Client ID** (see INSTALL.md) |
| Unit tests | 10/10 pass (`node --test tests/`) |
| Browser suites | Stage 1: 17/17 · Stage 2: 41/41 |

### Bugs found and fixed during Stage 2 review

1. **Backup restore always failed** — `mergeSnapshots` dropped `schemaVersion`,
   so the merged snapshot failed validation on import. Fixed; regression-tested.
2. **Credit notes printed a raw ID** in the *Against:* field instead of the
   invoice number. Fixed.
3. **Receipts showed a phantom "Balance"** equal to the receipt total. Fixed.
4. **Overpayment check ignored credit notes**, allowing payments above the
   true outstanding balance. Fixed.
5. **Document editor lost type-specific fields** (validity, credit-against)
   when the document type was changed after opening the form. Fixed.
6. **Google token client could hang forever** on a cancelled sign-in popup.
   Fixed with a single pending-request promise.
7. Issued documents could be re-saved through the data layer; issue now
   validates customer, items and total before allocating a number.
8. Service worker cache bumped to `v2` so installed copies update cleanly.

### What still needs you (not a defect)

- A free **Google OAuth Client ID** if you want Drive sync (10-minute setup
  in INSTALL.md). Everything else works offline with no credentials.
- Install on a real Windows 11 PC and Android phone using INSTALL.md
  (sandbox testing used Chromium; install flows are browser-standard).

### Asset integrity (SHA-256)

```
acd76dbfa182dcda34ff413e92437f2a2ad71647a8a0faf33b462e8ef7db45b4  assets/header-original.jpg
07d621411ab30b7eb8b777aca1a88c363ac82512a2079c12084cc7c2714a35ef  assets/logo.png
576b434fe1f4cd4397c30ad112917c8453018b81eb8f204aff0bd1a849844a13  assets/icons/icon-192.png
9ca4cb9a95d334567cae4e26401f83c0a7da2d2d95747667b9e513669211c29d  assets/icons/icon-512.png (and maskable)
```
