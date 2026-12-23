# iPhone 上用「其他 Agent」详细教程
### Claude Code / Codex / Gemini CLI / OpenCode / Qwen Code / Pi / Antigravity 一次讲清

适用：DSH Go iOS 2.3.0 旗舰版（官方 2.3.0、其他 iOS 版同理）
配套：安卓不受此限制，安卓机内带 Ubuntu 环境，可以直接在手机里装。

---

## 0. 先给结论

| 你想要的 | iPhone 能不能 | 怎么做 |
|---|---|---|
| 用 GPT / Claude 的**模型**聊天、干活 | ✅ 能，就在手机上 | 设置 → 模型渠道 → 登录 ChatGPT / Claude 订阅，或填 API Key（见 2.1） |
| 用 DSH 自带的 Agent + 破甲正文 | ✅ 能，就在手机上 | 本机引擎直接用（子代理、智能体团队也在） |
| 用 **Claude Code / Codex / Gemini CLI 这些具体 Agent** | ❌ 手机上装不了 | 把它们装在电脑或服务器上，iPhone 连过去用（方案 A / B / C） |
| 安卓手机装这些 Agent | ✅ 能 | 正常点「安装」即可 |

**"装不上其他 Agent" 是苹果系统限制，不是破甲造成的，也不是这个包坏了。** 官方原版 iOS 一模一样。

---

## 1. 为什么 iPhone 装不上（30 秒看懂）

App 里「Agent」页能接的后端一共这些：**Claude Code、Codex、Antigravity (agy)、OpenCode、Gemini CLI、Qwen Code、Pi**，以及自定义 ACP（Goose 之类）。

它们**不是 App 内置功能**，而是各自独立的命令行程序（`claude` / `codex` / `gemini` / `opencode`…）。App 的桥接层用 Node 的 `child_process.spawn` 去拉起这些进程。

- **安卓**：APK 自带整套 Ubuntu rootfs，可以正常起子进程 → 手机里点「安装」就能装、能跑。
- **iOS**：苹果沙箱禁止普通 App 派生子进程（fork/exec）。DSH Go 的 iOS 运行时是 NodeMobile 定制版，预加载补丁把所有子进程 API 直接封死：

`runtime/ohos/process/child-process.mjs`（2.3.0 runtime 原文件）：

```js
if (process.platform === 'openharmony') {
  const unavailable = () => {
    throw Object.assign(
      new Error('[ERR_OHOS_NO_SPAWN] OS child processes are unavailable on iOS; use the virtual runtime or a remote service.'),
      { code: 'ERR_OHOS_NO_SPAWN' });
  };
  for (const name of ['spawn', 'spawnSync', 'exec', 'execSync', 'execFile', 'execFileSync', 'fork']) {
    childProcess[name] = unavailable;
  }
  ...
}
```

于是：

1. 点「安装 Codex」→ 桥接层 `package-install.js` 调 `spawn(npm …)` → 直接抛 `ERR_OHOS_NO_SPAWN` → 安装失败
2. 就算你手动把程序塞进手机，启动 Agent 时还是要 `spawn` → 同样失败
3. 之前报的 `npm was not found on this host` 是另一个问题（iOS 运行时缺 npm），我们已在旗舰版里补了 npm；补完之后错误才推进到 `ERR_OHOS_NO_SPAWN` 这一步

**改包也绕不过**：iOS 内核不给非系统进程派生新进程的权限，不是配置、签名或文件权限的事（除非越狱插件，不在本包范围）。所以正确做法不是跟手机较劲，而是**把 Agent 放到电脑上，手机当遥控器**。

---

## 2. 先分清：你要的是「模型」还是「Agent」

### 2.1 只想用 GPT / Claude 的模型 → iPhone 本机就能做

这条最容易被忽略：**不用装任何 Agent，也不用电脑**。

1. 打开 DSH Go（iPhone）→ 设置 → **模型**（模型渠道）
2. 选 **官方** 下的 **OpenAI**：在浏览器里用 ChatGPT 账号登录并允许使用订阅 → 选该账号可用的模型
   （需要 Claude 就选 **Claude 账号登录** / 填 Anthropic API Key）
3. 或者用 DeepSeek 账号 / API Key；任何 OpenAI、Anthropic 兼容的服务也可以加自定义渠道
4. 新建会话选好模型即可开始

> 你之前截图里那个 `gemini-3.1-pro` 会话也是这种渠道。那次连续「本机出错了」是渠道/Key 的请求失败，不是这个 Agent 限制。
> 注意：走 DSH 自带 Agent 时，手机本机引擎里内置的破甲正文是生效的。

