<p align="center">
  <img src="docs/banner.png" alt="Many AIs, one set of rules. Claude, Gemini and Codex read the same rules file and the same notes, and hand each other the big jobs. Example: a rule set in Claude Code is followed by Codex the next day." width="100%">
</p>

<p align="center"><b>English</b> · <a href="README.ko.md">한국어</a></p>

<h3 align="center">Many AIs, one set of rules and one memory.<br>Claude, Gemini and Codex read the same rules file and the same notes, and hand each other the big jobs.</h3>

#### What it does

- Your rules live in one file (`~/.agents/AGENTS.md`). Claude Code, Antigravity and Codex all read it, so a change in one place reaches every one of them. Your existing `CLAUDE.md` only gets one line at the top.
- Notes about you and your projects live in one folder that all your AIs read and write. A note Claude saves, Gemini and Codex can read too.
- Long reading and checking goes to another AI. Say "have Gemini read the logs folder and tell me why last night's run failed": Gemini reads it on its own usage and hands back only the answer. When code changes, an AI from another company checks it once more.

On first run it shows the AIs and rules files it found on this PC and connects them with one button. Every file it changes is backed up first.

If two of Claude Code, Antigravity and Codex are already installed, there are no API keys and no extra fees. [How to install](#quick-start)

<p align="center">
  <a href="https://github.com/hyeok-yoo/polycrew/actions/workflows/test.yml"><img src="https://img.shields.io/github/actions/workflow/status/hyeok-yoo/polycrew/test.yml?branch=main&style=for-the-badge&label=tests" alt="Tests"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-4c4c4c?style=for-the-badge" alt="Windows, macOS, Linux">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-PolyForm%20NC%201.0-2ea44f?style=for-the-badge" alt="License: PolyForm Noncommercial 1.0.0"></a>
  <a href="https://glama.ai/mcp/servers/hyeok-yoo/polycrew"><img src="https://glama.ai/mcp/servers/hyeok-yoo/polycrew/badges/score.svg" alt="Polycrew on Glama" height="28"></a>
  <a href="https://github.com/hyeok-yoo/polycrew/stargazers"><img src="https://img.shields.io/github/stars/hyeok-yoo/polycrew?style=for-the-badge&color=f5c518" alt="Stars"></a>
  <a href="https://github.com/sponsors/hyeok-yoo"><img src="https://img.shields.io/badge/sponsor-%E2%9D%A4-ea4aaa?style=for-the-badge&logo=githubsponsors&logoColor=white" alt="Sponsor"></a>
</p>

<p align="center">
  <img src="docs/demo/demo.gif" alt="Dashboard demo (sample data): one-screen setup connecting the AIs to one rules file and one memory, the home with rules and memory and rated results, another AI working live, switching to a new model" width="100%">
</p>

<p align="center">
  <a href="#why">Why</a> ·
  <a href="#features">Features</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#examples">Examples</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#faq">FAQ</a> ·
  <a href="#support">Support</a>
</p>

## Why

Use more than one AI and you end up writing the same rules into `CLAUDE.md`, Antigravity's rules and Codex's `AGENTS.md`, and fixing all three every time. What you told one of them, the others never hear. So Polycrew has every AI read one rules file and share one notes folder.

And using Claude Code all day, two more things kept bothering me.

The first is blind spots. When Claude reviews a plan or a diff it wrote itself, it tends to miss the same things it missed while writing it. A model from another company, trained differently, misses different things. Gemini in Antigravity is a good second reader, and it sees long files whole.

The second is quota. A lot of mine went to work that didn't need Claude: reading a 3,000-line log, writing boilerplate tests. Antigravity and OpenCode can do that on their own quotas.

Wiring them in was easy. Two problems remained.

1. Every hand-off has a fixed cost: the peer re-reads context, a new conversation takes about a minute, and Claude still has to write the request and check the answer. Some hand-offs cost more than they save, and I had no way to tell which.
2. Peer model names were hard-coded, so each new model meant editing config by hand.

| | On their own | Polycrew |
|---|---|---|
| Rules | Written and fixed per AI | One file every AI reads |
| Memory | Only the AI you told knows | One notes folder every AI reads and writes |
| New model ships | Edit config by hand | Detected for free, Claude re-routes and tells you |
| Reviewing Claude's own work | Claude checks itself | A different model family reviews the plan or diff; Claude verifies each point |
| Was the hand-off any good? | Unknown | Each job rated `ok` / `fixed` / `redo`, with the time it took |
| Peer quota running low | Find out when it errors | Refused before sending, with the reason |
| Long job | Killed by a fixed timeout | Stopped only after a stretch with no activity |
| What is the peer doing? | Wait and hope | Thoughts, files, commands and plan, live |

From my own log (since Nov 24, 2026, not counting 6 setup tests): 35 hand-offs. Of the 22 Claude rated, 14 were used as-is, 6 needed fixes and 2 were redone (both hit the 10-minute timeout). In one review, Gemini found 14 real defects in a diff Claude had written, including stale closures and async init races, and nearly all of them were adopted. It also gets things wrong: one review flagged a decoding bug that wasn't there, and another missed a variant of an issue. That's why Claude verifies every point and rates the result instead of applying it blindly.

I don't lead with token counts. Apart from the context size the other AI reports, they are estimated from text length, so the dashboard keeps them as estimates under Limits and records. It is one person's log, not a benchmark.

## Features

- **One rules file.** Write your rules once in `~/.agents/AGENTS.md` (or wherever `sharing.source` points). Each AI is connected the way it already reads instructions:
  - Claude Code: one `@~/.agents/AGENTS.md` line at the top of `~/.claude/CLAUDE.md`. The rest stays as text for Claude alone. Claude Code 2.1.277+ reads a project folder's AGENTS.md directly, but only where that folder has no CLAUDE.md. The instructions it uses in every project still come from `~/.claude/CLAUDE.md` alone, so that one line connects them. If the file doesn't exist, Polycrew asks before creating it. When a project has both CLAUDE.md and AGENTS.md, Claude reads only CLAUDE.md, and you're told so at session start.
  - Antigravity: a link to the shared file in a rules folder. `GEMINI.md` stays as text for Antigravity alone.
  - Codex: `~/.codex/AGENTS.md` links to the shared file.
  - OpenCode: `~/.config/opencode/AGENTS.md`, only if you pick it, because free models may keep what they're sent. Without that file OpenCode falls back to `~/.claude/CLAUDE.md`, but it reads the `@` line there as plain text, so it does not get the shared rules. (When Polycrew hands work to OpenCode, it turns that fallback off.)

  A connection you already made (an `@` line or a link to the shared file) is recognised and left alone. A file with its own instructions is never replaced unless you say so. Where Windows refuses links (Developer Mode off), a copy stands in and edits on either side are carried over; two different edits at once are flagged, never overwritten.
- **One memory.** Notes about you and your projects live in one folder that every AI reads and writes through `crew_memory`, with edit checks so two of them can't overwrite each other. Point `sharing.memory_dir` at a notes folder you already keep. At session start each AI also sees what you recently did with the other one in the same project, and can read those conversations with `crew_history`. All of it is off until you turn it on.
- **Lead with Claude Code, Antigravity or Codex.** Each gets the others as peers: Antigravity can ask Claude Code for a review or a careful fix (run headless on your Claude plan), Claude Code can ask Gemini, and either can ask OpenAI's Codex CLI (run headless on your ChatGPT plan). Codex can lead too and hand work to the rest. OpenCode's free models take chores for anyone. An agent is never offered itself as a peer.
- **Second opinions from another model family.** Claude sends its plan or diff to Gemini (or another peer) for an independent review, checks each finding against the code, and keeps what holds up. The ratings show over time where the second opinion is worth asking for.
- **Model tracking and self re-routing.** A collector diffs `agy models`, `opencode models` and public scores about every 20 hours, without spending model tokens. At the next session start, Claude reviews the change and moves `light` / `std` / `deep` to a better model with `crew_config`. You choose `auto`, `ask` or `off`.
- **Hand-off log.** Each job records its rating (`ok` / `fixed` / `redo`) and how long it took; token figures are kept apart as estimates. Task types that lose are flagged so Claude stops delegating them.
- **Quota gates.** Delegation is refused below your thresholds for Antigravity's 5-hour and weekly pools, or past an optional daily cap (off by default). It stops automatically on account-suspension errors.
- **Live view.** A local dashboard shows how your rules and memory are connected, each job's thoughts, tool calls, files, commands, plan and reply as they stream in, and your limits. It's in English and Korean.
- **Persistent peer conversations.** The same `label` continues the same conversation, so follow-ups don't resend context.
- **Scoped edit jobs.** `edit=true` needs a `scope` inside the working folder. Those paths are locked against the lead's own edits until the job ends.
- **Settings for people and for AI.** Every tunable is one documented, validated key. Ask Claude, use the dashboard, or use the CLI.
- **Guardrails.**
  - Read-only jobs can't write or run interpreters.
  - Peers can't touch secrets or agent configs.
  - Peer processes don't inherit your API keys.
  - The local daemon proves itself before a client sends its token.

## Quick start

You need Python 3.11+ and at least two of `claude`, `agy`, `codex` and `opencode` on `PATH`. Antigravity with OpenCode's free models is enough. Nothing to pip-install.

```bash
git clone https://github.com/hyeok-yoo/polycrew
cd polycrew
python3 polycrew_entry.py install      # Windows: python polycrew_entry.py install
python3 polycrew_entry.py doctor
```

`doctor` should look like this:

```
[OK] agy on PATH
[OK] opencode on PATH
[OK] Claude MCP polycrew
[OK] Claude guard hook
[OK] Python 3.12 (darwin, arm64)
[OK] Antigravity guard hook (~/.gemini/config/hooks.json)
```

Open the dashboard with `python3 polycrew_entry.py dashboard`. On first visit it shows, on one screen, how it would connect the AIs and rules files it found on this PC; "Connect like this" does it, and "Choose myself" lets you pick each part. Nothing is shared until you press one (`setup` asks the same in a terminal). After that the first screen shows whether things are working, how your rules and memory are connected, and what the other AIs did today; conversations, limits and history are under Details. Then start a new Claude Code or Antigravity session and give it a big job.

- **Undo:** `install` backs up every config file it touches and refuses to edit one it cannot parse. `install --remove` undoes it.
- **Background start:** `autostart` starts the daemon at login (Windows Startup, macOS LaunchAgent, Linux XDG).
- **Shortcut:** `shortcut` adds a dashboard launcher.
- **Codex:** if `codex` is installed, `install` also adds Polycrew to `~/.codex/config.toml` so Codex can lead. Its tools are set to run without asking each time (`default_tools_approval_mode = "approve"`), because `codex exec` refuses tool calls that wait for approval; change it to `"prompt"` there if you'd rather be asked. Codex as a peer needs no setup beyond being signed in. New installs offer it; if you already have a `policy.json`, add it with `config set peers.enabled ...` or in the dashboard.
- **Rules file:** `sync plan` shows what connecting would change, without changing it; `sync apply` does it. To switch an agent that has its own instructions, add `--replace codex`; to create a `~/.claude/CLAUDE.md` holding only the link line when there is none, add `--create-claude-md`. Every file it changes is backed up to `~/.polycrew/shared/backups/` first. The pre-0.3 `~/.polycrew/shared/instructions.md` moves to the backups when you connect; until then nothing is written.
- **Shared memory and history:** `config set sharing.memory true` and `config set sharing.history true`. `sharing.memory_dir` can point at a notes folder you already keep.

## Examples

**Offload a big read.** In Claude Code:

> Have Gemini read logs/ and tell me why the nightly job failed.

Claude calls `crew_ask(peer="gemini", category="read", ...)`. Gemini reads the files on its own quota and Claude gets the findings. The dashboard shows how much Gemini read and how much Claude used. Claude rates the answer afterwards.

**Set a rule in plain words.**

> Only delegate to Gemini while it has more than 30% of its 5-hour quota left, and give jobs 20 minutes of silence before stopping them.

Claude runs these two commands:

```
crew_config set gates.gemini_min_5h_pct 30
crew_config set limits.idle_timeout_min 20
```

Out-of-range values are refused, and the error says what is accepted.

**A new model lands.** The next session starts with one line:

```
[polycrew] 1 model change(s) detected. Before other delegation work, call crew_registry ...
```

Claude compares the new model's public score and family with the current routing, applies `crew_config set gemini.std <new id>` if it's better, and reports the change in one line.

## How it works

```mermaid
flowchart LR
  C["Lead: Claude Code or Antigravity"] -->|"MCP tools"| D["Polycrew daemon, 127.0.0.1"]
  D -->|"claude -p, headless"| CP["Claude Code as a peer"]
  D -->|"codex exec, headless"| CX["Codex CLI as a peer"]
  D -->|"ACP over stdio"| A["agy acp (Antigravity)"]
  D -->|"local HTTP"| O["opencode serve"]
  A -->|"thoughts, tools, text"| D
  O -->|"thoughts, tools, text"| D
  D --> UI["Dashboard"]
  K["Collector, every ~20h, 0 tokens"] -->|"model lists, quotas, scores"| D
  D -->|"changes at session start"| C
  C -->|"crew_config"| D
  H["PreToolUse guard hook"] -.->|"checks every peer tool call"| A
```

- **Peers run their official runtimes.** Antigravity runs through `agy acp` (Agent Client Protocol), Claude Code through `claude -p`, Codex through `codex exec` and OpenCode through `opencode serve`. No credentials are extracted or reused.
- **Guard hook.** A `PreToolUse` hook checks every peer tool call. Read-only jobs may only read. Edit jobs may write only inside `scope`. Protected paths are refused either way.
- **Edit jobs and commands.** In edit jobs, commands that Antigravity itself asks permission for are rejected by default (`security.agy_edit_commands = harness`). Only commands agy's own policy runs without asking go through.
- **Codex runs in its own sandbox too.** Read jobs use Codex's `read-only` sandbox; edit jobs use `workspace-write`, which lets it write only in the working folder, with no network. Polycrew's guard runs as a Codex hook on top: the shell stays read-only even in edit jobs, file edits (`apply_patch`) must stay inside `scope`, and protected paths are refused. Your own Codex config, MCP servers, plugins, ChatGPT apps and web search are not loaded for these runs.
- **Local storage.** Everything lives in `~/.polycrew`: SQLite, logs and `policy.json`. Secrets are stored owner-only and redacted from stored results.

### MCP tools

| Tool | Purpose |
|---|---|
| `crew_ask` | Send a task to `gemini`, `claude`, `codex`, `opencode` or `agy-claude` at a level |
| `crew_wait` | Get a job's result |
| `crew_rate` | Record how the result held up (feeds routing) |
| `crew_status` | Jobs, quotas, scorecard, token counts |
| `crew_registry` | Detected model changes plus what's needed to decide |
| `crew_config` | Read or change settings |
| `crew_sync` | How each agent reads the rules file, a preview of what connecting would change, keeping copies current, or picking a side after a conflict |
| `crew_memory` | List, read, search, write or delete shared notes |
| `crew_history` | Recent conversations with the other agent, or read one |

## FAQ

**Is this allowed by Antigravity's terms?**
Yes, as of the terms revised in December 2026, which explicitly allow running the unmodified harness through ACP and calling it as a subagent. Polycrew doesn't use Antigravity credentials outside the official runtime, doesn't act as a raw model proxy, and doesn't share entitlements between users. Check the current terms yourself.

**Is running Codex this way allowed?**
OpenAI's Codex docs describe `codex exec` for scripts and note that it "reuses saved CLI authentication by default". They recommend API keys for automation such as CI but also cover signing in with ChatGPT for people who want their plan's limits. Polycrew runs the official, unmodified `codex` on your own machine and sign-in, for you alone. It never reads Codex's credentials (`~/.codex` is a protected path). Don't share one sign-in between people. Check the current terms yourself.

**How safe is a Codex peer?**
Codex's OS sandbox is the hard wall for writes: read jobs can't write at all, edit jobs can't write outside the working folder. The finer rules (only `scope`, no secrets) come from Polycrew's guard running as a Codex hook, and OpenAI itself calls hooks "a useful guardrail, not a complete enforcement boundary". The sandbox doesn't stop reading files elsewhere on disk; the guard refuses commands that name protected folders, but that is a text check. On Windows, Polycrew asks for Codex's MXC sandbox and falls back to `unelevated` (no admin setup, weaker network isolation); set `security.codex_windows_sandbox` to `elevated` if you've done Codex's admin setup. After every run Polycrew checks that the guard actually ran, and reports an error if Codex used tools without it.

**Why not just use Claude Code's own subagents?**
They spend your Claude quota. This sends the work to other quotas, and keeps a record of when that was worth it.

**Does my code leave my machine?**
Only through the peers you already use (Antigravity, Claude Code, Codex, OpenCode), under their own terms. Polycrew itself talks only to `127.0.0.1`. The optional Artificial Analysis score lookup sends no code, only an API request for public model scores. Shared instructions, memory and history reach only the agents you turn them on for; once an agent reads them, that agent's provider terms apply. An agent can't widen sharing by itself: `sharing.*` and `security.*` settings change only from the dashboard or the CLI.

**I only use Antigravity (and maybe OpenCode). Is this for me?**
Yes. `install` registers Polycrew in Antigravity too, so Antigravity leads: it hands chores to OpenCode's free models, and to Claude Code if you have it. Shared instructions, model tracking, quota gates and the dashboard work the same way.

**macOS?**
CI runs the suite on macOS arm64 and Intel, Windows and Linux. My daily use is on Windows. If `doctor` reports something odd on a Mac, please open an issue.

**Is it a sandbox?**
No. The guard is a guardrail against a semi-trusted peer that may be prompt-injected by what it reads. Run untrusted code in a VM.

**I installed it when it was called agent-relay.**
Pull, then run `install` again from the new `polycrew_entry.py`. It moves `~/.agent-relay` to `~/.polycrew`, replaces the old `relay` MCP entries and hooks, and the MCP tools are now named `crew_*` (`crew_ask`, `crew_memory`...). Restart Claude Code and Antigravity afterwards.

## Support

If Polycrew saves you quota, a star helps other people find it.

- [Sponsor on GitHub](https://github.com/sponsors/hyeok-yoo). Sponsors at $10/month are listed here.
- [Open an issue](https://github.com/hyeok-yoo/polycrew/issues) for bugs, questions, or a commercial license.

## License

[PolyForm Noncommercial 1.0.0](LICENSE). Free for personal use, research, hobby projects and noncommercial organizations, and you may modify and share it under the same terms. Commercial use isn't covered: selling it, bundling it into a paid product or service, or using it inside a for-profit company. Open an issue to ask about that. This makes the project *source-available*, not OSI open source.

---

<p align="center">
Made by <a href="https://github.com/hyeok-yoo">Hyeok Yoo</a> · Not affiliated with or endorsed by Google, Anthropic, OpenAI, OpenCode or Artificial Analysis.<br>
Model scores come from the <a href="https://artificialanalysis.ai">Artificial Analysis</a> API with your own free key. The demo uses sample data; the chat in the banner is one real job from the log.
</p>
