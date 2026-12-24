from pydantic import BaseModel
from typing import Optional

class IndicatorOut(BaseModel):
    id: int
    indicator_type: str
    raw_value: str
    normalized_value: str
    validation_status: str
    extraction_method: str
    complaints: list[str] = []

class IngestSummary(BaseModel):
    filename: str
    records_seen: int
    records_processed: int
    indicators_found: int
    status: str
