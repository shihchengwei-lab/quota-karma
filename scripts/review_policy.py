"""Policy checks shared by recorded authorizations and public artifacts."""


def require_policy(policy: dict, *, public=False) -> None:
    """The agent interprets project rules. A missing or blocked decision cannot pass."""
    if not isinstance(policy, dict) or policy.get("review") not in {"allowed", "silent"}:
        raise ValueError("Check the current project AI policy before reviewing.")
    if public and policy.get("comment") not in {"allowed", "silent"}:
        raise ValueError("Project policy does not yet permit a public draft.")
    for key in ("source", "basis"):
        if not isinstance(policy.get(key), str) or not policy[key].strip():
            raise ValueError(f"Missing policy.{key}.")


def require_public_policy(session: dict, report: dict) -> None:
    initial = (session.get("authorization") or {}).get("policy")
    require_policy(initial, public=True)
    require_policy(report.get("policy"), public=True)
    if "disclosure" in initial and initial["disclosure"] != report["policy"].get("disclosure"):
        raise ValueError("The project's disclosure requirement changed. Recheck authorization.")
