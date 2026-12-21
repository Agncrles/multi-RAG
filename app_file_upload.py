'''
Streamlit 聊天页。只负责界面、上传和历史，解析与回答都调用别的模块。

左侧是历史对话，可新建、切换和右键删除，记录在 knowledge.db 的 conversations 表。
左下角上传 txt、pdf、docx。save_and_index 把文件按原始字节存进 data/，
再调用 KnowledgeBaseService.upload_by_file，从而走 MinerU、说明、切块和向量化。
右侧是当前对话。提问时把本轮之前的消息交给 RagService.ask，由那里检索并选择模型。
页面不把更早的对话自动塞进模型，多轮追问的改写发生在 rag._rewrite。

RagService 和 KnowledgeBaseService 用缓存留在进程里。改过 rag.py、knowledge.py
或 config_data.py 后要重启 streamlit run，否则页面仍用旧对象。
'''
import html
import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta

import streamlit as st

from ui_rag_progress import (
    build_error_card_from_record,
    build_rag_progress_html,
    error_record,
    push_progress,
)

st.set_page_config(page_title="知识库助手", layout="wide")

# 资料 txt、对话记录和向量索引的登记都放在脚本所在目录，不跟工作目录走
_base_dir = os.path.dirname(os.path.abspath(__file__))
data_dir = os.path.join(_base_dir, "data")
sqlite_path = os.path.join(_base_dir, "knowledge.db")
os.makedirs(data_dir, exist_ok=True)

# 文献解析在后台线程跑，避免长时间占用 Streamlit 主脚本导致整页无法点击。
_INGEST_LOCK = threading.Lock()
_INGEST_JOBS: dict[str, dict] = {}


def _ingest_job_view(job_id):
    with _INGEST_LOCK:
        job = _INGEST_JOBS.get(job_id)
        return dict(job) if job else None


def _ingest_is_running(job_id=None):
    job_id = job_id or st.session_state.get("ingest_job_id")
    if not job_id:
        return False
    job = _ingest_job_view(job_id)
    return bool(job and job.get("running"))


def _save_upload_to_data(uploaded_file):
    file_name = os.path.basename(uploaded_file.name)
    save_path = os.path.join(data_dir, file_name)
    with open(save_path, "wb") as f:
        f.write(uploaded_file.getvalue())
    return file_name, save_path


def _ingest_worker(job_id):
    from knowledge import KnowledgeBaseService, sync_index

    sync_index()
    service = KnowledgeBaseService()
    while True:
        with _INGEST_LOCK:
            job = _INGEST_JOBS.get(job_id)
            if not job or not job["pending"]:
                break
            display_name, save_path = job["pending"].pop(0)
            job["current"] = display_name
        try:
            result = service.upload_by_file(save_path)
            outcome = {"name": display_name, "ok": True, "result": result}
        except UnicodeDecodeError:
            outcome = {
                "name": display_name,
                "ok": False,
                "result": "不是 UTF-8 文本，没有入库",
            }
        except OSError as exc:
            outcome = {"name": display_name, "ok": False, "result": f"保存失败：{exc}"}
        except Exception as exc:
            outcome = {"name": display_name, "ok": False, "result": f"解析失败：{exc}"}
        with _INGEST_LOCK:
            job = _INGEST_JOBS.get(job_id)
            if job:
                job["results"].append(outcome)
    with _INGEST_LOCK:
        job = _INGEST_JOBS.get(job_id)
        if job:
            job["running"] = False
            job["current"] = None


def _start_background_ingest(uploaded_files):
    job_id = str(uuid.uuid4())
    pending = []
    for uploaded_file in uploaded_files:
        try:
            pending.append(_save_upload_to_data(uploaded_file))
        except OSError as exc:
            st.error(f"{uploaded_file.name} 保存失败：{exc}")
    if not pending:
        return
    with _INGEST_LOCK:
        _INGEST_JOBS[job_id] = {
            "running": True,
            "pending": pending,
            "total": len(pending),
            "current": pending[0][0],
            "results": [],
        }
    st.session_state.ingest_job_id = job_id
    threading.Thread(target=_ingest_worker, args=(job_id,), daemon=True).start()
    st.rerun()


@st.fragment(run_every=timedelta(seconds=1))
def _ingest_progress_fragment():
    job_id = st.session_state.get("ingest_job_id")
    if not job_id:
        return
    job = _ingest_job_view(job_id)
    if not job:
        st.session_state.pop("ingest_job_id", None)
        return
    if job["running"]:
        total = int(job.get("total") or 0)
        done = len(job["results"])
        current = job.get("current") or ""
        st.info(f"后台解析中 ({done}/{total})：{current}")
        return
    for item in job["results"]:
        name = item["name"]
        result = item["result"]
        if not item["ok"]:
            st.error(f"{name}：{result}")
        elif result == "[已存在]":
            st.info(f"{name}：内容没变，沿用已有索引")
        else:
            st.success(f"{name}：{result}")
    with _INGEST_LOCK:
        _INGEST_JOBS.pop(job_id, None)
    st.session_state.pop("ingest_job_id", None)
    st.rerun()


def _render_ingest_progress():
    if st.session_state.get("ingest_job_id"):
        _ingest_progress_fragment()


