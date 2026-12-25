// Google Drive synchronisation.
//
// Least-privilege design: scope drive.appdata — this app can only access its
// own private appDataFolder, never the user's other Drive files.
// One JSON snapshot file: innov8-billing-sync.json
// Flow: PULL remote -> MERGE (last-writer-wins per record) -> PUSH merged.
//
// Requires a Google OAuth 2.0 Client ID (Web application) configured in
// Settings. Without one, sync is disabled and the app remains fully offline.
// GIS token flow note: access tokens last ~1 hour with no refresh token in a
// pure browser app, so sync may ask the user to re-approve occasionally.

import { getAll, put, tx } from "./db.js";
import { getSettings, saveSettings, getDeviceId } from "./store.js";

export const SYNC_FILE_NAME = "innov8-billing-sync.json";
export const SYNC_SCHEMA_VERSION = 1;
export const DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.appdata";

const GIS_SRC = "https://accounts.google.com/gsi/client";

// ---------- Pure merge (unit-tested) ----------

function recordKey(r) {
  return r.key || r.id;
}

/** Newer record wins: updatedAt, then version, then deviceId (deterministic). */
function isNewer(a, b) {
  if (!b) return true;
  if ((a.updatedAt || 0) !== (b.updatedAt || 0)) return (a.updatedAt || 0) > (b.updatedAt || 0);
  if ((a.version || 0) !== (b.version || 0)) return (a.version || 0) > (b.version || 0);
  return String(a.deviceId || "") > String(b.deviceId || "");
}

/**
 * Merge two snapshots { customers, documents, payments, counters, settings }.
 * Returns { merged, conflicts } where conflicts counts records present in
 * both snapshots whose contents differed and one side was kept.
 */
export function mergeSnapshots(local, remote) {
  const merged = {};
  let conflicts = 0;
  for (const store of ["customers", "documents", "payments"]) {
    const localRows = local?.[store] || [];
    const remoteRows = remote?.[store] || [];
    const byId = new Map();
    // Records without a key cannot be addressed safely; skip them rather
    // than letting them collide under `undefined` and overwrite real rows.
    for (const r of localRows) {
      const key = recordKey(r);
      if (key) byId.set(key, r);
    }
    for (const r of remoteRows) {
      const key = recordKey(r);
      if (!key) continue;
      const existing = byId.get(key);
      if (!existing) {
        byId.set(key, r);
      } else if (JSON.stringify(existing) !== JSON.stringify(r)) {
        conflicts += 1;
        if (isNewer(r, existing)) byId.set(key, r);
      }
    }
    merged[store] = [...byId.values()];
  }
  // Counters: always take the maximum `next` — numbers must never re-issue.
  const counters = new Map();
  for (const r of [...(local?.counters || []), ...(remote?.counters || [])]) {
    if (!r?.key) continue;
    const cur = counters.get(r.key);
    if (!cur || (r.next || 0) > (cur.next || 0)) counters.set(r.key, r);
  }
  // Defence in depth: never let a counter fall behind a document number
  // that already exists in the merged set (e.g. a stale/missing counter
  // record in one snapshot), so a future issue can never reuse a number.
  for (const doc of merged.documents || []) {
    if (doc.deleted || doc.status !== "issued" || !doc.number) continue;
    const m = String(doc.number).match(/^([A-Z]+)-(\d{2})-(\d+)$/);
    if (!m) continue;
    const key = `${m[1]}-${m[2]}`;
    const safeNext = Number(m[3]) + 1;
    const cur = counters.get(key);
    if (!cur) counters.set(key, { key, next: safeNext, updatedAt: doc.updatedAt || 0, deviceId: doc.deviceId || "" });
    else if ((cur.next || 0) < safeNext) counters.set(key, { ...cur, next: safeNext });
  }
  merged.counters = [...counters.values()];
  // Settings: newest wins, same rule as records — with one safety guard.
  // A populated local Client ID must never be blanked by a newer remote
  // settings snapshot that happens to carry an empty one: syncNow() would
  // then apply that blank value locally and the upload step would fail as
  // "not configured" even though the user sees the ID in Settings.
  const ls = local?.settings;
  const rs = remote?.settings;
  merged.settings = isNewer(rs, ls) ? rs : ls;
  if (!merged.settings?.googleClientId && ls?.googleClientId) {
    merged.settings = { ...(merged.settings || ls), googleClientId: ls.googleClientId };
  }
  // Same guard for sharing templates: a newer remote settings snapshot from
  // before templates existed must not wipe templates saved on this device.
  if (!merged.settings?.shareTemplates && ls?.shareTemplates) {
    merged.settings = { ...(merged.settings || ls), shareTemplates: ls.shareTemplates };
  }
  // Preserve the envelope fields so the merged snapshot passes applySnapshot
  // validation (schemaVersion must survive a merge — restore depends on it).
  merged.schemaVersion = SYNC_SCHEMA_VERSION;
  merged.exportedAt = Date.now();
  merged.deviceId = local?.deviceId || remote?.deviceId || "";
  return { merged, conflicts };
}

