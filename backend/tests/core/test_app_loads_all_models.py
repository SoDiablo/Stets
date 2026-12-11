"""The running app knows every table (bug #42). Owner: Kusai.

SQLAlchemy needs the model of every table a foreign key points to before it can save a row. This
test process has already imported all models (factories, migrations), so it cannot see a missing
one. The check therefore runs in a fresh Python process that imports only `app.main`, like uvicorn.
"""

import json
import subprocess
import sys
from pathlib import Path

import app.models  # noqa: F401  (registers every table in this process, for the comparison)
from app.core.database import Base

BACKEND_DIR = Path(__file__).resolve().parents[2]

ONLY_THE_APP = """
import json
import app.main
from app.core.database import Base
from sqlalchemy.exc import NoReferencedTableError

unresolved = []
for table in Base.metadata.tables.values():
    for key in table.foreign_keys:
        try:
            key.column
        except NoReferencedTableError:
            unresolved.append(f"{key.parent} -> {key.target_fullname}")
print(json.dumps({"tables": sorted(Base.metadata.tables), "unresolved": sorted(unresolved)}))
"""


def test_the_app_alone_loads_every_model():
    result = subprocess.run(  # noqa: S603  (fixed script above, no outside input)
        [sys.executable, "-c", ONLY_THE_APP],
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    loaded = json.loads(result.stdout.splitlines()[-1])

    assert loaded["unresolved"] == []  # e.g. assignments.equipment_id -> equipment.equipment_id
    assert loaded["tables"] == sorted(Base.metadata.tables)
