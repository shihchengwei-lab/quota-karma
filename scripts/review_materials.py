"""Collect a complete pinned change without exposing private workspace context."""

from github_pr import diff_material_bundle, material_bundle
from selection import require_eligible


def session_material_bundle(pr, session, slice_id, request, context=""):
    """Collect exactly one immutable ReviewSession slice."""
    if not request.strip():
        raise ValueError("An independent review request is required.")
    meta = pr.metadata()
    require_eligible(meta)
    if meta["head"]["sha"] != session["head"] or meta["base"]["sha"] != session["base"]:
        raise ValueError("The PR has changed since this session started")
    slice_ = next((item for item in session["slices"] if item["id"] == slice_id), None)
    if slice_ is None:
        raise ValueError(f"Unknown slice: {slice_id}")
    version = next(item for item in slice_["versions"] if item["revision"] == slice_["active_revision"])
    slice_plan = version["plan"]
    evidence = pr.changed_file_evidence(meta, session["changed_files"])
    bundles = [diff_material_bundle(
        pr, session, slice_plan["paths"], evidence, request
    )]
    dependency_paths = sorted({item["path"] for item in slice_plan["dependencies"]})
    if dependency_paths:
        bundles.append(material_bundle(pr, session["head"], dependency_paths, request))
    files = {}
    scope = []
    texts = []
    for bundle in bundles:
        if files.keys() & bundle["materials"]["files"].keys():
            raise ValueError("A dependency would replace a changed file.")
        files.update(bundle["materials"]["files"])
        scope.extend(bundle["materials"]["scope"])
        texts.append(bundle["materials"]["text"])
    # Progress belongs to the session, not the evidence for an independent review.
    obligations = "\n".join(
        f"- {definition['id']} [{definition['category']}]: {definition['basis']}"
        for definition in slice_plan["obligations"]
    )
    dependency_roles = "\n".join(
        f"- {item['path']}: {item['role']}" for item in slice_plan["dependencies"]
    ) or "- No additional dependencies"
    text = (
        "\n\n".join(texts)
        + ("\n\n" + context if context else "")
        + f"\n\nReviewSession: {session['id']} @ {session['head']}"
        + f"\nSlice: {slice_id}\nDirect dependencies:\n{dependency_roles}"
        + f"\nNamed obligations:\n{obligations}"
    )
    request += (
        "\n\nShared review criteria\n"
        "Cover the named obligations. Within the authorized scope, independently look for "
        "failure paths the plan may have missed, especially interactions between supported "
        "behaviors. Challenge the assumptions behind the question. "
        "Within scope, compare any proposed solution with the simplest "
        "viable alternative that preserves required behavior and safety. What benefit justifies "
        "the added responsibilities, review, maintenance and recovery costs? Count new failure "
        "modes as costs. If counterexamples recur around one responsibility, consider removing "
        "it, narrowing the change or rejecting the approach before proposing another fix. "
        "Identify missing evidence rather than assuming impact.\n"
        "Report technical concerns independently. Before recommending an isolated run for a PR "
        "comment, identify the supported failure path still plausible after static checks, "
        "why it could be a regression or an incomplete promised fix, and what the author "
        "could act on. Name the outcomes that would change whether to comment. Missing "
        "coverage or low cost alone cannot justify a run."
    )
    return {"request": request, "materials": {"text": text, "scope": sorted(set(scope)), "files": files}}


def issue_materials(store, pr, slice_id, request, output):
    ws = store.workspace
    output = ws.material(output)
    session = store.active(pr.url)
    data = session_material_bundle(pr, session, slice_id, request)
    if output.exists() and ws.read_json(output) != data:
        raise ValueError("A different snapshot already occupies this material path.")
    issuance = store.reserve_export(pr.url, slice_id, data["materials"], output)
    try:
        ws.create_json(output, data)
        issued = store.finalize_export(pr.url, slice_id, issuance["id"], output)
    except (OSError, ValueError):
        if issuance["state"]["kind"] == "pending_export":
            # Another process may already have committed this export.
            from review_session import ReviewStore
            fresh = ReviewStore(ws)
            if fresh.generation == store.generation:
                fresh.abort_export(pr.url, slice_id, issuance["id"], "Material write failed")
        raise
    return {"output": issued["output"], "files": data["materials"]["scope"],
            "session_id": session["id"], "slice": slice_id, "bundle_id": issued["id"],
            "materials_sha256": issued["materials_sha256"]}
