# Skydive 安卓端使用教程（已装 Shizuku 版）

适用：安卓 + DSH Go 2.3.2 旗舰版（已内置 Skydive）
前提：手机已安装 Shizuku（你已下载）

---

## 一、先启动 Shizuku（装好 ≠ 已启动）

Shizuku 装上后必须"启动"一次它的服务，否则 DSH Go 里永远显示未运行。

### 方式 1：手机内无线调试启动（Android 11+，不用电脑，推荐）

1. 手机连 Wi-Fi
2. 设置 → 关于手机 → 连点「版本号」7 次（开启开发者选项）
3. 设置 → 开发者选项 → 打开「无线调试」
4. 打开 **Shizuku App** → 点「通过无线调试启动」→ 按提示在系统「无线调试」里点「使用配对码配对设备」→ 记下 6 位配对码
5. 下拉通知栏，在 Shizuku 的通知里填这 6 位码 → 点「启动」
6. Shizuku 主页显示 **Shizuku 正在运行** = 成功（状态栏常驻通知）

### 方式 2：电脑一键启动（USB 线）

手机开 USB 调试 → USB 连电脑 → 双击本目录 `一键激活Shizuku.bat` → 看到成功提示即可。

### 方式 3：已 root 的手机

打开 Shizuku App → 授予 root 权限 → 自动启动。

> 重启手机后 Shizuku 需要重新启动（方式 1 再走一遍或跑一次 bat）。

---

## 二、在 DSH Go 里授权 Shizuku

1. 打开 **DSH Go**
2. 进入 **不打扰模式**（Skydive 页点「去连接」也能到）
3. 连接方式 → **Shizuku**（应显示「Shizuku 已安装 / 已运行」）
4. 点 **授权** → 弹出 Shizuku 授权框 → 选「**始终允许**」
5. 没弹窗时：打开 Shizuku App → 应用管理 → 找到 **DSH Go** → 开关打开，再回 DSH Go 点一次授权

---

## 三、在 Skydive 页开始任务

1. 打开 DSH Go → Skydive 页（截图里那张「想让 Skydive 帮你做什么？」）
2. 顶部状态不再是「先连接 Shizuku、无线 ADB 或 Root」，可以点「开始」
3. 选择共享范围：「**主屏**」（下拉可切换）
4. 输入或语音说你要做的事（如「打开设置查看电池」「看看系统版本」）
5. 点「**开始**」
6. 首次会弹系统确认：
   - 屏幕共享 / 录屏授权 → 允许
   - 麦克风（要用语音时）→ 允许
   - 电池优化/通知 → 允许，防止后台被杀
7. 开始后「所选屏幕将共享给 ChatGPT」；屏幕顶部出现悬浮指针/胶囊
8. 参数可调：
   - 速度：标准 / 极速
   - 推理：低 / 中 / 高
   - 指针：丝滑优先 / 速度优先
   - 「手机任务优先用 Skydive」开关：打开后普通手机操控任务也走 Skydive

---

## 四、ChatGPT 账号与套餐（重点）

在 Skydive 页底部登录 ChatGPT 账号（你截图里是 `leizhicheng@proton.me`，标记 **Free**）。

APK 里明确写了这三句：

- `Needs a plan with Skydive. Credentials stay encrypted on this device.`
- `The free plan may not include Skydive`
- `Check whether your plan and region support Skydive.`

**结论：免费套餐大概率不能用 Skydive，需要支持 Skydive 的 ChatGPT 付费套餐（Plus/Pro/Team 等），且账号所在地区要支持。**

- 如果连上 Shizuku 后点开始提示套餐/地区不支持 → 换付费套餐账号，或点底部账号退出重登
- 登录凭据保存在本机（加密），不用每次重登

---

## 五、常见问题

| 现象 | 处理 |
|---|---|
| Shizuku 显示未运行 | 方式 1 重走一次；重启手机后必须重开 |
| 不打扰模式里 Shizuku 显示未授权 | Shizuku App → 应用管理 → 打开 DSH Go 开关 |
| 开始后马上停 | 检查是否给了屏幕共享/录屏权限，是否被电池优化杀后台 |
| 提示需要套餐/地区 | 见第四节，需要付费且地区支持 |
| 熄屏/锁屏后任务断 | 保持亮屏，或设置里允许后台运行、关电池优化 |
| 电脑 bat 用不了 | 确认手机已开 USB 调试并点「允许此电脑调试」 |
