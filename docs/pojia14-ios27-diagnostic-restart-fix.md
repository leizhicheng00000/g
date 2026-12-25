# pojia14：诊断包定位实证 + 阻断 iOS 27.3 引擎重启循环

依据用户提供的 `dsh-go-diagnostics-20261225-111246.zip`（iOS 27.3 / iPhone17,2 / DSH Go 2.3.0）定位。

## 诊断包结论：是同一个问题，但根因在更上层

`summary.json`：`runtime.phase = running`、`runtime.error = null`、`connection.state = connected`、`baseUrl = http://127.0.0.1:55489`、`installedVersion = bundledVersion = ios-d12a14e2833e129a33164b86`。**引擎本身能正常启动并跑起来，破甲与内置 npm 均生效**（`[pojia-refusal] ready`）。

`engine.log` 给出决定性证据：

```
[pojia-refusal] ready: registered · enabled=true · maxRetries=2 · peekChars=180 · peekMs=2500
dsh web: http://127.0.0.1:55441/?token=•••
本机引擎的本地服务在后台被系统回收，正在重新启动。
Node 已退出（code=0）。
[pojia-refusal] ready: ...
dsh web: http://127.0.0.1:55453/?token=•••
本机引擎的本地服务在后台被系统回收，正在重新启动。
Node 已退出（code=0）。
... 55471 → 55489（约 70 秒内连续重启 4 次）
```

这条日志来自 `EngineChannel.swift` 的 `restartAfterLostServer()`，只有 `EngineLifecycle` 连续 2 次报 `ios_lifecycle_unavailable` 且处于前台时才会触发，之后主动 `native?.stop()`（所以 `Node 已退出（code=0）`）。**它不是真的"后台被系统回收"，而是 URLSession 连不上本地 lifecycle 端点引发的误判重启循环**。因此 pojia12/13 修的 journal 与 ACK 并不是这一轮循环的直接触发点。

## pojia14 修复

1. **移除 pojia11 加入的 `connection: 'close'`**：iOS 27.3 的 URLSession 对 HTTP/1.1 `Connection: close` 存在 `NetworkConnectionLost` 回归，会使每次 lifecycle 请求都报 `ios_lifecycle_unavailable`；恢复默认 keep-alive（408/413 错误响应仍关闭连接）。
2. **加 `[pojia-lifecycle]` stdout 诊断日志**：认证与 lifecycle 控制端点的请求/ACK 都会写入 `engine.log`，下次导出诊断包即可确认 CFNetwork 请求是否到达服务端及是否握手成功。
3. **加 401 保险丝**：当 CFNetwork（URLSession）的 `/?token=` 认证连续 3 次都没有伴随成功的 host ACK，认证端点改返 401 → Swift 得到 `ios_lifecycle_auth` 而非 `ios_lifecycle_unavailable`，**永不触发 `lostServer()` 重启引擎**；引擎保持稳定、对话可用，后台重试静默进行，不影响普通浏览器/Flutter 客户端。
4. 继承 pojia10/11/12/13 全部修复与内置破甲，manifest 20527 条 sha256/size 全量重算。

## 验证

`pojia14_test/pojia14_test.mjs` 23/23 PASS：四种 Swift ACK 契约全部 200 且不再强制 `connection: close`；真实 `authorizeIndex()` 源码执行验证 CFNetwork 连续 3 次无 host ACK 触发 401、有 host ACK 立即清零、浏览器请求不受影响。

## 使用

覆盖安装即可，无需卸载清数据。若想进一步确认 iOS 27.3 的网络层行为，复现后再导一次诊断包，搜 `engine.log` 里的 `[pojia-lifecycle]` 行即可。

| 文件 | 大小 | SHA256 |
|---|---|---|
| DSH Go 2.3.0 苹果旗舰版 27.3启动循环修复 无扩展 内置npm.ipa | 176,001,925 B | `11d2257423cab6165d72e21049a132bff24af8b095ec9b072eb9040d84dfef55` |
| DSH Go 2.3.0 苹果旗舰版 27.3启动循环修复 保留扩展 内置npm.ipa | 176,121,002 B | `1fbd5e1938ce665981e044475aeaabb651d3bef232b4e8154102ecc838939994` |

GitHub：`https://github.com/leizhicheng00000/g/releases/tag/v2.3.2-pojia14`
