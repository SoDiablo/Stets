"""[L1] #9 — published signatures of the inventory service functions (H3, integration-map §2).

Hussam (assignments) and Hilana (faults) code against these names and parameters, so a change
here breaks their modules. The bodies are implemented in [L3] #11 and [L7] #15.
"""

import inspect
import typing

import pytest

from app.demo.readiness import function_ready
from app.modules.inventory import service
from app.modules.inventory.models import Equipment

AGREED_PARAMETERS = {
    "get_equipment": ["session", "equipment_id"],
    "get_available_qty": ["session", "equipment_id"],
    "assert_assignable": ["session", "equipment_id", "qty"],
    "issue_for_assignment": ["session", "equipment_id", "qty", "user_id", "assignment_id"],
    "receive_return": ["session", "equipment_id", "qty", "user_id", "assignment_id"],
    "mark_faulty": ["session", "equipment_id", "qty", "user_id", "fault_id", "source"],
    "restore_from_repair": ["session", "equipment_id", "qty", "user_id", "fault_id"],
    "scrap": ["session", "equipment_id", "qty", "user_id", "fault_id"],
}

AGREED_RETURN_TYPES = {
    "get_equipment": Equipment,
    "get_available_qty": int,
    "assert_assignable": None,
    "issue_for_assignment": None,
    "receive_return": None,
    "mark_faulty": None,
    "restore_from_repair": None,
    "scrap": None,
}


@pytest.mark.parametrize("name", AGREED_PARAMETERS)
def test_function_has_the_agreed_parameters(name):
    signature = inspect.signature(getattr(service, name))

    assert list(signature.parameters) == AGREED_PARAMETERS[name]
    # Callers pass every argument positionally (assignments) or by name (faults): no defaults,
    # no keyword-only or positional-only parameters.
    assert all(
        p.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD and p.default is inspect.Parameter.empty
        for p in signature.parameters.values()
    )


@pytest.mark.parametrize("name", AGREED_RETURN_TYPES)
def test_function_has_the_agreed_return_type(name):
    assert inspect.signature(getattr(service, name)).return_annotation is AGREED_RETURN_TYPES[name]


def test_mark_faulty_accepts_exactly_the_two_sources():
    annotation = inspect.signature(service.mark_faulty).parameters["source"].annotation

    assert set(typing.get_args(annotation)) == {"DEPO", "IADE"}


@pytest.mark.parametrize("name", AGREED_PARAMETERS)
def test_every_function_documents_its_contract(name):
    doc = inspect.getdoc(getattr(service, name)) or ""

    assert "Args:" in doc
    assert "Called by:" in doc


def test_assert_assignable_documents_the_d26_errors_in_order():
    doc = inspect.getdoc(service.assert_assignable)

    rules = ['"FR-06"', '"BR-14"', '"BR-05"', '"BR-04"']
    positions = [doc.index(rule) for rule in rules]
    assert positions == sorted(positions)
    assert "Pasif ürün zimmetlenemez." in doc
    assert "Hurdaya ayrılmış ürün zimmetlenemez." in doc


@pytest.mark.parametrize("name", AGREED_PARAMETERS)
def test_every_published_function_is_implemented(name):
    # [L3] #11 delivered the read functions, [L7] #15 the stock-changing ones (H6): real bodies,
    # so the readiness check (K2) counts them as delivered and the waiting flows run.
    assert function_ready(f"app.modules.inventory.service:{name}")


def test_dashboard_provider_has_the_agreed_signature():
    # [L4] #12: stats(session) for the dashboard (integration-map §2). It is published working,
    # never as a placeholder, because the dashboard calls it as soon as it exists.
    signature = inspect.signature(service.stats)

    assert list(signature.parameters) == ["session"]
    assert function_ready("app.modules.inventory.service:stats")
