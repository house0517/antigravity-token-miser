# 🪙 Antigravity Token Miser (Broke Dev's Token Guard)

[中文文档：穷鬼的 Token 守卫者](./README_CN.md)

> *"Went to grab coffee for 15 minutes, came back to a 200K-token chat, sent one message, and watched my prompt cache miss burn a small fortune. So I built this."*

**Antigravity Token Miser** is a zero-dependency, local-first **Google Antigravity** plugin that actually stops you from burning tokens — closing the full loop from **real-time context monitoring → cold-start cache-miss alerts → automated `Tasks.md` distillation → one-click clean session handoff**.

---

## Why Does Google Antigravity Burn So Many Tokens?

Most token dashboards only show you how much you *already* spent. In long AI coding sessions, quota silently evaporates for two reasons:

1. **Context Window Bloat**: Once a conversation passes 150K–200K+ tokens, every tiny follow-up question drags the entire history along.
2. **Cold-Start Prompt Cache Misses**: Step away for 15+ minutes and resume a huge thread — the prompt cache has expired, triggering an expensive full-context recomputation on a single turn.

**Antigravity Token Miser** catches both *before* you bleed quota, automatically distills your project state into a tiny `<workspace>/Tasks.md` (≤ 80 lines), and gives you a one-click button to jump into a fresh, cheap conversation.

---

## Key Features

- **Live Sidebar Dashboard (Zero Model Token Cost)**: MCP App mounted in both `aux_pane` and `global` sidebars. Polls local `transcript.jsonl` & read-only `conversation_summaries.db` to display context window %, cache hit rate, and daily fresh-token budget.
- **Yellow / Red Context & Cold-Start Guard (`PreInvocation` Hook)**: Runs once per user turn (no spam). Injects an unmissable progress-bar alert at the top of replies when context exceeds thresholds **or** when resuming a long thread (`>= 80K`) after `15+` minutes idle.
- **Automated `Tasks.md` Handoff**: On red alert (or yellow + cold-start risk) inside a project workspace, automatically tells the agent to summarize goals, completed work, pitfalls, and next steps into `<workspace>/Tasks.md` (with cooldown so it never nags twice).
- **One-Click Clean Handoff Session**: Launch a brand-new conversation directly from the sidebar that reads `Tasks.md` and picks up seamlessly.
- **Zero Python Dependencies**: Pure Python 3.9+ standard library for both the MCP server and Hook. Pre-built `ui/dist/dashboard.html` included — **no Node.js needed** to install.

---

## Quick Install (macOS / Linux)

```bash
git clone https://github.com/house0517/antigravity-token-miser.git
cd antigravity-token-miser
./install.sh
```

What `install.sh` does:
- Auto-detects an absolute `python3` binary path on your machine (so Electron GUI subprocesses never fail on `PATH`).
- Installs the plugin into `~/.gemini/config/plugins/token-monitor/`.
- Preserves your existing `config.json` when upgrading.

Restart Google Antigravity (or enable **Token 实时监控** in the Plugins Manager) and open the **Token 监控** sidebar tab.

---

## Configuration (`config.json`)

Tune thresholds live from the sidebar UI or edit `~/.gemini/config/plugins/token-monitor/config.json`:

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
antigravity-token-miser/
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

## Development & Antigravity Plugin Gotchas

To rebuild the sidebar UI after editing `ui/src/app.js`:

```bash
cd ui
npm install
npm run build
```

Then close and reopen the **Token 监控** tab in Antigravity to load the new `ui/dist/dashboard.html`.

**Notes for Antigravity plugin developers:**
- **`PreInvocation` Hook JSON**: Strictly return `{"injectSteps": [{"systemMessage": {"systemMessage": "..."}}]}` without extra wrapper fields (like `metadata`), or Antigravity's protojson parser will silently drop it.
- **MCP App `sendMessage`**: The `content` field must be an array `[{ type: "text", text: "..." }]`, not a single object.

---

## License

[MIT](./LICENSE)
