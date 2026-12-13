"""Register polycrew with Claude Code, Antigravity and Codex; remove claude-agy-bridge (v2) entries."""

from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import sys
from typing import Any

from .util import lock_flag

ROOT = pathlib.Path(__file__).resolve().parent.parent
ENTRY = ROOT / "polycrew_entry.py"
CLAUDE_GUARD_MATCHER = "Edit|Write|MultiEdit|NotebookEdit"
AGY_GUARD_MATCHER = ".*"  # every tool: reads are checked too (protected paths) inside polycrew-spawned peers
AGY_HOOK_GROUP = "polycrew-guard"
AGY_BRIEF_GROUP = "polycrew-brief"
V2_MARKERS = ("claude_agy_bridge", "peer_lock_guard")
MARKER = "polycrew_entry.py"
LEGACY_MARKERS = ("relay_entry.py",)  # agent-relay, before the rename to polycrew


class ConfigUnreadable(RuntimeError):
    pass


def _read(path: pathlib.Path) -> dict[str, Any]:
    """A missing file is empty; an existing file that does not parse aborts the install instead of being replaced."""
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8-sig")
    if not text.strip():
        return {}
    try:
        d = json.loads(text)
    except ValueError as exc:
        raise ConfigUnreadable(f"{path} is not valid JSON ({exc}); fix or move it, then run install again. "
                               "Nothing was changed.") from None
    if not isinstance(d, dict):
        raise ConfigUnreadable(f"{path} is not a JSON object; nothing was changed.")
    return d