# 页面本身不滚动：左右两栏撑满视口，滚动只发生在历史列表和消息区
st.markdown(
    """
    <style>
    /* 整页同一块底色。顶部栏默认是透明的，不铺平会透出另一层颜色 */
    .stApp,
    [data-testid="stHeader"],
    [data-testid="stToolbar"],
    [data-testid="stDecoration"] {
        background: light-dark(#f6f5f2, #0f0e0d) !important;
        background-image: none !important;
    }
    .block-container {
        padding-top: 3.5rem;
        padding-bottom: 0.6rem;
    }
    /* 两栏拉到视口高度，给内部滚动留出固定空间 */
    [data-testid="stColumn"] > [data-testid="stVerticalBlock"] {
        height: calc(100vh - 5.5rem) !important;
        min-height: 0;
    }
    [data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] {
        height: 100%;
        min-height: 0;
    }
    /* stretch 才能让子项被格子限制住；用 start 时内容会撑破外层并被裁掉，没有滚动条 */
    .stVerticalBlock.st-key-left_pane,
    .stVerticalBlock.st-key-chat_pane {
        display: grid !important;
        align-items: stretch !important;
        height: 100% !important;
        max-height: 100%;
        overflow: hidden;
    }
    /* 左：新对话、历史列表、底部设置。右：标题、消息、开关、输入框 */
    /* 不显式给列模板时隐式列是 max-content，内容会缩成一团，必须 minmax(0, 1fr) 撑满 */
    .stVerticalBlock.st-key-left_pane {
        grid-template-rows: auto minmax(0, 1fr) auto;
        grid-template-columns: minmax(0, 1fr);
    }
    /* 右：标题、消息、文献查询开关、输入框。开关单独占一行，贴在输入框上面 */
    .stVerticalBlock.st-key-chat_pane {
        grid-template-rows: auto minmax(0, 1fr) auto auto;
        grid-template-columns: minmax(0, 1fr);
    }
    /* 左栏第二行是历史列表，右栏第二行是消息区，只有这两处滚动 */
    .stVerticalBlock.st-key-left_pane > :nth-child(2),
    .stVerticalBlock.st-key-chat_pane > :nth-child(2) {
        min-height: 0 !important;
        height: auto !important;
        overflow-x: hidden !important;
        overflow-y: auto !important;
    }
    /* 左栏第三行是设置按钮，不要被裁切 */
    .stVerticalBlock.st-key-left_pane > :nth-child(3) {
        min-height: 0;
        overflow: visible;
    }
    /* 设置页：左边栏目、右边内容，两栏都限制在一屏里，右边内容太长才自己滚 */
    [data-testid="stMain"],
    [data-testid="stMainBlockContainer"] {
        overflow: hidden !important;
        height: 100vh !important;
        max-height: 100vh !important;
    }
    /* 只拉高设置页最外层那一排（栏目 | 内容）。里面的「文献库 | 上传」不要继承这个高度，
       否则标题列会被压成一个字宽，「文献库」就竖着排。 */
    .st-key-settings_page > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"],
    .st-key-settings_page [data-testid="stHorizontalBlock"] {
        height: auto !important;
        align-items: start !important;
    }
    /* 设置页列宽块不要继承全局「整列撑满视口」，否则文献库标题行会占一屏高 */
    .st-key-settings_page [data-testid="stColumn"] > [data-testid="stVerticalBlock"] {
        height: auto !important;
        max-height: none !important;
        min-height: 0 !important;
    }
    .stVerticalBlock.st-key-library_head {
        height: auto !important;
        min-height: 0 !important;
        overflow: visible !important;
    }
    .st-key-library_head [data-testid="stColumn"] > [data-testid="stVerticalBlock"] {
        height: auto !important;
        max-height: none !important;
    }
    /* 返回箭头上移到 block-container 顶栏留白里，与 Deploy 同一视觉行（不用 fixed，避免被顶栏挡住） */
    .stVerticalBlock.st-key-settings_topbar {
        height: auto !important;
        min-height: 0 !important;
        margin: -2.9rem 0 0.15rem 0 !important;
        padding: 0 !important;
        overflow: visible !important;
    }
    .st-key-settings_topbar [data-testid="stElementContainer"] {
        width: max-content !important;
    }
    .st-key-settings_topbar button {
        min-height: 2rem !important;
        height: 2rem !important;
        padding: 0 0.55rem !important;
        line-height: 1 !important;
    }
    .st-key-settings_nav,
    .st-key-settings_body {
        height: calc(100vh - 5.5rem) !important;
        max-height: calc(100vh - 5.5rem) !important;
    }
    .stVerticalBlock.st-key-settings_nav {
        height: auto !important;
        max-height: none !important;
        overflow: visible !important;
    }
    .st-key-settings_nav [data-testid="stHorizontalBlock"],
    .st-key-settings_nav [data-testid="stColumn"] {
        height: auto !important;
        overflow: visible !important;
    }
    .st-key-library_head [data-testid="stFileUploader"] {
        margin: 0 !important;
    }
    .st-key-library_head [data-testid="stFileUploaderDropzone"] {
        min-height: 0 !important;
        padding: 0 !important;
        background: transparent !important;
        border: none !important;
    }
    .st-key-library_head [data-testid="stFileUploaderDropzoneInstructions"] {
        display: none !important;
    }
    .st-key-library_head [data-testid="stFileUploaderDropzone"] > span,
    .st-key-library_head [data-testid="stFileUploaderDropzone"] button {
        width: auto !important;
    }
    .st-key-library_head [data-testid="stFileUploaderDropzone"] button {
        min-height: 2rem !important;
        height: 2rem !important;
        padding: 0 0.55rem !important;
        font-size: 0.875rem !important;
        line-height: 1 !important;
    }
    .st-key-library_head .st-key-library_actions [data-testid="stBaseButton-primary"] {
        min-height: 2rem !important;
        height: 2rem !important;
        padding: 0 0.55rem !important;
        font-size: 0.875rem !important;
        line-height: 1 !important;
    }
    .st-key-library_actions [data-testid="stHorizontalBlock"] {
        gap: 0.35rem !important;
        justify-content: flex-end !important;
        flex-wrap: nowrap !important;
        width: auto !important;
    }
    .st-key-library_actions [data-testid="stColumn"] {
        flex: 0 0 auto !important;
        width: auto !important;
        min-width: 0 !important;
    }
    .st-key-library_head > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child {
        flex: 0 0 auto !important;
        width: auto !important;
        margin-left: auto !important;
    }
    .stVerticalBlock.st-key-settings_body {
        height: 100% !important;
        min-height: 0 !important;
        overflow-x: hidden !important;
        overflow-y: auto !important;
        padding-right: 0.4rem;
    }
    .st-key-library_head [data-testid="stHorizontalBlock"] {
        height: auto !important;
        align-items: center !important;
        flex-wrap: nowrap !important;
    }
    .st-key-library_head [data-testid="stColumn"] {
        height: auto !important;
        overflow: visible !important;
        min-width: 0 !important;
        width: auto !important;
        max-width: none !important;
        flex: 1 1 0 !important;
    }
    .st-key-library_head h4 {
        white-space: nowrap !important;
        margin: 0 !important;
        line-height: 2rem !important;
    }
    /* 真正滚动的是外层，里面的历史和消息按内容高度排，避免再套一层滚不动的盒子 */
    .stVerticalBlock.st-key-history,
    .stVerticalBlock.st-key-messages {
        height: auto !important;
        overflow: visible !important;
    }
    /* 贴底脚本注入的 html 不占消息区高度；回答进度面板要保留可见 */
    .st-key-messages [data-testid="stHtml"] {
        display: none;
    }
    .st-key-messages .st-key-rag_progress [data-testid="stHtml"],
    .st-key-messages [class*="st-key-prog_"] [data-testid="stHtml"],
    .st-key-messages [data-testid="stHtml"]:has(.rp-panel),
    .st-key-messages [data-testid="stHtml"]:has(.rp-fold) {
        display: block !important;
        width: 100%;
    }
    /* 错误卡片同样要放行，key 带序号（error_card_0、error_card_1…） */
    .st-key-messages [class*="st-key-error_card_"] [data-testid="stHtml"] {
        display: block !important;
        width: 100%;
    }
    .st-key-messages .st-key-rag_progress {
        min-width: min(100%, 42rem);
    }
    /* 失败那一轮的气泡要够宽，卡片才不会被 fit-content 挤成一条 */
    .st-key-messages [data-testid="stChatMessage"]:has([class*="st-key-error_card_"]) {
        width: min(92%, 46rem);
        max-width: min(92%, 46rem);
    }
    /* 用户是右侧胶囊，助手是通栏卡片，和参考图同一列宽 */
    .st-key-messages [data-testid="stChatMessage"] {
        width: min(100%, 46rem);
        max-width: min(100%, 46rem);
        background: transparent;
        gap: 0.55rem;
        padding: 0.15rem 0.1rem;
        /* Streamlit 默认会给消息负边距，后一条会盖住前一条的蓝气泡 */
        margin-top: 0.4rem !important;
        margin-bottom: 0.9rem !important;
        position: relative;
        z-index: 1;
    }
    .st-key-messages [data-testid="stChatMessageContent"] {
        background: transparent !important;
        padding: 0 !important;
        overflow: visible !important;
    }
    /* 底色画在文字容器上，外层高度会被 Streamlit 收短，文字会漏出底色 */
    .st-key-messages [data-testid="stMarkdownContainer"] {
        border-radius: 1rem;
        padding: 0.65rem 0.9rem 0.75rem;
        box-sizing: border-box;
    }
    .st-key-messages [data-testid="stMarkdownContainer"] p:last-child {
        margin-bottom: 0;
    }
    .st-key-messages [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
        margin-left: auto;
        flex-direction: row-reverse;
        width: fit-content;
        max-width: min(86%, 40rem);
    }
    .st-key-messages [data-testid="stChatMessageAvatarUser"] {
        background: #f43f5e !important;
        border-radius: 999px;
    }
    .st-key-messages [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) [data-testid="stMarkdownContainer"] {
        background: #3b82f6;
        color: #f8fafc;
        border: 0;
        border-radius: 999px;
        box-shadow: none;
        padding: 0.62rem 1.15rem;
    }
    .st-key-messages [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) {
        margin-right: auto;
    }
    /* 机器人头像保留，压成和气泡同高的小圆 */
    .st-key-messages [data-testid="stChatMessageAvatarAssistant"] {
        background: light-dark(#f1f5f9, rgba(59, 130, 246, 0.18)) !important;
        border: 1px solid light-dark(#e2e8f0, rgba(255, 255, 255, 0.12));
        border-radius: 999px;
        width: 2rem;
        height: 2rem;
        min-width: 2rem;
        color: light-dark(#0f172a, #93c5fd) !important;
    }
    .st-key-messages [data-testid="stChatMessageAvatarAssistant"] svg,
    .st-key-messages [data-testid="stChatMessageAvatarAssistant"] span {
        font-size: 1.05rem !important;
    }
    /* 同一张卡片里，正文和参考资料用一条线隔开 */
    .kb-cite {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 0.35rem;
        margin-top: 1.15rem;
        padding-top: 0.95rem;
        border-top: 1px solid light-dark(#e7e5e4, rgba(255, 255, 255, 0.14));
        font-size: 0.78rem;
        color: light-dark(#64748b, #a8a29e);
        line-height: 1.45;
    }
    .kb-cite-label {
        display: inline-flex;
        align-items: center;
        gap: 0.3rem;
        color: light-dark(#64748b, #94a3b8);
    }
    .kb-cite-label svg {
        flex-shrink: 0;
        opacity: 0.9;
    }
    .kb-cite-files {
        display: flex;
        flex-wrap: wrap;
        gap: 0.3rem 0.65rem;
    }
    .kb-cite-file {
        color: light-dark(#334155, #cbd5e1);
    }
    /* 只有来源、没有正文时，不再画那条横线 */
    .kb-cite-solo {
        margin-top: 0;
        padding-top: 0;
        border-top: 0;
    }
    .st-key-messages [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) [data-testid="stMarkdownContainer"] {
        background: transparent !important;
        border: 0 !important;
        box-shadow: none !important;
        padding: 0 !important;
        line-height: 1.7;
    }
    .st-key-messages [class*="st-key-answer_"] {
        width: 100%;
        background: light-dark(#ffffff, #1c1c20);
        color: light-dark(#1c1917, #f5f5f4);
        border: 1px solid light-dark(#e7e5e4, rgba(255, 255, 255, 0.1));
        border-radius: 0.9rem;
        box-shadow: 0 10px 24px rgba(0, 0, 0, 0.22);
        padding: 0.75rem 1.2rem 1.25rem;
        gap: 0 !important;
    }
    /* Streamlit 给每个块加了负外边距，会把横线上方和气泡底部的空隙吃掉 */
    .st-key-messages [class*="st-key-answer_"] [data-testid="stElementContainer"],
    .st-key-messages [class*="st-key-answer_"] [data-testid="stMarkdown"],
    .st-key-messages [class*="st-key-answer_"] [data-testid="stMarkdownContainer"] {
        margin-top: 0 !important;
        margin-bottom: 0 !important;
    }
    .st-key-messages [class*="st-key-answer_"] p {
        margin: 0 0 0.7rem;
    }
    .st-key-messages [class*="st-key-answer_"] p:last-child {
        margin-bottom: 0;
    }
    /* 左栏固定宽度，宽屏上不再按比例拉宽、留白过多；右栏吃掉剩余宽度 */
    [data-testid="stHorizontalBlock"]:has(.st-key-left_pane) > [data-testid="stColumn"]:first-child {
        flex: 0 0 16.5rem !important;
        width: 16.5rem !important;
        min-width: 16.5rem !important;
        max-width: 16.5rem !important;
    }
    /* min-width 默认是 auto，内容会把右栏撑到换行，必须清零 */
    [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:has(.st-key-chat_pane) {
        flex: 1 1 0 !important;
        min-width: 0 !important;
        width: auto !important;
        max-width: none !important;
    }
    /* 左栏和对话区拉开，历史按钮文字靠左 */
    .st-key-left_pane {
        border-right: 1px solid light-dark(#e7e5e4, rgba(255, 255, 255, 0.12));
        padding-right: 0.95rem;
        background: light-dark(transparent, rgba(15, 14, 13, 0.45));
        backdrop-filter: blur(20px);
        -webkit-backdrop-filter: blur(20px);
    }
    .st-key-chat_pane {
        padding-left: 1.35rem;
        padding-right: 0.85rem;
    }
    .st-key-history [data-testid="stButton"] button {
        justify-content: center;
        text-align: center;
        border-radius: 0.7rem !important;
        min-height: 2.45rem;
        border: 1px solid light-dark(#e7e5e4, rgba(255, 255, 255, 0.06)) !important;
        background: light-dark(#ffffff, #1c1c20) !important;
        color: light-dark(#1c1917, #e7e5e4) !important;
        margin-bottom: 0.2rem;
        box-shadow: none;
    }
    .st-key-history [data-testid="stButton"] button:hover {
        background: light-dark(#f5f5f4, #26262c) !important;
    }
    .st-key-history [data-testid="stButton"] button[kind="primary"] {
        background: #3b82f6 !important;
        color: #f8fafc !important;
        border-color: transparent !important;
        box-shadow: none;
    }
    .st-key-left_pane [data-testid="stButton"] button[kind="secondary"] {
        border-radius: 0.65rem !important;
        background: light-dark(#ffffff, rgba(255, 255, 255, 0.05)) !important;
        border: 1px solid light-dark(#e7e5e4, rgba(255, 255, 255, 0.15)) !important;
        color: light-dark(#1c1917, #f5f5f4) !important;
    }
    .st-key-left_pane [data-testid="stButton"] button[kind="secondary"]:hover {
        background: light-dark(#f5f5f4, rgba(255, 255, 255, 0.1)) !important;
    }
    .st-key-upload [data-testid="stButton"] button[kind="primary"] {
        border-radius: 0.65rem !important;
        background: #3b82f6 !important;
        color: #fff !important;
        border: 0 !important;
        min-height: 2.55rem;
        box-shadow: 0 8px 18px rgba(59, 130, 246, 0.28);
    }
    .st-key-upload [data-testid="stButton"] button[kind="primary"]:hover {
        opacity: 0.9;
    }
    /* 输入框上方的文献查询开关：一行高，左对齐，不画成带边框的表单块 */
    .st-key-rag_switch {
        min-height: 0 !important;
        height: auto !important;
        margin: 0 0.15rem 0.15rem;
        padding: 0;
        overflow: visible;
    }
    .st-key-rag_switch [data-testid="stElementContainer"] {
        margin: 0 !important;
        padding: 0 !important;
    }
    .st-key-rag_switch [data-testid="stCheckbox"] {
        min-height: 1.55rem;
        padding: 0 !important;
        background: transparent !important;
        border: 0 !important;
        box-shadow: none !important;
    }
    .st-key-rag_switch [data-testid="stCheckbox"] p {
        font-size: 0.78rem !important;
        line-height: 1.2;
        color: light-dark(#78716c, #a8a29e) !important;
        margin: 0;
    }
    [data-testid="stChatInput"] {
        background: light-dark(#ffffff, #1a1a1e) !important;
        border: 1px solid light-dark(#e7e5e4, rgba(255, 255, 255, 0.08)) !important;
        border-radius: 0.85rem !important;
    }
    [data-testid="stChatInputSubmitButton"] {
        background: #3b82f6 !important;
        color: #fff !important;
        border-radius: 0.65rem !important;
    }
    /* 删除按钮和注入脚本只给右键菜单用，不占历史列表的位置 */
    .st-key-history [class*="st-key-del-"],
    .st-key-history [data-testid="stHtml"] {
        display: none !important;
    }
    #hist-menu {
        position: fixed;
        z-index: 100000;
        min-width: 6.5rem;
        padding: 0.25rem;
        border-radius: 0.65rem;
        background: light-dark(#ffffff, rgba(20, 20, 24, 0.88));
        border: 1px solid light-dark(#e7e5e4, rgba(255, 255, 255, 0.15));
        backdrop-filter: blur(16px);
        box-shadow: 0 10px 25px rgba(0, 0, 0, 0.3);
    }
    #hist-menu button {
        width: 100%;
        text-align: left;
        border: 0;
        background: transparent;
        color: light-dark(#b91c1c, #fca5a5);
        padding: 0.4rem 0.65rem;
        border-radius: 0.4rem;
        cursor: pointer;
    }
    #hist-menu button:hover {
        background: light-dark(#fef2f2, #3f1d1d);
    }
    .st-key-messages {
        padding: 0.35rem 0.2rem 0.8rem;
    }
    .st-key-upload {
        gap: 0.85rem !important;
        padding: 0.95rem !important;
        margin-top: 0.35rem;
        background: light-dark(#ffffff, rgba(20, 20, 24, 0.7));
        border: 1px solid light-dark(#e7e5e4, rgba(255, 255, 255, 0.15));
        border-top-color: light-dark(#e7e5e4, rgba(255, 255, 255, 0.28));
        border-radius: 0.8rem;
        backdrop-filter: blur(16px);
        -webkit-backdrop-filter: blur(16px);
        box-shadow: 0 10px 25px rgba(0, 0, 0, 0.3);
    }
    /* 去掉拖拽大框，只留上传按钮，并拉满整宽和入库按钮对齐 */
    .st-key-upload [data-testid="stFileUploaderDropzone"] {
        min-height: 0 !important;
        padding: 0 !important;
        background: transparent !important;
        border: none !important;
    }
    .st-key-upload [data-testid="stFileUploaderDropzone"] > span,
    .st-key-upload [data-testid="stFileUploaderDropzone"] button {
        width: 100%;
    }
    .st-key-upload [data-testid="stFileUploaderDropzoneInstructions"] {
        display: none !important;
    }
    /* 已入库列表去掉内层边框，展开头收紧成一行，悬浮加一点底色 */
    .st-key-upload [data-testid="stExpander"] {
        border: none !important;
        background: transparent !important;
    }
    .st-key-upload [data-testid="stExpander"] summary {
        min-height: 2.4rem;
        padding: 0 0.5rem;
        border-radius: 0.5rem;
        align-items: center;
    }
    .st-key-upload [data-testid="stExpander"] summary:hover {
        background: light-dark(#f5f5f4, rgba(255, 255, 255, 0.08));
    }
    /* 展开的清单限高内部滚动，长列表不会把左栏撑破 */
    .st-key-upload [data-testid="stExpanderDetails"] {
        max-height: min(17rem, 40vh);
        overflow-y: auto;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource(show_spinner=False)
def get_rag_service():
    """创建并缓存问答服务，整个进程只初始化一次。

    RagService 会加载对话模型、向量库和重排序模型，第一次调用比较慢。
    用 cache_resource 是为了避免每次页面重跑都重新加载。
    延迟导入 rag，让页面在模型还没准备好时也能先画出来。

    返回:
        RagService: 提供 ask(问题) 的检索问答对象。只传入当前这一句，不带历史。
    """
    # 放在函数里导入：页面先画出来，模型相关依赖等到第一次提问再加载
    from rag import RagService

    return RagService()


@st.cache_resource
def get_knowledge_service():
    """创建并缓存知识库服务，整个进程只初始化一次。

    首次调用时先 sync_index()：切块长度或向量模型变了就清空旧向量再重建，
    避免新旧索引混在一起。之后的上传、切块、写入 Chroma 都走这个对象。

    返回:
        KnowledgeBaseService: 负责把本地 txt、pdf、docx 解析并写入向量库。
    """
    from knowledge import KnowledgeBaseService, sync_index

    # 切块或向量模型配置变了会清掉旧索引，必须在服务创建前做完
    sync_index()
    return KnowledgeBaseService()


def list_documents():
    """读取已经入库的资料清单，供左下角「已入库」展开列表使用。

    数据来自 knowledge.db 的 documents 表，按入库时间从新到旧排列。
    数据库文件还不存在，或表还没建好（第一次打开、还没上传过），都返回空列表，
    不让页面因为缺表而报错。

    返回:
        list[dict]: 每项含 source（文件名）、chunk_count（切成多少段）、create_time。
    """
    # 库文件都还没有，说明从未入库
    if not os.path.exists(sqlite_path):
        return []
    conn = sqlite3.connect(sqlite_path)
    # 用列名取值，不靠下标
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT source, chunk_count, create_time
            FROM documents
            ORDER BY create_time DESC
            """
        ).fetchall()
        return [dict(row) for row in rows]
    except sqlite3.OperationalError:
        # 只建过对话表、documents 还没有时，查询会失败，按空库处理
        return []
    finally:
        conn.close()


