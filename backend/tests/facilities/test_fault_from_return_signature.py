"""[F0] #16 — published signature of faults.create_fault_from_return (H5, integration-map §3).

The implementation (H7) came with [F5] #21; the signature must stay exactly as published.
"""

import inspect

from app.demo.readiness import function_ready
from app.modules.facilities.faults import service
from app.modules.facilities.faults.models import FaultSeverity


def test_create_fault_from_return_has_the_agreed_signature():
    signature = inspect.signature(service.create_fault_from_return)

    assert list(signature.parameters) == [
        "session",
        "equipment_id",
        "qty",
        "assignment_id",
        "reported_by",
        "description",
        "severity",
    ]
    assert all(
        p.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD and p.default is inspect.Parameter.empty
        for p in signature.parameters.values()
    )
    assert signature.return_annotation is int


def test_severity_accepts_the_codes_the_assignments_module_sends():
    annotation = inspect.signature(service.create_fault_from_return).parameters["severity"]

    assert FaultSeverity in annotation.annotation.__args__
    assert str in annotation.annotation.__args__


def test_the_implementation_is_ready_h7():
    """No longer a NotImplementedError placeholder: the K2 readiness check sees it as merged."""
    assert function_ready("app.modules.facilities.faults.service:create_fault_from_return")
