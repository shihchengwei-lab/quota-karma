"""Adapt existing issue attempt/receipt pairs to the shared delivery protocol."""
import re
from uuid import uuid4

import delivery
import disclosure
from review_identity import digest
from workspace import as_json, write_file


def folder_for(comment):
    return ".review-state/" + ("issue-comments" if comment else "issues")


def journal(ws, comment, prefix=""):
    for path in ws.path(folder_for(comment)).glob(prefix + "*.attempt.json"):
        record = ws.read_json(path)
        if "prepared" in record:
            # Before shared delivery, issue attempts used JSON digests for
            # replies and only the prepared artifact for new issues.
            record["artifact_id"] = record.pop("prepared")
            if comment:
                record["legacy_digest"] = record.pop("body_digest")
        receipt = path.with_name(path.name.replace(".attempt.json", ".receipt.json"))
        result = ws.read_json(receipt) if receipt.exists() else None
        if result is not None and (result.get("prepared") != record["artifact_id"] or
                                   bool(result.get("posted")) == bool(result.get("not_sent"))):
            raise ValueError("Invalid delivery receipt")
        yield record, receipt, result


def pending_issues(ws):
    for comment in (False, True):
        for record, _, result in journal(ws, comment):
            if result is None:
                message = IssueDelivery(ws, record["artifact_id"], comment=comment)
                yield dict(kind="issue-comment" if comment else "issue", destination=message.destination,
                           author=record["author"], prepared=message.prepared)


class IssueDelivery:
    def __init__(self, ws, prepared, *, comment):
        if not re.fullmatch("[0-9a-f]{64}", prepared):
            raise ValueError("Invalid preparation ID")
        self.ws = ws
        self.folder = folder_for(comment)
        artifact = ws.read_json(f"{self.folder}/{prepared}.json")
        if digest(artifact) != prepared:
            raise ValueError("Prepared message changed")
        self.prepared = prepared
        self.artifact = artifact
        report = artifact["report"]
        if comment:
            self.target = self.destination = report["issue"]
            self.endpoint = artifact["endpoint"] + "/comments"
            self.payload = {"body": report["draft"]}
            self.key = None
        else:
            repo = report["repository"]
            self.destination = f"https://github.com/{repo}/issues"
            self.endpoint = f"repos/{repo}/issues"
            self.payload = dict(title=report["title"], body=artifact["draft"])
            self.key = digest([repo.casefold(), report["title"], artifact["draft"]])
            self.target = f"{self.destination}/new/{self.key}"

    def records(self):
        # Old new-issue attempts used a deterministic filename. Comment attempts
        # used random filenames and stored the thread URL inside the record.
        for record, receipt, result in journal(self.ws, not self.key, self.key or ""):
            if not self.key and record["issue"].casefold() != self.target.casefold():
                continue
            yield record, receipt, result

    def begin(self, author, approval):
        draft = self.payload["body"]
        if not approval.strip():
            raise ValueError("Missing approval")
        disclosure.check(draft, "issue", True, self.artifact["report"]["policy"])
        record = delivery.attempt(self.prepared, author, draft)
        for prior, _, result in self.records():
            if not result:
                raise ValueError("Uncertain delivery. Reconcile before posting. Do not resend.")
            if result.get("posted") and (self.key or prior.get("legacy_digest") == digest(draft)
                                          or prior.get("body_digest") == record["body_digest"]):
                if self.key:
                    raise FileExistsError("Issue already delivered. Do not resend.")
                raise ValueError("Comment already delivered. Do not resend.")
            if (result.get("not_sent") and prior["artifact_id"] == self.prepared
                    and prior["approval"].strip() == approval.strip()):
                raise ValueError("Obtain fresh approval after non-delivery")
        key = (self.key or "") + uuid4().hex
        record["approval"] = approval
        if not self.key:
            record["issue"] = self.target
        path = self.ws.path(f"{self.folder}/{key}.attempt.json")
        write_file(path, as_json(record))
        return record, self.ws.path(f"{self.folder}/{key}.receipt.json")

    def pending(self):
        rows = [(r, p) for r, p, result in self.records() if r["artifact_id"] == self.prepared and not result]
        if len(rows) != 1:
            raise ValueError("Expected one pending delivery for this prepared message")
        record, path = rows[0]
        draft = self.payload["body"]
        if not self.key and record["author"].casefold() != self.artifact["author"].casefold():
            raise ValueError("Issue comment does not match its attempt")
        if "body_digest" not in record:
            if not self.key and record.get("legacy_digest") != digest(draft):
                raise ValueError("Changed legacy comment")
            record["body_digest"] = delivery.body_digest(draft)
        return record, path

    def settle(self, receipt, result):
        self.ws.create_json(receipt, dict(result, prepared=self.prepared))
        return {"posted": result["posted"]} if result.get("posted") else {"not_sent": True}

    def readback(self, api, attempt, response=None, **confirmation):
        if response is None:
            query = "?per_page=100"
            if self.key:
                if not re.fullmatch(r"[\w-]+", attempt["author"], re.ASCII):
                    raise ValueError("Invalid account")
                query += "&state=all&creator=" + attempt["author"]
            rows = api(self.endpoint + query, pages=True)
            expected = None
        else:
            number = int(response["number" if self.key else "id"])
            if self.key:
                path = self.endpoint
                expected = f"{self.destination}/{number}"
            else:
                path = self.endpoint.rsplit("/", 2)[0] + "/comments"
                expected = f"{self.destination}#issuecomment-{number}"
            rows = [api(f"{path}/{number}")]
        entries = [dict(url=row["html_url"], body=row["body"], title=row.get("title"),
                        author=(row.get("user") or {}).get("login"), created_at=row.get("created_at"))
                   for row in rows if not self.key or "pull_request" not in row]
        return delivery.resolve(attempt, self.destination, entries, expected=expected,
                                title=self.payload.get("title"), draft=self.payload["body"], **confirmation)

    def publish(self, api, author, approval, people):
        with delivery.exclusive(self.ws, self.destination):
            attempt, receipt = self.begin(author, approval)
            return delivery.dispatch(self.ws, self.target, people, attempt, self.endpoint, self.payload,
                                     lambda response: self.readback(api, attempt, response),
                                     lambda result: self.settle(receipt, result))

    def reconcile(self, api, **confirmation):
        with delivery.exclusive(self.ws, self.destination):
            attempt, receipt = self.pending()
            decision = self.readback(api, attempt, **confirmation)
            return delivery.finish(self.ws, self.target, decision, lambda result: self.settle(receipt, result))
