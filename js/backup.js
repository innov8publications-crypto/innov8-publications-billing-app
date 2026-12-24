// Local JSON backup export / restore. Works with no network and no Google
// account — the recommended disaster-recovery path. The file contains the
// full dataset, so store it somewhere safe (it is not encrypted in v1).

import { buildLocalSnapshot, mergeSnapshots, applySnapshot } from "./sync.js";
import { getDeviceId } from "./store.js";

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function exportBackup() {
  const deviceId = await getDeviceId();
  const snapshot = await buildLocalSnapshot(deviceId);
  const stamp = new Date().toISOString().slice(0, 10);
  downloadBlob(
    new Blob([JSON.stringify(snapshot, null, 2)], { type: "application/json" }),
    `innov8-billing-backup-${stamp}.json`,
  );
  return snapshot;
}

export async function importBackup(file) {
  const text = await file.text();
  let parsed;
  try {
    parsed = JSON.parse(text);
  } catch {
    throw new Error("That file is not valid JSON. Choose an INNOV8 BILLING backup exported from this app.");
  }
  const deviceId = await getDeviceId();
  const local = await buildLocalSnapshot(deviceId);
  const { merged, conflicts } = mergeSnapshots(local, parsed);
  await applySnapshot(merged, deviceId);
  return { conflicts, counts: {
    customers: merged.customers.length,
    documents: merged.documents.length,
    payments: merged.payments.length,
  } };
}
