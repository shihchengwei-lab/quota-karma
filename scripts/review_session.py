"""Single writer for pinned PR reviews in a private workspace."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import disclosure
import follow_up
import review_comments
import review_execution
import review_findings
import review_plan
from case_views import (
    _review_sessions,
    _session,
    check_view_targets,
    current_findings,
    finding_delivery,
    get_finding,
    pending_publications,
    private_referral_only,
    public_comments,
    refresh_views,
)
from review_comments import comment_reports, discard_drafts, replay_receipt
from review_identity import (
    COMMIT,
    PR_URL,
    canonical,
    changed_files_manifest,
    digest,
    file_sha256,
    normalize_pr_url,
    session_id,
)
from review_plan import BOUNDARIES, get_slice, normalize_plan, plan_identity
from review_policy import require_public_policy
from review_progress import get_result, maybe_complete, obligation_view, pending_work, triage_view
from review_registry import (
    SCHEMA_VERSION,
    SESSION_SCHEMA_VERSION,
    WORKFLOW_VERSION,
    case_view,
    empty_registry,
    find_case,
    load_registry,
    read_facts,
    reviewing_session,
    session_snapshot,
    validate_registry,
)
from workspace import REGISTRY, Workspace, as_json


class ReviewStore:
    """The only writer for review sessions and their comments."""

    def __init__(self, workspace: Workspace):
        self.workspace = workspace
        self._data = read_facts(load_registry(workspace))
        self.generation = self._data.get("generation", 0)

    @property
    def data(self) -> dict:
        return {key: ([case_view(case) for case in value] if key == "cases" else deepcopy(value))
                for key, value in self._data.items()}

    def case(self, pr_url: str) -> dict | None:
        case = self._case(pr_url)
        return case_view(case) if case else None

    def current(self, pr_url: str) -> dict:
        return session_snapshot(self._current(pr_url))

    def active(self, pr_url: str) -> dict:
        return session_snapshot(self._active(pr_url))

    def active_if_any(self, pr_url: str) -> dict | None:
        session = reviewing_session(self._case(pr_url), optional=True)
        return session_snapshot(session) if session else None

    def _current(self, pr_url: str) -> dict[str, Any]:
        return _session(self._case(pr_url))

    def _active(self, pr_url: str) -> dict[str, Any]:
        return reviewing_session(self._case(pr_url))

    def refresh_views(self) -> None:
        with self.workspace.locked():
            refresh_views(self.workspace, load_registry(self.workspace))

    def _case(self, pr_url: str, *, create: bool = False) -> dict[str, Any] | None:
        key = normalize_pr_url(pr_url)
        existing = find_case(self._data["cases"], key)
        if existing is not None or not create:
            return existing
        case = {
            "pr_url": key, "review_number": None, "lifecycle": None,
            "review": {"kind": "sessions", "current_session_id": None, "sessions": []},
        }
        self._data["cases"].append(case)
        return case

    def save(self) -> None:
        output = self.data
        if any("finding_revisions" in s for case in output["cases"] for s in _review_sessions(case)):
            output["workflow_version"] = WORKFLOW_VERSION
        if output["workflow_version"] == "2.2" and any(
                "comments" in s for case in output["cases"] for s in _review_sessions(case)):
            output["workflow_version"] = "2.3"
        issues = validate_registry(output)
        if issues:
            raise ValueError("Invalid update: " + "; ".join(f"{x['field']} {x['message']}" for x in issues))
        with self.workspace.locked():
            current = load_registry(self.workspace)
            if current.get("generation", 0) != self.generation:
                raise ValueError("Concurrent registry update. Reload and try again")
            output["generation"] = self.generation + 1
            output["cases"] = sorted(output["cases"], key=lambda item: (
                item.get("review_number") is None, item.get("review_number") or 0, item["pr_url"]
            ))
            output["updated_at"] = datetime.now(timezone.utc).isoformat()
            check_view_targets(self.workspace)
            self.workspace.replace_generated(REGISTRY, as_json(output))
            self._data, self.generation = read_facts(deepcopy(output)), output["generation"]
            try:
                refresh_views(self.workspace, output)
            except (OSError, ValueError) as exc:
                raise ValueError("Case saved. Run review_cases.py refresh to repair the views.") from exc

    def screen_out(self, pr_url: str, *, reason: str, stage: str, reviewed_at: str,
                   review_number: int | None = None) -> dict[str, Any]:
        if stage not in {"screen", "dedup"} or not reason.strip():
            raise ValueError("Provide the screening stage and reason")
        case = self._case(pr_url, create=True)
        if case["review"]["kind"] == "legacy_unknown" or _review_sessions(case) or public_comments(case):
            raise ValueError("Cannot screen out an existing review")
        case.update(review_number=review_number or case.get("review_number"),
                    stop={"stage": stage, "reason": reason.strip(), "at": reviewed_at})
        case["review"] = {"kind": "screened_out"}
        self.save()
        return case

    def start(self, pr_url: str, base: str, head: str, changed_files: list[dict[str, Any]],
              plan: dict[str, Any], *, review_number: int | None = None,
              authorization: dict | None = None) -> dict[str, Any]:
        if not (COMMIT.fullmatch(base) and COMMIT.fullmatch(head)):
            raise ValueError("Supply full base and head commit IDs")
        files = changed_files_manifest(changed_files)
        slices = normalize_plan(plan, files)
        wanted = session_id(pr_url, base, head, files)
        case = self._case(pr_url, create=True)
        if case["review"].get("kind") != "sessions":
            if case["review"].get("kind") != "screened_out" or public_comments(case):
                raise ValueError("Cannot start a session for this case")
            case["review"] = {"kind": "sessions", "current_session_id": None, "sessions": []}
        if pending_publications(case):
            raise ValueError("Reconcile uncertain publication before starting a new session")
        for existing in case["review"]["sessions"]:
            if existing["id"] == wanted:
                if case["review"]["current_session_id"] != wanted:
                    raise ValueError("Cannot reuse a superseded session")
                if existing["plan_digest"] != digest(plan_identity(slices)):
                    raise ValueError("The same snapshot already has a different plan")
                return session_snapshot(existing)
        current_id = case["review"].get("current_session_id")
        if current_id:
            previous = _session(case, current_id)
            if previous["status"]["kind"] == "reviewing":
                previous["status"] = {"kind": "superseded", "at": datetime.now(timezone.utc).isoformat()}
        session = {
            "schema_version": SESSION_SCHEMA_VERSION, "id": wanted, "base": base, "head": head,
            "changed_files": files, "slices": slices, "plan_digest": digest(plan_identity(slices)),
            "findings": [], "status": {"kind": "reviewing"},
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
        if authorization is not None:
            session["authorization"] = deepcopy(authorization)
            session["calls"] = []
        case["review"].update(current_session_id=wanted)
        case["review"]["sessions"].append(session)
        case["review_number"] = review_number or case.get("review_number")
        case.pop("stop", None)
        self.save()
        return session_snapshot(session)

    def renew_authorization(self, pr_url: str, grant: dict) -> dict:
        result = review_execution.renew_authorization(self._active(pr_url), grant)
        self.save()
        return result

    def value_context(self, pr_url: str) -> dict:
        return review_execution.value_context(self._active(pr_url))

    def assess_value(self, pr_url: str, record: dict, snapshot: str) -> dict:
        result = review_execution.assess_value(self._active(pr_url), record, snapshot)
        self.save()
        return result

    def reserve_call(self, pr_url: str, slice_id: str, bundle_id: str, settings: dict,
                     *, timeout_seconds: int | None = None, value_snapshot: str | None = None) -> tuple[dict, bytes]:
        """Persist the reservation before returning any material to the caller."""
        receipt, payload = review_execution.reserve_call(
            self._active(pr_url), pr_url, self.workspace.material, slice_id, bundle_id, settings,
            timeout_seconds=timeout_seconds, value_snapshot=value_snapshot)
        self.save()
        return receipt, payload

    def record_answer(self, pr_url: str, receipt: dict, result: dict) -> None:
        """Bind the checked response to its reservation before allowing settlements."""
        session = self._active(pr_url)
        index = receipt["index"] - 1
        if not 0 <= index < len(session["calls"]):
            raise ValueError("This attempt does not belong to the active session.")
        call = session["calls"][index]
        if ("response_path" not in call or "result_digest" in call
                or any(receipt.get(k) != v for k, v in call.items())):
            raise ValueError("The reserved attempt changed before arc9 returned.")
        self.workspace.create_json(self.workspace.material(call["response_path"]), result)
        call["result_digest"] = digest(result)
        self.save()

    def reserve_export(self, pr_url: str, slice_id: str, materials: dict[str, Any], output: Path,
                       *, max_bytes: int = 500_000) -> dict[str, Any]:
        session = self._active(pr_url)
        relative = self.workspace.material(output).relative_to(self.workspace.root).as_posix()
        result, changed = review_execution.reserve_export(session, slice_id, materials, relative, max_bytes=max_bytes)
        if changed:
            self.save()
        return result

    def finalize_export(self, pr_url: str, slice_id: str, bundle_id: str, output: Path) -> dict[str, Any]:
        result, changed = review_execution.finalize_export(
            self._active(pr_url), self.workspace.material, slice_id, bundle_id, output)
        if changed:
            self.save()
        return result

    def abort_export(self, pr_url: str, slice_id: str, bundle_id: str, reason: str) -> dict[str, Any]:
        result = review_execution.abort_export(self._active(pr_url), slice_id, bundle_id, reason)
        self.save()
        return result

    def revise_plan(self, pr_url: str, plan: dict[str, Any]) -> dict[str, Any]:
        result = review_plan.revise_plan(self._active(pr_url), plan)
        if result["changed"]:
            self.save()
        return result

    def ingest(self, pr_url: str, slice_id: str, bundle_id: str, result: dict[str, Any],
               settlements: list[dict[str, str]]) -> dict[str, Any]:
        record, changed = review_execution.ingest(self._active(pr_url), slice_id, bundle_id, result, settlements)
        if changed:
            self.save()
        return record

    def supplement(self, pr_url: str, slice_id: str, result_id: str, report: str) -> dict:
        session = self._current(pr_url)
        part = get_slice(session, slice_id)
        get_result(part, result_id)
        path = self.workspace.material(report)
        raw = path.read_bytes()
        data = json.loads(raw.decode("utf-8-sig"))
        if (not isinstance(data, dict) or set(data) != {"base", "head", "result_id", "observations"}
                or data["result_id"] != result_id
                or any(data[k] != session[k] for k in ("base", "head"))):
            raise ValueError("Expected the pinned base, head, accepted result_id and observations")
        body = {"result_id": data["result_id"], "report": path.relative_to(self.workspace.root).as_posix(),
                "sha256": hashlib.sha256(raw).hexdigest(), "observations": data["observations"]}
        event_id = digest(body)
        events = part.get("runtime_evidence", [])
        for prior in events:
            if prior["id"] == event_id:
                return deepcopy(prior)
            if prior["report"] == body["report"]:
                raise ValueError("Preserve the original runtime report. Use a new path for new evidence.")
        self._active(pr_url)
        event = {**body, "id": event_id, "at": datetime.now(timezone.utc).isoformat()}
        updated = [*events, event]
        obligation_view({**part, "runtime_evidence": updated})
        part["runtime_evidence"] = updated
        if self._data["workflow_version"] in {"2.2", "2.3"}:
            self._data["workflow_version"] = "2.4"
        self.save()
        return deepcopy(event)

    def triage_no_finding(self, pr_url: str, slice_id: str, result_id: str, *, basis: str,
                          referred: bool = False) -> dict[str, Any]:
        case, session = self._case(pr_url), self._active(pr_url)
        result = get_result(get_slice(session, slice_id), result_id)
        if triage_view(session, result)["kind"] != "untriaged":
            raise ValueError("Result already triaged")
        if not basis.strip():
            raise ValueError("Explain why the result has no finding")
        result["triage"] = {"kind": "no_finding", "basis": basis.strip()}
        if referred:
            result["triage"]["reason"] = "official_channel"
        maybe_complete(case)
        self.save()
        return result

    def add_finding(self, pr_url: str, slice_id: str, result_id: str, obligation_ids: list[str],
                    *, report: dict[str, Any], channel: str, revises=None, previous_session=None,
                    distinct=False, basis=None) -> dict[str, Any]:
        result, changed = review_findings.add_finding(
            self._case(pr_url), self._active(pr_url), pr_url, slice_id, result_id, obligation_ids,
            report=report, channel=channel, revises=revises, previous_session=previous_session,
            distinct=distinct, basis=basis)
        if changed:
            self.save()
        return result

    def link_revision(self, pr_url, session_id, previous, current, basis, previous_session=None):
        result, changed = review_findings.link_revision(
            self._case(pr_url), session_id, previous, current, basis, previous_session)
        if changed:
            self.save()
        return result

    def check_preparation(self, pr_url: str, finding_id: str, report: dict) -> dict:
        return deepcopy(self._check_preparation(pr_url, finding_id, report))

    def check_briefs(self, pr_url, reports):
        """Check before replay and derive the references again at the point of storage."""
        import feedback
        session = self._active(pr_url)
        refs = []
        for report in reports:
            plan = feedback.brief(self.workspace, report, "pr", session=session)
            if plan["brief"] != reports[0]["brief"]:
                raise ValueError("All findings must address the same reader and decision.")
            refs.append(plan["brief_id"])
        return refs

    def _check_preparation(self, pr_url: str, finding_id: str, report: dict) -> dict:
        return review_comments.check_preparation(self._active(pr_url), pr_url, finding_id, report)

    def prepare(self, pr_url: str, finding_id: str, *, report: dict[str, Any], draft: str,
                snapshot: dict[str, Any], replay: dict[str, Any]) -> dict[str, Any]:
        finding = self._check_preparation(pr_url, finding_id, report)
        if not draft.strip() or (finding["channel"] == "technical" and report["comment"]["draft"] != draft):
            raise ValueError("Draft does not match the report")
        if finding["channel"] == "technical":
            return self.prepare_comment(pr_url, [finding_id], [report], [replay], snapshot)
        # Pre-2.3 records already pin the whole report. Keep their original approval format.
        body = {"finding_id": finding_id, "report": report, "draft": draft,
                "snapshot": snapshot, "replay": replay}
        artifact = {"id": digest(body), **body}
        finding["state"] = {"kind": "prepared", "artifact": artifact}
        self.save()
        return artifact

    def prepare_comment(self, pr_url, ids, reports, replays, snapshot):
        session = self._active(pr_url)
        if not ids or len(ids) != len(set(ids)):
            raise ValueError("Select distinct findings")
        briefs = self.check_briefs(pr_url, reports)
        artifact = review_comments.prepare_comment(session, pr_url, ids, reports, replays, snapshot, briefs)
        self.save()
        return artifact

    def approve_prepared(self, pr_url: str, finding_id: str, prepared_id: str,
                         *, user_event: dict[str, str]) -> dict[str, Any]:
        result = review_comments.approve_prepared(
            self._active(pr_url), finding_id, prepared_id, user_event=user_event)
        self.save()
        return result

    def approved_artifact(self, pr_url: str, finding_id: str) -> dict[str, Any]:
        return deepcopy(self._approved(pr_url, finding_id)["artifact"])

    def _approved(self, pr_url, finding_id):
        state = finding_delivery(self._active(pr_url), finding_id)
        if not state or state["kind"] != "approved":
            raise ValueError("Missing explicit approval")
        return state

    def approved_reports(self, pr_url, finding_id):
        state = self._approved(pr_url, finding_id)
        return deepcopy(comment_reports(self._active(pr_url), state.get("finding_ids", [finding_id]),
                                        state["artifact"]))

    def begin_publish(self, pr_url: str, finding_id: str, *, snapshot: dict[str, Any], author: str) -> dict[str, Any]:
        if pending_publications(self._case(pr_url)):
            raise ValueError("Reconcile the pending publication first")
        state = self._approved(pr_url, finding_id)
        disclosure.check_artifact(state["artifact"])
        session = self._active(pr_url)
        if get_finding(session, finding_id)["channel"] == "technical":
            for report, _ in self.approved_reports(pr_url, finding_id):
                require_public_policy(session, report)
        if digest(snapshot) != digest(state["artifact"]["snapshot"]):
            raise ValueError("PR changed. Prepare and approve again")
        if not isinstance(author, str) or not author.strip():
            raise ValueError("Missing GitHub login")
        from delivery import attempt as delivery_attempt
        attempt = delivery_attempt(state["artifact"]["id"], author, state["artifact"]["draft"])
        state.update(kind="publication_unknown", attempt=attempt)
        self.save()
        return deepcopy(attempt)

    def pending_publication(self, pr_url: str):
        return deepcopy(self._pending_publication(pr_url))

    def _pending_publication(self, pr_url: str):
        found = pending_publications(self._case(pr_url))
        if len(found) != 1:
            raise ValueError("Expected a single pending publication")
        return found[0]

    def confirm_not_sent(self, pr_url, finding_id, decision):
        session, ids, state = self._pending_publication(pr_url)
        if finding_id not in ids or not decision.get("not_sent") or not decision.get("evidence"):
            raise ValueError("Missing non-delivery evidence")
        session.setdefault("undelivered", []).append(dict(
            finding_ids=ids, delivery=deepcopy(state), resolution=deepcopy(decision),
            recorded_at=datetime.now(timezone.utc).isoformat()))
        if "finding_ids" in state:
            session["comments"].remove(state)
        else:
            get_finding(session, finding_id)["state"] = {"kind": "open"}
        self.save()

    def confirm_publish(self, pr_url: str, finding_id: str, comment_url: str,
                        *, recorded_at: str | None = None) -> dict[str, Any]:
        case = self._case(pr_url)
        session, ids, state = self._pending_publication(pr_url)
        if finding_id not in ids:
            raise ValueError("No matching publication attempt")
        prefix = normalize_pr_url(pr_url) + "#issuecomment-"
        if not comment_url.startswith(prefix) or not comment_url[len(prefix):].isdigit():
            raise ValueError("Comment URL belongs to another PR")
        publication = {"url": comment_url, "recorded_at": recorded_at or datetime.now(timezone.utc).isoformat()}
        if state["kind"] == "legacy_publication_unknown":
            state.update(kind="legacy_published", publication=publication, legacy_attempt=state.pop("attempt"))
        else:
            state.update(kind="published", publication=publication)
        case["lifecycle"] = follow_up.after_comment(case.get("lifecycle"))
        if session["id"] == case["review"].get("current_session_id"):
            maybe_complete(case)
        self.save()
        return publication

    def record_manual_comment(self, pr_url: str, url: str, *, author: str, body_digest: str,
                              discussion_digest: str, finding_ids: list[str], close: bool) -> dict:
        """Link a verified external post and settle only the selected findings in one save."""
        case = self._case(pr_url)
        session = self._current(pr_url)
        if session["status"]["kind"] not in {"reviewing", "completed"}:
            raise ValueError("Expected an active or completed review")
        if pending_publications(case):
            raise ValueError("Reconcile the pending publication first")
        ids = sorted(set(finding_ids))
        existing = next((c for c in public_comments(case) if c["url"].casefold() == url.casefold()), None)
        if existing:
            if ((existing.get("kind") != "manual" and existing not in case.get("manual_comments", []))
                    or existing["body_digest"] != body_digest
                    or existing["author"] != author or existing["session_id"] != session["id"]
                    or existing["finding_ids"] != ids):
                raise ValueError("Comment already recorded with different evidence or delivery")
            if close and case["lifecycle"]["next_action"] != "none":
                if session["status"]["kind"] != "completed":
                    raise ValueError("Finish remaining review work before archiving")
                self.update_lifecycle(pr_url, next_action="none")
            return deepcopy(existing)

        now = datetime.now(timezone.utc).isoformat()
        selected = [get_finding(session, fid) for fid in ids]
        for finding in selected:
            state = finding_delivery(session, finding["id"]) or finding.get("state", {"kind": "open"})
            if (finding["channel"] == "private_security" or
                    (state["kind"] not in {"open", "prepared", "approved", "legacy_prepared_unapproved", "manual"}
                     and state.get("disposition") not in {"kept_private", "handled_by_reviewer"})):
                raise ValueError("Cannot link this finding to a manual comment")
        if (close or not ids) and pending_work(session, settling=tuple(ids)):
            raise ValueError("Finish remaining review work before archiving or recording an unlinked comment")
        if private_referral_only(case_view(case)):
            raise ValueError("Cannot record a public comment on a private referral")

        discard_drafts(session, ids)
        record = {"kind": "manual", "url": url, "author": author, "recorded_at": now, "body_digest": body_digest,
                  "discussion_digest": discussion_digest, "session_id": session["id"], "finding_ids": ids}
        session.setdefault("comments", []).append(record)
        maybe_complete(case, at=now)
        case["lifecycle"] = follow_up.after_comment(case.get("lifecycle"), close=close)
        self.save()
        return record

    def dispose(self, pr_url: str, finding_id: str, disposition: str) -> dict[str, Any]:
        if disposition not in {"withdrawn", "fixed_before_publication", "kept_private"}:
            raise ValueError("Invalid disposition")
        case, finding = self._case(pr_url), get_finding(self._active(pr_url), finding_id)
        session = self._active(pr_url)
        state = finding_delivery(session, finding_id) or finding.get("state", {"kind": "open"})
        if state["kind"] not in {"open", "prepared", "approved", "legacy_prepared_unapproved"}:
            raise ValueError("Finding cannot be disposed")
        discard_drafts(session, [finding_id])
        finding["state"] = {"kind": "disposed", "disposition": disposition,
                            "at": datetime.now(timezone.utc).isoformat()}
        maybe_complete(case)
        self.save()
        return finding

    def complete(self, pr_url: str) -> dict[str, Any]:
        case, session = self._case(pr_url), self._current(pr_url)
        if session["status"]["kind"] == "completed":
            return session_snapshot(session)
        if not maybe_complete(case):
            raise ValueError("Unfinished review: " + ", ".join(pending_work(session)))
        self.save()
        return session_snapshot(session)

    def resume(self, pr_url, expected_id, base, head, changed_files):
        """Reopen only the stopped session explicitly selected by the reviewer."""
        case = self._case(pr_url)
        session = _session(case)
        stop = session["status"]
        if session["id"] != expected_id or stop["kind"] != "user_stopped":
            raise ValueError("Select the current user-stopped session from status.")
        if session_id(pr_url, base, head, changed_files) != expected_id:
            raise ValueError("PR snapshot changed. Reassess the new revision separately.")
        if pending_publications(case):
            raise ValueError("Reconcile uncertain publication before resuming.")
        if not pending_work(session):
            raise ValueError("No pending review work to resume.")
        session.setdefault("resumptions", []).append({
            "stop": stop, "resumed_at": datetime.now(timezone.utc).isoformat(),
        })
        session["status"] = {"kind": "reviewing"}
        self.save()
        return {"session_id": expected_id, "status": session["status"]["kind"],
                "findings": len(current_findings(session)), "calls_used": len(session.get("calls", []))}

    def user_stop(self, pr_url: str, *, reason: str) -> dict[str, Any]:
        session = self._active(pr_url)
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("Explain why the review stopped")
        if not pending_work(session):
            raise ValueError("No pending work. Complete the session")
        session["status"] = {"kind": "user_stopped", "at": datetime.now(timezone.utc).isoformat(),
                             "reason": reason.strip()}
        self.save()
        return session_snapshot(session)

    def update_lifecycle(self, pr_url: str, **changes: str) -> dict[str, Any]:
        case = self._case(pr_url)
        if case is None or not public_comments(case):
            raise ValueError("No case with a public comment")
        lifecycle = follow_up.change(case["lifecycle"], changes)
        if follow_up.tracking(lifecycle) == "archived" and _review_sessions(case):
            if pending_publications(case):
                raise ValueError("Reconcile the pending publication before archiving")
            if self._current(pr_url)["status"]["kind"] == "reviewing":
                raise ValueError("Finish remaining review work before archiving")
        case["lifecycle"] = lifecycle
        self.save()
        return follow_up.project(lifecycle)
