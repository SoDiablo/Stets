"""Module boundaries (integration-map §1): forbidden imports fail the build (M1-KUS-05).

Rules checked for every file under `backend/app/core/` and `backend/app/modules/`:

| Package | May import |
|---|---|
| core | nothing from `modules/` |
| inventory (Lina) | core |
| facilities (Hilana) | core, inventory |
| assignments (Hussam) | core, inventory, facilities (only `facilities.faults.service`) |
| dashboard, reports (Kusai) | core, inventory, assignments, facilities, reservations, |
| | subscriptions, access |
| auth, alerts, audit (Kusai) | core |
| users (Kusai) | core, assignments (P3-K1: the person record of a member account) |
| notifications (Kusai, P3) | core |
| subscriptions (Lina, P3) | core, notifications |
| reservations (Hussam, P3) | core, inventory, facilities, assignments, subscriptions, |
| | notifications |
| access (Kusai, P3) | core, facilities, reservations, subscriptions, notifications |
| member_panel (Kusai, P3) | core, facilities, reservations, subscriptions; nobody imports it |
| privacy (Kusai, P3) | core, users, assignments, facilities, reservations, subscriptions, |
| | access, notifications; nobody imports it |
| deletion (Kusai, P3) | core (each module registers its own rules) |

facilities may also call notifications (P3-Hi3/Hi4).

and:
- Another package is used only through its public files: `service` (anyone allowed) and
  `stats` / `report_queries` (dashboard and reports only). Never another package's
  `repository` or `models` ("never each other's repositories or tables directly"). Importing
  another package's model *only for type hints* inside `if TYPE_CHECKING:` is allowed.
- Nothing imports dashboard or reports, and no package imports `app.main`, `app.models` or
  `app.seed` (they import every module).
- The package graph has no cycles.

If this test fails, the message names the file, the line and the rule. Do not change the rules
here — ask Kusai (they come from the integration map).
"""

import ast
from dataclasses import dataclass
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[2] / "app"

KUSAI_SERVICE_PACKAGES = ("auth", "users", "alerts", "audit")
READ_LAYER = ("dashboard", "reports")
ALLOWED: dict[str, frozenset[str]] = {
    "core": frozenset(),
    "inventory": frozenset({"core"}),
    "facilities": frozenset({"core", "inventory", "notifications"}),
    "assignments": frozenset({"core", "inventory", "facilities"}),
    **{
        name: frozenset(
            {
                "core",
                "inventory",
                "assignments",
                "facilities",
                "reservations",
                "subscriptions",
                "access",
            }
        )
        for name in READ_LAYER
    },
    **{name: frozenset({"core"}) for name in KUSAI_SERVICE_PACKAGES},
    "users": frozenset({"core", "assignments"}),
    # Proje 3 (P3-F0). Lower layers never import higher ones, so the graph stays acyclic.
    "notifications": frozenset({"core"}),
    "subscriptions": frozenset({"core", "notifications"}),
    "reservations": frozenset(
        {"core", "inventory", "facilities", "assignments", "subscriptions", "notifications"}
    ),
    "access": frozenset({"core", "facilities", "reservations", "subscriptions", "notifications"}),
    "privacy": frozenset(
        {
            "core",
            "users",
            "assignments",
            "facilities",
            "reservations",
            "subscriptions",
            "access",
            "notifications",
        }
    ),
    "deletion": frozenset({"core"}),
    "member_panel": frozenset({"core", "facilities", "reservations", "subscriptions"}),
}
# Narrower than the package rule: assignments may call exactly this facilities file.
ONLY_THESE_TARGETS: dict[tuple[str, str], frozenset[str]] = {
    ("assignments", "facilities"): frozenset({"app.modules.facilities.faults.service"}),
}
PUBLIC_FILES = frozenset({"service"})
READ_LAYER_FILES = frozenset({"stats", "report_queries"})
NEVER_IMPORTED = ("app.main", "app.models", "app.seed")


@dataclass(frozen=True)
class ImportEdge:
    source_file: str
    line: int
    source_module: str
    target: str
    type_checking_only: bool


