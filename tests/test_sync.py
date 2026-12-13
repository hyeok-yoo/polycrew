"""Shared instructions: one AGENTS.md, each agent connected the way it reads instructions.

Every test runs in a temporary home (HOME, USERPROFILE and CODEX_HOME point into it), so the real ~ is never
read or written. test_real_home_untouched checks that, too.
"""

import os
import pathlib
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("POLYCREW_HOME", tempfile.mkdtemp(prefix="polycrew-test-"))

from polycrew import setup, sync, util  # noqa: E402

REAL_HOME = pathlib.Path.home()
REAL_FILES = [REAL_HOME / ".claude" / "CLAUDE.md", REAL_HOME / ".agents" / "AGENTS.md",
              REAL_HOME / ".codex" / "AGENTS.md", REAL_HOME / ".config" / "opencode" / "AGENTS.md"]


def _stamp():
    out = {}
    for p in REAL_FILES:
        try:
            st = p.lstat()
            out[str(p)] = (st.st_mtime_ns, st.st_size)
        except OSError:
            out[str(p)] = None
    return out


REAL_BEFORE = _stamp()


class HomeCase(unittest.TestCase):
    """A fake home with no agents installed unless a test adds them."""

    def setUp(self):
        self.data = pathlib.Path(os.environ["POLYCREW_HOME"])
        shutil.rmtree(self.data / "shared", ignore_errors=True)
        util.policy_path().unlink(missing_ok=True)
        self.h = pathlib.Path(tempfile.mkdtemp(prefix="polycrew-home-"))
        env = {"HOME": str(self.h), "USERPROFILE": str(self.h), "CODEX_HOME": ""}
        self.env = mock.patch.dict(os.environ, env)
        self.env.start()
        self.which = mock.patch("polycrew.sync.shutil.which", return_value=None)
        self.which.start()
        self.assertEqual(pathlib.Path.home(), self.h)
        self.policy(instructions=True, targets=["claude", "antigravity", "codex"])

    def tearDown(self):
        self.which.stop()
        self.env.stop()
        shutil.rmtree(self.h, ignore_errors=True)

    # helpers
    def policy(self, instructions=True, targets=None, **extra):
        util.write_json(util.policy_path(), {"sharing": {"instructions": instructions,
                                                         "instruction_targets": targets or [], **extra}})

    def put(self, rel, text):
        p = self.h / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")
        return p

    def install(self, *agents):
        dirs = {"claude": ".claude", "antigravity": ".gemini/antigravity", "codex": ".codex", "opencode": ".config/opencode"}
        for a in agents:
            (self.h / dirs[a]).mkdir(parents=True, exist_ok=True)

    def src(self):
        return self.h / ".agents" / "AGENTS.md"

    def actions(self, pl):
        return {s["agent"]: s["action"] for s in pl["steps"]}

    def backups(self):
        d = self.data / "shared" / "backups"
        return sorted(x.name for x in d.rglob("*") if x.is_file()) if d.exists() else []


