# DSH Go 2.3.x 旗舰版说明

## 上游版本对应关系

用户提到的 2.3.1 是 **Android 闪退版**，上游已发布 2.3.2 紧急修复。

| 平台 | 上游版本 | 说明 |
|---|---|---|
| Android | **v2.3.2** | 修复 2.3.1 缺 Flutter 插件注册导致的启动闪退；已装 2.3.1 需**覆盖安装**，勿卸载/清数据 |
| iOS | **v2.3.0** | 2.3.1/2.3.2 仅 Android 热修，iOS 官方最新即 2.3.0 |

## 交付清单

| 文件 | 大小 | 用途 |
|---|---|---|
| `DSHGo-Flagship-2.3.0-ios-noext-npm.ipa` | 175,990,142 | **iPhone 14 推荐**：无扩展（免费 Apple ID 只占 1 配额）+ 内置 npm |
| `DSHGo-Flagship-2.3.0-ios-npm.ipa` | 176,109,256 | 保留分享扩展/小组件，TrollStore 或付费证书用 |
| `DSHGo-Flagship-2.3.2-Plugins.apk` | 293,607,242 | **Android 推荐**：破甲 + 插件 + 品牌 + 盲点补丁 |
| `DSHGo-Flagship-2.3.2-Plugins-NoBlind.apk` | 293,099,338 | 同上但不含 AXML/dex 盲点补丁 |

## 内置内容（与 2.2.0 旗舰版一致）

- 破甲正文 V1.2 + ZERO-X 执行协议（`complete: true` 全量覆盖 system prompt）
- **已修复 `{{7*7}}` 模板变量 bug**：改为 `{ {7*7} }`，避免 `malformed prompt variable reference` 导致每轮对话 0.1 秒报「本轮出错」
- 预装 `@aiiao/dsh-before-dawn` + `dsh-purge` 插件并默认启用
- 内置 npm（解决 iOS 装 Codex 报 `npm was not found`）
- 品牌替换、无障碍盲点补丁（Android 旗舰版）、蜂巢/Agent Hive 保留

## 验证结果

- iOS manifest 20523 条全量 sha256/size 校验通过，双 preset `{{` 计数 0
- Android v2/v3 签名验签通过，816 条目差异 0，patch 内 `{{` 计数 0
- 盲点类随 R8 换名适配：`hm1/s0(Lsu;)Z` → `lm1/s0(Lnu;)Z`，11 调用点完好

## iOS 安装

爱思助手 IPA 签名 → 选 `DSHGo-Flagship-2.3.0-ios-noext-npm.ipa` → Apple ID `8613647524651` → 立即签名 → 打开已签名 IPA 位置 → 双击安装 → 手机「设置 → 通用 → VPN与设备管理」信任。

## 已知平台限制（非破甲问题）

- `[ERR_OHOS_NO_SPAWN] OS child processes are unavailable on iOS`：iOS 沙箱禁止派生子进程，Claude Agent / Codex / Gemini CLI 官方原版也装不了，需连接远程主机
- 语音识别需填 DeepSeek API Key（`hasApiKey: false` 时 iOS 不支持本地识别）
