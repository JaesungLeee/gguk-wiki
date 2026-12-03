---
name: gguk-doctor
description: GGUK 위키 내용에서 오래된 주장, 서로 맞지 않는 결정, 원본과 다른 근거를 찾아 점검 이슈를 열거나, 점검 이슈(`#번호`)의 판정을 기록할 때 쓴다. 위키를 고치지 않고, 설치나 환경은 보지 않는다.
---
가장 먼저 아래 명령을 실행해 GGUK 위키 default 브랜치의 공통 규칙(`AGENTS.md`), 위키 점검 규칙(`procedures/doctor.md`), 도메인 목록(`domains.yml`), 팀원 목록(`people.yml`), 판정 기록 형식(`templates/diagnoses.yml`)을 읽는다. 다른 파일을 읽거나 작업하기 전에 실행하고, 출력된 규칙을 따라 위키를 점검하거나 판정을 기록한다.

```bash
bash -c 'r="${XDG_CONFIG_HOME:-$HOME/.config}/gguk/home"; [ -z "${GGUK_HOME:-}" ] && [ -f "$r" ] && IFS= read -r GGUK_HOME < "$r"; s="${GGUK_HOME:-$HOME/gguk}/gguk-wiki/plugin/scripts/wiki-show.sh"; if [ -f "$s" ]; then bash "$s" "$@"; else echo "[GGUK 위키 규칙을 읽지 못함]"; echo; echo "위키 clone이 없습니다. README의 작업 공간 준비를 따라 위키를 clone하고 scripts/setup-workspace.sh를 실행하세요."; fi' _ AGENTS.md procedures/doctor.md domains.yml people.yml templates/diagnoses.yml
```

- 출력 맨 위가 `[GGUK 위키 규칙을 읽지 못함]`이면 규칙 없이 진행하지 않는다. 다른 작업을 하지 말고 그 안내를 사용자에게 그대로 전한 뒤 멈춘다.
- 입력이 `#번호`이면 그 이슈의 판정을 기록한다. 아니면 입력을 범위로 삼아 점검한다. 비어 있으면 규칙대로 범위를 정한다.
- 이슈 열기·닫기(`gh api`), push, `gh pr create`는 규칙대로 실행한 사람이 발견 목록이나 판정을 확인한 뒤에만 실행한다. 도구가 실행 전에 허락을 묻지 않아도 같다.
