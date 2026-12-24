// Minimal promise wrapper around IndexedDB.
// Stores: customers, documents, payments, counters, settings, syncMeta.
// Every read/write goes through here so the app works with no network.

const DB_NAME = "innov8-billing";
const DB_VERSION = 1;
const STORES = ["customers", "documents", "payments", "counters", "settings", "syncMeta"];

let dbPromise = null;

export function openDB() {
  if (!dbPromise) {
    dbPromise = new Promise((resolve, reject) => {
      const req = indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = () => {
        const db = req.result;
        for (const name of STORES) {
          if (db.objectStoreNames.contains(name)) continue;
          // Counters are keyed by their composite key ("INV-26"), others by "id".
          db.createObjectStore(name, { keyPath: name === "counters" ? "key" : "id" });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
      req.onblocked = () => reject(new Error("IndexedDB upgrade blocked by another open tab. Close other INNOV8 BILLING tabs."));
    }).catch((err) => {
      dbPromise = null;
      throw err;
    });
  }
  return dbPromise;
}

function promisifyRequest(req) {
  return new Promise((resolve, reject) => {
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

function storeNamesFor(names) {
  return Array.isArray(names) ? names : [names];
}

/**
 * Run a transaction. `fn` receives an api with async get/put/all/remove bound
 * to that transaction. Await requests sequentially inside fn — do NOT await
 * unrelated promises inside, or the transaction may auto-commit.
 */
export async function tx(names, mode, fn) {
  const db = await openDB();
  const storeList = storeNamesFor(names);
  return new Promise((resolve, reject) => {
    const txn = db.transaction(storeList, mode);
    let fnResult;
    let fnError = null;
    // Attach handlers BEFORE running fn so completion is never missed.
    txn.oncomplete = () => (fnError ? reject(fnError) : resolve(fnResult));
    txn.onerror = () => reject(txn.error || fnError || new Error("Transaction error"));
    txn.onabort = () => reject(fnError || txn.error || new Error("Transaction aborted"));
    const api = {
      async get(store, key) {
        return promisifyRequest(txn.objectStore(store).get(key));
      },
      async put(store, value) {
        return promisifyRequest(txn.objectStore(store).put(value));
      },
      async all(store) {
        return promisifyRequest(txn.objectStore(store).getAll());
      },
      async remove(store, key) {
        return promisifyRequest(txn.objectStore(store).delete(key));
      },
    };
    Promise.resolve()
      .then(() => fn(api))
      .then((r) => { fnResult = r; })
      .catch((err) => {
        fnError = err;
        try { txn.abort(); } catch { /* already finished */ }
      });
  });
}

export async function getAll(store) {
  return tx(store, "readonly", (api) => api.all(store));
}
export async function getById(store, id) {
  return tx(store, "readonly", (api) => api.get(store, id));
}
export async function put(store, value) {
  return tx(store, "readwrite", (api) => api.put(store, value));
}
export async function remove(store, id) {
  return tx(store, "readwrite", (api) => api.remove(store, id));
}
