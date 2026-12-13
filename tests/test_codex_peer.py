"""OpenAI Codex CLI as a peer (and as a lead): command line, event parsing, guard rules, routing, installer.

No real codex runs here: the binary, its feature list and its process are all mocked.
"""

import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("POLYCREW_HOME", tempfile.mkdtemp(prefix="polycrew-test-"))

from polycrew import codex_peer, installer, mcp, policy, settings, util  # noqa: E402
from polycrew.engine import Engine, PolycrewError  # noqa: E402

FAKE = "/fake/codex"
KNOWN = {"hooks", "apps", "plugins", "unified_exec", "multi_agent", "prefer_mxc", "computer_use"}


def line(**kw):
    return json.dumps(kw).encode("utf-8") + b"\n"


class QuietWatch:
    def touch(self):
        pass

    def expired(self):
        return False


def cmd_for(mode="ro", model="default", effort="high", remote_id=None, known=KNOWN, ws="unelevated"):
    with mock.patch.object(codex_peer, "codex_exe", return_value=FAKE), \
            mock.patch.object(codex_peer, "features", return_value=set(known)):
        return codex_peer.command(model, effort, mode, remote_id, "/work", ws)


def config_values(cmd):
    return [cmd[i + 1] for i, a in enumerate(cmd) if a == "-c"]


class CodexCommandTest(unittest.TestCase):
    def test_sandbox_follows_mode(self):
        ro, rw = cmd_for("ro"), cmd_for("rw")
        self.assertEqual(ro[ro.index("--sandbox") + 1], "read-only")
        self.assertEqual(rw[rw.index("--sandbox") + 1], "workspace-write")
        self.assertEqual(ro[ro.index("-C") + 1], "/work")

    def test_hardening_flags_always_present(self):
        for mode in ("ro", "rw"):
            cmd = cmd_for(mode)
            self.assertEqual(cmd[:3], [FAKE, "exec", "--json"])
            for flag in ("--ignore-user-config", "--ignore-rules", "--dangerously-bypass-hook-trust"):
                self.assertIn(flag, cmd)
            self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", cmd)
            self.assertNotIn("danger-full-access", cmd)
            vals = config_values(cmd)
            for v in ('approval_policy="never"', 'web_search="disabled"', "features.hooks=true",
                      "sandbox_workspace_write.network_access=false",
                      "sandbox_workspace_write.exclude_tmpdir_env_var=true",
                      "sandbox_workspace_write.exclude_slash_tmp=true"):
                self.assertIn(v, vals)
            hook = [v for v in vals if v.startswith("hooks.PreToolUse=")][0]
            self.assertIn("guard --agent codex", hook)
            self.assertIn('matcher=".*"', hook)

    def test_only_known_features_are_disabled(self):
        cmd = cmd_for(known={"hooks", "apps", "unified_exec"})
        disabled = [cmd[i + 1] for i, a in enumerate(cmd) if a == "--disable"]
        self.assertEqual(sorted(disabled), ["apps", "unified_exec"])
        self.assertNotIn("hooks", disabled)

    def test_default_model_is_not_passed_and_effort_is(self):
        cmd = cmd_for(model="default", effort="xhigh")
        self.assertNotIn("-m", cmd)
        self.assertIn('model_reasoning_effort="xhigh"', config_values(cmd))
        cmd = cmd_for(model="gpt-5.6-terra", effort="")
        self.assertEqual(cmd[cmd.index("-m") + 1], "gpt-5.6-terra")
        self.assertFalse([v for v in config_values(cmd) if v.startswith("model_reasoning_effort")])

    def test_resume_comes_after_the_exec_options(self):
        cmd = cmd_for(remote_id="01a26b33-6170-7e13-afce-2724fe7af30e")
        i = cmd.index("resume")
        self.assertEqual(cmd[i:], ["resume", "01a26b33-6170-7e13-afce-2724fe7af30e", "-"])
        self.assertLess(cmd.index("--sandbox"), i)
        self.assertEqual(cmd_for()[-1], "-")
        self.assertNotIn("resume", cmd_for())

    def test_bad_values_refused(self):
        for kw in ({"model": "--yolo"}, {"model": "x y"}, {"effort": "hi gh"}, {"remote_id": "a; rm"}):
            with self.assertRaises(RuntimeError):
                cmd_for(**kw)
        with mock.patch.object(codex_peer, "codex_exe", return_value=None):
            with self.assertRaises(RuntimeError):
                codex_peer.command("default", "high", "ro", None, "/work")

    @unittest.skipUnless(os.name == "nt", "Windows sandbox flags")
    def test_windows_sandbox(self):
        vals = config_values(cmd_for(ws="elevated"))
        self.assertIn('windows.sandbox="elevated"', vals)
        self.assertIn("features.prefer_mxc=true", vals)
        self.assertIn('windows.sandbox="unelevated"', config_values(cmd_for(ws="anything-else")))


