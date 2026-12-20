'''回答等待时的执行流程面板。HTML/CSS/JS 由 Streamlit st.html 注入。'''
import html
import json


def build_rag_progress_html(state: dict, collapsed: bool = False) -> str:
    """根据 rag.ask_tracked 上报的状态生成进度面板 HTML。

    collapsed 为真时包进默认收起的 details，回答结束后用来回看，不再整块消失。
    """
    macro = int(state.get("macro_step", 1))
    progress_pct = int(state.get("progress_pct", 5))
    done = bool(state.get("done"))
    # failed 是「这一轮抛异常了」。它和 done 一起停表，但文案和图标换成失败态，
    # 不再显示还在转的齿轮——否则界面像卡住，实际早就返回了。
    failed = bool(state.get("failed"))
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

    short_titles = {
        "向量检索与重排": "向量检索",
    }

    def step_item(idx, num, title, subtitle):
        i = idx + 1
        if done or i < macro:
            cls, icon = "done", "✓"
        elif failed and i == macro:
            cls, icon = "failed", "!"
        elif i == macro:
            cls, icon = "active", "⚙"
        else:
            cls, icon = "pending", ""
        label = short_titles.get(title, title)
        if cls == "active":
            mark = '<span class="rp-spin">⚙</span>'
        elif icon:
            mark = html.escape(icon)
        else:
            mark = html.escape(num)
        return f"""
        <div class="rp-step {cls}">
          <div class="rp-step-icon">{mark}</div>
          <div class="rp-step-title">{html.escape(num)} {html.escape(label)}</div>
        </div>"""

    steps_html = "".join(step_item(i, *s) for i, s in enumerate(steps))

    log_rows = []
    for entry in logs:
        stt = entry.get("status", "done")
        # 结束态不留「进行中」的行：失败时那一步中断了，完成时它其实已经做完。
        # 留着会让齿轮一直转，看起来像还在跑。
        if failed and stt == "active":
            stt = "failed"
        elif done and stt == "active":
            stt = "done"
        if stt == "active":
            icon = '<span class="rp-spin">⚙</span>'
        elif stt == "done":
            icon = '<span class="rp-ok">✓</span>'
        elif stt == "failed":
            icon = '<span class="rp-fail">!</span>'
        else:
            icon = '<span class="rp-wait">·</span>'
        badge = entry.get("badge", "")
        badge_html = (
            f'<span class="rp-badge">{html.escape(badge)}</span>' if badge else ""
        )
        t_sec = entry.get("elapsed_sec")
        if stt == "active":
            t_label = "进行中"
        elif isinstance(t_sec, (int, float)):
            t_label = f"{t_sec:.2f}s"
        else:
            t_label = ""
        log_rows.append(
            f"""
        <div class="rp-log rp-log-{html.escape(stt)}">
          <div class="rp-log-head">
            <div class="rp-log-title">{icon}<span>{html.escape(entry.get("title", ""))}</span>{badge_html}</div>
            <div class="rp-log-time">{html.escape(t_label)}</div>
          </div>
          <div class="rp-log-detail">{html.escape(entry.get("detail", ""))}</div>
        </div>"""
        )
    logs_html = "".join(log_rows)

    if failed:
        header_text = "本轮未完成"
    else:
        header_text = "检索进度"
    total_sec = float(state.get("total_sec") or 0.0)

    state_json = html.escape(
        json.dumps(
            {"started_ms": started_ms, "done": done, "failed": failed, "total_sec": total_sec},
            ensure_ascii=False,
        )
    )

    panel_cls = "rp-panel rp-panel-failed" if failed else "rp-panel"
    bar_cls = "rp-bar rp-bar-failed" if failed else "rp-bar"

    panel = f"""
    <div class="{panel_cls}" data-rp-state="{state_json}">
      <div class="{bar_cls}"><ul style="width:{progress_pct}%;"></ul></div>
      <div class="rp-body">
      <div class="rp-header">
        <div class="rp-header-left"><span>{header_text}</span></div>
        <div class="rp-pct">{progress_pct}%</div>
      </div>
      <div class="rp-steps">{steps_html}</div>
      <div class="rp-logs">{logs_html}</div>
      </div>
      <script>
      (() => {{
        const panel = document.currentScript.closest(".rp-panel");
        if (!panel) return;
        let cfg = {{}};
        try {{
          cfg = JSON.parse(panel.getAttribute("data-rp-state") || "{{}}");
        }} catch (e) {{}}
        const startMs = Number(cfg.started_ms) || Date.now();
        const stopped = Boolean(cfg.done) || Boolean(cfg.failed);
        const elapsedEl = panel.querySelector(".rp-elapsed");
        const tick = () => {{
          if (!elapsedEl || stopped) return;
          const sec = (Date.now() - startMs) / 1000;
          elapsedEl.textContent = sec.toFixed(2);
          const active = panel.querySelector(".rp-log-active [data-log-time]");
          if (active) active.textContent = sec.toFixed(2) + " 秒";
        }};
        tick();
        // 只有「还在跑」才起秒表。done 和 failed 都必须停，
        // 否则报错之后数字还会一直涨到 110 秒，看起来像卡死。
        if (!stopped) window.setInterval(tick, 120);
      }})();
      </script>
    </div>
    <style>
    .rp-panel {{
      font-family: inherit;
      font-size: 0.88rem;
      border: 1px solid light-dark(#e7e5e4, rgba(255, 255, 255, 0.1));
      border-radius: 0.9rem;
      padding: 0;
      overflow: hidden;
      background: light-dark(#ffffff, rgba(24, 24, 28, 0.94));
      color: light-dark(#1e293b, #f5f5f4);
      line-height: 1.5;
      box-shadow: 0 12px 28px rgba(0, 0, 0, 0.28);
    }}
    .rp-body {{
      padding: 0.9rem 1.05rem 0.85rem;
    }}
    .rp-header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 0.75rem;
      margin-bottom: 0.85rem;
      font-weight: 700;
      font-size: 0.95rem;
    }}
    .rp-header-left {{ display: flex; align-items: center; gap: 0.35rem; }}
    .rp-header-right {{
      font-weight: 500;
      color: light-dark(#64748b, #94a3b8);
      font-size: 0.82rem;
    }}
    .rp-pct {{
      color: #14b8a6;
      font-size: 0.95rem;
      font-weight: 650;
    }}
    /* 条不要贴着面板上沿。面板 overflow:hidden 加 0.9rem 圆角会把贴边的两端裁掉。
       左右和上方留出空隙，条自己再做成胶囊，两端就完整落在圆角里面。 */
    .rp-bar {{
      height: 4px;
      margin: 0.7rem 1.05rem 0;
      border-radius: 999px;
      background: light-dark(#e7e5e4, rgba(255, 255, 255, 0.08));
      overflow: hidden;
    }}
    .rp-bar ul {{
      margin: 0;
      padding: 0;
      list-style: none;
      height: 100%;
      border-radius: 999px;
      background: linear-gradient(90deg, #0d9488, #2dd4bf);
      transition: width 0.35s ease;
    }}
    .rp-steps {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.85rem 1.15rem;
      margin-bottom: 0.95rem;
      align-items: center;
    }}
    .rp-step {{
      display: flex;
      gap: 0.4rem;
      align-items: center;
      min-width: 0;
      background: transparent;
      border: 0;
      padding: 0;
    }}
    .rp-step.done,
    .rp-step.active,
    .rp-step.pending,
    .rp-step.failed {{
      border: 0;
      background: transparent;
      box-shadow: none;
    }}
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
    .rp-step.done .rp-step-icon {{ background: #14b8a6; color: #042f2e; }}
    .rp-step.active .rp-step-icon {{
      background: transparent;
      color: #14b8a6;
      border: 1.5px solid #14b8a6;
    }}
    .rp-step-body {{ min-width: 0; }}
    .rp-step-num {{ font-size: 0.68rem; color: light-dark(#94a3b8, #64748b); }}
    .rp-step-title {{ font-weight: 600; font-size: 0.82rem; }}
    .rp-step.pending .rp-step-title {{
      color: light-dark(#94a3b8, #6b7280);
      font-weight: 500;
    }}
    .rp-logs {{
      display: flex;
      flex-direction: column;
      gap: 0.85rem;
      border-top: 1px solid light-dark(#e2e8f0, rgba(255, 255, 255, 0.1));
      padding-top: 0.75rem;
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
      padding: 0.12rem 0.4rem;
      border-radius: 0.35rem;
      background: light-dark(#dcfce7, rgba(22, 101, 52, 0.45));
      color: light-dark(#166534, #86efac);
    }}
    .rp-ok {{ color: #0d9488; font-weight: 700; }}
    .rp-wait {{ color: light-dark(#cbd5e1, #475569); }}
    .rp-fail {{ color: #dc2626; font-weight: 700; }}
    .rp-fail-icon {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 1.15rem;
      height: 1.15rem;
      border-radius: 999px;
      background: light-dark(#fef2f2, #3f1d1d);
      border: 1px solid light-dark(#fecaca, #7f1d1d);
      color: light-dark(#b91c1c, #fca5a5);
      font-weight: 700;
      font-size: 0.75rem;
    }}
    .rp-panel-failed {{
      border-color: light-dark(#fecaca, rgba(252, 165, 165, 0.35));
      background: light-dark(#fef7f7, rgba(63, 29, 29, 0.62));
    }}
    .rp-panel-failed .rp-header-left {{ color: light-dark(#b91c1c, #fca5a5); }}
    .rp-bar-failed ul {{ background: light-dark(#f87171, #b91c1c) !important; }}
    .rp-step.failed {{
      border-color: light-dark(#fecaca, #7f1d1d);
      background: light-dark(#fef2f2, #2a1618);
    }}
    .rp-step.failed .rp-step-icon {{
      background: light-dark(#dc2626, #b91c1c);
      color: #fff;
    }}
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
    .rp-fold {{
      margin-top: 0;
      padding-top: 0;
    }}
    .rp-fold summary {{
      cursor: pointer;
      list-style: none;
      font-size: 0.82rem;
      font-weight: 600;
      color: light-dark(#64748b, #a8a29e);
      user-select: none;
    }}
    .rp-fold summary::-webkit-details-marker {{ display: none; }}
    .rp-fold summary::before {{ content: "▸  "; }}
    .rp-fold[open] summary::before {{ content: "▾  "; }}
    .rp-fold .rp-panel {{
      margin-top: 0.7rem;
      box-shadow: none;
    }}
    </style>
    """
    if not collapsed:
        return panel
    label = "检索进度 · 未完成" if failed else "检索进度"
    return f'<details class="rp-fold"><summary>{label}</summary>{panel}</details>'