export function emptySnapshot() {
  return { schemaVersion: SYNC_SCHEMA_VERSION, exportedAt: 0, deviceId: "", customers: [], documents: [], payments: [], counters: [], settings: null };
}

export async function buildLocalSnapshot(deviceId) {
  const [customers, documents, payments, counters, settings] = await Promise.all([
    getAll("customers"),
    getAll("documents"),
    getAll("payments"),
    getAll("counters"),
    getSettings(),
  ]);
  return {
    schemaVersion: SYNC_SCHEMA_VERSION,
    exportedAt: Date.now(),
    deviceId,
    customers,
    documents,
    payments,
    counters,
    settings,
  };
}

export async function applySnapshot(snapshot, deviceId) {
  if (!snapshot || snapshot.schemaVersion !== SYNC_SCHEMA_VERSION) {
    throw new Error("Backup/sync file format not recognised. Expected INNOV8 BILLING schema v1.");
  }
  return tx(["customers", "documents", "payments", "counters", "settings"], "readwrite", async (api) => {
    for (const store of ["customers", "documents", "payments", "counters"]) {
      for (const row of snapshot[store] || []) {
        // Keep the incoming record verbatim (it carries its own envelope).
        // Only stamp deviceId if missing, so provenance is preserved.
        await api.put(store, row.deviceId ? row : { ...row, deviceId });
      }
    }
    if (snapshot.settings) {
      await api.put("settings", { ...snapshot.settings, id: "app" });
    }
  });
}

// ---------- Google Identity Services / Drive client ----------

let gisLoaded = false;
let tokenClient = null;
let accessToken = null;
let tokenExpiry = 0;

export class SyncNotConfiguredError extends Error {
  constructor() {
    super("Google Drive sync is not configured. Add a Google OAuth Client ID in Settings first.");
  }
}

export async function loadGis() {
  if (gisLoaded && window.google?.accounts) return;
  await new Promise((resolve, reject) => {
    const existing = document.querySelector(`script[src="${GIS_SRC}"]`);
    const done = () => {
      if (window.google?.accounts) resolve();
      else reject(new Error("Google Identity Services failed to load. Check your connection."));
    };
    if (existing) {
      existing.addEventListener("load", done, { once: true });
      existing.addEventListener("error", () => reject(new Error("Could not load Google sign-in. Check your connection.")), { once: true });
    } else {
      const s = document.createElement("script");
      s.src = GIS_SRC;
      s.async = true;
      s.defer = true;
      s.onload = done;
      s.onerror = () => reject(new Error("Could not load Google sign-in. Check your connection."));
      document.head.appendChild(s);
    }
  });
  gisLoaded = true;
}

let tokenClientId = "";
// Single in-flight token request. Both the success callback and the GIS
// error callback settle the same promise (previously a cancelled popup
// threw inside error_callback and the promise hung forever). Concurrent
// callers (manual Sync now + the 10-minute timer, say) share that one
// promise instead of overwriting each other's pending request.
let pendingRequest = null;

