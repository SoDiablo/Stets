"""Role-based access control (FR-03, BR-17). Permission matrix: system-architecture §5.

Every endpoint declares who may call it; the backend check is authoritative:

    from app.core.models import RoleName, User
    from app.core.rbac import require_roles

    @router.post("/assignments", status_code=201)
    def create_assignment(
        body: AssignmentCreate,
        user: User = Depends(require_roles(RoleName.DEPO_SORUMLUSU)),
    ): ...

Endpoints for every staff role use `Depends(staff_user)`. `Depends(current_user)` also lets members
(UYE) in: use it only for a user's own session or data (tests/core/test_member_access.py).
"""

from collections.abc import Callable

from fastapi import Depends

from app.core.errors import ForbiddenError
from app.core.models import RoleName, User
from app.core.security import current_user

ALL_ROLES: tuple[RoleName, ...] = tuple(RoleName)
STAFF_ROLES: tuple[RoleName, ...] = tuple(role for role in RoleName if role != RoleName.UYE)


def require_roles(*roles: RoleName) -> Callable[..., User]:
    """Dependency: the logged-in user if their role is one of `roles`, else 403 FORBIDDEN.

    No session → 401 (from `current_user`), which is checked first.
    """
    if not roles:
        raise ValueError("require_roles needs at least one role; use current_user for 'any'")
    allowed = frozenset(RoleName(role) for role in roles)

    def dependency(user: User = Depends(current_user)) -> User:
        if user.role.role_name not in allowed:
            raise ForbiddenError()
        return user

    dependency.allowed_roles = allowed  # type: ignore[attr-defined]  # read by the RBAC matrix test
    return dependency


# Any staff role; members get 403 (P3-K1).
staff_user = require_roles(*STAFF_ROLES)
