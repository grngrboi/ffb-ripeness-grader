// Offline storage in IndexedDB: saved grades and an optional user-loaded model.

const DB_NAME = 'ffb-grader';
const DB_VERSION = 1;
let dbPromise = null;

function db() {
  if (!dbPromise) {
    dbPromise = new Promise((resolve, reject) => {
      const req = indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = () => {
        const d = req.result;
        if (!d.objectStoreNames.contains('grades')) {
          const s = d.createObjectStore('grades', { keyPath: 'id' });
          s.createIndex('time', 'time');
        }
        if (!d.objectStoreNames.contains('kv')) d.createObjectStore('kv');
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
  }
  return dbPromise;
}

function tx(store, mode, fn) {
  return db().then(d => new Promise((resolve, reject) => {
    const t = d.transaction(store, mode);
    const s = t.objectStore(store);
    let out;
    Promise.resolve(fn(s)).then(r => { out = r; });
    t.oncomplete = () => resolve(out);
    t.onerror = () => reject(t.error);
    t.onabort = () => reject(t.error);
  }));
}

const reqP = r => new Promise((res, rej) => { r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });

export const grades = {
  add: rec => tx('grades', 'readwrite', s => reqP(s.put(rec))),
  remove: id => tx('grades', 'readwrite', s => reqP(s.delete(id))),
  clear: () => tx('grades', 'readwrite', s => reqP(s.clear())),
  all: () => tx('grades', 'readonly', s => reqP(s.getAll()))
    .then(list => list.sort((a, b) => b.time - a.time)),
};

export const kv = {
  get: key => tx('kv', 'readonly', s => reqP(s.get(key))),
  set: (key, val) => tx('kv', 'readwrite', s => reqP(s.put(val, key))),
  del: key => tx('kv', 'readwrite', s => reqP(s.delete(key))),
};

export async function requestPersistence() {
  try { if (navigator.storage?.persist) await navigator.storage.persist(); } catch { /* optional */ }
}