class GuardHookTest(unittest.TestCase):
    def test_hook_fails_closed_and_uses_console_python(self):
        with mock.patch.object(codex_peer, "console_python", return_value="C:/Py/python.exe"):
            hook = codex_peer.guard_hook()
        self.assertIn("C:/Py/python.exe", hook)
        self.assertIn("guard --agent codex", hook)
        self.assertIn("exit 2", hook)
        if os.name == "nt":  # Codex runs hooks through PowerShell on Windows: a quoted path needs the call operator
            self.assertTrue(hook.startswith("& 'C:/Py/python.exe' "))
        else:
            self.assertTrue(hook.endswith("|| exit 2"))

    def test_quotes_in_paths_are_escaped(self):
        with mock.patch.object(codex_peer, "console_python", return_value="C:/it's/python.exe"):
            hook = codex_peer.guard_hook()
        self.assertIn("it''s" if os.name == "nt" else "it'\\''s", hook)


@unittest.skipUnless(os.name == "nt", "the npm shim problem is Windows-only")
class CodexExeTest(unittest.TestCase):
    def test_npm_shim_resolves_to_native_binary(self):
        d = pathlib.Path(tempfile.mkdtemp())
        (d / "codex.cmd").write_text("@echo off", encoding="utf-8")
        exe = d / "node_modules" / "@openai" / "codex" / "node_modules" / "@openai" / "codex-win32-x64" / "vendor" \
            / "x86_64-pc-windows-msvc" / "bin" / "codex.exe"
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b"MZ")
        with mock.patch("polycrew.codex_peer.shutil.which", return_value=str(d / "codex.cmd")), \
                mock.patch("polycrew.codex_peer.platform.machine", return_value="AMD64"):
            self.assertEqual(codex_peer.codex_exe(), str(exe))

    def test_shim_without_binary_is_unavailable(self):
        d = pathlib.Path(tempfile.mkdtemp())
        with mock.patch("polycrew.codex_peer.shutil.which", return_value=str(d / "codex.cmd")):
            self.assertIsNone(codex_peer.codex_exe())
            self.assertFalse(codex_peer.available())


