"""SSE 问答失败时写入对话记录的错误结构。"""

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
        (
            "rate limit",
            "429",
            "too many requests",
        ),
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
    错误卡片在刷新和切换对话之后都还在。
    stage 是中断时正在做的那一步（例如「正在检索向量索引...」），
    有了它，回放时仍能看出这一轮断在哪。
    """
    title, detail = _explain_error(exc)
    raw = (str(exc).strip() or "（没有更多信息）").split("\n")[0][:400]
    return {
        "failed": True,
        "title": title,
        "content": detail,
        "detail": detail,
        "stage": stage,
        "exc_name": type(exc).__name__,
        "raw": raw,
    }