// Solo le funzioni Firebase usate dall'app: il pacchetto resta leggero.
export { initializeApp } from 'firebase/app';
export {
  getAuth, onAuthStateChanged, signInWithPopup, signInWithRedirect, getRedirectResult,
  GoogleAuthProvider, signInWithEmailAndPassword, createUserWithEmailAndPassword,
  sendEmailVerification, sendPasswordResetEmail, signOut, setPersistence,
  browserLocalPersistence, indexedDBLocalPersistence
} from 'firebase/auth';
export {
  initializeFirestore, persistentLocalCache, persistentSingleTabManager,
  doc, getDoc, setDoc, updateDoc, deleteDoc, collection, query, where, orderBy, limit,
  onSnapshot, getDocs, writeBatch, serverTimestamp, Timestamp
} from 'firebase/firestore';
export { getMessaging, getToken, deleteToken, isSupported } from 'firebase/messaging';