class EmptyHome(HomeCase):
    def test_nothing_installed_plan_only_creates_the_file(self):
        pl = sync.plan()
        self.assertFalse(pl["source"]["exists"])
        self.assertEqual(pl["targets"], [])
        self.assertEqual(self.actions(pl), {"source": "create"})
        self.assertFalse(self.src().exists())  # plan never writes

    def test_fresh_agents_get_connected(self):
        self.install("claude", "antigravity", "codex", "opencode")
        pl = sync.plan()
        self.assertEqual(pl["targets"], ["claude", "antigravity", "codex"])  # OpenCode only when picked
        # no CLAUDE.md: Claude Code has no user-level AGENTS.md, so the @ line needs a CLAUDE.md; that is asked
        self.assertEqual(self.actions(pl), {"source": "create", "claude": "ask", "antigravity": "link", "codex": "link"})
        self.assertNotIn("claude", {s["agent"] for s in pl["changes"]})
        r = sync.apply()
        self.assertTrue(self.src().exists())
        self.assertFalse((self.h / ".claude/CLAUDE.md").exists())  # never created unasked
        for rel in (".gemini/config/plugins/polycrew-rules/rules/AGENTS.md", ".codex/AGENTS.md"):
            p = self.h / rel
            self.assertTrue(p.exists(), rel)
            self.src().write_text("new rule\n", encoding="utf-8")
            if p.is_symlink():
                self.assertEqual(p.read_text(encoding="utf-8"), "new rule\n")
        self.assertTrue((self.h / ".gemini/config/plugins/polycrew-rules/plugin.json").exists())
        self.assertFalse((self.h / ".config/opencode/AGENTS.md").exists())
        self.assertEqual(self.backups(), [])  # nothing existed, so nothing to back up
        self.assertEqual({d["agent"] for d in r["done"]}, {"source", "antigravity", "codex"})
        self.assertEqual(self.actions(sync.plan())["claude"], "ask")  # still asked next time

    def test_create_claude_md_when_chosen(self):
        self.install("claude")
        self.assertEqual(self.actions(sync.plan(choices={"claude": "create"}))["claude"], "import")
        sync.apply(choices={"claude": "create"})
        self.assertEqual((self.h / ".claude/CLAUDE.md").read_text(encoding="utf-8"), "@~/.agents/AGENTS.md\n")
        self.assertEqual(self.actions(sync.plan())["claude"], "keep")

    def test_empty_claude_md_gets_the_line(self):  # it exists, so nothing is created
        self.install("claude")
        self.put(".claude/CLAUDE.md", "")
        self.assertEqual(self.actions(sync.plan())["claude"], "import")

    def test_quick_setup_asks_before_creating_claude_md(self):
        self.install("claude", "codex")
        setup.apply({"quick": True})
        self.assertFalse((self.h / ".claude/CLAUDE.md").exists())
        sh = util.read_json(util.policy_path(), {})["sharing"]
        self.assertEqual(sh["instruction_targets"], ["codex"])
        setup.apply({"quick": True, "choices": {"claude": "create"}})
        self.assertTrue((self.h / ".claude/CLAUDE.md").exists())
        self.assertEqual(util.read_json(util.policy_path(), {})["sharing"]["instruction_targets"], ["claude", "codex"])


class ProjectNote(HomeCase):
    """Claude Code reads a project's AGENTS.md only where there is no CLAUDE.md (2.1.277+)."""

    def project(self, **files):
        d = self.h / "work" / "proj"
        d.mkdir(parents=True, exist_ok=True)
        for rel, text in files.items():
            p = d / rel.replace("__", "/")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        return d

    def test_both_files(self):
        d = self.project(**{"CLAUDE.md": "# notes\n", "AGENTS.md": "rules\n"})
        self.assertIn("reads only CLAUDE.md", sync.project_note(d, (2, 1, 332)))

    def test_both_but_claude_imports_agents(self):
        d = self.project(**{"CLAUDE.md": "@AGENTS.md\n# notes\n", "AGENTS.md": "rules\n"})
        self.assertIsNone(sync.project_note(d, (2, 1, 332)))

    def test_dot_claude_claude_md_counts(self):
        d = self.project(**{".claude__CLAUDE.md": "x\n", "AGENTS.md": "rules\n"})
        self.assertIsNotNone(sync.project_note(d, (2, 1, 332)))

    def test_agents_only(self):
        d = self.project(**{"AGENTS.md": "rules\n"})
        self.assertIsNone(sync.project_note(d, (2, 1, 277)))
        self.assertIn("2.1.276", sync.project_note(d, (2, 1, 276)))
        with mock.patch("polycrew.sync.claude_version", return_value=None):
            self.assertIsNone(sync.project_note(d))  # version unknown: say nothing

    def test_nothing_to_say(self):
        self.assertIsNone(sync.project_note(self.project(**{"CLAUDE.md": "x\n"}), (2, 1, 1)))
        self.assertIsNone(sync.project_note(None))
        self.assertIsNone(sync.project_note(self.h / "nope"))
        self.put("CLAUDE.md", "x\n")
        self.put("AGENTS.md", "y\n")
        self.assertIsNone(sync.project_note(self.h))  # home itself is not a project

    def test_version_parsed_and_cached(self):
        exe = self.put("bin/claude", "")
        run = mock.Mock(return_value=mock.Mock(stdout="2.1.332 (Claude Code)\n"))
        with mock.patch("polycrew.sync.shutil.which", return_value=str(exe)), \
                mock.patch("polycrew.sync.subprocess.run", run):
            self.assertEqual(sync.claude_version(), (2, 1, 332))
            self.assertEqual(sync.claude_version(), (2, 1, 332))
        self.assertEqual(run.call_count, 1)
        with mock.patch("polycrew.sync.shutil.which", return_value=str(exe)), \
                mock.patch("polycrew.sync.subprocess.run", return_value=mock.Mock(stdout="garbage")):
            (self.data / "shared" / "claude-version.json").unlink()
            self.assertIsNone(sync.claude_version())


