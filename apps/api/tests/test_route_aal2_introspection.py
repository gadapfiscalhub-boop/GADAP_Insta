"""CI route introspection gate guaranteeing require_aal2 on every sensitive route."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.core.security import require_aal2
from fastapi import APIRouter, FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute


def _collect_dependency_calls(dependant: Dependant) -> set[Callable[..., Any]]:
    calls: set[Callable[..., Any]] = set()
    stack = list(dependant.dependencies)
    while stack:
        node = stack.pop()
        if node.call is not None:
            calls.add(node.call)
        stack.extend(node.dependencies)
    return calls


def _iter_api_routes(routes: list[Any]) -> list[APIRoute]:
    """Unwrap both flat APIRoute entries and FastAPI _IncludedRouter wrappers."""
    discovered: list[APIRoute] = []
    stack = list(routes)
    while stack:
        item = stack.pop()
        if isinstance(item, APIRoute):
            discovered.append(item)
            continue
        original_router = getattr(item, "original_router", None)
        if original_router is not None and hasattr(original_router, "routes"):
            stack.extend(original_router.routes)
            continue
        nested_routes = getattr(item, "routes", None)
        if nested_routes:
            stack.extend(nested_routes)
    return discovered


def find_unprotected_sensitive_routes(app: FastAPI) -> tuple[int, list[str]]:
    violations: list[str] = []
    inspected = 0
    for route in _iter_api_routes(list(app.routes)):
        path = route.path
        is_admin = path.startswith("/api/v1/admin")
        is_protected_invite = (
            path.startswith("/api/v1/auth/invites")
            and path != "/api/v1/auth/invites/accept"
        )
        if not (is_admin or is_protected_invite):
            continue
        inspected += 1
        calls = _collect_dependency_calls(route.dependant)
        if require_aal2 not in calls:
            methods = ",".join(sorted(route.methods or set()))
            violations.append(f"{methods} {path}")
    return inspected, violations


def test_all_sensitive_routes_declare_require_aal2(app: FastAPI) -> None:
    inspected, violations = find_unprotected_sensitive_routes(app)
    assert inspected >= 18, f"Expected >= 18 sensitive routes inspected, got {inspected}"
    assert violations == [], f"Sensitive routes missing Depends(require_aal2): {violations}"


def test_introspection_detects_missing_require_aal2() -> None:
    synthetic_app = FastAPI()
    synthetic_router = APIRouter(prefix="/api/v1/admin")

    @synthetic_router.get("/unprotected-test")
    def bad_endpoint() -> dict[str, bool]:
        return {"ok": True}

    synthetic_app.include_router(synthetic_router)
    inspected, violations = find_unprotected_sensitive_routes(synthetic_app)
    assert inspected == 1
    assert violations == ["GET /api/v1/admin/unprotected-test"]