def push_progress(update, state: dict) -> None:
    """把状态渲染到 Streamlit 占位容器。"""
    if update is None:
        return
    update.html(build_rag_progress_html(state), unsafe_allow_javascript=True)


# 常见异常 → 用户能看懂的一句话。查不到就走兜底，不把堆栈直接甩给用户。
_ERROR_HINTS = [
    (
        ("AuthenticationError", "token is invalid", "30014", "invalid api key"),
        "硅基流动密钥无效",
        "嵌入和对话接口都返回 401，请更换 .env 里的 SILICONFLOW_API_KEY，然后重启服务。",
    ),
    (
        ("insufficient", "quota", "balance", "余额", "402"),
        "硅基流动账户余额不足",
        "接口拒绝了这次请求，去控制台充值后重试。",
    ),
    (
        ("rate limit", "429", "too many requests"),
        "请求太频繁",
        "等几十秒再发一次。批量入库时更容易触发。",
    ),
    (
        ("connection", "timeout", "timed out", "urlerror", "network", "getaddrinfo"),
        "网络连接失败",
        "连不上接口，检查网络或代理设置后重试。",
    ),
    (
        ("ReadTimeout", "ConnectTimeout"),
        "请求超时",
        "上游响应太慢，重试一次通常就好。",
    ),
]


