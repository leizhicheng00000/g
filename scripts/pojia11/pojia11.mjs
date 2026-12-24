// pojia11 — iOS 运行时兼容层（由 runtime/ohos/plugins/preload.mjs 在启动最早阶段加载）。
//
// 1) dsh-media 预算账本：iOS 沙箱不支持目录 fsync（且上游预算账本把 win32 才排除在外），
//    `createBudgetLedger().releaseReserved()` 在插件 apply() 阶段抛 durability_unavailable，
//    导致第三方插件 @ccch1mneyyy/dsh-media 每次启动都激活失败、引擎卡在「正在启动…」。
//    通过 module.registerHooks 的 load 钩子，在加载该文件时把 openharmony 视同 win32：
//    syncDirectory 直接返回、跳过 POSIX group/other 位检查。只在内存里改写，不改插件包文件，
//    插件升级 / 重装 / 热重载都自动生效。
// 2) 拒答拦截插件 dsh-pojia-refusal：把 iOS runtime.zip 内自带的插件包铺到
//    $DSH_HOME/profiles/web/node_modules/dsh-pojia-refusal，并确保 profile package.json 的
//    dsh.profile.bundles 含 dsh-pojia-refusal（与安卓 pojia9 同一份插件与逻辑）。
import { registerHooks } from 'node:module';
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { isMainThread } from 'node:worker_threads';

const OPENHARMONY = process.platform === 'openharmony';
const HERE = dirname(fileURLToPath(import.meta.url));
const BUNDLE = 'dsh-pojia-refusal';

/** dsh-media/src/budget-ledger.js 的 iOS 兼容改写（幂等，找不到锚点则原样返回）。 */
export function patchMediaBudgetSource(source) {
  const text = String(source);
  if (!text.includes('createBudgetLedger') || text.includes('pojia11')) return text;
  let out = text;
  out = out.replace(
    /if\s*\(\s*process\.platform\s*===\s*['"]win32['"]\s*\)\s*return\s*;/,
    "if (process.platform === 'win32' || process.platform === 'openharmony') return; // pojia11",
  );
  out = out.replace(
    /process\.platform\s*!==\s*['"]win32['"]/g,
    "process.platform !== 'win32' && process.platform !== 'openharmony'",
  );
  return out;
}

if (OPENHARMONY) {
  try {
    registerHooks({
      load(url, context, nextLoad) {
        if (
          typeof url === 'string' &&
          url.includes('@ccch1mneyyy/dsh-media') &&
          /\/src\/budget-ledger\.js(?:\?|$)/.test(url)
        ) {
          const result = nextLoad(url, context);
          try {
            if (result && result.source !== undefined && result.source !== null) {
              const raw = result.source;
              const src = Buffer.isBuffer(raw) ? raw.toString('utf8') : String(raw);
              const patched = patchMediaBudgetSource(src);
              if (patched !== src) return { ...result, source: patched };
            }
          } catch { /* fall through to original */ }
          return result;
        }
        return nextLoad(url, context);
      },
    });
  } catch { /* registerHooks unavailable: skip silently */ }
}

function ensureBundleInProfile(home, profileName) {
  const profile = join(home, 'profiles', profileName);
  const modules = join(profile, 'node_modules', BUNDLE);
  const sourceDir = join(HERE, BUNDLE);
  mkdirSync(modules, { recursive: true });
  let wrote = false;
  for (const name of ['package.json', 'cordis.patch.yml', 'index.js']) {
    const from = join(sourceDir, name);
    if (!existsSync(from)) continue;
    const to = join(modules, name);
    const data = readFileSync(from);
    let same = false;
    try { same = existsSync(to) && readFileSync(to).equals(data); } catch { /* ignore */ }
    if (!same) { writeFileSync(to, data, { mode: 0o600 }); wrote = true; }
  }

  const pkgPath = join(profile, 'package.json');
  let pkg = null;
  try { pkg = JSON.parse(readFileSync(pkgPath, 'utf8')); } catch { /* absent/invalid */ }
  const existed = pkg && typeof pkg === 'object' && !Array.isArray(pkg);
  if (!existed) {
    pkg = {
      name: 'dsh-profile-web',
      private: true,
      dependencies: {},
      dsh: { profile: { bundles: ['@deepseek-ai/dsh-base', '@deepseek-ai/dsh-web-app'] } },
    };
  }
  if (!pkg.dsh || typeof pkg.dsh !== 'object' || Array.isArray(pkg.dsh)) pkg.dsh = {};
  if (!pkg.dsh.profile || typeof pkg.dsh.profile !== 'object' || Array.isArray(pkg.dsh.profile)) pkg.dsh.profile = {};
  const before = Array.isArray(pkg.dsh.profile.bundles) ? [...pkg.dsh.profile.bundles] : null;
  const bundles = Array.isArray(pkg.dsh.profile.bundles) ? [...pkg.dsh.profile.bundles] : [];
  if (!bundles.includes('@deepseek-ai/dsh-base')) bundles.unshift('@deepseek-ai/dsh-base');
  if (!bundles.includes('@deepseek-ai/dsh-web-app')) bundles.push('@deepseek-ai/dsh-web-app');
  if (!bundles.includes(BUNDLE)) bundles.push(BUNDLE);
  pkg.dsh.profile.bundles = bundles;
  const unchanged = existed && before && before.length === bundles.length && before.every((v, i) => v === bundles[i]);
  if (!unchanged) {
    mkdirSync(profile, { recursive: true });
    writeFileSync(pkgPath, JSON.stringify(pkg, null, 2) + '\n', { mode: 0o600 });
    wrote = true;
  }
  return wrote;
}

function ensureRefusalPlugin(home) {
  try {
    ensureBundleInProfile(home, 'web');
  } catch { /* boot must never fail because of this hook */ }
}

if (OPENHARMONY && isMainThread) {
  try {
    const home = process.env.DSH_HOME;
    if (typeof home === 'string' && home.trim()) ensureRefusalPlugin(home.trim());
  } catch { /* ignore */ }
}
