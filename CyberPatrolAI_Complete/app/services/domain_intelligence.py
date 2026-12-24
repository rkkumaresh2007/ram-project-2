"""Passive domain enrichment. No port scans, crawling, exploitation or form submission."""
from __future__ import annotations

import ipaddress
import json
import socket
from datetime import datetime, timezone
from urllib.parse import urlsplit

import requests

USER_AGENT = "CyberPatrolAI-ResearchPrototype/0.3 (passive metadata only)"
TIMEOUT_SECONDS = 5


def normalize_domain(value: str) -> str:
    candidate = (value or "").strip().lower().rstrip(".")
    if "://" in candidate:
        candidate = urlsplit(candidate).hostname or ""
    else:
        candidate = candidate.split("/", 1)[0].split(":", 1)[0]
    candidate = candidate.encode("idna").decode("ascii")
    if not candidate or len(candidate) > 253 or "." not in candidate:
        raise ValueError("A fully qualified domain name is required.")
    try:
        ipaddress.ip_address(candidate)
        raise ValueError("The supplied indicator is an IP address, not a domain.")
    except ValueError as exc:
        if str(exc).startswith("The supplied"):
            raise
    labels = candidate.split(".")
    if any(not label or len(label) > 63 or label.startswith("-") or label.endswith("-")
           or not all(ch.isalnum() or ch == "-" for ch in label) for label in labels):
        raise ValueError("Domain format is invalid.")
    return candidate


def lookup_dns(domain: str) -> dict:
    """Resolve A/AAAA records using the host's configured resolver."""
    try:
        results = socket.getaddrinfo(domain, None, type=socket.SOCK_STREAM)
        addresses = sorted({item[4][0] for item in results})
        return {"status": "SUCCESS", "addresses": addresses,
                "note": "Resolver response only; an IP address does not establish ownership or maliciousness."}
    except socket.gaierror as exc:
        return {"status": "NO_RESULT", "addresses": [], "note": f"DNS lookup returned no address ({exc.__class__.__name__})."}
    except (TimeoutError, OSError) as exc:
        return {"status": "ERROR", "addresses": [], "note": f"DNS lookup failed ({exc.__class__.__name__})."}


def lookup_rdap(domain: str) -> dict:
    """Query the public RDAP bootstrap service for registration metadata."""
    try:
        response = requests.get(
            f"https://rdap.org/domain/{domain}",
            headers={"Accept": "application/rdap+json", "User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        )
        if response.status_code == 404:
            return {"status": "NO_RESULT", "note": "RDAP record not found."}
        response.raise_for_status()
        payload = response.json()
        events = payload.get("events") or []
        nameservers = sorted({ns.get("ldhName", "").lower().rstrip(".") for ns in payload.get("nameservers", []) if ns.get("ldhName")})
        entities = []
        for entity in payload.get("entities") or []:
            roles = entity.get("roles") or []
            if roles:
                entities.append({"roles": roles})
        return {
            "status": "SUCCESS",
            "handle": payload.get("handle"),
            "ldh_name": payload.get("ldhName"),
            "nameservers": nameservers,
            "events": [{"action": e.get("eventAction"), "date": e.get("eventDate")} for e in events if e.get("eventAction")],
            "entity_roles": entities,
            "note": "RDAP metadata may be privacy-redacted, delayed or inaccurate; it is not proof of control or wrongdoing.",
        }
    except requests.RequestException as exc:
        return {"status": "ERROR", "note": f"RDAP request failed ({exc.__class__.__name__})."}
    except (ValueError, TypeError):
        return {"status": "ERROR", "note": "RDAP response was not valid JSON metadata."}


def build_domain_observation(domain: str, allow_public_lookups: bool = False) -> dict:
    domain = normalize_domain(domain)
    observed_at = datetime.now(timezone.utc).isoformat()
    if not allow_public_lookups:
        return {
            "domain": domain, "observed_at": observed_at, "lookup_mode": "LOCAL_ONLY",
            "dns": {"status": "SKIPPED", "addresses": [], "note": "Public lookups were not enabled for this request."},
            "rdap": {"status": "SKIPPED", "note": "Public lookups were not enabled for this request."},
            "assessment": "UNASSESSED",
        }
    dns = lookup_dns(domain)
    rdap = lookup_rdap(domain)
    return {
        "domain": domain, "observed_at": observed_at, "lookup_mode": "PASSIVE_PUBLIC_METADATA",
        "dns": dns, "rdap": rdap, "assessment": "UNASSESSED",
    }


def save_observation(indicator_id: int, observation: dict) -> int:
    from app.database import get_connection
    with get_connection() as conn:
        cursor = conn.execute(
            """INSERT INTO domain_observations
            (indicator_id, domain, observed_at, lookup_mode, dns_json, rdap_json, assessment)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (indicator_id, observation["domain"], observation["observed_at"], observation["lookup_mode"],
             json.dumps(observation["dns"], sort_keys=True), json.dumps(observation["rdap"], sort_keys=True),
             observation["assessment"]),
        )
        return int(cursor.lastrowid)


def get_observations(indicator_id: int) -> list[dict]:
    from app.database import get_connection
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM domain_observations WHERE indicator_id=? ORDER BY id DESC", (indicator_id,)
        ).fetchall()
    return [{"id": row["id"], "indicator_id": row["indicator_id"], "domain": row["domain"],
             "observed_at": row["observed_at"], "lookup_mode": row["lookup_mode"],
             "dns": json.loads(row["dns_json"]), "rdap": json.loads(row["rdap_json"]),
             "assessment": row["assessment"]} for row in rows]
