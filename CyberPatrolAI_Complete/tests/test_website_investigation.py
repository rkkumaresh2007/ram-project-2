import pytest
from app.services.website_investigation import analyze_html_snapshot


def test_detects_review_signals_without_fetching():
    html = '''<html><head><title>Account verification</title></head><body>
    <p>Urgent: verify your account immediately. Enter your OTP to avoid account suspended.</p>
    <form><input type="password"></form><a href="https://other.example/path">support</a>
    <script>document.body.innerHTML = 'ignored password';</script>
    </body></html>'''
    result = analyze_html_snapshot("https://demo.example/login", html)
    assert result["page_title"] == "Account verification"
    assert result["password_input_count"] == 1
    assert result["assessment"] == "REVIEW_REQUIRED"
    assert "other.example" in result["external_link_hosts"]
    assert result["analysis_mode"] == "OFFLINE_HTML_SNAPSHOT"


def test_clean_snapshot_remains_unassessed():
    result = analyze_html_snapshot("https://demo.example/", "<html><title>Welcome</title><p>Hello.</p></html>")
    assert result["assessment"] == "UNASSESSED"
    assert result["signal_count"] == 0


@pytest.mark.parametrize("url", ["javascript:alert(1)", "file:///etc/passwd", "not-a-url"])
def test_rejects_non_http_urls(url):
    with pytest.raises(ValueError):
        analyze_html_snapshot(url, "<p>x</p>")


def test_rejects_oversized_html():
    with pytest.raises(ValueError):
        analyze_html_snapshot("https://demo.example", "x" * 1_000_001)
