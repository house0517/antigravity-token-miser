import { build } from 'esbuild';
import fs from 'node:fs';
import path from 'node:path';

const distDir = path.resolve('dist');
fs.mkdirSync(distDir, { recursive: true });

const res = await build({
  entryPoints: ['src/app.js'],
  bundle: true,
  format: 'esm',
  minify: true,
  write: false,
});

const jsBundle = res.outputFiles[0].text;

const html = `<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Token 实时监控</title>
  <style>
    :root {
      --tm-bg: var(--color-background-primary, #ffffff);
      --tm-bg-2: var(--color-background-secondary, #f5f6f8);
      --tm-bg-3: var(--color-background-tertiary, #eceef2);
      --tm-text: var(--color-text-primary, #1a1d21);
      --tm-text-2: var(--color-text-secondary, #5f6672);
      --tm-border: var(--color-border-primary, rgba(128,128,128,0.22));
      --tm-green: #16a34a;
      --tm-yellow: #d97706;
      --tm-red: #dc2626;
      --tm-accent: #2563eb;
    }
    [data-theme="dark"] {
      --tm-bg: var(--color-background-primary, #14161a);
      --tm-bg-2: var(--color-background-secondary, #1d2026);
      --tm-bg-3: var(--color-background-tertiary, #262a33);
      --tm-text: var(--color-text-primary, #f1f3f5);
      --tm-text-2: var(--color-text-secondary, #9aa1ad);
      --tm-border: var(--color-border-primary, rgba(255,255,255,0.12));
      --tm-green: #22c55e;
      --tm-yellow: #f59e0b;
      --tm-red: #ef4444;
      --tm-accent: #60a5fa;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      padding: 12px;
      background: var(--tm-bg);
      color: var(--tm-text);
      font-family: var(--font-sans, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif);
      font-size: 13px;
      line-height: 1.45;
    }
    .header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 10px;
    }
    .header-left { display: flex; align-items: center; gap: 7px; }
    .logo-dot {
      width: 8px; height: 8px; border-radius: 50%;
      background: var(--tm-green);
      box-shadow: 0 0 0 3px rgba(34,197,94,0.2);
    }
    .title { font-weight: 600; font-size: 14px; }
    .time { font-size: 11px; color: var(--tm-text-2); }
    .icon-btn {
      background: var(--tm-bg-2);
      color: var(--tm-text);
      border: 1px solid var(--tm-border);
      border-radius: 6px;
      padding: 4px 9px;
      font-size: 12px;
      cursor: pointer;
    }
    .icon-btn:hover { background: var(--tm-bg-3); }

    .preset-bar {
      display: flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 6px;
      margin-bottom: 12px;
    }
    .preset-label { font-size: 11px; color: var(--tm-text-2); }
    .preset-btn {
      background: var(--tm-bg-2);
      color: var(--tm-text-2);
      border: 1px solid var(--tm-border);
      border-radius: 999px;
      padding: 3px 9px;
      font-size: 11px;
      cursor: pointer;
    }
    .preset-btn.active {
      background: var(--tm-accent);
      color: #fff;
      border-color: transparent;
      font-weight: 500;
    }

    .handoff-bar {
      margin-bottom: 10px;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }
    .handoff-scope-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      font-size: 11px;
      color: var(--tm-text-2);
    }
    .scope-info {
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .scope-info b {
      color: var(--tm-text);
    }
    .scope-switch-btn {
      flex-shrink: 0;
      background: rgba(37,99,235,0.14);
      color: var(--tm-accent);
      border: 1px solid rgba(37,99,235,0.3);
      border-radius: 999px;
      padding: 1px 8px;
      font-size: 10.5px;
      cursor: pointer;
    }
    .scope-switch-btn:hover { opacity: 0.85; }
    .scope-hint {
      flex-shrink: 0;
      font-size: 10.5px;
      opacity: 0.75;
    }
    .handoff-input-row {
      display: flex;
      align-items: center;
      gap: 6px;
    }
    .handoff-label {
      font-size: 11px;
      color: var(--tm-text-2);
      flex-shrink: 0;
    }
    .handoff-input {
      flex: 1;
      min-width: 0;
      background: var(--tm-bg-2);
      color: var(--tm-text);
      border: 1px solid var(--tm-border);
      border-radius: 7px;
      padding: 5px 8px;
      font-size: 12px;
      outline: none;
    }
    .handoff-input:focus {
      border-color: var(--tm-accent);
    }
    .handoff-btn {
      width: 100%;
      background: linear-gradient(135deg, #2563eb, #1d4ed8);
      color: #fff;
      border: none;
      border-radius: 9px;
      padding: 8px 12px;
      font-size: 12.5px;
      font-weight: 600;
      cursor: pointer;
      transition: opacity 0.15s ease;
    }
    .handoff-btn:hover { opacity: 0.92; }
    .handoff-btn:disabled { opacity: 0.6; cursor: wait; }
    .handoff-msg {
      margin-top: 6px;
      font-size: 11.5px;
      padding: 6px 8px;
      border-radius: 7px;
    }
    .handoff-msg.ok {
      background: rgba(34,197,94,0.14);
      color: var(--tm-green);
    }
    .handoff-msg.err {
      background: rgba(239,68,68,0.14);
      color: var(--tm-red);
    }

    .rings-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
      margin-bottom: 10px;
    }
    .ring-card {
      background: var(--tm-bg-2);
      border: 1px solid var(--tm-border);
      border-radius: 12px;
      padding: 12px 10px;
      display: flex;
      flex-direction: column;
      align-items: center;
      text-align: center;
    }
    .ring-title { font-size: 12px; font-weight: 600; margin-bottom: 6px; }
    .ring-wrap { position: relative; width: 92px; height: 92px; }
    .ring-svg { width: 92px; height: 92px; transform: rotate(-90deg); }
    .ring-track {
      fill: none;
      stroke: var(--tm-bg-3);
      stroke-width: 9;
    }
    .ring-progress {
      fill: none;
      stroke-width: 9;
      stroke-linecap: round;
      transition: stroke-dashoffset 0.35s ease, stroke 0.25s ease;
    }
    .ring-center {
      position: absolute; inset: 0;
      display: flex; align-items: center; justify-content: center;
    }
    .ring-pct { font-size: 20px; font-weight: 700; letter-spacing: -0.5px; }
    .ring-sub { font-size: 11px; color: var(--tm-text-2); margin-top: 4px; }
    .ring-badge {
      margin-top: 6px;
      font-size: 11px;
      padding: 2px 7px;
      border-radius: 999px;
      max-width: 100%;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .badge-green { background: rgba(34,197,94,0.14); color: var(--tm-green); }
    .badge-yellow { background: rgba(245,158,11,0.16); color: var(--tm-yellow); }
    .badge-red { background: rgba(239,68,68,0.16); color: var(--tm-red); }

    .alert-box {
      border-radius: 10px;
      padding: 9px 11px;
      margin-bottom: 10px;
      border: 1px solid transparent;
      font-size: 12px;
    }
    .alert-yellow {
      background: rgba(245,158,11,0.12);
      border-color: rgba(245,158,11,0.35);
    }
    .alert-red {
      background: rgba(239,68,68,0.12);
      border-color: rgba(239,68,68,0.35);
    }
    .alert-head { font-weight: 600; margin-bottom: 3px; }
    .alert-body code {
      background: var(--tm-bg-3);
      padding: 1px 4px;
      border-radius: 4px;
      font-size: 11px;
    }

    .summary-strip {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 8px;
      margin-bottom: 12px;
    }
    .stat-pill {
      background: var(--tm-bg-2);
      border: 1px solid var(--tm-border);
      border-radius: 8px;
      padding: 7px 8px;
    }
    .stat-k { font-size: 10.5px; color: var(--tm-text-2); }
    .stat-v { font-size: 13px; font-weight: 600; margin-top: 2px; }

    .section-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 12px;
      font-weight: 600;
      margin-bottom: 8px;
    }
    .section-sub { font-weight: 400; color: var(--tm-text-2); font-size: 11px; }

    .conv-list { display: flex; flex-direction: column; gap: 7px; }
    .conv-item {
      background: var(--tm-bg-2);
      border: 1px solid var(--tm-border);
      border-radius: 9px;
      padding: 8px 10px;
      cursor: pointer;
      transition: border-color 0.15s ease;
    }
    .conv-item:hover {
      border-color: rgba(96,165,250,0.45);
    }
    .conv-item.selected {
      border-color: var(--tm-accent);
      box-shadow: 0 0 0 1px rgba(96,165,250,0.28);
    }
    .tag-proj {
      background: rgba(37,99,235,0.14);
      color: var(--tm-accent);
      flex-shrink: 0;
      max-width: 96px;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .conv-top {
      display: flex;
      align-items: center;
      gap: 6px;
      margin-bottom: 5px;
    }
    .dot { width: 7px; height: 7px; border-radius: 50%; flex-shrink: 0; }
    .conv-title {
      flex: 1;
      font-weight: 500;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .conv-new { font-weight: 600; font-size: 12px; flex-shrink: 0; }
    .conv-bar-row {
      display: flex;
      align-items: center;
      gap: 8px;
      margin-bottom: 4px;
    }
    .bar-track {
      flex: 1;
      height: 6px;
      border-radius: 999px;
      background: var(--tm-bg-3);
      overflow: hidden;
    }
    .bar-fill { height: 100%; border-radius: 999px; }
    .bar-pct { font-size: 11px; font-weight: 600; min-width: 34px; text-align: right; }
    .conv-meta {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 4px;
      font-size: 11px;
      color: var(--tm-text-2);
    }
    .conv-tags { display: flex; gap: 4px; }
    .tag {
      font-size: 10px;
      padding: 1px 5px;
      border-radius: 4px;
    }
    .tag-red { background: rgba(239,68,68,0.16); color: var(--tm-red); }
    .tag-yellow { background: rgba(245,158,11,0.16); color: var(--tm-yellow); }
    .tag-muted { background: var(--tm-bg-3); color: var(--tm-text-2); }
    .empty { text-align: center; color: var(--tm-text-2); padding: 28px 12px; }
  </style>
</head>
<body>
  <div id="app"><div class="empty">正在连接 Token 监控服务...</div></div>
  <script type="module">${jsBundle}</script>
</body>
</html>
`;

fs.writeFileSync(path.join(distDir, 'dashboard.html'), html, 'utf8');
console.log('Built dist/dashboard.html:', (html.length / 1024).toFixed(1), 'KB');