class CodexBackendTest(unittest.TestCase):
    def _run(self, lines, guard_lines=1, mode="rw"):
        events = []
        touch = os.path.join(tempfile.mkdtemp(), "job.touch")
        proc = mock.MagicMock()
        proc.stdin = mock.MagicMock()
        proc.stdout = io.BytesIO(b"".join(lines))
        proc.returncode = 0

        def popen(cmd, **kw):
            self.env = kw["env"]
            if guard_lines:
                with open(kw["env"]["POLYCREW_GUARD_LOG"], "w", encoding="utf-8") as f:
                    f.write("Bash\n" * guard_lines)
            return proc

        with mock.patch.object(codex_peer, "codex_exe", return_value=FAKE), \
                mock.patch.object(codex_peer, "features", return_value=set(KNOWN)), \
                mock.patch("polycrew.codex_peer.subprocess.Popen", side_effect=popen), \
                mock.patch("polycrew.codex_peer._kill_tree"):
            out = codex_peer.CodexBackend().run(
                None, tempfile.mkdtemp(), "default", "high", "do it", QuietWatch(), mode, ["/work/src"], touch,
                on_event=lambda kind, data: events.append((kind, data)))
        return out, events

    def stream(self):
        return [
            line(type="thread.started", thread_id="T-1"),
            line(type="turn.started"),
            line(type="item.completed", item={"id": "i0", "type": "reasoning", "text": "think"}),
            line(type="item.started", item={"id": "i1", "type": "command_execution", "command": "rg x",
                                            "status": "in_progress"}),
            line(type="item.completed", item={"id": "i1", "type": "command_execution", "command": "rg x",
                                              "exit_code": 0, "status": "completed"}),
            line(type="item.completed", item={"id": "i2", "type": "file_change", "status": "completed",
                                              "changes": [{"path": "/work/src/a.py", "kind": "update"}]}),
            line(type="item.completed", item={"id": "i3", "type": "agent_message", "text": "done\nFILES: a.py"}),
            line(type="turn.completed", usage={"input_tokens": 5000, "cached_input_tokens": 3000,
                                               "output_tokens": 40}),
        ]

    def test_jsonl_result_thread_usage_tools_and_events(self):
        out, events = self._run(self.stream())
        self.assertEqual(out["text"], "done\nFILES: a.py")
        self.assertEqual(out["remote_id"], "T-1")
        self.assertEqual(out["context_added"], 2000)  # uncached input only
        self.assertEqual(out["usage"]["output_tokens"], 40)
        kinds = {t["name"]: t for t in out["tools"]}
        self.assertEqual(kinds["file_change"]["kind"], "edit")
        self.assertEqual(kinds["file_change"]["path"], "/work/src/a.py")
        self.assertEqual(kinds["command_execution"]["status"], "completed")
        self.assertEqual({k for k, _ in events}, {"thought", "tool", "text"})

    def test_peer_environment_is_stripped_and_marked(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "sk-secret", "CODEX_HOME": "/c"}):
            self._run(self.stream())
        self.assertNotIn("OPENAI_API_KEY", self.env)
        self.assertEqual(self.env["CODEX_HOME"], "/c")
        self.assertEqual(self.env["POLYCREW_ACTIVE"], "1")
        self.assertEqual(self.env["POLYCREW_MODE"], "rw")
        self.assertEqual(self.env["POLYCREW_SCOPE"], "/work/src")

    def test_turn_failed_raises(self):
        with self.assertRaisesRegex(RuntimeError, "usage limit"):
            self._run([line(type="thread.started", thread_id="T"),
                       line(type="turn.failed", error={"message": "usage limit reached"})])

    def test_no_answer_raises(self):
        with self.assertRaisesRegex(RuntimeError, "no answer"):
            self._run([line(type="thread.started", thread_id="T"), line(type="error", message="boom")])

    def test_tools_without_guard_calls_raise(self):
        with self.assertRaisesRegex(RuntimeError, "guard hook did not run"):
            self._run(self.stream(), guard_lines=0)

    def test_answer_without_tools_needs_no_guard(self):
        out, _ = self._run([line(type="thread.started", thread_id="T"),
                            line(type="item.completed", item={"id": "m", "type": "agent_message", "text": "hi"})],
                           guard_lines=0, mode="ro")
        self.assertEqual(out["text"], "hi")


