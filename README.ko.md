<p align="center">
  <img src="docs/banner.ko.png" alt="AI가 여럿이어도 규칙과 기억은 하나. Claude, Gemini, Codex가 같은 규칙 파일과 메모를 읽고, 큰 일은 서로에게 넘깁니다. 예시: Claude Code에서 정한 규칙을 다음 날 Codex가 그대로 따릅니다." width="100%">
</p>

<p align="center"><a href="README.md">English</a> · <b>한국어</b></p>

<h3 align="center">AI가 여럿이어도 규칙과 기억은 하나.<br>Claude, Gemini, Codex가 같은 규칙 파일과 메모를 읽고, 큰 일은 서로에게 넘겨요.</h3>

#### 이런 일이 됩니다

- 규칙은 한 파일(`~/.agents/AGENTS.md`)에만 써요. Claude Code, Antigravity, Codex가 모두 그 파일을 읽어서, 한 곳만 고치면 모두에게 적용돼요. 이미 쓰는 `CLAUDE.md`는 맨 위에 연결 한 줄만 들어가요.
- 나와 프로젝트에 관한 메모를 한 폴더에 두고 여러 AI가 같이 읽고 써요. Claude가 적어 둔 메모를 Gemini와 Codex도 읽어요.
- 오래 읽거나 검사하는 일은 다른 AI에게 넘겨요. "로그 폴더는 Gemini한테 읽혀서 왜 실패했는지 알려 줘"라고 하면 Gemini가 자기 사용량으로 읽고 결론만 돌려줘요. 코드를 고치면 다른 회사 AI가 한 번 더 검사해요.

처음 열면 이 PC에서 찾은 AI와 규칙 파일을 보여 주고, 버튼 하나로 연결해요. 바꾸는 파일은 모두 먼저 백업해요.

