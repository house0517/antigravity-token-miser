#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Antigravity PreInvocation Hook：
1. 上下文超长与跨时段冷启动自动预警。
2. 当处于项目工作区且触发红灯（或黄灯 + 跨时段冷启动风险）时，自动注入一次性交接指令，
   让模型在本轮完成任务后顺手将最新进展与待办浓缩写入项目根目录 Tasks.md。

注意：为 100% 兼容 Antigravity protojson 解析器，仅使用经过验证的
{"injectSteps": [{"systemMessage": {"systemMessage": "..."}}]} 结构。
"""

import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
STATE_PATH = PLUGIN_ROOT / ".handoff_state.json"
DEBUG_LOG = PLUGIN_ROOT / ".hook_debug.log"
sys.path.insert(0, str(PLUGIN_ROOT))

from core.analyzer import analyze_conversation, format_tokens, load_config


def make_bar(pct: float, width: int = 12) -> str:
    """生成紧凑字符进度条。"""
    clamped = max(0.0, min(100.0, pct))
    filled = int(round((clamped / 100.0) * width))
    return "█" * filled + "░" * (width - filled)


def _append_debug(entry: str) -> None:
    try:
        lines = []
        if DEBUG_LOG.exists():
            lines = DEBUG_LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-19:]
        lines.append(f"[{datetime.now().strftime('%m-%d %H:%M:%S')}] {entry}")
        DEBUG_LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except Exception:
        pass


def _load_state() -> Dict[str, Any]:
    if not STATE_PATH.exists():
        return {}
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_state(state: Dict[str, Any]) -> None:
    try:
        if len(state) > 50:
            items = sorted(state.items(), key=lambda kv: kv[1].get("ts", 0), reverse=True)[:50]
            state = dict(items)
        STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def _should_trigger_handoff(
    cid: str,
    res: Dict[str, Any],
    cfg: Dict[str, Any],
    workspace_path: str,
) -> bool:
    """判断是否应在本轮顺手触发项目根目录 Tasks.md 自动浓缩。"""
    if not workspace_path or not cfg.get("auto_handoff_tasks_md", True):
        return False

    ctx = res["current_context"]
    level = res["level"]
    cold = res["cold_start_risk"]
    warn_limit = int(cfg.get("context_warn_tokens", 120000))
    retrigger_delta = int(cfg.get("handoff_retrigger_delta_tokens", 60000))

    eligible = (level == "red") or (cold and ctx >= warn_limit)
    if not eligible:
        return False

    state = _load_state()
    prev = state.get(cid)
    now_ts = time.time()
    if prev:
        prev_ctx = int(prev.get("ctx", 0))
        prev_ts = float(prev.get("ts", 0))
        if (ctx - prev_ctx) < retrigger_delta and (now_ts - prev_ts) < 1800:
            return False

    state[cid] = {"ctx": ctx, "ts": now_ts, "workspace": workspace_path}
    _save_state(state)
    return True


def main() -> None:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception as exc:
        _append_debug(f"parse_err={exc}")
        print("{}")
        return

    # 仅在用户刚发完新消息的首次调用检查（避免单轮多次工具调用时重复刷屏）
    invocation_num = payload.get("invocationNum", 0)
    if isinstance(invocation_num, int) and invocation_num > 1:
        print("{}")
        return

    cid = payload.get("conversationId", "") or ""
    tpath = payload.get("transcriptPath", "") or ""
    ws_paths = payload.get("workspacePaths") or []
    workspace_path = ws_paths[0] if isinstance(ws_paths, list) and ws_paths else ""

    cfg = load_config()
    res = analyze_conversation(conversation_id=cid, transcript_path=tpath, config=cfg)

    if not res.get("found") or res.get("level") == "green":
        _append_debug(f"cid={cid[:8]} inv={invocation_num} level={res.get('level')} ctx={res.get('current_context')} -> skip")
        print("{}")
        return

    ctx = res["current_context"]
    pct = res["context_pct"]
    danger = res["danger_limit"]
    gap = res["gap_minutes"]
    cold = res["cold_start_risk"]
    bar = make_bar(pct)

    trigger_handoff = _should_trigger_handoff(cid, res, cfg, workspace_path)

    if res["level"] == "red":
        badge = "🔴 **上下文红灯预警**"
        advice = "建议本轮结束后立刻输入 `/compact` 压缩，或新开干净对话继续。"
    else:
        badge = "🟡 **上下文 / 缓存预警**"
        advice = "建议阶段性完成后用 `/compact` 压缩，避免后续全量重算。"

    cold_note = ""
    if cold:
        cold_note = f" ｜ ⏱️ 距上次回复已过 **{int(gap)} 分钟**，已触发冷启动重算"

    banner = (
        f"> {badge} `{bar}` **{pct:.0f}%** "
        f"（当前上下文 `{format_tokens(ctx)}` / 红线 `{format_tokens(danger)}`）{cold_note}\n"
        f"> {advice}"
    )

    parts = [
        "[Token 守卫自动预警]",
        "你必须在本轮最终回复的最顶部（第一行）原样输出以下预警提示块，再紧接着回答用户问题：",
        banner,
    ]

    if trigger_handoff:
        tasks_file = str(Path(workspace_path) / "Tasks.md")
        parts.append(
            f"\n[自动交接任务] 本对话已触发高危预警且位于项目工作区。请在完成用户本轮请求后，顺手将本项目最新进展浓缩更新到 `{tasks_file}`：\n"
            "1. 严格控制在 80 行以内，精炼直接；\n"
            "2. 包含 5 个小节：项目目标、已完成事项（附核心文件路径）、关键环境与踩坑红线、当前进度与卡点、下一步待办清单；\n"
            "3. 若 `Tasks.md` 已存在，合并保留有效内容并精简过期条目，不改无关代码；\n"
            "4. 在回复末尾补充一句话：`📝 已自动浓缩最新进度到 Tasks.md，后续可直接新开对话并让其先读 Tasks.md 无缝接手。`"
        )

    msg = "\n".join(parts)
    _append_debug(
        f"cid={cid[:8]} inv={invocation_num} level={res['level']} ctx={ctx} gap={gap} handoff={trigger_handoff} -> inject({len(msg)} chars)"
    )

    out = {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": msg,
                }
            }
        ]
    }
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
