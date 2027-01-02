"""Imports every ORM model so `Base.metadata` contains all tables (used by Alembic and tests).

Owner: Kusai. When a module adds a model, it is registered here through a reviewed PR.
"""

from app.core.models import Alert, AuditLog, Role, User
from app.modules.access.models import AccessLog, AccessPass, AccessPoint
from app.modules.assignments.models import (
    Assignment,
    AssignmentException,
    AssignmentReturn,
    Person,
)
from app.modules.auth.models import PasswordResetToken
from app.modules.facilities.facilities.models import (
    Facility,
    FacilityClosure,
    FacilityStatusHistory,
)
from app.modules.facilities.faults.models import FaultReport, ScrapRequest
from app.modules.facilities.maintenance.models import MaintenancePlan, MaintenanceRecord
from app.modules.inventory.models import Category, Equipment, StockMovement
from app.modules.notifications.models import Notification
from app.modules.privacy.models import ErasureRequest, PrivacySettings
from app.modules.reservations.models import (
    AreaEquipmentLimit,
    Reservation,
    ReservationEquipmentRequest,
)
from app.modules.subscriptions.models import CreditMovement, Subscription
from app.modules.users.models import MemberPhoto

__all__ = [
    "AccessLog",
    "AccessPass",
    "AccessPoint",
    "Alert",
    "AreaEquipmentLimit",
    "Assignment",
    "AssignmentException",
    "AssignmentReturn",
    "AuditLog",
    "Category",
    "CreditMovement",
    "Equipment",
    "ErasureRequest",
    "Facility",
    "FacilityClosure",
    "FacilityStatusHistory",
    "FaultReport",
    "ScrapRequest",
    "MaintenancePlan",
    "MaintenanceRecord",
    "MemberPhoto",
    "Notification",
    "PasswordResetToken",
    "Person",
    "PrivacySettings",
    "Reservation",
    "ReservationEquipmentRequest",
    "Role",
    "StockMovement",
    "Subscription",
    "User",
]
