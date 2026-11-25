"""Export the additive response check without changing frozen v1 schemas."""

import json
from pathlib import Path

from qtrade_data_contracts.response_failure import CollectionResponseFailure

output = Path(__file__).resolve().parents[1] / "packages/data-contracts/schemas/v2"
output.mkdir(parents=True, exist_ok=True)
schema = CollectionResponseFailure.model_json_schema(mode="serialization")
schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
schema["$id"] = "urn:qtrade:data:v2:CollectionResponseFailure"
(output / "CollectionResponseFailure.schema.json").write_text(
    json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
)
print("Exported safe v2 response check schema")
