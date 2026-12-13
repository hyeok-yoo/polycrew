"""Shared instructions: one AGENTS.md that every agent reads, each through its own thin connection.

The shared file defaults to ~/.agents/AGENTS.md (setting `sharing.source`). Each agent is connected in
the way it already reads instructions, and nothing else in its own files is touched:

- Claude Code: one `@~/.agents/AGENTS.md` line in ~/.claude/CLAUDE.md. The rest of CLAUDE.md stays as
  the place for Claude-only text.
- Antigravity: a rules file in a plugin folder (~/.gemini/config/plugins/polycrew-rules/rules/AGENTS.md)
  that links to the shared file. ~/.gemini/GEMINI.md stays as the place for Antigravity-only text.
- Codex: ~/.codex/AGENTS.md (or $CODEX_HOME) links to the shared file.
- OpenCode: ~/.config/opencode/AGENTS.md links to the shared file (off by default: free models may keep
  what they are sent).

A link is a symbolic link. Where Windows refuses one (no Developer Mode), a copy is written instead and
kept current: a change in the shared file is carried to the copy, and an edit made in the copy is
carried back to the shared file, unless both changed (a conflict: nothing is overwritten until one side
is chosen with use=<side>).

An existing connection is recognised and left as it is: a CLAUDE.md that already imports the shared
file, or any Antigravity plugin rules file that already links to it.

Text for some agents only can stay in the shared file as marked blocks:

    <!-- only: codex, opencode -->
    ...
    <!-- /only -->

Agents that get a copy see the block only if they are named; a block hidden from an agent makes that
agent get a copy instead of a link. Claude's import line and existing links read the whole file, so text
for Claude or Antigravity alone belongs in CLAUDE.md or GEMINI.md.

Safety rules, because these are the user's own instructions:
- nothing is connected until the user approves a plan (setup screen or `polycrew sync apply`); `plan()`
  shows every step first and changes nothing;
- every file polycrew changes or replaces is copied to ~/.polycrew/shared/backups/ first;
- a file with its own instructions is never replaced unless the user picks replace for it;
- an edit that deletes most of the text is not carried over without confirmation (use=<side>).

Before 0.3 polycrew kept its own source in ~/.polycrew/shared/instructions.md and rendered whole files.
While that old setup is present, sync() writes nothing; the plan retires it (backed up, never deleted).
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import secrets
import shutil
import subprocess
import time
from typing import Any

from .policy import load_policy
from .util import data_dir, read_json, write_json

AGENTS = ("claude", "antigravity", "codex", "opencode")
LABEL = {"claude": "Claude Code", "antigravity": "Antigravity", "codex": "Codex", "opencode": "OpenCode"}
DEFAULT_SOURCE = "~/.agents/AGENTS.md"
AGY_PLUGIN = "polycrew-rules"
OLD_HEADER_RE = re.compile(r"\A(?:---\ntrigger:[^\n]*\n---\n\n?)?<!--\s*(?:polycrew|agent-relay):.*?-->\n*", re.S)
OPEN_RE = re.compile(r"<!--\s*only:\s*([^>]*?)\s*-->", re.I)
CLOSE_RE = re.compile(r"<!--\s*/only\s*-->", re.I)
BLOCK_RE = re.compile(r"<!--\s*only:\s*([^>]*?)\s*-->\n?(.*?)<!--\s*/only\s*-->\n?", re.S | re.I)
HIDDEN_RE = re.compile(r"<!-- polycrew:hidden (\d+)[^>\n]*-->\n?")
IMPORT_RE = re.compile(r"^[ \t]*@(\S+)[ \t]*$", re.M)
BIG_DELETE = 0.5  # an edit leaving less than this share of the text needs use=<side>
KEEP_BACKUPS = 60


class SyncError(RuntimeError):
    pass


# ---------- paths and settings

def home() -> pathlib.Path:
    return pathlib.Path.home()


def _tilde(p: pathlib.Path | str) -> str:
    s, h = str(p), str(home())
    return "~" + s[len(h):].replace("\\", "/") if s.lower().startswith(h.lower()) else s


def shared_dir() -> pathlib.Path:
    d = data_dir() / "shared"
    d.mkdir(parents=True, exist_ok=True)
    return d


def source_path() -> pathlib.Path:
    raw = str((load_policy().get("sharing") or {}).get("source") or "").strip() or DEFAULT_SOURCE
    return pathlib.Path(os.path.expanduser(raw))


def legacy_source_path() -> pathlib.Path:
    return data_dir() / "shared" / "instructions.md"


def codex_home() -> pathlib.Path:
    raw = os.environ.get("CODEX_HOME", "").strip()
    return pathlib.Path(raw).expanduser() if raw else home() / ".codex"


def agy_plugins() -> pathlib.Path:
    return home() / ".gemini" / "config" / "plugins"


def target_path(agent: str) -> pathlib.Path:
    """Where polycrew connects `agent` when nothing connects it yet."""
    override = ((load_policy().get("sharing") or {}).get("paths") or {}).get(agent)
    if override:
        return pathlib.Path(os.path.expanduser(override))
    if agent == "claude":
        return home() / ".claude" / "CLAUDE.md"
    if agent == "antigravity":
        return agy_plugins() / AGY_PLUGIN / "rules" / "AGENTS.md"
    if agent == "codex":
        return codex_home() / "AGENTS.md"
    if agent == "opencode":
        return home() / ".config" / "opencode" / "AGENTS.md"
    raise SyncError(f"unknown agent {agent!r}")


def config() -> dict[str, Any]:
    s = load_policy().get("sharing") or {}
    targets = [a for a in (s.get("instruction_targets") or []) if a in AGENTS]
    return {"enabled": bool(s.get("instructions")), "targets": targets}


# ---------- small helpers

def _read(p: pathlib.Path) -> str | None:
    try:
        return p.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, UnicodeDecodeError):
        return None


def _sha(text: str | None) -> str | None:
    return None if text is None else hashlib.sha256(text.encode("utf-8")).hexdigest()


def _same(a: pathlib.Path, b: pathlib.Path) -> bool:
    try:
        return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))
    except (OSError, ValueError):
        return False


def _links_to(p: pathlib.Path, src: pathlib.Path) -> bool:
    return p.is_symlink() and _same(p, src)


def _backup(name: str, p: pathlib.Path, sub: str = "") -> str | None:
    """Copy what is at `p` (a link is recorded as its target, not followed) before polycrew changes it."""
    if not (p.exists() or p.is_symlink()):
        return None
    d = shared_dir() / "backups" / sub if sub else shared_dir() / "backups"
    d.mkdir(parents=True, exist_ok=True)
    stamp = f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}"
    if p.is_symlink():
        bak = d / f"{stamp}-{name}.link.txt"
        bak.write_text(os.readlink(p), encoding="utf-8")
    else:
        bak = d / f"{stamp}-{name}{p.suffix or '.md'}"
        bak.write_bytes(p.read_bytes())
    if not sub:
        for old in sorted(x for x in d.iterdir() if x.is_file())[:-KEEP_BACKUPS]:
            try:
                old.unlink()
            except OSError:
                pass
    return str(bak)


def _write(p: pathlib.Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f"{p.name}.polycrew-{os.getpid()}-{secrets.token_hex(3)}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8", newline="\n")
        if p.is_symlink():
            p.unlink()
        os.replace(tmp, p)
    finally:
        if tmp.exists():
            tmp.unlink()


def _agents_of(spec: str) -> set[str]:
    who = {a.strip().lower() for a in spec.split(",") if a.strip()}
    bad = who - set(AGENTS)
    if bad or not who:
        raise SyncError(f"`only:` block names unknown agent(s) {sorted(bad) or spec!r}; use {', '.join(AGENTS)}")
    return who


def validate(source: str) -> None:
    """Refuse unclosed, nested or stray `only:` markers instead of guessing their extent."""
    depth = 0
    for m in re.finditer(r"<!--\s*(/?)only\b[^>]*-->", source, re.I):
        line = source.count("\n", 0, m.start()) + 1
        if m.group(1):
            if not CLOSE_RE.fullmatch(m.group(0)):
                raise SyncError(f"line {line}: write the closing marker exactly as <!-- /only -->")
            depth -= 1
        else:
            opener = OPEN_RE.fullmatch(m.group(0))
            if not opener:  # a near miss would not be hidden by render(): refuse instead of leaking the block
                raise SyncError(f"line {line}: write the marker exactly as <!-- only: codex, opencode -->")
            _agents_of(opener.group(1))
            depth += 1
        if depth not in (0, 1):
            raise SyncError(f"line {line}: `only:` blocks must not nest and every <!-- /only --> needs an opener")
    if depth:
        raise SyncError("an `<!-- only: ... -->` block is never closed with <!-- /only -->")


def blocks(source: str) -> list[tuple[set[str], str]]:
    return [(_agents_of(m.group(1)), m.group(0)) for m in BLOCK_RE.finditer(source)]


def hides(source: str, agent: str) -> bool:
    try:
        return any(agent not in who for who, _ in blocks(source))
    except SyncError:
        return False


def render(source: str, agent: str) -> str:
    """What `agent` gets in a copy: the shared text with blocks for other agents replaced by one placeholder line."""
    validate(source)
    n = -1

    def one(m: re.Match[str]) -> str:
        nonlocal n
        n += 1
        who = _agents_of(m.group(1))
        if agent in who:
            return m.group(0)
        return f"<!-- polycrew:hidden {n} ({', '.join(sorted(who))} only, kept in the shared file) -->\n"

    return BLOCK_RE.sub(one, source)


def unrender(text: str, base: str, agent: str) -> str:
    """Fold an edited copy back into shared form, against the shared text it was written from (`base`)."""
    hidden = {i: b for i, (who, b) in enumerate(blocks(base)) if agent not in who}
    used: set[int] = set()

    def put(m: re.Match[str]) -> str:
        i = int(m.group(1))
        if i not in hidden or i in used:
            return ""
        used.add(i)
        return hidden[i]

    body = HIDDEN_RE.sub(put, text)
    lost = [b for i, b in hidden.items() if i not in used]  # a deleted placeholder must not delete a block
    if lost:
        body = body.rstrip("\n") + "\n\n" + "".join(lost)
    return body


def strip_old_header(text: str) -> str:
    return OLD_HEADER_RE.sub("", text, count=1)


# ---------- state and lock

def _state_path() -> pathlib.Path:
    return shared_dir() / "links.json"


def _state() -> dict[str, Any]:
    st = read_json(_state_path(), {}) or {}
    st.setdefault("targets", {})
    return st


def _save_state(st: dict[str, Any]) -> None:
    write_json(_state_path(), st)


def _base_path(sha: str) -> pathlib.Path:
    d = shared_dir() / "bases"
    d.mkdir(exist_ok=True)
    return d / f"{sha[:32]}.md"


def _prune_bases(st: dict[str, Any]) -> None:
    keep = {f"{r['source_sha'][:32]}.md" for r in st["targets"].values() if r.get("source_sha")}
    for p in (shared_dir() / "bases").glob("*.md"):
        if p.name not in keep:
            try:
                p.unlink()
            except OSError:
                pass


def old_agy_files() -> list[pathlib.Path]:
    """Antigravity rule files polycrew rendered before 0.3 (they start with its header comment)."""
    root = agy_plugins()
    out = []
    for p in (root / "claude-code-sync" / "rules" / "claude.md", root / "agent-relay" / "rules" / "instructions.md",
              root / "polycrew" / "rules" / "instructions.md"):
        if not p.is_symlink() and OLD_HEADER_RE.match(_read(p) or ""):
            out.append(p)
    return out


def legacy_present() -> bool:
    """The pre-0.3 setup: polycrew's own source plus rendered files."""
    old = data_dir() / "shared"
    return (old / "instructions.md").exists() or bool((read_json(old / "state.json", {}) or {}).get("targets"))


