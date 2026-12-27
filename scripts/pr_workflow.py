"""Run one review step against a named workspace. Only publish sends a comment."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess

import arc9_bridge
import planning
from finding_evidence import required_text
from github_pr import PullRequest
import publication
from review_materials import issue_materials
from review_session import ReviewStore, digest, normalize_pr_url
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
    receipt, payload = store.reserve_call(url, args.slice, args.bundle, settings, timeout_seconds=timeout)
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


def select(pr, store, args, meta=None):
    return screen(pr, store, direct=args.direct, preferences=preferences(store, args), meta=meta)


def start(pr, store, args):
    ws = store.workspace
    meta = pr.metadata()
    require_eligible(meta)
    grant = ws.read_json(args.authorization)
    validate_grant(grant, pr.url, meta)
    selection = select(pr, store, args, meta)
    if not selection["valid"]:
        return selection
    checked_settings(args.arc9, grant)
    plan = ws.read_json(args.plan)
    session = store.start(pr.url, selection["base"], selection["head"], pr.changed_files(meta),
                          plan, review_number=args.review_number, authorization=grant)
    return {"session_id": session["id"], "head": session["head"], "warnings": selection["warnings"],
            "waiting_prs": selection["waiting_prs"], "project_contacts": selection["project_contacts"],
            "archived_contacts": selection["archived_contacts"], "candidate_contact": selection["candidate_contact"],
            "changed_files": len(session["changed_files"]), "slices": [s["id"] for s in session["slices"]]}


def run(args):
    ws = Workspace.open(args.workspace)
    if args.action == "arc9-settings":
        return arc9_bridge.settings(arc9_bridge.skill_path(args.arc9))
    store = ReviewStore(ws)
    action = args.action
    if action == "plan":
        return planning.plan(store.data["cases"], ws.read_json("commitments.json"), args, preferences(store, args))
    url = normalize_pr_url(args.pr)
    if action == "assess-run":
        return planning.assess_run(url, ws.read_json(args.assessment))
    if action == "screen":
        return select(PullRequest(url), store, args)
    if action == "screen-out":
        return store.screen_out(url, reason=args.reason, stage=args.stage, reviewed_at=args.reviewed_at)
    if action == "discussion":
        snapshot = PullRequest(url).snapshot()
        identity = digest(snapshot)
        ws.create_json(f".review-state/discussions/{identity}.json", {"pr": url, "snapshot": snapshot})
        return {"discussion_digest": identity, "snapshot": snapshot}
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
        return case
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
        return store.add_finding(url, args.slice, args.result, args.obligation, report=report, channel="technical")
    if action == "refer":
        store.triage_no_finding(url, args.slice, args.result, basis="No public handling.", referred=True)
        return {"action": "Use the official private reporting channel. Do not post publicly."}
    if action == "no-finding":
        return store.triage_no_finding(url, args.slice, args.result, basis=args.basis)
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
        return publication.reconcile(store, url)
    if action == "complete":
        return store.complete(url)
    if action == "user-stop":
        return store.user_stop(url, reason=args.reason)
    raise ValueError("Unknown action.")


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workspace", required=True, type=Path)
    commands = cli.add_subparsers(dest="action", required=True)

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
    step("assess-run", "assessment")
    selection(step("screen"))
    stopped = step("screen-out", "reason", "reviewed-at")
    stopped.add_argument("--stage", choices=("screen", "dedup"), required=True)
    step("discussion")
    begin = step("session-start", "plan", "authorization")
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
    step("finding", "slice", "result", "report").add_argument("--obligation", action="append", required=True)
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
    step("reconcile")
    step("complete")
    step("user-stop", "reason")
    return cli


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        result = run(args)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        result = {"valid": False, "error": str(exc)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("valid", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
