"""Offline regressions for Markdown coverage and prose extraction."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("check-links.py")
spec = importlib.util.spec_from_file_location("check_links", SCRIPT)
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


def write(root, *names, text="text\n"):
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


class CheckLinksTests(unittest.TestCase):
    def check(self, root):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = checker.main(str(root))
        return status, output.getvalue()

    def found(self, root, skip=()):
        return {str(Path(p).relative_to(root)) for p in checker.live_files(root, skip)}

    def run_cli(self, *args, path=None):
        env = dict(os.environ, PATH=path) if path is not None else None
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *args],
                              capture_output=True, text=True, env=env)

    def test_symlinked_files_are_read_once(self):
        sentence = "This sentence contains enough distinct words to exercise duplicate detection correctly.\n"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write(root, "AGENTS.md", text=sentence)
            (root / "CLAUDE.md").symlink_to("AGENTS.md")
            self.assertEqual(self.found(root), {"AGENTS.md"})
            self.assertEqual(self.check(root), (0, "1 files checked, 0 findings, 0 warnings\n"))

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_git_ignored_files_are_skipped_inside_a_work_tree(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write(root, "README.md", "kept/b.md", "ignored/a.md", "secret.md", "forced.md")
            (root / ".gitignore").write_text("ignored/\nsecret.md\nforced.md\n")
            git = ["git", "-C", folder]
            subprocess.run(git + ["init", "-q"], check=True)
            subprocess.run(git + ["add", "-f", "forced.md"], check=True)  # tracked despite the ignore rule
            self.assertEqual(self.found(root), {"README.md", "kept/b.md", "forced.md"})
            self.assertEqual(self.found(root / "kept"), {"b.md"})  # a root below the work tree's top
            with tempfile.TemporaryDirectory() as empty:  # no git on PATH: today's plain walk
                result = self.run_cli(folder, path=empty)
            self.assertEqual((result.returncode, result.stdout), (0, "5 files checked, 0 findings, 0 warnings\n"))

    def test_skip_option_prunes_named_folders_at_any_depth(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write(root, "keep.md", "Sources/a.md", "nested/Sources/b.md", "Sourcesish/c.md",
                  "nested/_evidence/d.md", "notes/Sources.md")
            self.assertEqual(self.found(root, ("Sources", "_evidence")),
                             {"keep.md", "Sourcesish/c.md", "notes/Sources.md"})
            result = self.run_cli("--skip", "Sources", "--skip", "_evidence", folder)
            self.assertEqual((result.returncode, result.stdout), (0, "3 files checked, 0 findings, 0 warnings\n"))
            result = self.run_cli("--themes", "--skip", "Sources", folder)
            self.assertEqual((result.returncode, result.stdout.splitlines()[-1]),
                             (0, "0 paragraphs in 4 files, 0 pairs at or above 0.3, "
                                 "0 hidden by .check-links.json, 0 to review, 0 shown"))

    def test_root_files_and_core_anchors_are_checked_from_relative_root(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(os.path.relpath(folder))
            (root / "operating-contract.md").write_text("## Safety boundaries\n")
            (root / "README.md").write_text("[Core](operating-contract.md#safety-boundaries)\n[bad](missing.md)\n")
            status, output = self.check(root)
            self.assertEqual(status, 1)
            self.assertIn("UNSTABLE README.md:", output)
            self.assertIn("LINK README.md: missing.md", output)
            (root / "operating-contract.md").write_text('## Safety <a id="safety-boundaries"></a>\n')
            (root / "README.md").write_text("[Core](operating-contract.md#safety-boundaries)\n")
            self.assertEqual(self.check(root)[0], 0)

    def test_prunes_exact_directory_components_without_skipping_similar_names(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            names = ("README.md", "SAFETY.md", "docs/archive/old.md", "docs/archived/live.md",
                     "node_modules/pkg/a.md", "node_modules-notes/a.md", ".hidden/a.md",
                     "nested/.hidden/a.md", "nested/SAFETY.md")
            write(root, *names)
            self.assertEqual(self.found(root, ("docs/archive", "SAFETY.md")),
                             {"README.md", "docs/archived/live.md", "node_modules-notes/a.md", "nested/SAFETY.md"})

    def test_wrapped_duplicate_matches_and_list_items_remain_separate(self):
        sentence = "This sentence contains enough distinct words to exercise duplicate detection correctly."
        wrapped = sentence.replace("distinct words", "distinct\nwords")
        self.assertEqual(list(checker.sentences(sentence)), list(checker.sentences(wrapped)))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "a.md").write_text(sentence)
            (root / "b.md").write_text(wrapped)
            status, output = self.check(root)
            self.assertEqual(status, 1)
            self.assertIn("DUP a.md, b.md:", output)
        self.assertEqual(list(checker.prose("- first short item\n  continued\n- second short item")),
                         [(1, "first short item continued"), (3, "second short item")])

    def test_shared_extractor_omits_metadata_code_headings_and_tables(self):
        noise = " ".join("metadataword" + str(i) for i in range(30))
        text = (f"---\ndescription: {noise}\n---\n# {noise}\n| {noise} |\n"
                f"   ```text\n{noise}\n   ```\n  ~~~~\n{noise}\n  ~~~~\n")
        self.assertEqual(list(checker.sentences(text)), [])
        self.assertEqual(checker.paragraphs("test.md", text), [])
        body = "Fresh prose carries enough distinct words to compare semantic content across several different documents without metadata polluting these paragraph vectors and making misleading matches appear."
        self.assertEqual(checker.paragraphs("test.md", text + body)[0][1], 12)

    def test_code_link_examples_and_fake_anchors_are_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "README.md").write_text(
                '`[example](missing.md)` and `<a id="inline-example"></a>`\n  ```md\n[example](missing.md)\n'
                '## Fake <a id="fake"></a>\n  ```\n[bad](#fake)\n')
            status, output = self.check(root)
            self.assertEqual(status, 1)
            self.assertNotIn("missing.md", output)
            self.assertIn("#fake (missing anchor)", output)
        self.assertEqual(checker.anchors("## The `kairos` command\n")[1], {"the-kairos-command"})
        self.assertEqual(checker.anchors('`<a id="inline-example"></a>`')[0], set())


    def test_plain_text_section_references_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "docs").mkdir()
            (root / ".check-links.json").write_text('{"skip": ["SAFETY.md"], "refs": {"Core": "operating-contract.md"}}')
            (root / "operating-contract.md").write_text("## Safety boundaries <a id=\"s\"></a>\n")
            (root / "SAFETY.md").write_text('> <a id="standard-rollback"></a>Rollback.\n')
            (root / "docs" / "guide.md").write_text(
                "## 2. Tools\n- **Cleanup:** text\n")
            (root / "README.md").write_text(
                '(`docs/guide.md`, "Tools") and\n(Core, "Safety\nboundaries"), "Cleanup" below,\n'
                '[rollback](SAFETY.md#standard-rollback), (`~/Code/kairos/CLAUDE.md`, "Elsewhere").\n'
                '## Cleanup <a id="cleanup"></a>\n')
            self.assertEqual(self.check(root), (0, "3 files checked, 0 findings, 0 warnings\n"))
            (root / "README.md").write_text(
                '(`docs/guide.md`, "Setup"), Core\'s "Change safety", "Profile" above.\n')
            status, output = self.check(root)
            self.assertEqual(status, 1)
            for name in ("Setup", "Change safety", "Profile"):
                self.assertIn(f'REF README.md: "{name}"', output)

    def test_settings_file_aliases_and_skipped_link_targets(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".check-links.json").write_text('{"skip": ["docs/archive"], "aliases": ["~/Code/repo/"]}')
            write(root, "docs/archive/old.md", text="## Old title\n")
            write(root, "guide.md", text="## Setup <a id=\"setup\"></a>\n")
            write(root, "README.md", text='(`~/Code/repo/guide.md`, "Setup"), (`~/Code/other/x.md`, "Gone").\n')
            self.assertEqual(self.check(root), (0, "2 files checked, 0 findings, 0 warnings\n"))
            write(root, "README.md", text='(`~/Code/repo/guide.md`, "Teardown") [old](docs/archive/old.md#old-title)\n')
            status, output = self.check(root)
            self.assertEqual(status, 1)
            self.assertIn('REF README.md: "Teardown"', output)
            self.assertIn("UNSTABLE README.md: docs/archive/old.md#old-title", output)

    def test_root_defaults_to_the_current_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            write(Path(folder), "README.md", text="[bad](missing.md)\n")
            result = subprocess.run([sys.executable, "-I", str(SCRIPT)], cwd=folder, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("LINK README.md: missing.md", result.stdout)

    def test_glossary_terms_are_defined_once_and_global_terms_not_repeated(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shared = root / "global.md"
            shared.write_text('| <a id="rollback"></a>Rollback / Undo | Steps that undo a change. |\n')
            write(root, "repo/docs/glossary.md", text=(
                '| Term | Meaning |\n| --- | --- |\n'
                '| <a id="widget"></a>Widget | A part. |\n'
                '| <a id="gadget"></a>Gadget / widget | Another part. |\n'
                f'| <a id="undo"></a>Undo | Here it means revert. [Global]({checker.GLOBAL_URL}#rollback) |\n'
                '| <a id="rollback"></a>Rollback | Our own copy. |\n'))
            write(root, "repo/README.md", text=f"[ok]({checker.GLOBAL_URL}#rollback) [bad]({checker.GLOBAL_URL}#nope)\n")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                status = checker.main(str(root / "repo"), shared=str(shared))
            lines = output.getvalue().splitlines()
            self.assertEqual(status, 1)
            self.assertEqual(lines[:-1], [
                f"LINK README.md: {checker.GLOBAL_URL}#nope (missing anchor)",
                'DEF docs/glossary.md:4: "widget" is already defined on line 3',
                'DEF docs/glossary.md:6: "rollback" is a global term; remove the row, '
                f"or link {checker.GLOBAL_URL}#rollback to mark a local meaning"])

    def test_define_prints_the_repository_meaning_then_the_global_one(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shared = root / "global.md"
            shared.write_text('| <a id="rollback"></a>Rollback | Steps that undo a change. |\n')
            write(root, "repo/glossary.md", text='| <a id="r"></a>Rollback window | One hour. |\n')
            write(root, "other/glossary.md", text='| <a id="r"></a>Rollback plan | Client secret. |\n')
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                status = checker.define(str(root / "repo"), "ROLL", shared=str(shared))
            self.assertEqual((status, output.getvalue()), (0,
                "Rollback window (glossary.md:1): One hour.\nRollback (global:1): Steps that undo a change.\n"))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(checker.define(str(root / "repo"), "deploy", shared=str(shared)), 1)
        result = self.run_cli("--define", "zzz-no-such-term", str(SCRIPT.parent))
        self.assertEqual((result.returncode, result.stdout), (1, 'No glossary defines "zzz-no-such-term".\n'))

    PARAGRAPH = ("Every scheduled report gathers invoices from accounting, reconciles payments against bank "
                 "statements, flags mismatched totals, emails finance reviewers, archives approved batches, "
                 "and records audit notes before closing the monthly ledger period.")

    def test_near_duplicates_warn_with_both_locations_without_failing(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write(root, "a.md", text="# A\n\n" + self.PARAGRAPH + "\n")
            write(root, "b.md", text=self.PARAGRAPH.replace("emails finance", "notifies finance") + "\n")
            write(root, "c.md", text="Unrelated words about gardening, tomatoes, compost, watering, sunlight, "
                                     "pruning, mulch, seedlings, harvest, trellis, aphids, ladybugs, soil, "
                                     "worms, rain, shade, frost, seeds, greenhouse.\n")
            status, output = self.check(root)
            self.assertEqual(status, 0)
            self.assertIn("NEAR (warning) a.md:3 ~ b.md:1", output)
            self.assertTrue(output.endswith("3 files checked, 0 findings, 1 warnings\n"))
            (root / ".check-links.json").write_text('{"similar_ok": [{"files": ["b.md", "a.md"], "reason": "test"}]}')
            self.assertNotIn("NEAR", self.check(root)[1])
            (root / ".check-links.json").write_text('{"similar_ok": [{"files": ["b.md", "a.md"]}]}')
            with self.assertRaises(SystemExit):
                self.check(root)
        self.assertNotEqual(checker.paragraphs("x", "never " + self.PARAGRAPH)[0][2],
                            checker.paragraphs("x", self.PARAGRAPH)[0][2])  # negation is kept

    def test_generated_copies_only_duplicate_authored_text(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".check-links.json").write_text('{"generated": ["CLAUDE.md", "AGENTS.md"]}')
            write(root, "CLAUDE.md", "AGENTS.md", text=self.PARAGRAPH + "\n")
            self.assertEqual(self.check(root), (0, "2 files checked, 0 findings, 0 warnings\n"))
            write(root, "docs/guide.md", text=self.PARAGRAPH + "\n")
            status, output = self.check(root)
            self.assertEqual(status, 1)
            self.assertIn("DUP AGENTS.md, CLAUDE.md, docs/guide.md:", output)

    GARDEN = ("Unrelated words about gardening, tomatoes, compost, watering, sunlight, pruning, mulch, "
              "seedlings, harvest, trellis, aphids, ladybugs, soil, worms, rain, shade, frost, seeds, greenhouse.")

    def themes_repo(self, root):
        """Two hidden pairs (generated copies, a similar_ok pair) scoring above two pairs left to review."""
        (root / ".check-links.json").write_text(
            '{"generated": ["CLAUDE.md", "AGENTS.md"],'
            ' "similar_ok": [{"files": ["notes/b.md", "a.md"], "reason": "each is read alone"}]}')
        write(root, "CLAUDE.md", "AGENTS.md", text=self.PARAGRAPH + "\n")
        write(root, "a.md", "notes/b.md", text=self.GARDEN + "\n")
        write(root, "guide.md", text=self.PARAGRAPH.replace("emails finance", "notifies finance") + "\n")

    def themes(self, root):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = checker.themes(str(root))
        return status, output.getvalue().splitlines()

    def test_themes_hide_pairs_the_settings_accept_before_the_display_cap(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.themes_repo(root)
            status, lines = self.themes(root)
            self.assertEqual(status, 0)
            self.assertEqual([line.split()[1:4] for line in lines[:-1]],
                             [["AGENTS.md:1", "~", "guide.md:1"], ["CLAUDE.md:1", "~", "guide.md:1"]])
            self.assertEqual(lines[-1], "5 paragraphs in 5 files, 4 pairs at or above 0.3, "
                                        "2 hidden by .check-links.json, 2 to review, 2 shown")
            shown = checker.MAX_PAIRS
            checker.MAX_PAIRS = 1  # the hidden pairs score higher, so they would fill a cap applied first
            try:
                status, lines = self.themes(root)
            finally:
                checker.MAX_PAIRS = shown
            self.assertEqual(len(lines), 2)
            self.assertIn("guide.md:1", lines[0])
            self.assertTrue(lines[-1].endswith("2 to review, 1 shown"))

    def test_themes_json_lists_every_pair_to_review_without_the_cap(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.themes_repo(root)
            shown = checker.MAX_PAIRS
            checker.MAX_PAIRS = 1
            output = io.StringIO()
            try:
                with contextlib.redirect_stdout(output):
                    status = checker.themes(str(root), as_json=True)
            finally:
                checker.MAX_PAIRS = shown
            report = json.loads(output.getvalue())
            self.assertEqual(status, 0)
            self.assertEqual((report["files"], report["paragraphs"], report["pairs_found"], report["hidden"]),
                             (5, 5, 4, 2))
            self.assertEqual([(p["a"], p["b"]) for p in report["pairs"]], [
                ({"file": "AGENTS.md", "line": 1}, {"file": "guide.md", "line": 1}),
                ({"file": "CLAUDE.md", "line": 1}, {"file": "guide.md", "line": 1})])
            self.assertTrue(all(p["score"] >= checker.MIN_SCORE and p["shared"] for p in report["pairs"]))
        self.assertEqual(self.run_cli("--json", str(SCRIPT.parent)).returncode, 2)  # --json needs --themes

    def test_terms_lists_technical_words_no_glossary_defines(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shared = root / "global.md"
            shared.write_text('| <a id="credential"></a>Credential / API token | A secret. |\n')
            write(root, "repo/glossary.md", text='| <a id="mcp"></a>MCP | Tools. |\n| <a id="x"></a>SDK2 | Kit. |\n')
            write(root, "repo/README.md", text=(
                "Call the APIs over MCP. Ship the SDKs to GitHub and the SDK to npm.\n"
                "Not in `CODE`, [a link](docs/LINK.md), docs/PATH.md, --FLAG or https://x.io/URLPART.\n"
                "```\nFENCED\n```\n"))
            write(root, "repo/docs/LINK.md", text="See GitHub.\n")
            write(root, "repo/docs/third.md", text="GitHub again.\n")
            found, explained = checker.undefined_terms(str(root / "repo"), shared=str(shared))
            self.assertEqual(dict(found), {"SDK": ["README.md:1", "README.md:1"],
                                           "GitHub": ["README.md:1", "docs/LINK.md:1", "docs/third.md:1"]})
            self.assertEqual(dict(explained), {})
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                status = checker.list_terms(str(root / "repo"), shared=str(shared))
            self.assertEqual((status, output.getvalue()), (0,
                "GitHub used 3x in 3 files, first README.md:1\n"
                "2 technical-looking words no glossary defines: 0 explained in 2+ files, 1 more used in 3+ files; "
                "1 shown, 1 used in fewer files not shown\n"))

    def test_terms_puts_words_explained_in_two_files_first(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shared = root / "global.md"
            shared.write_text("")
            write(root, "repo/a.md", text="The CLI signs in with PKCE (a login safety check).\n"
                                          "UTC here.\n")
            write(root, "repo/b.md", text="**PKCE**: the check the CLI uses.\n\nUTC there.\n")
            write(root, "repo/c.md", text="Proof Key for Code Exchange (PKCE) again. UTC too.\n"
                                          "PKCE (RFC 7636) is not an explanation, nor is PKCE alone.\n")
            write(root, "repo/d.md", text="GoTrue is a login service.\n"  # explained once: hidden
                  # Not explanations: a label, a note, a time zone, a word mid-sentence, a non-matching expansion.
                  "Supabase (PostGIS), M-Lab (CC0), OSRM (foot profile; no transit), 2026-10-03 (PHT).\n"
                  "A blank value in JobLogic is a gap. Some Other Thing (PKCE).\n")
            for name in ("e", "f", "g"):  # explained once: ranks by files used, so after UTC
                write(root, f"repo/{name}.md", text="ZZZ (a later word) and ZZZ.\n" if name == "e" else "ZZZ.\n")
            write(root, "repo/h.md", text="UTC once more.\n")
            for name in ("i", "j", "k"):  # record numbers are not terms
                write(root, f"repo/{name}.md", text="Job I0000592 and quote QUO09860.\n")
            found, explained = checker.undefined_terms(str(root / "repo"), shared=str(shared))
            self.assertEqual(dict(explained), {"PKCE": ["a.md:1", "b.md:1", "c.md:1"], "GoTrue": ["d.md:1"],
                                              "ZZZ": ["e.md:1"]})
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                checker.list_terms(str(root / "repo"), shared=str(shared))
            self.assertEqual(output.getvalue().splitlines(), [
                "PKCE explained in 3 files (a.md:1, b.md:1, c.md:1); used 6x in 4 files",
                "UTC used 4x in 4 files, first a.md:2",
                "ZZZ used 4x in 3 files, first e.md:1",
                "11 technical-looking words no glossary defines: 1 explained in 2+ files, "
                "2 more used in 3+ files; 3 shown, 8 used in fewer files not shown",
            ])

    def test_themes_scores_do_not_change_when_pairs_are_hidden(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.themes_repo(root)
            hidden = [line for line in self.themes(root)[1] if "guide.md" in line]
            (root / ".check-links.json").unlink()
            shown = [line for line in self.themes(root)[1] if "guide.md" in line]
            self.assertEqual(hidden, shown)
            self.assertEqual(len(shown), 2)

    def test_similar_ok_never_excuses_an_exact_duplicate(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.themes_repo(root)
            status, output = self.check(root)
            self.assertEqual(status, 1)
            self.assertIn("DUP a.md, notes/b.md:", output)
            self.assertNotIn("NEAR (warning) a.md", output)

    def test_glossary_paths_outside_the_repository_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write(root, "client/glossary.md", text='| <a id="x"></a>Secret | Client only. |\n')
            write(root, "repo/README.md")
            (root / "repo" / ".check-links.json").write_text('{"glossary": "../client/glossary.md"}')
            with self.assertRaises(SystemExit):
                self.check(root / "repo")
            (root / "repo" / "terms.md").symlink_to(root / "client" / "glossary.md")
            (root / "repo" / ".check-links.json").write_text('{"glossary": "terms.md"}')
            with self.assertRaises(SystemExit):
                self.check(root / "repo")

    def test_links_handed_to_lychee_skip_only_local_link_findings(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shared = root / "global.md"
            shared.write_text('| <a id="r"></a>Rollback | Undo. |\n')
            write(root, "repo/a.md", text="## Old title\n")
            write(root, "repo/README.md", text=(
                f"[m](missing.md) [x](a.md#nope) [u](a.md#old-title) [g]({checker.GLOBAL_URL}#gone)\n"))
            (root / "repo" / ".check-links.json").write_text('{"links": "lychee"}')
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                checker.main(str(root / "repo"), shared=str(shared))
            self.assertEqual(output.getvalue().splitlines()[:-1], [
                "UNSTABLE README.md: a.md#old-title (heading has no <a id>)",
                f"LINK README.md: {checker.GLOBAL_URL}#gone (missing anchor)"])

    def test_vale_files_come_from_glossary_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shared = root / "global.md"
            shared.write_text('| <a id="llm"></a>LLM | A model. |\n'
                              '| <a id="r"></a>Rollback | Undo. <!-- reject: trial run --> |\n')
            write(root, "repo/glossary.md", text=(
                '| <a id="k"></a>KairOS / .gitignore | An app. <!-- reject: Kairos app, kairos-app --> |\n'
                '| <a id="p"></a>Preview / dry-run | A safe run. <!-- reject: dry run, dry runs, trial run, dry.run --> |\n'
                '| <a id="t"></a>API token / dueAt / 0. Now | Fields. |\n'))
            with contextlib.redirect_stdout(io.StringIO()):
                checker.vale(str(root / "repo"), ".vale/styles", shared=str(shared))
            styles = root / "repo" / ".vale" / "styles"
            self.assertEqual((styles / "config/vocabularies/Global/accept.txt").read_text(), "(?i)LLM\n(?i)Rollback\n")
            # Only a one-word term with an inner capital and a lowercase letter keeps its exact case: not a
            # phrase, a first capital (table layout) or all capitals (PATH is also a word).
            self.assertEqual((styles / "config/vocabularies/Project/accept.txt").read_text(),
                             "(?i)0\\. Now\n(?i)API token\n(?i)Preview\n(?i)\\.gitignore\n(?i)dry\\-run\nKairOS\ndueAt\n")
            rule = (styles / "Glossary/Substitutions.yml").read_text()
            self.assertIn("vocab: false\n", rule)
            # A respelling of one synonym (or of its plural) suggests that synonym (or its plural), other wording
            # the row's first term, lowercased when the rejected wording is; keys are escaped, since Vale reads
            # them as patterns; and the local glossary's suggestion wins over the global one's. A term of more
            # than one word is also rejected as one word, unless it holds other punctuation (0. Now).
            self.assertIn('  "apitoken": "API token"\n  "dry run": "dry-run"\n  "dry runs": "dry-runs"\n'
                          '  "dry\\\\.run": "preview"\n  "dryrun": "dry-run"\n  "kairos app": "KairOS"\n'
                          '  "kairos\\\\-app": "KairOS"\n  "trial run": "preview"\n', rule)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                checker.define(str(root / "repo"), "kairos", shared=str(shared))
            self.assertEqual(output.getvalue(), "KairOS / .gitignore (glossary.md:1): An app.\n")
            shared.write_text("")
            write(root, "repo/glossary.md", text='| <a id="k"></a>KairOS | An app. |\n')
            with contextlib.redirect_stdout(io.StringIO()):
                checker.vale(str(root / "repo"), ".vale/styles", shared=str(shared))
            self.assertIn("swap: {}\n", (styles / "Glossary/Substitutions.yml").read_text())

    # Each comment style: (file, an anchor comment, a doc-ref comment, a string holding a marker).
    STYLES = {
        "a.py": ("# doc-anchor: here\n", "x = 1  # doc-ref: guide.md#setup\n", 's = "# doc-anchor: fake"\n'),
        "a.sh": ("# doc-anchor: here\n", "echo hi # doc-ref: guide.md#setup\n", "echo '# doc-anchor: fake' a#b\n"),
        "a.yml": ("# doc-anchor: here\n", "key: v # doc-ref: guide.md#setup\n", "url: 'x # doc-anchor: fake'\n"),
        "a.yaml": ("# doc-anchor: here\n", "- v # doc-ref: guide.md#setup.\n", 'k: "# doc-anchor: fake"\n'),
        "a.toml": ("# doc-anchor: here\n", "k = 1 # doc-ref: guide.md#setup\n", "s = '''\n# doc-anchor: fake\n'''\n"),
        "a.js": ("// doc-anchor: here\n", "f(); /* doc-ref: guide.md#setup */\n", "s = `\n// doc-anchor: fake`;\n"),
        "a.ts": ("/**\n * doc-anchor: here\n */\n", "// doc-ref: guide.md#setup\n", "s = '// doc-anchor: fake';\n"),
        "a.tsx": ("{/* doc-anchor: here */}\n", "// doc-ref: guide.md#setup\n", 's = "/* doc-anchor: fake */";\n'),
    }
    GUIDE = '## Setup <a id="setup"></a>\n## Plain heading\n'

    def code_repo(self, root, settings='{"code": ["src"]}'):
        if settings is not None:
            (root / ".check-links.json").write_text(settings)
        write(root, "guide.md", text=self.GUIDE)
        for name, (anchor, ref, string) in self.STYLES.items():
            write(root, "src/" + name, text=anchor + ref + string)

    def test_code_anchors_and_refs_in_each_comment_style(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.code_repo(root)
            links = " ".join(f"[{n}](src/{n}#here)" for n in self.STYLES)
            write(root, "README.md", text=links + "\n")
            self.assertEqual(self.check(root), (0, "2 files checked, 8 code files checked, 0 findings, 0 warnings\n"))
            fakes = " ".join(f"[{n}](src/{n}#fake)" for n in self.STYLES)
            write(root, "README.md", text=fakes + "\n")
            status, output = self.check(root)
            self.assertEqual(status, 1)
            self.assertEqual(output.splitlines()[:-1],
                             [f"LINK README.md: src/{n}#fake (missing anchor)" for n in self.STYLES])

    def test_broken_code_links_anchors_and_refs_are_findings(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".check-links.json").write_text('{"code": ["tool.py", "scripts/*.sh"]}')
            write(root, "guide.md", text=self.GUIDE)
            write(root, "tool.py", text=(
                "# doc-anchor: retry\n# doc-anchor: retry\n# doc-anchor: Bad_Id\n"
                "# doc-ref: gone.md\n# doc-ref: guide.md#nope\n# doc-ref: guide.md#plain-heading\n"
                "# doc-ref: guide.md#setup\n# doc-ref: scripts/run.sh#go\n# doc-ref: scripts/run.sh#stop\n"))
            write(root, "scripts/run.sh", text="#!/bin/sh\n# doc-anchor: go\n")
            write(root, "README.md", text="[a](missing.py#x) [b](tool.py#nope) [c](tool.py#L12) [d](tool.py#retry)\n")
            status, output = self.check(root)
            self.assertEqual(status, 1)
            self.assertEqual(output.splitlines(), [
                "LINK README.md: missing.py#x (missing file)",
                "LINK README.md: tool.py#nope (missing anchor)",
                "LINK README.md: tool.py#L12 (missing anchor)",
                'ANCHOR tool.py:2: "retry" is already an anchor on line 1',
                'ANCHOR tool.py:3: "Bad_Id" is not a valid anchor id; use a-z, 0-9 and -',
                "LINK tool.py:4: gone.md (missing file)",
                "LINK tool.py:5: guide.md#nope (missing anchor)",
                "UNSTABLE tool.py:6: guide.md#plain-heading (heading has no <a id>)",
                "LINK tool.py:9: scripts/run.sh#stop (missing anchor)",
                "2 files checked, 2 code files checked, 9 findings, 0 warnings"])

    def test_without_the_code_setting_nothing_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.code_repo(root, settings=None)
            write(root, "src/bad.py", text="# doc-ref: gone.md\n# doc-anchor: x\n# doc-anchor: x\n")
            write(root, "README.md", text="[a](src/a.py#nope) [b](src/a.py#fake)\n")
            self.assertEqual(self.check(root), (0, "2 files checked, 0 findings, 0 warnings\n"))
            result = self.run_cli(folder)
            self.assertEqual((result.returncode, result.stdout), (0, "2 files checked, 0 findings, 0 warnings\n"))

    def test_skipped_and_hidden_code_folders(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".check-links.json").write_text(
                '{"code": ["./src/", ".github/workflows", "*/.cfg/*.yml", "*.py"], "skip": ["vendor", "src/old"]}')
            write(root, "README.md", text="[v](src/vendor/x.py#nope) [o](other.ts#L3)\n")
            write(root, "other.ts", text="let a = 1;\n")
            write(root, "src/keep.py", text="x = 1\n")
            for name in ("src/vendor/x.py", "src/old/y.py", ".github/workflows/ci.yml", ".hidden/z.py",
                         "tools/.cfg/a.yml"):
                write(root, name, text="# doc-ref: gone.md\n")
            status, output = self.check(root)
            self.assertEqual(output.splitlines(), [  # code anchors are checked only in the files code names
                "LINK .github/workflows/ci.yml:1: gone.md (missing file)",
                "LINK tools/.cfg/a.yml:1: gone.md (missing file)",
                "1 files checked, 3 code files checked, 2 findings, 0 warnings"])

    def test_code_entries_that_match_nothing_are_findings(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".check-links.json").write_text('{"code": ["./src/*.ts", "lib/*.rs"]}')
            write(root, "src/a.ts", text="// doc-ref: gone.md\n")
            self.assertEqual(self.check(root)[1].splitlines(), [
                'LINK .check-links.json: code entry "lib/*.rs" (matches no code files)',
                "LINK src/a.ts:1: gone.md (missing file)",
                "0 files checked, 1 code files checked, 2 findings, 0 warnings"])

    def test_doc_refs_stay_inside_the_repository_and_need_a_file_for_a_fragment(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write(root, "outside.md", text="## Out\n")
            (root / "repo" / ".check-links.json").parent.mkdir()
            (root / "repo" / ".check-links.json").write_text('{"code": ["a.py"]}')
            write(root, "repo/docs/x.md", text="text\n")
            write(root, "repo/a.py", text="# doc-ref: docs#x\n# doc-ref: ../outside.md#nope\n# doc-ref: /etc/hosts\n"
                                          "# doc-ref: docs\n")
            self.assertEqual(self.check(root / "repo")[1].splitlines(), [
                "LINK a.py:1: docs#x (fragment on a folder)",
                "LINK a.py:2: ../outside.md#nope (outside the repository)",
                "LINK a.py:3: /etc/hosts (outside the repository)",
                "1 files checked, 1 code files checked, 3 findings, 0 warnings"])

    def test_yaml_block_scalars_are_strings(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".check-links.json").write_text('{"code": ["ci.yml"]}')
            write(root, "ci.yml", text=(
                "steps:\n  - run: |  # doc-anchor: real\n      echo hi # doc-anchor: fake\n\n      echo two\n"
                "    name: x # doc-anchor: after\n  - >-\n    folded # doc-anchor: fake2\n"))
            write(root, "README.md", text="[a](ci.yml#real) [b](ci.yml#after) [c](ci.yml#fake) [d](ci.yml#fake2)\n")
            self.assertEqual(self.check(root)[1].splitlines()[:-1], [
                "LINK README.md: ci.yml#fake (missing anchor)", "LINK README.md: ci.yml#fake2 (missing anchor)"])

    def test_lychee_mode_still_checks_code_anchors_and_refs(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".check-links.json").write_text('{"code": ["tool.py"], "links": "lychee"}')
            write(root, "tool.py", text="# doc-anchor: here\n# doc-ref: gone.md\n# doc-ref: README.md#nope\n")
            write(root, "README.md", text="[a](gone.py#x) [b](tool.py#nope) [c](tool.py#here) [d](README.md#nope)\n")
            self.assertEqual(self.check(root)[1].splitlines(), [
                "LINK README.md: tool.py#nope (missing anchor)",  # lychee passes any #fragment on a code file
                "LINK tool.py:2: gone.md (missing file)",  # lychee never reads code comments
                "LINK tool.py:3: README.md#nope (missing anchor)",
                "1 files checked, 1 code files checked, 3 findings, 0 warnings"])

    def test_bad_code_setting_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / ".check-links.json").write_text('{"code": "src"}')
            with self.assertRaises(SystemExit):
                self.check(Path(folder))

    def test_show_prints_one_anchored_comment_block(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write(root, "repo/tool.py", text=(
                "import os\n\n# Retries back off twice.\n# doc-anchor: retry\n# Then give up.\nx = 1  # after\n"
                "y = 2  # doc-anchor: inline\n"))
            write(root, "repo/web.ts", text="/*\n * doc-anchor: block\n */\nlet a = 1;\n")
            write(root, "secret.py", text="# doc-anchor: retry\n")
            result = self.run_cli("--show", "tool.py#retry", str(root / "repo"))
            self.assertEqual((result.returncode, result.stdout),
                             (0, "tool.py:3\n# Retries back off twice.\n# doc-anchor: retry\n# Then give up.\n"))
            result = self.run_cli("--show", "tool.py#inline", str(root / "repo"))
            self.assertEqual(result.stdout, "tool.py:7\ny = 2  # doc-anchor: inline\n")
            result = self.run_cli("--show", "web.ts#block", str(root / "repo"))
            self.assertEqual(result.stdout, "web.ts:1\n/*\n * doc-anchor: block\n */\n")
            result = self.run_cli("--show", "tool.py#nope", str(root / "repo"))
            self.assertEqual((result.returncode, result.stdout), (1, 'tool.py has no doc-anchor "nope".\n'))
            result = self.run_cli("--show", "../secret.py#retry", str(root / "repo"))
            self.assertEqual((result.returncode, result.stderr), (1, ""))
            self.assertIn("outside the repository", result.stdout)
            (root / "repo" / "link.py").symlink_to(root / "secret.py")
            result = self.run_cli("--show", "link.py#retry", str(root / "repo"))
            self.assertEqual(result.returncode, 1)
            self.assertIn("outside the repository", result.stdout)
            # Only \n ends a line: a form feed or U+2028 earlier must not shift what is printed.
            (root / "repo" / "odd.py").write_text("x = 1  # \f \n# doc-anchor: z\n# more\n", encoding="utf-8")
            result = self.run_cli("--show", "odd.py#z", str(root / "repo"))
            self.assertEqual(result.stdout, "odd.py:2\n# doc-anchor: z\n# more\n")


if __name__ == "__main__":
    unittest.main()