def _write(path: pathlib.Path, data: dict[str, Any]) -> None:
    import time
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, path.with_name(f"{path.name}.polycrew-bak-{time.strftime('%Y%m%d-%H%M%S')}"))
    tmp = path.with_name(path.name + ".polycrew-tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _py() -> str:
    from .util import console_python
    return console_python()


def _cmd(*args: str) -> str:
    q = lambda s: f'"{s}"' if " " in s else s  # noqa: E731
    return " ".join([q(_py()), q(str(ENTRY)), *args])


def _bash_cmd(*args: str) -> str:
    """Claude Code runs hooks through Git Bash on Windows: unquoted backslashes vanish, so quote and use slashes."""
    q = lambda p: '"' + str(p).replace("\\", "/") + '"'  # noqa: E731
    return " ".join([q(_py()), q(ENTRY), *args])


def _guard_cmd() -> str:
    """Skip Python unless a delegated edit job currently holds a lock."""
    return f'[ ! -e "{str(lock_flag()).replace(chr(92), "/")}" ] || ' + _bash_cmd("guard", "--agent", "claude")


def _mcp_entry(lead: str = "claude") -> dict[str, Any]:
    return {"command": _py(), "args": [str(ENTRY), "mcp", "--lead", lead]}


def _is_v2(entry: Any) -> bool:
    s = json.dumps(entry)
    return any(m in s for m in V2_MARKERS)


def _is_ours(entry: Any) -> bool:
    s = json.dumps(entry)
    return MARKER in s or any(m in s for m in LEGACY_MARKERS)


def claude_paths() -> tuple[pathlib.Path, pathlib.Path]:
    home = pathlib.Path.home()
    return home / ".claude.json", home / ".claude" / "settings.json"


def agy_paths() -> tuple[pathlib.Path, pathlib.Path]:
    home = pathlib.Path.home()
    sync = home / ".gemini" / "config" / "plugins" / "claude-code-sync"
    if (sync / "mcp_config.json").exists() or (sync / "hooks.json").exists():
        return sync / "mcp_config.json", sync / "hooks.json"
    return home / ".gemini" / "antigravity" / "mcp_config.json", home / ".gemini" / "config" / "hooks.json"


def _clean_hook_list(entries: list[Any], add: dict[str, Any] | None) -> list[Any]:
    out = [e for e in entries if not _is_v2(e) and not _is_ours(e)]
    if add:
        out.append(add)
    return out


def install(remove_only: bool = False) -> list[str]:
    done: list[str] = []
    from .util import data_dir
    if not remove_only and data_dir().name == ".agent-relay":  # hooks would point at the old folder
        raise ConfigUnreadable("~/.agent-relay (the old name) is still in use, so it could not move to ~/.polycrew. "
                               "Quit Claude Code, Antigravity and any old relay process, then run install again. "
                               "Nothing was changed.")
    cj, settings_p = claude_paths()
    data = _read(cj)
    servers = data.setdefault("mcpServers", {})
    if servers.pop("peer-bridge", None) is not None:
        done.append("removed Claude MCP peer-bridge (v2)")
    if _is_ours(servers.get("relay")):
        servers.pop("relay")
        done.append("removed Claude MCP relay (old name)")
    if remove_only:
        servers.pop("polycrew", None)
    else:
        servers["polycrew"] = _mcp_entry()
        done.append(f"Claude MCP polycrew -> {cj}")
    _write(cj, data)

    s = _read(settings_p)
    hooks = s.setdefault("hooks", {})
    pre_add = None if remove_only else {"matcher": CLAUDE_GUARD_MATCHER, "hooks": [
        {"type": "command", "command": _guard_cmd(), "timeout": 5}]}
    hooks["PreToolUse"] = _clean_hook_list(hooks.get("PreToolUse") or [], pre_add)
    start_add = None if remove_only else {"hooks": [{"type": "command", "command": _bash_cmd("brief"), "timeout": 10}]}
    hooks["SessionStart"] = _clean_hook_list(hooks.get("SessionStart") or [], start_add)
    for k in [k for k, v in hooks.items() if v == []]:
        hooks.pop(k)
    _write(settings_p, s)
    done.append(f"Claude hooks (PreToolUse guard, SessionStart brief) -> {settings_p}")

    mp, hp = agy_paths()
    md = _read(mp)
    ms = md.setdefault("mcpServers", {})
    if ms.pop("peer-bridge", None) is not None:
        done.append("removed Antigravity MCP peer-bridge (v2)")
    if _is_ours(ms.get("relay")):
        ms.pop("relay")
        done.append("removed Antigravity MCP relay (old name)")
    if remove_only:
        ms.pop("polycrew", None)
    else:
        ms["polycrew"] = _mcp_entry("antigravity")
        done.append(f"Antigravity MCP polycrew -> {mp}")
    _write(mp, md)

    hd = _read(hp)
    entry = None if remove_only else {"matcher": AGY_GUARD_MATCHER, "hooks": [
        {"type": "command", "command": _cmd("guard", "--agent", "agy"), "timeout": 5}]}
    brief = None if remove_only else {"type": "command", "command": _cmd("brief", "--lead", "antigravity"), "timeout": 10}
    if isinstance(hd.get("hooks"), dict):
        hd["hooks"]["PreToolUse"] = _clean_hook_list(hd["hooks"].get("PreToolUse") or [], entry)
        hd["hooks"]["SessionStart"] = _clean_hook_list(hd["hooks"].get("SessionStart") or [],
                                                       {"hooks": [brief]} if brief else None)
        for k in [k for k, v in hd["hooks"].items() if v == []]:
            hd["hooks"].pop(k)
    else:
        for g in [g for g, v in hd.items() if _is_v2(v) or _is_ours(v)]:
            hd.pop(g)
        if entry:
            hd[AGY_HOOK_GROUP] = {"PreToolUse": [entry]}
        if brief:
            hd[AGY_BRIEF_GROUP] = {"SessionStart": [brief]}
    _write(hp, hd)
    done.append(f"Antigravity hooks (guard, SessionStart brief) -> {hp}")
    cx = install_codex(remove_only)
    if cx:
        done.append(cx)
    return done


def codex_config_path() -> pathlib.Path:
    home = os.environ.get("CODEX_HOME")
    return (pathlib.Path(home) if home else pathlib.Path.home() / ".codex") / "config.toml"


# [mcp_servers.polycrew] and any of its sub-tables ([mcp_servers.polycrew.env]); quoted key spellings too
CODEX_OUR_TABLE = re.compile(r"""^\s*\[\s*mcp_servers\s*\.\s*(?:polycrew|"polycrew"|'polycrew')\s*(?:\.[^\]]*)?\]\s*(?:#.*)?$""")
CODEX_ANY_TABLE = re.compile(r"^\s*\[")


def _codex_strip(text: str) -> str:
    out, skipping = [], False
    for ln in text.splitlines(keepends=True):
        if CODEX_ANY_TABLE.match(ln):
            skipping = bool(CODEX_OUR_TABLE.match(ln))
        if not skipping:
            out.append(ln)
    return "".join(out)


def codex_block() -> str:
    q = json.dumps  # a JSON string is a valid TOML basic string
    return ("[mcp_servers.polycrew]\n"
            f"command = {q(_py())}\n"
            f"args = [{q(str(ENTRY))}, \"mcp\", \"--lead\", \"codex\"]\n"
            "env_vars = [\"POLYCREW_HOME\", \"POLYCREW_PORT\", \"POLYCREW_PROJECTS_ROOT\"]\n"
            "startup_timeout_sec = 30\n"
            # exec mode refuses MCP calls that need approval; polycrew's tools carry their own guards
            "default_tools_approval_mode = \"approve\"\n"
            "tool_timeout_sec = 900  # crew_ask/crew_wait block up to their `wait` (default 300 s)\n")


def install_codex(remove_only: bool = False) -> str | None:
    """Codex as lead: add (or remove) one [mcp_servers.polycrew] table in Codex's config.toml. Everything else in
    the file is kept byte for byte; the result must parse as TOML or nothing is written."""
    import tomllib
    path = codex_config_path()
    if not path.exists() and not shutil.which("codex"):
        return None
    text = path.read_bytes().decode("utf-8-sig") if path.exists() else ""  # no newline translation
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigUnreadable(f"{path} is not valid TOML ({exc}); fix it, then run install again. Nothing was changed.") from None
    new = _codex_strip(text)
    if not remove_only:
        nl = "\r\n" if "\r\n" in text else "\n"
        new = new.rstrip("\r\n") + (nl * 2 if new.strip() else "") + codex_block().replace("\n", nl)
    try:
        tomllib.loads(new)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigUnreadable(f"could not edit {path} safely ({exc}); nothing was changed.") from None
    if new == text:
        return None
    import time
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, path.with_name(f"{path.name}.polycrew-bak-{time.strftime('%Y%m%d-%H%M%S')}"))
    tmp = path.with_name(path.name + ".polycrew-tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(new)
    os.replace(tmp, path)
    return f"{'removed' if remove_only else 'Codex MCP polycrew (lead) ->'} {path}"


def codex_lead_registered() -> bool:
    import tomllib
    try:
        d = tomllib.loads(codex_config_path().read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return False
    e = (d.get("mcp_servers") or {}).get("polycrew") or {}
    return "codex" in (e.get("args") or []) and MARKER in json.dumps(e)


def git_bash() -> pathlib.Path | None:
    """The shell Claude Code runs hooks with: Git Bash on Windows, the system shell elsewhere."""
    if os.name != "nt":
        found = shutil.which("bash") or shutil.which("sh")
        return pathlib.Path(found) if found else None
    git = shutil.which("git")
    for d in (pathlib.Path(git).resolve().parents if git else []):
        if (d / "bin" / "bash.exe").exists() and (d / "usr").exists():
            return d / "bin" / "bash.exe"
    return None


def _run_hook(label: str, cmd: str) -> str:
    import subprocess
    bash = git_bash()
    if not bash:
        return f"[WARN] Claude {label} hook not run (Git Bash not found)"
    r = subprocess.run([str(bash), "-c", cmd.split("] || ")[-1]], input="{}", capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=30)
    return f"[{'OK' if r.returncode == 0 else 'FAIL'}] Claude {label} hook runs (exit {r.returncode}) {r.stderr.strip()[:160]}"


def doctor() -> list[str]:
    import shutil as sh
    lines = []
    from .policy import PEER_BIN
    for exe in ("agy", "opencode", "claude", "codex"):  # each is optional: a missing one only switches its peers off
        if sh.which(exe):
            lines.append(f"[OK] {exe} on PATH")
        else:
            off = ", ".join(p for p, b in PEER_BIN.items() if b == exe)
            lines.append(f"[--] {exe} not installed (optional; peer {off} not offered)")
    lines.append(f"[{'OK' if sh.which('git') else 'MISSING'}] git on PATH")
    if sh.which("claude"):  # an agent that is not installed has nothing to check
        cj, sp = claude_paths()
        lines.append(f"[{'OK' if 'polycrew' in (_read(cj).get('mcpServers') or {}) else 'MISSING'}] Claude MCP polycrew")
        pre = ((_read(sp).get("hooks") or {}).get("PreToolUse") or [])
        lines.append(f"[{'OK' if any(_is_ours(e) for e in pre) else 'MISSING'}] Claude guard hook")
        for label, entries in (("guard", pre), ("brief", (_read(sp).get("hooks") or {}).get("SessionStart") or [])):
            for cmd in [x["command"] for e in entries if _is_ours(e) for x in e.get("hooks", [])]:
                lines.append(_run_hook(label, cmd))  # being registered is not enough: run it the way Claude Code does
        lines.append(f"[{'WARN' if any(_is_v2(e) for e in pre) else 'OK'}] no v2 hook left in Claude settings")
    py = sys.version_info
    lines.append(f"[{'OK' if py >= (3, 11) else 'FAIL'}] Python {py.major}.{py.minor} ({sys.platform}, {__import__('platform').machine()})")
    if sh.which("agy"):
        mp, hp = agy_paths()
        gem = pathlib.Path.home() / ".gemini"
        if not gem.exists():
            lines.append(f"[WARN] {gem} not found: Antigravity has not run on this machine yet, or keeps its config elsewhere")
        lines.append(f"[{'OK' if _is_ours(_read(hp)) else 'MISSING'}] Antigravity guard hook ({hp})")
        agy_mcp = (_read(mp).get("mcpServers") or {}).get("polycrew") or {}
        lines.append(f"[{'OK' if 'antigravity' in (agy_mcp.get('args') or []) else 'MISSING'}] Antigravity MCP polycrew as lead ({mp})")
        lines.append(f"[{'OK' if '--lead antigravity' in json.dumps(_read(hp)) else 'MISSING'}] Antigravity SessionStart brief hook")
        lines.append(f"[{'WARN' if _is_v2(_read(hp)) else 'OK'}] no v2 hook left in Antigravity hooks")
    if sh.which("codex"):
        from . import codex_peer
        exe = codex_peer.codex_exe()
        lines.append(f"[{'OK' if exe else 'FAIL'}] codex binary {exe or 'not found behind the codex shim (reinstall Codex)'}")
        if exe:
            known = codex_peer.features(exe)
            lines.append(f"[{'OK' if 'hooks' in known else 'FAIL'}] codex supports hooks (the codex peer's guard needs them)")
        lines.append(f"[{'OK' if codex_lead_registered() else 'MISSING'}] Codex MCP polycrew as lead ({codex_config_path()})")
    for oc in (pathlib.Path.home() / ".config" / "opencode" / n for n in ("opencode.json", "opencode.jsonc")):
        try:
            if ".agent-relay" in oc.read_text(encoding="utf-8-sig"):
                lines.append(f"[WARN] {oc} still points at ~/.agent-relay (renamed to ~/.polycrew): update that path")
        except OSError:
            pass
    return lines