def module_name(path: Path, app_dir: Path) -> str:
    parts = list(path.relative_to(app_dir.parent).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def package_of(module: str) -> str | None:
    parts = module.split(".")
    if parts[:2] == ["app", "core"]:
        return "core"
    if parts[:2] == ["app", "modules"] and len(parts) >= 3:
        return parts[2]
    return None


MODULE_FILES = frozenset(
    {"models", "schemas", "repository", "service", "router", "jobs", "stats", "report_queries"}
)


def file_kind(target: str) -> str:
    """Which file of a module package an import points at: `app.modules.inventory.service.x`
    → "service"; `app.modules.inventory` (the package itself) → "inventory"."""
    parts = target.split(".")
    for part in parts[3:]:
        if part in MODULE_FILES:
            return part
    return parts[-1]


def _is_type_checking_guard(node: ast.If) -> bool:
    test = node.test
    return (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
        isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
    )


class _ImportCollector(ast.NodeVisitor):
    def __init__(self, module: str, is_package: bool, plain_modules: set[str]) -> None:
        self.module = module
        self.is_package = is_package
        self.plain_modules = plain_modules
        self.found: list[tuple[int, str, bool]] = []
        self._type_checking = 0

    def visit_If(self, node: ast.If) -> None:
        if _is_type_checking_guard(node):
            self._type_checking += 1
            for child in node.body:
                self.visit(child)
            self._type_checking -= 1
            for child in node.orelse:
                self.visit(child)
        else:
            self.generic_visit(node)

    def _add(self, line: int, target: str) -> None:
        self.found.append((line, target, self._type_checking > 0))

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self._add(node.lineno, alias.name)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.level:
            base = self.module.split(".")
            if not self.is_package:
                base = base[:-1]
            base = base[: len(base) - (node.level - 1)]
            prefix = ".".join(base + ([node.module] if node.module else []))
        else:
            prefix = node.module or ""
        for alias in node.names:
            # `from app.core.audit import log`: a name from a plain module → that module.
            # `from app.modules.inventory import service`: a name from a package → its submodule
            # (the project's package __init__ files define nothing).
            target = prefix if prefix in self.plain_modules else f"{prefix}.{alias.name}"
            self._add(node.lineno, target)


def collect_edges(app_dir: Path) -> list[ImportEdge]:
    files = sorted(app_dir.rglob("*.py"))
    plain = {module_name(path, app_dir) for path in files if path.name != "__init__.py"}
    edges: list[ImportEdge] = []
    for path in files:
        module = module_name(path, app_dir)
        collector = _ImportCollector(module, path.name == "__init__.py", plain)
        collector.visit(ast.parse(path.read_text(encoding="utf-8"), filename=str(path)))
        relative = path.relative_to(app_dir.parent).as_posix()
        edges.extend(
            ImportEdge(relative, line, module, target, type_only)
            for line, target, type_only in collector.found
            if target == "app" or target.startswith("app.")
        )
    return edges


def violations(edges: list[ImportEdge]) -> list[str]:
    problems: list[str] = []
    for edge in edges:
        source = package_of(edge.source_module)
        if source is None:
            continue  # app.main, app.models, app.seed may import everything
        where = f"{edge.source_file}:{edge.line} imports {edge.target}"

        banned = [n for n in NEVER_IMPORTED if edge.target == n or edge.target.startswith(n + ".")]
        if banned:
            problems.append(f"{where} — no package may import {banned[0]}")
            continue
        target = package_of(edge.target)
        if target is None or target == source:
            continue
        if source not in ALLOWED:
            problems.append(f"{where} — package '{source}' has no import rule; ask Kusai")
            continue
        if target not in ALLOWED[source]:
            allowed = ", ".join(sorted(ALLOWED[source])) or "nothing from modules/"
            problems.append(f"{where} — '{source}' may import only: {allowed}")
            continue
        if target == "core":
            continue
        only = ONLY_THESE_TARGETS.get((source, target))
        if only is not None and not any(
            edge.target == allowed or edge.target.startswith(allowed + ".") for allowed in only
        ):
            problems.append(f"{where} — '{source}' may use '{target}' only via {sorted(only)}")
            continue
        kind = file_kind(edge.target)
        public = PUBLIC_FILES | (READ_LAYER_FILES if source in READ_LAYER else frozenset())
        if kind == "models" and edge.type_checking_only:
            continue  # model class used only for type hints
        if kind not in public:
            problems.append(
                f"{where} — use another package only through {sorted(public)}, "
                f"never its {kind!r} (integration-map: no foreign repositories or tables)"
            )
    return problems


def package_cycles(edges: list[ImportEdge]) -> list[list[str]]:
    graph: dict[str, set[str]] = {}
    for edge in edges:
        source, target = package_of(edge.source_module), package_of(edge.target)
        if source and target and source != target:
            graph.setdefault(source, set()).add(target)
    cycles: list[list[str]] = []
    state: dict[str, int] = {}  # 1 = on the current path, 2 = done
    path: list[str] = []

    def visit(node: str) -> None:
        state[node] = 1
        path.append(node)
        for nxt in sorted(graph.get(node, ())):
            if state.get(nxt) == 1:
                cycles.append(path[path.index(nxt) :] + [nxt])
            elif nxt not in state:
                visit(nxt)
        path.pop()
        state[node] = 2

    for node in sorted(graph):
        if node not in state:
            visit(node)
    return cycles


# --- The real code base ---------------------------------------------------------------------


def test_the_code_base_follows_the_integration_map():
    edges = collect_edges(APP_DIR)

    assert len({edge.source_file for edge in edges}) > 10  # the scan really ran
    problems = violations(edges)
    assert not problems, "Forbidden imports:\n" + "\n".join(problems)


def test_the_package_graph_has_no_cycles():
    assert package_cycles(collect_edges(APP_DIR)) == []


def test_every_module_package_has_a_rule():
    packages = {p.name for p in (APP_DIR / "modules").iterdir() if (p / "__init__.py").exists()}

    assert packages <= set(ALLOWED), f"no import rule for {sorted(packages - set(ALLOWED))}"


# --- The checker itself (synthetic code bases) -------------------------------------------------


def build_app(root: Path, files: dict[str, str]) -> Path:
    app_dir = root / "app"
    for name, source in {"__init__.py": "", "core/__init__.py": "", **files}.items():
        path = app_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        for parent in path.relative_to(app_dir).parents:
            (app_dir / parent / "__init__.py").touch()
        path.write_text(source, encoding="utf-8")
    return app_dir


def problems_in(tmp_path: Path, files: dict[str, str]) -> list[str]:
    return violations(collect_edges(build_app(tmp_path, files)))


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        (
            {"modules/inventory/service.py": "from app.modules.assignments import service\n"},
            "'inventory' may import only: core",
        ),
        (
            {"core/alerts.py": "from app.modules.inventory.service import get_equipment\n"},
            "'core' may import only: nothing from modules/",
        ),
        (
            {"core/x.py": "import app.models\n"},
            "no package may import app.models",
        ),
        (
            {"modules/facilities/faults/service.py": "from ...assignments import service\n"},
            "'facilities' may import only: core, inventory",
        ),
        (
            {
                "modules/assignments/service.py": (
                    "from app.modules.facilities.facilities.service import list_available\n"
                )
            },
            "only via ['app.modules.facilities.faults.service']",
        ),
        (
            {
                "modules/assignments/service.py": (
                    "from app.modules.inventory.models import Equipment\n"
                )
            },
            "never its 'models'",
        ),
        (
            {"modules/dashboard/service.py": "from app.modules.inventory import repository\n"},
            "never its 'repository'",
        ),
        (
            {"modules/assignments/service.py": "from app.modules.dashboard import service\n"},
            "'assignments' may import only",
        ),
        (
            {"modules/inventory/service.py": "def f():\n    from app.modules.reports import x\n"},
            "'inventory' may import only: core",
        ),
        (
            {"modules/newthing/service.py": "from app.modules.inventory import service\n"},
            "has no import rule",
        ),
    ],
    ids=[
        "inventory-to-assignments",
        "core-to-module",
        "core-to-app-models",
        "relative-import",
        "assignments-to-wrong-facilities-file",
        "foreign-model",
        "foreign-repository",
        "nobody-imports-dashboard",
        "import-inside-function",
        "unknown-package",
    ],
)
def test_checker_finds_forbidden_imports(tmp_path: Path, files: dict[str, str], expected: str):
    problems = problems_in(tmp_path, files)

    assert len(problems) == 1, problems
    assert expected in problems[0]


