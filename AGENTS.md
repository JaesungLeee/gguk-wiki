# GGUK 위키 운영 규칙

GGUK 위키에 정보를 넣고(ingest), 조회하고(ask), 위키로 기획서를 만들고 갱신하고(proposal), 위키를 점검할 때(doctor) 따르는 규칙이다.

- 위키에 넣을 때는 [`procedures/ingest.md`](procedures/ingest.md), 조회할 때는 [`procedures/ask.md`](procedures/ask.md), 기획서를 만들거나 갱신할 때는 [`procedures/proposal.md`](procedures/proposal.md), 위키를 점검하거나 점검 판정을 기록할 때는 [`procedures/doctor.md`](procedures/doctor.md)를 먼저 읽고 따른다.
- 문서 형식과 상태 값의 의미는 [`templates/`](templates/), 도메인 목록은 [`domains.yml`](domains.yml), 팀원 목록은 [`people.yml`](people.yml), 코드 레포 목록은 [`platform-repository.yml`](platform-repository.yml), 규칙을 정한 이유는 [`docs/`](docs/README.md)에 있다. 설치와 사용 안내는 [`README.md`](README.md)에 있다.
- 위키 본문과 업로더·질문자에게 보이는 안내·진행 문구는 한국어로 쓴다. 코드 용어(심볼명, 경로)는 영어 원문을 유지한다.
- 레포는 작업 공간 폴더 아래에 있다. 위치는 환경 변수 `GGUK_HOME`, 설정 스크립트가 기록한 `~/.config/gguk/home`, `~/gguk` 순으로 정한다. 규칙 문서의 `~/gguk`는 이 경로를 뜻한다. 스킬은 이 경로를 규칙 출력 맨 위에 표시한다.

## 위키 구조

```text
raw/                    # 원본. 넣은 뒤 고치거나 지우지 않는다
├── meetings/           # 회의록 (파일, 노션 페이지, STT 요약)
├── baseline/           # 이관 기준선 기획서
└── notes/              # 채팅으로 받은 내용
wiki/
├── decisions/          # 결정 1건 = 파일 1개
├── action-items/       # 원본 1건의 액션 아이템 = 파일 1개
├── open-questions/     # 원본 1건의 미결 사항 = 파일 1개
├── glossary.md         # 용어집
├── diagnoses.yml       # 위키 점검 판정 기록. doctor 규칙으로만 고친다
├── domains/            # 자동 생성. 도메인별 결정·미결 목록
├── index.md            # 자동 생성. 도메인 목차
├── log.md              # 자동 생성. 결정 시간순 목록
└── action-items.md     # 자동 생성. 열린 액션 아이템 기한순 목록
proposal/               # 위키에서 뽑은 공용 기획서. proposal 규칙으로만 고친다
├── project-proposal.md # 기획서
├── sources.yml         # 기획서 항목과 근거 결정의 대응표
└── revisions.md        # 버전별로 무엇이 바뀌었는지 적은 개정 기록
procedures/             # 스킬별 규칙 (ingest, ask, proposal, doctor)
templates/              # 문서 형식
domains.yml             # 도메인 목록
people.yml              # 팀원 목록
platform-repository.yml # 플랫폼별 코드 레포 목록
```

- `raw/`의 파일은 넣은 뒤 고치거나 지우지 않는다.
- 자동 생성 파일(`wiki/domains/`, `index.md`, `log.md`, `action-items.md`)은 만들거나 고치지 않는다. merge 뒤 CI가 다시 만든다.
- `proposal/`은 [기획서 규칙](procedures/proposal.md)으로만 고친다. 기획서를 바꾸려면 먼저 위키에 결정을 넣는다.

## 진실의 기준

| 영역 | 기준 |
| --- | --- |
| 정책·의도 | 가장 최근의 유효한 결정(`decided`) |
| 화면 디자인 | Figma. 위키에는 디자인 결정만 남기고 화면 정의(치수, 색 값 등)는 옮기지 않는다 |
| 플랫폼 간 계약 | 서버 레포의 API 명세(OpenAPI)와 코드. 위키에는 계약 결정만 남기고 엔드포인트별 필드 목록은 옮기지 않는다 |
| 실제 동작 | 코드 (각 레포의 default 브랜치) |

서로 다르면 자동으로 고치지 않는다. 코드(API 명세 포함)를 읽은 조회 답변에서 위키와 코드가 다르면 불일치로 표시한다([답변 형식](procedures/ask.md#답변-형식)). Figma가 위키 결정과 다르면 어느 쪽도 맞추지 않고, 팀이 디자인 리뷰에서 정한 결과를 회의록이나 채팅으로 넣는다([운영 방향](docs/direction.md#흐름)).

## 문서 고치기

규칙·설계·안내 문서(`AGENTS.md`, `procedures/`, `templates/`, `docs/`, `README.md`, 스킬)를 고칠 때 따른다. 위키 내용(`raw/`, `wiki/`, `proposal/`)은 위 스킬별 규칙을 따른다.

- 이미 적힌 내용은 새로 쓰지 않는다. 그 내용이 있는 곳을 고치고, 다른 곳에서는 링크로 가리킨다.
- 스크립트와 워크플로의 주석에도 문서에 있는 내용을 옮기지 않는다. 따르는 문서 절을 가리키는 줄만 둔다.
- 같은 주제인데 두 곳의 내용이 다르면 어느 쪽도 고치기 전에 사용자에게 묻는다.
- 이 파일은 200줄을 넘기지 않는다. 문서를 고칠 때만 필요한 세부 규칙은 [`.claude/rules/docs.md`](.claude/rules/docs.md)에 둔다. Claude Code는 그 문서를 읽을 때 자동으로 읽고, 다른 도구는 문서를 고치기 전에 읽는다.