class _Lock:
    """Cross-process lock: the daemon loop and SessionStart hooks may sync at the same moment."""

    def __init__(self, stale_s: float = 60.0, wait_s: float = 5.0):
        self.p = shared_dir() / ".lock"
        self.stale_s, self.wait_s = stale_s, wait_s
        self.me = f"{os.getpid()}-{secrets.token_hex(4)}"

    def __enter__(self) -> "_Lock":
        end = time.time() + self.wait_s
        while True:
            try:
                fd = os.open(self.p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, self.me.encode())
                os.close(fd)
                return self
            except FileExistsError:
                try:
                    if time.time() - self.p.stat().st_mtime > self.stale_s:
                        self.p.unlink()
                        continue
                except FileNotFoundError:
                    continue
                if time.time() > end:
                    raise SyncError("another sync is running") from None
                time.sleep(0.1)

    def __exit__(self, *exc: object) -> None:
        try:
            if self.p.read_text() == self.me:
                self.p.unlink()
        except (FileNotFoundError, OSError):
            pass


# ---------- Claude Code and AGENTS.md

# Claude Code 2.1.277+ reads a project's AGENTS.md, but only where that project has no CLAUDE.md (with both, only
# CLAUDE.md is read). It has no user-level AGENTS.md: ~/.claude/CLAUDE.md is the only file it reads for every
# project, so the shared file reaches Claude through the @ line there, and a missing CLAUDE.md is only created
# when the user says so.
CLAUDE_AGENTS_MD = (2, 1, 277)


