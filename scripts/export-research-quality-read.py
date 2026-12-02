"""Export additive, bounded quality history contracts; existing schemas stay frozen."""

import json
from pathlib import Path

from qtrade_data_contracts.research_quality_read import (
    ResearchQualityPage,
    ResearchQualityReason,
    ResearchQualitySummary,
)

root = Path(__file__).resolve().parents[1] / "packages/data-contracts/schemas/v2"
for model in (ResearchQualityPage, ResearchQualityReason, ResearchQualitySummary):
    schema = model.model_json_schema(mode="serialization")
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = f"urn:qtrade:data:v2:{model.__name__}"
    (root / f"{model.__name__}.schema.json").write_text(
        json.dumps(schema, sort_keys=True, ensure_ascii=False, indent=2) + "\n"
    )
print("Exported three bounded research quality history schemas")
