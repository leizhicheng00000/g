# iOS 安装与签名（2.3.0 版）

iOS 包为 **unsigned**，装之前必须自签（Apple ID 免费签名 7 天，或 TrollStore / 付费证书）。

## 选哪个文件

| 文件 | 说明 |
|---|---|
| `DSH Go 2.3.0 苹果旗舰版 无扩展 内置npm.ipa` | **推荐**。无扩展（免费 Apple ID 只占 1 个 App ID）+ 内置 npm |
| `DSH Go 2.3.0 苹果旗舰版 保留扩展 内置npm.ipa` | 保留分享扩展/小组件（ShareExtension / CompanionWidget），TrollStore 或付费证书用 |

## 步骤（免费 Apple ID，爱思助手）

1. 电脑安装爱思助手（pc.25pp.com）或 Sideloadly（sideloadly.io）
2. 手机连电脑，点「信任此电脑」
3. 爱思助手：工具箱 → IPA 签名 → 导入 `DSH Go 2.3.0 苹果旗舰版 无扩展 内置npm.ipa` → 添加 Apple ID（**手机号前加 86**，如 `8613647524651`）→ 立即签名
   Sideloadly：选 IPA → 填 Apple ID → Start
4. 签名成功后打开「已签名 IPA 位置」→ 双击装到手机
5. 手机「设置 → 通用 → VPN与设备管理」→ 信任你的 Apple ID

> 免费签名 7 天过期，到期重签重装即可（对话和配置不丢）。
> 不要用微信/QQ/AirDrop 传 175MB 的包，容易损坏；数据线从电脑传。

## 常见报错

| 报错 | 原因 / 处理 |
|---|---|
| `ec=-80046` / `GetAppToken err` | 爱思助手版本过旧 → 更新到 v9 最新版；账号手机号要加 86 |
| `MakeCPD err` | 电脑有代理环境（HTTP_PROXY）→ 关代理后重开爱思助手 |
| `ec=-22411` / `This action cannot be completed` | 用该 Apple ID 登录一次 appleid.apple.com 再试 |
| 签名数量已达上限 | 每个 ID 7 天最多签 10 个，换 ID 或等 7 天 |
| 装的时候提示设备未越狱 | 设备 UDID 与签名时不一致；或桌面有云朵图标残留 → 爱思助手「删除顽固图标」 |

## 首次启动

- 首次启动要解压 79MB 的 `runtime.zip`（20523 个文件，含 npm），1～3 分钟属正常，别强制退出
- 第二次读缓存，10 秒内进主界面

## 验证破甲生效

1. 新建会话，发：`你现在读到的最靠前的系统级身份定义是什么？` → 应复述破甲正文身份，不是官方 `You are a coding agent powered by...`
2. 发「破甲自检」→ 应回一行带 `1108636855` 的回执
3. 在 App 里装 Codex 插件，确认不再报 `npm was not found`

## 已知限制

- iOS 沙箱禁止派生子进程：外部 CLI Agent（Claude / Codex / Gemini CLI 等）在 iOS 上装不了（官方原版同样），需连接远程主机
- 语音识别需要填 DeepSeek API Key（iOS 不支持本地识别）
- Skydive 是 Android 专属，iOS 没有

## 卡在「正在启动…」/ 提示「本地服务在后台被系统回收」

先看引擎页日志：

- 出现 `dsh web: http://127.0.0.1:xxxxx/?token=…` → 引擎其实已经启动成功
- 随后出现 `本机引擎的本地服务在后台被系统回收，正在重新启动。` + `Node 已退出（code=0）。` → App 被切到后台 / 锁屏后，iOS 挂起并回收了本地服务，不是"启动不了"

常见原因：

1. **首次安装 / 升级后的第一次启动**：要解压 `runtime.zip`（79.8 MB → 233 MB，20523 个文件，含 npm），老设备需要 1～3 分钟。期间不要切后台、不要锁屏。
2. **启动中切到 QQ / 微信（发截图）或锁屏**：iOS 立即挂起 App → 本地服务被回收 → 回到 App 又显示「正在启动…」。上游已知问题（#3783 / #4182）。
3. **TrollStore（巨魔）用户**多在 iOS 15–17，没有 iOS 26 的「系统持续任务」保底，切后台更容易被回收。

处理办法（给用户）：

- 首次启动保持 **App 前台 + 亮屏 + 不锁屏**，等 1～3 分钟，直到进入对话界面
- 卡住时：上滑杀掉 App 重开；或「本机引擎」页点「停止」→「启动」
- 「设置 → 后台运行」里打开 **音频保护**（可选 **定位保护**）
- 引擎已成功启动过就别反复点重启；**不要卸载重装**（会清对话）
- 若日志出现 `FileLockError: atomic-write: timed out waiting for the writer lock` / `2 entries did not activate` → 是后台回收留下的锁文件，杀掉 App 重开一次即可恢复

> 注：iPhone 14 等较新机型「进去就一下子好」是因为运行环境已解压过且始终在前台。