def claude_version() -> tuple[int, int, int] | None:
    """The installed Claude Code version, or None when it can't be told. Cached per executable and mtime."""
    exe = shutil.which("claude")
    if not exe:
        return None
    try:
        key = f"{exe}|{os.path.getmtime(exe)}"
    except OSError:
        return None
    cache = shared_dir() / "claude-version.json"
    got = read_json(cache, {}) or {}
    if got.get("key") == key and isinstance(got.get("v"), list) and len(got["v"]) == 3:
        return tuple(got["v"])  # type: ignore[return-value]
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=15,
                             env={**os.environ, "POLYCREW_ACTIVE": "1"}).stdout or ""
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", out)
    if not m:
        return None
    v = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    try:
        write_json(cache, {"key": key, "v": list(v)})
    except OSError:
        pass
    return v


def project_note(cwd: str | os.PathLike[str] | None, version: tuple[int, int, int] | None = None) -> str | None:
    """A one-line note when a project's instruction files won't reach Claude Code the way it may be expected:
    CLAUDE.md and AGENTS.md side by side (only CLAUDE.md is read, unless it imports AGENTS.md), or AGENTS.md
    alone with a Claude Code older than 2.1.277. Moving a project between the two is left to the user."""
    if not cwd:
        return None
    root = pathlib.Path(cwd)
    try:
        if not root.is_dir() or root.resolve() == home().resolve():
            return None
    except OSError:
        return None
    cl = [p for p in (root / "CLAUDE.md", root / ".claude" / "CLAUDE.md") if p.is_file()]
    ag = [p for p in (root / "AGENTS.md", root / ".claude" / "AGENTS.md") if p.is_file()]
    if not ag:
        return None
    if cl:
        if any(_claude_imports(_read(c) or "", c, a) for c in cl for a in ag):
            return None
        return ("This project has both CLAUDE.md and AGENTS.md. Claude Code reads only CLAUDE.md here, so the "
                "AGENTS.md rules are not loaded (a line `@AGENTS.md` in CLAUDE.md would load them). Mention it once "
                "if the user expects those rules to apply.")
    v = version if version is not None else claude_version()
    if v is not None and v < CLAUDE_AGENTS_MD:
        return (f"This project has AGENTS.md but no CLAUDE.md. Claude Code {'.'.join(map(str, v))} reads AGENTS.md "
                "only from 2.1.277, so those rules are not loaded. Mention it once to the user.")
    return None


