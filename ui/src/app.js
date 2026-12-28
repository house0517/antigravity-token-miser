import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from '@modelcontextprotocol/ext-apps';

const PRESETS = {
  strict: {
    label: '严格',
    context_warn_tokens: 80000,
    context_danger_tokens: 150000,
    daily_budget_fresh_tokens: 2000000,
  },
  balanced: {
    label: '平衡',
    context_warn_tokens: 120000,
    context_danger_tokens: 200000,
    daily_budget_fresh_tokens: 3000000,
  },
  relaxed: {
    label: '宽松',
    context_warn_tokens: 180000,
    context_danger_tokens: 300000,
    daily_budget_fresh_tokens: 5000000,
  },
};

function fmt(n) {
  if (n == null || isNaN(n)) return '0';
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return String(n);
}

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function levelColor(level) {
  if (level === 'red') return 'var(--tm-red, #ef4444)';
  if (level === 'yellow') return 'var(--tm-yellow, #f59e0b)';
  return 'var(--tm-green, #22c55e)';
}

function renderRing({ pct, level, title, sub, badge, badgeLevel }) {
  const clamped = Math.max(0, Math.min(100, Number(pct) || 0));
  const r = 40;
  const circ = 2 * Math.PI * r;
  const offset = circ * (1 - clamped / 100);
  const color = levelColor(level);
  const displayPct = Math.round(Number(pct) || 0);

  return `
    <div class="ring-card">
      <div class="ring-title">${escapeHtml(title)}</div>
      <div class="ring-wrap">
        <svg viewBox="0 0 100 100" class="ring-svg" aria-label="${escapeHtml(title)} ${displayPct}%">
          <circle cx="50" cy="50" r="${r}" class="ring-track"></circle>
          <circle cx="50" cy="50" r="${r}" class="ring-progress"
            style="stroke:${color};stroke-dasharray:${circ.toFixed(2)};stroke-dashoffset:${offset.toFixed(2)}"></circle>
        </svg>
        <div class="ring-center">
          <div class="ring-pct" style="color:${color}">${displayPct}%</div>
        </div>
      </div>
      <div class="ring-sub">${escapeHtml(sub)}</div>
      ${badge ? `<div class="ring-badge badge-${badgeLevel || level}">${escapeHtml(badge)}</div>` : ''}
    </div>
  `;
}

function detectPreset(cfg) {
  if (!cfg) return 'balanced';
  for (const [k, v] of Object.entries(PRESETS)) {
    if (
      cfg.context_danger_tokens === v.context_danger_tokens &&
      cfg.daily_budget_fresh_tokens === v.daily_budget_fresh_tokens
    ) {
      return k;
    }
  }
  return '';
}

const rootEl = document.getElementById('app');
let latestData = null;
let isRefreshing = false;
let autoRefreshTimer = null;
let canSendMessage = false;
let handoffStatus = ''; // '', 'creating', 'done', 'error:...'

