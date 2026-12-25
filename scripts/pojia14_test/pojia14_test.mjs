import { EventEmitter } from 'node:events';
import { readFileSync } from 'node:fs';
import { registerLifecycleRoutes } from './lifecycle_index.mjs';

let passed = 0;
const ok = (name, cond) => { if (!cond) throw new Error('FAIL: ' + name); passed++; console.log('PASS', name); };
const logs = [];
const origLog = console.log;
console.log = (...a) => { if (String(a[0]).startsWith('[pojia-lifecycle]')) logs.push(a.join(' ')); else origLog(...a); };

// ---- 1. Swift EngineLifecycle.send ack contract (pojia14: no forced close) ----
function swiftAckAccepts(ack, foreground, continuous, revision) {
  if (ack.v !== 1) return 'v';
  if (ack.observationRevision !== revision) return 'observationRevision';
  if (ack.host?.foreground !== foreground) return 'host.foreground';
  if (ack.nativeHost?.available !== 1) return 'nativeHost.available';
  if (ack.nativeHost?.clockFailed !== 0) return 'nativeHost.clockFailed';
  if ((ack.host?.computePermission === 'granted') !== continuous) return 'computePermission';
  if (ack.closed !== false) return 'closed';
  if (ack.blocked !== false) return 'blocked';
  return null;
}
async function postHost(handlers, foreground, continued, revision) {
  const handler = handlers['/dsh-go/v1/lifecycle'];
  const req = new EventEmitter();
  req.method = 'POST'; req.url = '/dsh-go/v1/lifecycle'; req.headers = { 'content-type': 'application/json' };
  const body = JSON.stringify({ operation: 'host', revision, foreground,
    computePermission: continued ? 'granted' : 'denied' });
  setImmediate(() => { req.emit('data', Buffer.from(body)); req.emit('end'); });
  let status = 0, headers = {}, payload = '';
  const res = { writeHead(s, h) { status = s; headers = h; }, end(b) { payload = b ? b.toString() : ''; } };
  await handler(req, res);
  return { status, headers, ack: JSON.parse(payload) };
}
for (const sc of [
  { name: 'foreground normal', foreground: true, continued: false, coordinator: {
      observeHost: async () => ({ v: 1, paused: false, nativeHost: { available: 1, foreground: 0, clockFailed: 0, phase: 7 },
        host: { foreground: false, computePermission: 'granted' }, closed: false, blocked: true }) } },
  { name: 'foreground + continued', foreground: true, continued: true, coordinator: {
      observeHost: async () => ({ v: 1, paused: true, nativeHost: null, closed: false, blocked: true }),
      resume: async () => {} } },
  { name: 'background continuous', foreground: false, continued: true, coordinator: {
      observeHost: async () => ({ v: 1, paused: false, nativeHost: { available: 0, clockFailed: 1 }, closed: false, blocked: true }) } },
  { name: 'blocked coordinator', foreground: true, continued: false, coordinator: {
      observeHost: async () => { throw new Error('ERR_OHOS_LIFECYCLE_BLOCKED'); } } },
]) {
  const handlers = {};
  const ctx = { effect(fn) { fn(); return () => {}; },
    webServer: { register(route) { handlers[route.path] = route.handler; return () => {}; } } };
  registerLifecycleRoutes(ctx, sc.coordinator, { status: () => ({ ok: true }) });
  const r = await postHost(handlers, sc.foreground, sc.continued, 7);
  const continuous = !sc.foreground && sc.continued;
  ok('http 200 ' + sc.name, r.status === 200);
  ok('no forced connection close ' + sc.name, r.headers.connection !== 'close');
  ok('swift ack ' + sc.name, swiftAckAccepts(r.ack, sc.foreground, continuous, 7) === null);
}
ok('host-ack diagnostic log', logs.some(l => l.includes('[pojia-lifecycle] host-ack')));

// ---- 2. Execute real authorizeIndex() source with minimal stubs ----
const authSrc = readFileSync('./auth_token.js', 'utf8');
const start = authSrc.indexOf('\tauthorizeIndex(req, res, secure = false) {');
const end = authSrc.indexOf('\texchange(req, res, secure, authority, renewal) {', start);
if (start < 0 || end < 0) throw new Error('authorizeIndex source not found');
const methodSrc = authSrc.slice(start, end);
const header = (headers, name) => {
  const k = Object.keys(headers).find(x => x.toLowerCase() === name.toLowerCase());
  return k === undefined ? void 0 : headers[k];
};
const Cls = new Function('header', 'TOKEN_QUERY', 'tokenMatches', 'requestAudience', `
  return class {
    ${methodSrc}
    verifiedBrowser() { return undefined; }
    writeUnauthorized(req, res) { res.status = 401; res.end(); }
    writeUnavailable(req, res) { res.status = 503; res.end(); }
    exchange(req, res) { res.status = 303; res.end(); return false; }
  };
`)(header, 'token', () => true, () => '127.0.0.1');
const inst = new Cls();
const req = (ua) => ({ method: 'GET', url: '/?token=abc', headers: { 'user-agent': ua } });
const res = () => ({ status: 0, end() {} });

globalThis.__pojiaLifecycle = { authTimes: [], hostOk: 0, streak: 0, lastHostOkAtAuth: 0 };
const cf = 'CFNetwork/1568.200.1 Darwin/27.3.0';
let r1 = res(), r2 = res(), r3 = res();
inst.authorizeIndex(req(cf), r1, false);
inst.authorizeIndex(req(cf), r2, false);
inst.authorizeIndex(req(cf), r3, false);
ok('CFNetwork 1st auth 303', r1.status === 303);
ok('CFNetwork 2nd auth 303', r2.status === 303);
ok('CFNetwork 3rd auth fuse 401', r3.status === 401);
ok('fuse diagnostic log', logs.some(l => l.includes('[pojia-lifecycle] fuse 401')));

// Successful host observation resets streak.
globalThis.__pojiaLifecycle = { authTimes: [], hostOk: 0, streak: 0, lastHostOkAtAuth: 0 };
const a1 = res(), a2 = res(), a3 = res();
inst.authorizeIndex(req(cf), a1, false);
globalThis.__pojiaLifecycle.hostOk++; // simulate successful host ACK
inst.authorizeIndex(req(cf), a2, false);
inst.authorizeIndex(req(cf), a3, false);
ok('host ack resets fuse streak', a1.status === 303 && a2.status === 303 && a3.status === 303);

// Non-CFNetwork (regular browser / Flutter) never hits fuse.
globalThis.__pojiaLifecycle = { authTimes: [], hostOk: 0, streak: 0, lastHostOkAtAuth: 0 };
for (let i = 0; i < 5; i++) {
  const rr = res();
  inst.authorizeIndex(req('Mozilla/5.0'), rr, false);
  ok('browser auth unaffected #' + (i + 1), rr.status === 303);
}
console.log = origLog;
console.log('ALL PASS:', passed);
