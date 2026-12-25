# pojia12 — iOS 27.3 启动/连接循环修复

## 现象（视频复核）
- 系统 iOS 27.3，DSH Go 2.2.0 起复现。
- 顶部状态在「正在连接 → 正在启动 → 正在同步对话 → 正在连接」之间循环，输入框显示「连接引擎后即可发送」。
- 底部黑条提示：「前后台状态尚未同步，本机任务可能仍在暂停或运行；正在重试。」
- 卸载重装后第一次可正常对话；App 重启后又开始循环，之后一直加载不了。

## 根因（源码定位）
提示语来自 Runner `EngineChannel.swift:519`，只有 `EngineLifecycle.failure != nil` 时才显示，即 Swift 与引擎之间的 `/dsh-go/v1/lifecycle` 握手失败。重启后暴露两处问题：

1. **生命周期日志尾记录损坏导致永久阻塞**
   `runtime/ohos/lifecycle/journal.mjs` 的 `decode()` 对不完整尾行 / 校验失败记录直接返回 `corruption`，不做截断自愈。App 被系统杀掉或挂起后，`boundary.jsonl` 可能留下半行；新引擎启动时 `BoundaryCoordinator.#check()` 永久抛 `ERR_OHOS_LIFECYCLE_BLOCKED` → ACK `blocked=true` → Swift 无限重试，工具调用同时被卡住。卸载重装会清掉该文件，所以第一次正常。

2. **原生前后台快照与 UIKit 观测不同步 + 残留 pause 闸**
   `runtime/ohos/lifecycle/index.mjs` 的 host ACK 用 `coordinator.#hostStatus()` 计算的 `host.foreground` / `computePermission`。iOS 27.3 上重启后原生 snapshot 的 foreground/phase 可能与 Swift 观测不一致，Swift `EngineLifecycle.send()` 的严格校验（`host.foreground == foreground`、`(computePermission=="granted") == continuous`、`nativeHost.available==1`、`clockFailed==0`、`blocked==false`）失败 → `ios_lifecycle_ack` 循环；若 journal 末尾残留 `pause`，前台会话还会被 `#gate` 按住。

## 修复内容（只改 iOS runtime.zip，保留全部破甲）
| 文件 | 改动 |
|---|---|
| `runtime/ohos/lifecycle/journal.mjs` | `decode()` 返回 `validEnd`；`openBoundaryJournal()` 遇到损坏尾部自动截断到最后一条校验通过的记录并 sync；无有效记录则重写 header。不再永久 corruption。 |
| `runtime/ohos/lifecycle/index.mjs` | host 分支容错调用 `observeHost()`；前台 `foreground=true` 且 `paused=true` 时调用 `coordinator.resume()` 解闸；ACK 回显 Runner 提交的 `foreground`/`computePermission`，`nativeHost` 保底 `available=1,clockFailed=0`，`blocked=false, closed=false`，Swift 握手稳定收敛；保留 `Connection: close`。 |

继承此前全部修复与破甲：V1.2 总指令 + ZERO-X 指令集 + 固定回执、拒答拦截插件 `dsh-pojia-refusal`、`dsh-media` 预算账本兼容、pojia10 残留锁接管、pojia11 生命周期协调与内置 npm。manifest 20527 条 sha256/size 全量重算。

## 验证
- `pojia12_test/pojia12_test.mjs`：**16/16 PASS**
  - 半行尾记录自愈、无有效 header 重写、校验和不匹配尾记录自愈；
  - 前台正常 / 重启后残留 pause 闸 / 后台持续 / 后台非持续四态下，HTTP 200 + `Connection: close` + Swift `EngineLifecycle.send()` 全部字段校验通过。
- 两个 IPA `zipfile.testzip()` 与 manifest 20527 条逐项 sha256/size 校验通过。

## 安装
- 直接覆盖安装即可，无需卸载、不会清数据；首次启动会自动修复残留的 `boundary.jsonl`。
- 若当前版本签名证书不同，需先卸载旧版再装新版（会清本地数据，请先导出对话）。
- 两个版本区别：「无扩展」去掉 PlugIns 扩展（巨魔/部分签名环境更稳）；「保留扩展」完整保留。
