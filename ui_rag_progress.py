'''回答等待时的执行流程面板。HTML/CSS/JS 由 Streamlit st.html 注入。'''
import html
import json


def build_rag_progress_html(state: dict) -> str:
    """根据 rag.ask_tracked 上报的状态生成进度面板 HTML。"""
    macro = int(state.get("macro_step", 1))
    progress_pct = int(state.get("progress_pct", 5))
    done = bool(state.get("done"))
    started_ms = int(state.get("started_ms", 0))
    logs = state.get("logs") or []

    steps = state.get(
        "steps",
        [
            ("01", "向量检索与重排", "召回知识库片段并做相关性重排。"),
            ("02", "生成回答", "依据本轮检索到的资料生成答复。"),
            ("03", "整理参考资料", "核对并附上可回溯的资料来源。"),
        ],
    )

    def step_item(idx, num, title, subtitle):
        i = idx + 1
        if done or i < macro:
            cls, icon = "done", "✓"
        elif i == macro:
            cls, icon = "active", "⚙"
        else:
            cls, icon = "pending", num
        return f"""
        <div class="rp-step {cls}">
          <div class="rp-step-icon">{html.escape(icon)}</div>
          <div class="rp-step-body">
            <div class="rp-step-num">{html.escape(num)}</div>
            <div class="rp-step-title">{html.escape(title)}</div>
            <div class="rp-step-sub">{html.escape(subtitle)}</div>
          </div>
        </div>"""

    steps_html = "".join(step_item(i, *s) for i, s in enumerate(steps))

    log_rows = []
    for entry in logs:
        stt = entry.get("status", "done")
        if stt == "active":
            icon = '<span class="rp-spin">⚙</span>'
        elif stt == "done":
            icon = '<span class="rp-ok">✓</span>'
        else:
            icon = '<span class="rp-wait">·</span>'
        badge = entry.get("badge", "")
        badge_html = (
            f'<span class="rp-badge">{html.escape(badge)}</span>' if badge else ""
        )
        t_sec = entry.get("elapsed_sec")
        t_label = f"{t_sec:.2f} 秒" if isinstance(t_sec, (int, float)) else ""
        log_rows.append(
            f"""
        <div class="rp-log rp-log-{html.escape(stt)}">
          <div class="rp-log-head">
            <div class="rp-log-title">{icon}<span>{html.escape(entry.get("title", ""))}</span>{badge_html}</div>
            <div class="rp-log-time" data-log-time>{html.escape(t_label)}</div>
          </div>
          <div class="rp-log-detail">{html.escape(entry.get("detail", ""))}</div>
        </div>"""
        )
    logs_html = "".join(log_rows)

    header_spin = "" if done else '<span class="rp-spin">⚙</span>'
    header_text = "处理完成" if done else "正在思考与处理"

    state_json = html.escape(json.dumps({"started_ms": started_ms, "done": done}, ensure_ascii=False))

    return f"""
    <div class="rp-panel" data-rp-state="{state_json}">
      <div class="rp-header">
        <div class="rp-header-left">{header_spin}<span>{header_text}</span></div>
        <div class="rp-header-right">已用时 <span class="rp-elapsed">0.00</span> 秒</div>
      </div>
      <div class="rp-bar-row">
        <span>执行流程</span>
        <div class="rp-bar"><ul style="width:{progress_pct}%;"></ul></div>
        <span class="rp-pct">{progress_pct}%</span>
      </div>
      <div class="rp-steps">{steps_html}</div>
      <div class="rp-logs">{logs_html}</div>
      <script>
      (() => {{
        const panel = document.currentScript.closest(".rp-panel");
        if (!panel) return;
        let cfg = {{}};
        try {{
          cfg = JSON.parse(panel.getAttribute("data-rp-state") || "{{}}");
        }} catch (e) {{}}
        const startMs = Number(cfg.started_ms) || Date.now();
        const done = Boolean(cfg.done);
        const elapsedEl = panel.querySelector(".rp-elapsed");
        const tick = () => {{
          if (!elapsedEl || done) return;
          const sec = (Date.now() - startMs) / 1000;
          elapsedEl.textContent = sec.toFixed(2);
          const active = panel.querySelector(".rp-log-active [data-log-time]");
          if (active) active.textContent = sec.toFixed(2) + " 秒";
        }};
        tick();
        if (!done) window.setInterval(tick, 120);
      }})();
      </script>
    </div>
    <style>
    .rp-panel {{
      font-family: inherit;
      font-size: 0.88rem;
      border: 1px solid light-dark(#dbeafe, #1e3a5f);
      border-radius: 0.85rem;
      padding: 0.85rem 0.95rem 0.75rem;
      background: linear-gradient(180deg, light-dark(#f8fbff, #121820) 0%, light-dark(#ffffff, #161b22) 100%);
      color: light-dark(#1e293b, #e2e8f0);
      line-height: 1.45;
    }}
    .rp-header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 0.75rem;
      margin-bottom: 0.65rem;
      font-weight: 600;
    }}
    .rp-header-left {{ display: flex; align-items: center; gap: 0.35rem; }}
    .rp-header-right {{
      font-weight: 500;
      color: light-dark(#64748b, #94a3b8);
      font-size: 0.82rem;
    }}
    .rp-bar-row {{
      display: grid;
      grid-template-columns: auto 1fr auto;
      gap: 0.55rem;
      align-items: center;
      font-size: 0.78rem;
      color: light-dark(#64748b, #94a3b8);
      margin-bottom: 0.8rem;
    }}
    .rp-bar {{
      height: 0.35rem;
      border-radius: 999px;
      background: light-dark(#e2e8f0, #334155);
      overflow: hidden;
    }}
    .rp-bar ul {{
      margin: 0;
      padding: 0;
      list-style: none;
      height: 100%;
      background: linear-gradient(90deg, #0d9488, #14b8a6);
      border-radius: 999px;
      transition: width 0.35s ease;
    }}
    .rp-steps {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 0.45rem;
      margin-bottom: 0.85rem;
    }}
    .rp-step {{
      display: flex;
      gap: 0.4rem;
      padding: 0.45rem 0.4rem;
      border-radius: 0.55rem;
      border: 1px solid light-dark(#e2e8f0, #334155);
      background: light-dark(#ffffff, #1a1f27);
      min-width: 0;
    }}
    .rp-step.done {{ border-color: #99f6e4; background: light-dark(#f0fdfa, #134e4a33); }}
    .rp-step.active {{ border-color: #5eead4; box-shadow: 0 0 0 1px #14b8a633; }}
    .rp-step-icon {{
      width: 1.35rem;
      height: 1.35rem;
      border-radius: 999px;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 0.72rem;
      flex-shrink: 0;
      background: light-dark(#f1f5f9, #334155);
      color: light-dark(#475569, #cbd5e1);
    }}
    .rp-step.done .rp-step-icon {{ background: #0d9488; color: #fff; }}
    .rp-step.active .rp-step-icon {{ background: #0d9488; color: #fff; }}
    .rp-step-body {{ min-width: 0; }}
    .rp-step-num {{ font-size: 0.68rem; color: light-dark(#94a3b8, #64748b); }}
    .rp-step-title {{ font-weight: 600; font-size: 0.78rem; }}
    .rp-step-sub {{
      font-size: 0.68rem;
      color: light-dark(#64748b, #94a3b8);
      margin-top: 0.1rem;
    }}
    .rp-logs {{
      display: flex;
      flex-direction: column;
      gap: 0.55rem;
      border-top: 1px solid light-dark(#e2e8f0, #334155);
      padding-top: 0.65rem;
    }}
    .rp-log-head {{
      display: flex;
      justify-content: space-between;
      gap: 0.75rem;
      align-items: flex-start;
    }}
    .rp-log-title {{
      display: flex;
      align-items: center;
      gap: 0.35rem;
      font-weight: 600;
      font-size: 0.82rem;
      flex-wrap: wrap;
    }}
    .rp-log-time {{
      font-size: 0.75rem;
      color: light-dark(#64748b, #94a3b8);
      white-space: nowrap;
    }}
    .rp-log-detail {{
      font-size: 0.75rem;
      color: light-dark(#64748b, #94a3b8);
      margin-top: 0.15rem;
      padding-left: 1.35rem;
    }}
    .rp-badge {{
      font-size: 0.68rem;
      font-weight: 600;
      padding: 0.08rem 0.35rem;
      border-radius: 0.35rem;
      background: light-dark(#dcfce7, #14532d);
      color: light-dark(#166534, #86efac);
    }}
    .rp-ok {{ color: #0d9488; font-weight: 700; }}
    .rp-wait {{ color: light-dark(#cbd5e1, #475569); }}
    @keyframes rp-spin {{
      from {{ transform: rotate(0deg); }}
      to {{ transform: rotate(360deg); }}
    }}
    .rp-spin {{
      display: inline-block;
      animation: rp-spin 1.1s linear infinite;
    }}
    @media (max-width: 900px) {{
      .rp-steps {{ grid-template-columns: 1fr; }}
    }}
    </style>
    """


def push_progress(update, state: dict) -> None:
    """把状态渲染到 Streamlit 占位容器。"""
    if update is None:
        return
    update.html(build_rag_progress_html(state), unsafe_allow_javascript=True)