### 2.2 要的是 Claude Code / Codex 这些具体 Agent

它们有各自独立的工具、会话、审批、订阅额度，必须跑在能起子进程的系统上 → 电脑 / 服务器。往下看方案 A / B / C。

---

## 3. 方案 A：电脑装 DSH Go 桌面版 + 手机扫码（最推荐）

适合：有一台 Windows 10/11 或 macOS 13+ 的电脑，和手机连**同一个 Wi-Fi**。
桌面版官方自带「Agent 主机」：找到并启动电脑上的 DSH / Claude / Codex / agy，手机扫一下码就连上。

### 第一步：电脑装桌面版（上游官方，未改包，只当主机用）

下载地址（上游 Release，选 v2.3.0，桌面版目前最新就在这一版）：
`https://github.com/ccch1mneyyy/dsh-Go/releases/tag/v2.3.0`

| 系统 | 下载文件 |
|---|---|
| Windows（推荐） | `dsh-go-windows-x64-2.3.0-setup.exe`（约 75.5 MB）；不想安装就下 `dsh-go-windows-x64-2.3.0.zip`（约 108.6 MB）解压运行 |
| macOS（Apple 芯片） | `dsh-go-macos-arm64-2.3.0.dmg` |
| macOS（Intel） | `dsh-go-macos-x64-2.3.0.dmg` |
| Linux x64 | `dsh-go-linux-x64-2.3.0.AppImage` |

Windows 桌面版自带 Node 22 和 npm，不用另装环境。

**首次打开是四步向导：**

1. **扫描这台电脑**：自动发现 Claude、Codex、agy 等 Agent，一个个亮起来（显示：已登录 / 要登录 / 可安装）
2. 偏好：主题、开机自启、关闭收进托盘（Windows/macOS 还有自动更新开关）
3. **扫码连手机**（可跳过）：屏幕上显示二维码；Windows 这里会多一张防火墙放行卡
4. 开始

> ⚠️ **Windows 防火墙弹窗一定要点「允许访问」**（会要管理员确认）。
> 点了取消或关掉弹窗，会留下阻止规则：电脑自己一切正常，但手机永远搜不到这台电脑——这是最难查的一种失败。
> 已经误点了取消：Windows 安全中心 → 防火墙和网络保护 → 允许应用通过防火墙 → 找到随包带的 `node.exe` / DSH Go 勾上「专用」→ 确定。

### 第二步：在电脑上把 Agent 装上并登录

- 桌面版左栏「Agent」页 → 要用的那个点 **安装** → 装完点 **登录**，按提示在浏览器里完成（Claude / ChatGPT 账号）
- 也可以按第 6 节的命令行装和登录
- 装好且登录后，状态变成「已登录」

### 第三步：手机扫码配对

1. 确认手机和电脑在**同一个 Wi-Fi**
2. 手机 DSH Go → 打开对话列表 → 点底部当前主机名 → **切换主机** → **连接电脑或服务器** → 选 **扫码配对电脑**
3. 扫电脑「设备」页显示的二维码（电脑上也可能是首次向导第 3 步那个码）
4. 核对指纹（两边显示的一致）→ **信任并连接**
5. 配对完成，主机列表里选中这台电脑

> 二维码页如果提示「仅支持同一局域网直连」，就是字面意思：只能同 Wi-Fi。
> 要出门在外用 → 在电脑「设备」页开启 **自建中继（免登录）** 或登录 **DSH Remote**（见第 5 节），二维码/链接会自动带上跨网路径。

### 第四步：手机上开始用

- 主机切到这台电脑后，在对话页 / Agent 页就能看到这台电脑上的 Agent 实例，选它开聊
- **Agent 在电脑上跑，手机锁屏、切后台、断网都不影响它继续干**（「Claude、Codex 等直接在电脑上工作，手机断开也会接着做」）
- 同一 Agent 可以加多个实例（每个实例独立对话与配置）；多台手机可同时连这台电脑
- 蜂巢页还能把电脑上的 Agent 拉进群协作

---

## 4. 方案 B：SSH 主机（没装桌面版，或远程服务器）

适合：Linux 服务器、Mac、开了 OpenSSH 的 Windows。**电脑只要有 Node.js 22+ 就能用，不装 DSH 也行（「仅 Agent」模式）。**

### 电脑侧准备

