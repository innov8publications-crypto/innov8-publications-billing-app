# INNOV8 BILLING — Installation Guide (v1.0.0)

INNOV8 BILLING is a **Progressive Web App (PWA)**. There is no installer file
and no app store. You host the folder once on a free HTTPS site (or run it
locally), then install it from Chrome/Edge on Windows 11 or Android.

> **Important:** the app must be opened through a web address
> (`https://…` or `http://localhost`) — **not** by double-clicking
> `index.html`. Browsers block the offline features and JavaScript modules
> on `file://` pages. This is a browser security rule, not a fault in the app.

---

## Option A — Host it free on GitHub Pages (recommended)

This gives you a permanent HTTPS address, which is required for installing
the app and for Google Drive sync.

1. Create a free account at [github.com](https://github.com) if you do not have one.
2. Create a **new public repository**, e.g. `innov8-billing`.
3. Upload **all files and folders** from this package into the repository
   (keep the folder structure: `index.html`, `css/`, `js/`, `assets/`, `libs/`, …).
4. Go to **Settings → Pages** → Source: *Deploy from a branch* →
   branch `main`, folder `/(root)` → **Save**.
5. Wait a minute. Your app will be live at:
   `https://<your-username>.github.io/innov8-billing/`
6. Open that address in Chrome/Edge. It is ready to use.

### Install on Windows 11

1. Open the app address in **Microsoft Edge** or **Google Chrome**.
2. Click the **computer-with-down-arrow icon** in the address bar (or
   **⋯ → Install INNOV8 BILLING**).
3. Click **Install**. The app opens in its own window and appears in your
   Start menu / taskbar. It then works with no internet connection.

### Install on Android

1. Open the app address in **Google Chrome** on the phone.
2. Tap **⋮ → Install app** (or *Add to Home screen*).
3. Confirm. The INNOV8 BILLING icon appears on the home screen. It works
   offline after the first visit.

## Option B — Run it locally on Windows 11 (no hosting)

Useful for testing on the office PC before publishing.

1. Unzip this package to e.g. `C:\innov8-billing`.
2. Double-click **`serve-windows.bat`**. It starts a small local web server
   (Python or Node, whichever is installed) and opens
   `http://localhost:8000` in your browser.
   - If neither Python nor Node is installed, install **Python** free from
     [python.org](https://www.python.org/downloads/) (tick *Add python.exe to PATH*),
     then run the batch file again.
3. Install it as described above (Edge/Chrome → *Install*).
   `http://localhost` is treated as secure, so installation and the
   service worker work locally too.

> Local installs keep data **on that PC only**. Use the hosted version (or
> export/import backups) to share data with the phone.

---

## First run

1. (Optional) **Settings → Load SACO sample data** to see a complete example
   (`QTN-26-0001`, GH₵ 6,550.00, matching the original reference invoice).
2. Check **Settings → Business details** and **Payment details** — the phone
   numbers, MoMo Merchant ID and terms printed on documents come from here.
3. **Customers → + New Customer**, then **Documents → + New Document**.
   Save as a *draft* first, then **Issue** to assign the official number
   (`INV-26-0001`, etc.).
4. Record payments from **Payments**. Partial payments automatically show
   *Partially Paid* and the remaining balance; a receipt can be issued with
   every payment.
5. **Export a backup regularly** (Settings → Export backup). Your data lives
   in the browser's IndexedDB — clearing browser site data deletes it.

## Google Drive sync (optional — app works fully without it)

Sync needs **one free credential from you**: a Google OAuth 2.0 Client ID.

1. Go to [Google Cloud Console](https://console.cloud.google.com) → create a
   project (any name, e.g. `innov8-billing`).
2. **APIs & Services → Library → Google Drive API → Enable.**
3. **APIs & Services → Credentials → Create credentials → OAuth client ID**
   → Application type: **Web application**.
4. Under **Authorised JavaScript origins**, add:
   - `https://<your-username>.github.io` (if you used Option A — Settings shows your exact origin)
   - `http://localhost:8000` and `http://localhost` (for local testing)
5. Copy the **Client ID** (ends in `.apps.googleusercontent.com`).
6. In INNOV8 BILLING → **Settings → Google Drive sync**: paste the Client ID,
   tick *Enable automatic sync*, click **Connect Google Drive** and approve.
7. Click **Sync now**. The app stores a single private snapshot
   (`innov8-billing-sync.json`) in your Drive *app data folder only* — it
   cannot see or touch your other Drive files.

Notes:

- Google access tokens last about an hour in a browser app, so sync may ask
  you to approve again occasionally. The app keeps working offline meanwhile.
- Conflicts are resolved per record: the newest change wins, and the sync
  status shows how many conflicts were resolved. Document numbers are never
  re-issued after a merge.
- **No Client ID? No problem.** Everything — documents, payments, printing,
  PDF — works offline; only multi-device sync is unavailable. Use
  **Export / Import backup** to move data between devices instead.

## Updating

1. Replace the files in your repository / folder with the new package
   (keep your data — it is stored in the browser, not in these files).
2. The service worker updates itself on the next visit; if the app looks
   stale, reload once with **Ctrl + Shift + R**.

## Troubleshooting

| Problem | Fix |
|---|---|
| "Install" option does not appear | You must be on `https://…` (or `http://localhost:8000`) and have loaded the page once with internet. `file://` cannot install. |
| Blank page / app does not load | Serve the folder over HTTP(S) (see above). Do not open `index.html` directly. |
| Drive sync: "origin not authorised" | Add your exact site address (no trailing path) under Authorised JavaScript origins and wait a few minutes. |
| Sync asks to reconnect | Normal — tokens expire after ~1 hour. Click **Connect Google Drive**, then **Sync now**. |
| Data disappeared | Browser site data was cleared. Restore from a backup file (Settings → Import backup). |
| Print shows the whole app, not the document | Use the **Print** button inside a document's viewer, not the browser's own print shortcut. |

## Release files in this package

`index.html`, `manifest.webmanifest`, `sw.js`, `css/`, `js/`,
`assets/` (original logo + icons), `libs/` (vendored PDF libraries),
`serve-windows.bat`, `README.md`, `ARCHITECTURE.md`, `RELEASE-NOTES.md`,
`tests/` (automated verification suites).
