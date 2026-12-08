// Decide cosa può vedere chi ha fatto il login.
// Funzione pura: la stessa logica delle regole di Firestore, usata
// dall'interfaccia per mostrare la schermata giusta. (La sicurezza vera
// resta nelle regole: questa serve solo a dare il messaggio corretto.)

export function resolveAccess({ user, isAdmin, sub, now = new Date() }) {
  if (!user) return { screen: 'login' };
  if (!user.email) return { screen: 'blocked', reason: 'noemail' };
  if (!user.emailVerified) return { screen: 'verify' };
  if (isAdmin) return { screen: 'app', role: 'admin' };
  if (!sub) return { screen: 'blocked', reason: 'none' };
  if (sub.status === 'suspended') return { screen: 'blocked', reason: 'suspended' };
  if (!(sub.expiresAt instanceof Date) || sub.expiresAt.getTime() <= now.getTime()) {
    return { screen: 'blocked', reason: 'expired', expiresAt: sub.expiresAt };
  }
  return { screen: 'app', role: 'user', expiresAt: sub.expiresAt };
}

export const BLOCK_MESSAGES = {
  none: {
    title: 'Abbonamento non attivo',
    text: 'Questa email non risulta abilitata a Sport+. Se hai già pagato, scrivici indicando l’email con cui accedi.',
    subject: 'Richiesta accesso Sport+'
  },
  expired: {
    title: 'Abbonamento scaduto',
    text: 'Il tuo abbonamento è scaduto. Le tue giocate restano salvate: rinnova per tornare a usare l’app.',
    subject: 'Rinnovo Sport+'
  },
  suspended: {
    title: 'Accesso sospeso',
    text: 'Il tuo accesso è stato sospeso. Scrivici per avere informazioni.',
    subject: 'Accesso sospeso Sport+'
  },
  noemail: {
    title: 'Email mancante',
    text: 'L’account con cui hai fatto l’accesso non ha un indirizzo email. Accedi con Google o con email e password.',
    subject: 'Problema di accesso Sport+'
  }
};

// Messaggi in italiano per gli errori di Firebase Auth.
export function authErrorMessage(code) {
  const map = {
    'auth/invalid-credential': 'Email o password non corrette.',
    'auth/wrong-password': 'Email o password non corrette.',
    'auth/user-not-found': 'Nessun account con questa email. Se è il primo accesso, crea la password.',
    'auth/invalid-email': 'L’email non è valida.',
    'auth/email-already-in-use': 'Esiste già un account con questa email: usa "Entra" oppure "Password dimenticata".',
    'auth/weak-password': 'La password deve avere almeno 8 caratteri.',
    'auth/too-many-requests': 'Troppi tentativi. Riprova tra qualche minuto.',
    'auth/network-request-failed': 'Connessione assente. Controlla la rete e riprova.',
    'auth/popup-closed-by-user': 'Accesso con Google annullato.',
    'auth/cancelled-popup-request': 'Accesso con Google annullato.',
    'auth/account-exists-with-different-credential': 'Questa email è già registrata con un altro metodo di accesso.',
    'auth/unauthorized-domain': 'Questo indirizzo non è autorizzato per l’accesso.'
  };
  return map[code] || 'Si è verificato un errore. Riprova.';
}

export function mailtoLink(to, subject, body = '') {
  const q = new URLSearchParams({ subject });
  if (body) q.set('body', body);
  return `mailto:${to}?${q.toString().replace(/\+/g, '%20')}`;
}