Claude Code, Antigravity, Codex 중 두 개 이상을 이미 깔아 두었다면 API 키나 추가 요금 없이 씁니다. [설치 방법 보기](#설치)

<p align="center">
  <a href="https://github.com/hyeok-yoo/polycrew/actions/workflows/test.yml"><img src="https://img.shields.io/github/actions/workflow/status/hyeok-yoo/polycrew/test.yml?branch=main&style=for-the-badge&label=tests" alt="Tests"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-4c4c4c?style=for-the-badge" alt="Windows, macOS, Linux">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-PolyForm%20NC%201.0-2ea44f?style=for-the-badge" alt="License: PolyForm Noncommercial 1.0.0"></a>
  <a href="https://glama.ai/mcp/servers/hyeok-yoo/polycrew"><img src="https://glama.ai/mcp/servers/hyeok-yoo/polycrew/badges/score.svg" alt="Polycrew on Glama" height="28"></a>
  <a href="https://github.com/hyeok-yoo/polycrew/stargazers"><img src="https://img.shields.io/github/stars/hyeok-yoo/polycrew?style=for-the-badge&color=f5c518" alt="Stars"></a>
  <a href="https://github.com/sponsors/hyeok-yoo"><img src="https://img.shields.io/badge/sponsor-%E2%9D%A4-ea4aaa?style=for-the-badge&logo=githubsponsors&logoColor=white" alt="Sponsor"></a>
</p>

<p align="center">
  <img src="docs/demo/demo.gif" alt="상황판 데모(예시 데이터): 한 화면으로 AI들을 규칙 파일 하나와 메모 폴더 하나에 연결하는 첫 설정, 규칙과 기억·맡긴 일의 결과가 보이는 홈, 다른 AI가 일하는 과정, 새 모델로 갈아타기" width="100%">
</p>

<p align="center">
  <a href="#만든-이유">만든 이유</a> ·
  <a href="#기능">기능</a> ·
  <a href="#설치">설치</a> ·
  <a href="#쓰는-예">쓰는 예</a> ·
  <a href="#구조">구조</a> ·
  <a href="#자주-묻는-것">자주 묻는 것</a> ·
  <a href="#후원">후원</a>
</p>

## 만든 이유

AI를 여럿 쓰다 보면 같은 규칙을 `CLAUDE.md`, Antigravity 규칙, Codex의 `AGENTS.md`에 따로 적고, 고칠 때마다 세 군데를 고치게 됩니다. 한쪽에만 말해 둔 사정은 다른 쪽이 모릅니다. 그래서 규칙 파일 하나를 모두가 읽고, 메모 폴더 하나를 모두가 쓰게 했습니다.

그리고 Claude Code를 하루 종일 쓰면서 계속 걸리는 게 두 가지 있었습니다.

하나는 사각지대입니다. Claude가 자기가 짠 계획이나 코드를 다시 검토하면, 짤 때 놓친 걸 검토할 때도 비슷하게 놓칩니다. 다른 회사에서 다르게 학습한 모델은 다른 걸 놓칩니다. Antigravity의 Gemini는 긴 파일을 통째로 읽어서 두 번째 검토자로 쓰기 좋았습니다.

다른 하나는 한도입니다. 3천 줄짜리 로그 읽기, 뻔한 테스트 코드 같은 일에 Claude 한도가 많이 샜습니다. 이런 건 Antigravity나 OpenCode가 각자 한도로 해도 됩니다.

연결 자체는 금방 했는데, 쓰다 보니 두 가지가 걸렸습니다.

1. 맡기는 데도 비용이 듭니다. 상대가 맥락을 다시 읽고, 새 대화방을 여는 데 1분쯤 걸리고, Claude는 지시를 쓰고 결과를 확인해야 합니다. 어떤 위임은 아끼는 것보다 쓰는 게 많았는데, 그게 어느 건지 알 방법이 없었습니다.
2. 모델 이름을 설정에 박아 두니 새 모델이 나올 때마다 손으로 고쳐야 했습니다.

| | 그냥 쓰면 | Polycrew |
|---|---|---|
| 규칙 | AI마다 따로 적고 따로 고침 | 파일 하나를 모두가 읽음 |
| 기억 | 한 AI에게 말한 건 그 AI만 앎 | 메모 폴더 하나를 모두가 읽고 씀 |
| 새 모델 출시 | 설정을 손으로 수정 | 토큰 없이 감지, Claude가 갈아타고 알려 줌 |
| Claude가 짠 걸 검토 | Claude가 자기 걸 다시 봄 | 다른 회사 모델이 계획·diff를 검토, Claude가 지적마다 확인 |
| 넘긴 게 쓸 만했나 | 모름 | 작업마다 `ok`/`fixed`/`redo` 평가와 걸린 시간 |
| 상대 한도 부족 | 오류가 나야 앎 | 보내기 전에 이유와 함께 거절 |
| 오래 걸리는 작업 | 고정 시간에 강제 종료 | 활동이 한동안 없을 때만 중단 |
| 상대가 뭘 하는지 | 기다리는 수밖에 | 생각·파일·명령·계획을 실시간으로 |

제 기록(2026-11-24부터, 설치 확인용 시험 6건 제외)에는 넘긴 일 35건이 있습니다. Claude가 평가한 22건 중 그대로 쓴 게 14건, 고쳐서 쓴 게 6건, 다시 시킨 게 2건(둘 다 10분 시간 초과)입니다. 그중 한 리뷰에서는 Claude가 짠 diff에서 Gemini가 실제 결함 14개를 찾았고(오래된 클로저, 비동기 초기화 경쟁 상태 등) 거의 다 반영했습니다. 물론 틀릴 때도 있습니다. 없는 디코딩 버그를 지적한 적도 있고, 같은 문제의 변형을 놓친 적도 있습니다. 그래서 그대로 적용하지 않고 Claude가 지적마다 확인한 뒤 평가합니다.

토큰은 앞에 내세우지 않습니다. 다른 AI가 알려 주는 대화 크기 말고는 글자 수로 셈한 추정이라서, 상황판의 '한도와 기록'에만 추정치로 둡니다. 한 사람의 기록이라 벤치마크도 아닙니다.

## 기능

- **규칙 파일 하나.** 규칙은 `~/.agents/AGENTS.md` 한 파일에 씁니다(`sharing.source`로 바꿀 수 있음). AI마다 그 파일을 읽는 방식대로 연결합니다.
  - Claude Code: `~/.claude/CLAUDE.md` 맨 위에 `@~/.agents/AGENTS.md` 한 줄. 나머지는 Claude에게만 줄 내용으로 그대로 둡니다. Claude Code 2.1.277부터는 프로젝트 폴더의 AGENTS.md를 바로 읽지만, 그 폴더에 CLAUDE.md가 없을 때만 읽습니다. 모든 프로젝트에 쓰이는 사용자 지침은 여전히 `~/.claude/CLAUDE.md` 하나여서 이 한 줄로 연결합니다. 이 파일이 없으면 새로 만들지 먼저 물어봅니다. 프로젝트에 CLAUDE.md와 AGENTS.md가 둘 다 있으면 Claude는 CLAUDE.md만 읽기 때문에, 세션을 시작할 때 그 사실을 알려 줍니다.
  - Antigravity: 규칙 폴더에 공용 파일로 가는 링크. `GEMINI.md`는 Antigravity에게만 줄 내용으로 그대로 둡니다.
  - Codex: `~/.codex/AGENTS.md`가 공용 파일로 가는 링크.
  - OpenCode: `~/.config/opencode/AGENTS.md`. 무료 모델은 받은 내용을 보관할 수 있어서 직접 고를 때만 연결합니다. 이 파일이 없으면 OpenCode는 `~/.claude/CLAUDE.md`를 대신 읽는데, 거기 있는 `@` 줄은 글자 그대로 읽어서 공용 규칙은 받지 못합니다. (Polycrew가 OpenCode에게 일을 넘길 때는 이 대신 읽기를 꺼 둡니다.)

  이미 연결해 둔 구조(위의 `@` 줄이나 공용 파일로 가는 링크)는 알아보고 그대로 둡니다. 자기 지침이 따로 있는 파일은 직접 바꾸라고 하기 전에는 건드리지 않습니다. Windows에서 링크를 만들 수 없으면(개발자 모드가 꺼져 있을 때) 복사본을 두고, 한쪽을 고치면 다른 쪽에 옮깁니다. 두 쪽을 동시에 다르게 고치면 덮어쓰지 않고 알려 줍니다.
- **기억 폴더 하나.** 사용자와 프로젝트에 관한 메모를 한 폴더에 두고, 모든 AI가 `crew_memory`로 읽고 씁니다. 두 AI가 서로의 수정을 덮어쓰지 않게 확인합니다. 이미 쓰는 메모 폴더를 지정해도 됩니다(`sharing.memory_dir`). 세션을 시작하면 같은 프로젝트에서 다른 AI와 최근에 나눈 대화 목록도 보이고, `crew_history`로 그 대화를 읽을 수 있습니다. 모두 직접 켜기 전에는 꺼져 있습니다.
- **Claude Code로도, Antigravity로도, Codex로도 지휘합니다.** 서로가 서로의 피어입니다. Antigravity는 Claude Code에게 리뷰나 꼼꼼한 수정을 맡기고(Claude 요금제로 백그라운드 실행), Claude Code는 Gemini에게 묻고, 둘 다 OpenAI의 Codex CLI에게도 맡길 수 있습니다(ChatGPT 요금제로 백그라운드 실행). Codex가 지휘하면서 나머지에게 일을 넘길 수도 있습니다. OpenCode 무료 모델은 누구의 잡일이든 받습니다. 자기 자신은 피어 목록에 뜨지 않습니다.
- **다른 회사 모델의 두 번째 의견.** Claude가 자기 계획이나 diff를 Gemini 같은 피어에게 독립 검토로 보내고, 지적을 코드와 맞춰 본 뒤 맞는 것만 반영합니다. 평가가 쌓이면 어떤 일에 두 번째 의견이 값을 하는지 보입니다.
- **모델 추적과 자동 교체.** 약 20시간마다 `agy models`, `opencode models`, 공개 점수를 비교합니다. 모델 토큰은 쓰지 않습니다. 다음 세션이 시작될 때 Claude가 바뀐 점을 보고, 더 나은 모델이 있으면 `crew_config`로 `light`/`std`/`deep` 배정을 옮깁니다. `auto`·`ask`·`off` 중에서 고를 수 있습니다.
- **넘긴 일 기록.** 작업마다 결과 평가(`ok`/`fixed`/`redo`)와 걸린 시간을 남깁니다. 토큰은 추정치로 따로 둡니다. 손해 보는 유형의 작업은 더 맡기지 말라고 알려 줍니다.
- **한도 기준.** Antigravity의 5시간·주간 잔량이 정한 값보다 적거나, 하루 상한을 켜 두었을 때 그 수를 넘으면 위임을 거절합니다(상한은 기본으로 꺼져 있습니다). 계정 정지 오류가 나면 바로 멈춥니다.
- **실시간 대시보드.** 규칙과 기억이 어떻게 연결됐는지, 작업별 생각·도구 호출·파일·명령·계획·응답과 한도를 보여 줍니다. 영어와 한국어로 쓸 수 있습니다.
- **이어지는 대화.** 같은 `label`을 쓰면 같은 대화가 이어져서 맥락을 다시 보내지 않아도 됩니다.
- **범위가 정해진 편집 작업.** `edit=true`에는 작업 폴더 안의 `scope`가 꼭 필요합니다. 작업이 끝날 때까지 그 경로는 Claude도 못 건드리게 잠깁니다.
- **사람도 AI도 바꿀 수 있는 설정.** 조정할 수 있는 값은 모두 설명과 검증이 붙은 키 하나씩입니다. Claude에게 말하거나, 대시보드나 CLI로 바꿉니다.
- **안전장치.**
  - 읽기 전용 작업은 쓰기와 인터프리터 실행이 막혀 있습니다.
  - 비밀값과 에이전트 설정 폴더에는 접근하지 못합니다.
  - 피어 프로세스에는 API 키가 넘어가지 않습니다.
  - 로컬 데몬은 토큰을 받기 전에 자기가 진짜임을 증명합니다.

## 설치

Python 3.11 이상과 `claude`, `agy`, `codex`, `opencode` 중 두 개 이상이 필요합니다. Antigravity와 OpenCode 무료 모델만 있어도 됩니다. pip로 따로 설치할 패키지는 없습니다.

```bash
git clone https://github.com/hyeok-yoo/polycrew
cd polycrew
python3 polycrew_entry.py install      # Windows: python polycrew_entry.py install
python3 polycrew_entry.py doctor
```

`doctor`에서 `[OK]`가 나오면 `python3 polycrew_entry.py dashboard`로 대시보드를 여십시오. 처음 열면 이 PC에서 찾은 AI와 규칙 파일을 어떻게 연결할지 한 화면에 보여 주고, "이렇게 연결하기"를 누르면 끝납니다. 하나씩 고르고 싶으면 "직접 고르기"를 누르면 됩니다. 누르기 전에는 아무것도 공유하지 않습니다(터미널에서는 `setup`이 같은 내용을 묻습니다). 그 뒤 첫 화면은 지금 잘 돌아가는지, 규칙과 기억이 어떻게 연결됐는지, 오늘 다른 AI가 무엇을 했는지만 보여 주고, 대화와 한도와 기록은 "자세히"에 있습니다. 그다음 Claude Code나 Antigravity 세션을 새로 열고 큰 일을 시켜 보십시오.

- `install`은 건드리는 설정 파일을 모두 백업하고, 읽을 수 없는 파일은 손대지 않습니다. `install --remove`로 되돌립니다.
- `autostart`는 로그인할 때 데몬을 띄웁니다. Windows 시작프로그램, macOS LaunchAgent, Linux XDG를 씁니다.
- `shortcut`은 대시보드 바로가기를 만듭니다.
- Codex: `codex`가 깔려 있으면 `install`이 `~/.codex/config.toml`에도 Polycrew를 등록해서 Codex가 지휘할 수 있습니다. `codex exec`는 허락을 기다리는 도구 호출을 거절하기 때문에, Polycrew 도구는 매번 묻지 않고 실행되게 등록합니다(`default_tools_approval_mode = "approve"`). 매번 묻게 하려면 그 파일에서 `"prompt"`로 바꾸십시오. 피어로 쓸 때는 Codex에 로그인만 되어 있으면 됩니다. 새로 설치하면 바로 켜지고, 이미 `policy.json`이 있다면 대시보드 설정이나 `config set peers.enabled ...`로 `codex`를 추가하십시오.
- 규칙 파일: `sync plan`이 무엇을 바꿀지 보여 주기만 하고, `sync apply`가 그대로 연결합니다. 자기 지침이 있는 파일을 바꾸려면 `--replace codex`처럼 적고, `~/.claude/CLAUDE.md`가 없을 때 연결 한 줄만 든 파일을 만들려면 `--create-claude-md`를 붙입니다. 바꾸는 파일은 모두 `~/.polycrew/shared/backups/`에 먼저 백업합니다. 0.2 이전에 쓰던 `~/.polycrew/shared/instructions.md`는 연결할 때 백업 폴더로 옮겨지고, 그전까지는 아무 파일도 고치지 않습니다.
- 공용 메모리와 대화 기록: `config set sharing.memory true`, `config set sharing.history true`. `sharing.memory_dir`로 이미 쓰는 메모 폴더를 지정할 수 있습니다.

## 쓰는 예

**큰 파일 읽기 맡기기.** Claude Code에서:

> logs 폴더 Gemini한테 읽혀서 어젯밤 작업이 왜 실패했는지 알려 줘

Claude가 `crew_ask`로 넘깁니다. Gemini가 자기 한도로 읽고 결론만 돌려줍니다. 대시보드에 Gemini가 읽은 양과 Claude 사용량이 뜨고, Claude가 결과를 평가합니다.

**규칙을 말로 정하기.**

> Gemini 5시간 한도가 30% 넘게 남았을 때만 맡기고, 20분 동안 아무 반응 없을 때만 끊어

Claude가 아래 두 명령을 실행합니다.

```
crew_config set gates.gemini_min_5h_pct 30
crew_config set limits.idle_timeout_min 20
```

범위를 벗어난 값은 거절되고, 어떤 값이 되는지 함께 알려 줍니다.

**새 모델이 나왔을 때.** 다음 세션이 한 줄로 시작합니다. Claude가 새 모델의 점수와 계열을 지금 배정과 비교하고, 더 나으면 `crew_config set gemini.std <새 모델>`을 실행한 뒤 무엇을 바꿨는지 알려 줍니다.

## 구조

```mermaid
flowchart LR
  C["지휘: Claude Code 또는 Antigravity"] -->|"MCP 도구"| D["Polycrew 데몬, 127.0.0.1"]
  D -->|"claude -p, 백그라운드"| CP["피어로 쓰는 Claude Code"]
  D -->|"codex exec, 백그라운드"| CX["피어로 쓰는 Codex CLI"]
  D -->|"ACP over stdio"| A["agy acp (Antigravity)"]
  D -->|"로컬 HTTP"| O["opencode serve"]
  A -->|"생각, 도구, 응답"| D
  O -->|"생각, 도구, 응답"| D
  D --> UI["대시보드"]
  K["수집기, 약 20시간마다, 토큰 0"] -->|"모델 목록, 한도, 점수"| D
  D -->|"세션 시작 때 변경 알림"| C
  C -->|"crew_config"| D
  H["PreToolUse 가드 훅"] -.->|"피어 도구 호출마다 검사"| A
```

- **실행 방식.** 피어는 공식 실행 환경으로만 돕니다. Antigravity는 `agy acp`(Agent Client Protocol), Claude Code는 `claude -p`, Codex는 `codex exec`, OpenCode는 `opencode serve`입니다. 자격증명을 빼서 쓰지 않습니다.
- **가드 훅.** 피어가 도구를 부를 때마다 `PreToolUse` 훅이 검사합니다. 읽기 작업은 읽기만, 편집 작업은 `scope` 안에서만 쓸 수 있고, 보호 경로는 어느 쪽이든 거절합니다.
- **편집 작업의 명령 실행.** Antigravity가 스스로 허락을 구하는 명령은 기본값으로 거절합니다(`security.agy_edit_commands = harness`). agy 자체 정책이 묻지 않고 실행하는 명령만 통과합니다.
- **Codex는 자체 샌드박스 안에서 돕니다.** 읽기 작업은 Codex의 `read-only` 샌드박스, 편집 작업은 작업 폴더에만 쓸 수 있고 네트워크가 막힌 `workspace-write` 샌드박스로 실행합니다. 그 위에 Polycrew 가드가 Codex 훅으로 붙습니다. 편집 작업에서도 셸은 읽기 명령만 되고, 파일 수정(`apply_patch`)은 `scope` 안에서만 되며, 보호 경로는 거절합니다. 이때 내 Codex 설정, MCP 서버, 플러그인, ChatGPT 앱, 웹 검색은 불러오지 않습니다.
- **저장 위치.** 데이터는 전부 `~/.polycrew`에 있습니다(SQLite, 로그, `policy.json`). 비밀값은 소유자만 읽을 수 있게 저장하고, 저장되는 결과에서는 가립니다.

### MCP 도구

| 도구 | 하는 일 |
|---|---|
| `crew_ask` | `gemini`, `claude`, `codex`, `opencode`, `agy-claude`에게 레벨을 정해 일을 맡김 |
| `crew_wait` | 작업 결과 받기 |
| `crew_rate` | 결과가 쓸 만했는지 기록(배정 판단에 쓰임) |
| `crew_status` | 작업, 한도, 성적표, 토큰 기록 |
| `crew_registry` | 감지된 모델 변경과 판단에 필요한 정보 |
| `crew_config` | 설정 읽기·바꾸기 |
| `crew_sync` | 규칙 파일 연결 상태, 연결하면 바뀔 것 미리 보기, 복사본 맞추기와 충돌 시 유지할 쪽 선택 |
| `crew_memory` | 공용 메모 목록·읽기·검색·쓰기·삭제 |
| `crew_history` | 다른 에이전트와의 최근 대화 목록, 대화 읽기 |

## 자주 묻는 것

**Antigravity(와 OpenCode)만 쓰는데 써도 되나요?**
됩니다. `install`이 Antigravity에도 Polycrew를 등록하므로 Antigravity가 지휘합니다. 잡일은 OpenCode 무료 모델에, Claude Code가 있으면 Claude에게도 넘깁니다. 공용 지침, 모델 추적, 한도 차단, 대시보드는 똑같이 동작합니다.

**Antigravity 약관상 괜찮나요?**
네. 2026년 12월에 바뀐 약관은 수정하지 않은 하네스를 ACP로 감싸 쓰거나 다른 에이전트의 하위 에이전트로 부르는 걸 명시적으로 허용합니다. Polycrew는 공식 실행 환경 밖에서 자격증명을 쓰지 않고, 모델만 중계하는 프록시로 쓰지 않으며, 이용권을 여러 사람이 나눠 쓰지 않습니다. 약관은 바뀔 수 있으니 직접 한번 확인해 주십시오.

**Codex를 이렇게 돌려도 되나요?**
OpenAI의 Codex 문서는 스크립트에서 쓰는 `codex exec`를 안내하면서, 기본으로 저장된 CLI 로그인을 그대로 쓴다고 적고 있습니다. CI 같은 자동화에는 API 키를 권하지만, 요금제 한도로 쓰고 싶은 사람을 위해 ChatGPT 로그인 방식도 함께 안내합니다. Polycrew는 수정하지 않은 공식 `codex`를 내 PC, 내 로그인으로, 나 혼자 쓰도록 실행합니다. Codex 자격증명은 읽지 않습니다(`~/.codex`는 보호 경로). 로그인 하나를 여러 사람이 나눠 쓰지는 마십시오. 약관은 바뀔 수 있으니 직접 한번 확인해 주십시오.

**Codex 피어는 얼마나 안전한가요?**
쓰기를 확실히 막는 벽은 Codex의 OS 샌드박스입니다. 읽기 작업은 아예 쓸 수 없고, 편집 작업은 작업 폴더 밖에 쓸 수 없습니다. 그보다 세밀한 규칙(`scope` 안만, 비밀 파일 금지)은 Codex 훅으로 붙는 Polycrew 가드가 맡는데, OpenAI도 훅을 완전한 차단 장치가 아니라 보조 안전장치로 설명합니다. 샌드박스는 디스크의 다른 파일을 읽는 것까지 막지는 않습니다. 가드가 보호 폴더를 가리키는 명령을 거절하지만, 이건 명령 글자를 보고 판단하는 방식입니다. Windows에서는 Codex의 MXC 샌드박스를 먼저 쓰고, 안 되면 `unelevated`(관리자 설정 불필요, 네트워크 격리는 약함)로 내려갑니다. Codex의 관리자 설정을 마쳤다면 `security.codex_windows_sandbox`를 `elevated`로 바꾸십시오. 작업이 끝날 때마다 가드가 실제로 돌았는지 확인하고, Codex가 가드 없이 도구를 썼으면 오류로 알립니다.

**Claude Code 서브에이전트로 하면 되지 않나요?**
서브에이전트는 Claude 한도를 씁니다. 이건 일을 다른 한도로 넘기고, 넘긴 게 이득이었는지 기록합니다.

**코드가 밖으로 나가나요?**
이미 쓰고 계신 피어(Antigravity, Claude Code, Codex, OpenCode)를 통해서만, 그쪽 약관대로 나갑니다. Polycrew 자체는 `127.0.0.1`하고만 통신합니다. 선택 기능인 Artificial Analysis 점수 조회는 코드 없이 공개 점수만 받아 옵니다. 공용 지침·메모리·대화 기록은 켜 둔 에이전트에게만 가고, 에이전트가 읽은 뒤에는 그 회사 약관을 따릅니다. 공유 범위는 에이전트가 스스로 넓힐 수 없습니다. `sharing.*`, `security.*` 설정은 대시보드나 명령줄에서만 바뀝니다.

**맥에서 되나요?**
CI에서 macOS(arm64·인텔), Windows, Linux로 테스트를 돌립니다. 저는 매일 Windows에서 씁니다. 맥에서 `doctor` 결과가 이상하면 이슈로 알려 주십시오.

**샌드박스인가요?**
아닙니다. 읽은 내용 때문에 프롬프트 인젝션을 당할 수 있는, 반쯤 믿는 상대를 막는 가드입니다. 믿을 수 없는 코드는 VM에서 돌리십시오.

**agent-relay라는 이름일 때 설치했습니다.**
최신 코드를 받고 새 `polycrew_entry.py`로 `install`을 다시 실행하세요. `~/.agent-relay`가 `~/.polycrew`로 옮겨지고, 예전 `relay` MCP 등록과 훅이 바뀌며, MCP 도구 이름은 `crew_*`(`crew_ask`, `crew_memory` 등)가 됩니다. 그다음 Claude Code와 Antigravity를 다시 시작하세요.

## 후원

한도를 아끼는 데 도움이 됐다면 별 하나 눌러 주십시오. 다른 사람이 찾기 쉬워집니다.

- [GitHub Sponsors로 후원](https://github.com/sponsors/hyeok-yoo): 월 $10 후원자는 이 README에 이름을 올립니다.
- [이슈](https://github.com/hyeok-yoo/polycrew/issues): 버그, 질문, 상업용 라이선스 문의

## 라이선스

[PolyForm Noncommercial 1.0.0](LICENSE)

- 개인 용도, 연구, 취미 프로젝트, 비영리 단체는 무료로 쓰고 같은 조건으로 고쳐 배포할 수 있습니다.
- 다음과 같은 상업적 이용은 허용되지 않습니다.
  - 판매
  - 유료 제품·서비스에 포함
  - 영리 회사 안에서 사용
- 상업적으로 쓰려면 이슈로 문의해 주십시오.
- 그래서 OSI 오픈소스가 아니라 소스 공개(source-available) 프로젝트입니다.

---

<p align="center">
만든 사람 <a href="https://github.com/hyeok-yoo">Hyeok Yoo</a> · Google, Anthropic, OpenAI, OpenCode, Artificial Analysis와 관계없는 개인 프로젝트입니다.<br>
모델 점수는 본인 무료 키로 <a href="https://artificialanalysis.ai">Artificial Analysis</a> API에서 받아 옵니다. 데모 화면은 예시 데이터이고, 배너의 대화는 실제 작업 1건의 기록입니다.
</p>
