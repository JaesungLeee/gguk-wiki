# 작업 공간

스킬이 레포 위치를 묻지 않도록, 위키와 코드 레포를 정해진 폴더 하나(작업 공간, 기본 `~/gguk/`) 아래에 둔다. 준비 방법은 [README.md 작업 공간 준비](../README.md#작업-공간-준비)에 있다.

## 위치

- 위치를 정하는 순서는 [`AGENTS.md`](../AGENTS.md)에 있다. `~/.config/gguk/home`은 `XDG_CONFIG_HOME`을 따른다.
- 다른 위치에 두려면 그 위치에 위키를 clone하고 설정 스크립트를 실행한다. 스크립트가 위치를 기록하므로 셸 설정이나 Claude Code 설정을 고치지 않아도 된다. 환경 변수만 쓰면 셸 설정과 `~/.claude/settings.json` 두 곳을 고쳐야 하고, 데스크톱 앱이나 IDE는 셸 설정을 읽지 않을 수 있다.
- 플러그인 설정(`userConfig`)으로 폴더를 받지 않는다. 값을 저장하기 전에는 기본값이 주입 명령에 들어가지 않아 스킬 호출이 중단된다(2026-11-13 확인).
- 작업용 clone이 따로 있어도 여기에 별도로 clone한다. 세 레포를 합쳐 약 64MB라 부담이 작고, 링크로 재사용하면 Windows에서 동작이 달라진다.
- 스킬은 모두 같은 위키 clone을 쓴다. ingest, proposal, doctor(판정 기록)는 여기서 작업 브랜치를 만들지만, ask는 `origin/HEAD`를 읽어 영향을 받지 않는다 ([읽는 기준](retrieval.md#읽는-기준)).
- 레포가 없으면 스킬이 설정 스크립트 실행을 안내한다.

## 설정 스크립트

[`scripts/setup-workspace.sh`](../scripts/setup-workspace.sh)가 작업 공간을 준비한다.

| 동작 | 이유 |
| --- | --- |
| `GGUK_HOME`이 없으면 위키 clone의 상위 폴더를 작업 공간으로 쓰고 위치를 기록한다 | 위키를 clone한 곳이 곧 작업 공간이다 |
| clone할 레포를 위키 clone의 `platform-repository.yml`에서 읽는다 | 레포를 추가하거나 이름을 바꾸면 이 파일만 고친다 ([코드 레포 목록](lists.md#코드-레포-목록)) |
| `gh`가 없거나 로그인하지 않아도 안내만 한다 | 조회는 `gh` 없이 쓰고, 코드 레포가 public이라 clone에 로그인이 필요 없다 |
| Windows에서는 `core.longpaths=true`로 clone한다 | 경로가 길면 checkout이 실패한다 |
| 한 레포가 실패해도 계속하고 마지막에 레포별 상태를 요약한다 | 무엇을 다시 할지 알 수 있다 |
| 여러 번 실행해도 결과가 같다 | 레포가 늘면 다시 실행한다 |
| Codex·Pi용 스킬을 `~/.agents/skills/`에 링크한다 | [다른 LLM 도구](other-tools.md#설치) |
| bash로 쓰고 macOS 기본 bash(3.2)에서도 돈다 | 개발자 PC에 Python을 요구하지 않는다 |

- YAML 라이브러리 없이 `url:` 줄만 읽는다. 스크립트가 git만 요구하게 한다.
- 이름이 바뀐 레포는 새 이름으로 clone되고 옛 폴더는 남는다.
- 위치를 기록하지 못하면 실패로 요약하고 `GGUK_HOME` 설정을 안내한다.

## 필요 조건

| 항목 | 내용 |
| --- | --- |
| LLM 도구 | Claude Code는 Pro 이상 구독. Free 플랜은 Claude Code를 쓸 수 없다. Codex·Pi는 [다른 LLM 도구](other-tools.md) |
| git | Windows는 Git for Windows 또는 WSL. Git for Windows가 있으면 Claude Code의 Bash 도구가 Git Bash로 돌아 macOS와 같은 명령이 동작한다 |
| gh | ingest와 proposal이 PR을 만들고 형식 검사 결과를 볼 때 쓴다. 로그인(`gh auth login`)이 필요하다. 조회만 하면 필요 없다 |
| 위키 레포 write 권한 | ingest와 proposal이 작업 브랜치를 push할 때 필요하다. `team-gguk` 조직 초대를 수락해야 한다. 조회만 하면 필요 없다 |
| 노션 MCP (선택) | 노션 회의록을 MCP로 넣는 사람만. 추가 방법은 [README.md 사용법](../README.md#사용법). 노션 워크스페이스 멤버여야 하고 게스트는 연결할 수 없다 |

- 노션 MCP의 서버 이름은 `notion`으로 맞춘다. ingest 스킬의 허용 도구(`mcp__notion__notion-search`, `mcp__notion__notion-fetch`)가 이 이름을 쓴다. 이름이 다르면 매번 허락을 묻는다.
- Windows에서 노션 내보내기 파일은 짧은 경로에 푼다. 경로가 길면 압축 해제가 실패한다.
