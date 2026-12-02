# 위키 점검

위키에서 오래된 주장, 서로 맞지 않는 주장, 잘못된 근거를 주기적으로 찾는 방식과 그 이유를 적는다. 규칙은 [`procedures/doctor.md`](../procedures/doctor.md)에 있다.

| 무엇 | 언제 | 어디서 |
| --- | --- | --- |
| 주간 검사 | 매주 자동 | GitHub Actions |
| doctor 스킬 | 사람이 실행 | 각자 PC의 LLM 도구 |
| 판정 기록 | 사람이 판정한 뒤 | `wiki/diagnoses.yml` |

## 왜 점검하는가

ingest는 넣을 때 기존 결정과 겹치거나 부딪히는지 본다([중복·충돌 확인](../procedures/ingest.md#중복충돌-확인)). 넣은 뒤에 생기는 문제는 보지 못한다.

- 수치, 일정, 외부 정책처럼 바뀌기 쉬운 결정은 아무도 다시 말하지 않아도 낡는다.
- 업로더가 대체 관계를 걸지 않고 넣은 결정은 옛 결정과 나란히 `decided`로 남는다.
- LLM이 원본에 없는 내용을 결정에 적어도 업로더 확인을 지나가면 그대로 남는다.

회의가 거의 매주 열리고 결정이 90건을 넘어서, 사람이 기억으로 찾기 어렵다. 이 문제들은 조회 답변과 기획서로 그대로 옮겨 간다.

**1단계 범위를 바꿨다.** 처음에는 자동 lint를 하지 않기로 했다([1단계 범위](README.md#1단계-범위)). 점검을 넣어도 서버, 봇, API 키는 쓰지 않는다. 주간 검사는 기존 GitHub Actions에서 돌고, LLM 점검은 각자 PC의 도구로 돈다.

## 두 단계로 나눈다

**스크립트가 판단할 수 있는 것은 주간 검사가, 내용을 읽어야 하는 것은 doctor가 찾는다.**

- 날짜와 frontmatter만 보는 검사는 매주 공짜로 돌릴 수 있다. CI에는 LLM API 키가 없다.
- 모순과 근거는 문장을 읽어야 안다. 각자의 LLM 구독으로 사람이 실행한다.
- Wikidata의 제약 위반 보고서, 링크 검사 CI의 주기 이슈처럼 결정적인 검사를 먼저 돌리고, LLM 판단은 그 다음에 두는 것이 여러 사례의 공통 구조다([참고 사례](#참고-사례)).

**주간 검사에서 뺀 것**

| 검사 | 뺀 이유 |
| --- | --- |
| `## 근거`가 "원본에 없음"인 결정 | 2026-12-02 기준 결정 90건 중 62건이 어느 섹션엔가 "원본에 없음"을 둔다. 매주 같은 경고로 이슈가 덮인다. 원본에 없음은 지어내지 않게 한 규칙의 결과다 |
| 기획서 대응표가 대체된 결정을 가리킴 | proposal이 갱신할 때 찾는다([변경 감지](proposal.md#변경-감지)). 두 곳에서 같은 일을 한다 |
| 오래 열린 미결 | 미결은 주장이 아니다. 이미 정해졌는지는 뒤의 원본과 대조해야 알아서 doctor가 본다 |
| 위키와 코드·API 명세 대조 | 2026-12-02 기준 `tech` 결정이 1건이라 얻는 것이 적다. 조회가 불일치를 표시한다([코드 조회](retrieval.md#코드-조회)) |

## 고치지 않는다

**점검은 찾기만 하고, 고치는 것은 ingest가 한다.**

- 서로 다르면 자동으로 고치지 않는다는 원칙을 따른다([진실의 기준](data-model.md#진실의-기준)). 어느 쪽이 맞는지는 팀이 안다.
- LLM 판단은 자주 틀린다. 긴 글을 사실 단위로 나눠 검색으로 확인한 SAFE는 사람 판정과 72% 일치했고, 위키 문서 간 모순을 모은 WikiContradict의 자동 판정은 F1 0.8이었다. 특히 추론이 필요한 암묵적 모순을 잘 찾지 못했다.
- 결정을 바꾸는 길이 ingest 하나여야 대체 관계, 업로더 확인, PR 알림이 그대로 적용된다.

**인용은 grep으로 확인한다.** LLM이 근거를 말을 바꿔 옮기면 원본에 없는 문장이 근거처럼 보인다. 원문 그대로 인용하게 하고 파일에 있는지 문자열로 찾으면, 근거가 있다는 판단만은 기계로 확인된다.

## 오래됨 기준

**`temporal` 결정은 마지막 확인일에서 90일이 지나면 다시 본다.**

- 결정을 만들 때 수치, 일정, 외부 정책을 `temporal`로 나눠 둔 것이 이 검사를 위해서다([결정 문서](data-model.md#결정-문서)). `permanent` 결정은 시간이 지나도 낡지 않아 보지 않는다.
- 새 원본과 대조하는 doctor는 아무도 다시 말하지 않은 결정을 찾지 못한다. 시간으로만 다시 볼 수 있다.
- 너무 짧으면 매주 같은 경고가 쌓여 아무도 이슈를 열지 않는다. 너무 길면 바뀐 정책이 기획서와 구현까지 간 뒤에 걸린다.
- 90일은 회의 약 13회, 한 분기다. Microsoft가 공개한 문서 레포(hve-core)의 기본 검토 주기와 Guru의 대표 검증 주기도 90일이다.

**`decided_at`이 아니라 마지막 확인일부터 센다.** 이관 기준선의 결정 19건이 모두 2026-09-04이라, `decided_at`으로 세면 한꺼번에 걸린 뒤 매주 다시 나온다. 결정은 고치지 않으므로 "지금도 맞다"는 확인을 판정 기록에 남기고 그 날부터 다시 센다. Google의 문서 freshness처럼 내용이 그대로여도 확인한 날짜를 올리는 방식이다.

## 판정 기록

**판정을 남기지 않으면 같은 발견이 계속 나온다.**

- 주간 검사는 날짜만 보므로 확인한 결정도 다음 주에 다시 낸다.
- LLM은 같은 쌍을 다시 판단할 때 결론이 바뀔 수 있다. 한 번 사람이 정한 것은 다시 묻지 않는다.

**위치는 `wiki/diagnoses.yml` 파일 하나다.**

- `raw/`가 아니다. 판정은 팀이 넣은 원본 자료가 아니다.
- 결정 frontmatter에 검토일을 두지 않는다. 결정은 대체할 때 말고는 고치지 않고, 검토할 때마다 결정 파일이 바뀌면 이력이 흐려진다.
- 덧붙이기만 한다. 같은 발견의 판정이 바뀌어도 이력이 남는다.

**대상이 바뀌면 판정도 끝난다.** 대상 결정이 대체되거나 미결이 해소되면 그 판정은 더 이상 쓰지 않는다. 한 번 오탐으로 정한 것을 영원히 다시 보지 않는 일을 막는다. Wikipedia의 `{{As of}}`처럼 판정에 날짜를 두고 다시 보게 하는 것과 같다.

## 이슈로 알린다

**결과는 GitHub 이슈로 열고 디스코드로 알린다.** 워크플로와 알림 카드는 [위키 점검 워크플로](ci.md#위키-점검)에 있다.

- 이슈에서 항목마다 체크하고 ingest PR과 판정 기록 PR을 연결할 수 있다.
- Wikipedia가 주장 옆에 표시만 하고 분류 목록에서 몰아서 고치는 것처럼, 발견을 한곳에 모으고 고치는 일은 따로 한다.
- 주간 검사는 월요일 오전에 돈다. 회의는 화요일이라, 이슈 항목을 회의 안건으로 다루고 정한 결과를 회의록 ingest로 넣는다.

## 이름

스킬 이름은 `doctor`다. `brew doctor`, `flutter doctor`처럼 진단해서 알려 주고 고치는 것은 사람에게 맡긴다는 뜻이다.

- `verify`는 쓰지 않는다. 결과는 확인된 사실이 아니라 판정할 후보인데, 검증을 통과했다는 뜻으로 읽힌다.
- 개발 도구의 `doctor`는 보통 설치와 환경을 본다. 이 스킬은 위키 내용만 본다. 환경 점검이 필요해지면 다른 이름을 쓴다.
- 판정 기록 파일은 형식 검사 스크립트(`check.py`)와 헷갈리지 않게 `diagnoses.yml`이다.

## 참고 사례

| 사례 | 가져온 것 |
| --- | --- |
| [Software Engineering at Google 10장](https://abseil.io/resources/swe-book/html/ch10.html) | 문서마다 담당자와 검토 날짜를 두고 기간이 지나면 알린다. 내용이 그대로여도 확인 날짜를 올린다 |
| [Guru 카드 검증](https://help.getguru.com/docs/verifying-and-unverifying-cards), [hve-core 문서 유지보수](https://microsoft.github.io/hve-core/docs/contributing/documentation-maintenance) | 검토 주기 90일 |
| [Wikipedia:As of](https://en.wikipedia.org/wiki/Wikipedia:As_of), [Template:Contradictory inline](https://en.wikipedia.org/wiki/Template:Contradictory_inline/doc) | 주장에 표시만 하고 분류 목록에서 몰아서 고친다 |
| [Wikidata 제약 위반 보고서](https://www.wikidata.org/wiki/Wikidata:Database_reports/Constraint_violations/P850) | 봇이 주기적으로 위반 목록을 만들고 사람이 고친다 |
| [lychee-action](https://github.com/lycheeverse/lychee-action) | cron 검사 결과를 GitHub 이슈로 연다 |
| [Karpathy의 LLM wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) | LLM에게 페이지 간 모순과 새 원본으로 낡은 주장을 찾게 한다 |
| [RAGAS](https://arxiv.org/abs/2309.15217) | 주장을 나눠 주장마다 근거 문맥이 뒷받침하는지 판정한다 |
| [SAFE](https://arxiv.org/abs/2403.18802), [WikiContradict](https://arxiv.org/abs/2406.13805) | LLM 판정의 정확도 한계 |
| [AWS ADR 프로세스](https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/adr-process.html) | 확정된 결정은 고치지 않고 새 결정으로 대체한다 |