def save_and_index(uploaded_file, knowledge_service):
    """把浏览器里选中的一个文件存到 data 目录，并交给知识库服务建索引。

    只保留文件名，丢掉上传路径，避免把本机目录写进库。文件按原始字节写入。
    txt 不是 UTF-8 时 upload_by_file 会抛 UnicodeDecodeError。pdf 和 docx 在解析器里拆块。
    内容与已入库文件相同时，知识库服务返回「[已存在]」，不会重复切块。

    参数:
        uploaded_file: Streamlit 的 UploadedFile。
        knowledge_service: get_knowledge_service() 返回的对象。

    返回:
        tuple[str, str]: (保存后的文件名, 入库结果说明)。
    """
    # 丢掉客户端路径，只留文件名，避免写出 data 目录
    file_name = os.path.basename(uploaded_file.name)
    save_path = os.path.join(data_dir, file_name)
    # 按原始字节保存。txt 的编码、pdf 和 docx 的拆块都交给 upload_by_file
    with open(save_path, "wb") as f:
        f.write(uploaded_file.getvalue())
    # 内容没变时返回「[已存在]」，不会重复切块
    result = knowledge_service.upload_by_file(save_path)
    return file_name, result


def _title_from(text):
    """用用户第一句话生成左侧历史按钮上的标题。

    连续空白压成一个空格。不超过 16 个字符就整句显示；更长则截断并加省略号。
    去掉空白后如果什么都不剩，退回「新对话」，避免出现空白按钮。

    参数:
        text: 当前对话里的第一条用户消息。

    返回:
        str: 侧栏按钮文案。
    """
    # 换行和连续空格收成一个空格，按钮文案里不换行
    compact = " ".join(text.split())
    if len(compact) <= 16:
        # 全是空白时 compact 为空，按钮不能没有字
        return compact or "新对话"
    return compact[:16] + "…"


