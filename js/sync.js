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
    for (const r of localRows) byId.set(recordKey(r), r);
    for (const r of remoteRows) {
      const existing = byId.get(recordKey(r));
      if (!existing) {
        byId.set(recordKey(r), r);
      } else if (JSON.stringify(existing) !== JSON.stringify(r)) {
        conflicts += 1;
        if (isNewer(r, existing)) byId.set(recordKey(r), r);
      }
    }
    merged[store] = [...byId.values()];
  }
  // Counters: always take the maximum `next` — numbers must never re-issue.
  const counters = new Map();
  for (const r of [...(local?.counters || []), ...(remote?.counters || [])]) {
    const cur = counters.get(r.key);
    if (!cur || (r.next || 0) > (cur.next || 0)) counters.set(r.key, r);
  }
  merged.counters = [...counters.values()];
  // Settings: newest wins, same rule as records.
  const ls = local?.settings;
  const rs = remote?.settings;
  merged.settings = isNewer(rs, ls) ? rs : ls;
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
// threw inside error_callback and the promise hung forever).
let pendingRequest = null;

function handleTokenError(err) {
  const pending = pendingRequest;
  pendingRequest = null;
  if (err?.type === "popup_closed" || err?.type === "cancelled" || err?.type === "access_denied") {
    pending?.reject(new Error("Google sign-in was cancelled. Reconnect Google Drive to try again."));
  } else {
    pending?.reject(new Error(`Google sign-in error: ${err?.type || "unknown"}. Check the Client ID and authorised JavaScript origins.`));
  }
}

function initTokenClient(clientId) {
  // Recreate the client when the configured Client ID changes.
  if (tokenClient && tokenClientId === clientId) return tokenClient;
  tokenClientId = clientId;
  tokenClient = window.google.accounts.oauth2.initTokenClient({
    client_id: clientId,
    scope: DRIVE_SCOPE,
    callback: () => {}, // wired per-request below
    error_callback: handleTokenError,
  });
  return tokenClient;
}

export function requestAccessToken({ prompt = "" } = {}) {
  return new Promise((resolve, reject) => {
    initTokenClient(currentClientId);
    pendingRequest = { resolve, reject };
    tokenClient.callback = (resp) => {
      const pending = pendingRequest;
      pendingRequest = null;
      if (resp?.access_token) {
        accessToken = resp.access_token;
        tokenExpiry = Date.now() + (Number(resp.expires_in || 3600) - 120) * 1000;
        pending?.resolve(accessToken);
      } else {
        pending?.reject(new Error("Google did not return an access token."));
      }
    };
    try {
      tokenClient.requestAccessToken({ prompt });
    } catch (err) {
      pendingRequest = null;
      reject(err);
    }
  });
}

let currentClientId = "";

export async function connectDrive() {
  const settings = await getSettings();
  if (!settings.googleClientId) throw new SyncNotConfiguredError();
  currentClientId = settings.googleClientId;
  await loadGis();
  await requestAccessToken({ prompt: "consent" });
  return true;
}

async function ensureToken() {
  const settings = await getSettings();
  if (!settings.googleClientId) throw new SyncNotConfiguredError();
  currentClientId = settings.googleClientId;
  await loadGis();
  if (accessToken && Date.now() < tokenExpiry) return accessToken;
  // Try silent first; if it fails the user may need to approve again.
  try {
    await requestAccessToken({ prompt: "" });
  } catch {
    await requestAccessToken({ prompt: "consent" });
  }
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

async function findSyncFile() {
  const q = encodeURIComponent(`name = '${SYNC_FILE_NAME}' and trashed = false`);
  const res = await driveRequest(`/files?q=${q}&spaces=appDataFolder&fields=files(id,name,modifiedTime,version)`);
  const data = await res.json();
  return data.files?.[0] || null;
}

export async function driveDownload() {
  const file = await findSyncFile();
  if (!file) return null;
  const res = await driveRequest(`/files/${file.id}?alt=media`);
  return res.json();
}

export async function driveUpload(snapshot) {
  const file = await findSyncFile();
  const blob = new Blob([JSON.stringify(snapshot)], { type: "application/json" });
  if (file) {
    const res = await driveRequest(`/files/${file.id}?uploadType=media`, { method: "PATCH", body: blob, contentType: "application/json" });
    await res.arrayBuffer();
    return file.id;
  }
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
  return data.id;
}

// ---------- Orchestration ----------

export async function syncNow({ force = false } = {}) {
  const settings = await getSettings();
  if (!settings.googleClientId) throw new SyncNotConfiguredError();
  if (!settings.syncEnabled && !force) {
    return { skipped: true, reason: "Sync is switched off in Settings." };
  }
  const deviceId = await getDeviceId();
  const local = await buildLocalSnapshot(deviceId);
  const remote = await driveDownload().catch((err) => {
    throw new Error(`Could not reach Google Drive: ${err.message}`);
  });
  const { merged, conflicts } = remote
    ? mergeSnapshots(local, remote)
    : { merged: local, conflicts: 0 };
  // Write merged state locally only when the merge brought something new in.
  const changed = remote && JSON.stringify(merged) !== JSON.stringify(local);
  if (changed) await applySnapshot(merged, deviceId);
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