function settlePending(error, token) {
  const pending = pendingRequest;
  pendingRequest = null;
  if (!pending) return;
  if (error) pending.reject(error);
  else pending.resolve(token);
}

function tokenErrorMessage(code, description = "") {
  const detail = description && !/popup window (closed|is closed)/i.test(description)
    ? ` (${String(description).slice(0, 160)})` : "";
  switch (code) {
    case "popup_failed_to_open":
      // NOT a Client ID / origin problem: the browser blocked the popup,
      // usually because requestAccessToken ran outside a user gesture.
      return "Google sign-in popup was blocked. Allow popups for this site, then try Sync now again.";
    case "popup_closed":
    case "cancelled":
      return "Google sign-in was cancelled or the popup was closed. Use Connect Google Drive to try again.";
    case "access_denied":
      return "Google access was denied. Approve the Drive permission for this app, then try again.";
    case "immediate_failed":
    case "consent_required":
    case "interaction_required":
      return "Google sign-in needs approval again. Use Connect Google Drive, then Sync now.";
    case "invalid_client":
      return `Google rejected the OAuth Client ID${detail}. Check that the pasted ID is the Web application client from this project.`;
    case "origin_mismatch":
    case "idpiframe_initialization_failed":
      return `Google did not recognise this site's origin${detail}. Add ${window.location.origin} under Authorised JavaScript origins (scheme + host + port only, no path), wait a few minutes, then try again.`;
    default:
      return `Google sign-in failed (${code || "unknown"})${detail}. Try Connect Google Drive again.`;
  }
}

function handleTokenResponse(resp) {
  if (resp?.access_token) {
    accessToken = resp.access_token;
    tokenExpiry = Date.now() + (Number(resp.expires_in || 3600) - 120) * 1000;
    settlePending(null, accessToken);
  } else {
    settlePending(new Error(tokenErrorMessage(resp?.error, resp?.error_description)));
  }
}

function handleTokenError(err) {
  settlePending(new Error(tokenErrorMessage(err?.type || err?.error, err?.details || err?.message || "")));
}

function initTokenClient(clientId) {
  // Recreate the client when the configured Client ID changes.
  if (tokenClient && tokenClientId === clientId) return tokenClient;
  tokenClientId = clientId;
  tokenClient = window.google.accounts.oauth2.initTokenClient({
    client_id: clientId,
    scope: DRIVE_SCOPE,
    callback: handleTokenResponse,
    error_callback: handleTokenError,
  });
  // Some GIS builds / test doubles read `client.callback` at response time;
  // point it at the same stable handler (harmless when already captured).
  try { tokenClient.callback = handleTokenResponse; } catch { /* config callback still applies */ }
  return tokenClient;
}

export function requestAccessToken({ prompt = "" } = {}) {
  if (pendingRequest) return pendingRequest.promise;
  let resolvePromise;
  let rejectPromise;
  const promise = new Promise((resolve, reject) => { resolvePromise = resolve; rejectPromise = reject; });
  pendingRequest = { resolve: resolvePromise, reject: rejectPromise, promise };
  try {
    initTokenClient(currentClientId);
    try { tokenClient.callback = handleTokenResponse; } catch { /* config callback still applies */ }
    tokenClient.requestAccessToken({ prompt });
  } catch (err) {
    pendingRequest = null;
    rejectPromise(err instanceof Error ? err : new Error(String(err)));
  }
  return promise;
}

let currentClientId = "";

export async function connectDrive() {
  const settings = await getSettings();
  if (!settings.googleClientId) throw new SyncNotConfiguredError();
  if (settings.googleClientId !== tokenClientId) { accessToken = null; tokenExpiry = 0; }
  currentClientId = settings.googleClientId;
  await loadGis();
  await requestAccessToken({ prompt: "consent" });
  return true;
}