def _blank_conversation():
    """造一段还没有消息的新对话，只存在于这次调用的返回值里。

    id 用去掉横线的 uuid，作为数据库主键和按钮 key，避免两次新建撞在一起。
    标题先写「新对话」，等用户发出第一句再由 _title_from 换掉。
    这里不写数据库，调用方决定要不要立刻保存。

    返回:
        dict: id、title、messages（空列表）。messages 只给界面用，不会喂给模型。
    """
    # hex 去掉横线，直接拿来当主键和按钮 key
    return {"id": uuid.uuid4().hex, "title": "新对话", "messages": []}


def _chat_db():
    """打开 knowledge.db，并保证对话相关的两张表存在。

    conversations 存每一段对话：id、标题、消息 JSON、最后更新时间。
    chat_state 存当前选中的对话 id（key 固定为 current_id），刷新后还能停在同一段。
    这两张表和资料表 documents 在同一个库里，互不覆盖。
    调用方用完必须自己 close；本函数不关闭连接。

    返回:
        sqlite3.Connection: 已设置 row_factory，可以用列名取字段。
    """
    conn = sqlite3.connect(sqlite_path)
    conn.row_factory = sqlite3.Row
    # 一段对话一行。messages 是整段消息的 JSON，不是单独的消息表
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS conversations (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            messages TEXT NOT NULL,
            updated_time TEXT NOT NULL
        )
        """
    )
    # 只记当前选中哪一段，切换时不用改整段消息
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS chat_state (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def _save_conversation(conv):
    """把一段对话整份写入数据库；同一 id 已存在则覆盖标题、消息和更新时间。

    messages 用 JSON 存成一条文本，中文不转义。updated_time 取调用这一刻，
    所以刚发过消息的对话在 _load_conversations 里会排到最前。
    只保存界面上的往来记录，不参与检索，模型也读不到这里的内容。

    参数:
        conv: 含 id、title、messages 的字典，结构与 _blank_conversation 相同。
    """
    conn = _chat_db()
    try:
        conn.execute(
            """
            INSERT INTO conversations (id, title, messages, updated_time)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                title = excluded.title,
                messages = excluded.messages,
                updated_time = excluded.updated_time
            """,
            (
                conv["id"],
                conv["title"],
                # ensure_ascii=False 让中文原样落库，而不是写成 \uXXXX
                json.dumps(conv["messages"], ensure_ascii=False),
                # 用保存时刻排序，后发的对话在左侧排到前面
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        conn.commit()
    finally:
        # 写入失败也要关掉连接，避免占着数据库
        conn.close()


def _save_current_id(current_id):
    """记下当前正在看的对话 id，下次打开页面时默认回到这一段。

    chat_state 里只有 current_id 这一行，重复调用会改掉原来的值。
    切换历史、新开对话、发出消息时都要调用，否则刷新后会停在别的对话上。

    参数:
        current_id: conversations.id。
    """
    conn = _chat_db()
    try:
        # 表里永远只有 current_id 这一行，再次保存就是改掉原来的值
        conn.execute(
            """
            INSERT INTO chat_state (key, value)
            VALUES ('current_id', ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (current_id,),
        )
        conn.commit()
    finally:
        conn.close()


