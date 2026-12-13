"""OpenAI Codex CLI as a peer: one `codex exec --json` process per turn, resumed by thread id.

Same shape as claude_peer. The peer:
- runs the official, unmodified `codex` binary on the user's own sign-in; polycrew never reads its credentials;
- loads none of the user's Codex config (`--ignore-user-config`, `--ignore-rules`): no personal MCP servers,
  plugins, notify scripts or command rules;
- has ChatGPT apps/connectors, plugins, browser and computer use, image generation, sub-agents, unified exec
  and web search switched off;
- runs in Codex's own OS sandbox: `read-only` for read jobs, `workspace-write` (the working folder only, temp
  folders excluded, no network) for edit jobs; approvals are `never`, so nothing escalates;
- gets polycrew's guard as a PreToolUse hook that fails closed: protected paths, read-only shell commands,
  and apply_patch edits only inside `scope`;
- inherits only the stripped peer environment (no API keys or tokens from the user's shell).

Limits, stated plainly: Codex documents its hooks as "a useful guardrail, not a complete enforcement boundary".
The sandbox is the hard boundary for writes; it does not stop reads outside the folder (the guard's command
check does, by text). After each run polycrew checks that the guard actually ran for the tools Codex used.
"""

from __future__ import annotations

import glob
import json
import os
import platform
import re
import shutil
import subprocess
import threading
from typing import Any, Callable

from .claude_peer import _kill_tree
from .util import ENTRY, console_python, data_dir, peer_env

KEEP_ENV = ("CODEX_HOME",)
MAX_LINE = 8 * 1024 * 1024
# Features a delegated peer must not have. Only names this Codex version knows are disabled (an unknown name
# is a hard error), so a renamed or removed feature never breaks the peer.
DISABLE = ("apps", "plugins", "computer_use", "browser_use", "browser_use_external", "in_app_browser",
           "image_generation", "multi_agent", "multi_agent_v2", "unified_exec", "memories", "js_repl",
           "standalone_web_search", "goals")
WINDOWS_SANDBOXES = ("unelevated", "elevated", "mxc")
_features: dict[str, set[str]] = {}
_flock = threading.Lock()


def codex_exe() -> str | None:
    """The native codex binary. On Windows the npm shim (codex.cmd) goes through cmd.exe, which mangles
    `&`, quotes and `%` inside arguments, so the shim is skipped for the binary it would start."""
    found = shutil.which("codex")
    if not found or os.name != "nt" or found.lower().endswith(".exe"):
        return found
    base = os.path.dirname(found)
    arch = "aarch64" if platform.machine().lower() in ("arm64", "aarch64") else "x86_64"
    pkg = "arm64" if arch == "aarch64" else "x64"
    triple = f"{arch}-pc-windows-msvc"
    roots = [os.path.join(base, "node_modules", "@openai", "codex", "node_modules", "@openai", f"codex-win32-{pkg}"),
             os.path.join(base, "node_modules", "@openai", f"codex-win32-{pkg}"),
             os.path.join(base, "node_modules", "@openai", "codex")]
    for r in roots:
        exe = os.path.join(r, "vendor", triple, "bin", "codex.exe")
        if os.path.isfile(exe):
            return exe
    for exe in glob.glob(os.path.join(base, "node_modules", "@openai", "**", "codex.exe"), recursive=True):
        if os.sep + "bin" + os.sep in exe:
            return exe
    return None


def available() -> bool:
    return codex_exe() is not None