def _explain_error(exc: BaseException):
    """把异常翻译成 (标题, 说明)。匹配不到时给一句中性的兜底文案。"""
    raw = f"{type(exc).__name__} {exc}".lower()
    for needles, title, detail in _ERROR_HINTS:
        if any(needle.lower() in raw for needle in needles):
            return title, detail
    return (
        "这一轮没能完成",
        "问答过程中出现异常，可以重试一次；如果反复失败，展开技术详情看看具体报错。",
    )


def error_record(exc: BaseException, stage: str = "") -> dict:
    """把异常压成可以存进对话记录的一小份数据。

    只留标题、一句人话、异常类型和截断后的原始信息。存进 SQLite 后再回放，
    错误卡片在刷新和切换对话之后都还在，不会随着一次 rerun 消失。
    stage 是中断时正在做的那一步（例如「正在检索向量索引...」），
    有了它，回放时仍能看出这一轮断在哪。
    """
    title, detail = _explain_error(exc)
    raw = (str(exc).strip() or "（没有更多信息）").split("\n")[0][:400]
    return {
        # failed 必须写进去：回放时靠它判断该画卡片还是画 Markdown
        "failed": True,
        "title": title,
        # content 放一句人话，让 history 的格式化拿到正常文本
        "content": detail,
        "detail": detail,
        "stage": stage,
        "exc_name": type(exc).__name__,
        "raw": raw,
    }


