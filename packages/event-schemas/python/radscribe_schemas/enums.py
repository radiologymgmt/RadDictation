"""Canonical enums for RadScribe Platform (v2.0.0)."""

from enum import StrEnum


class UserRole(StrEnum):
    SUPER_ADMIN = "super_admin"
    DEMO_PRESENTER = "demo_presenter"
    RADIOLOGIST = "radiologist"
    DATASET_CURATOR = "dataset_curator"


class PrimitiveType(StrEnum):
    LINEAR_CALIPER = "linear_caliper"
    BIDIRECTIONAL_CALIPER = "bidirectional_caliper"
    ROI_POLYGON_OR_ELLIPSE = "roi_polygon_or_ellipse"
    ARROW_POINTER = "arrow_pointer"
    TEXT_CALLOUT = "text_callout"


class MeasurementUnit(StrEnum):
    MM = "mm"
    CM = "cm"
    MM2 = "mm2"
    CM2 = "cm2"
    HU = "HU"
    DEG = "deg"
    CM_S = "cm/s"
    RATIO = "ratio"


class EstimatedSide(StrEnum):
    LEFT = "left"
    RIGHT = "right"
    MIDLINE = "midline"
    UNKNOWN = "unknown"


class AnatomyPlane(StrEnum):
    AXIAL = "axial"
    CORONAL = "coronal"
    SAGITTAL = "sagittal"
    OBLIQUE = "oblique"
    UNKNOWN = "unknown"


class ExtractionMethod(StrEnum):
    DICOM_SR = "dicom_sr"
    DICOM_GSPS = "dicom_gsps"
    GEMINI_OCR = "gemini_ocr"
    MANUAL_ENTRY = "manual_entry"


class QARuleType(StrEnum):
    NUMERIC_MISMATCH = "numeric_mismatch"
    UNIT_MISMATCH = "unit_mismatch"
    LATERALITY_SOFT_CHECK = "laterality_soft_check"
    UNREFERENCED_CALIPER = "unreferenced_caliper"
    MISSING_CITATION = "missing_citation"


class QASeverity(StrEnum):
    WARNING = "warning"
    SOFT_NOTICE = "soft_notice"


class QAResolutionAction(StrEnum):
    PENDING = "pending"
    ACCEPT_CALIPER = "accept_caliper"
    KEEP_DICTATED = "keep_dictated"
    DISMISSED = "dismissed"


class LayoutMode(StrEnum):
    GRID_2X2 = "2x2"
    SPLIT_1X2 = "1x2"
    SINGLE_1X1 = "1x1"


class StudyContext(StrEnum):
    CURRENT = "CURRENT"
    PRIOR = "PRIOR"
    UNKNOWN = "UNKNOWN"


class QuadrantId(StrEnum):
    TOP_LEFT = "top_left"
    TOP_RIGHT = "top_right"
    BOTTOM_LEFT = "bottom_left"
    BOTTOM_RIGHT = "bottom_right"
    PRIMARY = "primary"


class SessionStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    SIGNED_OFF = "signed_off"
    ARCHIVED = "archived"


class MarkingEventType(StrEnum):
    CREATED = "marking.created"
    UPDATED = "marking.updated"
    DELETED = "marking.deleted"


class PriorEventType(StrEnum):
    INDEXED = "prior.finding_indexed"
    VERIFIED = "prior.finding_verified"


class QAEventType(StrEnum):
    RAISED = "qa.flag_raised"
    RESOLVED = "qa.flag_resolved"


class MonitorSelectionMode(StrEnum):
    MONITOR_1 = "monitor_1"
    MONITOR_2 = "monitor_2"
    BOTH = "both"


class Laterality(StrEnum):
    LEFT = "left"
    RIGHT = "right"
    BILATERAL = "bilateral"
    MIDLINE = "midline"
    UNSPECIFIED = "unspecified"


class DeltaOpAction(StrEnum):
    UPSERT = "upsert"
    APPEND = "append"
    REPLACE = "replace"
    CLEAR = "clear"


class SafetyFlagCode(StrEnum):
    LATERALITY_CONFLICT = "LATERALITY_CONFLICT"
    MEASUREMENT_UNGROUNDED = "MEASUREMENT_UNGROUNDED"
    ACR_CRITICAL_FINDING = "ACR_CRITICAL_FINDING"
    PLAUSIBILITY_WARNING = "PLAUSIBILITY_WARNING"


class SafetySeverity(StrEnum):
    WARNING = "warning"
    CRITICAL = "critical"


class ParityIssueCode(StrEnum):
    FINDING_MISSING_FROM_IMPRESSION = "FINDING_MISSING_FROM_IMPRESSION"
    SEX_ANATOMY_MISMATCH = "SEX_ANATOMY_MISMATCH"
    CONTRAST_METADATA_INCOMPLETE = "CONTRAST_METADATA_INCOMPLETE"


class CriticalCommMethod(StrEnum):
    PHONE = "Phone"
    SECURE_CHAT = "Secure Chat"
    IN_PERSON = "In Person"
