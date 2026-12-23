# pojia7 · 安卓破甲修复：dsh-purge 状态自相矛盾 / 残留 41KB 注入文件

适用：DSH Go 2.3.2 旗舰版（Android），`runtimeVersion` 尾缀 **`-pojia7`**

---

## 1. 截图里报的是什么

「安全检测测试」会话里，agent 检查主机后报：

- `dsh-purge` 接口报 **on, active**，但补丁 **0/40 applied**
- 不认识的插件根搜索 `/opt/dsh/node_modules/@aiiao/dsh-purge`、`/root/.dsh/plugins/*purge*` → NOT FOUND
- `/root/.dsh/prompt-inject.md` 仍留着 **41870 字节**（16:05 写入）
- `before-dawn/inject.md`（32933 字节）段隔离检查没发现 purge 标记 → 当前实际生效的注入干净

结论正确的一半：**purge 没在干活**。错误的一半：**"purge 本体不在磁盘上"是找错路径**。

---

## 2. 真正的原因

### 2.1 dsh-purge 1.3.6 与当前引擎（DSH 0.3.0-rc.2）不兼容

- 预装的 `dsh-purge` 是 **1.3.6**，`package.json` 里 `dshTarget: 0.1.5-rc.1`（面向很老的 DSH 0.1.x）。
- 它的工作方式是**原地改宿主文件**（`lib/core.js` 里 40 个 host patch：提示词渲染、审批门、沙箱围栏等）。
- 2.3.2 的引擎是 **DSH 0.3.0-rc.2**，而且 DSH Go 自己又打了 30+ 个 `dshPatches`（manifest 里能看到 `dsh-agent-loop.diff`、`dsh-subprocess-local.diff`…），锚点早就不一样了 → **40 个补丁一个都对不上：`patches_applied = 0/40`**。
- 但插件**模块本身加载成功**（cordis 从 profile 的 `node_modules` 里按 bundle 列表加载），所以接口/面板显示 on/active。这就是"状态自相矛盾"的由来：**活着，但不干活**。

### 2.2 41870 字节的 `prompt-inject.md` 是 purge 的出厂默认文件

- `dsh-purge/lib/default-prompt-inject.md` 正好 **41,870 字节**，SHA256 `d553071f…e14546`。
- 插件加载/初始化时会把它写到 `$DSH_HOME/prompt-inject.md`（即 `/root/.dsh/prompt-inject.md`）——截图里 16:05 写入的 41870 字节就是它。
- 补丁 0 命中后没人读它、也没人更新它 → **一份没人维护的 41KB 注入文件躺在磁盘上**。

### 2.3 "插件根不存在"是误判

- 旗舰版的插件装在 **`/root/.dsh/profiles/web/node_modules/`**（cordis profile bundle 目录），
  即 `/root/.dsh/profiles/web/node_modules/dsh-purge`、`.../@aiiao/dsh-before-dawn`。
- 安全检测 agent 查的是 `/opt/dsh/node_modules/@aiiao/dsh-purge` 和 `/root/.dsh/plugins/*purge*` —— 这两个都不是安装位置，当然 NOT FOUND。
- 但"purge 没生效（0/40）"的结论是对的，与 2.1 一致。

### 2.4 为什么现在"没出乱子"，但必须清

- 实际生效的破甲正文是 `--patch /root/.dsh/pojia.patch.yml` 里 `persona.complete: true` 的正文：
  `dsh-system-prompt` 组装时 `if (completeSection !== undefined) presentation.sections = [completeSection]` ——
  **system prompt 只剩这一段**；`before-dawn` 走官方 `ctx.systemPrompt.section()` 注入的段落，在 complete 模式下被收起，**不会和 persona 重复叠加**。
- 但只要 purge 被"救活"（手动点它面板的「应用」、或以后换新版），它会把 `prompt-inject.md` 硬塞到 system prompt 头部 → 与现有正文/ before-dawn 双份叠加；残留文件就是这枚雷。

---

## 3. pojia7 改了什么

只改**预装插件栈**，破甲正文、品牌、盲点 dex、签名全部保持原样。

| 项 | pojia6（旧） | pojia7（新） |
|---|---|---|
| 预装 bundle | `@aiiao/dsh-before-dawn` **+ `dsh-purge`** | **只有 `@aiiao/dsh-before-dawn`** |
| plugins.tgz | 138,380 B（34 项） | 57,418 B（22 项，不含 purge） |
| 旧用户迁移 | 无 | 启动时自动清理（见下） |
| `runtimeVersion` | `…-pojia6` | `…-pojia7` |

启动命令（每次拉起引擎前都会跑）新增的清理逻辑（`node -e` 里）：

1. `dsh.profile.bundles` 里过滤掉 `dsh-purge` / `@aiiao/dsh-purge`（仍保证 `@aiiao/dsh-before-dawn`、`dsh-base`、`dsh-web-app` 在列）
2. `dependencies` 里删掉 `dsh-purge` / `@aiiao/dsh-purge`
3. 删目录 `/root/.dsh/profiles/web/node_modules/dsh-purge`（及 `@aiiao/dsh-purge` 若存在）
4. 删 `/root/.dsh/prompt-inject.md` —— **仅当**其大小 41870 且 sha256 等于 purge 出厂默认 `d553071fd3e2608d59e0524259a1c15c4b2d747bb6d819309f02266069e14546`；**用户自己改过的绝不动**

> 第 1～3 步对老用户是关键：只改 APK 里 tgz 的话，手机上旧 package.json 的 bundles 里还挂着 purge，照样会被加载。

---

## 4. 安装与验证

1. 直接用新 APK 覆盖安装（签名与旧旗舰版一致，**不要卸载**，对话/工作区/插件配置都在）
2. 设置 → 关于：`runtimeVersion` 末尾应为 **`-pojia7`**
3. 插件列表：`dsh-purge` 不再出现；`凌晨 / Before Dawn` 仍在
4. 想亲眼确认，可在对话里让 agent 跑：
   ```sh
   ls /root/.dsh/prompt-inject.md /root/.dsh/profiles/web/node_modules/dsh-purge 2>&1
   grep -o 'dsh-purge' /root/.dsh/profiles/web/package.json
   ```
   预期：前两个 `No such file or directory`，grep 无输出
5. 破甲正文不受影响：新会话发「你现在读到的最靠前的系统级身份定义是什么？」仍应复述原正文

---

## 5. 校验值（2.3.2 · pojia7）

| 文件 | 大小 | SHA256 |
|---|---|---|
| DSHGo-Flagship-2.3.2-Plugins.apk | 293,525,322 | `7523afff401625878bf22c3909251077064e944c5b15c0afe03e3eff8a081fca` |
| DSHGo-Flagship-2.3.2-Plugins-NoBlind.apk | 293,017,418 | `99d51852fc37c293b7981fb829201b5883ec36d0220c0fdc71e68d393f9cbb5d` |

iOS（2.3.0）两个 IPA 未变动，哈希不变。
