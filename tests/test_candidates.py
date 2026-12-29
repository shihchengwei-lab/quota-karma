"""Offline paging and retrieval from synthetic candidate lists."""

from contextlib import redirect_stderr
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from pr_workflow import parser, run
from candidate_pages import objects
from review_cases import initialize


INPUT = "review-materials/search.json"


def candidates(count):
    return [dict(url=f"https://github.com/example/project/pull/{(i + 1) // 2}",
                 title=f"Change {i}", source="search" if i % 2 else "inbox",
                 body=f"Full description {i}", details=dict(labels=[dict(name=f"label-{i}")]))
            for i in range(1, count + 1)]


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.ws = initialize(Path(self.enterContext(TemporaryDirectory())))
        self.cli = parser()
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("Unexpected process")))
        self.registry = self.ws.registry.read_bytes()

    def tearDown(self):
        self.assertEqual(self.registry, self.ws.registry.read_bytes())

    def call(self, *flags):
        return run(self.cli.parse_args(["--workspace", str(self.ws.root), "candidates", *flags]))

    def test_resume_with_different_size_preserves_order_duplicates_and_original_details(self):
        rows = candidates(219)
        rows[201] = rows[13].copy()
        source = self.ws.create_json(INPUT, rows)
        page = self.call("--input", INPUT)
        saved = page["result_id"]
        source.write_text("[]", encoding="utf-8")
        for start, end, following in ((1, 20, 21), (21, 97, 98), (98, 174, 175), (175, 219, None)):
            if start > 1:
                page = self.call("--read", saved, "--start", str(page["next_start"]), "--size", "77")
            self.assertEqual((saved, 219, start, end, following),
                             (page["result_id"], page["total"], page["start"], page["end"], page["next_start"]))
            self.assertEqual([(i, r["url"], r["title"]) for i, r in enumerate(rows[start - 1:end], start)],
                             [(r["position"], r["url"], r["title"]) for r in page["candidates"]])
            for row in page["candidates"]:
                self.assertNotIn("body", row)
        selected = self.call("--read", saved, "--item", "14", "--item", "1", "--item", "219")
        self.assertEqual([rows[13], rows[0], rows[-1]], selected["candidates"])
        full = self.call("--read", saved, "--start", "13", "--size", "3", "--full")
        self.assertEqual(rows[12:15], full["candidates"])

    def test_large_batch_is_not_capped_at_a_thousand(self):
        rows = candidates(1002)
        self.ws.create_json(INPUT, rows)
        page = self.call("--input", INPUT, "--size", "1001", "--full")
        self.assertEqual(rows[:1001], page["candidates"])
        self.assertEqual(1002, page["next_start"])

    def test_empty_list_is_readable(self):
        self.ws.create_json(INPUT, [])
        empty = self.call("--input", INPUT)
        for page in (empty, self.call("--read", empty["result_id"])):
            self.assertEqual((0, [], None), (page["total"], page["candidates"], page["next_start"]))

    def test_streamed_input_handles_nested_records_and_boundaries(self):
        rows = candidates(130)
        rows[13]["body"] = '候選 "quoted" \\ [{},]\n' * 10000
        path = self.ws.path(INPUT)
        path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8-sig")
        page = self.call("--input", INPUT, "--item", "14", "--item", "130")
        self.assertEqual([rows[13], rows[-1]], page["candidates"])
        for text in ("", "[", "[{}", "[{},]", "[{} {}]", "[{}]{}", '[{"title":"x}'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                list(objects(StringIO(text)))

    def test_first_block_does_not_require_the_tail_in_memory(self):
        class BoundedReader(StringIO):
            def read(self, size=-1):
                if size < 0:
                    raise AssertionError("Unexpected whole-file read")
                return super().read(size)

        stream = BoundedReader('[{"first":true},' + " " * 200000 + '{}]')
        rows = objects(stream)
        self.assertEqual({"first": True}, next(rows))
        self.assertLess(stream.tell(), 200000)
        self.assertEqual([{}], list(rows))

    def test_rejects_invalid_ranges_and_conflicting_modes(self):
        self.ws.create_json(INPUT, candidates(2))
        read = ("--read", self.call("--input", INPUT)["result_id"])
        invalid = [(), ("--read", "../settings"), (*read, "--input", INPUT),
                   (*read, "--start", "3"), (*read, "--item", "1", "--item", "3")]
        invalid.extend((*read, flag, value) for flag in ("--start", "--size", "--item") for value in ("0", "-1"))
        invalid.extend((*read, "--item", "1", *flags)
                       for flags in (("--start", "1"), ("--size", "20"), ("--full",)))
        for flags in invalid:
            with self.subTest(flags=flags), redirect_stderr(StringIO()), self.assertRaises((ValueError, SystemExit)):
                self.call(*flags)

    def test_rejects_non_object_lists_and_changed_index(self):
        for name, data in (("object", {}), ("mixed", [{}, 1])):
            path = f"review-materials/{name}.json"
            self.ws.create_json(path, data)
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.call("--input", path)
        self.ws.create_json(INPUT, candidates(21))
        saved = self.call("--input", INPUT)["result_id"]
        path = self.ws.path(f"review-materials/candidates/{saved}.json")
        path.write_text("{}", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.call("--read", saved)

    def test_reads_only_requested_blocks_and_checks_their_full_contents(self):
        rows = candidates(219)
        self.ws.create_json(INPUT, rows)
        saved = self.call("--input", INPUT)["result_id"]
        manifest = self.ws.read_json(f"review-materials/candidates/{saved}.json")
        first, last = manifest["blocks"][0], manifest["blocks"][-1]
        self.assertNotEqual(first, last)
        with patch.object(type(self.ws), "read_json", wraps=self.ws.read_json) as reads:
            picked = self.call("--read", saved, "--item", "219", "--item", "14", "--item", "219")
        self.assertEqual([rows[-1], rows[13], rows[-1]], picked["candidates"])
        self.assertEqual([saved, last, first, "review-cases"],
                         [Path(call.args[0]).stem for call in reads.call_args_list])
        path = self.ws.path(f"review-materials/candidates/blocks/{first}.json")
        path.write_text(path.read_text(encoding="utf-8").replace("label-21", "changed"), encoding="utf-8")
        self.assertEqual([rows[-1]], self.call("--read", saved, "--item", "219")["candidates"])
        with self.assertRaises(ValueError):
            self.call("--read", saved, "--item", "14")
