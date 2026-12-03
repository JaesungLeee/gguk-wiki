# Claude Code 플러그인

팀원은 Claude Code 플러그인 `gguk-wiki` 하나로 위키 넣기, 위키 조회, 다른 레포 조회, 기획서 갱신, 위키 점검을 쓴다. 설치 방법은 [README.md 플러그인 설치](../README.md#플러그인-설치)에 있다. Codex·Pi는 [다른 LLM 도구](other-tools.md)를 따른다.

## 구성

| 스킬 | 역할 | 규칙 | 이유 |
| --- | --- | --- | --- |
| `ingest` | 위키에 정보 넣기 | [procedures/ingest.md](../procedures/ingest.md) | [ingest](ingest.md) |
| `ask` | 위키와 코드 레포 조회 | [procedures/ask.md](../procedures/ask.md) | [조회](retrieval.md) |
| `proposal` | 위키 결정으로 기획서 만들기와 갱신 | [procedures/proposal.md](../procedures/proposal.md) | [기획서](proposal.md) |
| `doctor` | 위키 점검 이슈 열기와 판정 기록 | [procedures/doctor.md](../procedures/doctor.md) | [위키 점검](doctor.md) |

- `ask` 스킬 설명에 "GGUK의 정책, 결정, 다른 플랫폼 구현을 물을 때" 같은 사용 조건을 적어, 명령을 치지 않아도 Claude가 필요할 때 부른다.
- 훅과 자체 MCP 서버는 넣지 않는다 ([1단계 범위](README.md#1단계-범위)).
- 노션 MCP도 넣지 않는다. 넣으면 노션을 쓰지 않는 팀원에게도 인증 안내가 뜬다. 필요한 사람만 추가한다 ([필요 조건](workspace.md#필요-조건)).

## 규칙 주입

규칙은 위키 레포의 `AGENTS.md`(공통)와 `procedures/`(스킬별)에만 적고, SKILL.md는 실행할 때 그 파일들을 주입받는다. 스킬은 주로 코드 레포에서 불리는데, 그때 위키 레포의 파일은 자동으로 읽히지 않기 때문이다.

| 스킬 | 주입하는 파일 |
| --- | --- |
| `ask` | `AGENTS.md`, `procedures/ask.md`, `platform-repository.yml` |
| `ingest` | `AGENTS.md`, `procedures/ingest.md`, `domains.yml`, `people.yml`, `platform-repository.yml`, `templates/` 4개(결정, 액션 아이템, 미결, 채팅 원본) |
| `proposal` | `AGENTS.md`, `procedures/proposal.md`, `domains.yml`, `templates/` 3개(기획서, 대응표, 개정 기록) |
| `doctor` | `AGENTS.md`, `procedures/doctor.md`, `domains.yml`, `people.yml`, `templates/diagnoses.yml` |

예: [`plugin/skills/ask/SKILL.md`](../plugin/skills/ask/SKILL.md)

**어떻게 주입하는가**

- SKILL.md의 `` !`명령` ``은 스킬 내용이 Claude에게 전달되기 전에 실행되고, 출력이 그 자리에 들어간다([Claude Code 스킬 문서](https://code.claude.com/docs/en/skills)). Claude가 읽을지 판단하지 않으므로 늘 들어간다.
- 명령은 플러그인의 [`scripts/wiki-show.sh`](../plugin/scripts/wiki-show.sh)를 부른다. 작업 공간 위치는 스크립트 안에서 정한다. 셸 변수가 든 명령은 Claude Code가 실행 전에 권한을 검사할 수 없어 스킬 호출이 중단된다. `${CLAUDE_PLUGIN_ROOT}`는 검사 전에 실제 경로로 바뀌어 통과한다(2026-11-13 확인).
- 스크립트는 읽기 전에 위키 clone을 fetch하고 `origin/HEAD`를 읽는다. 마지막 fetch 뒤에 바뀐 규칙도 바로 쓰고, 위키 clone이 ingest 작업 브랜치에 있어도 영향이 없다. 오프라인이면 마지막으로 받은 상태를 읽는다. 주입 맨 위에 기준 커밋과 fetch 결과를 표시한다.
- clone, `origin/HEAD`, 규칙 파일이 없으면 `[GGUK 위키 규칙을 읽지 못함]`과 해결 방법을 출력하고 0으로 끝낸다. 0이 아닌 코드로 끝나면 Claude Code가 스킬 호출을 중단하고 오류만 보여 줘 안내가 전달되지 않는다(2026-11-13 확인). SKILL.md 본문은 이 줄을 보면 안내만 전하고 멈춘다.

**무엇을 주입하는가**

- 규칙을 스킬별로 나눠 주입량을 줄인다. 한 파일이면 ask도 필요 없는 ingest 규칙까지 받는다.
- ask는 `domains.yml`을 주입하지 않는다. 조회가 처음 읽는 `wiki/index.md`에 도메인 이름과 범위가 있다.
- ask와 ingest는 `platform-repository.yml`을 주입한다. 코드 조회와 용어집 반영에서 레포를 찾는다. 규칙에 레포 이름을 적지 않아 목록 없이는 레포를 찾지 못한다. proposal은 코드 레포를 읽지 않는다.
- proposal은 `people.yml`을 주입하지 않는다. 기획서에 사람 이름을 쓰지 않는다.
- doctor는 `people.yml`을 주입한다. 판정한 사람을 GitHub 아이디로 찾는다. 결정, 미결, 원본은 규칙대로 읽어 주입하지 않는다. 범위에 따라 읽는 양이 크게 다르다.
- 상황에 맞는 파일만 LLM이 골라 읽게 하지 않는다. 읽지 않고 넘어가면 규칙이 빠지고, STT 공유 URL 공개처럼 되돌릴 수 없는 실수가 생긴다.

**규칙을 두지 않는 곳**

- SKILL.md 본문: 플러그인을 업데이트해야 바뀌어 팀원마다 다른 규칙을 쓸 수 있다.
- `.claude/rules/`: `paths`가 없는 규칙은 그 레포 세션마다, `paths`가 있는 규칙은 일치하는 파일을 읽을 때만 로드된다([Claude Code 메모리 문서](https://code.claude.com/docs/en/memory)). 코드 레포에서 부른 스킬에는 적용되지 않고, 작업 폴더를 읽으며, 다른 LLM 도구는 읽지 못한다.
- 단, 위키 레포에서 문서를 고칠 때의 규칙(위키 유지보수용)은 [`.claude/rules/docs.md`](../.claude/rules/docs.md)에 둔다. 위키 레포 세션에서 지금 고치는 파일에 적용하는 규칙이라 위 제약이 걸리지 않고, 매번 주입되는 `AGENTS.md`가 길어지지 않는다. 다른 도구를 위해 `AGENTS.md`에 요약과 경로를 둔다.

## 허용 도구

스킬이 실행 중일 때 묻지 않고 허용하는 도구(`allowed-tools`)는 아래만 적는다.

| 스킬 | 허용 도구 | 이유 |
| --- | --- | --- |
| `ask` | 주입 스크립트, `git -C <레포>`의 `fetch`, `remote set-head`, `grep`, `show`, `log`, `rev-parse`, `ls-tree` | 조회 한 번에 여러 번 허락을 묻지 않게 한다. `checkout`, `push` 같은 쓰기 명령은 허용하지 않는다 |
| `ingest` | 주입 스크립트, 노션 MCP의 `notion-search`, `notion-fetch` | 노션을 읽기만 한다 |
| `proposal` | 주입 스크립트 | — |
| `doctor` | 주입 스크립트, `ask`와 같은 읽기 `git` 명령, `gh api -X GET`, `gh issue view` | 점검 한 번에 결정과 원본을 많이 읽는다. 이슈를 읽기만 한다. `gh api`는 `-X GET`으로 시작할 때만 허용해 이슈를 여는 호출은 묻는다 |

- 주입 스크립트는 허용하지 않으면 스킬 호출이 중단된다.
- ingest, proposal, doctor의 브랜치 생성, 커밋, `gh pr create`와 doctor의 이슈 열기·닫기(`gh api`), `gh issue edit`는 허용하지 않는다. 실행한 사람이 매번 확인한다.

## 설치와 배포

- `gguk-wiki` 레포를 플러그인 마켓플레이스로 쓴다. 마켓플레이스 정의는 `.claude-plugin/marketplace.json`, 플러그인은 `plugin/`에 있다.
- 팀원은 각자 사용자 범위(`--scope user`)로 한 번 설치한다. 코드 레포와 위키 레포 어디서든 스킬을 부를 수 있다.
- 코드 레포 3곳과 위키 레포의 `.claude/settings.json`에 마켓플레이스와 플러그인만 등록한다([위키 레포의 설정](../.claude/settings.json)). 폴더를 신뢰한 팀원에게 마켓플레이스가 등록되고 자동 업데이트가 켜진다. 등록만으로는 설치되지 않아 각자 설치해야 한다.
- 위키 레포가 public이라 인증 없이 설치된다. GitHub SSH 키가 없으면 `CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1`이 필요하다. 세션 안 `/plugin` 설치와 플러그인 업데이트는 SSH 실패 시 HTTPS로 바꾸지 않는다.

**버전과 업데이트**

- `version`을 적지 않는다. 버전은 레포의 커밋 SHA가 되고, 자동 업데이트로 새 커밋을 받는다. 버전을 적으면 고칠 때마다 올려야 하고, 잊으면 아무에게도 전달되지 않는다.
- 서드파티 마켓플레이스는 자동 업데이트가 기본으로 꺼져 있어 `autoUpdate: true`로 켠다. 자동 업데이트는 이 설정을 등록한 레포에서 연 세션에서 돈다.
- 플러그인 밖의 커밋(ingest merge, CI 재생성)도 버전을 바꿔 merge마다 업데이트 알림이 뜬다. 규칙은 호출마다 fetch해 주입하므로 업데이트를 미뤄도 규칙은 최신이다.
