\
import re
from difflib import SequenceMatcher
from collections import defaultdict
from app.database import get_connection

DOMAIN_TYPES = {"domain"}
REPEATED_TYPES = {"domain", "url", "upi_id", "payment_link", "phone", "email", "telegram_handle", "instagram_handle", "facebook_url", "whatsapp_link"}


def _domain_parts(value: str):
    value = value.lower().strip().rstrip(".")
    if "://" in value:
        from urllib.parse import urlparse
        value = urlparse(value).hostname or value
    value = value.split(":", 1)[0]
    labels = value.split(".")
    if len(labels) < 2:
        return None, None
    # This intentionally uses a conservative heuristic, not a full public-suffix database.
    return ".".join(labels[:-1]), labels[-1]


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def run_correlations(similarity_threshold: float = 0.84) -> dict:
    """Correlate stored indicators only. No external lookups or active probing."""
    with get_connection() as conn:
        indicators = conn.execute("""
            SELECT i.id, i.indicator_type, i.normalized_value,
                   COUNT(DISTINCT ci.complaint_id) AS complaint_count,
                   GROUP_CONCAT(DISTINCT c.complaint_id) AS complaint_ids
            FROM indicators i
            LEFT JOIN complaint_indicators ci ON ci.indicator_id=i.id
            LEFT JOIN complaints c ON c.id=ci.complaint_id
            GROUP BY i.id ORDER BY i.indicator_type, i.normalized_value
        """).fetchall()
        rows = [dict(r) for r in indicators]
        # Rebuild findings to make the run deterministic and idempotent.
        conn.execute("DELETE FROM correlation_findings")
        findings = []
        by_type = defaultdict(list)
        for item in rows:
            by_type[item["indicator_type"]].append(item)

        # Exact repeats are represented by complaint_count > 1 and do not require
        # duplicate indicator rows (the schema intentionally deduplicates indicators).
        for item in rows:
            if item["indicator_type"] in REPEATED_TYPES and item["complaint_count"] > 1:
                findings.append({
                    "source_indicator_id": item["id"],
                    "related_indicator_id": item["id"],
                    "relation_type": "REPEATED_ACROSS_COMPLAINTS",
                    "similarity_score": 1.0,
                    "explanation": f"Same normalized indicator appears in {item['complaint_count']} complaints: {item['complaint_ids']}"
                })

        domains = by_type.get("domain", [])
        for idx, left in enumerate(domains):
            for right in domains[idx + 1:]:
                a, b = left["normalized_value"], right["normalized_value"]
                if a == b:
                    continue
                base_a, tld_a = _domain_parts(a)
                base_b, tld_b = _domain_parts(b)
                if not base_a or not base_b:
                    continue
                score = _similarity(base_a, base_b)
                if base_a == base_b and tld_a != tld_b:
                    relation = "TLD_VARIATION"
                    explanation = f"Same domain label with different top-level suffixes ({tld_a} vs {tld_b}); verify whether related."
                    score = 1.0
                elif score >= similarity_threshold:
                    relation = "LOOKALIKE_DOMAIN_CANDIDATE"
                    explanation = f"Domain labels have string similarity {score:.3f}; this is a candidate for analyst review, not proof of common ownership."
                else:
                    continue
                findings.append({
                    "source_indicator_id": left["id"],
                    "related_indicator_id": right["id"],
                    "relation_type": relation,
                    "similarity_score": round(score, 4),
                    "explanation": explanation
                })

        for f in findings:
            conn.execute("""INSERT OR IGNORE INTO correlation_findings
                (source_indicator_id, related_indicator_id, relation_type, similarity_score, explanation)
                VALUES (?, ?, ?, ?, ?)""",
                (f["source_indicator_id"], f["related_indicator_id"], f["relation_type"],
                 f["similarity_score"], f["explanation"]))

        # Intelligence status comes only from the local curated registry or complaint frequency.
        status_counts = defaultdict(int)
        for item in rows:
            registry = conn.execute("""SELECT intelligence_status, source_name, reason
                FROM intelligence_registry WHERE indicator_type=? AND normalized_value=?""",
                (item["indicator_type"], item["normalized_value"])).fetchone()
            if registry:
                status = registry["intelligence_status"]
                source = registry["source_name"]
                reason = registry["reason"]
            elif item["complaint_count"] > 1:
                status, source, reason = "PREVIOUSLY_REPORTED", "LOCAL_COMPLAINT_DATABASE", "Indicator is present in multiple stored complaints."
            else:
                status, source, reason = "NEW", "LOCAL_COMPLAINT_DATABASE", "No prior local record or curated registry match found."
            item["intelligence_status"] = status
            item["status_source"] = source
            item["status_reason"] = reason
            status_counts[status] += 1

        return {
            "indicators_analyzed": len(rows),
            "findings_created": len(findings),
            "status_counts": dict(status_counts),
            "similarity_threshold": similarity_threshold,
            "findings": findings,
        }


def get_indicator_correlations(indicator_id: int):
    with get_connection() as conn:
        exists = conn.execute("SELECT id FROM indicators WHERE id=?", (indicator_id,)).fetchone()
        if not exists:
            return None
        findings = conn.execute("""
            SELECT f.*, a.indicator_type AS source_type, a.normalized_value AS source_value,
                   b.indicator_type AS related_type, b.normalized_value AS related_value
            FROM correlation_findings f
            JOIN indicators a ON a.id=f.source_indicator_id
            JOIN indicators b ON b.id=f.related_indicator_id
            WHERE f.source_indicator_id=? OR f.related_indicator_id=?
            ORDER BY f.relation_type, f.similarity_score DESC
        """, (indicator_id, indicator_id)).fetchall()
        return [dict(row) for row in findings]


def get_graph():
    with get_connection() as conn:
        nodes = conn.execute("""
            SELECT i.id, i.indicator_type AS type, i.normalized_value AS label,
                   COUNT(DISTINCT ci.complaint_id) AS complaint_count
            FROM indicators i LEFT JOIN complaint_indicators ci ON ci.indicator_id=i.id
            GROUP BY i.id
        """).fetchall()
        edges = conn.execute("""
            SELECT ci.indicator_id AS indicator_id, c.id AS complaint_db_id,
                   c.complaint_id AS complaint_label
            FROM complaint_indicators ci JOIN complaints c ON c.id=ci.complaint_id
        """).fetchall()
        correlation_edges = conn.execute("""
            SELECT source_indicator_id, related_indicator_id, relation_type, similarity_score
            FROM correlation_findings
        """).fetchall()
    graph_nodes = [{"id": f"indicator-{r['id']}", "kind": "indicator", "indicator_type": r["type"],
                    "label": r["label"], "complaint_count": r["complaint_count"]} for r in nodes]
    complaint_nodes = {}
    graph_edges = []
    for e in edges:
        cid = f"complaint-{e['complaint_db_id']}"
        complaint_nodes[cid] = {"id": cid, "kind": "complaint", "label": e["complaint_label"]}
        graph_edges.append({"source": cid, "target": f"indicator-{e['indicator_id']}", "relation": "CONTAINS_INDICATOR"})
    for e in correlation_edges:
        graph_edges.append({"source": f"indicator-{e['source_indicator_id']}",
                            "target": f"indicator-{e['related_indicator_id']}",
                            "relation": e["relation_type"], "similarity_score": e["similarity_score"]})
    return {"nodes": graph_nodes + list(complaint_nodes.values()), "edges": graph_edges}