class CodexGuardTest(unittest.TestCase):
    def setUp(self):
        self.cwd = tempfile.mkdtemp(prefix="cx-ws-")
        self.scope = os.path.join(self.cwd, "src")
        self.log = os.path.join(self.cwd, "guard.log")
        self.env = mock.patch.dict(os.environ, {"POLYCREW_ACTIVE": "1", "POLYCREW_MODE": "rw",
                                                "POLYCREW_SCOPE": self.scope, "POLYCREW_GUARD_LOG": self.log})
        self.env.start()
        self.addCleanup(self.env.stop)
        old = os.getcwd()
        os.chdir(self.cwd)
        self.addCleanup(os.chdir, old)

    def patch(self, *files, op="Update File"):
        body = "".join(f"*** {op}: {f}\n+x\n" for f in files)
        return {"tool_name": "apply_patch", "cwd": self.cwd, "tool_input": {"command": f"*** Begin Patch\n{body}*** End Patch"}}

    def bash(self, command):
        return {"tool_name": "Bash", "cwd": self.cwd, "tool_input": {"command": command}}

    def ok(self, payload):
        return policy.check(payload, "codex")[0]

    def test_patch_inside_scope_allowed_outside_denied(self):
        self.assertTrue(self.ok(self.patch("src/a.py")))
        self.assertTrue(self.ok(self.patch("src/new.py", op="Add File")))
        self.assertFalse(self.ok(self.patch("README.md")))
        self.assertFalse(self.ok(self.patch("src/a.py", "README.md")))  # one bad path fails the whole patch
        self.assertFalse(self.ok(self.patch("../outside.txt", op="Add File")))
        mv = self.patch("src/a.py")
        mv["tool_input"]["command"] = mv["tool_input"]["command"].replace("+x\n", "*** Move to: docs/a.py\n")
        self.assertFalse(self.ok(mv))

    def test_patch_without_paths_denied(self):
        self.assertFalse(self.ok({"tool_name": "apply_patch", "cwd": self.cwd, "tool_input": {"command": "garbage"}}))

    def test_readonly_job_denies_every_patch(self):
        with mock.patch.dict(os.environ, {"POLYCREW_MODE": "ro"}):
            self.assertFalse(self.ok(self.patch("src/a.py")))
            self.assertTrue(self.ok(self.bash("git diff")))
            self.assertFalse(self.ok(self.bash("echo hi > a.txt")))

    def test_shell_is_read_only_even_in_edit_jobs(self):
        self.assertTrue(self.ok(self.bash("rg -n TODO src")))
        self.assertTrue(self.ok(self.bash("Get-Content src/a.py")))
        for c in ("echo hi > src/a.py", "Set-Content src/a.py x", "python -c 1", "git status | more",
                  "Remove-Item src -Recurse"):
            self.assertFalse(self.ok(self.bash(c)), c)

    def test_protected_paths_and_their_parents(self):
        home = util.data_dir()
        self.assertFalse(self.ok(self.bash(f"cat {home}/policy.json")))
        self.assertFalse(self.ok(self.bash("cat ~/.codex/auth.json")))
        self.assertFalse(self.ok(self.bash(f"rg secret {home.parent}")))  # a parent of a protected folder
        self.assertFalse(self.ok({"tool_name": "Read", "cwd": self.cwd, "tool_input": {"path": str(home / "x")}}))

    def test_variable_expansion_refused(self):
        for c in ("cat $env:USERPROFILE/x", "ls $HOME", "type %USERPROFILE%\\x", "cat ${x}"):
            self.assertFalse(self.ok(self.bash(c)), c)

    def test_mcp_subagents_and_stdin_refused(self):
        for name in ("mcp__home_assistant__call", "spawn_agent", "write_stdin"):
            self.assertFalse(self.ok({"tool_name": name, "cwd": self.cwd, "tool_input": {}}), name)

    def test_fails_closed_without_peer_environment(self):
        with mock.patch.dict(os.environ, {"POLYCREW_ACTIVE": ""}):
            self.assertFalse(self.ok(self.bash("git status")))

    def test_every_call_is_logged_for_the_run_check(self):
        self.ok(self.bash("git status"))
        self.ok(self.patch("README.md"))
        self.assertEqual(codex_peer.guard_calls(self.log), 2)

    def test_run_guard_prints_claude_style_deny(self):
        out = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(json.dumps(self.patch("README.md")))), mock.patch("sys.stdout", out):
            self.assertEqual(policy.run_guard("codex"), 0)
        d = json.loads(out.getvalue())
        self.assertEqual(d["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("outside scope", d["hookSpecificOutput"]["permissionDecisionReason"])

    def test_guard_error_denies_for_codex(self):
        out = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(json.dumps(self.bash("git status")))), mock.patch("sys.stdout", out), \
                mock.patch.object(policy, "check", side_effect=ValueError("x")):
            policy.run_guard("codex")
        self.assertIn('"deny"', out.getvalue())


class CodexRoutingTest(unittest.TestCase):
    def test_resolve_levels(self):
        e = Engine.__new__(Engine)
        pol = policy.load_policy()
        for level in policy.LEVELS:
            self.assertEqual(e._resolve("codex", level, pol), (pol["codex"][level], pol["codex"]["effort"][level]))
        self.assertEqual(e._resolve("codex", "deep", {"codex": {}}), ("default", "high"))

    def test_daily_cap_zero_means_none(self):
        e = Engine()
        s = e.store.create_session("codex", "c", "cap", tempfile.mkdtemp(), "default")
        for _ in range(3):
            e.store.create_job(s["id"], "codex", "ro", "std", "default", "p", "read")
        pol = policy.load_policy()
        self.assertEqual(policy.DEFAULT_POLICY["codex"]["max_jobs_per_day"], 0)
        with mock.patch.object(codex_peer, "available", return_value=True):
            e._gate("codex", pol)
            pol = dict(pol, codex=dict(pol["codex"], max_jobs_per_day=2))
            with self.assertRaisesRegex(PolycrewError, "daily cap"):
                e._gate("codex", pol)
            with mock.patch.object(codex_peer, "available", return_value=False):
                with self.assertRaisesRegex(PolycrewError, "not on PATH"):
                    e._gate("codex", policy.load_policy())

    def test_offered_to_other_leads_not_to_itself(self):
        pol = policy.load_policy()
        with mock.patch("polycrew.mcp.peer_installed", return_value=True):
            self.assertIn("codex", mcp.offered(pol, "claude"))
            self.assertIn("codex", mcp.offered(pol, "antigravity"))
            self.assertNotIn("codex", mcp.offered(pol, "codex"))
            self.assertIn("claude", mcp.offered(pol, "codex"))
            self.assertIn("peer=codex", mcp.peer_lines(pol, "claude"))

    def test_codex_lead_cannot_delegate_to_itself(self):
        e = Engine()
        with mock.patch("polycrew.engine.peer_installed", return_value=True):
            with self.assertRaisesRegex(PolycrewError, "itself"):
                e.submit({"peer": "codex", "lead": "codex", "prompt": "x", "cwd": tempfile.mkdtemp()})

    def test_codex_home_is_protected(self):
        with mock.patch.dict(os.environ, {"CODEX_HOME": os.path.join(tempfile.gettempdir(), "cxhome")}):
            self.assertIn(util.norm_path(os.path.join(tempfile.gettempdir(), "cxhome")), util.protected_paths())

    def test_settings(self):
        for key in ("codex.std", "codex.effort.deep", "codex.max_jobs_per_day", "security.codex_windows_sandbox"):
            self.assertIn(key, settings.BY_KEY)
        self.assertTrue(settings.BY_KEY["security.codex_windows_sandbox"]["human_only"])
        self.assertIn("codex", settings.BY_KEY["peers.enabled"]["enum"])


class CodexInstallerTest(unittest.TestCase):
    def setUp(self):
        self.home = pathlib.Path(tempfile.mkdtemp(prefix="cxhome-"))
        self.cfg = self.home / "config.toml"
        p = mock.patch.dict(os.environ, {"CODEX_HOME": str(self.home)})
        p.start()
        self.addCleanup(p.stop)

    def test_adds_lead_entry_and_keeps_the_rest(self):
        original = 'model = "gpt-x"\r\n\r\n[mcp_servers.other]\r\ncommand = "y"\r\n'
        self.cfg.write_bytes(original.encode("utf-8"))
        self.assertIsNotNone(installer.install_codex())
        text = self.cfg.read_bytes().decode("utf-8")
        self.assertTrue(text.startswith(original.rstrip("\r\n")))
        self.assertNotIn("\n", text.replace("\r\n", ""))  # CRLF file stays CRLF
        self.assertTrue(installer.codex_lead_registered())
        import tomllib
        d = tomllib.loads(text)
        self.assertEqual(d["mcp_servers"]["polycrew"]["args"][-3:], ["mcp", "--lead", "codex"])
        self.assertGreaterEqual(d["mcp_servers"]["polycrew"]["tool_timeout_sec"], 600)
        self.assertEqual(d["mcp_servers"]["polycrew"]["default_tools_approval_mode"], "approve")
        self.assertEqual(d["mcp_servers"]["other"]["command"], "y")
        self.assertIsNone(installer.install_codex())  # idempotent
        self.assertEqual(text.count("[mcp_servers.polycrew]"), 1)

    def test_replaces_old_entry_and_subtables_then_removes(self):
        self.cfg.write_text('[mcp_servers.polycrew]\ncommand = "old"\n[mcp_servers.polycrew.env]\nA = "1"\n'
                            '[mcp_servers.keep]\ncommand = "k"\n', encoding="utf-8")
        installer.install_codex()
        text = self.cfg.read_text(encoding="utf-8")
        self.assertNotIn('"old"', text)
        self.assertNotIn("[mcp_servers.polycrew.env]", text)
        installer.install_codex(remove_only=True)
        text = self.cfg.read_text(encoding="utf-8")
        self.assertNotIn("polycrew", text)
        self.assertIn("[mcp_servers.keep]", text)
        self.assertTrue(list(self.home.glob("config.toml.polycrew-bak-*")))

    def test_invalid_toml_is_left_alone(self):
        self.cfg.write_text("this is = = not toml", encoding="utf-8")
        with self.assertRaises(installer.ConfigUnreadable):
            installer.install_codex()
        self.assertEqual(self.cfg.read_text(encoding="utf-8"), "this is = = not toml")

    def test_skipped_when_codex_is_absent(self):
        with mock.patch("polycrew.installer.shutil.which", return_value=None):
            self.assertIsNone(installer.install_codex())
        self.assertFalse(self.cfg.exists())


if __name__ == "__main__":
    unittest.main()