async function ensureToken({ interactive = false } = {}) {
  const settings = await getSettings();
  if (!settings.googleClientId) throw new SyncNotConfiguredError();
  // A cached token belongs to the Client ID it was minted for; never reuse
  // it after the configured ID changes.
  if (settings.googleClientId !== tokenClientId) { accessToken = null; tokenExpiry = 0; }
  currentClientId = settings.googleClientId;
  await loadGis();
  if (accessToken && Date.now() < tokenExpiry) return accessToken;
  // Manual Sync now / Connect come from a click: ask for consent directly
  // so the popup opens inside the user gesture. Background sync stays
  // silent-only and never surprises the user with a popup.
  await requestAccessToken({ prompt: interactive ? "consent" : "" });
  return accessToken;
}

async function driveRequest(path, { method = "GET", body, contentType } = {}) {
  const token = await ensureToken();
  const res = await fetch(`https://www.googleapis.com/drive/v3${path}`, {
    method,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(contentType ? { "Content-Type": contentType } : {}),
    },
    body,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`Drive request failed (${res.status}): ${text.slice(0, 200)}`);
  }
  return res;
}

// The canonical sync file for this session. Set by listSyncFiles() to the
// most recently modified candidate, so all devices converge on one file
// even if earlier versions accidentally created duplicates in appData.
let activeSyncFileId = null;

async function listSyncFiles() {
  const q = encodeURIComponent(`name = '${SYNC_FILE_NAME}' and trashed = false`);
  const res = await driveRequest(
    `/files?q=${q}&spaces=appDataFolder&pageSize=100&fields=files(id,name,modifiedTime,version)`,
  );
  const data = await res.json();
  const files = [...(data.files || [])].sort((a, b) => {
    const byTime = (Date.parse(b.modifiedTime || "") || 0) - (Date.parse(a.modifiedTime || "") || 0);
    return byTime !== 0 ? byTime : String(a.id).localeCompare(String(b.id));
  });
  activeSyncFileId = files[0]?.id || null;
  return files;
}

async function downloadSyncFileById(fileId) {
  const res = await driveRequest(`/files/${encodeURIComponent(fileId)}?alt=media`);
  return res.json();
}

export async function driveDownload() {
  const files = await listSyncFiles();
  if (!files.length) return null;
  // Merge EVERY candidate snapshot: if an older duplicate file holds records
  // that never reached the canonical file, they are recovered here instead
  // of being silently abandoned. Per-record newest-wins still applies.
  let combined = null;
  for (const file of files) {
    const snapshot = await downloadSyncFileById(file.id);
    combined = combined ? mergeSnapshots(combined, snapshot).merged : snapshot;
  }
  return combined;
}

async function uploadFileContent(fileId, snapshot) {
  const token = await ensureToken();
  const blob = new Blob([JSON.stringify(snapshot)], { type: "application/json" });
  // Media replacement MUST use the /upload/ endpoint. The metadata endpoint
  // (/drive/v3/files/{id}) treats the body as File properties, ignores the
  // snapshot fields and returns success WITHOUT changing file content —
  // that silent no-op is what previously stranded one device's records.
  const res = await fetch(
    `https://www.googleapis.com/upload/drive/v3/files/${encodeURIComponent(fileId)}?uploadType=media`,
    {
      method: "PATCH",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: blob,
    },
  );
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`Drive upload failed (${res.status}): ${text.slice(0, 200)}`);
  }
  await res.arrayBuffer().catch(() => null);
}

function sameRecordSets(a, b) {
  if (!a || !b) return false;
  for (const store of ["customers", "documents", "payments", "counters"]) {
    const toMap = (rows) => new Map((rows || []).filter((r) => recordKey(r)).map((r) => [recordKey(r), JSON.stringify(r)]));
    const ma = toMap(a[store]);
    const mb = toMap(b[store]);
    if (ma.size !== mb.size) return false;
    for (const [key, value] of ma) if (mb.get(key) !== value) return false;
  }
  return JSON.stringify(a.settings || null) === JSON.stringify(b.settings || null);
}

async function verifyUploadedSnapshot(fileId, expected) {
  const readBack = await downloadSyncFileById(fileId);
  if (!sameRecordSets(expected, readBack)) {
    throw new Error(
      "Google Drive upload could not be verified after writing. Your records are safe on this device — run Sync now again before relying on another device.",
    );
  }
}

