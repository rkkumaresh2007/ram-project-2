"""Offline, non-executing website snapshot analysis for CyberPatrol AI Phase 4."""
from __future__ import annotations
from bs4 import BeautifulSoup
from urllib.parse import urlparse
import re

SUSPICIOUS_TERMS = {
    "credential_request": ["password", "otp", "one-time password", "login", "sign in", "verify your account"],
    "urgency_language": ["urgent", "immediately", "account suspended", "act now", "within 24 hours"],
    "payment_language": ["upi", "payment", "refund", "bank transfer", "wallet", "pay now"],
    "impersonation_language": ["customer support", "official support", "government", "police", "bank"],
}


def analyze_html_snapshot(submitted_url: str, html: str) -> dict:
    """Analyze supplied HTML text only. Does not fetch URLs or execute JavaScript."""
    if len(html.encode("utf-8")) > 1_000_000:
        raise ValueError("HTML snapshot exceeds 1 MB.")
    parsed = urlparse(submitted_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("A valid http:// or https:// URL is required.")

    soup = BeautifulSoup(html, "html.parser")
    for node in soup(["script", "style", "noscript", "template"]):
        node.decompose()
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    text = " ".join(soup.stripped_strings)
    text_lower = text.lower()
    forms = soup.find_all("form")
    password_inputs = soup.find_all("input", attrs={"type": re.compile("^password$", re.I)})
    otp_terms = [term for term in ["otp", "one-time password", "verification code"] if term in text_lower]
    external_links = []
    for anchor in soup.find_all("a", href=True):
        href = anchor.get("href", "").strip()
        target = urlparse(href)
        if target.scheme in {"http", "https"} and target.hostname and target.hostname.lower() != parsed.hostname.lower():
            external_links.append(target.hostname.lower())
    external_hosts = sorted(set(external_links))[:100]

    signals = []
    for category, terms in SUSPICIOUS_TERMS.items():
        matches = sorted({term for term in terms if term in text_lower})
        if matches:
            signals.append({"category": category, "matched_terms": matches})
    if password_inputs:
        signals.append({"category": "password_input_present", "count": len(password_inputs)})
    if otp_terms:
        signals.append({"category": "otp_language_present", "matched_terms": otp_terms})

    # A signal count is descriptive only; it is not a probability or a verdict.
    return {
        "submitted_url": submitted_url,
        "domain": parsed.hostname.lower(),
        "page_title": title[:300],
        "form_count": len(forms),
        "password_input_count": len(password_inputs),
        "external_link_hosts": external_hosts,
        "signals": signals,
        "signal_count": len(signals),
        "analysis_mode": "OFFLINE_HTML_SNAPSHOT",
        "assessment": "REVIEW_REQUIRED" if signals else "UNASSESSED",
        "limitations": [
            "HTML snapshot only; no live website was fetched.",
            "JavaScript was not executed and dynamic content may be absent.",
            "Signals are leads for human review, not proof of phishing or criminality.",
        ],
    }