def _load_conversations():
    """从数据库读出全部历史对话，以及上次选中的那一段。

    按 updated_time 从新到旧排列，左侧列表直接按这个顺序画。
    messages 从 JSON 还原成列表。current_id 在库里没有、或指向已删除的对话时，
    改用最新的一段，避免界面选中一个不存在的 id。库是空的则 current_id 为 None。

    返回:
        tuple[list[dict], str | None]: (对话列表, 应选中的 id)。
    """
    conn = _chat_db()
    try:
        # 新更新的在前，左侧列表按这个顺序直接画
        rows = conn.execute(
            """
            SELECT id, title, messages, updated_time
            FROM conversations
            ORDER BY updated_time DESC
            """
        ).fetchall()
        current = conn.execute(
            "SELECT value FROM chat_state WHERE key = 'current_id'"
        ).fetchone()
    finally:
        conn.close()
    conversations = []
    for row in rows:
        conversations.append(
            {
                "id": row["id"],
                "title": row["title"],
                # 库存的是 JSON 字符串，界面要的是消息列表
                "messages": json.loads(row["messages"]),
                # 保留日期，左侧历史按天分组要用。格式 "2026-12-15 15:04:05"。
                "updated_time": row["updated_time"],
            }
        )
    # 还没记过选中项时 current 是 None
    current_id = current["value"] if current else None
    # 选中项被删掉或不在列表里时，改看最新的一段
    if conversations and current_id not in {item["id"] for item in conversations}:
        current_id = conversations[0]["id"]
    return conversations, current_id


def _ensure_state():
    """保证本次会话的内存里已经有对话列表和当前 id。

    Streamlit 每次交互都会从头执行脚本，但 session_state 会留下来。
    因此只在本会话第一次进入、键还不存在时才读库。读到的内容一直留在内存里，
    后面的按钮和发消息都改这份内存，再由保存函数写回数据库。
    库里一条对话都没有时，新建一段空白对话并立刻落库，左侧至少有一个「新对话」。
    已经在内存里的旧列表不会在这里补写；那些内容若没经过 _save_conversation，关掉服务就没了。
    """
    # 同一浏览器会话里键已经在，说明读过库，不要每次重跑都覆盖内存里的对话
    if "conversations" not in st.session_state:
        conversations, current_id = _load_conversations()
        if not conversations:
            # 库是空的，先落一段空白对话，左侧至少有一个按钮
            conv = _blank_conversation()
            _save_conversation(conv)
            _save_current_id(conv["id"])
            conversations = [conv]
            current_id = conv["id"]
        st.session_state.conversations = conversations
        st.session_state.current_id = current_id


def _current():
    """返回当前选中的那段对话，右侧消息区画的就是它。

    按 current_id 在内存列表里查找，返回的是列表中的原字典，改 messages 或 title
    会直接反映到 session_state。id 对不上任何一段时（例如状态被改乱），
    退回列表第一段并改写 current_id，保证后面的渲染一定拿到一段对话。

    返回:
        dict: 当前对话，含 id、title、messages。
    """
    for conv in st.session_state.conversations:
        if conv["id"] == st.session_state.current_id:
            # 返回列表里的原字典，改 title 或 messages 会直接反映到 session_state
            return conv
    # 选中 id 找不到时用列表第一段，并改掉失效的 id
    conv = st.session_state.conversations[0]
    st.session_state.current_id = conv["id"]
    return conv


def _start_new():
    """在左侧最上面新开一段空白对话，并把它设为当前对话。

    当前这段还没有任何消息时直接返回，避免连续点「新对话」堆出一串空记录。
    新对话插到列表开头，同时写入 conversations 和 chat_state，刷新后仍是这一段。
    """
    current = _current()
    # 当前还是空的，再开一段只会多一个空按钮
    if not current["messages"]:
        return
    conv = _blank_conversation()
    # 插到开头，和「最近更新在最前」一致
    st.session_state.conversations.insert(0, conv)
    st.session_state.current_id = conv["id"]
    _save_conversation(conv)
    _save_current_id(conv["id"])