# ---------- detection

def _claude_imports(text: str, at: pathlib.Path, src: pathlib.Path) -> bool:
    for m in IMPORT_RE.finditer(text or ""):
        ref = os.path.expanduser(m.group(1))
        p = pathlib.Path(ref) if os.path.isabs(ref) else at.parent / ref
        if _same(p, src):
            return True
    return False


def _agy_existing(src: pathlib.Path) -> pathlib.Path | None:
    """Any Antigravity plugin rules file that already links to the shared file (the user's own included)."""
    root = agy_plugins()
    if not root.is_dir():
        return None
    for p in sorted(root.glob("*/rules/*.md")):
        if _links_to(p, src):
            return p
    return None


def _installed(agent: str) -> bool:
    exe = {"claude": "claude", "antigravity": "agy", "codex": "codex", "opencode": "opencode"}[agent]
    if shutil.which(exe):
        return True
    return {"claude": home() / ".claude", "antigravity": home() / ".gemini" / "antigravity",
            "codex": codex_home(), "opencode": home() / ".config" / "opencode"}[agent].is_dir()


def detect(agent: str, src: pathlib.Path | None = None, src_text: str | None = None,
           st: dict[str, Any] | None = None) -> dict[str, Any]:
    """How `agent` reads the shared file now. state is one of:
    linked (reads it), copy (polycrew's copy, current), copy-stale (shared file changed), copy-edited (copy
    changed), missing (no file), empty (blank file), same (a plain file identical to the shared one), own (its
    own instructions), old (rendered by polycrew before 0.3), broken (a link that points elsewhere or nowhere)."""
    src = src or source_path()
    src_text = _read(src) if src_text is None else src_text
    st = st if st is not None else _state()
    p = target_path(agent)
    row: dict[str, Any] = {"agent": agent, "label": LABEL[agent], "path": _tilde(p), "installed": _installed(agent)}
    rec = st["targets"].get(agent)
    if agent == "antigravity" and not ((load_policy().get("sharing") or {}).get("paths") or {}).get(agent):
        found = _agy_existing(src)
        if found:
            return {**row, "path": _tilde(found), "state": "linked", "how": "link", "mine": rec is not None}
    if rec and rec.get("how") == "copy" and rec.get("path") == str(p):
        cur = _read(p)
        if cur is None:
            return {**row, "state": "missing", "how": None}
        want = render(src_text, agent) if src_text is not None else None
        if _sha(cur) != rec.get("sha"):
            return {**row, "state": "copy-edited", "how": "copy"}
        if want is not None and cur != want:
            return {**row, "state": "copy-stale", "how": "copy"}
        return {**row, "state": "copy", "how": "copy"}
    if p.is_symlink():
        if _same(p, src):
            return {**row, "state": "linked", "how": "link", "mine": rec is not None}
        return {**row, "state": "broken", "how": "link", "points_to": os.readlink(p)}
    cur = _read(p)
    if agent == "claude" and cur is not None and _claude_imports(cur, p, src):
        return {**row, "state": "linked", "how": "import", "mine": rec is not None}
    if cur is None:
        return {**row, "state": "missing", "how": None}
    if not cur.strip():
        return {**row, "state": "empty", "how": None}
    if OLD_HEADER_RE.match(cur):
        return {**row, "state": "old", "how": None, "chars": len(cur)}
    if src_text is not None and cur == render(src_text, agent):
        return {**row, "state": "same", "how": None}
    return {**row, "state": "own", "how": None, "chars": len(cur)}


