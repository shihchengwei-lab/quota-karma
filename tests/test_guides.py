"""Offline checks for task routing and shared command inputs."""
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
GUIDES = ROOT / "scripts"
sys.path.insert(0, str(GUIDES))
from review_value import FIELDS


def text(path):
    return path.read_text(encoding="utf-8-sig")


def headings(source):
    for title in re.findall(r"^#+ (.+)$", source, re.M):
        yield re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
    yield from re.findall(r'<a name="([^"]+)"></a>', source)


class GuideTests(unittest.TestCase):
    def test_task_links_land_on_one_existing_section(self):
        files = [ROOT / name for name in ("AGENTS.md", "SPEC.md", "WORKFLOW.md",
                                          "WORKFLOW-issue.md", "PR-comment-template.md")]
        for path in [*files, *GUIDES.glob("*.md"), *(ROOT / "strategies").glob("*.md")]:
            source = re.sub(r"^```.*?^```[ \t]*$", "", text(path), flags=re.M | re.S)
            for link in re.findall(r"\]\(([^ )]+)\)", source):
                if "://" in link:
                    continue
                name, _, section = link.partition("#")
                target = path.parent / name if name else path
                with self.subTest(page=path.name, link=link):
                    self.assertTrue(target.exists())
                    if section and target.suffix == ".md":
                        self.assertEqual(1, list(headings(text(target))).count(section))

    def test_index_routes_old_links_directly_to_their_sections(self):
        index = text(GUIDES / "README.md")
        entries = re.findall(r'<a name="([^"]+)"></a>\[[^\]]+\]\(([^)]+)\)', index)
        self.assertEqual({p.name for p in GUIDES.glob("*.md")} - {"README.md"},
                         {link.partition("#")[0] for _, link in entries})
        for anchor, link in entries:
            self.assertEqual(anchor, link.partition("#")[2])
        for path in GUIDES.glob("*.md"):
            for example in re.findall(r"^```(?:json|cooldown)\n(.*?)^```", text(path), re.M | re.S):
                json.loads(example)

    def test_review_value_fields_are_shared_before_and_after_start(self):
        session = text(GUIDES / "session.md")
        grant, fields = session.split("### Review value fields")
        for option in ("--plan FILE", "--authorization FILE"):
            self.assertIn(f"`{option}`", grant.split("## Input contracts")[1])
        self.assertIn("[`review_value`](#review-value-fields)", grant)
        for name in ("ranking.md", "arc9.md"):
            self.assertIn("(session.md#review-value-fields)", text(GUIDES / name))
        self.assertNotIn("](arc9.md", fields)
        for field in (*FIELDS, "pr", "base", "head", "sources", "unresolved", "worth_cost"):
            self.assertIn(f"`{field}`", fields)