def _delete_conversation(conv_id):
    """删掉一段历史对话，内存和 conversations 表一起去掉。

    删的是当前正在看的那一段时，改看列表里剩下的第一段。
    一段都不剩时新开一段空白对话并落库，避免左侧没有可切换的项。
    chat_state 里的 current_id 若还指向已删的 id，改成新的当前项。

    参数:
        conv_id: conversations.id。
    """
    conversations = st.session_state.conversations
    st.session_state.conversations = [
        conv for conv in conversations if conv["id"] != conv_id
    ]
    conn = _chat_db()
    try:
        conn.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
        conn.commit()
    finally:
        conn.close()
    if st.session_state.conversations and st.session_state.current_id != conv_id:
        return
    if not st.session_state.conversations:
        conv = _blank_conversation()
        st.session_state.conversations.append(conv)
        _save_conversation(conv)
    st.session_state.current_id = st.session_state.conversations[0]["id"]
    _save_current_id(st.session_state.current_id)


def _promote(conv):
    """把刚更新过的对话挪到内存列表最前面，和数据库按更新时间倒序一致。

    只改 session_state 里的顺序，不写数据库。排序持久化靠 _save_conversation
    刷新 updated_time，下次从库加载时自然排到第一位。

    参数:
        conv: 已经在 st.session_state.conversations 里的那一段。
    """
    conversations = st.session_state.conversations
    # 先摘掉再插到开头，避免列表里出现两份同一段对话
    conversations.remove(conv)
    conversations.insert(0, conv)


def _history_groups(conversations):
    """按 updated_time 分组：今天、昨天、七天内（2～7 天前）、更早。

    _load_conversations 已按更新从新到旧排列，组内不用再排。
    updated_time 格式是 "%Y-%m-%d %H:%M:%S"，取日期与当天算相差天数。

    返回:
        list[tuple[str, list[dict]]]: [(分组标题, 对话列表), ...]，空组不出现。
    """
    today = datetime.now().date()
    groups = {"今天": [], "昨天": [], "七天内": [], "更早": []}
    for conv in conversations:
        day_str = (conv.get("updated_time") or "")[:10]
        try:
            conv_day = datetime.strptime(day_str, "%Y-%m-%d").date()
        except ValueError:
            groups["更早"].append(conv)
            continue
        delta = (today - conv_day).days
        if delta == 0:
            groups["今天"].append(conv)
        elif delta == 1:
            groups["昨天"].append(conv)
        elif delta <= 7:
            groups["七天内"].append(conv)
        else:
            groups["更早"].append(conv)
    return [(name, items) for name, items in groups.items() if items]


CITE_PREFIX = "参考资料："


def _split_citation(content):
    """把回答拆成 (正文, 参考资料列表)。

    rag 侧把来源拼在末尾，格式是「正文\\n参考资料：a.pdf、b.pdf」。
    这里按最后一个「参考资料：」切开，正文照常渲染，来源单独成一行。
    没带来源时返回 (原文, [])。
    """
    text = content or ""
    index = text.rfind("\n" + CITE_PREFIX)
    if index < 0:
        return text, []
    body = text[:index].rstrip()
    cited = text[index + 1 + len(CITE_PREFIX):].strip()
    files = [name.strip() for name in cited.split("、") if name.strip()]
    return body, files


def _progress_record(state):
    """留下能重画进度面板的字段。回答结束后默认折叠，点开再看过程。"""
    if not state or not state.get("logs"):
        return None
    return {
        "macro_step": int(state.get("macro_step") or 3),
        "progress_pct": int(state.get("progress_pct") or 100),
        "done": True,
        "failed": bool(state.get("failed")),
        "logs": state.get("logs") or [],
        "total_sec": state.get("total_sec"),
    }


def _render_answer(content, key="answer_bubble", progress=None, boxed=True):
    """助手回答一律画成同一张卡片。

    没有参考资料时只画正文，不出现横线和「参考资料」行。
    有一份或多份时，横线下面每个文件名各占一个标签，放不下就换行，
    不会把多个文件名粘成一串从中间断开。
    只有来源、没有正文时不画横线。
    boxed 为假时不再套一层容器，调用方已经打开了带边框的卡片。
    """
    body, files = _split_citation(content)
    if not body and not files and not progress:
        return

    def draw():
        if progress:
            # 进度放在正文上面，默认折叠，点开再看过程
            # 回答已经结束，进度收成一行，点开才展开，不再整块消失
            with st.container(key=f"prog_{key}"):
                slot = st.empty()
                slot.html(
                    build_rag_progress_html(progress, collapsed=True),
                    unsafe_allow_javascript=True,
                )
        if body:
            st.markdown(body)
        if not files:
            return
        icon = (
            '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" '
            'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
            'stroke-linejoin="round" aria-hidden="true">'
            '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>'
            '<path d="M14 2v6h6"/></svg>'
        )
        chips = "".join(
            f'<span class="kb-cite-file">{html.escape(name)}</span>' for name in files
        )
        solo = "" if body else " kb-cite-solo"
        st.markdown(
            f'<div class="kb-cite{solo}">'
            f'<span class="kb-cite-label">{icon}参考资料：</span>'
            f'<span class="kb-cite-files">{chips}</span></div>',
            unsafe_allow_html=True,
        )

    if boxed:
        with st.container(key=key):
            draw()
    else:
        draw()


def _render_messages(messages):
    """把一段对话里已经有的消息画成聊天气泡。

    role 为 user 或 assistant，对应 Streamlit 左右两种气泡。
    内容按 Markdown 显示。这里不发请求，只回放内存或数据库里存好的文本。
    failed 为真时不是普通回答，而是存下来的错误记录，画成错误卡片。

    参数:
        messages: [{"role": "user"|"assistant", "content": str}, ...]。
    """
    for index, message in enumerate(messages):
        # role 为 user 或 assistant，决定气泡在右还是在左
        with st.chat_message(message["role"]):
            if message.get("failed"):
                # 这一轮报错了，画成卡片比塞进 Markdown 更好读。
                # 必须用 st.empty().html()，不能用 st.html()：后者不应用页面级 CSS，
                # 卡片会退化成裸文本（边框、折叠都丢）。进度面板也是同一个原因用的 .html()。
                # 容器 key 带序号，一段对话里出现多个失败轮次才不会撞键。
                with st.container(key=f"error_card_{index}"):
                    card = st.empty()
                    card.html(
                        build_error_card_from_record(message),
                        unsafe_allow_javascript=True,
                    )
            elif message["role"] == "assistant":
                # 有来源就在卡片里用横线隔开；没有来源只留正文卡片
                _render_answer(
                    message["content"],
                    key=f"answer_{index}",
                    progress=message.get("progress"),
                )
            else:
                st.markdown(message["content"])


def _install_history_menu():
    """在历史按钮上挂右键菜单。点「删除」会点中对应的隐藏按钮，从而走数据库删除。"""
    st.html(
        """
        <script>
        (() => {
          if (window.__histMenuInstalled) return;
          window.__histMenuInstalled = true;
          const menu = document.createElement("div");
          menu.id = "hist-menu";
          menu.hidden = true;
          const item = document.createElement("button");
          item.type = "button";
          item.textContent = "删除";
          menu.appendChild(item);
          document.body.appendChild(menu);
          let targetId = "";
          const hide = () => { menu.hidden = true; };
          document.addEventListener("click", hide);
          document.addEventListener("keydown", (event) => {
            if (event.key === "Escape") hide();
          });
          document.addEventListener("scroll", hide, true);
          document.addEventListener("contextmenu", (event) => {
            const button = event.target.closest?.('[data-testid="stButton"]');
            const history = button && button.closest(".st-key-history");
            const keyed = history && button.closest('[class*="st-key-conv-"]');
            if (!keyed) return;
            event.preventDefault();
            const cls = [...keyed.classList].find((name) => name.startsWith("st-key-conv-"));
            targetId = cls.slice("st-key-conv-".length);
            menu.hidden = false;
            menu.style.left = event.clientX + "px";
            menu.style.top = event.clientY + "px";
          });
          item.addEventListener("click", (event) => {
            event.stopPropagation();
            hide();
            const del = document.querySelector(".st-key-del-" + CSS.escape(targetId) + " button");
            if (del) del.click();
          });
        })();
        </script>
        """,
        width="content",
        unsafe_allow_javascript=True,
    )


