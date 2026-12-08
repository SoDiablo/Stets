"""Role-based access control (FR-03, BR-17). Permission matrix: system-architecture §5.

Every endpoint declares who may call it; the backend check is authoritative:

    from app.core.models import RoleName, User
    from app.core.rbac import require_roles

    @router.post("/assignments", status_code=201)
    def create_assignment(
        body: AssignmentCreate,
        user: User = Depends(require_roles(RoleName.DEPO_SORUMLUSU)),
    ): ...

Endpoints open to every logged-in role use `Depends(current_user)` (app.core.security).
"""

from collections.abc import Callable

from fastapi import Depends

from app.core.errors import ForbiddenError
from app.core.models import RoleName, User
from app.core.security import current_user

ALL_ROLES: tuple[RoleName, ...] = tuple(RoleName)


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
