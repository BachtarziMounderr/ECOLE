"""Print the OpenAPI document (used to generate the typed TypeScript client)."""

import json
import os
import sys

os.environ.setdefault("ENVIRONMENT", "development")

from app.main import create_app

if __name__ == "__main__":
    json.dump(create_app().openapi(), sys.stdout, ensure_ascii=False, indent=2, sort_keys=True)