class ClaudeOnly(HomeCase):
    TEXT = "# My rules\nAnswer briefly.\n"

    def test_claude_text_becomes_the_shared_file(self):
        self.install("claude", "codex")
        self.put(".claude/CLAUDE.md", self.TEXT)
        pl = sync.plan()
        self.assertEqual(pl["source"]["from"], "claude")
        self.assertEqual(self.actions(pl), {"source": "create", "claude": "wrap", "codex": "link"})
        sync.apply()
        self.assertEqual(self.src().read_text(encoding="utf-8"), self.TEXT)
        self.assertEqual((self.h / ".claude/CLAUDE.md").read_text(encoding="utf-8"), "@~/.agents/AGENTS.md\n")
        self.assertEqual(len([b for b in self.backups() if "claude" in b]), 1)  # the old CLAUDE.md is kept
        self.assertEqual(sync.detect("claude")["state"], "linked")

    def test_existing_shared_file_claude_keeps_its_text_and_gets_one_line(self):
        self.install("claude")
        self.put(".agents/AGENTS.md", "shared\n")
        self.put(".claude/CLAUDE.md", self.TEXT)
        self.assertEqual(self.actions(sync.plan()), {"claude": "import"})
        sync.apply()
        self.assertEqual((self.h / ".claude/CLAUDE.md").read_text(encoding="utf-8"),
                         "@~/.agents/AGENTS.md\n\n" + self.TEXT)


