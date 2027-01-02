"""Deletes only through core/deletion.py (BR-15, BR-16, FR-06, P-04, #178) — AT-BR-15 (M1-KUS-05).

The first exception (#178): the Yönetici may delete a record that was never used, through
`DELETE /records/{kind}/{id}`; its rules are tested in tests/deletion/test_safe_delete.py.
The second (#189): the photo of a member, when it is removed (tests/users/test_member_photo.py).

1. Route scan: no other route accepts DELETE, and a DELETE request to every other path answers
   405 METHOD_NOT_ALLOWED in the uniform error envelope (P-09).
2. Source scan: no code under `backend/app/` deletes rows — no `session.delete(...)`,
   `sqlalchemy.delete(...)`, `query.delete()`, raw `DELETE FROM`, and no function named
   `delete…`. Records are deactivated or get a status instead (`PATCH …/status`).

These tests grow automatically as module routers and repositories are added. An exception
needs Kusai's approval and an entry in ALLOWED_DELETES with the reason.
"""

import ast
import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.routing import APIRoute

from app.main import app
from tests.clients import ApiClient

APP_DIR = Path(__file__).resolve().parents[2] / "app"

# "path/relative/to/backend.py:function_or_line" → reason.
ALLOWED_DELETES: dict[str, str] = {
    "app/modules/deletion/router.py:remove_record": "#178: the route itself",
    "app/modules/users/repository.py:remove_photo": "#189: a member's photo (KVKK); it is personal"
    " data and must really go when it is removed or the member is anonymized",
    "app/core/deletion.py:remove_row": "#178: a record that was never used, Yönetici only",
}
ALLOWED_DELETE_ROUTE = "/records/{kind}/{record_id}"  # #178; the rules are in core/deletion.py

_DELETE_SQL = re.compile(r"\bDELETE\s+FROM\b", re.IGNORECASE)
_PATH_PARAM = re.compile(r"\{[^}]+\}")


# --- 1. Routes --------------------------------------------------------------------------------


def all_routes(routes: Iterable[Any]) -> Iterator[Any]:
    """Every route, including those of included routers.

    FastAPI 0.165 keeps an included router as one lazy entry in `app.routes` (its routes are not
    copied), so a flat scan of `app.routes` silently misses every module route.
    """
    for route in routes:
        included = getattr(route, "original_router", None)
        if included is not None:
            yield from all_routes(included.routes)
        elif hasattr(route, "routes"):  # Mount
            yield from all_routes(route.routes)
        else:
            yield route


def api_paths() -> list[str]:
    # The OpenAPI document is public API and lists the full path of every endpoint.
    return sorted(app.openapi()["paths"])


def test_the_route_walk_sees_every_documented_endpoint():
    walked = sum(
        len(route.methods) for route in all_routes(app.routes) if isinstance(route, APIRoute)
    )
    documented = sum(len(operations) for operations in app.openapi()["paths"].values())

    assert "/api/v1/auth/login" in api_paths()  # module routes are included
    assert walked >= documented


def test_only_the_safe_delete_route_accepts_delete():
    offending = [
        f"{sorted(route.methods)} {route.path}"
        for route in all_routes(app.routes)
        if "DELETE" in (getattr(route, "methods", None) or set())
        and route.path != ALLOWED_DELETE_ROUTE
    ]

    assert offending == []


@pytest.mark.parametrize("path", [p for p in api_paths() if "/records/" not in p])
def test_delete_on_every_path_is_405(client: ApiClient, path: str):
    response = client.delete(_PATH_PARAM.sub("1", path))

    assert response.status_code == 405
    assert response.json() == {
        "error": {"code": "METHOD_NOT_ALLOWED", "message": "Bu işlem desteklenmiyor."}
    }
    assert "DELETE" not in response.headers["allow"]


def test_delete_is_405_even_when_logged_in(yonetici_client: ApiClient):
    assert yonetici_client.delete("/api/v1/auth/me").status_code == 405


# --- 2. Source --------------------------------------------------------------------------------


class _DeleteFinder(ast.NodeVisitor):
    def __init__(self) -> None:
        self.found: list[tuple[int, str, str]] = []  # (line, where, what)
        self._function = "<module>"

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        if node.name.lower().startswith("delete"):
            self.found.append((node.lineno, node.name, f"function '{node.name}'"))
        previous, self._function = self._function, node.name
        self.generic_visit(node)
        self._function = previous

    visit_AsyncFunctionDef = visit_FunctionDef  # noqa: N815

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if (node.module or "").startswith("sqlalchemy"):
            for alias in node.names:
                if alias.name == "delete":
                    self.found.append((node.lineno, self._function, "import of sqlalchemy delete"))
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        if (isinstance(func, ast.Attribute) and func.attr == "delete") or (
            isinstance(func, ast.Name) and func.id == "delete"
        ):
            self.found.append((node.lineno, self._function, "call to delete()"))
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, str) and _DELETE_SQL.search(node.value):
            self.found.append((node.lineno, self._function, "raw DELETE FROM"))


def find_deletes(app_dir: Path) -> list[str]:
    problems: list[str] = []
    for path in sorted(app_dir.rglob("*.py")):
        relative = path.relative_to(app_dir.parent).as_posix()
        finder = _DeleteFinder()
        finder.visit(ast.parse(path.read_text(encoding="utf-8"), filename=str(path)))
        for line, where, what in finder.found:
            if f"{relative}:{where}" in ALLOWED_DELETES or f"{relative}:{line}" in ALLOWED_DELETES:
                continue
            problems.append(f"{relative}:{line} ({where}) — {what}")
    return problems


def test_no_code_deletes_rows():
    problems = find_deletes(APP_DIR)

    assert not problems, "Deleting is not allowed (BR-15/BR-16/P-04):\n" + "\n".join(problems)


@pytest.mark.parametrize(
    "source",
    [
        "def deactivate(session, user):\n    session.delete(user)\n",
        "from sqlalchemy import delete\n",
        "import sqlalchemy as sa\nstatement = sa.delete(Equipment)\n",
        "def purge(query):\n    query.filter_by(id=1).delete()\n",
        "SQL = 'delete from stock_movements where movement_id = 1'\n",
        "def delete_assignment(session, assignment_id):\n    ...\n",
        "async def delete_person(session, person_id):\n    ...\n",
    ],
    ids=[
        "session-delete",
        "import-delete",
        "core-delete",
        "query-delete",
        "raw-sql",
        "delete-function",
        "async-delete-function",
    ],
)
def test_scanner_finds_each_kind_of_delete(tmp_path: Path, source: str):
    module = tmp_path / "app" / "modules" / "x" / "repository.py"
    module.parent.mkdir(parents=True)
    module.write_text(source, encoding="utf-8")

    assert len(find_deletes(tmp_path / "app")) >= 1


def test_scanner_ignores_harmless_names(tmp_path: Path):
    module = tmp_path / "app" / "x.py"
    module.parent.mkdir(parents=True)
    module.write_text(
        "def logout(response):\n"
        "    response.delete_cookie('stets_session')\n"
        "MESSAGE = 'Kayıtlar silinemez; DELETE istekleri reddedilir.'\n",
        encoding="utf-8",
    )

    assert find_deletes(tmp_path / "app") == []
