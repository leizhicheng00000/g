import { EventEmitter } from 'node:events';
import * as nodeFsP from 'node:fs/promises';
import { mkdtempSync, readFileSync, writeFileSync, existsSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createHash, randomUUID } from 'node:crypto';
import { openBoundaryJournal } from './journal.mjs';
import { BoundaryCoordinator } from './coordinator.mjs';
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
    h.sync = async () => {};
    return h;
  },
};
const digest = bytes => createHash('sha256').update(bytes).digest('hex');
const lockExclusive = () => undefined;
let passed = 0;
const ok = (name, cond) => { if (!cond) throw new Error('FAIL: ' + name); passed++; console.log('PASS', name); };

const mkHeader = () => {
  const header = { v: 1, seq: 0, prev: '0'.repeat(64), body: { kind: 'header', bootId: 'journal', journalId: randomUUID() } };
  return { ...header, hash: digest(JSON.stringify(header)) };
};
const mkRecord = (seq, prev, body) => {
  const base = { v: 1, seq, prev, body };
  return { ...base, hash: digest(JSON.stringify(base)) };
};

// ---- 1. journal.reset() backs up old log and reopens clean header ----
{
  const dir = mkdtempSync(join(tmpdir(), 'pojia13-j-'));
  const j = await openBoundaryJournal({ directory: dir, lockExclusive, fs });
  await j.append({ kind: 'pause', bootId: 'old-boot', manualPaused: false });
  ok('journal append before reset', j.records.length === 2);
  const backup = await j.reset();
  ok('journal reset made backup', Boolean(backup) && backup.startsWith(join(dir, 'boundary.jsonl.pojia-bak-')) && existsSync(backup));
  ok('journal reset fresh header', j.records.length === 1 && j.records[0].body.kind === 'header' && j.corruption === null);
  ok('journal reset inode lock preserved', readFileSync(join(dir, '.lock'), 'utf8') === '');
  await j.append({ kind: 'resume', bootId: 'new-boot', manualPaused: false });
  ok('journal append after reset', j.records.length === 2 && j.records[0].body.kind === 'header' && j.records[1].body.kind === 'resume');
  await j.close();
  rmSync(dir, { recursive: true, force: true });
}

// ---- 2. coordinator.pojiaHeal() repairs persisted dirty states ----
async function makeCoordinator(lines) {
  const dir = mkdtempSync(join(tmpdir(), 'pojia13-c-'));
  writeFileSync(join(dir, 'boundary.jsonl'), lines.join('\n') + '\n');
  const journal = await openBoundaryJournal({ directory: dir, lockExclusive, fs });
  const coord = new BoundaryCoordinator({
    journal, bootId: 'boot-1', flushSession: async () => true, readEvents: async () => [],
    readHost: () => ({ version: 1, available: 1, foreground: 1, clockFailed: 0, phase: 7,
      nowMs: 1, engineGeneration: 1, ownerGeneration: 1, revision: 1, grantGeneration: 1, deadlineMs: 0, drainAtMs: 0 }),
  });
  return { dir, journal, coord };
}
const identity = { sessionId: 's1', callSeq: 0, callId: 'c1', name: 'tool', originBootId: 'boot-0',
  turn: 1, step: 1, callHash: 'a'.repeat(64) };

// 2a: unresolved prepared call (never committed)
{
  const h = mkHeader();
  const r1 = mkRecord(1, h.hash, { kind: 'prepared', bootId: 'boot-0', identity });
  const { dir, journal, coord } = await makeCoordinator([JSON.stringify(h), JSON.stringify(r1)]);
  ok('unresolved detected before heal', coord.status().state === 'result-unknown');
  const backup = await coord.pojiaHeal();
  ok('unresolved healed with backup', Boolean(backup) && coord.status().state === 'running' && journal.records.length === 1);
  ok('unresolved fault cleared', journal.corruption === null && coord.status().calls.length === 0);
  await journal.close(); rmSync(dir, { recursive: true, force: true });
}
// 2b: illegal sequence -> #fault
{
  const h = mkHeader();
  const r1 = mkRecord(1, h.hash, { kind: 'committed', bootId: 'boot-0', identity });
  const { dir, journal, coord } = await makeCoordinator([JSON.stringify(h), JSON.stringify(r1)]);
  ok('fault detected before heal', coord.status().state === 'result-unknown');
  const backup = await coord.pojiaHeal();
  ok('fault healed', Boolean(backup) && coord.status().state === 'running' && journal.records.length === 1);
  await journal.close(); rmSync(dir, { recursive: true, force: true });
}
// 2c: stale pause gate
{
  const h = mkHeader();
  const r1 = mkRecord(1, h.hash, { kind: 'pause', bootId: 'boot-0', manualPaused: true });
  const { dir, journal, coord } = await makeCoordinator([JSON.stringify(h), JSON.stringify(r1)]);
  ok('stale pause detected before heal', coord.status().state === 'paused');
  const backup = await coord.pojiaHeal();
  ok('stale pause healed', Boolean(backup) && coord.status().state === 'running' && journal.records.length === 1);
  await journal.close(); rmSync(dir, { recursive: true, force: true });
}
// 2d: clean journal is untouched
{
  const h = mkHeader();
  const { dir, journal, coord } = await makeCoordinator([JSON.stringify(h)]);
  ok('clean journal no heal needed', (await coord.pojiaHeal()) === null && journal.records.length === 1);
  await journal.close(); rmSync(dir, { recursive: true, force: true });
}

// ---- 3. Swift EngineLifecycle.send ack contract (incl. foreground && continued) ----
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
const scenarios = [
  { name: 'foreground normal', foreground: true, continued: false, coordinator: {
      observeHost: async () => ({ v: 1, paused: false, nativeHost: { available: 1, foreground: 0, clockFailed: 0, phase: 7 },
        host: { foreground: false, computePermission: 'granted' }, closed: false, blocked: true }) } },
  { name: 'foreground + continued (iOS 27.3 contradiction)', foreground: true, continued: true, coordinator: {
      observeHost: async () => ({ v: 1, paused: true, nativeHost: null, closed: false, blocked: true }),
      resume: async () => {} } },
  { name: 'background continuous', foreground: false, continued: true, coordinator: {
      observeHost: async () => ({ v: 1, paused: false, nativeHost: { available: 0, clockFailed: 1 }, closed: false, blocked: true }) } },
  { name: 'foreground + blocked coordinator', foreground: true, continued: false, coordinator: {
      observeHost: async () => { throw new Error('ERR_OHOS_LIFECYCLE_BLOCKED'); } } },
];
for (const sc of scenarios) {
  const handlers = {};
  const ctx = { effect(fn) { fn(); return () => {}; },
    webServer: { register(route) { handlers[route.path] = route.handler; return () => {}; } } };
  registerLifecycleRoutes(ctx, sc.coordinator, { status: () => ({ ok: true }) });
  const r = await postHost(handlers, sc.foreground, sc.continued, 7);
  const continuous = !sc.foreground && sc.continued;
  ok('http 200 ' + sc.name, r.status === 200);
  ok('connection close ' + sc.name, r.headers.connection === 'close');
  ok('swift ack ' + sc.name, swiftAckAccepts(r.ack, sc.foreground, continuous, 7) === null);
}
console.log('ALL PASS:', passed);