def features(exe: str) -> set[str]:
    """Feature names this codex build knows (`codex features list`, no model call). Cached per binary."""
    with _flock:
        if exe in _features:
            return _features[exe]
    names: set[str] = set()
    try:
        kw: dict[str, Any] = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        r = subprocess.run([exe, "features", "list"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=30, stdin=subprocess.DEVNULL, env=peer_env(), **kw)
        for ln in r.stdout.splitlines():
            parts = ln.split()
            if len(parts) >= 3 and re.fullmatch(r"[a-z0-9_]+", parts[0]) and "removed" not in parts:
                names.add(parts[0])
    except (OSError, subprocess.SubprocessError):
        pass
    with _flock:
        _features[exe] = names
    return names


def guard_hook() -> str:
    """Hook command line. Codex runs hooks through PowerShell on Windows and sh elsewhere. A guard that cannot
    start or crashes exits non-zero, which is turned into exit 2: Codex then blocks the tool (fails closed)."""
    py, entry = console_python(), str(ENTRY)
    if os.name == "nt":
        q = lambda s: "'" + str(s).replace("'", "''") + "'"  # noqa: E731 - PowerShell literal string
        return f"& {q(py)} {q(entry)} guard --agent codex; if (-not $?) {{ exit 2 }}"
    q = lambda s: "'" + str(s).replace("'", "'\\''") + "'"  # noqa: E731 - POSIX sh literal string
    return f"{q(py)} {q(entry)} guard --agent codex || exit 2"


def _toml(s: str) -> str:
    return json.dumps(s)  # a JSON string is a valid TOML basic string


def command(model: str, effort: str, mode: str, remote_id: str | None, cwd: str,
            windows_sandbox: str = "unelevated", exe: str | None = None) -> list[str]:
    if model and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/@\[\]#-]*", model):
        raise RuntimeError(f"refusing model {model!r}: not a model id")
    if effort and not effort.isalpha():
        raise RuntimeError(f"refusing effort {effort!r}")
    if remote_id and not re.fullmatch(r"[A-Za-z0-9-]+", remote_id):
        raise RuntimeError(f"refusing thread id {remote_id!r}")
    exe = exe or codex_exe()
    if not exe:
        raise RuntimeError("codex CLI not found on PATH")
    known = features(exe)
    hooks = ("hooks.PreToolUse=[{matcher=\".*\", hooks=[{type=\"command\", command=" + _toml(guard_hook())
             + ", timeout=30}]}]")
    cmd = [exe, "exec", "--json", "--ignore-user-config", "--ignore-rules", "--dangerously-bypass-hook-trust",
           "--skip-git-repo-check", "--sandbox", "workspace-write" if mode == "rw" else "read-only", "-C", cwd,
           "-c", 'approval_policy="never"', "-c", 'web_search="disabled"', "-c", hooks,
           "-c", "features.hooks=true",
           "-c", "sandbox_workspace_write.network_access=false",
           "-c", "sandbox_workspace_write.exclude_tmpdir_env_var=true",
           "-c", "sandbox_workspace_write.exclude_slash_tmp=true"]
    if os.name == "nt":
        if windows_sandbox not in WINDOWS_SANDBOXES:
            windows_sandbox = "unelevated"
        cmd += ["-c", f"windows.sandbox={_toml(windows_sandbox)}"]
        if "prefer_mxc" in known:
            cmd += ["-c", "features.prefer_mxc=true"]
    for f in DISABLE:
        if f in known:
            cmd += ["--disable", f]
    if model and model != "default":
        cmd += ["-m", model]
    if effort:
        cmd += ["-c", f"model_reasoning_effort={_toml(effort)}"]
    cmd += ["resume", remote_id, "-"] if remote_id else ["-"]
    return cmd


def _tool_event(item: dict[str, Any], status: str) -> dict[str, Any]:
    t = item.get("type")
    paths: list[str] = []
    cmd = ""
    if t == "file_change":
        paths = [str(c.get("path")) for c in item.get("changes") or [] if isinstance(c, dict) and c.get("path")]
        kind, title = "edit", "apply_patch"
    elif t == "command_execution":
        cmd = str(item.get("command") or "")
        kind, title = "execute", "shell"
    elif t == "mcp_tool_call":
        kind, title = "other", f"mcp {item.get('server') or ''}/{item.get('tool') or ''}"
    elif t == "web_search":
        kind, title = "search", f"web_search {item.get('query') or ''}"
    else:
        kind, title = "other", str(t)
    return {"tool_id": str(item.get("id") or ""), "title": title, "tool_kind": kind, "name": str(t),
            "status": status, "paths": paths, "command": cmd}


TOOL_ITEMS = ("file_change", "command_execution", "mcp_tool_call", "web_search")


class CodexBackend:
    def __init__(self) -> None:
        self._live: set[subprocess.Popen] = set()
        self._lock = threading.Lock()

    def close(self) -> None:
        with self._lock:
            live = list(self._live)
        for p in live:
            _kill_tree(p)

    def run(self, remote_id: str | None, cwd: str, model: str, effort: str, text: str, watch: Any, mode: str,
            abs_scope: list[str], touch: str, windows_sandbox: str = "unelevated",
            on_event: Callable[[str, dict[str, Any]], None] | None = None) -> dict[str, Any]:
        emit = on_event or (lambda k, d: None)
        guard_log = touch + ".guard"
        try:
            os.unlink(guard_log)
        except OSError:
            pass
        env = peer_env()
        env.update({k: os.environ[k] for k in KEEP_ENV if os.environ.get(k)})
        env.update({"POLYCREW_ACTIVE": "1", "PEER_BRIDGE_DEPTH": "1", "POLYCREW_MODE": mode,
                    "POLYCREW_GUARD_LOG": guard_log})
        if mode == "rw":
            env.update({"POLYCREW_SCOPE": os.pathsep.join(abs_scope or [cwd]), "POLYCREW_TOUCH_LOG": touch})

        state: dict[str, Any] = {"thread": remote_id, "usage": {}, "texts": [], "failed": "", "errors": [],
                                 "added": 0}
        tools: dict[str, dict[str, Any]] = {}
        proc: subprocess.Popen | None = None
        log = open(data_dir() / "codex-peer.log", "ab")
        try:
            kw: dict[str, Any] = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
            proc = subprocess.Popen(command(model, effort, mode, remote_id, cwd, windows_sandbox),
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, cwd=cwd, env=env, **kw)
            with self._lock:
                self._live.add(proc)
            p = proc

            def feed() -> None:
                try:
                    p.stdin.write(text.encode("utf-8"))  # type: ignore[union-attr]
                    p.stdin.close()  # type: ignore[union-attr]
                except OSError:
                    pass

            def reader() -> None:
                for raw in iter(lambda: p.stdout.readline(MAX_LINE), b""):  # type: ignore[union-attr]
                    watch.touch()
                    if not raw.endswith(b"\n") and len(raw) >= MAX_LINE:
                        continue
                    try:
                        d = json.loads(raw)
                    except ValueError:
                        continue
                    if isinstance(d, dict):
                        self._handle(d, state, tools, emit)

            threading.Thread(target=feed, daemon=True).start()
            th = threading.Thread(target=reader, daemon=True)
            th.start()
            while th.is_alive():
                th.join(1.0)
                why = watch.expired()
                if why:
                    _kill_tree(proc)
                    th.join(5)
                    raise TimeoutError(why)
            proc.wait(30)
        finally:
            if proc is not None:
                _kill_tree(proc)
                with self._lock:
                    self._live.discard(proc)
            log.close()

        if state["failed"]:
            raise RuntimeError(f"codex: {state['failed'][:500]}")
        if not state["texts"]:
            err = "; ".join(state["errors"][-3:]) or f"exit code {proc.returncode if proc else '?'}"
            raise RuntimeError(f"codex returned no answer ({err[:500]}; see codex-peer.log)")
        used = [t for t in tools.values() if t["status"] != "pending"]
        if used and guard_calls(guard_log) == 0:
            # Codex used tools but the guard never ran (hooks disabled by a managed policy, a changed hook format...)
            raise RuntimeError("polycrew guard hook did not run inside codex, so scope and protected paths were not "
                               "enforced for this run. Check `git status`; codex peer results are not trusted until "
                               "`polycrew doctor` passes.")
        return {"text": state["texts"][-1].strip(), "remote_id": state["thread"], "usage": state["usage"],
                "tools": list(tools.values()), "context_used": 0, "context_added": state["added"],
                "cost_usd": None}

    @staticmethod
    def _handle(d: dict[str, Any], state: dict[str, Any], tools: dict[str, dict[str, Any]],
                emit: Callable[[str, dict[str, Any]], None]) -> None:
        t = d.get("type")
        if t == "thread.started" and d.get("thread_id"):
            state["thread"] = str(d["thread_id"])
        elif t == "turn.completed":
            u = d.get("usage") if isinstance(d.get("usage"), dict) else {}
            state["usage"] = u
            # input_tokens adds up every model request in the turn; the uncached part is what the turn newly read
            state["added"] = max(0, int(u.get("input_tokens") or 0) - int(u.get("cached_input_tokens") or 0))
        elif t == "turn.failed":
            e = d.get("error") if isinstance(d.get("error"), dict) else {}
            state["failed"] = str(e.get("message") or d.get("error") or "turn failed")
        elif t == "error":
            state["errors"].append(str(d.get("message") or ""))
        elif t in ("item.started", "item.updated", "item.completed"):
            item = d.get("item") if isinstance(d.get("item"), dict) else {}
            it = item.get("type")
            if it == "agent_message" and t == "item.completed" and item.get("text"):
                state["texts"].append(str(item["text"]))
                emit("text", {"text": str(item["text"])})
            elif it == "reasoning" and t == "item.completed" and item.get("text"):
                emit("thought", {"text": str(item["text"])})
            elif it in TOOL_ITEMS:
                done = t == "item.completed"
                st = str(item.get("status") or "")
                status = ("completed" if st == "completed" else "failed") if done else "pending"
                ev = _tool_event(item, status)
                tools[ev["tool_id"]] = {"name": ev["name"], "title": ev["title"], "kind": ev["tool_kind"],
                                        "status": status, "path": (ev["paths"] or [""])[0], "paths": ev["paths"],
                                        "command": ev["command"]}
                emit("tool", ev)
            elif it == "error" and item.get("message"):
                state["errors"].append(str(item["message"]))


def guard_calls(path: str) -> int:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return sum(1 for _ in f)
    except OSError:
        return 0
