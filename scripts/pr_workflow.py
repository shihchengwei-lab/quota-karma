"""Run one review step. Only publication commands send approved messages."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess

import adoption
import arc9_bridge
import candidate_pages
import compact_output
import contact_limits
import disclosure
import feedback
import issue_publication
import planning
import review_value
import project_evidence
import selection_handoff
from case_views import finding_summary, pending_publications
from issue_delivery import pending_issues
from finding_evidence import required_text
from github_pr import PullRequest
import publication
from review_materials import issue_materials
from review_identity import normalize_pr_url, digest
from review_session import ReviewStore
from selection import Preferences, require_eligible, require_policy, screen
from workspace import Workspace


def validate_grant(grant, url, meta):
    """Require a recorded single-PR decision. The interaction layer supplies its reference."""
    if not isinstance(grant, dict):
        raise ValueError("Expected a single-PR authorization.")
    if (normalize_pr_url(required_text(grant, "pr")) != normalize_pr_url(url)
            or grant.get("base") != meta["base"]["sha"] or grant.get("head") != meta["head"]["sha"]):
        raise ValueError("Authorization is for another PR or revision.")
    for field in ("user_event", "scope"):
        required_text(grant, field)
    for field in ("model", "effort", "tier"):
        required_text(grant.get("arc9"), field)
    if type(grant.get("max_calls")) is not int or grant["max_calls"] < 1:
        raise ValueError("Provide a positive approved call limit.")
    require_policy(grant.get("policy"))


def checked_settings(directory, grant):
    skill = arc9_bridge.skill_path(directory)
    effective = arc9_bridge.settings(skill)
    if grant["arc9"] != effective:
        raise ValueError("The installed arc9 settings changed. Ask for a new authorization.")
    return skill, effective


def current_grant(store, url):
    meta = PullRequest(url).metadata()
    require_eligible(meta)
    grant = store.active(url).get("authorization")
    validate_grant(grant, url, meta)
    return grant


def handoff(store, args, url):
    grant = current_grant(store, url)
    skill, settings = checked_settings(args.arc9, grant)
    managed = args.action == "arc9-run"
    if not managed and store.workspace.read_json(args.settings) != settings:
        raise ValueError("Missing authorization or changed arc9 settings. Ask again.")
    timeout = args.timeout_seconds if managed else None
    snapshot = digest(PullRequest(url).snapshot())
    receipt, payload = store.reserve_call(url, args.slice, args.bundle, settings, timeout_seconds=timeout,
                                          value_snapshot=snapshot)
    if not managed:
        return receipt
    try:
        answer = arc9_bridge.review(skill, payload, settings, timeout_seconds=receipt["timeout_seconds"])
        ReviewStore(store.workspace).record_answer(url, receipt, answer)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        raise ValueError(f"arc9 attempt {receipt['index']} is spent. No automatic retry. {exc}") from exc
    return receipt


def preferences(store, args):
    values = store.workspace.read_json(args.preferences) if args.preferences else {}
    return Preferences(**values)


def select(pr, store, args, assessment, meta=None):
    return screen(pr, store, direct=args.direct, preferences=preferences(store, args), meta=meta,
                  assessment=assessment)


def start(pr, store, args):
    ws = store.workspace
    if selection_handoff.existing(store, pr.url):
        return select(pr, store, args, None)
    meta = pr.metadata()
    require_eligible(meta)
    comparison = None
    if args.selection is not None:
        comparison, files = selection_handoff.check(ws, pr, meta, args.selection)
        if not comparison["valid"]:
            return {"valid": False, "selection": comparison,
                    "reasons": ["Recheck changed selection evidence before starting."]}
    grant = ws.read_json(args.authorization)
    validate_grant(grant, pr.url, meta)
    selection = select(pr, store, args, grant, meta)
    if not selection["valid"]:
        return selection
    checked_settings(args.arc9, grant)
    plan = ws.read_json(args.plan)
    review_value.require(grant.get("review_value"), pr.url, meta["base"]["sha"], meta["head"]["sha"])
    if comparison is None:
        files = pr.changed_files(meta)
    session = store.start(pr.url, selection["base"], selection["head"], files,
                          plan, review_number=args.review_number, authorization=grant)
    return {**({"selection": comparison} if comparison is not None else {}),
            "session_id": session["id"], "head": session["head"], "warnings": selection["warnings"],
            "waiting_prs": selection["waiting_prs"], "project_contacts": selection["project_contacts"],
            "archived_contacts": selection["archived_contacts"], "candidate_contact": selection["candidate_contact"],
            "changed_files": len(session["changed_files"]), "slices": [s["id"] for s in session["slices"]]}


def run(args):
    ws = Workspace.open(args.workspace)
    if args.action == "candidates":
        return candidate_pages.view(ws, args)
    if args.action == "project-evidence":
        return project_evidence.check(ws, args)
    if args.action == "assess-comment":
        return feedback.first_report(ws, ws.read_json(args.report))
    if args.action == "brief":
        report = ws.read_json(args.report)
        return feedback.brief(ws, report, report["kind"], save=True)
    if args.action == "draft":
        report = ws.read_json(args.report)
        feedback.brief(ws, report, report["kind"])
        return {"draft": disclosure.render(required_text(report, "body"), report["kind"],
                                           report["evidence"]["kind"] == "tested", report["policy"]), "approved": False}
    if args.action in ("issue-reconcile", "issue-comment-reconcile"):
        return issue_publication.reconcile(ws, args.prepared, comment=args.action == "issue-comment-reconcile",
                                           not_sent=args.not_sent, user_event=args.user_event)
    if args.action == "issue-comment-prepare":
        return issue_publication.prepare_comment(ws, ws.read_json(args.report))
    if args.action == "issue-comment-publish":
        return issue_publication.publish_comment(ws, ws.read_json(args.report), args.prepared, args.user_event)
    if args.action == "issue-prepare":
        return issue_publication.prepare(ws, ws.read_json(args.report))
    if args.action == "issue-publish":
        return issue_publication.publish(ws, ws.read_json(args.report), args.prepared, args.user_event)
    if args.action == "arc9-settings":
        return arc9_bridge.settings(arc9_bridge.skill_path(args.arc9))
    action = args.action
    if action in ("plan", "screen", "discussion"):
        if args.read is not None:
            return compact_output.read(ws, args)
        if args.item:
            raise ValueError("Select --item only when reading a saved result with --read.")
    store = ReviewStore(ws)
    if action == "pending-deliveries":
        rows = list(pending_issues(ws))
        for case in store.data["cases"]:
            for _, _, state in pending_publications(case):
                rows.append(dict(kind="pr", destination=case["pr_url"], author=state["attempt"]["author"],
                                 prepared=state["attempt"].get("artifact_id")))
        return {"pending": rows}
    if action in ("plan", "screen"):
        assessment = ws.read_json(args.policy) if args.policy else None
        if action == "plan":
            result = planning.plan(store.data["cases"], ws.read_json("commitments.json"), args,
                                   preferences(store, args), assessment,
                                   demand_days=adoption.settings(ws).get("demand_days") if args.candidate else None)
            if result.get("decision") == "consider":
                reason = contact_limits.reason(ws, args.author, args.candidate)
                if reason:
                    result.update(decision="defer", reasons=[reason])
        else:
            result = select(PullRequest(args.pr), store, args, assessment)
        return compact_output.selection(ws, args, result)
    url = normalize_pr_url(args.pr)
    if action == "discovery-check":
        return selection_handoff.discovery_check(store, PullRequest(url), args.checked, args.selection, args.metadata)
    if action == "selection-check" or (action == "discussion" and args.screen is not None):
        if selection_handoff.existing(store, url):
            return {"pr": url, "valid": False, "reason": "Existing review. Use discovery-check before reading files."}
    if action == "assess-run":
        return planning.assess_run(url, ws.read_json(args.assessment))
    if action == "assess-value":
        pr = PullRequest(url)
        record = ws.read_json(args.assessment)
        return store.assess_value(url, record, digest(pr.snapshot()))
    if action == "value-context":
        snapshot = PullRequest(url).snapshot()
        return {**store.value_context(url), "snapshot": digest(snapshot), "evidence": snapshot,
                "prior_calls": store.active(url).get("calls", [])}
    if action == "screen-out":
        return store.screen_out(url, reason=args.reason, stage=args.stage, reviewed_at=args.reviewed_at)
    if action == "discussion":
        if args.screen is not None:
            if not args.compact:
                raise ValueError("Use --compact with --screen to capture selection evidence.")
            return selection_handoff.capture(ws, PullRequest(url), args.screen, args.since)
        return compact_output.discussion(ws, args, PullRequest(url))
    if action == "selection-note":
        return selection_handoff.record_facts(ws, url, args)
    if action == "selection-check":
        pr = PullRequest(url)
        comparison, _ = selection_handoff.check(ws, pr, pr.metadata(), args.selection)
        return comparison
    if action == "session-start":
        return start(PullRequest(url), store, args)
    if action == "session-resume":
        pr = PullRequest(url)
        meta = pr.metadata()
        require_eligible(meta)
        return store.resume(url, args.session, meta["base"]["sha"], meta["head"]["sha"],
                            pr.changed_files(meta))
    if action == "status":
        case = store.case(url)
        if case is None:
            raise ValueError("No existing review for this PR.")
        return dict(case, current_findings=finding_summary(case))
    if action == "plan-revise":
        return store.revise_plan(url, ws.read_json(args.plan))
    if action == "materials":
        return issue_materials(store, PullRequest(url), args.slice, args.request, args.output)
    if action == "renew":
        meta = PullRequest(url).metadata()
        require_eligible(meta)
        grant = ws.read_json(args.authorization)
        validate_grant(grant, url, meta)
        checked_settings(args.arc9, grant)
        return store.renew_authorization(url, grant)
    if action in ("reserve-call", "arc9-run"):
        return handoff(store, args, url)
    if action == "ingest":
        current_grant(store, url)
        settlements = ws.read_json(args.settlements)
        if isinstance(settlements, dict):
            settlements = settlements["settlements"]
        return store.ingest(url, args.slice, args.bundle, ws.read_json(args.result), settlements)
    if action == "supplement":
        return store.supplement(url, args.slice, args.result, args.report)
    if action == "finding":
        report = ws.read_json(args.report)
        feedback.before_draft(report, "pr")
        session = store.active(url)
        finding = store.add_finding(url, args.slice, args.result, args.obligation, report=report, channel="technical",
                                    revises=args.revises, previous_session=args.previous_session,
                                    distinct=args.distinct, basis=args.basis)
        lineage = next(item for item in finding_summary(store.case(url))
                       if item["session"] == session["id"] and item["current_id"] == finding["id"])
        return dict(finding, lineage=lineage, first_report=feedback.first_report(ws, report, session=session))
    if action == "refer":
        store.triage_no_finding(url, args.slice, args.result, basis="No public handling.", referred=True)
        return {"action": "Use the official private reporting channel. Do not post publicly."}
    if action == "no-finding":
        result = store.triage_no_finding(url, args.slice, args.result, basis=args.basis)
        return dict(result, first_report={"decision": "keep_private", "reason": args.basis})
    if action == "dispose":
        return store.dispose(url, args.finding, args.disposition)
    if action == "prepare":
        return publication.prepare(store, url, args.finding, [ws.read_json(path) for path in args.report])
    if action == "approve":
        return store.approve_prepared(url, args.finding, args.prepared,
                                      user_event={"kind": "explicit_user_instruction",
                                                  "reference": args.user_event})
    if action == "preflight":
        artifact = publication.preflight(store, url, args.finding)
        return {"ready": True, "prepared_id": artifact["id"]}
    if action == "publish":
        return publication.publish(store, url, args.finding)
    if action == "record-comment":
        return publication.record_comment(store, url, args.url, args.discussion, args.finding, close=args.close)
    if action == "reconcile":
        return publication.reconcile(store, url, not_sent=args.not_sent, user_event=args.user_event)
    if action == "complete":
        return store.complete(url)
    if action == "user-stop":
        return store.user_stop(url, reason=args.reason)
    raise ValueError("Unknown action.")


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workspace", required=True, type=Path)
    commands = cli.add_subparsers(dest="action", required=True)
    candidate_pages.configure(commands.add_parser(
        "candidates", help="Browse a complete private candidate list in batches."))
    project_evidence.configure(commands.add_parser(
        "project-evidence", help="Compare current project sources and scopes with private notes."))
    for action in ("assess-comment", "brief", "draft", "issue-prepare", "issue-publish",
                   "issue-comment-prepare", "issue-comment-publish"):
        command = commands.add_parser(action)
        command.add_argument("--report", type=Path, required=True)
        if action in ("issue-publish", "issue-comment-publish"):
            command.add_argument("--prepared", required=True)
            command.add_argument("--user-event", required=True)

    def step(name, *flags):
        cmd = commands.add_parser(name)
        cmd.add_argument("pr")
        for flag in flags:
            cmd.add_argument("--" + flag, required=True)
        return cmd

    def selection(cmd):
        cmd.add_argument("--direct", action="store_true")
        cmd.add_argument("--preferences", type=Path)

    def arc9(cmd):
        cmd.add_argument("--arc9", type=Path, help="Trusted installed arc9 skill directory.")

    arc9(commands.add_parser("arc9-settings", help="Inspect the installed runner without a model call."))
    plan = commands.add_parser("plan", help="Inspect commitments and assess one new proposal offline.")
    selection(plan)
    planning.configure(plan)
    plan.add_argument("--author", help="GitHub recipient for offline contact checks")
    step("assess-run", "assessment")
    screen_cmd = step("screen")
    selection(screen_cmd)
    for cmd in (plan, screen_cmd):
        cmd.add_argument("--policy", type=Path, help="Workspace JSON with pr or issue and assessed policy.")
    stopped = step("screen-out", "reason", "reviewed-at")
    stopped.add_argument("--stage", choices=("screen", "dedup"), required=True)
    discussion = step("discussion")
    discussion.add_argument("--screen", metavar="ID", help="Capture evidence for this passing screen.")
    discussion.add_argument("--since", metavar="DIGEST", help="With --compact, index changes since this snapshot.")
    for command in (plan, screen_cmd, discussion):
        compact_output.configure(command)
    note = step("selection-note", "selection")
    note.add_argument("--reviewed", action="store_true", help="Record that the reported changes were checked.")
    note.add_argument("--fact", nargs="+", action="append", metavar="VALUE",
                      help="NAME TEXT SOURCE [SOURCE ...] for one checked fact. Repeatable.")
    note.add_argument("--drop", action="append", metavar="NAME", help="Omit a fact from the new record.")
    step("selection-check", "selection")
    prior = step("discovery-check").add_mutually_exclusive_group()
    prior.add_argument("--checked", help="Discussion digest whose revisions and changes were explicitly checked.")
    prior.add_argument("--metadata", type=Path, help="Offline GitHub PR metadata. Cannot prove discussion equality.")
    prior.add_argument("--selection", help="Checked selection to compare before reading files.")
    step("assess-value", "assessment")
    step("value-context")
    begin = step("session-start", "plan", "authorization")
    begin.add_argument("--selection", metavar="ID", help="Private selection evidence to compare before starting.")
    selection(begin)
    arc9(begin)
    begin.add_argument("--review-number", type=int)
    step("session-resume", "session")
    step("status")
    step("plan-revise", "plan")
    step("materials", "slice", "request", "output")
    arc9(step("renew", "authorization"))
    arc9(step("reserve-call", "slice", "bundle", "settings"))
    dispatch = step("arc9-run", "slice", "bundle")
    arc9(dispatch)
    dispatch.add_argument("--timeout-seconds", type=int, default=arc9_bridge.DEFAULT_TIMEOUT_SECONDS,
                          help="Deadline for one review in seconds (default: %(default)s).")
    step("ingest", "slice", "bundle", "result", "settlements")
    step("supplement", "slice", "result", "report")
    finding = step("finding", "slice", "result", "report")
    finding.add_argument("--obligation", action="append", required=True)
    relation = finding.add_mutually_exclusive_group()
    relation.add_argument("--revises", metavar="ID", help="Current observation replaced by this version.")
    relation.add_argument("--distinct", action="store_true", help="Record a separate problem on the same PR.")
    finding.add_argument("--basis", help="Explain why this is the same or a separate finding.")
    finding.add_argument("--previous-session", help="Use with --revises across PR revisions.")
    step("refer", "slice", "result")
    step("no-finding", "slice", "result", "basis")
    step("dispose", "finding").add_argument("--disposition", required=True,
                                            choices=("withdrawn", "fixed_before_publication", "kept_private"))
    prepare = step("prepare")
    for flag in ("--finding", "--report"):
        prepare.add_argument(flag, action="append", required=True)
    step("approve", "finding", "prepared", "user-event")
    step("preflight", "finding")
    step("publish", "finding")
    manual = step("record-comment", "url", "discussion")
    manual.add_argument("--finding", action="append", default=[], help="Finding covered by this comment. Repeatable.")
    manual.add_argument("--close", action="store_true", help="Archive when the reviewer has no further work.")
    commands.add_parser("pending-deliveries", help="List uncertain deliveries offline without message text.")
    for action in ("reconcile", "issue-reconcile", "issue-comment-reconcile"):
        command = step(action) if action == "reconcile" else commands.add_parser(action)
        if action != "reconcile":
            command.add_argument("--prepared", required=True)
        command.add_argument("--not-sent", metavar="EVIDENCE", help="Independent proof of non-delivery")
        command.add_argument("--user-event", help="Explicit user confirmation of non-delivery")
    step("complete")
    step("user-stop", "reason")
    return cli


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        result = run(args)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        result = {"valid": False, "error": str(exc)}
    style = {"separators": (",", ":")} if getattr(args, "compact", False) else {"indent": 2}
    print(json.dumps(result, ensure_ascii=False, **style))
    return 0 if result.get("valid", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
