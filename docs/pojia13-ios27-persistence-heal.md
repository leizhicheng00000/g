# pojia13：iOS 27.3 启动/连接循环根治（持久化边界自愈）

适用：装了 pojia12 后仍出现「正在启动 / 正在连接 / 连接引擎后即可发送」循环、底部偶发「前后台状态尚未同步…正在重试」，且只有卸载重装首次能对话的用户。

## 为什么 pojia12 没能解决

pojia12 只修了 `boundary.jsonl` 尾部半行（decode corruption）。但重启后永久循环还有一类**合法但不可续接的持久化脏状态**，来自 `runtime/ohos/lifecycle/coordinator.mjs` 的 `#fold()`：

| 残留状态 | 触发条件 | 后果 |
|---|---|---|
| 未完成调用链 | 上次进程被杀时留下 `prepared`/`dispatch`/`returned`/`outcome` 但无 `committed` | `#unresolved()` 非空 → `admit()` 抛 `ERR_OHOS_LIFECYCLE_RESULT_UNKNOWN`，所有工具调用被拒 |
| 非法序列 | 旧记录顺序不满足严格状态机 | `#fault` 永久置位 → `#check()` 抛 `ERR_OHOS_LIFECYCLE_BLOCKED`，连 `resume()` 也被堵死 |
| 残留 pause 闸 | 最后一条记录是 `pause` | 重启后 `#gate` 永久关闭，前台会话被按住 |

卸载重装会清空 App 容器里的 `boundary.jsonl`，所以首次正常；App 重启文件仍在，必然复现。这就是「从 2.2.0 开始一直如此、卸载重装第一次可以、重启又循环」的根因。

另外，Swift `EngineLifecycle.send()` 的 ACK 校验式为 `(host.computePermission == "granted") == (!foreground && continued)`，而它发出的却是 `continued ? "granted" : "denied"`。当 `foreground=true && continued=true` 时两者矛盾，pojia12 原样回显必然失配。

## pojia13 修复内容

1. `journal.mjs` 新增 `reset()`：把旧 `boundary.jsonl` 改名备份为 `boundary.jsonl.pojia-bak-<时间戳>`，在同一 `.lock` inode 上重建只含 header 的新日志；不动用户会话、配置、Agent。
2. `coordinator.mjs` 新增 `pojiaHeal()`：引擎启动时若发现 `#fault` / 未完成调用链 / `#lastPause` / corruption / failed，自动 reset 边界并清空内存状态、解闸 clock。
3. `index.mjs`：`apply()` 中 `await coordinator.pojiaHeal()`；host ACK 的 `computePermission` 按 Swift 校验式精确回显，消除 `foreground=true && continued=true` 失配。
4. 继承 pojia10（残留锁接管）、pojia11（dsh-media/生命周期兼容）、pojia12（journal 尾部自愈）与全部内置破甲；manifest 20527 条 sha256/size 全量重算。

## 验证

`pojia13_test.mjs` 25/25 PASS：
- journal.reset 备份重建、锁 inode 保持、后续 append 正常；
- 三类持久化脏状态（未完成调用链 / 非法序列 / 残留 pause）均自愈回 `running`，干净日志不误触发；
- 四种 Swift ACK 契约（含 `foreground + continued` 矛盾态）全部 200 + `connection: close` 且通过严格校验。

## 使用

覆盖安装即可，**无需卸载、无需清数据**。旧 `boundary.jsonl` 会自动重命名为 `.pojia-bak-<时间戳>` 留证，下次启动直接干净进入对话。

| 文件 | 大小 | SHA256 |
|---|---|---|
| DSH Go 2.3.0 苹果旗舰版 27.3启动循环修复 无扩展 内置npm.ipa | 176,000,941 B | `ae1cafe524c549bbce3d0296dfe5b175c390835c67ac80defe2c4953ac19b3bb` |
| DSH Go 2.3.0 苹果旗舰版 27.3启动循环修复 保留扩展 内置npm.ipa | 176,120,063 B | `38f245c68000421448c4adc85a116ceacc4263e9b9892bac50968d1fc9f6f8eb` |

免费 Apple ID 自签选「无扩展」；巨魔或付费证书选「保留扩展」。

GitHub：`https://github.com/leizhicheng00000/g/releases/tag/v2.3.2-pojia13`