function render(data) {
  latestData = data;
  if (!data || !data.today) {
    rootEl.innerHTML = `<div class="empty">正在加载本地 Token 日志...</div>`;
    return;
  }

  const { today, yesterday, active_conversation: active, conversations = [], config, updated_at } = data;
  const currentPreset = detectPreset(config);

  const activePct = active ? active.context_pct : 0;
  const activeLevel = active ? active.level : 'green';
  const activeSub = active
    ? `${fmt(active.current_context)} / ${fmt(config.context_danger_tokens)}`
    : '暂无活跃对话';
  let activeBadge = '🟢 缓存热';
  let activeBadgeLevel = 'green';
  if (active) {
    if (active.cold_start_risk) {
      activeBadge = `⚠️ 间隔 ${Math.round(active.gap_minutes)}m 冷启动风险`;
      activeBadgeLevel = 'yellow';
    } else if (active.level === 'red') {
      activeBadge = '🔴 建议立刻 /compact';
      activeBadgeLevel = 'red';
    } else if (active.level === 'yellow') {
      activeBadge = '🟡 接近预警线';
      activeBadgeLevel = 'yellow';
    }
  }

  const budgetSub = `${fmt(today.new_tokens)} / ${fmt(today.budget_tokens)}`;
  const budgetBadge = `缓存命中 ${today.cache_hit_pct}% · ${today.calls} 次调用`;

  let alertHtml = '';
  if (active && (active.level !== 'green' || active.cold_start_risk)) {
    const isRed = active.level === 'red';
    alertHtml = `
      <div class="alert-box alert-${isRed ? 'red' : 'yellow'}">
        <div class="alert-head">
          ${isRed ? '🔴 当前对话上下文超红线' : '🟡 上下文 / 跨时段续聊预警'}
        </div>
        <div class="alert-body">
          最近活跃对话「<b>${escapeHtml(active.title)}</b>」上下文已达 <b>${fmt(active.current_context)}</b>（${active.context_pct}%）。
          ${active.cold_start_risk ? `距上次回复已过 <b>${Math.round(active.gap_minutes)} 分钟</b>，直接发消息将触发全量重算。` : ''}
          建议先输入 <code>/compact</code> 压缩，或另开干净对话继续。
        </div>
      </div>
    `;
  }

  const rowsHtml = conversations.length
    ? conversations
        .map((c) => {
          const barPct = Math.max(2, Math.min(100, c.context_pct));
          const col = levelColor(c.level);
          const tags = [];
          if (c.cold_start_risk) tags.push(`<span class="tag tag-yellow">冷启动风险</span>`);
          else if (c.level === 'red') tags.push(`<span class="tag tag-red">需 /compact</span>`);
          if (c.cold_spikes > 0) tags.push(`<span class="tag tag-muted">重算×${c.cold_spikes}</span>`);
          if (c.subagent_count > 0) tags.push(`<span class="tag tag-muted">+${c.subagent_count}子代理</span>`);

          return `
            <div class="conv-item">
              <div class="conv-top">
                <span class="dot" style="background:${col}"></span>
                <span class="conv-title" title="${escapeHtml(c.title)}">${escapeHtml(c.title)}</span>
                <span class="conv-new">${fmt(c.two_day_new)}</span>
              </div>
              <div class="conv-bar-row">
                <div class="bar-track">
                  <div class="bar-fill" style="width:${barPct}%;background:${col}"></div>
                </div>
                <span class="bar-pct" style="color:${col}">${Math.round(c.context_pct)}%</span>
              </div>
              <div class="conv-meta">
                <span>上下文 ${fmt(c.current_context)} · 含缓存 ${fmt(c.two_day_total)} · 命中 ${c.cache_hit_pct}%</span>
                <span class="conv-tags">${tags.join('')}</span>
              </div>
            </div>
          `;
        })
        .join('')
    : `<div class="empty">近两日暂无对话记录</div>`;

  const handoffActionHtml = canSendMessage
    ? `
      <div class="handoff-bar">
        <button id="btn-new-handoff" class="handoff-btn" ${handoffStatus === 'creating' ? 'disabled' : ''}>
          ${handoffStatus === 'creating' ? '正在创建新会话...' : '🚀 一键新开交接会话（自动读 Tasks.md）'}
        </button>
        ${
          handoffStatus === 'done'
            ? '<div class="handoff-msg ok">✅ 已在当前项目下新建会话并发送交接指令，请点击左侧项目列表中的新会话继续。</div>'
            : handoffStatus.startsWith('error:')
            ? `<div class="handoff-msg err">⚠️ 创建失败：${escapeHtml(handoffStatus.slice(6))}</div>`
            : ''
        }
      </div>
    `
    : '';

  rootEl.innerHTML = `
    <div class="header">
      <div class="header-left">
        <span class="logo-dot"></span>
        <span class="title">Token 实时监控</span>
        <span class="time">${escapeHtml(updated_at || '')}</span>
      </div>
      <div class="header-actions">
        <button id="btn-refresh" class="icon-btn" title="立即刷新">${isRefreshing ? '刷新中...' : '↻ 刷新'}</button>
      </div>
    </div>

    <div class="preset-bar">
      <span class="preset-label">预警档位：</span>
      ${Object.entries(PRESETS)
        .map(
          ([key, p]) => `
        <button class="preset-btn ${currentPreset === key ? 'active' : ''}" data-preset="${key}">
          ${p.label} (${fmt(p.context_danger_tokens)})
        </button>`
        )
        .join('')}
      <button id="btn-handoff" class="preset-btn ${config.auto_handoff_tasks_md !== false ? 'active' : ''}" title="达到红灯或高危冷启动时，自动让助手浓缩进展写入项目根目录 Tasks.md">
        📝 自动写 Tasks.md：${config.auto_handoff_tasks_md !== false ? '开' : '关'}
      </button>
    </div>

    ${handoffActionHtml}

    <div class="rings-grid">
      ${renderRing({
        pct: activePct,
        level: activeLevel,
        title: '当前对话上下文',
        sub: activeSub,
        badge: activeBadge,
        badgeLevel: activeBadgeLevel,
      })}
      ${renderRing({
        pct: today.budget_pct,
        level: today.budget_level,
        title: '今日新增预算',
        sub: budgetSub,
        badge: budgetBadge,
        badgeLevel: today.budget_level,
      })}
    </div>

    ${alertHtml}

    <div class="summary-strip">
      <div class="stat-pill">
        <div class="stat-k">今日含缓存总量</div>
        <div class="stat-v">${fmt(today.total_with_cache)}</div>
      </div>
      <div class="stat-pill">
        <div class="stat-k">昨日新增消耗</div>
        <div class="stat-v">${fmt(yesterday?.new_tokens || 0)}</div>
      </div>
      <div class="stat-pill">
        <div class="stat-k">今日输出</div>
        <div class="stat-v">${fmt(today.output)}</div>
      </div>
    </div>

    <div class="section-head">
      <span>近 2 日 Top 对话（按新增消耗排序）</span>
      <span class="section-sub">共 ${conversations.length} 个</span>
    </div>
    <div class="conv-list">${rowsHtml}</div>
  `;

  document.getElementById('btn-refresh')?.addEventListener('click', () => refreshStats());
  document.getElementById('btn-new-handoff')?.addEventListener('click', () => startHandoffConversation());
  document.getElementById('btn-handoff')?.addEventListener('click', () => {
    const cur = latestData?.config?.auto_handoff_tasks_md !== false;
    toggleAutoHandoff(!cur);
  });
  document.querySelectorAll('.preset-btn[data-preset]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const key = btn.getAttribute('data-preset');
      if (key && PRESETS[key]) applyPreset(PRESETS[key]);
    });
  });
}