# ---------- plan and apply

def _starting_text() -> tuple[str | None, str]:
    """When there is no shared file yet: (agent, text) to start it from. The old polycrew source comes first,
    then the first agent file with its own instructions (Claude's, then Codex's, then OpenCode's)."""
    old = _read(legacy_source_path())
    if old is not None and old.strip():
        return "polycrew", old
    for a in ("claude", "codex", "opencode"):
        text = _read(target_path(a))
        if text and text.strip() and not OLD_HEADER_RE.match(text) and not target_path(a).is_symlink():
            return a, text
    return None, ""


def plan(targets: list[str] | None = None, choices: dict[str, str] | None = None) -> dict[str, Any]:
    """Every step a connect would take, without changing anything.

    targets: agents to connect (default: every installed one but OpenCode). choices: {agent: 'replace'|'keep'}
    for an agent whose file has its own instructions (default keep, except Claude, which gets the import line).
    """
    choices = choices or {}
    src = source_path()
    src_text = _read(src)
    st = _state()
    rows = {a: detect(a, src, src_text if src_text is not None else "", st) for a in AGENTS}
    if targets is None:
        targets = [a for a in AGENTS if rows[a]["installed"] and a != "opencode"]
    targets = [a for a in AGENTS if a in targets]
    steps: list[dict[str, Any]] = []
    start_from = None
    new_text = src_text
    if src_text is None:
        start_from, new_text = _starting_text()
        steps.append({"agent": "source", "action": "create", "path": _tilde(src), "from": start_from,
                      "chars": len(new_text)})
        if start_from and start_from != "polycrew":  # that agent's file now reads the shared copy of its own text
            rows[start_from] = {**rows[start_from], "state": "moved"}
    for a in targets:
        r = rows[a]
        s = r["state"]
        if s in ("linked", "copy"):
            steps.append({"agent": a, "action": "keep", "path": r["path"], "how": r.get("how")})
        elif s in ("copy-stale", "copy-edited"):
            steps.append({"agent": a, "action": "keep", "path": r["path"], "how": "copy", "note": s})
        elif s == "missing" and a == "claude" and choices.get("claude") != "create":
            # no CLAUDE.md: Claude has no other user-level file to read the shared one from, but making one is
            # the user's call
            steps.append({"agent": a, "action": "ask", "path": r["path"], "was": s})
        elif s in ("missing", "empty", "same"):
            steps.append({"agent": a, "action": "import" if a == "claude" else "link", "path": r["path"], "was": s})
        elif s in ("moved", "old"):
            steps.append({"agent": a, "action": "wrap" if a == "claude" else "replace", "path": r["path"], "was": s})
        elif s == "own":
            pick = choices.get(a) or ("import" if a == "claude" else "keep")
            if a == "claude" and pick == "replace":
                pick = "wrap"
            steps.append({"agent": a, "action": pick, "path": r["path"], "was": s, "chars": r.get("chars")})
        elif s == "broken":
            steps.append({"agent": a, "action": "keep", "path": r["path"], "note": "broken"})
    if legacy_present() or old_agy_files():
        steps.append({"agent": "polycrew", "action": "retire", "path": _tilde(legacy_source_path()),
                      "also": [_tilde(x) for x in old_agy_files()]})
    if new_text is not None:
        for a in targets:
            st_a = next((x for x in steps if x["agent"] == a), None)
            if st_a and st_a["action"] in ("link", "replace") and hides(new_text, a):
                st_a["copy"] = True  # a block hidden from this agent: give it a copy, not a link
    return {"source": {"path": _tilde(src), "exists": src_text is not None, "chars": len(new_text or ""),
                       "from": start_from},
            "targets": targets, "agents": [rows[a] for a in AGENTS], "steps": steps,
            "changes": [x for x in steps if x["action"] not in ("keep", "ask")]}


