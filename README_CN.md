# Antigravity Token Guard（Token 实时监控与自动交接守卫）

[English Documentation](./README.md)

**一个零第三方 Python 依赖、纯本地运行的 Google Antigravity 插件：把「实时 Token 监控 → 超长/跨时段冷启动预警 → 自动浓缩交接 `Tasks.md` → 一键新开干净会话」打通成完整省 Token 闭环。**

---

## 核心特性

1. **实时侧边栏仪表盘（零模型 Token 消耗）**
   - 作为 MCP App 同时挂载在右侧辅助栏（`aux_pane`）和全局侧栏（`global`）。
   - 纯本地解析 `transcript.jsonl` 与只读查询 `conversation_summaries.db`，实时展示当前上下文占比、缓存命中率、今日新增消耗与预算进度。
2. **超长上下文 & 跨时段冷启动双预警（`PreInvocation` Hook）**
   - 仅在每轮首次调用触发，不刷屏。
   - 当上下文超过黄/红灯阈值，或在长对话（默认 `>= 80K`）中**中断 15 分钟以上**续聊（极易触发 Prompt Cache 失效全量重算）时，自动在回复顶部输出红/黄灯进度条预警。
3. **高危自动浓缩 `Tasks.md` + 一键新开交接会话**
   - 当项目对话触发红灯（或“黄灯 + 冷启动”）时，自动注入一次性交接指令，让模型在本轮顺手将最新进展、核心文件、踩坑红线和下一步待办浓缩写入项目根目录 `Tasks.md`（控制在 80 行以内），带冷却防刷屏。
   - 侧边栏内置**一键新建交接会话**按钮，直接开新对话并读取 `Tasks.md` 无缝续接，省下高昂的重复上下文费用。
4. **极轻量、零依赖**
   - 后端 MCP Server 与 Hook 全部采用 Python 3.9+ 标准库实现，前端已预打包为单个 `ui/dist/dashboard.html`，普通安装无需 Node.js。

---

## 一键安装（macOS / Linux）

```bash
git clone https://github.com/house0517/antigravity-token-guard.git
cd antigravity-token-guard
./install.sh
```

安装脚本会自动完成：
- 自动探测本机可用的 `python3` 绝对路径，写入 `hooks.json` 和 `mcp_config.json`（避免 Electron GUI 进程 `PATH` 找不到 Python）。
- 安装插件到 `~/.gemini/config/plugins/token-monitor/`。
- 重复执行升级时自动保留你已有的 `config.json` 自定义阈值。

安装完成后，重启 Google Antigravity（或在插件管理中启用 **Token 实时监控**）即可在侧边栏打开「Token 监控」。

---

## 默认阈值配置（`config.json`）

可直接在侧边栏 UI 中实时调整，也可手动编辑 `~/.gemini/config/plugins/token-monitor/config.json`：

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

## 二次开发

如需修改侧边栏前端源码（`ui/src/app.js`）：

```bash
cd ui
npm install
npm run build
```

构建生成新的 `ui/dist/dashboard.html` 后，在侧边栏关闭并重新打开「Token 监控」标签即可生效。

### 踩坑备忘（给 Antigravity 插件开发者）
- **PreInvocation Hook 输出格式**：必须严格返回 `{"injectSteps": [{"systemMessage": {"systemMessage": "..."}}]}`，不要额外包装 `metadata` 等字段，否则 Antigravity protojson 解析器会静默忽略。
- **MCP App `sendMessage` 参数**：`content` 必须传数组 `[{ type: "text", text: "..." }]`，不能传单个对象。

---

## 开源协议

[MIT](./LICENSE)
