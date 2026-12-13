"""First-run setup: which peers polycrew may use and what each agent may see. Nothing is shared until the user says so.

Used by the dashboard's setup screen (GET/POST /api/setup) and by `polycrew setup` in a terminal. Every change goes
through settings.set_value as the user, so the same validation applies as anywhere else. A save is all or
nothing: inputs are checked first, and on any failure the policy file and a newly created shared source are
put back.
"""

from __future__ import annotations

import os
import pathlib
import shutil
import time
from typing import Any

from . import settings, sync
from .policy import load_policy
from .util import policy_path, read_json, write_json

AGENT_BIN = {"claude": "claude", "antigravity": "agy", "opencode": "opencode", "codex": "codex"}
PEER_NEEDS = {"gemini": "antigravity", "agy-claude": "antigravity", "claude": "claude", "opencode": "opencode",
              "codex": "codex"}
SHARING_OFF = {"instructions": False, "memory": False, "history": False}


def _user_policy() -> dict[str, Any]:
    return read_json(policy_path(), {}) or {}


def done() -> bool:
    user = _user_policy()
    if (user.get("setup") or {}).get("done"):
        return True
    # Installs from before the setup screen that already switched something on by hand. (The daemon writes the
    # default policy, sharing all off, on first start: that alone must not count.)
    s = user.get("sharing") or {}
    return any(bool(s.get(k)) for k in SHARING_OFF)


def _tilde(p: str) -> str:
    home = os.path.expanduser("~")
    return "~" + p[len(home):] if p.lower().startswith(home.lower()) else p


def _memory_dir() -> str:
    s = load_policy().get("sharing") or {}
    return str(s.get("memory_dir") or "") or "~/.polycrew/shared/memory"


def _notes(d: str) -> int:
    try:
        return sum(1 for x in pathlib.Path(os.path.expanduser(d)).glob("*.md") if x.is_file())
    except OSError:
        return 0


def state() -> dict[str, Any]:
    pol = load_policy()
    agents = {a: bool(shutil.which(b)) for a, b in AGENT_BIN.items()}
    s = pol.get("sharing") or {}
    try:
        pl: dict[str, Any] | None = sync.plan()
        plan_error = None
    except sync.SyncError as e:
        pl, plan_error = None, str(e)
    mdir = _memory_dir()
    return {
        "done": done(),
        "agents": agents,
        "peers": {"enabled": (pol.get("peers") or {}).get("enabled") or [],
                  "available": {p: agents[need] for p, need in PEER_NEEDS.items()}},
        "plan": pl,
        "plan_error": plan_error,
        "sharing": {"instructions": bool(s.get("instructions")), "instruction_targets": s.get("instruction_targets") or [],
                    "memory": bool(s.get("memory")), "memory_dir": s.get("memory_dir") or "",
                    "history": bool(s.get("history"))},
        "memory_dir_default": "~/.polycrew/shared/memory",
        "memory": {"dir": _tilde(os.path.expanduser(mdir)), "notes": _notes(mdir)},
    }


def _mark_done(skipped: bool) -> None:
    user = _user_policy()
    user["setup"] = {"done": True, "at": round(time.time()), "skipped": skipped}
    write_json(policy_path(), user)


def _validate(choice: dict[str, Any]) -> None:
    ins = choice.get("instructions") or {}
    if ins.get("on"):
        targets = [a for a in (ins.get("targets") or []) if a in sync.AGENTS]
        if "targets" in ins and not targets:
            raise settings.SettingError("pick at least one agent to share the instructions with")
        for a, c in (ins.get("choices") or {}).items():
            if a not in sync.AGENTS or c not in ("keep", "replace", "import", "create"):
                raise settings.SettingError(f"unknown choice {c!r} for {a!r}")


def quick_choice() -> dict[str, Any]:
    """What the one-button setup does: connect every installed agent but OpenCode to the shared file the way the
    plan shows, keep agents that have their own instructions as they are, and share the memory folder."""
    return {"instructions": {"on": True}, "memory": {"on": True, "dir": (load_policy().get("sharing") or {}).get("memory_dir") or ""}}


