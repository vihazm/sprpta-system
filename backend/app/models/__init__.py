"""Import every model here so Alembic and metadata.create_all see them."""

from app.models.area import Area
from app.models.audit_log import AuditLog
from app.models.auth_session import AuthSession
from app.models.complainant_account import ComplainantAccount
from app.models.complaint import (
    CaseDecision,
    Complaint,
    ComplaintAttachment,
    DuplicateCheck,
    Escalation,
    ImplementationRecord,
    SolutionDocument,
)
from app.models.complaint_intake import ComplaintAiExtraction, ComplaintAiFeedback, ComplaintIntake
from app.models.duty_record import ComplaintDutySnapshot, DailyTrip, OwnerAssignment, TripDuty
from app.models.health_check import HealthCheck
from app.models.health_event import HealthEvent
from app.models.master_data import (
    ComplaintCategory,
    ComplaintCategoryTarget,
    ComplaintMedium,
    ComplaintTargetType,
    Permit,
    Person,
    RouteStand,
    Severity,
    Vehicle,
)
from app.models.messaging import MessageTemplate, OutboundMessage
from app.models.otp_code import OtpCode
from app.models.performance import (
    PerformanceEvent,
    PerformanceProfile,
    PerformanceScoringPolicy,
    PerformanceScoringRule,
)
from app.models.rating import RatingAppeal, RatingSnapshot
from app.models.recommendation import Recommendation
from app.models.synthetic import BusNonOperation, RouteAuthorization, SyntheticBatch, SyntheticComplaintEvent
from app.models.notification import NotificationRead
from app.models.system_setting import SystemSetting
from app.models.usage_log import UsageLog
from app.models.user import User

__all__ = [
    "ComplaintAiExtraction",
    "ComplaintAiFeedback",
    "ComplaintIntake",
    "Area",
    "AuditLog",
    "AuthSession",
    "BusNonOperation",
    "CaseDecision",
    "ComplainantAccount",
    "Complaint",
    "ComplaintAttachment",
    "ComplaintCategory",
    "ComplaintCategoryTarget",
    "ComplaintDutySnapshot",
    "ComplaintMedium",
    "ComplaintTargetType",
    "DailyTrip",
    "DuplicateCheck",
    "Escalation",
    "HealthCheck",
    "HealthEvent",
    "ImplementationRecord",
    "MessageTemplate",
    "OtpCode",
    "OutboundMessage",
    "OwnerAssignment",
    "Permit",
    "PerformanceEvent",
    "PerformanceProfile",
    "PerformanceScoringPolicy",
    "PerformanceScoringRule",
    "Person",
    "RatingAppeal",
    "RatingSnapshot",
    "Recommendation",
    "RouteAuthorization",
    "RouteStand",
    "Severity",
    "SolutionDocument",
    "SyntheticBatch",
    "SyntheticComplaintEvent",
    "NotificationRead",
    "SystemSetting",
    "TripDuty",
    "UsageLog",
    "User",
    "Vehicle",
]