export async function driveUpload(snapshot) {
  const fileId = activeSyncFileId || (await listSyncFiles())[0]?.id || null;
  if (fileId) {
    await uploadFileContent(fileId, snapshot);
    activeSyncFileId = fileId;
    await verifyUploadedSnapshot(fileId, snapshot);
    return fileId;
  }
  const blob = new Blob([JSON.stringify(snapshot)], { type: "application/json" });
  const metadata = { name: SYNC_FILE_NAME, parents: ["appDataFolder"] };
  const form = new FormData();
  form.append("metadata", new Blob([JSON.stringify(metadata)], { type: "application/json" }));
  form.append("file", blob, SYNC_FILE_NAME);
  const token = await ensureToken();
  const res = await fetch("https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart", {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
    body: form,
  });
  if (!res.ok) throw new Error(`Drive upload failed (${res.status}).`);
  const data = await res.json();
  activeSyncFileId = data.id;
  await verifyUploadedSnapshot(data.id, snapshot);
  return data.id;
}

// ---------- Orchestration ----------

// One sync at a time: a manual Sync now while the 10-minute timer is already
// running (or a double-click) joins the in-flight run instead of starting a
// second token popup / Drive transfer that could clobber the first.
let syncInFlight = null;

export function syncNow(options = {}) {
  if (syncInFlight) return syncInFlight;
  syncInFlight = syncNowOnce(options).finally(() => { syncInFlight = null; });
  return syncInFlight;
}

async function syncNowOnce({ force = false, interactive = false } = {}) {
  const settings = await getSettings();
  if (!settings.googleClientId) throw new SyncNotConfiguredError();
  if (!settings.syncEnabled && !force) {
    return { skipped: true, reason: "Sync is switched off in Settings." };
  }
  // Manual Sync now: obtain/refresh the token FIRST, while the click's user
  // activation is still fresh, before any snapshot building or Drive calls.
  // (Deferring the popup until after those awaits made browsers block it,
  // and the old error mapping then wrongly blamed the Client ID / origins.)
  if (interactive) await ensureToken({ interactive: true });
  const deviceId = await getDeviceId();
  const local = await buildLocalSnapshot(deviceId);
  const remote = await driveDownload().catch((err) => {
    // Keep configuration errors recognisable; wrap only transport failures.
    if (err instanceof SyncNotConfiguredError) throw err;
    throw new Error(`Could not reach Google Drive: ${err.message}`);
  });
  const { merged, conflicts } = remote
    ? mergeSnapshots(local, remote)
    : { merged: local, conflicts: 0 };
  // Always apply the merged snapshot locally. applySnapshot only puts
  // records by ID (it never clears the database), so this is additive and
  // idempotent: the local database converges to the union of both devices.
  const changed = remote && JSON.stringify(merged) !== JSON.stringify(local);
  if (remote) await applySnapshot(merged, deviceId);
  const pushed = await driveUpload(merged);
  const meta = await (await import("./db.js")).getById("syncMeta", "app").catch(() => null);
  await put("syncMeta", {
    ...(meta || {}),
    id: "app",
    deviceId,
    lastSyncAt: Date.now(),
    lastSyncResult: conflicts ? `Synced with ${conflicts} conflict(s) resolved (newest kept).` : "Synced OK.",
    lastConflicts: conflicts,
    remoteRev: pushed ? String(Date.now()) : "",
  });
  return { ok: true, conflicts, pushed: !!pushed, changed };
}

export async function getSyncStatus() {
  const meta = await (await import("./db.js")).getById("syncMeta", "app").catch(() => null);
  const settings = await getSettings();
  return { configured: !!settings.googleClientId, enabled: !!settings.syncEnabled, ...(meta || {}) };
}

export function disconnectDrive() {
  const token = accessToken;
  accessToken = null;
  tokenExpiry = 0;
  if (window.google?.accounts?.oauth2?.revoke && token) {
    try { window.google.accounts.oauth2.revoke(token); } catch { /* noop */ }
  }
}
