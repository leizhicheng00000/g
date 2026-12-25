import { EventEmitter } from 'node:events';
import * as nodeFs from 'node:fs';
import * as nodeFsP from 'node:fs/promises';
import { mkdtempSync, readFileSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createHash, randomUUID } from 'node:crypto';
import { openBoundaryJournal } from './journal.mjs';
import { registerLifecycleRoutes } from './lifecycle_index.mjs';

// Windows: emulate POSIX 0o700 metadata so privateDirectory() checks pass.
const withMode = s => ({ ...s, mode: 0o100700, isDirectory: () => s.isDirectory(), isFile: () => s.isFile() });
const fs = {
  ...nodeFsP,
  realpath: async p => p,
  lstat: async p => withMode(await nodeFsP.lstat(p)),
  open: async (...args) => {
    const h = await nodeFsP.open(...args);
    const origStat = h.stat.bind(h);
    h.stat = async () => withMode(await origStat());
    h.sync = async () => {}; // Windows EPERM on fsync
    return h;
  },
};

const digest = bytes => createHash('sha256').update(bytes).digest('hex');
let passed = 0;
const ok = (name, cond) => { if (!cond) throw new Error('FAIL: ' + name); passed++; console.log('PASS', name); };

// ---- 1. journal incomplete-tail self-heal ----
const dir = mkdtempSync(join(tmpdir(), 'pojia12-'));
const header = { v: 1, seq: 0, prev: '0'.repeat(64), body: { kind: 'header', bootId: 'journal', journalId: randomUUID() } };
const line = JSON.stringify({ ...header, hash: digest(JSON.stringify(header)) }) + '\n';
const lockExclusive = () => undefined;

writeFileSync(join(dir, 'boundary.jsonl'), line + '{"v":1,"seq":1,"prev":"');
let j = await openBoundaryJournal({ directory: dir, lockExclusive, fs });
ok('incomplete-tail healed', j.corruption === null && j.records.length === 1);
ok('incomplete-tail truncated', readFileSync(join(dir, 'boundary.jsonl'), 'utf8') === line);
await j.close();

writeFileSync(join(dir, 'boundary.jsonl'), '{"v":1,"seq":0,"broken":');
j = await openBoundaryJournal({ directory: dir, lockExclusive, fs });
ok('no-valid-header rewritten', j.corruption === null && j.records.length === 1 && j.records[0].body.kind === 'header');
await j.close();

writeFileSync(join(dir, 'boundary.jsonl'), line + line.replace('"seq":0', '"seq":1'));
j = await openBoundaryJournal({ directory: dir, lockExclusive, fs });
ok('checksum-mismatch tail healed', j.corruption === null && j.records.length === 1);
await j.close();
rmSync(dir, { recursive: true, force: true });

// ---- 2. Swift EngineLifecycle.send ack contract ----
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

async function postHost(handlers, foreground, continuous, revision) {
  const handler = handlers['/dsh-go/v1/lifecycle'];
  const req = new EventEmitter();
  req.method = 'POST'; req.url = '/dsh-go/v1/lifecycle'; req.headers = { 'content-type': 'application/json' };
  const body = JSON.stringify({ operation: 'host', revision, foreground,
    computePermission: continuous ? 'granted' : 'denied' });
  setImmediate(() => { req.emit('data', Buffer.from(body)); req.emit('end'); });
  let status = 0, headers = {}, payload = '';
  const res = { writeHead(s, h) { status = s; headers = h; }, end(b) { payload = b ? b.toString() : ''; } };
  await handler(req, res);
  return { status, headers, ack: JSON.parse(payload) };
}

const scenarios = [
  { name: 'foreground normal', foreground: true, continuous: false, coordinator: {
      observeHost: async () => ({ v: 1, paused: false, nativeHost: { available: 1, foreground: 0, clockFailed: 0, phase: 7 },
        host: { foreground: false, computePermission: 'granted' }, closed: false, blocked: true }) } },
  { name: 'foreground after restart with stale pause gate', foreground: true, continuous: false, coordinator: {
      observeHost: async () => ({ v: 1, paused: true, nativeHost: null, closed: false, blocked: true }),
      resume: async () => {} } },
  { name: 'background continuous', foreground: false, continuous: true, coordinator: {
      observeHost: async () => ({ v: 1, paused: false, nativeHost: { available: 0, clockFailed: 1 }, closed: false, blocked: true }) } },
  { name: 'background non-continuous', foreground: false, continuous: false, coordinator: {
      observeHost: async () => { throw new Error('ERR_OHOS_LIFECYCLE_BLOCKED'); } } },
];
for (const sc of scenarios) {
  const handlers = {};
  const ctx = { effect(fn) { fn(); return () => {}; },
    webServer: { register(route) { handlers[route.path] = route.handler; return () => {}; } } };
  registerLifecycleRoutes(ctx, sc.coordinator, { status: () => ({ ok: true }) });
  const r = await postHost(handlers, sc.foreground, sc.continuous, 7);
  ok('http 200 ' + sc.name, r.status === 200);
  ok('connection close ' + sc.name, r.headers.connection === 'close');
  ok('swift ack ' + sc.name, swiftAckAccepts(r.ack, sc.foreground, sc.continuous, 7) === null);
}
console.log('ALL PASS:', passed);