class UserLikeHome(HomeCase):
    """The maintainer's layout: a CLAUDE.md wrapper, the user's own Antigravity plugin linking the file, empty Codex file."""

    WRAP = "@~/.agents/AGENTS.md\n\n## Claude only\n- no trailers upstream\n"

    def setUp(self):
        super().setUp()
        self.install("claude", "antigravity", "codex", "opencode")
        self.put(".agents/AGENTS.md", "# Shared\nbe direct\n")
        self.put(".claude/CLAUDE.md", self.WRAP)
        rules = self.h / ".gemini/config/plugins/core-sync/rules"
        rules.mkdir(parents=True)
        os.symlink(self.src(), rules / "AGENTS.md")
        self.put(".gemini/GEMINI.md", "Antigravity only line\n")
        self.put(".codex/AGENTS.md", "")
        old = self.put(".polycrew-data-placeholder", "")  # noqa: F841
        sync.shared_dir()
        (self.data / "shared" / "instructions.md").write_text("old 7k copy\n", encoding="utf-8")
        util.write_json(self.data / "shared" / "state.json", {"targets": {"claude": {"path": "x"}}, "held": {"side": "claude"}})
        self.before = {p: (p.lstat().st_mtime_ns, p.read_bytes() if not p.is_symlink() else os.readlink(p))
                       for p in (self.h / ".claude/CLAUDE.md", rules / "AGENTS.md", self.h / ".gemini/GEMINI.md", self.src())}

    def test_old_setup_writes_nothing_until_approved(self):
        r = sync.sync()
        self.assertTrue(r["migrate"])
        self.assertEqual(r["changed"], [])
        self.assertTrue((self.data / "shared" / "instructions.md").exists())

    def test_plan_recognises_existing_connections(self):
        pl = sync.plan()
        self.assertEqual(self.actions(pl), {"claude": "keep", "antigravity": "keep", "codex": "link", "polycrew": "retire"})
        rows = {r["agent"]: r for r in pl["agents"]}
        self.assertEqual(rows["antigravity"]["path"], "~/.gemini/config/plugins/core-sync/rules/AGENTS.md")
        self.assertEqual(rows["claude"]["how"], "import")

    def test_apply_touches_only_codex_and_the_old_copy(self):
        sync.apply()
        for p, (mt, content) in self.before.items():
            self.assertEqual(p.lstat().st_mtime_ns, mt, p)
            self.assertEqual(p.read_bytes() if not p.is_symlink() else os.readlink(p), content, p)
        self.assertFalse((self.h / ".gemini/config/plugins/polycrew-rules").exists())  # no second Antigravity copy
        self.assertEqual(sync.detect("codex")["state"], "linked")
        self.assertFalse((self.data / "shared" / "instructions.md").exists())
        legacy = sorted((self.data / "shared" / "backups" / "legacy").iterdir())
        self.assertEqual(len(legacy), 2)
        self.assertIn("old 7k copy", "".join(p.read_text(encoding="utf-8") for p in legacy))
        self.assertTrue(any("codex" in b for b in self.backups()))  # the empty Codex file, too
        self.assertEqual(sync.sync()["changed"], [])
        self.assertEqual(self.actions(sync.plan()), {"claude": "keep", "antigravity": "keep", "codex": "keep"})


class Conflicts(HomeCase):
    def setUp(self):
        super().setUp()
        self.install("claude", "codex", "opencode")
        self.put(".agents/AGENTS.md", "shared\n")
        self.put(".codex/AGENTS.md", "codex's own rules\n")
        self.put(".config/opencode/AGENTS.md", "same? no\n")

    def test_own_file_is_kept_unless_replace_is_picked(self):
        pl = sync.plan()
        self.assertEqual(self.actions(pl)["codex"], "keep")
        sync.apply()
        self.assertEqual((self.h / ".codex/AGENTS.md").read_text(encoding="utf-8"), "codex's own rules\n")
        self.assertEqual(sync.detect("codex")["state"], "own")

    def test_replace_backs_up_first(self):
        sync.apply(["codex"], {"codex": "replace"})
        self.assertEqual(sync.detect("codex")["state"], "linked")
        bak = [b for b in self.backups() if "codex" in b]
        self.assertEqual(len(bak), 1)
        self.assertEqual((self.data / "shared" / "backups" / bak[0]).read_text(encoding="utf-8"), "codex's own rules\n")

    def test_a_link_elsewhere_is_reported_not_fixed(self):
        other = self.put("elsewhere.md", "x\n")
        (self.h / ".codex/AGENTS.md").unlink()
        os.symlink(other, self.h / ".codex/AGENTS.md")
        self.assertEqual(sync.detect("codex")["state"], "broken")
        sync.apply(["codex"])
        self.assertTrue(_same(self.h / ".codex/AGENTS.md", other))

    def test_setup_quick_keeps_own_files_out_of_targets(self):
        self.put(".claude/CLAUDE.md", "claude only\n")
        r = setup.apply({"quick": True})
        self.assertTrue(r["ok"])
        s = util.read_json(util.policy_path())["sharing"]
        self.assertEqual(s["instruction_targets"], ["claude"])
        self.assertTrue(s["instructions"] and s["memory"])


