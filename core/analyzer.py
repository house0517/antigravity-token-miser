#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Antigravity Token 监控与预警核心分析模块。
负责读取本地 transcript.jsonl 与 conversation_summaries.db，计算上下文占用、
缓存命中率、跨时段冷启动风险及今日/昨日消耗排行。
"""

import glob
import json
import os
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote, urlparse

ANTIGRAVITY_DIR = Path.home() / ".gemini" / "antigravity"
BRAIN_DIR = ANTIGRAVITY_DIR / "brain"
SUMMARY_DB = ANTIGRAVITY_DIR / "conversation_summaries.db"
PLUGIN_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PLUGIN_ROOT / "config.json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "context_warn_tokens": 120000,
    "context_danger_tokens": 200000,
    "daily_budget_fresh_tokens": 3000000,
    "cold_start_gap_minutes": 15,
    "cold_start_min_context_tokens": 80000,
    "auto_handoff_tasks_md": True,
    "handoff_retrigger_delta_tokens": 60000,
}


def load_config(config_path: Optional[Path] = None) -> Dict[str, Any]:
    """加载插件阈值配置，缺失字段自动回退默认值。"""
    cfg = dict(DEFAULT_CONFIG)
    path = config_path or DEFAULT_CONFIG_PATH
    if path.exists():
        try:
            with path.open("r", encoding="utf-8") as f:
                user_cfg = json.load(f)
            if isinstance(user_cfg, dict):
                cfg.update(user_cfg)
        except Exception:
            pass
    return cfg


def format_tokens(n: int) -> str:
    """将 token 数量格式化为易读字符串（如 142.5K / 3.12M）。"""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def _parse_iso_utc(ts_str: str) -> Optional[datetime]:
    """将 ISO8601 时间字符串解析为带时区的 datetime。"""
    if not ts_str:
        return None
    try:
        return datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
    except Exception:
        return None


def _parse_workspace_info(workspace_uris_raw: str) -> Tuple[str, str]:
    """从 workspace_uris JSON 字段提取首个本地工作区路径与可读项目名。"""
    if not workspace_uris_raw:
        return "", ""
    try:
        uris = json.loads(workspace_uris_raw)
        if not isinstance(uris, list) or not uris:
            return "", ""
        first = str(uris[0]).strip()
        if not first:
            return "", ""
        if first.startswith("file://"):
            ws_path = unquote(urlparse(first).path)
        else:
            ws_path = unquote(first)
        ws_path = ws_path.rstrip("/")
        proj_name = Path(ws_path).name if ws_path else ""
        return ws_path, proj_name
    except Exception:
        return "", ""


def _load_summary_meta() -> Dict[str, Dict[str, Any]]:
    """只读方式加载 conversation_summaries.db 中的标题、项目与父子关系。"""
    meta: Dict[str, Dict[str, Any]] = {}
    if not SUMMARY_DB.exists():
        return meta
    try:
        conn = sqlite3.connect(f"file:{SUMMARY_DB}?mode=ro", uri=True, timeout=2.0)
        cur = conn.cursor()
        cur.execute(
            """
            SELECT conversation_id, title, preview, parent_conversation_id, agent_name, nesting_depth,
                   workspace_uris, project_id
            FROM conversation_summaries
            """
        )
        for cid, title, preview, parent, agent, depth, ws_raw, proj_id in cur.fetchall():
            ws_path, proj_name = _parse_workspace_info(ws_raw or "")
            meta[cid] = {
                "title": (title or preview or "(无标题)").strip(),
                "parent": parent or "",
                "agent": agent or "",
                "depth": depth or 0,
                "workspace_path": ws_path,
                "project_name": proj_name,
                "project_id": (proj_id or ws_path or "").strip(),
            }
        try:
            cur.execute("SELECT conversation_id, parent_id FROM conversation_parents")
            for cid, pid in cur.fetchall():
                if cid in meta and not meta[cid]["parent"]:
                    meta[cid]["parent"] = pid
        except Exception:
            pass
        conn.close()
    except Exception:
        pass
    return meta


def _find_transcript_path(conversation_id: str, transcript_path: str = "") -> Optional[Path]:
    """定位对话的 transcript.jsonl 路径。"""
    if transcript_path:
        p = Path(transcript_path)
        if p.exists():
            return p
    if conversation_id:
        candidate = BRAIN_DIR / conversation_id / ".system_generated" / "logs" / "transcript.jsonl"
        if candidate.exists():
            return candidate
    return None


def analyze_conversation(
    conversation_id: str = "",
    transcript_path: str = "",
    config: Optional[Dict[str, Any]] = None,
    now_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    """
    分析单个对话的当前上下文体积、冷启动风险与预警等级。
    用于 PreInvocation Hook 毫秒级判断。
    """
    cfg = config or load_config()
    now = now_utc or datetime.now(timezone.utc)
    tpath = _find_transcript_path(conversation_id, transcript_path)

    warn_limit = int(cfg["context_warn_tokens"])
    danger_limit = int(cfg["context_danger_tokens"])
    cold_gap = float(cfg["cold_start_gap_minutes"])
    cold_min_ctx = int(cfg["cold_start_min_context_tokens"])

    if not tpath or not tpath.exists():
        return {
            "found": False,
            "conversation_id": conversation_id,
            "current_context": 0,
            "context_pct": 0.0,
            "level": "green",
            "cold_start_risk": False,
            "gap_minutes": 0.0,
            "calls": 0,
            "total_fresh": 0,
            "total_cache": 0,
            "total_output": 0,
        }

    last_ctx = 0
    last_model_dt: Optional[datetime] = None
    calls = 0
    total_fresh = 0
    total_cache = 0
    total_output = 0

    try:
        with tpath.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if '"input_tokens"' not in line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                inp = obj.get("input_tokens")
                if inp is None:
                    continue
                cr = obj.get("cache_read_tokens", 0) or 0
                out = obj.get("output_tokens", 0) or 0
                calls += 1
                total_fresh += int(inp)
                total_cache += int(cr)
                total_output += int(out)
                last_ctx = int(inp) + int(cr)
                dt = _parse_iso_utc(obj.get("created_at", ""))
                if dt is not None:
                    last_model_dt = dt
    except Exception:
        pass

    gap_minutes = 0.0
    if last_model_dt is not None:
        gap_minutes = max(0.0, (now - last_model_dt).total_seconds() / 60.0)

    context_pct = round((last_ctx / danger_limit) * 100.0, 1) if danger_limit > 0 else 0.0
    cold_start_risk = (gap_minutes >= cold_gap) and (last_ctx >= cold_min_ctx)

    level = "green"
    if last_ctx >= danger_limit:
        level = "red"
    elif last_ctx >= warn_limit or cold_start_risk:
        level = "yellow"

    return {
        "found": True,
        "conversation_id": conversation_id,
        "current_context": last_ctx,
        "context_pct": context_pct,
        "warn_limit": warn_limit,
        "danger_limit": danger_limit,
        "level": level,
        "cold_start_risk": cold_start_risk,
        "gap_minutes": round(gap_minutes, 1),
        "calls": calls,
        "total_fresh": total_fresh,
        "total_cache": total_cache,
        "total_output": total_output,
        "last_model_time": last_model_dt.astimezone().isoformat() if last_model_dt else None,
    }


def analyze_dashboard(config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    汇总今日与昨日的所有对话 Token 消耗（含子代理归并）、预算进度与当前活跃对话状态。
    供 MCP App 仪表盘实时轮询展示。
    """
    cfg = config or load_config()
    now_local = datetime.now().astimezone()
    today_start = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday_start = today_start - timedelta(days=1)

    warn_limit = int(cfg["context_warn_tokens"])
    danger_limit = int(cfg["context_danger_tokens"])
    daily_budget = int(cfg["daily_budget_fresh_tokens"])
    cold_gap = float(cfg["cold_start_gap_minutes"])
    cold_min_ctx = int(cfg["cold_start_min_context_tokens"])

    meta = _load_summary_meta()

    def get_root(cid: str) -> str:
        seen = set()
        cur_id = cid
        while cur_id in meta and meta[cur_id]["parent"] and cur_id not in seen:
            seen.add(cur_id)
            cur_id = meta[cur_id]["parent"]
        return cur_id

    conv_stats: Dict[str, Dict[str, Any]] = {}
    mtime_cutoff = yesterday_start.timestamp() - 3600

    pattern = str(BRAIN_DIR / "*" / ".system_generated" / "logs" / "transcript.jsonl")
    for tpath_str in glob.glob(pattern):
        try:
            if os.path.getmtime(tpath_str) < mtime_cutoff:
                continue
        except OSError:
            continue

        cid = Path(tpath_str).parents[2].name
        st = {
            "cid": cid,
            "today_fresh": 0,
            "today_cache": 0,
            "today_output": 0,
            "today_calls": 0,
            "yest_fresh": 0,
            "yest_cache": 0,
            "yest_output": 0,
            "yest_calls": 0,
            "last_ctx": 0,
            "max_ctx": 0,
            "last_dt": None,
            "cold_spikes": 0,
        }

        try:
            with open(tpath_str, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    if '"input_tokens"' not in line:
                        continue
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    inp = obj.get("input_tokens")
                    if inp is None:
                        continue
                    dt = _parse_iso_utc(obj.get("created_at", ""))
                    if dt is None:
                        continue
                    dt_local = dt.astimezone(now_local.tzinfo)

                    cr = int(obj.get("cache_read_tokens", 0) or 0)
                    out = int(obj.get("output_tokens", 0) or 0)
                    inp_i = int(inp)
                    ctx = inp_i + cr

                    st["last_ctx"] = ctx
                    if dt_local >= yesterday_start:
                        if ctx > st["max_ctx"]:
                            st["max_ctx"] = ctx
                        if st["last_dt"] is None or dt_local > st["last_dt"]:
                            st["last_dt"] = dt_local
                        if inp_i >= 50000:
                            st["cold_spikes"] += 1
                        if dt_local >= today_start:
                            st["today_fresh"] += inp_i
                            st["today_cache"] += cr
                            st["today_output"] += out
                            st["today_calls"] += 1
                        else:
                            st["yest_fresh"] += inp_i
                            st["yest_cache"] += cr
                            st["yest_output"] += out
                            st["yest_calls"] += 1
        except Exception:
            continue

        if st["today_calls"] > 0 or st["yest_calls"] > 0:
            conv_stats[cid] = st

    groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for cid, st in conv_stats.items():
        groups[get_root(cid)].append(st)

    conversations: List[Dict[str, Any]] = []
    today_fresh_sum = today_cache_sum = today_out_sum = today_calls_sum = 0
    yest_fresh_sum = yest_cache_sum = yest_out_sum = yest_calls_sum = 0

    for root, items in groups.items():
        t_fresh = sum(x["today_fresh"] for x in items)
        t_cache = sum(x["today_cache"] for x in items)
        t_out = sum(x["today_output"] for x in items)
        t_calls = sum(x["today_calls"] for x in items)

        y_fresh = sum(x["yest_fresh"] for x in items)
        y_cache = sum(x["yest_cache"] for x in items)
        y_out = sum(x["yest_output"] for x in items)
        y_calls = sum(x["yest_calls"] for x in items)

        today_fresh_sum += t_fresh
        today_cache_sum += t_cache
        today_out_sum += t_out
        today_calls_sum += t_calls

        yest_fresh_sum += y_fresh
        yest_cache_sum += y_cache
        yest_out_sum += y_out
        yest_calls_sum += y_calls

        # 主对话的当前上下文（不累加子代理的窗口）
        root_item = next((x for x in items if x["cid"] == root), items[0])
        current_ctx = root_item["last_ctx"]
        max_ctx = max(x["max_ctx"] for x in items)
        last_dt = max((x["last_dt"] for x in items if x["last_dt"] is not None), default=None)
        cold_spikes = sum(x["cold_spikes"] for x in items)

        gap_min = round(max(0.0, (now_local - last_dt).total_seconds() / 60.0), 1) if last_dt else 0.0
        ctx_pct = round((current_ctx / danger_limit) * 100.0, 1) if danger_limit > 0 else 0.0
        cold_risk = (gap_min >= cold_gap) and (current_ctx >= cold_min_ctx)

        level = "green"
        if current_ctx >= danger_limit:
            level = "red"
        elif current_ctx >= warn_limit or cold_risk:
            level = "yellow"

        tot_inp_2d = t_fresh + t_cache + y_fresh + y_cache
        cache_hit_pct = round(((t_cache + y_cache) / tot_inp_2d) * 100.0, 1) if tot_inp_2d > 0 else 0.0

        root_meta = meta.get(root, {})
        title = root_meta.get("title") or root[:8]
        conversations.append(
            {
                "id": root,
                "title": title,
                "project_id": root_meta.get("project_id", ""),
                "project_name": root_meta.get("project_name", ""),
                "workspace_path": root_meta.get("workspace_path", ""),
                "today_new": t_fresh + t_out,
                "today_total": t_fresh + t_cache + t_out,
                "today_calls": t_calls,
                "yest_new": y_fresh + y_out,
                "yest_total": y_fresh + y_cache + y_out,
                "two_day_new": t_fresh + t_out + y_fresh + y_out,
                "two_day_total": t_fresh + t_cache + t_out + y_fresh + y_cache + y_out,
                "current_context": current_ctx,
                "max_context": max_ctx,
                "context_pct": ctx_pct,
                "cache_hit_pct": cache_hit_pct,
                "gap_minutes": gap_min,
                "cold_start_risk": cold_risk,
                "cold_spikes": cold_spikes,
                "subagent_count": max(0, len(items) - 1),
                "level": level,
                "last_active_ts": last_dt.timestamp() if last_dt else 0,
                "last_active_str": last_dt.strftime("%m-%d %H:%M") if last_dt else "",
            }
        )

    # 最近活跃对话（按最后活跃时间排序）
    active_conv = max(conversations, key=lambda c: c["last_active_ts"]) if conversations else None

    # Top 排行按两日新增消耗排序
    conversations.sort(key=lambda c: c["two_day_new"], reverse=True)

    today_new_total = today_fresh_sum + today_out_sum
    today_budget_pct = round((today_new_total / daily_budget) * 100.0, 1) if daily_budget > 0 else 0.0
    today_budget_level = "green"
    if today_budget_pct >= 100.0:
        today_budget_level = "red"
    elif today_budget_pct >= 65.0:
        today_budget_level = "yellow"

    today_all_in = today_fresh_sum + today_cache_sum
    today_cache_rate = round((today_cache_sum / today_all_in) * 100.0, 1) if today_all_in > 0 else 0.0

    return {
        "updated_at": now_local.strftime("%H:%M:%S"),
        "config": cfg,
        "today": {
            "new_tokens": today_new_total,
            "fresh_input": today_fresh_sum,
            "cache_read": today_cache_sum,
            "output": today_out_sum,
            "total_with_cache": today_fresh_sum + today_cache_sum + today_out_sum,
            "calls": today_calls_sum,
            "budget_tokens": daily_budget,
            "budget_pct": today_budget_pct,
            "budget_level": today_budget_level,
            "cache_hit_pct": today_cache_rate,
        },
        "yesterday": {
            "new_tokens": yest_fresh_sum + yest_out_sum,
            "total_with_cache": yest_fresh_sum + yest_cache_sum + yest_out_sum,
            "calls": yest_calls_sum,
        },
        "active_conversation": active_conv,
        "conversations": conversations[:20],
    }
