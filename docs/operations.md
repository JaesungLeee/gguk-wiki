# 운영 방침

| 항목 | 내용 |
| --- | --- |
| 모델 | ingest, proposal, doctor는 `model: opus`로 고정한다. ask는 세션 모델을 따른다 |
| 비용 | 각자의 개인 구독으로 쓴다. 위키 전용 API 키와 지출 한도는 없다. doctor 주간 루틴은 루틴 주인의 구독을 쓴다 |
| 언어 | [AGENTS.md](../AGENTS.md)를 따른다 |
| 공개 범위 | [공개 범위](public-scope.md)를 따른다 |

## 모델

- **ingest와 proposal은 Opus로 실행한다.** ingest가 잘못 추출한 결정은 위키에 오래 남고, proposal이 잘못 옮긴 정책이나 등급은 팀 전체가 읽고 Android가 가져가는 기획서에 남는다. 세션 모델과 관계없이 품질의 하한을 맞춘다.
- **doctor도 Opus로 실행한다.** 모순과 근거 판단은 모델 성능에 가장 크게 기대고, 놓친 문제나 오탐은 팀 전체가 판정하는 이슈로 올라간다.
- **ask는 각자 사용량에 맞게 고른다.**
- SKILL.md frontmatter의 `model`은 그 스킬이 실행된 턴에만 적용되고, 다음 프롬프트부터 세션 모델로 돌아간다. 세션이 Opus보다 상위 모델이어도 ingest, proposal, doctor 턴은 Opus다.
- 버전 번호 대신 별칭(`opus`)을 쓴다. 새 모델이 나와도 고칠 필요가 없다.
- Claude Code 전용 설정이다. Codex·Pi는 각자 모델을 고른다 ([다른 LLM 도구](other-tools.md)).

## doctor 주간 루틴

doctor의 [자동 실행](../procedures/doctor.md#자동-실행)을 돌리는 Claude Code 루틴이다. 루틴은 레포 밖(claude.ai)에 있어서 설정을 여기에 적는다. 이유는 [주간 자동 실행](doctor.md#주간-자동-실행)에 있다.

| 항목 | 값 |
| --- | --- |
| 주인 | 이재성. 루틴은 주인의 Claude 계정과 구독, GitHub 연결로 돈다 |
| 이름 | GGUK 위키 doctor 주간 점검 |
| 일정 | `30 0 * * 1`(UTC). 월요일 09:30(KST), 주간 검사 30분 뒤 |
| 레포 | 위키 레포 하나 |
| 모델 | `claude-opus-5-5`. 루틴은 별칭을 받지 않아 새 Opus가 나오면 고친다 |
| 도구 | Bash, Read, Glob, Grep. 커넥터는 붙이지 않는다 |
| 지시 | 아래 |

```text
GGUK 위키 레포의 AGENTS.md와 procedures/doctor.md를 읽고, 「점검」을 「자동 실행」대로 실행한다.
위키 파일을 고치지 않고, 브랜치·커밋·push·PR을 만들지 않는다. 이슈를 열고 닫는 것만 한다.
```

- 주인이 바뀌면 새 주인이 GitHub을 연결하고 루틴을 다시 만든다. 옛 루틴은 꺼 둔다.
- 월요일 09:30 뒤 디스코드에 🩺 알림이 없으면 루틴이 실패한 것이다. 주인이 [claude.ai/code/routines](https://claude.ai/code/routines)의 실행 기록을 본다.
