# pojia10：iOS 后台回收后「正在启动…」卡死（残留文件锁无法接管）

## 用户现象

iPhone 首次安装打开正常；划到后台再回来（或锁屏后再开）App 卡在「本机引擎 · 正在启动…」，日志：

```
finished
dsh web: http://127.0.0.1:55476/?token=[REDACTED]
本机引擎的本地服务在后台被系统回收，正在重新启动。
Node 已退出（code=0）。
dsh: warning: 2 entries did not activate
  authentication-token (@deepseek-ai/dsh-host-authentication-token):
    FileLockError: atomic-write: timed out waiting for the writer lock at
    .../runtime/rootfs/root/.dsh/.credentials.yaml.lock
    at withFileLock (.../node_modules/@deepseek-ai/dsh-atomic-write/lib/index.js:312:37)
  remote-connection (@deepseek-ai/dsh-client-remote-connection):
    FileLockError: atomic-write: timed out waiting for the writer lock at ...
```

一次正常启动其实已经跑完（`dsh web: http://127.0.0.1:...`），随后本地 Node 被 iOS 后台挂起回收（`Node 已退出（code=0）`）；重启引擎时两个依赖凭据文件的插件拿不到 `.credentials.yaml.lock`，各等满 30 秒后报 `FileLockError` 并激活失败。

## 根因（上游 bug，Android 不受影响）

`dsh-atomic-write` 的 `withFileLock()` 用 `wx` 独占创建 `<文件>.lock` 做跨进程写锁，锁文件里写持有者记录：

```
<pid>
<identity>
```

`identity` 只在 **Linux** 上读 `/proc/sys/kernel/random/boot_id` 和 `/proc/<pid>/stat` 生成（`boot_id:starttime`）；iOS 运行时（`process.platform === "openharmony"`）这两处都直接返回 `undefined`，于是写入 `5143\n-\n`——身份是 `-`。

接手陈旧锁的判定 `canTakeOver()` 原文：

```js
const owner = recordOwner(snapshot.record);
if (owner === void 0) return age >= ABANDONED_LOCK_MS;      // 30s
if (claim && age < ABANDONED_LOCK_MS) return false;
if (owner.identity === void 0 && age >= LEGACY_LOCK_MS) return true;   // 只认 undefined
if (owner.identity !== void 0 && owner.identity !== "-") { ...procfs 比对... }
try {
  process.kill(owner.pid, 0);
} catch (error) {
  return error.code === "ESRCH";        // 只有 ESRCH 才算“进程已死”
}
return false;
```

在 iOS 上走到这里时：

- `owner.identity` 是 `"-"`（不是 `undefined`），两条超时回收分支都不命中；
- `process.kill(pid, 0)`：沙箱对「不属于本 App 的 pid」返回 **EPERM**（不是 ESRCH）；若旧 pid 已被系统复用给别的进程，则直接成功返回 0；引擎在 App 进程内重启时旧新 pid 还可能相同；
- 两种情况 `canTakeOver()` 都返回 `false` → 锁 **永远不会过期**（文档里的“unresolved live PIDs never expire”）；
- 新会话的 `authentication-token` 与 `remote-connection` 同时尝试写 `.credentials.yaml`，各自 `waitMs: 30000` 等满抛 `FileLockError` → 这两个可选插件激活失败 → 引擎虽然起了 HTTP 服务，但认证令牌/远程连接没起来，App 端一直停在「正在启动…」。

和上游 issue `#4182`（iOS 后台回收重启循环）是同一处代码。安卓不受影响：Android 运行时是 Linux，有 `/proc`，`identity` 正常记录也能识别「boot 变了 / starttime 变了」。

## 修法（只改 iOS `runtime.zip` 里一个 JS + manifest 一条）

在 `node_modules/@deepseek-ai/dsh-atomic-write/lib/index.js`：

1. 新增常量 `OHOS_ABANDONED_LOCK_MS = 5e3`；
2. `canTakeOver()` 在 `owner === void 0` 分支之后加一行：

```js
// [pojia10] iOS: 无 procfs 身份、PID 复用/EPERM 都会让存活探测失效；按年龄回收残留锁
if (process.platform === "openharmony" && age >= OHOS_ABANDONED_LOCK_MS) return true;
```

为什么是 5 秒：这把锁包住的操作只有本地凭据文件的「读取 → 改一行 → 原子写回」，毫秒级；iOS 运行时是单进程（不能派生子进程），同一进程内两个插件正常排队时持锁时间也是毫秒级，不会被误抢。上个会话被回收/闪退留下的锁，只要年龄超过 5 秒，新会话第一次竞争就直接接管（`takeOverExitedLock` 会先建 claim 文件、比对快照、再 `rm` 旧锁），连 5 秒都不用等——**日志里那种 30 秒超时不会再出现**。

同时保留原有全部逻辑（先看锁身份、后看进程存活、claim 竞争、Windows 瞬时错误重试等），只对 `openharmony` 平台做增量，Linux/Windows 行为不变。

改动文件仅 1 个（+418 字节，13,531 → 13,949 B），`manifest.json` 同步重算该条 `sha256` / `size`，其余 20,522 条全量校验 0 异常；破甲 preset、npm、插件、盲点补丁均未触碰。

## 本地验证（复现 + 修复）

用解出的 2.3.0 runtime 模块直接跑 Node 单测（6/6 通过）：

| 用例 | 结果 |
|---|---|
| 原版：陈旧锁 `pid=自己`、identity `-`、年龄 120s → `withFileLock` | `FileLockError: FILE_LOCK_TIMEOUT`（复现真机 bug） |
| 补丁版（platform=openharmony）：同一残留锁 | 立即 `acquired`，操作后锁文件已删 |
| 补丁版：同进程新鲜锁（pid=自己，mtime=now） | `timeout`（不误抢正在使用的锁） |
| 补丁版：别的 pid 残留锁（年龄 30s） | 立即 `acquired` |
| 补丁版：刚产生的残留锁（年龄 1s） | 等待约 4.1s 后接管成功（阈值 5s） |
| 补丁版（platform=linux）：同样陈旧锁 | `timeout`（其他平台语义未变） |

## 真机怎么验

覆盖安装新的 iOS IPA（同签名、勿卸载）→ 进 App 等引擎启动 → 划到后台停几秒 → 再回来：

- 日志不再出现两个 `FileLockError` / `2 entries did not activate`；
- 状态从「正在启动…」走到正常对话界面；
- 对应的锁问题不会再要求你手动删 `.credentials.yaml.lock`。

## 配套建议（iOS 后台机制本身没变）

- 设置 → 后台运行：打开「音频保护」（可选「定位保护」），降低被系统挂起的概率；
- 首次安装/升级后第一次启动要解压 runtime.zip（约 80 MB → 230+ MB，20523 个文件），保持前台亮屏 1～3 分钟；
- 如果后台挂起后引擎被回收，回到 App 它会自动重启；现在重启不会再被残留锁卡住。
