"""Imports every ORM model so `Base.metadata` contains all tables (used by Alembic and tests).

Owner: Kusai. When a module adds a model, it is registered here through a reviewed PR.
"""

from app.core.models import Alert, AuditLog, Role, User
from app.modules.assignments.models import (
    Assignment,
    AssignmentException,
    AssignmentReturn,
    Person,
)
from app.modules.auth.models import PasswordResetToken
from app.modules.facilities.facilities.models import Facility, FacilityStatusHistory
from app.modules.facilities.faults.models import FaultReport, ScrapRequest
from app.modules.facilities.maintenance.models import MaintenancePlan, MaintenanceRecord
from app.modules.inventory.models import Category, Equipment, StockMovement

__all__ = [
    "Alert",
    "Assignment",
    "AssignmentException",
    "AssignmentReturn",
    "AuditLog",
    "Category",
    "Equipment",
    "Facility",
    "FacilityStatusHistory",
    "FaultReport",
    "ScrapRequest",
    "MaintenancePlan",
    "MaintenanceRecord",
    "PasswordResetToken",
    "Person",
    "Role",
    "StockMovement",
    "User",
]
