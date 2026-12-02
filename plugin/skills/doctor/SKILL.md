---
name: doctor
description: GGUK 위키 내용에서 오래된 주장, 서로 맞지 않는 결정, 원본과 다른 근거를 찾아 점검 이슈를 열거나, 점검 이슈(`#번호`)의 판정을 기록할 때 쓴다. 위키를 고치지 않고, 설치나 환경은 보지 않는다.
argument-hint: [범위 | #이슈번호]
model: opus
allowed-tools:
  - Bash(${CLAUDE_PLUGIN_ROOT}/scripts/wiki-show.sh *)
  - Bash(git -C * fetch *)
  - Bash(git -C * remote set-head *)
  - Bash(git -C * grep *)
  - Bash(git -C * show *)
  - Bash(git -C * log *)
  - Bash(git -C * ls-tree *)
  - Bash(gh issue list *)
  - Bash(gh issue view *)
---
아래는 GGUK 위키 default 브랜치의 공통 규칙(`AGENTS.md`), 위키 점검 규칙(`procedures/doctor.md`), 도메인 목록(`domains.yml`), 팀원 목록(`people.yml`), 판정 기록 형식(`templates/diagnoses.yml`)이다. 이 규칙을 따라 위키를 점검하거나 판정을 기록한다.

- 맨 위가 `[GGUK 위키 규칙을 읽지 못함]`이면 규칙 없이 진행하지 않는다. 다른 작업을 하지 말고 그 안내를 사용자에게 그대로 전한 뒤 멈춘다.
- 입력이 `#번호`이면 그 이슈의 판정을 기록한다. 아니면 입력을 범위로 삼아 점검한다. 비어 있으면 규칙대로 범위를 정한다.

!`"${CLAUDE_PLUGIN_ROOT}/scripts/wiki-show.sh" AGENTS.md procedures/doctor.md domains.yml people.yml templates/diagnoses.yml`

입력: $ARGUMENTS