def _install_chat_pin():
    """往页面注入一段脚本，让右侧消息区在需要时自己滚到最底部。

    真正可滚动的是 chat_pane 里 overflow-y 为 auto 的那层布局容器，不是整个页面。
    脚本包在立即执行函数里：经典 script 标签的顶层 return 会直接语法错误，后面全不执行。
    window.__chatPinInstalled 保证多次重跑只装一个定时器。定时器每 200 毫秒看一次
    window.__forcePin，为真就把 scrollTop 拉到 scrollHeight。
    用户向上滚轮时清掉这个标记，不再把视口拽回去；程序自己设置的滚动不取消标记。
    注入的 html 容器被样式藏起来，不占消息区高度。
    """
    st.html(
        """
        <script>
        // 必须包在立即执行函数里，顶层 return 会让整段脚本语法错误
        (() => {
          // 页面每次重跑都会再注入这段脚本，定时器只装一次
          if (window.__chatPinInstalled) return;
          window.__chatPinInstalled = true;
          const scroller = () => {
            const pane = document.querySelector(".st-key-chat_pane");
            if (!pane) return null;
            // 真正滚动的是 overflow-y 为 auto 的布局层，找不到就用第三个子节点
            return [...pane.querySelectorAll('[data-testid="stLayoutWrapper"]')]
              .find((el) => getComputedStyle(el).overflowY === "auto")
              || pane.children[2];
          };
          setInterval(() => {
            const box = scroller();
            // __forcePin 为假时不跟到底部，留给用户自己翻上面的消息
            if (!box || !window.__forcePin) return;
            if (!box.__pinBound) {
              box.__pinBound = true;
              // 只在向上滚轮时取消贴底，程序设置 scrollTop 不当作用户离开底部
              box.addEventListener("wheel", (event) => {
                if (event.deltaY < 0) window.__forcePin = false;
              }, {passive: true});
            }
            box.scrollTop = box.scrollHeight;
          }, 200);
        })();
        </script>
        """,
        width="content",
        unsafe_allow_javascript=True,
    )


def _pin_chat_to_bottom():
    """打开自动贴底。发出消息后、以及回答完成重新渲染后各调用一次。

    只把 window.__forcePin 设为真，真正滚动由 _install_chat_pin 里的定时器完成。
    回答生成要几秒，定时器会在这段时间里持续把新出现的内容拉进视野。
    """
    # 只打开标记，滚动由上面的定时器执行；回答生成的几秒里会一直贴住底部
    st.html(
        "<script>(() => { window.__forcePin = true; })();</script>",
        width="content",
        unsafe_allow_javascript=True,
    )


# 每次重跑先保证内存里有对话列表；已有则不会重新读库
def _mask_secret(value):
    """密钥只露出头尾，中间用星号盖住。空值表示还没配置。"""
    text = (value or "").strip()
    if not text:
        return ""
    if len(text) <= 8:
        return text[:1] + "****" + text[-1:]
    return text[:4] + "****" + text[-4:]


def _show_settings():
    """设置单独一页：左边选栏目，右边只显示这一栏的内容。"""
    _render_ingest_progress()
    section = st.session_state.setdefault("settings_section", "library")
    with st.container(key="settings_topbar"):
        if st.button("←", key="settings-back", help="返回对话"):
            st.session_state.page = "chat"
            st.rerun()
    with st.container(key="settings_page"):
        nav, body = st.columns([1, 3], gap="medium")
        with nav:
            with st.container(key="settings_nav"):
                st.markdown("### 设置")
                # 三个栏目。当前栏目用主色，点一下只换右边。
                for key, label in (
                    ("library", "文献库"),
                    ("params", "参数"),
                    ("keys", "密钥"),
                ):
                    if st.button(
                        label,
                        key=f"settings-tab-{key}",
                        width="stretch",
                        type="primary" if section == key else "secondary",
                    ):
                        st.session_state.settings_section = key
                        st.rerun()
        with body:
            with st.container(key="settings_body"):
                if section == "library":
                    _show_library_settings()
                elif section == "params":
                    _show_param_settings()
                else:
                    _show_key_settings()


def _show_library_settings():
    """文献库：标题在左，上传和解析收成同一行的两个按钮。"""
    with st.container(key="library_head"):
        title_col, actions_col = st.columns([2, 1], gap="small")
        with title_col:
            st.markdown("#### 文献库")
        with actions_col:
            with st.container(key="library_actions"):
                upload_col, parse_col = st.columns(2, gap="small")
                with upload_col:
                    uploaded_files = st.file_uploader(
                        "上传文件",
                        type=["txt", "pdf", "docx"],
                        accept_multiple_files=True,
                        label_visibility="collapsed",
                    )
                with parse_col:
                    parse_clicked = st.button(
                        "解析并入库",
                        type="primary",
                        icon=":material/database_upload:",
                        disabled=_ingest_is_running(),
                    )
    if parse_clicked:
        if not uploaded_files:
            st.warning("请先选择 txt、pdf 或 docx 文件")
        elif _ingest_is_running():
            st.warning("已有文献正在后台解析，请稍候再提交新任务")
        else:
            _start_background_ingest(uploaded_files)

    st.markdown("##### 已入库")
    documents = list_documents()
    if not documents:
        st.caption("还没有资料")
        return
    for doc in documents:
        with st.expander(
            f"{doc['source']} · {doc['chunk_count']} 段",
            icon=":material/description:",
        ):
            st.caption(f"入库时间：{doc['create_time']}")
            if st.button(
                "删除这份资料",
                key=f"del-doc-{doc['source']}",
                type="secondary",
            ):
                conn = sqlite3.connect(sqlite_path)
                try:
                    conn.execute(
                        "DELETE FROM documents WHERE source = ?",
                        (doc["source"],),
                    )
                    conn.commit()
                finally:
                    conn.close()
                st.success(f"已删除 {doc['source']}")
                st.rerun()


def _show_param_settings():
    """参数：四个检索相关数值，和保存按钮放在同一屏。"""
    st.markdown("#### 参数")
    st.caption("这些值目前写在 config_data.py 里，保存按钮还不能写回文件。")
    retrieve_k = st.number_input(
        "召回段数 retrieve_k",
        min_value=1,
        max_value=20,
        value=10,
        help="向量检索先召回多少段，再交给重排。",
    )
    rerank_k = st.number_input(
        "重排保留 rerank_k",
        min_value=1,
        max_value=10,
        value=3,
        help="重排后留几段给模型当证据。",
    )
    rerank_score_min = st.number_input(
        "重排阈值 rerank_score_min",
        min_value=0.0,
        max_value=1.0,
        value=0.35,
        step=0.05,
        format="%.2f",
        help="低于这个分数的片段会被刷掉。",
    )
    chunk_size = st.number_input(
        "切块长度 chunk_size",
        min_value=100,
        max_value=1000,
        value=300,
        step=50,
        help="正文的切块字数。改动会清空旧向量并重建索引。",
    )
    if st.button("保存修改", type="primary"):
        st.warning(
            f"还不能写入配置。当前填写的是 retrieve_k={retrieve_k}，"
            f"rerank_k={rerank_k}，rerank_score_min={rerank_score_min}，"
            f"chunk_size={chunk_size}。"
        )


