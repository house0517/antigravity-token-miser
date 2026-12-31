#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Token Monitor MCP App Server（纯 Python 标准库 stdio JSON-RPC 2.0 实现）。
提供：
1. open_token_monitor：挂载在侧边栏 aux_pane 与全局侧栏 global 的实时监控视图。
2. get_token_stats（app-only）：前端定时轮询获取最新本地日志统计，不消耗模型 token。
3. update_thresholds（app-only）：用户在面板中即时修改预警档位与预算阈值。
"""

import json
import sys
from pathlib import Path
from typing import Any, Dict

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN_ROOT))

from core.analyzer import DEFAULT_CONFIG_PATH, analyze_dashboard, format_tokens, load_config

APP_URI = "ui://token-monitor/dashboard.html"
HTML_PATH = PLUGIN_ROOT / "ui" / "dist" / "dashboard.html"
SERVER_INFO = {"name": "token-monitor", "version": "1.0.1"}

TOOLS = [
    {
        "name": "open_token_monitor",
        "title": "Token 监控",
        "description": "打开实时 Token 消耗百分比监控面板，查看当前对话上下文占用、冷启动风险与今日预算进度。",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "_meta": {
            "ui": {"resourceUri": APP_URI},
            "com.google.antigravity/ui": {
                "entrypoints": [
                    {"type": "aux_pane", "title": "Token 监控"},
                    {"type": "global", "title": "Token 监控"},
                ]
            },
        },
    },
    {
        "name": "get_token_stats",
        "title": "获取实时 Token 统计",
        "description": "仅供 Token 监控 UI 前端轮询调用。",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "_meta": {
            "ui": {"visibility": ["app"]},
        },
    },
    {
        "name": "update_thresholds",
        "title": "更新预警阈值配置",
        "description": "仅供 Token 监控 UI 前端修改预警档位与预算阈值。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "context_warn_tokens": {"type": "integer"},
                "context_danger_tokens": {"type": "integer"},
                "daily_budget_fresh_tokens": {"type": "integer"},
                "cold_start_gap_minutes": {"type": "integer"},
                "cold_start_min_context_tokens": {"type": "integer"},
                "auto_handoff_tasks_md": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
        "_meta": {
            "ui": {"visibility": ["app"]},
        },
    },
]

RESOURCES = [
    {
        "uri": APP_URI,
        "name": "Token 监控仪表盘",
        "description": "实时 Token 消耗百分比与预警面板",
        "mimeType": "text/html;profile=mcp-app",
        "_meta": {
            "ui": {
                "prefersBorder": False,
            }
        },
    }
]


def _send(msg: Dict[str, Any]) -> None:
    """向 stdout 写出单行 JSON-RPC 消息。"""
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _reply(req_id: Any, result: Dict[str, Any]) -> None:
    _send({"jsonrpc": "2.0", "id": req_id, "result": result})


def _error(req_id: Any, code: int, message: str) -> None:
    _send({"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}})


def _build_text_summary(data: Dict[str, Any]) -> str:
    today = data["today"]
    active = data.get("active_conversation")
    lines = [
        f"今日新增消耗：{format_tokens(today['new_tokens'])} / {format_tokens(today['budget_tokens'])} ({today['budget_pct']}%)",
        f"今日总计(含缓存)：{format_tokens(today['total_with_cache'])}，缓存命中率 {today['cache_hit_pct']}%",
    ]
    if active:
        lines.append(
            f"最近活跃对话：{active['title']} — 上下文 {format_tokens(active['current_context'])} ({active['context_pct']}%)"
        )
    return "\n".join(lines)


def _handle_tool_call(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name in ("open_token_monitor", "get_token_stats"):
        data = analyze_dashboard()
        return {
            "content": [{"type": "text", "text": _build_text_summary(data)}],
            "structuredContent": data,
            "isError": False,
        }

    if name == "update_thresholds":
        cfg = load_config()
        for key in (
            "context_warn_tokens",
            "context_danger_tokens",
            "daily_budget_fresh_tokens",
            "cold_start_gap_minutes",
            "cold_start_min_context_tokens",
        ):
            if key in args and isinstance(args[key], (int, float)) and args[key] > 0:
                cfg[key] = int(args[key])
        if "auto_handoff_tasks_md" in args and isinstance(args["auto_handoff_tasks_md"], bool):
            cfg["auto_handoff_tasks_md"] = args["auto_handoff_tasks_md"]
        DEFAULT_CONFIG_PATH.write_text(
            json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        data = analyze_dashboard(cfg)
        return {
            "content": [{"type": "text", "text": "已更新预警阈值配置。"}],
            "structuredContent": data,
            "isError": False,
        }

    return {
        "content": [{"type": "text", "text": f"未知工具: {name}"}],
        "isError": True,
    }


def _handle_request(msg: Dict[str, Any]) -> None:
    method = msg.get("method", "")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    # 通知消息无 id，无需响应
    if req_id is None:
        return

    if method == "initialize":
        proto = params.get("protocolVersion", "2024-11-05")
        _reply(
            req_id,
            {
                "protocolVersion": proto,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"subscribe": False, "listChanged": False},
                },
                "serverInfo": SERVER_INFO,
            },
        )
        return

    if method == "ping":
        _reply(req_id, {})
        return

    if method == "tools/list":
        _reply(req_id, {"tools": TOOLS})
        return

    if method == "tools/call":
        tname = params.get("name", "")
        targs = params.get("arguments") or {}
        _reply(req_id, _handle_tool_call(tname, targs))
        return

    if method == "resources/list":
        _reply(req_id, {"resources": RESOURCES})
        return

    if method == "resources/read":
        uri = params.get("uri", "")
        if uri != APP_URI:
            _error(req_id, -32602, f"Unknown resource URI: {uri}")
            return
        if not HTML_PATH.exists():
            _error(req_id, -32603, f"Dashboard HTML not found: {HTML_PATH}")
            return
        html = HTML_PATH.read_text(encoding="utf-8")
        _reply(
            req_id,
            {
                "contents": [
                    {
                        "uri": APP_URI,
                        "mimeType": "text/html;profile=mcp-app",
                        "text": html,
                        "_meta": {"ui": {"prefersBorder": False}},
                    }
                ]
            },
        )
        return

    _error(req_id, -32601, f"Method not found: {method}")


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            continue
        try:
            _handle_request(msg)
        except Exception as exc:
            req_id = msg.get("id") if isinstance(msg, dict) else None
            if req_id is not None:
                _error(req_id, -32603, str(exc))


if __name__ == "__main__":
    main()