def apply(choice: dict[str, Any]) -> dict[str, Any]:
    """choice = {skip} (share nothing), {quick} (the plan as shown), or
    {peers, instructions: {on, targets, choices}, memory: {on, dir}, history: {on}}."""
    if choice.get("skip"):
        choice = {"instructions": {"on": False}, "memory": {"on": False}, "history": {"on": False}, "_skipped": True}
    elif choice.get("quick"):
        q = quick_choice()
        if isinstance(choice.get("choices"), dict):  # answers asked on the plan screen (create CLAUDE.md)
            q["instructions"]["choices"] = choice["choices"]
        choice = {**q, **{k: v for k, v in choice.items() if k in ("peers", "history")}}
    _validate(choice)
    pp = policy_path()
    before = pp.read_bytes() if pp.exists() else None
    try:
        return _apply(choice)
    except Exception:
        if before is None:
            pp.unlink(missing_ok=True)
        else:
            pp.write_bytes(before)
        raise


def _apply(choice: dict[str, Any]) -> dict[str, Any]:
    changed: list[str] = []

    def put(key: str, value: Any) -> None:
        settings.set_value(key, value)  # as the user; validation errors propagate
        changed.append(key)

    if isinstance(choice.get("peers"), list):
        put("peers.enabled", [p for p in choice["peers"] if p in PEER_NEEDS])

    ins = choice.get("instructions") or {}
    connected = None
    if ins.get("on"):
        targets = [a for a in (ins.get("targets") or []) if a in sync.AGENTS] or None
        connected = sync.apply(targets, ins.get("choices") or None)
        kept = {s["agent"] for s in connected["plan"]["steps"]
                if (s["action"] == "keep" and s.get("was") == "own") or s["action"] == "ask"}
        put("sharing.instruction_targets", [a for a in connected["plan"]["targets"] if a not in kept])
        put("sharing.instructions", True)
    elif "instructions" in choice:
        put("sharing.instructions", False)

    if "memory" in choice:
        mem = choice.get("memory") or {}
        if mem.get("on") and mem.get("dir"):
            put("sharing.memory_dir", str(mem.get("dir")))
        put("sharing.memory", bool(mem.get("on")))
    if "history" in choice:
        put("sharing.history", bool((choice.get("history") or {}).get("on")))

    _mark_done(bool(choice.get("_skipped")))
    return {"ok": True, "changed": changed, "connected": connected and connected["done"],
            "skipped": bool(choice.get("_skipped"))}


# ---------- terminal version

DISCLOSE = {
    "instructions": "Every connected agent's provider then receives the shared file with every session (Claude Code's "
                    "goes to Anthropic, Antigravity's to Google, Codex's to OpenAI). Every file is backed up before "
                    "polycrew changes it.",
    "memory": "Your lead agents can read and write the notes, and a list of note names and one-line descriptions is "
              "shown to them at every session start. Their providers' terms apply to what they read.",
    "history": "At session start each agent sees titles of your recent conversations with the other one in the same "
               "project, and can read any of your conversations with it on request.",
}


def run_cli() -> int:
    """`polycrew setup` in a terminal: the plan, then one question. The dashboard has the same screen."""
    st = state()
    print("polycrew setup. Nothing is shared until you say yes.\n")
    if st["plan"]:
        print("One set of instructions for all your agents:")
        print("\n".join(sync.describe_plan(st["plan"])))
    print(f"\nShared memory folder: {st['memory']['dir']} ({st['memory']['notes']} notes)")
    print(f"\n{DISCLOSE['instructions']}\n{DISCLOSE['memory']}\n")
    try:
        ans = input("Connect them like this? [y/N, s = share nothing] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled; nothing changed. You can also finish setup in the dashboard (polycrew dashboard).")
        return 1
    if not ans.startswith(("y", "s")):
        print("Nothing changed. To pick each part yourself, use the dashboard (polycrew dashboard).")
        return 1
    extra: dict[str, Any] = {}
    if ans.startswith("y") and any(s["action"] == "ask" for s in (st["plan"] or {}).get("steps", [])):
        try:
            mk = input("Claude Code has no CLAUDE.md, so it can't read the shared file yet. Create one that holds "
                       "only the @ line? [y/N] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            mk = ""
        if mk.startswith("y"):
            extra["choices"] = {"claude": "create"}
    try:
        r = apply({"skip": True} if ans.startswith("s") else {"quick": True, **extra})
    except (settings.SettingError, sync.SyncError) as e:
        print(f"error: {e} (nothing changed)")
        return 2
    for d in r.get("connected") or []:
        print(f"  {d.get('agent')}: {d.get('how')} {d.get('path', '')}" + (f" (backup {d['backup']})" if d.get("backup") else ""))
    print(f"\nSaved: {', '.join(r['changed']) or 'nothing changed'}. Change any of it later in the dashboard settings.")
    return 0