def _connect_file(agent: str, p: pathlib.Path, src: pathlib.Path, text: str, force_copy: bool) -> dict[str, Any]:
    """Make `p` read the shared file: a symbolic link, or a copy where links are refused."""
    bak = _backup(agent, p)
    p.parent.mkdir(parents=True, exist_ok=True)
    if agent == "antigravity" and p.parent.name == "rules" and p.parent.parent.name == AGY_PLUGIN:
        meta = p.parent.parent / "plugin.json"
        if not meta.exists():
            write_json(meta, {"name": AGY_PLUGIN, "displayName": "Polycrew rules", "version": "1.0.0",
                              "description": "Shared instructions (AGENTS.md) kept by Polycrew. Keep it on."})
    if not force_copy:
        tmp = p.with_name(f"{p.name}.polycrew-{secrets.token_hex(3)}.lnk")
        try:
            os.symlink(src, tmp)
            os.replace(tmp, p)
            return {"agent": agent, "how": "link", "path": str(p), "backup": bak}
        except OSError:
            try:
                tmp.unlink()
            except OSError:
                pass
    want = render(text, agent)
    _write(p, want)
    return {"agent": agent, "how": "copy", "path": str(p), "backup": bak, "sha": _sha(want)}


def apply(targets: list[str] | None = None, choices: dict[str, str] | None = None) -> dict[str, Any]:
    """Carry out plan(targets, choices). Every file changed or replaced is backed up first."""
    with _Lock():
        pl = plan(targets, choices)
        src = source_path()
        done: list[dict[str, Any]] = []
        st = _state()
        text = _read(src)
        if text is None:
            step = pl["steps"][0]
            text = _starting_text()[1]
            validate(text)
            _write(src, text)
            done.append({"agent": "source", "how": "create", "path": str(src), "from": step.get("from")})
        else:
            validate(text)
        sha = _sha(text) or ""
        now = round(time.time())
        for step in pl["steps"]:
            a, act = step["agent"], step["action"]
            if a in ("source", "polycrew") or act in ("keep", "ask"):
                continue
            p = target_path(a)
            if act == "import":  # Claude: add one line at the top, keep everything else
                cur = _read(p) or ""
                bak = _backup(a, p)
                line = f"@{_tilde(src)}\n"
                _write(p, line + ("\n" + cur if cur.strip() else ""))
                done.append({"agent": a, "how": "import", "path": str(p), "backup": bak})
                st["targets"][a] = {"how": "import", "path": str(p), "at": now}
            elif act == "wrap":  # Claude's text moved into the shared file: CLAUDE.md keeps only the import line
                bak = _backup(a, p)
                _write(p, f"@{_tilde(src)}\n")
                done.append({"agent": a, "how": "import", "path": str(p), "backup": bak})
                st["targets"][a] = {"how": "import", "path": str(p), "at": now}
            elif act in ("link", "replace"):
                r = _connect_file(a, p, src, text, bool(step.get("copy")))
                done.append(r)
                st["targets"][a] = {"how": r["how"], "path": str(p), "at": now,
                                    **({"sha": r["sha"], "source_sha": sha} if r["how"] == "copy" else {})}
                if r["how"] == "copy":
                    _write(_base_path(sha), text)
        if any(s["action"] == "retire" for s in pl["steps"]):
            done.append(_retire_legacy())
        st["source"] = str(src)
        _save_state(st)
        _prune_bases(st)
    return {"ok": True, "done": done, "plan": pl}


