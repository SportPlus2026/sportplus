// Configurazione pubblica del progetto Firebase "sportplus-20-26" (account alecinefra74).
// Questi valori non sono segreti: identificano il progetto e stanno nel sito.
// La sicurezza dei dati è garantita dalle regole di Firestore.
export const firebaseConfig = {
  apiKey: "AIzaSyDDXnqoAcB8RofTsCoAACxMHFXxXP4k9ek",
  // Dominio di login uguale a quello del sito: evita i blocchi dell'accesso
  // con Google sull'app installata su iPhone.
  authDomain: "sportplus-20-26.web.app",
  projectId: "sportplus-20-26",
  storageBucket: "sportplus-20-26.firebasestorage.app",
  messagingSenderId: "798511413524",
  appId: "1:798511413524:web:18c026406d9acaba446a01"
  // measurementId omesso: Analytics non viene usato (niente cookie di tracciamento).
};

// Chiave pubblica per le notifiche push (Cloud Messaging → Certificati push web).
export const VAPID_KEY = "BODKQPr6TRvX1FyO2sgYlchPloM0vI9ZSgw2j7cGmtc4lD8zBkHTaGEmjU-woW2Y7vHAi5QT-wwWBowIV3N_GgA";

// Contatto pubblico per "Richiedi l'accesso" e rinnovi (da confermare).
export const CONTACT_EMAIL = "sportplus.appweb.2026@gmail.com";