def test_checker_accepts_the_allowed_calls(tmp_path: Path):
    files = {
        "modules/inventory/service.py": "from app.core import audit\nfrom . import repository\n",
        "modules/inventory/repository.py": "from .models import Equipment\n",
        "modules/inventory/models.py": "",
        "modules/facilities/faults/service.py": "from app.modules.inventory import service\n",
        "modules/assignments/service.py": (
            "from typing import TYPE_CHECKING\n"
            "from app.modules.inventory.service import issue_for_assignment\n"
            "from app.modules.facilities.faults.service import create_fault_from_return\n"
            "if TYPE_CHECKING:\n"
            "    from app.modules.inventory.models import Equipment\n"
        ),
        "modules/dashboard/service.py": (
            "from app.modules.inventory import stats\n"
            "from app.modules.assignments.service import get_assigned_qty_by_equipment\n"
        ),
        "modules/reports/service.py": "from app.modules.facilities.faults import report_queries\n",
        "modules/users/service.py": (
            "from app.core.security import hash_password\n"
            "from app.modules.assignments import service\n"
        ),
    }

    assert problems_in(tmp_path, files) == []


def test_cycles_are_reported():
    def edge(source: str, target: str) -> ImportEdge:
        return ImportEdge("x.py", 1, source, target, False)

    edges = [
        edge("app.modules.inventory.service", "app.modules.facilities.faults.service"),
        edge("app.modules.facilities.faults.service", "app.modules.inventory.service"),
    ]

    assert package_cycles(edges) == [["facilities", "inventory", "facilities"]]