def _show_key_settings():
    """密钥页。已配置的只显示头尾，中间打码，页面上看不到完整密钥。"""
    from config_data import qianfan_api_key, siliconflow_api_key

    st.markdown("#### 密钥")
    st.caption("中间几位已打码。完整密钥仍只放在 .env 里，这里不能改。")
    rows = (
        ("硅基流动", "SILICONFLOW_API_KEY", siliconflow_api_key, "对话、嵌入和重排都用它。"),
        ("千帆", "QIANFAN_ACCESS_TOKEN", qianfan_api_key, "没配的话，判断要联网之后也查不了网页。"),
    )
    for name, env_name, value, note in rows:
        masked = _mask_secret(value)
        st.markdown(f"**{name}** `{env_name}`")
        if masked:
            st.code(masked, language=None)
            st.caption("已配置。" + note)
        else:
            st.code("未配置", language=None)
            st.caption(note)


if st.session_state.get('page') == 'settings':
    # 离开对话页。不再画左栏和聊天，整屏只剩设置。
    _show_settings()
    st.stop()

_ensure_state()
_render_ingest_progress()

# 左栏只有对话：新对话、按天分组的历史、底部设置。
# 上传、解析、已入库、检索参数都放进设置页，和聊天界面分开。
left, right = st.columns([1, 2.6], gap="small")

with left:
    with st.container(key="left_pane"):
        if st.button("新对话", width="stretch"):
            _start_new()
            st.session_state.page = "chat"
        with st.container(key="history"):
            groups = _history_groups(st.session_state.conversations)
            for group_name, convs in groups:
                st.caption(group_name)
                for conv in convs:
                    selected = conv["id"] == st.session_state.current_id
                    if st.button(
                        conv["title"],
                        key=f"conv-{conv['id']}",
                        width="stretch",
                        # 当前这段用主色，其余用次要按钮
                        type="primary" if selected else "secondary",
                    ):
                        st.session_state.current_id = conv["id"]
                        # 选中项写入库，刷新后还停在这一段
                        _save_current_id(conv["id"])
                        st.session_state.page = "chat"
                    if st.button("删除", key=f"del-{conv['id']}"):
                        _delete_conversation(conv["id"])
                        st.rerun()
        if st.button("设置", width="stretch", icon=":material/settings:"):
            st.session_state.page = "settings"
            st.rerun()

current = _current()

with right:
    with st.container(key="chat_pane"):
        st.markdown("### 知识库助手")
        # 消息容器先建出来，内容放在下面的 with message_box 里画
        message_box = st.container(key="messages")
        # 开关在输入框正上方，默认打开。这个页面主要是问已入库文献。
        # 关掉后不查本地文献，联网仍然可用。状态放在 session_state["use_rag"]，重跑不会丢。
        with st.container(key="rag_switch"):
            use_rag = st.toggle(
                "文献查询",
                value=True,
                key="use_rag",
                help="打开后按已入库文献检索再回答。关闭后不查本地文献，仍可联网；联网没有结果时由模型直接回答。",
            )
        # 输入框放在开关后面，样式把它固定在右侧底部
        prompt = st.chat_input("今天想问点什么 ✨")
        # 每次重跑都注入贴底脚本和历史右键菜单；脚本内部会保证只装一次
        _install_chat_pin()
        _install_history_menu()

    with message_box:
        # 还没消息、这一轮也没输入时，给一句空状态提示
        if not current["messages"] and not prompt:
            st.caption("从这里开始提问。")
        # 先回放已经保存的消息，新的一句画在它们下面
        _render_messages(current["messages"])
        if prompt:
            # 这段对话的第一条用户消息用来当左侧标题
            if not any(item["role"] == "user" for item in current["messages"]):
                current["title"] = _title_from(prompt)
            current["messages"].append({"role": "user", "content": prompt})
            # 回答还没出来先落库，中途刷新也不会丢掉刚发的问题
            _save_conversation(current)
            _save_current_id(current["id"])
            with st.chat_message("user"):
                st.markdown(prompt)
            # 检索要几秒，先打开贴底，生成过程中视口跟着往下走
            _pin_chat_to_bottom()
            with st.chat_message("assistant"):
                # 进度和正文放进同一个 answer_ 容器，边框才能包住整条回复
                with st.container(key="answer_live"):
                    progress_slot = st.empty()
                    # 先把进度面板画出来，再去加载模型和检索。
                    # 否则这几秒里助手气泡是空的，只剩一个头像。
                    push_progress(
                        progress_slot,
                        {
                            "macro_step": 1,
                            "progress_pct": 8,
                            "done": False,
                            "failed": False,
                            "logs": [
                                {
                                    "title": "正在接收问题...",
                                    "detail": "准备连接并处理当前问题。",
                                    "status": "active",
                                }
                            ],
                        },
                    )
                    # 只把当前这句交给模型。带 failed 标记的是上一轮的报错卡片，
                    # 那不是模型的回答，塞进历史会让它接着聊 401。
                    history = [
                        m for m in current["messages"][:-1] if not m.get("failed")
                    ]
                    # 记下最后一次上报的状态，失败时从里面取出断在哪一步
                    last_state = {}

                    def _on_rag_progress(state):
                        last_state.clear()
                        last_state.update(state)
                        push_progress(progress_slot, state)

                    # 失败也要收尾：rag 侧会推一份 failed 状态把秒表停掉，
                    # 这里再把它画成一张错误卡片，而不是让异常抛成整屏堆栈。
                    try:
                        # use_rag 来自输入框上方的开关。False 时不查本地文献，联网仍会走。
                        answer = get_rag_service().ask(
                            prompt,
                            history,
                            on_progress=_on_rag_progress,
                            use_rag=use_rag,
                        )
                    except Exception as exc:
                        # 找出中断时正在做的那一步，写进错误记录，回放时还能看见断在哪。
                        # 跳过 rag 自己追加的「本轮中断」汇总行，那条不是真正的步骤。
                        stage = ""
                        for entry in reversed(last_state.get("logs") or []):
                            title = entry.get("title", "")
                            if entry.get("status") == "failed" and title != "本轮中断":
                                stage = title
                                break
                        # 把失败也写进这段对话。这样下一次 rerun 时错误卡片还在，
                        # 用户消息也不会因为停在这里被画两遍。
                        current["messages"].append(
                            {"role": "assistant", **error_record(exc, stage)}
                        )
                        _promote(current)
                        _save_conversation(current)
                        _save_current_id(current["id"])
                        st.session_state.pin_chat = True
                        st.rerun()
                    # 不要先清空进度再整页重跑。清空会让面板消失一拍，重跑时正文才出现。
                    # 进度和正文都留在这张有边框的卡片里。
                    record = _progress_record(last_state)
                    if record:
                        progress_slot.html(
                            build_rag_progress_html(record, collapsed=True),
                            unsafe_allow_javascript=True,
                        )
                    _render_answer(answer, key="answer_live", boxed=False)
            current["messages"].append(
                {
                    "role": "assistant",
                    "content": answer,
                    "progress": record,
                }
            )
            # 刚聊过的这段挪到历史列表最前。不在这里 rerun，避免进度和正文之间闪一下空白。
            _promote(current)
            _save_conversation(current)
            _save_current_id(current["id"])
            _pin_chat_to_bottom()
        elif st.session_state.pop("pin_chat", False):
            # 回答已经画进历史气泡后，再贴一次底，然后清掉标记
            _pin_chat_to_bottom()
