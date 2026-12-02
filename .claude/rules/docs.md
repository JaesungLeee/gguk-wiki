---
paths:
  - "AGENTS.md"
  - "CLAUDE.md"
  - "README.md"
  - "docs/**"
  - "procedures/**"
  - "templates/**"
  - "plugin/**"
  - "agents/**"
  - ".claude/rules/**"
---

# 문서 관리 규칙

위키 레포의 규칙·설계·안내 문서를 고칠 때 따른다(위키 유지보수용). 요약은 [`AGENTS.md` 문서 고치기](../../AGENTS.md#문서-고치기)에 있고, 이 파일을 쓰는 이유는 [규칙 주입](../../docs/plugin.md#규칙-주입)에 있다.

## 내용별 위치

| 내용 | 위치 |
| --- | --- |
| 공통 규칙 | `AGENTS.md` |
| 스킬별 규칙 | `procedures/` |
| 문서 형식, 상태 값의 의미 | `templates/` |
| 도메인·팀원·코드 레포 목록 | `domains.yml`, `people.yml`, `platform-repository.yml` |
| 규칙을 정한 이유 | `docs/` (주제별 파일은 [문서 목록](../../docs/README.md#문서-목록)) |
| 로드맵, 남은 일, 팀 확인 항목 | `docs/roadmap.md` |
| 설치와 사용법 | `README.md` |
| 스킬 정의(주입 파일, 허용 도구) | `plugin/skills/`, `agents/skills/` |

## 쓰기 전에

1. 쓰려는 내용의 핵심 낱말로 레포를 grep해 이미 적힌 곳을 찾는다.
2. 있으면 그곳을 고친다. 위 표와 다른 곳에 있으면 표의 위치로 옮기고, 원래 자리는 링크로 바꾼다.
3. 다른 문서에서 필요하면 내용을 다시 쓰지 않고 `[절 제목](파일#앵커)`로 가리킨다. 설계 문서에서 규칙의 이유를 적을 때는 규칙을 링크로 두고 이유만 적는다.
4. 같은 주제인데 두 곳의 내용이 다르면 고치기 전에 사용자에게 어느 쪽이 맞는지 묻는다.

## 고친 뒤

- 절 제목을 바꾸거나 절을 옮겼으면 그 앵커를 가리키는 링크를 grep해 함께 고친다.
- `AGENTS.md`는 200줄을 넘기지 않는다. 넘을 것 같으면 문서를 고칠 때만 필요한 내용을 이 폴더로 옮긴다. 스킬이 따르는 규칙은 옮기지 않는다. 스킬은 `AGENTS.md`와 `procedures/`만 주입받는다.
- `scripts/check.py`, `scripts/generate.py`, `scripts/report.py`는 `docs/ci.md`의 「생성 파일」, 「형식 검사」, 「위키 점검」을 사양으로 삼는다. 그 절을 옮기면 스크립트와 워크플로 첫 줄에서 그 절을 가리키는 주석도 고친다.