1. **Node.js 22 以上**，命令行确认：`node -v` ≥ 22
2. **开 SSH 服务**
   - **Windows**：设置 → 系统 → 可选功能 → 添加功能 → 搜「OpenSSH 服务器」→ 安装；然后管理员 PowerShell：
     ```powershell
     Start-Service sshd
     Set-Service -Name sshd -StartupType Automatic
     ```
   - **macOS**：系统设置 → 通用 → 共享 → 打开「远程登录」
   - **Linux**：`sudo apt install openssh-server && sudo systemctl enable --now ssh`
3. （可选，要 DSH 对话时）装 DSH：`npm i -g @deepseek-ai/dsh`
4. 记下这台电脑的 IP（局域网 `ipconfig` / `ifconfig`，或服务器公网 IP）

### 手机侧步骤

1. 对话列表底部主机名 → **切换主机** → **连接电脑或服务器** → **添加 SSH 主机**
2. 填：
   - **主机**：电脑 IP（如 `192.168.1.20`）
   - **用户名**：电脑登录用户名
   - **端口**：默认 22
   - **名称**：可留空
3. 登录方式：**密码** 或 **私钥**（私钥可从文件导入；有口令填「私钥密码（可选）」）
4. **实例管理**：
   - 只要 Agent：选 **仅 Agent**（免装 DSH，首次连接自动部署轻量 Agent 主机，只写 `~/.dsh-go`）
   - 要 DSH 对话：默认 **托管 DSH**，启动命令 `dsh web`；用 nvm 装的填完整路径
   - 电脑已有自己管理的 DSH：选 **已有 DSH**，填远端端口 + 该实例启动链接里的 DSH 登录令牌
5. **工作目录（可选）**：新对话默认目录（已有 DSH 模式要用绝对路径）
6. 点 **测试连接** → 首次弹「信任这台主机？」→ 核对电脑上的指纹一致 → **信任并连接** → **保存** → 在主机列表里选中它
7. 之后同方案 A 第二步：在 Agent 页安装并登录 Agent

> 登录凭证只保存在手机安全存储里；电脑上的 `~/.dsh-go` 可整个删除重装，不影响你的项目文件。

---

## 5. 方案 C：DSH Remote（跨网络 / 不同 Wi-Fi / 不想折腾端口）

端到端加密，不用配网络，适合手机和电脑不在同一个网络的场景。

