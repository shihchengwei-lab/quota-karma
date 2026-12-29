"""Invented pre-review evidence for workflow tests."""
def value(pr, base, head):
    return dict(pr=pr, base=base, head=head, existing_evidence="Tests count individual rows.",
                gap="Batch transitions lack an independent count comparison.", beneficiary="PR author",
                decision="Whether batch counts preserve the public contract.",
                check="Compare a two-batch example with the scalar path.", cost="One bounded review.",
                basis="A missing cross-path check can resolve the release decision.",
                sources=["pinned diff and tests"], unresolved=True, worth_cost=True)
