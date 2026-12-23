"""Automated Weekly / Monthly / Quarterly report-diff review & clinician-approved rule hard-coding engine.

Strictly Non-SaMD:
- Captures de-identified (initial -> finalized) text diffs on report Copy/Sign.
- Never silently mutates diagnostic behavior: every recurring phrasing, rounding, unit, or template
  proposal enters a pending review queue for explicit human approval (per-user or practice-wide)
  with full audit logging and one-click rollback.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from radscribe_schemas import (
    FieldDiffItem,
    FieldState,
    ReportDiffRecord,
    RuleProposal,
)

from ..store import StateStore
from .interop import deidentify_prior_reports_in_memory

_NUM_UNIT_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:mm|cm|mL|cc|HU)\b", re.IGNORECASE)


def _classify_edit(initial_text: str, final_text: str) -> Literal["phrasing", "rounding", "unit", "structure", "addition"]:
    init_nums = _NUM_UNIT_RE.findall(initial_text)
    fin_nums = _NUM_UNIT_RE.findall(final_text)
    if init_nums != fin_nums and init_nums and fin_nums:
        init_units = {m.split()[-1].lower() for m in init_nums if len(m.split()) > 1}
        fin_units = {m.split()[-1].lower() for m in fin_nums if len(m.split()) > 1}
        if init_units != fin_units:
            return "unit"
        return "rounding"
    if final_text.startswith(initial_text.rstrip(".")) and len(final_text) > len(initial_text) + 4:
        return "addition"
    if "\n" in final_text and "\n" not in initial_text:
        return "structure"
    return "phrasing"


def build_deidentified_report_diff(
    *,
    session_id: str,
    radiologist_id: str,
    template_id: str,
    modality: str,
    initial_fields: dict[str, str],
    final_fields: dict[str, FieldState | str],
) -> Optional[ReportDiffRecord]:
    """Compare pre-sign/initial field text vs. finalized signed text, scrubbing PHI in-memory."""
    diffs: list[FieldDiffItem] = []
    for fid, fin_val in final_fields.items():
        fin_raw = fin_val.text if isinstance(fin_val, FieldState) else str(fin_val)
        init_raw = initial_fields.get(fid, "")
        if not init_raw or not fin_raw or init_raw.strip() == fin_raw.strip():
            continue
        scrub_init_res = deidentify_prior_reports_in_memory(raw_text=init_raw.strip())
        scrub_fin_res = deidentify_prior_reports_in_memory(raw_text=fin_raw.strip())
        scrub_init = scrub_init_res["previews"][0]["scrubbed_text"] if scrub_init_res["previews"] else init_raw.strip()
        scrub_fin = scrub_fin_res["previews"][0]["scrubbed_text"] if scrub_fin_res["previews"] else fin_raw.strip()
        if scrub_init == scrub_fin:
            continue
        diffs.append(
            FieldDiffItem(
                field_id=fid,
                initial_text=scrub_init,
                final_text=scrub_fin,
                edit_type=_classify_edit(scrub_init, scrub_fin),
            )
        )
    if not diffs:
        return None
    return ReportDiffRecord(
        session_id=session_id,
        radiologist_id=radiologist_id,
        template_id=template_id,
        modality=modality,
        signed_at=datetime.now(timezone.utc),
        field_diffs=diffs,
    )


def run_cadence_diff_review(
    *,
    store: StateStore,
    cadence: Literal["weekly", "monthly", "quarterly"],
    min_user_occurrences: int = 2,
    min_practice_users: int = 2,
) -> list[RuleProposal]:
    """Analyze de-identified sign-off diffs for the requested cadence and enqueue review proposals."""
    now = datetime.now(timezone.utc)
    lookback_days = 7 if cadence == "weekly" else (30 if cadence == "monthly" else 90)
    cutoff = now - timedelta(days=lookback_days)

    all_diffs = store.list_report_diffs(limit=500)
    recent = [
        d
        for d in all_diffs
        if d.signed_at is None or (d.signed_at.replace(tzinfo=timezone.utc) if d.signed_at.tzinfo is None else d.signed_at) >= cutoff
    ]

    existing = store.list_rule_proposals(limit=300)
    existing_keys = {
        (p.cadence, p.scope, p.radiologist_id, p.template_id, p.field_id, p.before_example, p.after_example)
        for p in existing
        if p.status in ("pending_review", "approved")
    }

    created: list[RuleProposal] = []

    if cadence == "weekly":
        # Per-radiologist recurring phrasing, rounding, and unit rules
        # Key: (radiologist_id, template_id, modality, field_id, before, after)
        grouped: dict[tuple[str, str, str, str, str, str], list[FieldDiffItem]] = defaultdict(list)
        total_by_user_field: dict[tuple[str, str, str], int] = defaultdict(int)

        for rec in recent:
            for item in rec.field_diffs:
                total_by_user_field[(rec.radiologist_id, rec.template_id, item.field_id)] += 1
                grouped[(rec.radiologist_id, rec.template_id, rec.modality, item.field_id, item.initial_text, item.final_text)].append(item)

        for (rad_id, tpl_id, mod, fid, before, after), items in grouped.items():
            if len(items) < min_user_occurrences:
                continue
            denom = max(1, total_by_user_field[(rad_id, tpl_id, fid)])
            consistency = round((len(items) / denom) * 100.0, 1)
            if consistency < 60.0:
                continue
            dedup = ("weekly", "user", rad_id, tpl_id, fid, before, after)
            if dedup in existing_keys:
                continue
            edit_kind = items[0].edit_type
            rule_kind: Literal["phrasing_replace", "rounding_unit", "sub_template"] = (
                "rounding_unit" if edit_kind in ("rounding", "unit") else ("sub_template" if edit_kind == "addition" else "phrasing_replace")
            )
            prop = RuleProposal(
                cadence="weekly",
                scope="user",
                radiologist_id=rad_id,
                template_id=tpl_id,
                modality=mod,
                field_id=fid,
                rule_kind=rule_kind,
                title=f"Hard-code {rad_id} {edit_kind} rule in {fid} ({tpl_id})",
                before_example=before,
                after_example=after,
                occurrence_count=len(items),
                consistency_pct=consistency,
                contributing_users=[rad_id],
                status="pending_review",
                created_at=now,
            )
            store.upsert_rule_proposal(prop)
            created.append(prop)

    elif cadence == "monthly":
        # Cross-user consistent edits -> Practice-wide template baseline promotion
        grouped_prac: dict[tuple[str, str, str, str, str], set[str]] = defaultdict(set)
        counts_prac: dict[tuple[str, str, str, str, str], int] = defaultdict(int)
        for rec in recent:
            for item in rec.field_diffs:
                k = (rec.template_id, rec.modality, item.field_id, item.initial_text, item.final_text)
                grouped_prac[k].add(rec.radiologist_id)
                counts_prac[k] += 1

        for (tpl_id, mod, fid, before, after), users in grouped_prac.items():
            if len(users) < min_practice_users:
                continue
            dedup = ("monthly", "practice", None, tpl_id, fid, before, after)
            if dedup in existing_keys:
                continue
            prop = RuleProposal(
                cadence="monthly",
                scope="practice",
                radiologist_id=None,
                template_id=tpl_id,
                modality=mod,
                field_id=fid,
                rule_kind="template_baseline",
                title=f"Promote cross-user baseline update for {tpl_id} → {fid} ({len(users)} radiologists)",
                before_example=before,
                after_example=after,
                occurrence_count=counts_prac[(tpl_id, mod, fid, before, after)],
                consistency_pct=100.0,
                contributing_users=sorted(users),
                status="pending_review",
                created_at=now,
            )
            store.upsert_rule_proposal(prop)
            created.append(prop)

    else:
        # Quarterly hygiene & governance summary proposal
        total_diffs = len(recent)
        by_template: dict[str, int] = defaultdict(int)
        for rec in recent:
            by_template[rec.template_id] += len(rec.field_diffs)
        top_tpl = max(by_template.items(), key=lambda kv: kv[1])[0] if by_template else "us_abdomen_complete"
        summary_before = f"90-day governance audit: {total_diffs} signed report diff(s) analyzed across {len(by_template)} template(s)."
        summary_after = f"Highest edit volume in '{top_tpl}'. Review and archive unused macros or promote standardized baselines."
        dedup = ("quarterly", "practice", None, top_tpl, None, summary_before, summary_after)
        if dedup not in existing_keys:
            prop = RuleProposal(
                cadence="quarterly",
                scope="practice",
                radiologist_id=None,
                template_id=top_tpl,
                modality="ALL",
                field_id=None,
                rule_kind="hygiene_archive",
                title=f"Quarterly Template Hygiene & Macro Audit ({now.strftime('%Y-Q')}{(now.month - 1) // 3 + 1})",
                before_example=summary_before,
                after_example=summary_after,
                occurrence_count=max(1, total_diffs),
                consistency_pct=100.0,
                contributing_users=sorted({r.radiologist_id for r in recent}),
                status="pending_review",
                created_at=now,
            )
            store.upsert_rule_proposal(prop)
            created.append(prop)

    return created


def resolve_rule_proposal(
    *,
    store: StateStore,
    proposal_id: str,
    action: Literal["approve", "dismiss", "rollback"],
    actor_user_id: str,
) -> Optional[RuleProposal]:
    """Approve (hard-coding rule into StyleProfile), dismiss, or roll back a cadence rule proposal."""
    prop = store.get_rule_proposal(proposal_id)
    if prop is None:
        return None

    now = datetime.now(timezone.utc)
    new_status: Literal["approved", "dismissed", "rolled_back"] = (
        "approved" if action == "approve" else ("dismissed" if action == "dismiss" else "rolled_back")
    )

    # Apply or roll back hard-coded deterministic replacement inside the target StyleProfile
    if prop.rule_kind in ("phrasing_replace", "rounding_unit", "template_baseline"):
        target_profile_id = (
            f"style_user_{prop.radiologist_id}" if (prop.scope == "user" and prop.radiologist_id) else "style_practice_default"
        )
        profiles = store.list_style_profiles()
        prof = next((p for p in profiles if p.profile_id == target_profile_id), None)
        if prof is None:
            from .templates import DEFAULT_STYLE_PROFILE

            prof = DEFAULT_STYLE_PROFILE.model_copy(
                update={
                    "profile_id": target_profile_id,
                    "radiologist_name": prop.radiologist_id or "Practice Standard (All Users)",
                    "modality": prop.modality if prop.modality in ("ALL", "XR", "CT", "MRI", "CT_CAP", "US") else "ALL",
                    "hardcoded_replacements": {},
                }
            )
        repls = dict(prof.hardcoded_replacements)
        rules = list(prof.phrasing_rules)
        rule_desc = f"[{prop.cadence.upper()} {prop.scope.upper()}] Replace '{prop.before_example[:60]}' -> '{prop.after_example[:60]}'"

        if action == "approve":
            repls[prop.before_example] = prop.after_example
            if rule_desc not in rules:
                rules.append(rule_desc)
        elif action == "rollback":
            repls.pop(prop.before_example, None)
            rules = [r for r in rules if r != rule_desc]

        store.upsert_style_profile(
            prof.model_copy(update={"hardcoded_replacements": repls, "phrasing_rules": rules, "updated_at": now})
        )

    updated = prop.model_copy(
        update={
            "status": new_status,
            "resolved_at": now,
            "resolved_by": actor_user_id,
        }
    )
    return store.upsert_rule_proposal(updated)
