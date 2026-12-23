"""The API contract the frontend's types are generated from.

Run `npm run api:generate` from the repository root after changing an endpoint or schema.
"""

import json
from pathlib import Path

from app.core.config import Settings
from app.main import create_app

# <repository>/contract/openapi.json; docker-compose mounts the same folder at /contract.
CONTRACT_PATH = Path(__file__).resolve().parents[3] / "contract" / "openapi.json"


def render_contract() -> str:
    schema = create_app().openapi()
    # The title is configurable, so a developer's own .env must not change the contract.
    schema["info"]["title"] = Settings.model_fields["app_name"].default
    return json.dumps(schema, indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    CONTRACT_PATH.write_text(render_contract(), encoding="utf-8", newline="\n")
