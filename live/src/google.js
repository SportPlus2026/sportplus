// Accesso a Firestore e alle notifiche (FCM) con l'account di servizio,
// via REST: niente librerie, funziona dentro Cloudflare Workers.

const b64url = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const b64urlStr = (s) => b64url(new TextEncoder().encode(s));

export async function accessToken(sa, fetchFn = fetch, now = Date.now()) {
  const pem = sa.private_key.replace(/-----[^-]+-----/g, '').replace(/\s+/g, '');
  const der = Uint8Array.from(atob(pem), (c) => c.charCodeAt(0));
  const key = await crypto.subtle.importKey('pkcs8', der, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['sign']);
  const iat = Math.floor(now / 1000);
  const head = b64urlStr(JSON.stringify({ alg: 'RS256', typ: 'JWT' }));
  const body = b64urlStr(JSON.stringify({ iss: sa.client_email, aud: 'https://oauth2.googleapis.com/token', iat, exp: iat + 3600,
    scope: 'https://www.googleapis.com/auth/datastore https://www.googleapis.com/auth/firebase.messaging' }));
  const sig = await crypto.subtle.sign('RSASSA-PKCS1-v1_5', key, new TextEncoder().encode(head + '.' + body));
  const res = await fetchFn('https://oauth2.googleapis.com/token', { method: 'POST', headers: { 'content-type': 'application/x-www-form-urlencoded' },
    body: 'grant_type=urn%3Aietf%3Aparams%3Aoauth%3Agrant-type%3Ajwt-bearer&assertion=' + head + '.' + body + '.' + b64url(sig) });
  if (!res.ok) throw new Error('token ' + res.status);
  return (await res.json()).access_token;
}

// ── Valori Firestore ⇄ JavaScript ──
export function enc(v) {
  if (v === null || v === undefined) return { nullValue: null };
  if (v instanceof Date) return { timestampValue: v.toISOString() };
  if (typeof v === 'boolean') return { booleanValue: v };
  if (typeof v === 'number') return Number.isInteger(v) ? { integerValue: String(v) } : { doubleValue: v };
  if (typeof v === 'string') return { stringValue: v };
  if (Array.isArray(v)) return { arrayValue: { values: v.map(enc) } };
  return { mapValue: { fields: encFields(v) } };
}
export const encFields = (o) => Object.fromEntries(Object.entries(o).filter(([, x]) => x !== undefined).map(([k, x]) => [k, enc(x)]));
export function dec(v) {
  if (!v) return null;
  if ('nullValue' in v) return null;
  if ('booleanValue' in v) return v.booleanValue;
  if ('integerValue' in v) return Number(v.integerValue);
  if ('doubleValue' in v) return Number(v.doubleValue);
  if ('stringValue' in v) return v.stringValue;
  if ('timestampValue' in v) return new Date(v.timestampValue);
  if ('arrayValue' in v) return (v.arrayValue.values || []).map(dec);
  if ('mapValue' in v) return decFields(v.mapValue.fields || {});
  if ('referenceValue' in v) return v.referenceValue;
  return null;
}
export const decFields = (f) => Object.fromEntries(Object.entries(f || {}).map(([k, x]) => [k, dec(x)]));

export class Firestore {
  constructor(projectId, token, fetchFn = fetch) {
    this.base = `https://firestore.googleapis.com/v1/projects/${projectId}/databases/(default)/documents`;
    this.token = token; this.f = fetchFn; this.reads = 0; this.writes = 0;
  }
  h() { return { authorization: 'Bearer ' + this.token, 'content-type': 'application/json' }; }
  async get(path) {
    this.reads++;
    const r = await this.f(`${this.base}/${path}`, { headers: this.h() });
    if (r.status === 404) return null;
    if (!r.ok) throw new Error(`get ${path} ${r.status}`);
    const d = await r.json();
    return { data: decFields(d.fields), updateTime: d.updateTime, name: d.name };
  }
  // Scrive solo i campi indicati; con updateTime scrive solo se il documento non è cambiato nel frattempo.
  async patch(path, data, { updateTime = null, mask = Object.keys(data) } = {}) {
    this.writes++;
    const q = mask.map((m) => 'updateMask.fieldPaths=' + encodeURIComponent(m)).join('&') + (updateTime ? '&currentDocument.updateTime=' + encodeURIComponent(updateTime) : '');
    const r = await this.f(`${this.base}/${path}?${q}`, { method: 'PATCH', headers: this.h(), body: JSON.stringify({ fields: encFields(data) }) });
    if (!r.ok) throw new Error(`patch ${path} ${r.status}`);
    return r.json();
  }
  async del(path) { this.writes++; const r = await this.f(`${this.base}/${path}`, { method: 'DELETE', headers: this.h() }); return r.ok; }
  async list(path) {
    this.reads++;
    const r = await this.f(`${this.base}/${path}?pageSize=300`, { headers: this.h() });
    if (!r.ok) return [];
    const d = await r.json();
    return (d.documents || []).map((x) => ({ id: x.name.split('/').pop(), data: decFields(x.fields) }));
  }
  // Tutte le giocate aperte di tutti gli utenti
  async openBets() {
    const r = await this.f(`${this.base}:runQuery`, { method: 'POST', headers: this.h(), body: JSON.stringify({ structuredQuery: {
      from: [{ collectionId: 'bets', allDescendants: true }],
      where: { fieldFilter: { field: { fieldPath: 'status' }, op: 'EQUAL', value: { stringValue: 'open' } } } } }) });
    if (!r.ok) throw new Error('openBets ' + r.status);
    const rows = (await r.json()).filter((x) => x.document);
    this.reads += Math.max(1, rows.length);
    return rows.map((x) => {
      const rel = x.document.name.split('/documents/')[1]; // users/{uid}/bets/{id}
      const parts = rel.split('/');
      return { path: rel, uid: parts[1], id: parts[3], updateTime: x.document.updateTime, data: decFields(x.document.fields) };
    });
  }
}

// Notifica a un telefono; false se il token non è più valido (da cancellare)
export async function sendPush(projectId, token, deviceToken, msg, fetchFn = fetch) {
  const r = await fetchFn(`https://fcm.googleapis.com/v1/projects/${projectId}/messages:send`, {
    method: 'POST', headers: { authorization: 'Bearer ' + token, 'content-type': 'application/json' },
    body: JSON.stringify({ message: { token: deviceToken, data: Object.fromEntries(Object.entries(msg).map(([k, v]) => [k, String(v)])),
      webpush: { headers: { Urgency: 'high', TTL: '43200' } } } }) });
  if (r.ok) return 'ok';
  const t = await r.text();
  return r.status === 404 || /UNREGISTERED|SENDER_ID_MISMATCH/.test(t) ? 'gone' : 'error';
}
