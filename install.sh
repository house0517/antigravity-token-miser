#!/usr/bin/env bash
set -euo pipefail

# Antigravity Token Guard 一键安装脚本 (macOS / Linux)
# 自动检测本机 python3 绝对路径，安装插件到 ~/.gemini/config/plugins/token-monitor/

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_DIR="${ANTIGRAVITY_PLUGIN_DIR:-$HOME/.gemini/config/plugins/token-monitor}"

# 优先探测 Homebrew / 系统常见路径，确保 GUI 应用子进程也能稳定找到 python3
PYTHON_BIN="${PYTHON_BIN:-}"
if [ -z "$PYTHON_BIN" ]; then
  for candidate in /opt/homebrew/bin/python3 /usr/local/bin/python3 "$(command -v python3 2>/dev/null || true)" /usr/bin/python3; do
    if [ -n "$candidate" ] && [ -x "$candidate" ]; then
      PYTHON_BIN="$candidate"
      break
    fi
  done
fi

if [ -z "$PYTHON_BIN" ]; then
  echo "❌ 未找到 python3，请先安装 Python 3.9+ 后重试。" >&2
  exit 1
fi

echo "🐍 使用 Python: $PYTHON_BIN ($("$PYTHON_BIN" --version))"
echo "📦 安装目标目录: $TARGET_DIR"

mkdir -p "$TARGET_DIR/core" "$TARGET_DIR/hooks" "$TARGET_DIR/server" "$TARGET_DIR/assets" "$TARGET_DIR/ui/src" "$TARGET_DIR/ui/dist"

cp "$SCRIPT_DIR/plugin.json" "$TARGET_DIR/"
cp "$SCRIPT_DIR/core/analyzer.py" "$TARGET_DIR/core/"
cp "$SCRIPT_DIR/hooks/pre_invocation.py" "$TARGET_DIR/hooks/"
cp "$SCRIPT_DIR/server/mcp_server.py" "$TARGET_DIR/server/"
cp "$SCRIPT_DIR/assets/logo.svg" "$TARGET_DIR/assets/"
cp "$SCRIPT_DIR/ui/package.json" "$SCRIPT_DIR/ui/package-lock.json" "$SCRIPT_DIR/ui/build.mjs" "$TARGET_DIR/ui/"
cp "$SCRIPT_DIR/ui/src/app.js" "$TARGET_DIR/ui/src/"
cp "$SCRIPT_DIR/ui/dist/dashboard.html" "$TARGET_DIR/ui/dist/"

# 仅在首次安装时写入默认 config.json，升级时不覆盖用户的自定义阈值
if [ ! -f "$TARGET_DIR/config.json" ]; then
  cp "$SCRIPT_DIR/config.json" "$TARGET_DIR/config.json"
  echo "⚙️  已写入默认阈值配置: $TARGET_DIR/config.json"
else
  echo "⚙️  检测到已有配置，已保留: $TARGET_DIR/config.json"
fi

# 写入绑定本机 Python 绝对路径的 hooks.json 与 mcp_config.json
"$PYTHON_BIN" - "$PYTHON_BIN" "$TARGET_DIR" <<'PY'
import json, sys
from pathlib import Path

py_bin = sys.argv[1]
target = Path(sys.argv[2])

hooks_cfg = {
    "token-context-guard": {
        "PreInvocation": [
            {
                "type": "command",
                "command": f"{py_bin} ./hooks/pre_invocation.py",
                "timeout": 5,
            }
        ]
    }
}
mcp_cfg = {
    "mcpServers": {
        "monitor": {
            "command": py_bin,
            "args": ["${PLUGIN_ROOT}/server/mcp_server.py"],
        }
    }
}

(target / "hooks.json").write_text(json.dumps(hooks_cfg, indent=2) + "\n", encoding="utf-8")
(target / "mcp_config.json").write_text(json.dumps(mcp_cfg, indent=2) + "\n", encoding="utf-8")
PY

chmod +x "$TARGET_DIR/hooks/pre_invocation.py" "$TARGET_DIR/server/mcp_server.py"

echo "✅ 安装完成！请重启或在 Google Antigravity 插件管理中启用「Token 实时监控」。"
