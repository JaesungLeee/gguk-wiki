# 운영 방침

| 항목 | 내용 |
| --- | --- |
| 모델 | ingest, proposal, doctor는 `model: opus`로 고정한다. ask는 세션 모델을 따른다 |
| 비용 | 각자의 개인 구독으로 쓴다. 위키 전용 API 키와 지출 한도는 없다 |
| 언어 | [AGENTS.md](../AGENTS.md)를 따른다 |
| 공개 범위 | [공개 범위](public-scope.md)를 따른다 |

## 모델

- **ingest와 proposal은 Opus로 실행한다.** ingest가 잘못 추출한 결정은 위키에 오래 남고, proposal이 잘못 옮긴 정책이나 등급은 팀 전체가 읽고 Android가 가져가는 기획서에 남는다. 세션 모델과 관계없이 품질의 하한을 맞춘다.
- **doctor도 Opus로 실행한다.** 모순과 근거 판단은 모델 성능에 가장 크게 기대고, 놓친 문제나 오탐은 팀 전체가 판정하는 이슈로 올라간다.
- **ask는 각자 사용량에 맞게 고른다.**
- SKILL.md frontmatter의 `model`은 그 스킬이 실행된 턴에만 적용되고, 다음 프롬프트부터 세션 모델로 돌아간다. 세션이 Opus보다 상위 모델이어도 ingest, proposal, doctor 턴은 Opus다.
- 버전 번호 대신 별칭(`opus`)을 쓴다. 새 모델이 나와도 고칠 필요가 없다.
- Claude Code 전용 설정이다. Codex·Pi는 각자 모델을 고른다 ([다른 LLM 도구](other-tools.md)).
