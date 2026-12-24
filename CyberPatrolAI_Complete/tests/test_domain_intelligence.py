from unittest.mock import patch

import pytest

from app.services.domain_intelligence import (
    build_domain_observation, normalize_domain,
)


def test_normalize_domain_and_url():
    assert normalize_domain("HTTPS://WWW.Example.test/login") == "www.example.test"
    assert normalize_domain("Example.test.") == "example.test"


def test_reject_ip_and_invalid_domain():
    with pytest.raises(ValueError):
        normalize_domain("127.0.0.1")
    with pytest.raises(ValueError):
        normalize_domain("not a domain")


def test_local_only_does_not_call_public_services():
    with patch("app.services.domain_intelligence.lookup_dns") as dns, \
         patch("app.services.domain_intelligence.lookup_rdap") as rdap:
        result = build_domain_observation("example.test", allow_public_lookups=False)
    dns.assert_not_called()
    rdap.assert_not_called()
    assert result["lookup_mode"] == "LOCAL_ONLY"
    assert result["assessment"] == "UNASSESSED"


def test_public_lookup_mode_calls_passive_sources():
    with patch("app.services.domain_intelligence.lookup_dns", return_value={"status": "SUCCESS", "addresses": ["192.0.2.10"]}) as dns, \
         patch("app.services.domain_intelligence.lookup_rdap", return_value={"status": "NO_RESULT"}) as rdap:
        result = build_domain_observation("example.test", allow_public_lookups=True)
    dns.assert_called_once_with("example.test")
    rdap.assert_called_once_with("example.test")
    assert result["lookup_mode"] == "PASSIVE_PUBLIC_METADATA"
    assert result["assessment"] == "UNASSESSED"
