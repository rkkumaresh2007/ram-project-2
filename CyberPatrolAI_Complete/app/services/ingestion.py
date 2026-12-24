import io
import pandas as pd
from app.database import get_connection
from app.services.extractor import extract_indicators

REQUIRED_COLUMNS = {"complaint_id", "crime_additional_information"}

def read_upload(filename: str, content: bytes) -> pd.DataFrame:
    suffix = filename.lower().rsplit(".", 1)[-1]
    if suffix == "csv":
        df = pd.read_csv(io.BytesIO(content), dtype=str).fillna("")
    elif suffix in {"xlsx", "xls"}:
        df = pd.read_excel(io.BytesIO(content), dtype=str).fillna("")
    else:
        raise ValueError("Only CSV and XLSX files are supported.")
    df.columns = [str(c).strip().lower() for c in df.columns]
    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(sorted(missing))}")
    return df

def ingest_dataframe(df: pd.DataFrame, filename: str) -> dict:
    records_processed = 0
    total_indicators = 0
    with get_connection() as conn:
        for _, row in df.iterrows():
            complaint_key = str(row.get("complaint_id", "")).strip()
            narrative = str(row.get("crime_additional_information", "")).strip()
            if not complaint_key or not narrative:
                continue

            conn.execute(
                """INSERT INTO complaints
                (complaint_id, reported_at, crime_additional_information, suspect_details, source)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(complaint_id) DO UPDATE SET
                reported_at=excluded.reported_at,
                crime_additional_information=excluded.crime_additional_information,
                suspect_details=excluded.suspect_details,
                source=excluded.source""",
                (complaint_key, str(row.get("reported_at", "")) or None,
                 narrative, str(row.get("suspect_details", "")),
                 str(row.get("source", "SYNTHETIC_OR_UPLOADED")))
            )
            complaint_db_id = conn.execute(
                "SELECT id FROM complaints WHERE complaint_id=?", (complaint_key,)
            ).fetchone()["id"]

            combined_fields = [
                ("crime_additional_information", narrative),
                ("suspect_details", str(row.get("suspect_details", ""))),
            ]
            for field_name, field_text in combined_fields:
                if not field_text:
                    continue
                extracted = extract_indicators(field_text)
                # Contextual LLM extraction will be integrated after deterministic
                # extraction has a measured baseline and type-specific validators.
                for item in extracted:
                    conn.execute(
                        """INSERT OR IGNORE INTO indicators
                        (indicator_type, raw_value, normalized_value, validation_status, extraction_method)
                        VALUES (?, ?, ?, ?, ?)""",
                        (item["indicator_type"], item["raw_value"], item["normalized_value"],
                         item["validation_status"], item["extraction_method"])
                    )
                    indicator_id = conn.execute(
                        "SELECT id FROM indicators WHERE indicator_type=? AND normalized_value=?",
                        (item["indicator_type"], item["normalized_value"])
                    ).fetchone()["id"]
                    snippet = field_text[:500]
                    conn.execute(
                        """INSERT OR IGNORE INTO complaint_indicators
                        (complaint_id, indicator_id, context_field, evidence_snippet)
                        VALUES (?, ?, ?, ?)""",
                        (complaint_db_id, indicator_id, field_name, snippet)
                    )
                    total_indicators += 1
            records_processed += 1

        unique_count = conn.execute("SELECT COUNT(*) AS n FROM indicators").fetchone()["n"]
        conn.execute(
            """INSERT INTO extraction_runs
            (filename, records_seen, records_processed, indicators_found, status)
            VALUES (?, ?, ?, ?, ?)""",
            (filename, len(df), records_processed, unique_count, "COMPLETED")
        )

    return {
        "filename": filename,
        "records_seen": len(df),
        "records_processed": records_processed,
        "indicators_found": unique_count,
        "status": "COMPLETED",
    }
