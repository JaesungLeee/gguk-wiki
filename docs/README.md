# GGUK LLM 위키 설계

GGUK 프로젝트의 기획, 의사결정, 회의록을 LLM이 관리하는 위키로 모아 최신 상태로 유지하고, 팀원이 필요할 때 찾아 쓰게 한다.

이 폴더는 규칙을 **왜** 그렇게 정했는지 설명한다. 규칙 자체는 레포의 실행 파일([레포 구성](../README.md#레포-구성))에 있고, 이 폴더는 그 파일을 링크로 가리킨다.

## 프로젝트

| 항목 | 내용 |
| --- | --- |
| 참여 인력 | 12명: 디자이너 2, 백엔드 4, Android 3, iOS 3 ([`people.yml`](../people.yml)) |
| 코드 저장소 | 서버, Android, iOS 3개. 모두 public ([`platform-repository.yml`](../platform-repository.yml)) |
| 위키 저장소 | `JaesungLeee/gguk-wiki`. public ([공개 범위](public-scope.md)) |
| 기획서 | 위키에서 뽑는 공용 기획서 하나. 따로 기획자는 없다 ([기획서](proposal.md)) |
| 디자인 | Figma. 위키에는 디자인 결정만 둔다 ([진실의 기준](data-model.md#진실의-기준)) |
| 협업 채널 | 디스코드. ingest·기획서 PR과 위키 점검 이슈가 열리면 알림만 보낸다 ([PR 알림](ci.md#pr-알림), [위키 점검](ci.md#위키-점검)) |
| LLM 도구 | 각자 PC의 Claude Code, Codex, Pi. 개인 구독으로 쓴다 |

## 1단계 범위

서버, 봇, 자체 MCP 서버, API 키 없이 각자 PC의 LLM 도구로 운영한다. 노션처럼 외부 서비스가 제공하는 MCP는 쓸 수 있다. doctor 주간 점검만 관리자 구독의 Claude Code 루틴(클라우드)으로 돈다 ([주간 자동 실행](doctor.md#주간-자동-실행)).

| 할 수 있는 일 | 스킬 | 설명 |
| --- | --- | --- |
| 위키에 넣기 | ingest | 회의록·채팅을 PR로 제안하고 업로더가 확인해 merge한다 ([ingest](ingest.md)) |
| 위키 조회 | ask | 출처를 붙이고, 대체된 결정은 빼고 답한다 ([조회](retrieval.md)) |
| 다른 레포 조회 | ask | 다른 플랫폼의 코드를 default 브랜치 기준으로 읽는다 ([코드 조회](retrieval.md#코드-조회)) |
| 기획서 갱신 | proposal | 위키의 기획 결정으로 공용 기획서를 갱신한다 ([기획서](proposal.md)) |
| 위키 점검 | doctor | 오래된 주장, 모순, 잘못된 근거를 찾아 이슈로 알린다. 고치는 것은 ingest가 한다 ([위키 점검](doctor.md)) |

**하지 않는 것**: 디스코드 봇, 자체 MCP 서버, 호스팅 서버, Claude Code 훅, 검색 기록·성과 측정, 검색 고도화.

## 구조도

```text
[각자 PC]
  Claude Code + gguk-wiki 플러그인 / Codex·Pi + ~/.agents/skills/ 공용 스킬 (개인 구독)
    ├─ ingest 스킬   ──▶ 브랜치 · 커밋 · gh pr create ──▶ [GitHub] gguk-wiki
    │    └─ 노션 MCP (선택, 노션 회의록을 넣는 사람만)
    ├─ proposal 스킬 ──▶ 위키 결정으로 proposal/ 갱신 · gh pr create ──▶ [GitHub] gguk-wiki
    ├─ doctor 스킬   ──▶ 위키 점검 이슈 · 판정 기록 gh pr create ──▶ [GitHub] gguk-wiki
    └─ ask 스킬      ──▶ ~/gguk/ 로컬 clone을 default 브랜치 기준으로 읽기
                           ├─ gguk-wiki/
                           ├─ Team-MINO-Node/
                           ├─ Team-MINO-Android/
                           └─ Team-MINO-iOS/

[Claude Code 루틴] 매주 월요일 doctor 점검 (관리자 구독) ──▶ 위키 점검 이슈 ──▶ [GitHub] gguk-wiki

[GitHub] gguk-wiki (public)
  ├─ ruleset: PR 필수(승인 0명), 형식 검사 통과 필수
  └─ Actions: PR 형식 검사 / ingest·기획서 PR 디스코드 알림 / merge 후 생성 파일 재생성 (GitHub App) / 기획서 버전 태그 / 주간 위키 점검 이슈와 디스코드 알림
```

## 문서 목록

| 알고 싶은 것 | 문서 |
| --- | --- |
| 위키를 무엇에 쓰고, 기획서·디자인과 어떤 순서로 만드는지 | [운영 방향](direction.md) |
| 무엇을 어떤 형식으로 저장하는지 | [데이터 모델](data-model.md) |
| 도메인·팀원·코드 레포 목록과 용어집을 왜 그렇게 두는지 | [목록 파일](lists.md) |
| public 레포에 무엇을 올리지 않는지 | [공개 범위](public-scope.md) |
| 위키에 넣는 흐름 | [ingest](ingest.md) |
| 위키와 코드를 조회하는 방식 | [조회](retrieval.md) |
| 기획서를 뽑는 방식 | [기획서](proposal.md) |
| 오래된 주장, 모순, 잘못된 근거를 찾는 방식 | [위키 점검](doctor.md) |
| 생성 파일, 형식 검사, 위키 점검 워크플로, main 보호, PR 알림 | [CI와 레포 보호](ci.md) |
| Claude Code 플러그인 구성과 배포 | [플러그인](plugin.md) |
| 작업 공간, 설정 스크립트, 필요 조건 | [작업 공간](workspace.md) |
| Codex·Pi 지원 | [다른 LLM 도구](other-tools.md) |
| 스킬별 모델, 비용, 언어 | [운영 방침](operations.md) |
| 남은 일과 팀 확인 항목 | [로드맵](roadmap.md) |

문서를 고칠 때는 [`AGENTS.md` 문서 고치기](../AGENTS.md#문서-고치기)를 따른다.
