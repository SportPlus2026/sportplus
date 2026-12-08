// Avvio di Firebase, condiviso da app e dashboard admin.
import {
  initializeApp, getAuth, setPersistence, indexedDBLocalPersistence, browserLocalPersistence,
  initializeFirestore, persistentLocalCache, persistentSingleTabManager
} from '../vendor/firebase.js';
import { firebaseConfig } from '../firebase-config.js';

export const app = initializeApp(firebaseConfig);
export const auth = getAuth(app);
auth.languageCode = 'it';
// Login ricordato anche dopo la chiusura dell'app.
setPersistence(auth, indexedDBLocalPersistence).catch(() => setPersistence(auth, browserLocalPersistence));

let firestore;
try {
  // Cache locale: l'app si apre subito anche con rete lenta.
  firestore = initializeFirestore(app, { localCache: persistentLocalCache({ tabManager: persistentSingleTabManager() }) });
} catch {
  firestore = initializeFirestore(app, {});
}
export const db = firestore;

// L'app è installata sulla Home (PWA)?
export function isStandalone() {
  return window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true;
}
