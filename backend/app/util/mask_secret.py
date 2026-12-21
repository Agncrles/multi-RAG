def mask_secret(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    if len(text) <= 8:
        return text[:1] + "****" + text[-1:]
    return text[:4] + "****" + text[-4:]