"""Which member deliverables are on this branch yet (K2 / K3). Owner: Kusai.

The end-to-end tests and the demo data need the members' endpoints and service functions. Instead
of guessing, each deliverable is listed here with its issue, owner and the exact contract pieces
(api-contracts §4–§6, integration-map §2–§3). Something counts as merged when

- an endpoint: its method + path is in the app's OpenAPI document (path parameter names ignored);
- a function: it exists and its body is not just `raise NotImplementedError` (the H3/H5
  signature PRs publish such bodies first).

    missing = not_ready("H2", "F0")      # -> ["H2 #24 (Hussam): POST /api/v1/assignments", ...]
"""

import ast
import importlib
import inspect
import re
import textwrap
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache

API = "/api/v1"
_PATH_PARAM = re.compile(r"\{[^}]+\}")


@dataclass(frozen=True)
class Deliverable:
    key: str
    issue: int
    owner: str
    endpoints: tuple[str, ...] = ()  # "POST /assignments/{id}/returns"
    functions: tuple[str, ...] = ()  # "app.modules.inventory.service:stats"
    # True for the signature PRs (H3 = L1, H5 = F0): a NotImplementedError body is enough.
    signature_only: bool = False

    @property
    def label(self) -> str:
        return f"{self.key} #{self.issue} ({self.owner})"


DELIVERABLES: dict[str, Deliverable] = {
    d.key: d
    for d in (
        Deliverable("L2", 10, "Lina", endpoints=("POST /categories",)),
        Deliverable("L3", 11, "Lina", endpoints=("POST /equipment", "GET /equipment/{id}")),
        Deliverable(
            "L4",
            12,
            "Lina",
            endpoints=("POST /stock-movements",),
            functions=("app.modules.inventory.service:stats",),
        ),
        # L5 (low-stock alert) has no endpoint of its own; it runs inside every stock change,
        # so it is checked through L7's functions, which the plan builds after L5.
        Deliverable(
            "L7",
            15,
            "Lina",
            functions=tuple(
                f"app.modules.inventory.service:{name}"
                for name in (
                    "issue_for_assignment",
                    "receive_return",
                    "mark_faulty",
                    "restore_from_repair",
                    "scrap",
                )
            ),
        ),
        Deliverable(
            "F0",
            16,
            "Hilana",
            functions=("app.modules.facilities.faults.service:create_fault_from_return",),
            signature_only=True,
        ),
        Deliverable(
            "F1",
            17,
            "Hilana",
            endpoints=("POST /facilities", "POST /facilities/{id}/status"),
        ),
        Deliverable("F2", 18, "Hilana", endpoints=("POST /maintenance-plans",)),
        Deliverable(
            "F3",
            19,
            "Hilana",
            endpoints=("POST /maintenance-records",),
            functions=("app.modules.facilities.stats:stats",),
        ),
        Deliverable(
            "F4",
            20,
            "Hilana",
            functions=("app.modules.facilities.jobs:check_maintenance_due",),
        ),
        Deliverable(
            "F5",
            21,
            "Hilana",
            endpoints=("POST /faults", "POST /faults/{id}/transitions"),
            # The working create_fault_from_return (H7) is part of F5.
            functions=("app.modules.facilities.faults.service:create_fault_from_return",),
        ),
        # F6 (repair → back to stock) adds no endpoint: it is the COZULDU step of F5's transition
        # endpoint, which calls L7's restore_from_repair. Only those two can be detected; if F5
        # is merged without F6, the repair test fails on the stock numbers (clear assertion).
        Deliverable(
            "F6",
            22,
            "Hilana",
            endpoints=("POST /faults/{id}/transitions",),
            functions=("app.modules.inventory.service:restore_from_repair",),
        ),
        Deliverable("H1", 23, "Hussam", endpoints=("POST /persons",)),
        Deliverable(
            "H2",
            24,
            "Hussam",
            endpoints=("POST /assignments",),
            functions=(
                "app.modules.assignments.service:stats",
                "app.modules.assignments.service:get_assigned_qty_by_equipment",
            ),
        ),
        Deliverable("H3", 25, "Hussam", endpoints=("POST /assignments/{id}/returns",)),
        Deliverable("H4", 26, "Hussam", functions=("app.modules.assignments.jobs:mark_overdue",)),
        Deliverable("H5", 27, "Hussam", endpoints=("GET /persons/{id}/assignments",)),
    )
}


def _normalize(method: str, path: str) -> str:
    return f"{method.upper()} {_PATH_PARAM.sub('{}', path)}"


@cache
def _documented_endpoints() -> frozenset[str]:
    from app.main import app  # imported late: the app imports every module

    return frozenset(
        _normalize(method, path)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
    )


def _is_placeholder(function: Callable[..., object]) -> bool:
    """True for a published signature whose body only raises NotImplementedError."""
    try:
        tree = ast.parse(textwrap.dedent(inspect.getsource(function)))
    except (OSError, TypeError, SyntaxError):
        return False
    body = tree.body[0].body if tree.body and hasattr(tree.body[0], "body") else []
    statements = [
        node
        for node in body
        if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))
    ]
    if len(statements) != 1 or not isinstance(statements[0], ast.Raise):
        return False
    raised = statements[0].exc
    if isinstance(raised, ast.Call):
        raised = raised.func
    return isinstance(raised, ast.Name) and raised.id == "NotImplementedError"


def function_ready(reference: str, *, signature_only: bool = False) -> bool:
    module_name, name = reference.split(":")
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as missing:
        if missing.name and module_name.startswith(missing.name):
            return False
        raise
    function = getattr(module, name, None)
    if not callable(function):
        return False
    return signature_only or not _is_placeholder(function)


def endpoint_ready(endpoint: str) -> bool:
    method, path = endpoint.split(" ", 1)
    return _normalize(method, API + path) in _documented_endpoints()


def missing_pieces(key: str) -> list[str]:
    deliverable = DELIVERABLES[key]
    missing = [
        f"{e.split(' ', 1)[0]} {API}{e.split(' ', 1)[1]}"
        for e in deliverable.endpoints
        if not endpoint_ready(e)
    ]
    missing += [
        f"{ref.replace(':', '.')}()"
        for ref in deliverable.functions
        if not function_ready(ref, signature_only=deliverable.signature_only)
    ]
    return missing


def not_ready(*keys: str) -> list[str]:
    """One line per deliverable that is not merged yet: "H2 #24 (Hussam): POST /api/v1/…"."""
    lines = []
    for key in dict.fromkeys(keys):  # each deliverable once, in the given order
        missing = missing_pieces(key)
        if missing:
            lines.append(f"{DELIVERABLES[key].label}: {', '.join(missing)}")
    return lines