def _same(a, b):
    return os.path.realpath(a) == os.path.realpath(b)


class Copies(HomeCase):
    """Where Windows refuses symbolic links, copies stand in and are kept current."""

    def setUp(self):
        super().setUp()
        self.install("codex")
        self.put(".agents/AGENTS.md", "line one\nline two\nline three\n")
        self.nolink = mock.patch("polycrew.sync.os.symlink", side_effect=OSError(1314, "privilege not held"))
        self.nolink.start()
        sync.apply(["codex"])
        self.policy(instructions=True, targets=["codex"])
        self.copy = self.h / ".codex/AGENTS.md"

    def tearDown(self):
        self.nolink.stop()
        super().tearDown()

    def test_copy_written(self):
        self.assertFalse(self.copy.is_symlink())
        self.assertEqual(self.copy.read_text(encoding="utf-8"), self.src().read_text(encoding="utf-8"))
        self.assertEqual(sync.detect("codex")["state"], "copy")

    def test_shared_change_reaches_the_copy(self):
        self.src().write_text("line one\nline two\nline three\nline four\n", encoding="utf-8")
        self.assertEqual(sync.detect("codex")["state"], "copy-stale")
        r = sync.sync()
        self.assertEqual([c["side"] for c in r["changed"]], ["codex"])
        self.assertIn("line four", self.copy.read_text(encoding="utf-8"))

    def test_copy_edit_goes_back_to_the_shared_file(self):
        self.copy.write_text("line one\nline two\nline three\nfrom codex\n", encoding="utf-8")
        r = sync.sync()
        self.assertEqual(r["from"], "codex")
        self.assertIn("from codex", self.src().read_text(encoding="utf-8"))

    def test_both_edited_is_a_conflict(self):
        time.sleep(0.01)
        self.copy.write_text("line one\ncopy side\n", encoding="utf-8")
        self.src().write_text("line one\nshared side\nline three\n", encoding="utf-8")
        r = sync.sync()
        self.assertEqual(r["conflict"], ["codex", "source"])
        self.assertIn("copy side", self.copy.read_text(encoding="utf-8"))
        self.assertIn("shared side", self.src().read_text(encoding="utf-8"))
        sync.sync(use="source")
        self.assertIn("shared side", self.copy.read_text(encoding="utf-8"))

    def test_big_deletion_in_a_copy_is_held(self):
        self.copy.write_text("x\n", encoding="utf-8")
        r = sync.sync()
        self.assertEqual(r["held"]["side"], "codex")
        self.assertIn("line two", self.src().read_text(encoding="utf-8"))


class OnlyBlocks(HomeCase):
    def test_hidden_block_means_a_copy(self):
        self.install("codex", "opencode")
        self.put(".agents/AGENTS.md", "all\n<!-- only: opencode -->\nsecret-oc-line\n<!-- /only -->\n")
        pl = sync.plan(["codex", "opencode"])
        steps = {s["agent"]: s for s in pl["steps"]}
        self.assertTrue(steps["codex"].get("copy"))
        self.assertFalse(steps["opencode"].get("copy"))
        sync.apply(["codex", "opencode"])
        self.assertNotIn("secret-oc-line", (self.h / ".codex/AGENTS.md").read_text(encoding="utf-8"))
        self.assertIn("secret-oc-line", (self.h / ".config/opencode/AGENTS.md").read_text(encoding="utf-8"))

    def test_validate(self):
        for bad in ("<!-- only: claude -->\nx\n", "<!-- only: nobody -->x<!-- /only -->", "<!-- only claude -->x<!-- /only -->"):
            with self.subTest(bad=bad), self.assertRaises(sync.SyncError):
                sync.validate(bad)


class RealHome(unittest.TestCase):
    def test_real_home_untouched(self):
        self.assertEqual(_stamp(), REAL_BEFORE)


if __name__ == "__main__":
    unittest.main()