def _retire_legacy() -> dict[str, Any]:
    """Move the pre-0.3 source and state into backups/legacy. Files it once rendered are not touched here."""
    moved = []
    for p in old_agy_files():
        moved.append(_backup("legacy-antigravity", p, sub="legacy"))
        p.unlink()
    for name in ("instructions.md", "state.json"):
        p = data_dir() / "shared" / name
        if p.exists():
            bak = _backup(f"legacy-{p.stem}", p, sub="legacy")
            p.unlink()
            moved.append(bak)
    return {"agent": "polycrew", "how": "retire", "backups": moved}


# ---------- status and the running sync

def status() -> dict[str, Any]:
    cfg = config()
    src = source_path()
    src_text = _read(src)
    st = _state()
    rows = []
    for a in AGENTS:
        r = detect(a, src, src_text, st) if src_text is not None else {
            "agent": a, "label": LABEL[a], "path": _tilde(target_path(a)), "installed": _installed(a), "state": "no-source"}
        if a not in cfg["targets"] and r["state"] not in ("linked", "copy"):
            r = {**r, "state": "off"}
        r["on"] = a in cfg["targets"]
        rows.append(r)
    out = {"enabled": cfg["enabled"], "source": _tilde(src), "source_exists": src_text is not None,
           "source_chars": len(src_text or ""), "conflict": st.get("conflict"), "held": st.get("held"),
           "legacy": legacy_present(), "targets": rows}
    if src_text is not None and blocks_safe(src_text):
        out["raw_readers"] = [r["agent"] for r in rows if r.get("how") in ("import", "link") and hides(src_text, r["agent"])]
    return out


def blocks_safe(text: str) -> bool:
    try:
        return bool(blocks(text))
    except SyncError:
        return False


def sync(use: str | None = None, dry_run: bool = False) -> dict[str, Any]:
    """Keep copies current. Links and Claude's import line need nothing. Never connects anything new."""
    if not config()["enabled"]:
        return {"ok": True, "enabled": False, "changed": []}
    if legacy_present() and not _state_path().exists():
        return {"ok": True, "enabled": True, "changed": [], "migrate": True}
    with _Lock():
        return _sync(use, dry_run)