const app = new App({ name: 'Token Monitor', version: '1.0.0' }, {});

app.ontoolresult = (result) => {
  if (result?.structuredContent) {
    render(result.structuredContent);
  }
};

app.onhostcontextchanged = (ctx) => {
  if (ctx?.theme) applyDocumentTheme(ctx.theme);
  if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
};

async function refreshStats() {
  if (isRefreshing) return;
  isRefreshing = true;
  const btn = document.getElementById('btn-refresh');
  if (btn) btn.textContent = '刷新中...';
  try {
    const res = await app.callServerTool({ name: 'get_token_stats', arguments: {} });
    isRefreshing = false;
    if (res?.structuredContent) {
      render(res.structuredContent);
    }
  } catch (err) {
    isRefreshing = false;
    console.error('refreshStats error:', err);
    if (btn) btn.textContent = '↻ 刷新';
  }
}

async function toggleAutoHandoff(enabled) {
  try {
    const res = await app.callServerTool({
      name: 'update_thresholds',
      arguments: { auto_handoff_tasks_md: enabled },
    });
    if (res?.structuredContent) {
      render(res.structuredContent);
    }
  } catch (err) {
    console.error('toggleAutoHandoff error:', err);
  }
}

async function applyPreset(preset) {
  try {
    const res = await app.callServerTool({
      name: 'update_thresholds',
      arguments: {
        context_warn_tokens: preset.context_warn_tokens,
        context_danger_tokens: preset.context_danger_tokens,
        daily_budget_fresh_tokens: preset.daily_budget_fresh_tokens,
      },
    });
    if (res?.structuredContent) {
      render(res.structuredContent);
    }
  } catch (err) {
    console.error('applyPreset error:', err);
  }
}

async function startHandoffConversation() {
  if (!canSendMessage || handoffStatus === 'creating') return;
  handoffStatus = 'creating';
  if (latestData) render(latestData);
  try {
    await app.sendMessage({
      role: 'user',
      content: [
        {
          type: 'text',
          text: '请先读取项目根目录的 Tasks.md（如存在，并顺带确认 AGENTS.md）了解当前项目目标、已完成事项、关键文件与下一步待办。读完后用 5 行以内简述当前状态，然后等待我的下一步指令。',
        },
      ],
      _meta: {
        'com.google.antigravity/message': { target: 'new' },
      },
    });
    handoffStatus = 'done';
  } catch (err) {
    handoffStatus = `error:${err?.message || String(err)}`;
  }
  if (latestData) render(latestData);
}

async function boot() {
  await app.connect();
  const caps = app.getHostCapabilities();
  canSendMessage = Boolean(caps?.message);
  const ctx = app.getHostContext();
  if (ctx?.theme) applyDocumentTheme(ctx.theme);
  if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);

  // 如果打开时尚未收到 ontoolresult，主动拉一次
  setTimeout(() => {
    if (!latestData) refreshStats();
  }, 300);

  // 每 5 秒静默刷新本地日志（不消耗模型 token）
  if (autoRefreshTimer) clearInterval(autoRefreshTimer);
  autoRefreshTimer = setInterval(() => {
    refreshStats();
  }, 5000);
}

boot().catch((err) => {
  rootEl.innerHTML = `<div class="empty">初始化失败：${escapeHtml(err?.message || String(err))}</div>`;
});
