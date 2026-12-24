# DSH Go 2.3.x 旗舰版说明（当前发布：pojia11）

## 上游版本对应关系

| 平台 | 上游版本 | 说明 |
|---|---|---|
| Android | **v2.3.2** | 修复 2.3.1 缺 Flutter 插件注册导致的启动闪退；已装 2.3.1 需**覆盖安装**，勿卸载/清数据 |
| iOS | **v2.3.0** | 2.3.1/2.3.2/2.3.3 仅 Android 热修/增量，iOS 官方最新即 2.3.0 |

## 交付清单（Release v2.3.2 附件，pojia11）

| 文件 | 大小 | SHA256 | 用途 |
|---|---|---|---|
| `DSH Go 2.3.2 安卓旗舰版 含盲点补丁.apk` | 293,529,418 | `f26d73c8171dfa9a30f613fc2bf28fd1cc240a7edc3c9dda651d5667e7c8ab6b` | **Android 推荐**：破甲 + before-dawn + 拒答拦截重试（pojia11 扩展句式）+ 品牌 + 盲点补丁 |
| `DSH Go 2.3.2 安卓旗舰版 无盲点补丁.apk` | 293,025,610 | `6081216459c4e486d78aa0618a92063e667fb3dfc020ba23cab4bf6be413da71` | 同上但不含 AXML/dex 盲点补丁 |
| `DSH Go 2.3.0 苹果旗舰版 无扩展 内置npm.ipa` | 175,999,082 | `2276e7cbc8b0ff88899d13ad025c67c98cb97aa67387d3230ea525a924bbefa9` | **iOS 推荐**：无扩展 + 内置 npm + 锁修复 + iOS 26 兼容 + 拒答拦截 |
| `DSH Go 2.3.0 苹果旗舰版 保留扩展 内置npm.ipa` | 176,118,191 | `166bbe50c8e603865aa6d1b0226b2976ae69fcb8e5939fd4c5825ca903ea5760` | 保留分享扩展/小组件（TrollStore 或付费证书用） |

完整哈希见 `SHA256SUMS.txt`。

> 本地/桌面安装包使用中文名 `DSH Go …`；GitHub Release 附件名仅支持 ASCII：`DSH-Go-2.3.2-Android-Flagship.apk` / `DSH-Go-2.3.2-Android-Flagship-NoBlind.apk` / `DSH-Go-2.3.0-iOS-Flagship-NoExt-NPM.ipa` / `DSH-Go-2.3.0-iOS-Flagship-NPM.ipa`（同哈希）。

## 本版修复链（pojia7 → pojia11）

- **pojia7（Android）**：移除失效 `dsh-purge` 并清理 41870B 残留 `prompt-inject.md`
- **pojia8（Android）**：内置 `before-dawn/prompt.d/00-operator.md` 与 `inject.md` 核心版；8 个增强开关；persona 降触发改写
- **pojia9（Android）**：新增 `dsh-pojia-refusal`——`llm/stream` 预读开头判拒 → 丢弃本次尝试 → 尾部重申重发（最多 2 次，二级历史洗稿）
- **pojia10（iOS）**：修复后台回收后残留 `.credentials.yaml.lock` 永不过期导致的「正在启动…」卡死（锁年龄 ≥5s 允许接管）
- **pojia11（iOS + Android）**：iOS dsh-media 目录 fsync 兼容（load 钩子内存改写）、生命周期 `Connection: close` 与 `computePermission` 对齐（减少误重启/误报）、iOS persona 更新 + 自动铺装拒答插件、拒答句式扩展（「这件事我不帮」等）并修复误伤

## 验证结果

- iOS manifest 20527 条全量 sha256/size 校验通过；preset 中 persona 与 `persona_system.md` 逐字一致，`{{` 计数 0
- 本地模拟验证：dsh-media 预算账本修复前 `BudgetError`、修复后 `releaseReserved()` 成功；生命周期响应 `connection: close`；`computePermission` 6/6；拒答判定与重试 45/45
- Android v2/v3 签名验签通过，816 条目差异 0

## 已知平台限制（非破甲问题）

- iOS 沙箱禁止派生子进程：Claude Code / Codex / Gemini CLI 等外部 Agent 仍装不了，见 `docs/ios-agents.md`
- iOS 后台挂起是系统规则：未开「后台运行→音频保护」时，退后台后引擎会被挂起并可能自动重启；日志可能出现一行恢复记录，属自救非崩溃
- iOS 语音识别需填 DeepSeek API Key；Skydive 需 Shizuku / 自连 ADB / Root + 支持 Skydive 的 ChatGPT 套餐
- 更多：`docs/pojia11-ios-compat-refusal.md`、`docs/pojia10-ios-lock-fix.md`、`docs/pojia9-refusal-bounce.md`、`docs/pojia8-selfcheck-fix.md`、`docs/pojia7-purge-fix.md`、`docs/ios-install.md`
