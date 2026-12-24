import re
from urllib.parse import urlparse

# Deliberately conservative patterns. These identify candidates; they do not
# determine whether an indicator is malicious.
PATTERNS = {
    "url": re.compile(r"(?i)\bhttps?://[^\s<>'\"`]+"),
    "bare_domain": re.compile(r"(?i)\b(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:com|net|org|in|co|io|test|example|gov|edu|info|biz)\b"),
    "email": re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"),
    "upi_id": re.compile(r"(?i)\b[A-Z0-9._-]{2,}@[A-Z]{2,}\b"),
    "phone": re.compile(r"(?<!\w)(?:\+?91[-\s]?)?[6-9]\d{9}(?!\w)"),
    "instagram_handle": re.compile(r"(?i)(?:instagram(?:\.com)?\s*[:/]?\s*)@([A-Z0-9._]{1,30})"),
    "telegram_handle": re.compile(r"(?i)(?:telegram(?:\s+(?:username|handle|channel))?\s*[:/]?\s*)@([A-Z0-9_]{5,32})"),
    "whatsapp_link": re.compile(r"(?i)\bhttps?://(?:www\.)?(?:wa\.me|api\.whatsapp\.com)/[^\s<>'\"`]+"),
    "payment_link": re.compile(r"(?i)\bhttps?://[^\s<>'\"`]*(?:pay|payment|checkout|upi)[^\s<>'\"`]*"),
    "facebook_url": re.compile(r"(?i)\bhttps?://(?:www\.)?facebook\.com/[^\s<>'\"`]+"),
}

def clean_candidate(value: str) -> str:
    return value.strip().rstrip(".,;:!?)]}")

def extract_indicators(text: str) -> list[dict]:
    found = []
    seen = set()

    def add(kind, raw, method="REGEX"):
        raw = clean_candidate(raw)
        if not raw:
            return
        normalized = normalize(kind, raw)
        key = (kind, normalized)
        if normalized and key not in seen:
            seen.add(key)
            found.append({
                "indicator_type": kind,
                "raw_value": raw,
                "normalized_value": normalized,
                "validation_status": "VALIDATED",
                "extraction_method": method,
            })

    # Extract explicit links first.
    for match in PATTERNS["url"].finditer(text):
        raw = clean_candidate(match.group(0))
        add("url", raw)
        try:
            host = (urlparse(raw).hostname or "").lower()
            if host:
                add("domain", host)
        except ValueError:
            pass

    for match in PATTERNS["bare_domain"].finditer(text):
        add("domain", match.group(0))

    for kind in ("whatsapp_link", "payment_link", "facebook_url"):
        for match in PATTERNS[kind].finditer(text):
            add(kind, match.group(0))

    for kind in ("email", "upi_id", "phone"):
        for match in PATTERNS[kind].finditer(text):
            value = match.group(0)
            # Email is not also emitted as UPI; UPI-like values require no dot suffix.
            if kind == "upi_id" and "." in value.split("@")[-1]:
                continue
            add(kind, value)

    for match in PATTERNS["instagram_handle"].finditer(text):
        add("instagram_handle", "@" + match.group(1))
    for match in PATTERNS["telegram_handle"].finditer(text):
        add("telegram_handle", "@" + match.group(1))

    return found

def normalize(kind: str, value: str) -> str:
    value = clean_candidate(value)
    if kind in {"url", "whatsapp_link", "payment_link", "facebook_url"}:
        return value.rstrip("/").lower()
    if kind in {"domain", "email", "upi_id", "instagram_handle", "telegram_handle"}:
        return value.lower()
    if kind == "phone":
        digits = re.sub(r"\D", "", value)
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        return digits
    return value.strip().lower()