1. **电脑上**：在 DSH 里装好远程插件并登录（上游项目 [liguobao/ds-harness-remote](https://github.com/liguobao/ds-harness-remote)；DSH Go 桌面版「设备」页也有 DSH Remote 登录入口，支持扫码配对/邮箱密码/2FA）
2. **手机上**：切换主机 → 连接电脑或服务器 → 远程主机 → 用**同一账号**登录（如「使用 GitHub 登录」）；列表里选在线的主机
3. 首次连接核对身份指纹（与电脑远程插件上显示的一致）→ **信任并连接**
4. 支持的主机还能「扫码配对电脑」：先登录 DeepSeek，再扫电脑 Remote 插件上的配对二维码，核对指纹后按提示输验证码
5. 连接自动尝试 局域网/P2P → TURN → 中继，无需手动开开关

限制（与 Agent 无关，心里有数）：网页版需主机 Remote 插件 0.6.6+；旧插件仅支持图片；DS Bot、导出对话日志在 Remote 下不可用；一次只能连一台 Remote 主机（要换 Host 先切换）。

---

## 6. 电脑上装 Agent、登录 Agent（速查表）

**App 能一键装的后端只有 4 个**：Claude、Codex、Pi，以及 Linux 主机上的 Antigravity。其余要在电脑上手动装好，再让 App 识别（Agent 设置里可以指定「主机上的可执行文件路径」）。

| Agent | App 里一键装 | 手动安装（电脑终端） | 登录 |
|---|---|---|---|
| **Claude Code** | ✅ 装 Claude Agent SDK | `npm i -g @anthropic-ai/claude-code` | 终端跑 `claude` → 输入 `/login`（Claude 账号/订阅）；或设 `ANTHROPIC_API_KEY` |
| **Codex** | ✅ `@openai/codex@0.177.4` | `npm i -g @openai/codex` | 终端跑 `codex login`（浏览器 Sign in with ChatGPT）；或设 `OPENAI_API_KEY` |
| **Pi** | ✅ `@earendil-works/pi-coding-agent@1.10.0` + `pi-acp@0.0.36` | `npm i -g @earendil-works/pi-coding-agent pi-acp` | 跑 `pi` 按提示登录 |
| **Antigravity (agy)** | ✅ 仅 Linux 主机（按官方 release manifest 下载） | 官方安装脚本 | `agy login`（Google 账号） |
| **Gemini CLI** | ❌ 只检测 | `npm i -g @google/gemini-cli` | 跑 `gemini` 选 Google 登录；或在模型渠道填 `GEMINI_API_KEY` |
| **Qwen Code** | ❌ 只检测 | `npm i -g @qwen-code/qwen-code` | 跑 `qwen` 登录；或在渠道填 Key |
| **OpenCode** | ❌ 只检测 | `npm i -g opencode-ai` | `opencode auth login` |
| Goose / 其他 | 自定义 ACP | 自行装 | Agent 设置里填 名称 / 命令 / 参数 |

要点：

- **模型渠道路由**：在「模型渠道」里填一次 Key，可给多个兼容 Agent 复用（「Key 只填一次，能用它的 Agent 共用」）
- **自家账号或订阅**：Claude / Codex / agy 等也可以「用 Agent 自家的账号或订阅」——点 App 里的「登录这个 Agent 的账号」，或直接在电脑终端登录（推荐先在终端登好，手机端检测到「已登录」最稳）
- **Windows 桌面版**优先用你系统里已有的 npm，没有才用自带的，装到 `~/.local`，**不需要管理员权限**；不污染系统 Node
- 装不上的排查看 `Agent` 页报错行：`npm was not found` = 电脑没 npm（去装 Node 22 LTS，自带 npm）；下载超时多为网络问题，换网络或镜像
- Linux 上 Codex 沙箱报错提示要装 `bubblewrap`：`sudo apt install bubblewrap`

---

## 7. 手机上在哪用

- 切换主机后：对话页/Agent 页出现该主机上的 Agent 实例，点开即聊；可「更换为其他 Agent」「添加一位 Agent」
- 「查看所有已连设备的在线 Agent、繁忙数、默认目录、可用模型、蜂巢群列表」——蜂巢/设备页里能一眼看各设备有哪些 Agent 在线
- 手机退后台、锁屏、断网都不影响主机上的 Agent 继续执行；手机回来后接着看
- 蜂巢（Agent Hive）：把手机、几台电脑上的 Agent 放进同一张蜂窝图里协作；「打开后无需切换主机，蜂巢里也能直接调度它的 Agent」

---

## 8. 常见问题排查

| 现象 | 原因 / 处理 |
|---|---|
| 手机扫码搜不到电脑、主机离线 | ① 手机和电脑不在同一 Wi-Fi；② **Windows 防火墙没放行**（最常见，按第 3 步放行 `node.exe`）；③ 电脑睡眠了 |
| 二维码提示「仅支持同一局域网直连」 | 扫码只走局域网；跨网请在电脑「设备」页开 **自建中继（免登录）** 或登录 **DSH Remote** |
| 手机本机点安装报 `ERR_OHOS_NO_SPAWN` | 正常，iOS 本机跑不了外部 Agent，按方案 A/B/C |
| 连上主机后 Agent 页显示「这台主机跑不了外部 Agent」 | 主机不支持或没权限，换方案 A 的桌面端或 B 的 SSH 主机 |
| 装 Agent 失败 502/超时 | 电脑网络问题，换网络/镜像；或用桌面版自带 npm |
| 登录失败 401 / 额度用尽 | 是 Agent 自己的账号问题，先在电脑终端上登录验证；免费额度/套餐不包含该 Agent 时需换账号或订阅 |
| 电脑没装 DSH 能不能用 Agent？ | 能，SSH 主机选「仅 Agent」（免装 DSH）；桌面版也不要求先装 DSH |
| 远程主机上有没有破甲？ | **没有**。手机包里内置的破甲正文只作用于**手机本机引擎**；电脑主机上的 DSH 对话走官方提示词，外部 Agent 用它自己的系统规则。要破甲就在手机上用本机对话 |
| 换主机后找不到手机上的对话/插件 | 对话、工作区、插件都属于各自主机，本机和远程主机是两套数据；可备份过去（设置 → 远程主机 → 对话备份） |

---

## 9. 一图选方案

```
你想在 iPhone 上用其他 Agent
├─ 只想用 GPT/Claude 模型？
│   └─ 不用电脑：设置 → 模型渠道 → 登录 ChatGPT / Claude 订阅 / 填 API Key
├─ 有电脑，同一个 Wi-Fi？
│   └─ 方案 A：电脑装 DSH Go 桌面版 → 扫码配对 → 手机选 Agent     ★推荐
├─ 电脑/服务器有 SSH，想轻量？
│   └─ 方案 B：手机 添加 SSH 主机 → 选「仅 Agent」→ 信任指纹 → 装 Agent
└─ 要出门跨网用？
    └─ 方案 C：电脑装远程插件登录 → 手机远程主机关联同一账号 / 扫码配对
```