def build_error_card_from_record(record: dict) -> str:
    return _error_card(
        record.get("title") or "这一轮没能完成",
        record.get("detail") or record.get("content") or "",
        record.get("exc_name") or "",
        record.get("raw") or "",
        record.get("stage") or "",
    )


def build_error_card_html(exc: BaseException) -> str:
    """错误卡片：一句人话 + 一条下一步 + 默认折叠的技术详情。"""
    title, detail = _explain_error(exc)
    # 只留第一行和有限的长度，堆栈太长会把折叠区撑得没法读
    raw = (str(exc).strip() or "（没有更多信息）").split("\n")[0][:400]
    return _error_card(title, detail, type(exc).__name__, raw)


def _error_card(title: str, detail: str, exc_name: str, raw: str, stage: str = "") -> str:
    stage_html = (
        f'<div class="rp-error-stage">中断在：{html.escape(stage)}</div>'
        if stage
        else ""
    )
    return f"""
    <div class="rp-error">
      <div class="rp-error-head">
        <span class="rp-error-icon">!</span>
        <span class="rp-error-title">{html.escape(title)}</span>
      </div>
      <div class="rp-error-detail">{html.escape(detail)}</div>
      {stage_html}
      <details class="rp-error-more">
        <summary>技术详情</summary>
        <div class="rp-error-raw"><span class="rp-error-exc">{html.escape(exc_name)}</span>{html.escape(raw)}</div>
      </details>
    </div>
    <style>
    .rp-error {{
      font-family: inherit;
      font-size: 0.88rem;
      border: 1px solid light-dark(#fecaca, rgba(252, 165, 165, 0.35));
      border-top-color: light-dark(#fecaca, rgba(252, 165, 165, 0.5));
      border-radius: 0.8rem;
      padding: 0.95rem;
      background: light-dark(#fef7f7, rgba(63, 29, 29, 0.62));
      color: light-dark(#1e293b, #f5f5f4);
      line-height: 1.5;
      backdrop-filter: blur(16px);
      -webkit-backdrop-filter: blur(16px);
      box-shadow: 0 10px 25px rgba(0, 0, 0, 0.3);
    }}
    .rp-error-head {{
      display: flex;
      align-items: center;
      gap: 0.45rem;
      font-weight: 600;
      color: light-dark(#b91c1c, #fca5a5);
      margin-bottom: 0.35rem;
    }}
    .rp-error-icon {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 1.25rem;
      height: 1.25rem;
      flex-shrink: 0;
      border-radius: 999px;
      background: light-dark(#fee2e2, #3f1d1d);
      border: 1px solid light-dark(#fecaca, #7f1d1d);
      font-weight: 700;
      font-size: 0.78rem;
    }}
    .rp-error-detail {{
      font-size: 0.8rem;
      color: light-dark(#475569, #cbd5e1);
      padding-left: 1.7rem;
    }}
    .rp-error-stage {{
      font-size: 0.75rem;
      color: light-dark(#64748b, #94a3b8);
      padding-left: 1.7rem;
      margin-top: 0.2rem;
    }}
    .rp-error-more {{
      margin-top: 0.5rem;
      padding-left: 1.7rem;
    }}
    .rp-error-more summary {{
      cursor: pointer;
      font-size: 0.75rem;
      color: light-dark(#64748b, #94a3b8);
      list-style: none;
      user-select: none;
    }}
    .rp-error-more summary::-webkit-details-marker {{ display: none; }}
    .rp-error-more summary::before {{ content: "▸ "; }}
    .rp-error-more[open] summary::before {{ content: "▾ "; }}
    .rp-error-raw {{
      margin-top: 0.35rem;
      padding: 0.45rem 0.55rem;
      border-radius: 0.5rem;
      background: light-dark(#f1f5f9, #101114);
      border: 1px solid light-dark(#e2e8f0, #2e333d);
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 0.72rem;
      color: light-dark(#334155, #cbd5e1);
      word-break: break-all;
    }}
    .rp-error-exc {{
      font-weight: 700;
      color: light-dark(#b91c1c, #fca5a5);
      margin-right: 0.35rem;
    }}
    </style>
    """