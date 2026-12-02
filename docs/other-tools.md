# 다른 LLM 도구 (Codex, Pi)

Claude Code가 아닌 LLM 도구를 쓰는 팀원도 같은 위키를 쓴다. 팀 투표(2026-11-26, 11명, 복수 선택)에서 Claude Code 9명, Codex 5명, Pi 2명이 나와 Codex와 Pi를 지원한다. 사용법은 [README.md Codex와 Pi](../README.md#codex와-pi)에 있다.

## 진입점

- 위키 운영 규칙의 진입점은 `AGENTS.md`다. Codex, Pi, Gemini CLI, Cursor, GitHub Copilot 등이 읽는 파일이다.
- `CLAUDE.md`에는 `@AGENTS.md` 한 줄만 둔다. Claude Code는 `CLAUDE.md`가 있으면 `AGENTS.md`를 따로 읽지 않는다.
- 스킬은 공개 형식인 SKILL.md로 쓴다. Claude Code는 플러그인에서, Codex와 Pi는 `~/.agents/skills/`에서 읽는다([Codex 스킬 문서](https://learn.chatgpt.com/docs/build-skills), [Pi 스킬 문서](https://github.com/badlogic/pi-mono/blob/main/packages/coding-agent/docs/skills.md)).

## 공용 스킬

[`agents/skills/`](../agents/skills/)의 `gguk-ask`, `gguk-ingest`, `gguk-proposal`, `gguk-doctor`는 Claude Code의 `ask`, `ingest`, `proposal`, `doctor`와 같은 파일을 읽는다 ([규칙 주입](plugin.md#규칙-주입)).

- **`` !`명령` `` 주입은 Claude Code 전용이다.** 공용 스킬은 "가장 먼저 이 명령을 실행해 출력된 규칙을 따른다"는 지시와 명령을 적는다. 명령은 작업 공간을 정한 뒤 위키 clone의 `plugin/scripts/wiki-show.sh`를 불러, fetch와 오류 안내를 Claude Code와 같은 스크립트로 처리한다.
- **스킬 폴더 기준 상대 경로로 스크립트를 부르지 않는다.** Windows에서는 링크 대신 복사본이 설치되어 상대 경로가 위키 clone을 가리키지 않는다.
- **이름에 `gguk-`를 붙인다.** 사용자 폴더는 모든 레포에서 읽혀 다른 스킬의 `ask`, `ingest`와 겹칠 수 있다. Pi는 이름이 겹치면 먼저 찾은 것만 쓴다.
- **레포 안 `.agents/skills/`에 두지 않는다.** 위키 레포에서 연 세션이 같은 스킬을 두 번 찾는다.
- **`allowed-tools`, `model`, `argument-hint`는 적지 않는다.** Claude Code 전용 필드다. Codex와 Pi는 각자의 승인 방식과 모델 설정을 따른다.
- 규칙은 호출마다 읽으므로 규칙이 바뀌어도 스킬을 다시 설치하지 않는다.

## 설치

- [설정 스크립트](workspace.md#설정-스크립트)가 `~/.agents/skills/<스킬>`을 위키 clone의 `agents/skills/<스킬>`에 링크한다. 작업 공간 준비 한 번으로 두 도구에 모두 설치되고, 위키 clone을 pull하면 스킬도 바뀐다.
- 같은 이름의 폴더가 이미 있으면 스크립트가 만든 것(다른 작업 공간을 가리키는 링크, 표시 파일 `.gguk-wiki`가 있는 복사본)만 바꾸고, 아니면 실패로 알린다. 사용자가 둔 스킬을 지우지 않는다.
- Codex 플러그인이나 Pi 패키지로 배포하지 않는다. 두 도구가 같이 읽는 폴더 하나로 충분하다.

## 도구별 차이

| 항목 | Claude Code | Codex | Pi |
| --- | --- | --- | --- |
| 명령 허락 | `allowed-tools` 밖은 묻는다 | 샌드박스와 승인 정책을 따른다 | 묻지 않는다 |

- Codex의 read-only 샌드박스에서는 위키 clone의 fetch가 막혀 마지막으로 받은 규칙을 읽는다(2026-11-26 확인). 스크립트가 0으로 끝나 조회는 계속된다.
- Pi는 명령마다 허락을 묻지 않는다. 그래서 `gguk-ingest`, `gguk-proposal`, `gguk-doctor`에 push와 PR·이슈 생성은 확인 뒤에만 한다고 다시 적는다.

## 확인한 범위

| 도구 | 확인 |
| --- | --- |
| Codex (`codex-cli 0.169.0`, macOS) | `$gguk-ask`가 잡히고 규칙을 읽는다. `$gguk-ingest`가 규칙을 읽는다. ingest의 PR 흐름은 확인하지 않았다 |
| Pi | 확인하지 않았다 |
| Windows (Git Bash) | 복사본 설치를 확인하지 않았다 |

남은 확인은 [로드맵](roadmap.md#남은-일)에 있다.

## 지원 기준

`AGENTS.md`와 `procedures/`를 읽고 셸 명령(`git`, `gh`)을 실행할 수 있는 에이전트형 도구를 지원한다.

- 다른 도구는 쓰는 팀원이 나오면 확인한다. `~/.agents/skills/`를 읽으면 공용 스킬을 그대로 쓰고, 아니면 그 도구가 읽는 폴더에 링크를 더한다.
- 웹 채팅 도구(ChatGPT, Gemini, Claude 웹앱 등)는 로컬 clone을 읽거나 `gh`를 실행할 수 없어 지원하지 않는다. 지원하려면 MCP 서버가 필요하다.
- 에이전트형 도구를 쓸 수 없는 팀원은 설치 안내 때 알린다.
