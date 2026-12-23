# DSH Go 2.3.x 旗舰版说明（当前发布：Android pojia9 / iOS pojia10）

## 上游版本对应关系

用户提到的 2.3.1 是 **Android 闪退版**，上游已发布 2.3.2 紧急修复。

| 平台 | 上游版本 | 说明 |
|---|---|---|
| Android | **v2.3.2** | 修复 2.3.1 缺 Flutter 插件注册导致的启动闪退；已装 2.3.1 需**覆盖安装**，勿卸载/清数据 |
| iOS | **v2.3.0** | 2.3.1/2.3.2 仅 Android 热修，iOS 官方最新即 2.3.0 |

## 交付清单（Release v2.3.2 附件）

| 文件 | 大小 | SHA256 | 用途 |
|---|---|---|---|
| `DSHGo-Flagship-2.3.2-Plugins.apk` | 293,529,418 | `fb526598…0ab00f` | **Android 推荐**（pojia9）：破甲 + before-dawn + 拒答拦截重试 + 品牌 + 盲点补丁 |
| `DSHGo-Flagship-2.3.2-Plugins-NoBlind.apk` | 293,025,610 | `07754307…262af4` | 同上但不含 AXML/dex 盲点补丁 |
| `DSHGo-Flagship-2.3.0-ios-noext-npm.ipa` | 175,990,818 | `b885dd0b…0689dc0` | **iOS 推荐**（pojia10）：无扩展（免费 Apple ID 只占 1 配额）+ 内置 npm + 后台残留锁修复 |
| `DSHGo-Flagship-2.3.0-ios-npm.ipa` | 176,109,926 | `ee47a00b…5845f8` | 保留分享扩展/小组件，TrollStore 或付费证书用（pojia10） |

完整哈希见 `SHA256SUMS.txt`。

## 本版修复链（pojia7 → pojia10）

- **pojia7（Android）**：移除失效 `dsh-purge`（1.3.6 面向 DSH 0.1.5，0/40 补丁命中）并清理 41870B 残留 `prompt-inject.md`
- **pojia8（Android）**：内置 `before-dawn/prompt.d/00-operator.md` 与缺失时的 `inject.md` 核心版；8 个增强开关显式写死；persona 话术降触发（V1.2/ZERO-X 全文保留）
- **pojia9（Android）**：新增插件 `dsh-pojia-refusal` —— `llm/stream` 预读回复开头判拒绝 → 丢弃该次输出版本不进会话 → 尾部重申重发（最多 2 次，第 2 级历史洗稿）
- **pojia10（iOS）**：修后台回收后卡「正在启动…」—— iOS 无 `/proc`，`dsh-atomic-write` 锁身份恒为 `-`、`kill(pid,0)` 遇 PID 复用/EPERM 判不出持有者已死 → 残留 `.credentials.yaml.lock` 永不过期；现锁年龄 ≥5s 直接接管
- 2.3.0 基线已含：`{{7*7}}` 模板变量修复（改为 `{ {7*7} }`）、iOS 内置 npm、盲点类适配 `lm1/s0(Lnu;)Z`、品牌替换、蜂巢保留、Android Skydive 实验室

## 验证结果

- iOS manifest 20523 条全量 sha256/size 校验通过（pojia10：仅 `dsh-atomic-write/lib/index.js` 13,531→13,949 B 与 manifest 一条变化）
- Android v2/v3 签名验签通过，816 条目差异 0，patch 内 `{{` 计数 0
- pojia10 锁逻辑 Node 单测 6/6：复现原版 `FileLockError`；补丁版残留锁立即接管、新鲜活锁不误抢、龄 1s 约 4.1s 后接管、linux 语义不变

## iOS 安装

爱思助手 IPA 签名 → 选 `DSHGo-Flagship-2.3.0-ios-noext-npm.ipa` → Apple ID `8613647524651` → 立即签名 → 打开已签名 IPA 位置 → 双击覆盖安装（勿卸载）→ 手机「设置 → 通用 → VPN与设备管理」信任。

## 已知平台限制（非破甲问题）

- iOS 沙箱禁止派生子进程：Claude Code / Codex / Gemini CLI 等外部 Agent 仍装不了，需按 `docs/ios-agents.md` 连电脑/服务器
- iOS 语音识别需填 DeepSeek API Key（设置 → 模型渠道）
- Skydive 需 Shizuku / 自连 ADB / Root + 支持 Skydive 的 ChatGPT 套餐

更多见 `docs/pojia7-purge-fix.md`、`docs/pojia8-selfcheck-fix.md`、`docs/pojia9-refusal-bounce.md`、`docs/pojia10-ios-lock-fix.md`、`docs/ios-install.md`。