def _sync(use: str | None, dry_run: bool) -> dict[str, Any]:
    src = source_path()
    text = _read(src)
    if text is None:
        return {"ok": False, "error": f"the shared file {_tilde(src)} is missing"}
    st = _state()
    copies = {a: r for a, r in st["targets"].items() if r.get("how") == "copy" and a in config()["targets"]}
    if not copies:
        return {"ok": True, "enabled": True, "changed": []}
    cur = {a: _read(pathlib.Path(r["path"])) for a, r in copies.items()}
    edits: dict[str, str] = {}
    src_sha = _sha(text)
    base_sha = next((r.get("source_sha") for r in copies.values() if r.get("source_sha")), None)
    if base_sha and src_sha != base_sha:
        edits["source"] = text
    for a, r in copies.items():
        if cur[a] is not None and _sha(cur[a]) != r.get("sha"):
            base = _read(_base_path(r["source_sha"])) if r.get("source_sha") else None
            edits[a] = unrender(cur[a], base or text, a)
    if use:
        if use != "source" and use not in copies:
            raise SyncError(f"use must be 'source' or one of {sorted(copies)}")
        new = text if use == "source" else edits.get(use) or unrender(cur[use] or "", text, use)
        origin: str | None = use
    else:
        distinct = set(edits.values())
        if len(distinct) > 1:
            st["conflict"] = sorted(edits)
            if not dry_run:
                _save_state(st)
            return {"ok": False, "conflict": sorted(edits),
                    "error": "edited in more than one place: pick the side to keep with use=<side>"}
        new = distinct.pop() if distinct else text
        origin = sorted(edits)[0] if edits else None
        if origin and origin != "source" and len(new.strip()) < BIG_DELETE * len(text.strip()):
            st["held"] = {"side": origin, "chars": len(new), "was": len(text)}
            if not dry_run:
                _save_state(st)
            return {"ok": False, "held": st["held"],
                    "error": f"the edit in {origin} removes most of the instructions; confirm with use={origin}"}
    try:
        validate(new)
    except SyncError as e:
        return {"ok": False, "error": f"{origin or 'source'}: {e}"}
    if dry_run:
        return {"ok": True, "enabled": True, "from": origin, "dry_run": True,
                "would_write": (["source"] if new != text else []) + [a for a in copies if cur[a] != render(new, a)]}
    changed: list[dict[str, Any]] = []
    try:
        if new != text:
            if _read(src) != text:
                return {"ok": False, "error": "the shared file changed during sync; try again"}
            bak = _backup("source", src)
            _write(src, new)
            changed.append({"side": "source", "path": str(src), "backup": bak})
        sha = _sha(new) or ""
        _write(_base_path(sha), new)
        now = round(time.time())
        for a, r in copies.items():
            p, want = pathlib.Path(r["path"]), render(new, a)
            if cur[a] != want:
                if _read(p) != cur[a]:
                    continue
                bak = _backup(a, p)
                _write(p, want)
                changed.append({"side": a, "path": str(p), "backup": bak})
            st["targets"][a] = {**r, "sha": _sha(want), "source_sha": sha, "at": now}
        st.pop("conflict", None)
        st.pop("held", None)
    finally:
        _save_state(st)
        _prune_bases(st)
    return {"ok": True, "enabled": True, "from": origin, "changed": changed}


def describe_plan(pl: dict[str, Any]) -> list[str]:
    """Plain lines for a terminal."""
    out = []
    s = pl["source"]
    out.append(f"shared file: {s['path']} ({'exists' if s['exists'] else 'will be created'}, {s['chars']} chars"
               + (f", from {s['from']}" if s.get("from") else "") + ")")
    words = {"keep": "already connected, unchanged", "import": "add one @ line at the top, rest unchanged",
             "wrap": "text moves into the shared file; this file keeps the @ line", "link": "link to the shared file",
             "replace": "back up, then link to the shared file", "retire": "old polycrew copy moved to backups",
             "create": "create",
             "ask": "no CLAUDE.md yet, so Claude does not read the shared file; left as is unless you choose to "
                    "create one holding only the @ line"}
    for st in pl["steps"]:
        if st["agent"] == "source":
            continue
        extra = " (copy: links are not allowed here or a block is hidden)" if st.get("copy") else ""
        note = f" [{st['note']}]" if st.get("note") else ""
        lbl = LABEL.get(st["agent"], st["agent"])
        what = "has its own instructions, left as is (pick replace to connect it)" if st.get("was") == "own" and \
            st["action"] == "keep" else words.get(st["action"], st["action"])
        out.append(f"  {lbl:12} {st['path']}: {what}{extra}{note}")
    return out


def dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)
