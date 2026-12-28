# Antigravity Token Guard

[中文文档](./README_CN.md)

**A zero-dependency, local-first Google Antigravity plugin for real-time token monitoring, cold-start cache-miss alerts, and automated `Tasks.md` context handoff.**

Instead of passively showing usage numbers, **Antigravity Token Guard** closes the full token-saving loop:

1. **Monitor** — Live sidebar MCP App dashboard (`aux_pane` & `global`) tracking current conversation context %, cache hit rate, and daily fresh token budget (polling locally with zero model token cost).
2. **Guard** — `PreInvocation` hook injects yellow/red warning banners at the top of replies when context grows too large **or** when resuming a long conversation after an idle gap (preventing silent cold-start full-context recomputation).
3. **Auto-Handoff** — When a project conversation hits red alert (or yellow + cold-start risk), automatically instructs the agent to distill progress into a concise `Tasks.md` (≤ 80 lines) in the project root, with a one-click sidebar button to launch a fresh, clean handoff session.

---

## Key Features

- **Zero Python Third-Party Dependencies**: Both the MCP App server (`server/mcp_server.py`) and `PreInvocation` hook (`hooks/pre_invocation.py`) run on the Python 3.9+ standard library only.
- **Cold-Start Cache-Miss Detection**: Warns you when resuming a long session (`>= 80K` tokens by default) after `15+` minutes of inactivity, where prompt cache expiration causes expensive full recomputation.
- **Automated `Tasks.md` Handoff with Cooldown**: Distills project goals, completed work, pitfalls, and next steps into `<workspace>/Tasks.md`, with configurable re-trigger delta (`60K` tokens / 30 min cooldown) to avoid spam.
- **One-Click Clean Session Launch**: Start a new conversation straight from the sidebar dashboard that immediately reads `Tasks.md`.
- **Live Threshold Presets & Tuning**: Adjust yellow/red context thresholds, daily budget, cold-start window, and auto-handoff toggle directly inside the sidebar UI.

---

## Quick Install (macOS / Linux)

> Pre-built `ui/dist/dashboard.html` is included in this repository — **no Node.js required** for standard installation.

```bash
git clone https://github.com/house0517/antigravity-token-guard.git
cd antigravity-token-guard
./install.sh
```

What `install.sh` does:
- Detects an absolute `python3` binary path on your machine (so GUI Electron subprocesses never fail on `PATH`).
- Installs the plugin into `~/.gemini/config/plugins/token-monitor/`.
- Preserves your existing `config.json` on upgrades.

Then restart Google Antigravity (or enable **Token 实时监控** in the Plugins Manager) and open the **Token 监控** sidebar panel.

---

## Configuration (`config.json`)

Default thresholds (editable directly from the sidebar UI or `~/.gemini/config/plugins/token-monitor/config.json`):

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

| Field | Default | Description |
|---|---|---|
| `context_warn_tokens` | `120000` | Yellow warning threshold for current context window |
| `context_danger_tokens` | `200000` | Red danger threshold for current context window |
| `daily_budget_fresh_tokens` | `3000000` | Daily fresh (non-cached) token budget |
| `cold_start_gap_minutes` | `15` | Idle gap (minutes) that triggers cold-start cache-miss warning |
| `cold_start_min_context_tokens` | `80000` | Minimum context size to trigger cold-start warning |
| `auto_handoff_tasks_md` | `true` | Auto-inject `Tasks.md` handoff instruction on high-risk turns |
| `handoff_retrigger_delta_tokens` | `60000` | Minimum context growth before re-triggering auto-handoff |

---

## Project Structure

```text
antigravity-token-guard/
├── plugin.json               # Plugin manifest
├── config.json               # Default alert & handoff thresholds
├── hooks.json                # PreInvocation hook registration
├── mcp_config.json           # MCP App server registration
├── install.sh                # One-command installer (auto-detects python3)
├── core/
│   └── analyzer.py           # Reads local transcript.jsonl & conversation_summaries.db
├── hooks/
│   └── pre_invocation.py     # Context guard & auto Tasks.md handoff injector
├── server/
│   └── mcp_server.py         # Pure-stdlib stdio JSON-RPC 2.0 MCP App server
├── ui/
│   ├── src/app.js            # Sidebar dashboard source
│   ├── build.mjs             # esbuild single-file HTML bundler
│   └── dist/dashboard.html   # Pre-built MCP App bundle
└── assets/
    └── logo.svg
```

---

## Development

To modify and rebuild the sidebar UI:

```bash
cd ui
npm install
npm run build
```

Then close and reopen the **Token 监控** tab in Antigravity to load the updated `ui/dist/dashboard.html`.

### Antigravity Plugin Gotchas (For Contributors)
- **`PreInvocation` Hook JSON**: Strictly return `{"injectSteps": [{"systemMessage": {"systemMessage": "..."}}]}` with no extra wrapper fields (such as `metadata`), or Antigravity's protojson parser will silently ignore it.
- **MCP App `sendMessage`**: The `content` payload must be an array `[{ type: "text", text: "..." }]`, not a single object.

---

## License

[MIT](./LICENSE)
