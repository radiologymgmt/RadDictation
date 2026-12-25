"""State store abstraction backed by Google Cloud Firestore (or seeded In-Memory store for local/tests)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Protocol

from radscribe_schemas import (
    AuditLogEntry,
    CalibrationProfile,
    ClinicalVoiceMacro,
    DemoCasePreset,
    MarkingEvent,
    ModalityConfig,
    PairingToken,
    PriorMarkingRecord,
    QAConfig,
    QAFlagEvent,
    ReportDiffRecord,
    ReportDocument,
    ReportTemplate,
    RuleProposal,
    RuntimeFlags,
    Session,
    SessionDictationState,
    StyleProfile,
    SuggestionRecord,
    UsageTelemetryEvent,
    UserProfile,
    UserRole,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
SEEDS_DIR = REPO_ROOT / "seeds"


class StateStore(Protocol):
    def get_runtime_flags(self) -> RuntimeFlags: ...
    def set_runtime_flags(self, flags: RuntimeFlags) -> RuntimeFlags: ...
    def get_qa_config(self) -> QAConfig: ...
    def set_qa_config(self, cfg: QAConfig) -> QAConfig: ...

    def list_users(self) -> list[UserProfile]: ...
    def get_user(self, user_id: str) -> Optional[UserProfile]: ...
    def upsert_user(self, user: UserProfile) -> UserProfile: ...

    def save_pairing_token(self, token: PairingToken) -> PairingToken: ...
    def get_pairing_token(self, code: str) -> Optional[PairingToken]: ...
    def list_pairing_tokens(self) -> list[PairingToken]: ...
    def save_paired_device(self, workstation_id: str, record: dict[str, Any]) -> None: ...
    def get_paired_device(self, workstation_id: str) -> Optional[dict[str, Any]]: ...
    def list_paired_devices(self) -> list[dict[str, Any]]: ...

    def upsert_session(self, session: Session) -> Session: ...
    def get_session(self, session_id: str) -> Optional[Session]: ...
    def list_sessions(self) -> list[Session]: ...

    def upsert_marking(self, marking: MarkingEvent) -> MarkingEvent: ...
    def get_marking(self, session_id: str, marking_id: str) -> Optional[MarkingEvent]: ...
    def list_markings(self, session_id: str) -> list[MarkingEvent]: ...

    def upsert_prior_marking(self, prior: PriorMarkingRecord) -> PriorMarkingRecord: ...
    def get_prior_marking(self, study_id: str, prior_marking_id: str) -> Optional[PriorMarkingRecord]: ...
    def list_prior_markings(self, study_id: Optional[str] = None) -> list[PriorMarkingRecord]: ...

    def upsert_qa_flag(self, flag: QAFlagEvent) -> QAFlagEvent: ...
    def list_qa_flags(self, session_id: str) -> list[QAFlagEvent]: ...

    def list_templates(self) -> list[ReportTemplate]: ...
    def get_template(self, template_id: str) -> Optional[ReportTemplate]: ...
    def upsert_template(self, template: ReportTemplate) -> ReportTemplate: ...

    def upsert_report(self, report: ReportDocument) -> ReportDocument: ...
    def get_report(self, session_id: str) -> Optional[ReportDocument]: ...

    def list_modalities(self) -> list[ModalityConfig]: ...
    def upsert_modality(self, modality: ModalityConfig) -> ModalityConfig: ...

    def list_calibrations(self) -> list[CalibrationProfile]: ...
    def upsert_calibration(self, profile: CalibrationProfile) -> CalibrationProfile: ...

    def list_demo_cases(self) -> list[DemoCasePreset]: ...
    def upsert_demo_case(self, case: DemoCasePreset) -> DemoCasePreset: ...

    def append_audit_log(self, entry: AuditLogEntry) -> AuditLogEntry: ...
    def list_audit_logs(self, limit: int = 200) -> list[AuditLogEntry]: ...

    def record_usage(self, event: UsageTelemetryEvent) -> UsageTelemetryEvent: ...
    def list_usage(self) -> list[UsageTelemetryEvent]: ...

    def create_suggestion(self, suggestion: SuggestionRecord) -> SuggestionRecord: ...
    def list_suggestions(self, limit: int = 100) -> list[SuggestionRecord]: ...

    def get_dictation_state(self, session_id: str) -> Optional[SessionDictationState]: ...
    def upsert_dictation_state(self, state: SessionDictationState) -> SessionDictationState: ...
    def push_dictation_undo(self, session_id: str, snapshot: dict[str, Any], max_depth: int = 40) -> int: ...
    def pop_dictation_undo(self, session_id: str) -> tuple[Optional[dict[str, Any]], int]: ...
    def clear_dictation_undo(self, session_id: str) -> None: ...

    def list_voice_macros(self) -> list[ClinicalVoiceMacro]: ...
    def upsert_voice_macro(self, macro: ClinicalVoiceMacro) -> ClinicalVoiceMacro: ...

    def list_style_profiles(self) -> list[StyleProfile]: ...
    def upsert_style_profile(self, profile: StyleProfile) -> StyleProfile: ...

    def save_report_diff(self, diff: ReportDiffRecord) -> ReportDiffRecord: ...
    def list_report_diffs(self, limit: int = 500) -> list[ReportDiffRecord]: ...
    def upsert_rule_proposal(self, proposal: RuleProposal) -> RuleProposal: ...
    def get_rule_proposal(self, proposal_id: str) -> Optional[RuleProposal]: ...
    def list_rule_proposals(self, limit: int = 200) -> list[RuleProposal]: ...


class InMemoryStateStore:
    """Seeded in-memory repository for unit tests and zero-dependency local dev."""

    def __init__(self, load_seeds: bool = True) -> None:
        self._runtime_flags = RuntimeFlags(ai_enabled=False, ai_enabled_until=None)
        self._qa_config = QAConfig()
        self._users: dict[str, UserProfile] = {
            "admin_demo": UserProfile(
                user_id="admin_demo",
                email="admin@radscribe.local",
                display_name="Dr. Elena Vance (Admin & Presenter)",
                roles=[UserRole.SUPER_ADMIN, UserRole.DEMO_PRESENTER, UserRole.RADIOLOGIST, UserRole.DATASET_CURATOR],
                created_at=datetime.now(timezone.utc),
            ),
            "rad_demo": UserProfile(
                user_id="rad_demo",
                email="radiologist@radscribe.local",
                display_name="Dr. Marcus Chen (Body Imaging)",
                roles=[UserRole.RADIOLOGIST],
                created_at=datetime.now(timezone.utc),
            ),
        }
        self._pairing_tokens: dict[str, PairingToken] = {}
        self._paired_devices: dict[str, dict[str, Any]] = {}
        self._sessions: dict[str, Session] = {}
        self._markings: dict[str, dict[str, MarkingEvent]] = {}
        self._priors: dict[str, dict[str, PriorMarkingRecord]] = {}
        self._qa_flags: dict[str, dict[str, QAFlagEvent]] = {}
        self._templates: dict[str, ReportTemplate] = {}
        self._reports: dict[str, ReportDocument] = {}
        self._modalities: dict[str, ModalityConfig] = {}
        self._calibrations: dict[str, CalibrationProfile] = {}
        self._demo_cases: dict[str, DemoCasePreset] = {}
        self._audit_logs: list[AuditLogEntry] = []
        self._usage: list[UsageTelemetryEvent] = []
        self._suggestions: list[SuggestionRecord] = []
        self._dictation_states: dict[str, SessionDictationState] = {}
        self._dictation_undo: dict[str, list[dict[str, Any]]] = {}
        from .clinical.templates import DEFAULT_STYLE_PROFILE, DEFAULT_VOICE_MACROS

        self._voice_macros: dict[str, ClinicalVoiceMacro] = {m.macro_id: m for m in DEFAULT_VOICE_MACROS}
        self._style_profiles: dict[str, StyleProfile] = {DEFAULT_STYLE_PROFILE.profile_id: DEFAULT_STYLE_PROFILE}
        self._report_diffs: list[ReportDiffRecord] = []
        self._rule_proposals: dict[str, RuleProposal] = {}

        if load_seeds and SEEDS_DIR.exists():
            self._load_seeds()

    def _load_seeds(self) -> None:
        rf_path = SEEDS_DIR / "runtime_flags.json"
        if rf_path.exists():
            self._runtime_flags = RuntimeFlags.model_validate_json(rf_path.read_text("utf-8"))

        tpl_path = SEEDS_DIR / "ct_cap_template.json"
        if tpl_path.exists():
            tpl = ReportTemplate.model_validate_json(tpl_path.read_text("utf-8"))
            self._templates[tpl.template_id] = tpl

        mod_path = SEEDS_DIR / "modalities.json"
        if mod_path.exists():
            for raw in json.loads(mod_path.read_text("utf-8")):
                mod = ModalityConfig.model_validate(raw)
                self._modalities[mod.modality_id] = mod

        cal_path = SEEDS_DIR / "calibration_mock_pacs_2x2.json"
        if cal_path.exists():
            cal = CalibrationProfile.model_validate_json(cal_path.read_text("utf-8"))
            self._calibrations[cal.profile_id] = cal

        case_path = SEEDS_DIR / "demo_case_ct_cap_01.json"
        if case_path.exists():
            case = DemoCasePreset.model_validate_json(case_path.read_text("utf-8"))
            self._demo_cases[case.case_id] = case
            for pm in case.prior_markings:
                self.upsert_prior_marking(pm)

    def get_runtime_flags(self) -> RuntimeFlags:
        return self._runtime_flags

    def set_runtime_flags(self, flags: RuntimeFlags) -> RuntimeFlags:
        self._runtime_flags = flags
        return flags

    def get_qa_config(self) -> QAConfig:
        return self._qa_config

    def set_qa_config(self, cfg: QAConfig) -> QAConfig:
        self._qa_config = cfg
        return cfg

    def list_users(self) -> list[UserProfile]:
        return list(self._users.values())

    def get_user(self, user_id: str) -> Optional[UserProfile]:
        return self._users.get(user_id)

    def upsert_user(self, user: UserProfile) -> UserProfile:
        self._users[user.user_id] = user
        return user

    def save_pairing_token(self, token: PairingToken) -> PairingToken:
        self._pairing_tokens[token.code] = token
        return token

    def get_pairing_token(self, code: str) -> Optional[PairingToken]:
        return self._pairing_tokens.get(code)

    def list_pairing_tokens(self) -> list[PairingToken]:
        return list(self._pairing_tokens.values())

    def save_paired_device(self, workstation_id: str, record: dict[str, Any]) -> None:
        self._paired_devices[workstation_id] = record

    def get_paired_device(self, workstation_id: str) -> Optional[dict[str, Any]]:
        return self._paired_devices.get(workstation_id)

    def list_paired_devices(self) -> list[dict[str, Any]]:
        return list(self._paired_devices.values())

    def upsert_session(self, session: Session) -> Session:
        self._sessions[session.session_id] = session
        return session

    def get_session(self, session_id: str) -> Optional[Session]:
        return self._sessions.get(session_id)

    def list_sessions(self) -> list[Session]:
        return list(self._sessions.values())

    def upsert_marking(self, marking: MarkingEvent) -> MarkingEvent:
        self._markings.setdefault(marking.session_id, {})[marking.marking_id] = marking
        return marking

    def get_marking(self, session_id: str, marking_id: str) -> Optional[MarkingEvent]:
        return self._markings.get(session_id, {}).get(marking_id)

    def list_markings(self, session_id: str) -> list[MarkingEvent]:
        items = list(self._markings.get(session_id, {}).values())
        return sorted(items, key=lambda m: (m.client_ts_ms, m.sequence_num))

    def upsert_prior_marking(self, prior: PriorMarkingRecord) -> PriorMarkingRecord:
        self._priors.setdefault(prior.study_id, {})[prior.prior_marking_id] = prior
        return prior

    def get_prior_marking(self, study_id: str, prior_marking_id: str) -> Optional[PriorMarkingRecord]:
        return self._priors.get(study_id, {}).get(prior_marking_id)

    def list_prior_markings(self, study_id: Optional[str] = None) -> list[PriorMarkingRecord]:
        if study_id:
            return list(self._priors.get(study_id, {}).values())
        results: list[PriorMarkingRecord] = []
        for study_map in self._priors.values():
            results.extend(study_map.values())
        return results

    def upsert_qa_flag(self, flag: QAFlagEvent) -> QAFlagEvent:
        self._qa_flags.setdefault(flag.session_id, {})[flag.flag_id] = flag
        return flag

    def list_qa_flags(self, session_id: str) -> list[QAFlagEvent]:
        return list(self._qa_flags.get(session_id, {}).values())

    def list_templates(self) -> list[ReportTemplate]:
        return list(self._templates.values())

    def get_template(self, template_id: str) -> Optional[ReportTemplate]:
        return self._templates.get(template_id)

    def upsert_template(self, template: ReportTemplate) -> ReportTemplate:
        self._templates[template.template_id] = template
        return template

    def upsert_report(self, report: ReportDocument) -> ReportDocument:
        self._reports[report.session_id] = report
        return report

    def get_report(self, session_id: str) -> Optional[ReportDocument]:
        return self._reports.get(session_id)

    def list_modalities(self) -> list[ModalityConfig]:
        return list(self._modalities.values())

    def upsert_modality(self, modality: ModalityConfig) -> ModalityConfig:
        self._modalities[modality.modality_id] = modality
        return modality

    def list_calibrations(self) -> list[CalibrationProfile]:
        return list(self._calibrations.values())

    def upsert_calibration(self, profile: CalibrationProfile) -> CalibrationProfile:
        self._calibrations[profile.profile_id] = profile
        return profile

    def list_demo_cases(self) -> list[DemoCasePreset]:
        return list(self._demo_cases.values())

    def upsert_demo_case(self, case: DemoCasePreset) -> DemoCasePreset:
        self._demo_cases[case.case_id] = case
        return case

    def append_audit_log(self, entry: AuditLogEntry) -> AuditLogEntry:
        """Append-only: entries are never updated or deleted."""
        self._audit_logs.append(entry)
        return entry

    def list_audit_logs(self, limit: int = 200) -> list[AuditLogEntry]:
        return list(reversed(self._audit_logs[-limit:]))

    def record_usage(self, event: UsageTelemetryEvent) -> UsageTelemetryEvent:
        self._usage.append(event)
        return event

    def list_usage(self) -> list[UsageTelemetryEvent]:
        return list(self._usage)

    def create_suggestion(self, suggestion: SuggestionRecord) -> SuggestionRecord:
        self._suggestions.append(suggestion)
        return suggestion

    def list_suggestions(self, limit: int = 100) -> list[SuggestionRecord]:
        return list(reversed(self._suggestions[-limit:]))

    def get_dictation_state(self, session_id: str) -> Optional[SessionDictationState]:
        return self._dictation_states.get(session_id)

    def upsert_dictation_state(self, state: SessionDictationState) -> SessionDictationState:
        self._dictation_states[state.session_id] = state
        return state

    def push_dictation_undo(self, session_id: str, snapshot: dict[str, Any], max_depth: int = 40) -> int:
        stack = self._dictation_undo.setdefault(session_id, [])
        stack.append(snapshot)
        if len(stack) > max_depth:
            del stack[:-max_depth]
        return len(stack)

    def pop_dictation_undo(self, session_id: str) -> tuple[Optional[dict[str, Any]], int]:
        stack = self._dictation_undo.get(session_id, [])
        if not stack:
            return None, 0
        snap = stack.pop()
        return snap, len(stack)

    def clear_dictation_undo(self, session_id: str) -> None:
        self._dictation_undo[session_id] = []

    def list_voice_macros(self) -> list[ClinicalVoiceMacro]:
        return list(self._voice_macros.values())

    def upsert_voice_macro(self, macro: ClinicalVoiceMacro) -> ClinicalVoiceMacro:
        self._voice_macros[macro.macro_id] = macro
        return macro

    def list_style_profiles(self) -> list[StyleProfile]:
        return list(self._style_profiles.values())

    def upsert_style_profile(self, profile: StyleProfile) -> StyleProfile:
        self._style_profiles[profile.profile_id] = profile
        return profile

    def save_report_diff(self, diff: ReportDiffRecord) -> ReportDiffRecord:
        self._report_diffs.append(diff)
        return diff

    def list_report_diffs(self, limit: int = 500) -> list[ReportDiffRecord]:
        return list(reversed(self._report_diffs[-limit:]))

    def upsert_rule_proposal(self, proposal: RuleProposal) -> RuleProposal:
        self._rule_proposals[proposal.proposal_id] = proposal
        return proposal

    def get_rule_proposal(self, proposal_id: str) -> Optional[RuleProposal]:
        return self._rule_proposals.get(proposal_id)

    def list_rule_proposals(self, limit: int = 200) -> list[RuleProposal]:
        items = list(self._rule_proposals.values())
        items.sort(key=lambda p: p.created_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        return items[:limit]


class GoogleFirestoreStateStore(InMemoryStateStore):
    """Firestore-backed store for GCP Cloud Run and Firestore Emulator.

    Persists runtime flags, sessions, markings, priors, templates, modalities,
    calibrations, demo cases, usage telemetry, and append-only audit logs directly
    to Firestore collections matching infra/firebase/firestore.rules, falling back
    to bundled seeds if Firestore has not been seeded yet.
    """

    def __init__(self, project_id: str) -> None:
        from google.cloud import firestore  # type: ignore

        super().__init__(load_seeds=True)
        self._db = firestore.Client(project=project_id)

    def get_runtime_flags(self) -> RuntimeFlags:
        snap = self._db.collection("system_config").document("runtime_flags").get()
        if not snap.exists:
            return RuntimeFlags(ai_enabled=False, ai_enabled_until=None)
        return RuntimeFlags.model_validate(snap.to_dict())

    def set_runtime_flags(self, flags: RuntimeFlags) -> RuntimeFlags:
        self._db.collection("system_config").document("runtime_flags").set(flags.model_dump(mode="json"))
        return flags

    def get_qa_config(self) -> QAConfig:
        snap = self._db.collection("system_config").document("qa_config").get()
        if snap.exists:
            return QAConfig.model_validate(snap.to_dict())
        return super().get_qa_config()

    def set_qa_config(self, cfg: QAConfig) -> QAConfig:
        super().set_qa_config(cfg)
        self._db.collection("system_config").document("qa_config").set(cfg.model_dump(mode="json"))
        return cfg

    def list_users(self) -> list[UserProfile]:
        docs = [UserProfile.model_validate(d.to_dict()) for d in self._db.collection("users").limit(200).stream()]
        if docs:
            merged = {u.user_id: u for u in super().list_users()}
            for u in docs:
                merged[u.user_id] = u
            return list(merged.values())
        return super().list_users()

    def get_user(self, user_id: str) -> Optional[UserProfile]:
        snap = self._db.collection("users").document(user_id).get()
        if snap.exists:
            return UserProfile.model_validate(snap.to_dict())
        return super().get_user(user_id)

    def upsert_user(self, user: UserProfile) -> UserProfile:
        super().upsert_user(user)
        self._db.collection("users").document(user.user_id).set(user.model_dump(mode="json"))
        return user

    def save_pairing_token(self, token: PairingToken) -> PairingToken:
        super().save_pairing_token(token)
        self._db.collection("pairing_tokens").document(token.code).set(token.model_dump(mode="json"))
        return token

    def get_pairing_token(self, code: str) -> Optional[PairingToken]:
        snap = self._db.collection("pairing_tokens").document(code).get()
        if snap.exists:
            return PairingToken.model_validate(snap.to_dict())
        return super().get_pairing_token(code)

    def list_pairing_tokens(self) -> list[PairingToken]:
        docs = [PairingToken.model_validate(d.to_dict()) for d in self._db.collection("pairing_tokens").limit(100).stream()]
        return docs or super().list_pairing_tokens()

    def save_paired_device(self, workstation_id: str, record: dict[str, Any]) -> None:
        super().save_paired_device(workstation_id, record)
        self._db.collection("paired_devices").document(workstation_id).set(record)

    def get_paired_device(self, workstation_id: str) -> Optional[dict[str, Any]]:
        snap = self._db.collection("paired_devices").document(workstation_id).get()
        if snap.exists:
            return dict(snap.to_dict() or {})
        return super().get_paired_device(workstation_id)

    def list_paired_devices(self) -> list[dict[str, Any]]:
        docs = [dict(d.to_dict() or {}) for d in self._db.collection("paired_devices").limit(200).stream()]
        return docs or super().list_paired_devices()

    def upsert_session(self, session: Session) -> Session:
        super().upsert_session(session)
        self._db.collection("sessions").document(session.session_id).set(session.model_dump(mode="json"))
        return session

    def get_session(self, session_id: str) -> Optional[Session]:
        snap = self._db.collection("sessions").document(session_id).get()
        if snap.exists:
            return Session.model_validate(snap.to_dict())
        return super().get_session(session_id)

    def list_sessions(self) -> list[Session]:
        docs = [Session.model_validate(d.to_dict()) for d in self._db.collection("sessions").limit(100).stream()]
        return docs or super().list_sessions()

    def upsert_marking(self, marking: MarkingEvent) -> MarkingEvent:
        super().upsert_marking(marking)
        (
            self._db.collection("sessions")
            .document(marking.session_id)
            .collection("markings")
            .document(marking.marking_id)
            .set(marking.model_dump(mode="json"))
        )
        return marking

    def get_marking(self, session_id: str, marking_id: str) -> Optional[MarkingEvent]:
        snap = (
            self._db.collection("sessions")
            .document(session_id)
            .collection("markings")
            .document(marking_id)
            .get()
        )
        if snap.exists:
            return MarkingEvent.model_validate(snap.to_dict())
        return super().get_marking(session_id, marking_id)

    def list_markings(self, session_id: str) -> list[MarkingEvent]:
        docs = [
            MarkingEvent.model_validate(d.to_dict())
            for d in self._db.collection("sessions").document(session_id).collection("markings").limit(200).stream()
        ]
        if docs:
            return sorted(docs, key=lambda m: (m.client_ts_ms, m.sequence_num))
        return super().list_markings(session_id)

    def upsert_prior_marking(self, prior: PriorMarkingRecord) -> PriorMarkingRecord:
        super().upsert_prior_marking(prior)
        study_ref = self._db.collection("prior_studies").document(prior.study_id)
        study_ref.set({"study_id": prior.study_id, "updated_at": datetime.now(timezone.utc).isoformat()}, merge=True)
        study_ref.collection("markings").document(prior.prior_marking_id).set(prior.model_dump(mode="json"))
        return prior

    def get_prior_marking(self, study_id: str, prior_marking_id: str) -> Optional[PriorMarkingRecord]:
        snap = (
            self._db.collection("prior_studies")
            .document(study_id)
            .collection("markings")
            .document(prior_marking_id)
            .get()
        )
        if snap.exists:
            return PriorMarkingRecord.model_validate(snap.to_dict())
        return super().get_prior_marking(study_id, prior_marking_id)

    def list_prior_markings(self, study_id: Optional[str] = None) -> list[PriorMarkingRecord]:
        try:
            if study_id:
                docs = [
                    PriorMarkingRecord.model_validate(d.to_dict())
                    for d in self._db.collection("prior_studies").document(study_id).collection("markings").limit(200).stream()
                ]
                return docs or super().list_prior_markings(study_id)

            # Avoid unindexed collection_group range queries: enumerate prior_studies documents directly
            results: list[PriorMarkingRecord] = []
            for study_ref in self._db.collection("prior_studies").list_documents():
                for d in study_ref.collection("markings").limit(100).stream():
                    data = d.to_dict()
                    if data and "prior_marking_id" in data:
                        results.append(PriorMarkingRecord.model_validate(data))
            return results or super().list_prior_markings(None)
        except Exception:
            return super().list_prior_markings(study_id)

    def list_templates(self) -> list[ReportTemplate]:
        docs = [ReportTemplate.model_validate(d.to_dict()) for d in self._db.collection("report_templates").limit(100).stream()]
        if docs:
            merged = {t.template_id: t for t in super().list_templates()}
            for t in docs:
                merged[t.template_id] = t
            return list(merged.values())
        return super().list_templates()

    def get_template(self, template_id: str) -> Optional[ReportTemplate]:
        snap = self._db.collection("report_templates").document(template_id).get()
        if snap.exists:
            return ReportTemplate.model_validate(snap.to_dict())
        return super().get_template(template_id)

    def upsert_template(self, template: ReportTemplate) -> ReportTemplate:
        super().upsert_template(template)
        self._db.collection("report_templates").document(template.template_id).set(template.model_dump(mode="json"))
        return template

    def upsert_report(self, report: ReportDocument) -> ReportDocument:
        super().upsert_report(report)
        (
            self._db.collection("sessions")
            .document(report.session_id)
            .collection("reports")
            .document("current")
            .set(report.model_dump(mode="json"))
        )
        return report

    def get_report(self, session_id: str) -> Optional[ReportDocument]:
        snap = (
            self._db.collection("sessions")
            .document(session_id)
            .collection("reports")
            .document("current")
            .get()
        )
        if snap.exists:
            return ReportDocument.model_validate(snap.to_dict())
        return super().get_report(session_id)

    def upsert_qa_flag(self, flag: QAFlagEvent) -> QAFlagEvent:
        super().upsert_qa_flag(flag)
        (
            self._db.collection("sessions")
            .document(flag.session_id)
            .collection("qa_flags")
            .document(flag.flag_id)
            .set(flag.model_dump(mode="json"))
        )
        return flag

    def list_qa_flags(self, session_id: str) -> list[QAFlagEvent]:
        docs = [
            QAFlagEvent.model_validate(d.to_dict())
            for d in self._db.collection("sessions").document(session_id).collection("qa_flags").limit(200).stream()
        ]
        return docs or super().list_qa_flags(session_id)

    def list_modalities(self) -> list[ModalityConfig]:
        docs = [ModalityConfig.model_validate(d.to_dict()) for d in self._db.collection("modalities").limit(50).stream()]
        return docs or super().list_modalities()

    def upsert_modality(self, modality: ModalityConfig) -> ModalityConfig:
        super().upsert_modality(modality)
        self._db.collection("modalities").document(modality.modality_id).set(modality.model_dump(mode="json"))
        return modality

    def list_calibrations(self) -> list[CalibrationProfile]:
        docs = [CalibrationProfile.model_validate(d.to_dict()) for d in self._db.collection("calibration_profiles").limit(50).stream()]
        return docs or super().list_calibrations()

    def upsert_calibration(self, profile: CalibrationProfile) -> CalibrationProfile:
        super().upsert_calibration(profile)
        self._db.collection("calibration_profiles").document(profile.profile_id).set(profile.model_dump(mode="json"))
        return profile

    def list_demo_cases(self) -> list[DemoCasePreset]:
        docs = [DemoCasePreset.model_validate(d.to_dict()) for d in self._db.collection("demo_cases").limit(50).stream()]
        return docs or super().list_demo_cases()

    def upsert_demo_case(self, case: DemoCasePreset) -> DemoCasePreset:
        super().upsert_demo_case(case)
        self._db.collection("demo_cases").document(case.case_id).set(case.model_dump(mode="json"))
        return case

    def append_audit_log(self, entry: AuditLogEntry) -> AuditLogEntry:
        super().append_audit_log(entry)
        self._db.collection("audit_logs").document(entry.entry_id).create(entry.model_dump(mode="json"))
        return entry

    def list_audit_logs(self, limit: int = 200) -> list[AuditLogEntry]:
        docs = self._db.collection("audit_logs").order_by("timestamp", direction="DESCENDING").limit(limit).stream()
        return [AuditLogEntry.model_validate(d.to_dict()) for d in docs]

    def record_usage(self, event: UsageTelemetryEvent) -> UsageTelemetryEvent:
        super().record_usage(event)
        self._db.collection("usage_telemetry").document(event.usage_id).create(event.model_dump(mode="json"))
        return event

    def list_usage(self) -> list[UsageTelemetryEvent]:
        docs = [UsageTelemetryEvent.model_validate(d.to_dict()) for d in self._db.collection("usage_telemetry").limit(500).stream()]
        return docs or super().list_usage()

    def create_suggestion(self, suggestion: SuggestionRecord) -> SuggestionRecord:
        super().create_suggestion(suggestion)
        self._db.collection("suggestions").document(suggestion.suggestion_id).create(suggestion.model_dump(mode="json"))
        return suggestion

    def list_suggestions(self, limit: int = 100) -> list[SuggestionRecord]:
        docs = (
            self._db.collection("suggestions")
            .order_by("created_at", direction="DESCENDING")
            .limit(limit)
            .stream()
        )
        return [SuggestionRecord.model_validate(d.to_dict()) for d in docs]

    def get_dictation_state(self, session_id: str) -> Optional[SessionDictationState]:
        snap = (
            self._db.collection("sessions")
            .document(session_id)
            .collection("dictation_state")
            .document("current")
            .get()
        )
        if snap.exists:
            return SessionDictationState.model_validate(snap.to_dict())
        return super().get_dictation_state(session_id)

    def upsert_dictation_state(self, state: SessionDictationState) -> SessionDictationState:
        super().upsert_dictation_state(state)
        (
            self._db.collection("sessions")
            .document(state.session_id)
            .collection("dictation_state")
            .document("current")
            .set(state.model_dump(mode="json"))
        )
        return state

    def push_dictation_undo(self, session_id: str, snapshot: dict[str, Any], max_depth: int = 40) -> int:
        doc_ref = (
            self._db.collection("sessions")
            .document(session_id)
            .collection("dictation_state")
            .document("undo_stack")
        )
        snap = doc_ref.get()
        stack: list[dict[str, Any]] = list(snap.to_dict().get("items", [])) if snap.exists else []
        stack.append(snapshot)
        if len(stack) > max_depth:
            stack = stack[-max_depth:]
        doc_ref.set({"items": stack})
        return len(stack)

    def pop_dictation_undo(self, session_id: str) -> tuple[Optional[dict[str, Any]], int]:
        doc_ref = (
            self._db.collection("sessions")
            .document(session_id)
            .collection("dictation_state")
            .document("undo_stack")
        )
        snap = doc_ref.get()
        stack: list[dict[str, Any]] = list(snap.to_dict().get("items", [])) if snap.exists else []
        if not stack:
            return None, 0
        popped = stack.pop()
        doc_ref.set({"items": stack})
        return popped, len(stack)

    def clear_dictation_undo(self, session_id: str) -> None:
        super().clear_dictation_undo(session_id)
        (
            self._db.collection("sessions")
            .document(session_id)
            .collection("dictation_state")
            .document("undo_stack")
            .set({"items": []})
        )

    def list_voice_macros(self) -> list[ClinicalVoiceMacro]:
        docs = [ClinicalVoiceMacro.model_validate(d.to_dict()) for d in self._db.collection("voice_macros").limit(100).stream()]
        if docs:
            merged = {m.macro_id: m for m in super().list_voice_macros()}
            for m in docs:
                merged[m.macro_id] = m
            return list(merged.values())
        return super().list_voice_macros()

    def upsert_voice_macro(self, macro: ClinicalVoiceMacro) -> ClinicalVoiceMacro:
        super().upsert_voice_macro(macro)
        self._db.collection("voice_macros").document(macro.macro_id).set(macro.model_dump(mode="json"))
        return macro

    def list_style_profiles(self) -> list[StyleProfile]:
        docs = [StyleProfile.model_validate(d.to_dict()) for d in self._db.collection("style_profiles").limit(50).stream()]
        return docs or super().list_style_profiles()

    def upsert_style_profile(self, profile: StyleProfile) -> StyleProfile:
        super().upsert_style_profile(profile)
        self._db.collection("style_profiles").document(profile.profile_id).set(profile.model_dump(mode="json"))
        return profile

    def save_report_diff(self, diff: ReportDiffRecord) -> ReportDiffRecord:
        super().save_report_diff(diff)
        self._db.collection("report_diffs").document(diff.diff_id).set(diff.model_dump(mode="json"))
        return diff

    def list_report_diffs(self, limit: int = 500) -> list[ReportDiffRecord]:
        docs = (
            self._db.collection("report_diffs")
            .order_by("signed_at", direction="DESCENDING")
            .limit(limit)
            .stream()
        )
        items = [ReportDiffRecord.model_validate(d.to_dict()) for d in docs]
        return items or super().list_report_diffs(limit=limit)

    def upsert_rule_proposal(self, proposal: RuleProposal) -> RuleProposal:
        super().upsert_rule_proposal(proposal)
        self._db.collection("rule_proposals").document(proposal.proposal_id).set(proposal.model_dump(mode="json"))
        return proposal

    def get_rule_proposal(self, proposal_id: str) -> Optional[RuleProposal]:
        snap = self._db.collection("rule_proposals").document(proposal_id).get()
        if snap.exists:
            return RuleProposal.model_validate(snap.to_dict())
        return super().get_rule_proposal(proposal_id)

    def list_rule_proposals(self, limit: int = 200) -> list[RuleProposal]:
        docs = (
            self._db.collection("rule_proposals")
            .order_by("created_at", direction="DESCENDING")
            .limit(limit)
            .stream()
        )
        items = [RuleProposal.model_validate(d.to_dict()) for d in docs]
        return items or super().list_rule_proposals(limit=limit)
