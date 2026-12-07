"""Print auth's API description (OpenAPI) as JSON, for the frontend's generated types (DT-7).

    uv run python -m auth.openapi > ../../frontend/src/api/auth.openapi.json

CI runs it and fails if the committed file is outdated: a change in the API
then reaches the frontend's TypeScript, which stops compiling where it no
longer fits, instead of failing on a seller's phone.
"""

import json
import sys

from auth.main import app

if __name__ == "__main__":
    sys.stdout.write(json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n")
