"""Static regression checks for approval schema (does not require a live DB driver)."""
import ast
from pathlib import Path


MODEL_SOURCE = Path(__file__).resolve().parents[1] / "db" / "models.py"


def test_specialist_model_declares_pending_approval_and_constraint():
    tree = ast.parse(MODEL_SOURCE.read_text(encoding="utf-8"))
    specialist = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "Specialist"
    )
    source = ast.get_source_segment(MODEL_SOURCE.read_text(encoding="utf-8"), specialist)
    assert 'approval_status = Column(String(20), default="pending", nullable=False, server_default="pending")' in source
    assert "ck_specialist_approval_status" in source
    assert "pending" in source and "approved" in source and "rejected" in source


def test_new_specialist_is_not_given_an_expiring_trial_when_payments_are_deferred():
    onboarding = Path(__file__).resolve().parents[1] / "bot" / "handlers" / "specialist.py"
    source = onboarding.read_text(encoding="utf-8")
    assert 'subscription_status="active"' in source
    assert 'due_date=None' in source
    assert 'subscription_status="trial"' not in source


def test_public_booking_router_imports_or_operator_used_by_filters():
    booking_router = Path(__file__).resolve().parents[1] / "api" / "routers" / "booking.py"
    source = booking_router.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports_or = any(
        isinstance(node, ast.ImportFrom)
        and node.module == "sqlalchemy"
        and any(alias.name == "or_" for alias in node.names)
        for node in tree.body
    )
    uses_or = any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "or_" for node in ast.walk(tree))
    assert imports_or and uses_or
