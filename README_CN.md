# 🪙 穷鬼的 Token 守卫者（Antigravity Token Miser）

[English Documentation](./README.md)

> *“去倒杯水 15 分钟回来接着聊，看着 200K 上下文缓存过期全量重算，心都在滴血——于是我写了这个穷鬼守卫。省下来的不是 Token，是真金白银的额度。”*

**穷鬼的 Token 守卫者（Antigravity Token Miser）** 是一个零第三方 Python 依赖、纯本地运行的 **Google Antigravity** 省钱插件。不同于只能事后“看账单”的监控看板，它直接打通了完整的省 Token 闭环：

**实时监控占比 → 超长 / 冷启动防重算预警 → 自动浓缩交接 `Tasks.md` → 一键新开干净会话。**

---

## 为什么 Antigravity 对话越聊越烧钱？

在真实的长对话开发中，额度悄悄见底往往栽在两个坑里：

1. **上下文滚雪球**：聊到 150K–200K+ 以后，哪怕只问一句“帮我改个变量名”，也要拖着几十万字历史一起算。
2. **跨时段冷启动缓存失效**：离开电脑 15 分钟以上再回来续聊长对话，Prompt Cache 已经过期，下一句话直接触发全量重算。

**穷鬼的 Token 守卫者** 会在你烧钱前亮灯拦住你，顺手把当前项目进度浓缩成一份不超过 80 行的 `Tasks.md`，点一下侧边栏按钮就能切到全新低消耗会话无缝续接。

---

## 核心特性

1. **实时侧边栏仪表盘（零模型 Token 消耗）**
   - 作为 MCP App 同时挂载在右侧辅助栏（`aux_pane`）和全局侧栏（`global`）。
   - 纯本地解析 `transcript.jsonl` 与只读查询 `conversation_summaries.db`，实时展示当前上下文占比、缓存命中率、今日新增消耗与预算进度。
2. **超长上下文 & 跨时段冷启动双预警（`PreInvocation` Hook）**
   - 仅在每轮首次调用触发，不刷屏。
   - 上下文超过黄/红灯阈值，或在长对话（默认 `>= 80K`）中断 **15 分钟以上**续聊时，自动在回复顶部输出红/黄灯进度条预警。
3. **高危自动浓缩 `Tasks.md` + 一键新开交接会话**
   - 项目对话触发红灯（或“黄灯 + 冷启动”）时，自动注入一次性交接指令，让模型顺手将项目目标、已完成文件、踩坑红线和下一步待办写入根目录 `Tasks.md`（带冷却机制防重复触发）。
   - 侧边栏内置**一键新建交接会话**按钮，直接开新对话并让新会话先读 `Tasks.md` 接管。
4. **极轻量、零依赖**
   - 后端 MCP Server 与 Hook 全部采用 Python 3.9+ 标准库实现；前端已预打包为单个 `ui/dist/dashboard.html`，普通安装无需 Node.js。

---

## 一键安装（macOS / Linux）

```bash
git clone https://github.com/house0517/antigravity-token-miser.git
cd antigravity-token-miser
./install.sh
```

安装脚本会自动完成：
- 自动探测本机可用的 `python3` 绝对路径，写入 `hooks.json` 和 `mcp_config.json`（避免 Electron GUI 进程 `PATH` 找不到 Python）。
- 安装插件到 `~/.gemini/config/plugins/token-monitor/`。
- 重复执行升级时自动保留你已有的 `config.json` 自定义阈值。

安装完成后，重启 Google Antigravity（或在插件管理中启用 **Token 实时监控**）即可在侧边栏打开「Token 监控」。

---

## 默认阈值配置（`config.json`）

可直接在侧边栏 UI 中实时切换档位/调整阈值，也可手动编辑 `~/.gemini/config/plugins/token-monitor/config.json`：

```json
{
  "context_warn_tokens": 120000,
  "context_danger_tokens": 200000,
  "daily_budget_fresh_tokens": 3000000,
  "cold_start_gap_minutes": 15,
  "cold_start_min_context_tokens": 80000,
  "auto_handoff_tasks_md": true,
  "handoff_retrigger_delta_tokens": 60000
}
```

---

## 二次开发与踩坑备忘

如需修改侧边栏前端源码（`ui/src/app.js`）：

```bash
cd ui
npm install
npm run build
```

构建生成新的 `ui/dist/dashboard.html` 后，在侧边栏关闭并重新打开「Token 监控」标签即可生效。

- **PreInvocation Hook 输出格式**：必须严格返回 `{"injectSteps": [{"systemMessage": {"systemMessage": "..."}}]}`，不要额外包装 `metadata` 等字段，否则 Antigravity protojson 解析器会静默忽略。
- **MCP App `sendMessage` 参数**：`content` 必须传数组 `[{ type: "text", text: "..." }]`，不能传单个对象。

---

## 开源协议

[MIT](./LICENSE)
