"""docs/ci.md의 "형식 검사"를 따른다.

    python scripts/check.py                  # 레포 전체 문서 검사
    python scripts/check.py --base origin/main  # PR 변경(raw/ 수정·삭제, 생성 파일 추가·수정)도 검사
"""

from __future__ import annotations

import argparse
import os
import posixpath
import re
import subprocess
import sys
from pathlib import Path

import yaml

import wikilib
from wikilib import FormatError, nfc

DOMAIN_NAME_RE = re.compile(r"^[a-z]+(-[a-z]+)*$")
DATED_FILE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})-.+\.md$")

DECISION_REQUIRED = ("title", "status", "kind", "decided_at", "domains", "platforms", "source", "durability")
DECISION_STATUS = ("decided", "superseded")
DURABILITY = ("permanent", "temporal")
PLATFORMS = ("server", "android", "ios", "design")
ROLES = PLATFORMS + ("marketing",)
KINDS = ("product", "tech")
# platform-repository.yml의 url
REPOSITORY_URL_RE = re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")

ACTION_REQUIRED = ("source", "items")
ACTION_ITEM_REQUIRED = ("task", "status")
# 새로 추가하거나 고친 파일의 필수 필드. 담당자 목록 규칙 전에 들어간 파일은 `assignee`가 없거나 문자열일 수 있다
NEW_ACTION_ITEM_REQUIRED = ("task", "assignee", "status")
ACTION_STATUS = ("open", "done", "dropped")

OPEN_QUESTION_REQUIRED = ("source", "items")
OPEN_QUESTION_ITEM_REQUIRED = ("question", "domains", "kind", "status")
OPEN_QUESTION_STATUS = ("open", "resolved", "dropped")

# 위키 점검 판정 기록. procedures/doctor.md를 따른다
DIAGNOSIS_REQUIRED = ("check", "targets", "verdict", "reviewed_at", "reviewer", "reason", "issue")
DIAGNOSIS_CHECKS = ("stale", "contradiction", "evidence")
DIAGNOSIS_VERDICTS = ("false-positive", "confirmed", "resolved")

# 기획서. procedures/proposal.md를 따른다
VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
GRADES = ("patch", "minor", "major")  # 작은 것부터
OUTSIDE = "*"
GOAL_RE = re.compile(rf"^\s*[-*]\s+\*\*\[({wikilib.ITEM_ID})\]", re.MULTILINE)
COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
STRIKE_RE = re.compile(r"~~(?=\S).+?~~|<(?:del|s|strike)\b[^>]*>", re.IGNORECASE)
# 개정 기록의 버전 절 제목(`## 1.1.0 (2026-12-10)`)과 항목 줄(`- **[SCR-003] 초대** (수정, minor)`)
REVISION_HEADING_RE = re.compile(r"^##\s+(.*)$")
REVISION_TITLE_RE = re.compile(r"^(\S+)\s+\((\S+)\)$")
REVISION_ENTRY_RE = re.compile(rf"^-\s+\*\*(?:\[({wikilib.ITEM_ID})\]\s+\S.*?|항목 밖)\*\*\s+\((\S+),\s*(\S+)\)$")
ACTIONS = ("추가", "수정", "삭제")


def parse_version(value) -> tuple[int, int, int] | None:
    m = VERSION_RE.match(value) if isinstance(value, str) else None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def bump_version(version: tuple[int, int, int], grade: str) -> tuple[int, int, int]:
    """가장 큰 등급 하나만 올린다. 상위 자리가 오르면 하위 자리는 0이 된다."""
    major, minor, patch = version
    if grade == "major":
        return (major + 1, 0, 0)
    if grade == "minor":
        return (major, minor + 1, 0)
    return (major, minor, patch + 1)


def version_str(version: tuple[int, int, int]) -> str:
    return ".".join(map(str, version))


def outside_fences(text: str) -> str:
    """코드 블록(``` 또는 ~~~)을 뺀 줄만 남긴다. 펜스 줄의 `~~~`를 취소선으로 보지 않기 위해서다."""
    kept, fence = [], None
    for line in text.split("\n"):
        if fence:
            if line.strip().startswith(fence):
                fence = None
            continue
        m = wikilib.FENCE_RE.match(line)
        if m:
            fence = m.group(1)
            continue
        kept.append(line)
    return "\n".join(kept)


def split_revision_sections(text: str) -> list[tuple[str, str]]:
    """개정 기록을 버전 절(제목, 절 본문) 목록으로 나눈다. 주석과 첫 절 앞의 머리말은 뺀다."""
    sections: list[tuple[str, list[str]]] = []
    for line in COMMENT_RE.sub("", text).split("\n"):
        h = REVISION_HEADING_RE.match(line)
        if h:
            sections.append((h.group(1).strip(), []))
        elif sections:
            sections[-1][1].append(line)
    return [(title, wikilib.normalize_text("\n".join(lines))) for title, lines in sections]


def revision_entries(body: str) -> tuple[dict[str, dict], list[str], list[str]]:
    """버전 절의 항목 줄을 읽는다. (항목 ID 또는 `*` → {action, grade, described}, 형식이 틀린 줄, 두 번 나온 ID)."""
    entries: dict[str, dict] = {}
    stray: list[str] = []
    duplicates: list[str] = []
    current: dict | None = None
    for line in body.split("\n"):
        if line.startswith("-"):
            m = REVISION_ENTRY_RE.match(line.rstrip())
            if not m:
                stray.append(line)
                current = None
                continue
            key = m.group(1) or OUTSIDE
            current = {"action": m.group(2), "grade": m.group(3), "described": False}
            if key in entries:
                duplicates.append(key)
            else:
                entries[key] = current
        elif current and line[:1].isspace() and line.strip():
            # 항목 줄 아래의 들여 쓴 설명. 하위 불릿이 하나 이상 있어야 한다
            if line.strip().startswith("-"):
                current["described"] = True
        elif line.strip():
            stray.append(line)
    return entries, stray, duplicates


def positive_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def supersedes_list(value) -> list:
    """`supersedes`는 경로 하나(문자열)나 경로 목록이다. 비교할 수 있게 NFC 경로 목록으로 맞춘다."""
    if value is None:
        return []
    values = value if isinstance(value, list) else [value]
    return [nfc(v) if isinstance(v, str) else v for v in values]


class Checker:
    def __init__(self, root: Path):
        self.root = root
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.files = wikilib.repo_files(root)
        self.domain_names = {d.name for d in wikilib.load_domains(root)}
        self.people = wikilib.load_people(root)
        self.person_names = {p.name for p in self.people}
        self.repositories = wikilib.load_repositories(root)
        self.code_platforms = sorted({r.platform for r in self.repositories})
        # 결정 경로 → frontmatter. 대체 관계를 양쪽에서 맞춰 볼 때 쓴다.
        self.decisions: dict[str, dict] = {}
        # 미결 경로 → frontmatter. 기획서 대응표와 맞춰 볼 때 쓴다.
        self.open_questions: dict[str, dict] = {}

    def error(self, where: str, message: str) -> None:
        self.errors.append(f"{where}: {message}")

    def warning(self, where: str, message: str) -> None:
        self.warnings.append(f"{where}: {message}")

    # 공통 검사

    def present(self, where: str, data: dict, key: str) -> bool:
        """필드가 있으면 값이 비어 있지 않은지 본다."""
        if key not in data:
            return False
        if data[key] is None or data[key] == "" or data[key] == []:
            self.error(where, f"`{key}` 값이 비어 있다. 값이 없으면 줄을 뺀다")
            return False
        return True

    def require(self, where: str, data: dict, keys: tuple[str, ...]) -> None:
        for key in keys:
            if key not in data:
                self.error(where, f"필수 필드 `{key}`가 없다")

    def one_of(self, where: str, key: str, value, allowed: tuple[str, ...]) -> None:
        if value not in allowed:
            self.error(where, f"`{key}` 값 `{value}`는 {' | '.join(allowed)} 중 하나여야 한다")

    def path_exists(self, where: str, key: str, value) -> None:
        if not isinstance(value, str) or nfc(value) not in self.files:
            self.error(where, f"`{key}`가 가리키는 파일 `{value}`가 없다")

    def decision_path(self, where: str, key: str, value) -> None:
        """대체·해소 관계는 결정 문서만 가리킨다."""
        if isinstance(value, str) and not (
            nfc(value).startswith(wikilib.DECISIONS_DIR + "/") and value.endswith(".md")
        ):
            self.error(where, f"`{key}`는 `{wikilib.DECISIONS_DIR}/` 아래 결정 문서를 가리켜야 한다")
            return
        self.path_exists(where, key, value)

    def domains(self, where: str, value, required: bool) -> None:
        if not isinstance(value, list):
            self.error(where, "`domains`는 목록이어야 한다")
            return
        if required and not value:
            self.error(where, "`domains`가 1개 이상 있어야 한다")
        for name in value:
            if name not in self.domain_names:
                self.error(where, f"도메인 `{name}`이 domains.yml에 없다")

    def mirrors_source(self, rel: str, data: dict, subdir: str) -> None:
        """액션 아이템·미결 파일의 경로가 원본의 raw/ 아래 경로를 따르는지 본다."""
        source = data.get("source")
        if not isinstance(source, str) or not nfc(source).startswith("raw/"):
            return
        expected = posixpath.join(subdir, nfc(source)[len("raw/"):])
        if rel != expected:
            self.error(rel, f"경로는 원본 경로를 따라 `{expected}`여야 한다")

    def load(self, rel: str, path: Path) -> dict | None:
        try:
            return wikilib.parse_frontmatter(path)
        except FormatError as e:
            self.error(rel, str(e))
            return None

    # 문서 종류별 검사

    def check_decision(self, rel: str, path: Path) -> None:
        data = self.load(rel, path)
        if data is None:
            return
        self.decisions[rel] = data
        self.require(rel, data, DECISION_REQUIRED)
        if self.present(rel, data, "title") and not isinstance(data["title"], str):
            self.error(rel, "`title`은 문자열이어야 한다")
        if self.present(rel, data, "status"):
            self.one_of(rel, "status", data["status"], DECISION_STATUS)
        if self.present(rel, data, "kind"):
            self.one_of(rel, "kind", data["kind"], KINDS)
        if self.present(rel, data, "decided_at"):
            decided_at = wikilib.date_str(data["decided_at"])
            if decided_at is None:
                self.error(rel, "`decided_at`은 YYYY-MM-DD 날짜여야 한다")
            else:
                m = DATED_FILE_RE.match(posixpath.basename(rel))
                if not m:
                    self.error(rel, "파일 이름은 `YYYY-MM-DD-제목.md`여야 한다")
                elif m.group(1) != decided_at:
                    self.error(rel, f"파일 이름의 날짜 {m.group(1)}가 `decided_at` {decided_at}와 다르다")
        if "domains" in data:
            self.domains(rel, data["domains"], required=True)
        if "platforms" in data:
            platforms = data["platforms"]
            if not isinstance(platforms, list):
                self.error(rel, "`platforms`는 목록이어야 한다")
            else:
                if not platforms:
                    self.error(rel, "`platforms`가 1개 이상 있어야 한다. 하지 않기로 한 결정은 해당 직무를 모두 적는다")
                for p in platforms:
                    self.one_of(rel, "platforms", p, PLATFORMS)
                if data.get("kind") == "tech" and len(set(platforms) & set(self.code_platforms)) < 2:
                    self.error(rel, f"`tech` 결정은 `platforms`에 {', '.join(self.code_platforms)} 중 2개 이상이 있어야 한다. 한 플랫폼 안의 결정은 그 레포에서 관리한다")
        if self.present(rel, data, "source"):
            self.path_exists(rel, "source", data["source"])
        if self.present(rel, data, "durability"):
            self.one_of(rel, "durability", data["durability"], DURABILITY)
        if self.present(rel, data, "supersedes"):
            seen = []
            for old in supersedes_list(data["supersedes"]):
                if old in seen:
                    self.error(rel, f"`supersedes`에 `{old}`가 두 번 있다")
                    continue
                seen.append(old)
                self.decision_path(rel, "supersedes", old)
        if self.present(rel, data, "superseded_by"):
            if isinstance(data["superseded_by"], list):
                self.error(rel, "`superseded_by`는 경로 하나여야 한다. 결정 하나를 여러 결정으로 나눠 대체하지 않는다")
            else:
                self.decision_path(rel, "superseded_by", data["superseded_by"])

    def check_supersede_links(self) -> None:
        """대체 표시가 양쪽에서 짝이 맞는지 본다."""
        for rel, data in self.decisions.items():
            status = data.get("status")
            new = data.get("superseded_by")
            if status == "superseded" and not new:
                self.error(rel, "`superseded`이면 `superseded_by`가 있어야 한다")
            if new and status != "superseded":
                self.error(rel, "`superseded_by`가 있으면 `status`가 `superseded`여야 한다")
            if isinstance(new, str) and nfc(new) in self.decisions:
                if rel not in supersedes_list(self.decisions[nfc(new)].get("supersedes")):
                    self.error(rel, f"이 결정을 대체한 `{new}`의 `supersedes`에 이 결정이 없다")
            for old in supersedes_list(data.get("supersedes")):
                if isinstance(old, str) and old in self.decisions:
                    if nfc(str(self.decisions[old].get("superseded_by") or "")) != rel:
                        self.error(rel, f"이 결정이 대체한 `{old}`의 `superseded_by`가 이 결정을 가리키지 않는다")

    def check_supersede_cycles(self) -> None:
        """대체 관계가 순환하지 않는지 본다."""
        reported: set[str] = set()
        for start in self.decisions:
            chain: list[str] = []
            rel = start
            while rel in self.decisions and rel not in chain:
                chain.append(rel)
                new = self.decisions[rel].get("superseded_by")
                rel = nfc(new) if isinstance(new, str) else None
            if rel not in chain or rel in reported:
                continue
            cycle = chain[chain.index(rel):]
            reported.update(cycle)
            first = cycle.index(min(cycle))
            cycle = cycle[first:] + cycle[:first]
            self.error(cycle[0], "대체 관계가 순환한다: " + " → ".join(cycle + [cycle[0]]))

    def items(self, rel: str, data: dict) -> list[tuple[str, dict]]:
        items = data.get("items")
        if not isinstance(items, list) or not items:
            if "items" in data:
                self.error(rel, "`items`는 항목이 1개 이상인 목록이어야 한다")
            return []
        result = []
        for i, item in enumerate(items, start=1):
            where = f"{rel} items[{i}]"
            if not isinstance(item, dict):
                self.error(where, "항목은 키-값 형식이어야 한다")
                continue
            result.append((where, item))
        return result

    def check_action_items(self, rel: str, path: Path) -> None:
        data = self.load(rel, path)
        if data is None:
            return
        self.require(rel, data, ACTION_REQUIRED)
        if self.present(rel, data, "source"):
            self.path_exists(rel, "source", data["source"])
            self.mirrors_source(rel, data, wikilib.ACTION_ITEMS_DIR)
        if "domains" in data:
            self.domains(rel, data["domains"], required=False)
        for where, item in self.items(rel, data):
            self.require(where, item, ACTION_ITEM_REQUIRED)
            self.present(where, item, "task")
            # 담당자는 check_new_action_items만 본다. 여기서도 보면 빈 목록에 "줄을 뺀다"가 함께 나와 필수 규칙과 어긋난다
            if self.present(where, item, "status"):
                self.one_of(where, "status", item["status"], ACTION_STATUS)
            if self.present(where, item, "due") and wikilib.date_str(item["due"]) is None:
                self.error(where, "`due`는 YYYY-MM-DD 날짜여야 한다")

    def assignee(self, where: str, value) -> None:
        """담당자는 맡은 사람 목록이다."""
        if not isinstance(value, list) or not value:
            self.error(where, f"`assignee`는 1명 이상인 목록이어야 한다. 정해지지 않았으면 `[{wikilib.UNDECIDED_PERSON}]`으로 쓴다")
            return
        allowed = self.person_names | {wikilib.UNKNOWN_PERSON, wikilib.UNDECIDED_PERSON}
        seen = []
        for name in value:
            if name in seen:
                self.error(where, f"`assignee`에 `{name}`이 두 번 있다")
                continue
            seen.append(name)
            if not isinstance(name, str) or name not in allowed:
                self.error(where, f"`assignee` 값 `{name}`이 people.yml에 없다. 목록에 없는 사람은 `{wikilib.UNKNOWN_PERSON}`으로 쓴다")

    def check_open_questions(self, rel: str, path: Path) -> None:
        data = self.load(rel, path)
        if data is None:
            return
        self.open_questions[rel] = data
        self.require(rel, data, OPEN_QUESTION_REQUIRED)
        if self.present(rel, data, "source"):
            self.path_exists(rel, "source", data["source"])
            self.mirrors_source(rel, data, wikilib.OPEN_QUESTIONS_DIR)
        for where, item in self.items(rel, data):
            self.require(where, item, OPEN_QUESTION_ITEM_REQUIRED)
            self.present(where, item, "question")
            if "domains" in item:
                self.domains(where, item["domains"], required=True)
            if self.present(where, item, "kind"):
                self.one_of(where, "kind", item["kind"], KINDS)
            if self.present(where, item, "status"):
                self.one_of(where, "status", item["status"], OPEN_QUESTION_STATUS)
            if item.get("status") == "resolved":
                if "resolved_by" not in item:
                    self.error(where, "`resolved`이면 `resolved_by`가 있어야 한다")
                elif self.present(where, item, "resolved_by"):
                    self.decision_path(where, "resolved_by", item["resolved_by"])
            elif "resolved_by" in item:
                self.error(where, "`resolved_by`는 `resolved`일 때만 쓴다")

    def check_diagnoses(self) -> None:
        rel = wikilib.DIAGNOSES_FILE
        try:
            items = wikilib.load_diagnoses(self.root)
        except FormatError as e:
            self.error(rel, str(e))
            return
        for i, item in enumerate(items, start=1):
            where = f"{rel} items[{i}]"
            if not isinstance(item, dict):
                self.error(where, "항목은 키-값 형식이어야 한다")
                continue
            self.require(where, item, DIAGNOSIS_REQUIRED)
            if self.present(where, item, "check"):
                self.one_of(where, "check", item["check"], DIAGNOSIS_CHECKS)
            if self.present(where, item, "verdict"):
                self.one_of(where, "verdict", item["verdict"], DIAGNOSIS_VERDICTS)
            if item.get("verdict") == "confirmed" and item.get("check") != "stale":
                self.error(where, "`confirmed`는 `stale`에만 쓴다")
            if item.get("verdict") == "resolved":
                if not positive_int(item.get("pr")):
                    self.error(where, "`resolved`이면 `pr`에 고치는 ingest PR 번호가 있어야 한다")
            elif "pr" in item:
                self.error(where, "`pr`은 `resolved`일 때만 쓴다")
            if self.present(where, item, "reviewed_at") and wikilib.date_str(item["reviewed_at"]) is None:
                self.error(where, "`reviewed_at`은 YYYY-MM-DD 날짜여야 한다")
            if self.present(where, item, "reviewer") and item["reviewer"] not in self.person_names:
                self.error(where, f"`reviewer` 값 `{item['reviewer']}`이 people.yml에 없다")
            self.present(where, item, "reason")
            if self.present(where, item, "issue") and not positive_int(item["issue"]):
                self.error(where, "`issue`는 이슈 번호여야 한다")
            if self.present(where, item, "targets"):
                self.diagnosis_targets(where, item["targets"])

    def diagnosis_targets(self, where: str, value) -> None:
        """발견 키의 대상 경로. 미결 항목만 `#순번`을 붙인다."""
        if not isinstance(value, list) or not all(isinstance(t, str) for t in value):
            self.error(where, "`targets`는 경로 목록이어야 한다")
            return
        targets = [nfc(t) for t in value]
        if len(set(targets)) != len(targets):
            self.error(where, "`targets`에 같은 경로가 두 번 있다")
        if targets != sorted(targets):
            self.error(where, "`targets`는 사전순으로 쓴다. 발견 키와 같은 순서여야 판정이 발견에 이어진다")
        for target in targets:
            path, _, index = target.partition("#")
            if path not in self.files:
                self.error(where, f"`targets`가 가리키는 파일 `{path}`가 없다")
            elif index:
                items = self.open_questions.get(path, {}).get("items")
                if not path.startswith(wikilib.OPEN_QUESTIONS_DIR + "/"):
                    self.error(where, f"`#순번`은 미결 파일에만 붙인다: `{target}`")
                elif not index.isdigit() or not isinstance(items, list) or not 1 <= int(index) <= len(items):
                    self.error(where, f"`{target}`의 순번이 미결 항목 범위를 벗어난다")

    def check_domains_file(self) -> None:
        seen = set()
        for domain in wikilib.load_domains(self.root):
            if not DOMAIN_NAME_RE.match(domain.name):
                self.error("domains.yml", f"도메인 이름 `{domain.name}`은 영어 소문자와 하이픈으로 쓴다")
            if domain.name in seen:
                self.error("domains.yml", f"도메인 `{domain.name}`이 두 번 있다")
            seen.add(domain.name)

    def check_people_file(self) -> None:
        names, accounts = set(), set()
        for person in self.people:
            for role in person.roles:
                self.one_of("people.yml", "role", role, ROLES)
            if len(set(person.roles)) != len(person.roles):
                self.error("people.yml", f"`{person.name}`의 `role`에 같은 값이 두 번 있다")
            if person.name in (wikilib.UNKNOWN_PERSON, wikilib.UNDECIDED_PERSON):
                self.error("people.yml", f"`{person.name}`은 이름으로 쓸 수 없다. 목록 밖 사람과 정해지지 않은 담당자에 쓰는 값이다")
            if person.name in names:
                self.error("people.yml", f"이름 `{person.name}`이 두 번 있다")
            names.add(person.name)
            if person.github:
                if person.github.lower() in accounts:
                    self.error("people.yml", f"GitHub 아이디 `{person.github}`가 두 번 있다")
                accounts.add(person.github.lower())

    def check_repositories_file(self) -> None:
        where = "platform-repository.yml"
        platforms, names = set(), set()
        for repo in self.repositories:
            if repo.platform == "design" or repo.platform not in PLATFORMS:
                self.error(where, f"`platform` 값 `{repo.platform}`은 {', '.join(p for p in PLATFORMS if p != 'design')} 중 하나여야 한다")
            if repo.platform in platforms:
                self.error(where, f"플랫폼 `{repo.platform}`이 두 번 있다. 플랫폼마다 레포 하나다")
            platforms.add(repo.platform)
            if not REPOSITORY_URL_RE.match(repo.url):
                self.error(where, f"`url` `{repo.url}`은 `https://github.com/<조직>/<레포>` 형식이어야 한다")
            elif repo.name.lower() in names:
                self.error(where, f"레포 이름 `{repo.name}`이 두 번 있다. 작업 공간의 폴더 이름이 겹친다")
            names.add(repo.name.lower())

    def check_docs(self) -> None:
        self.check_domains_file()
        self.check_people_file()
        self.check_repositories_file()
        for rel, path in wikilib.list_docs(self.root, wikilib.DECISIONS_DIR):
            self.check_decision(rel, path)
        self.check_supersede_links()
        self.check_supersede_cycles()
        for rel, path in wikilib.list_docs(self.root, wikilib.ACTION_ITEMS_DIR):
            self.check_action_items(rel, path)
        for rel, path in wikilib.list_docs(self.root, wikilib.OPEN_QUESTIONS_DIR):
            self.check_open_questions(rel, path)
        self.check_diagnoses()
        self.check_proposal()

    # 기획서

    def load_proposal(self, rel: str, text: str) -> tuple[dict, str] | None:
        try:
            return wikilib.split_frontmatter(text)
        except FormatError as e:
            self.error(rel, str(e))
            return None

    def check_proposal(self) -> None:
        """기획서, 대응표, 개정 기록. 첫 기획서를 만들기 전에는 셋 다 없다."""
        rel, sources_rel = wikilib.PROPOSAL_FILE, wikilib.PROPOSAL_SOURCES
        revisions_rel = wikilib.PROPOSAL_REVISIONS
        missing = [r for r in (rel, sources_rel, revisions_rel) if r not in self.files]
        if len(missing) == 3:
            return
        if missing:
            for path in missing:
                self.error(path, "기획서, 대응표, 개정 기록은 함께 있어야 한다")
            return
        loaded = self.load_proposal(rel, (self.root / rel).read_text(encoding="utf-8"))
        if loaded is None:
            return
        meta, body = loaded
        version = self.check_proposal_meta(rel, meta)
        split = wikilib.split_items(body)
        for item_id in sorted(set(split.duplicates)):
            self.error(rel, f"항목 `{item_id}`가 두 번 있다")
        for outer_id, inner_id in split.nested:
            self.error(rel, f"항목 `{outer_id}` 안에 항목 제목 `{inner_id}`이 있다. "
                            "항목은 같은 수준의 제목(### [ID])으로 나란히 둔다")
        goals = set(GOAL_RE.findall(split.outside))
        for item_id in sorted(goals - set(split.items)):
            self.error(rel, f"2장 목표의 `{item_id}`가 3장 기능 명세에 없다")
        for item_id in sorted(set(split.items) - goals):
            self.error(rel, f"3장 기능 명세의 `{item_id}`가 2장 목표에 없다")
        if "`" in COMMENT_RE.sub("", body):
            self.error(rel, "본문에 코드 표기(백틱)가 있다. 기획서는 개발 용어를 쓰지 않는다")
        if STRIKE_RE.search(outside_fences(COMMENT_RE.sub("", body))):
            self.error(rel, "본문에 취소선이 있다. 본문은 현재 기준만 쓰고, 바뀐 내용은 개정 기록에 쓴다")
        self.check_proposal_sources(sources_rel, version, set(split.items))
        self.check_proposal_revisions(revisions_rel, meta.get("revisions"))

    def check_proposal_meta(self, rel: str, meta: dict) -> tuple[int, int, int] | None:
        version = parse_version(meta.get("version"))
        if version is None:
            self.error(rel, f"`version` `{meta.get('version')}`은 MAJOR.MINOR.PATCH여야 한다")
        if meta.get("status") != "created":
            self.error(rel, "`status`는 `created`여야 한다")
        for key in ("created", "updated"):
            if wikilib.date_str(meta.get(key)) is None:
                self.error(rel, f"`{key}`은 YYYY-MM-DD 날짜여야 한다")
        revisions = meta.get("revisions")
        if not isinstance(revisions, list) or not revisions:
            self.error(rel, "`revisions`는 개정 기록이 1개 이상인 목록이어야 한다")
            return version
        previous = None
        for i, revision in enumerate(revisions, start=1):
            where = f"{rel} revisions[{i}]"
            if not isinstance(revision, dict):
                self.error(where, "개정 기록은 키-값 형식이어야 한다")
                previous = None
                continue
            current = parse_version(revision.get("version"))
            if current is None:
                self.error(where, f"`version` `{revision.get('version')}`은 MAJOR.MINOR.PATCH여야 한다")
            if wikilib.date_str(revision.get("date")) is None:
                self.error(where, "`date`는 YYYY-MM-DD 날짜여야 한다")
            items = revision.get("items")
            grades = []
            if items is not None:
                if not isinstance(items, dict) or not items:
                    self.error(where, "`items`는 항목 ID → 등급이어야 한다")
                else:
                    for item_id, grade in items.items():
                        if item_id != OUTSIDE and not re.fullmatch(wikilib.ITEM_ID, str(item_id)):
                            self.error(where, f"`{item_id}`는 항목 ID나 `{OUTSIDE}`여야 한다")
                        if grade not in GRADES:
                            self.error(where, f"`{item_id}`의 등급 `{grade}`는 major | minor | patch 중 하나여야 한다")
                        else:
                            grades.append(grade)
            if i == 1 and current and current != (1, 0, 0):
                self.error(where, f"첫 개정은 1.0.0이다. {version_str(current)}로 시작했다")
            if previous and current:
                if current <= previous:
                    self.error(where, f"버전이 순서대로가 아니다: {version_str(previous)} 다음에 {version_str(current)}")
                elif not grades:
                    self.error(where, "두 번째 개정부터는 `items`가 있어야 한다")
                else:
                    expected = bump_version(previous, max(grades, key=GRADES.index))
                    if current != expected:
                        self.error(where, f"가장 큰 등급으로 올린 버전은 {version_str(expected)}다({version_str(previous)} 다음)")
            previous = current
        last = revisions[-1].get("version") if isinstance(revisions[-1], dict) else None
        if version and last != meta.get("version"):
            self.error(rel, f"`version` {meta.get('version')}이 개정 기록의 마지막 버전 {last}와 다르다")
        return version

    def check_proposal_revisions(self, rel: str, revisions) -> None:
        """개정 기록 파일이 frontmatter의 개정 기록과 같은지 본다. 최신 버전이 위에 있다."""
        if not isinstance(revisions, list) or not all(isinstance(r, dict) for r in revisions):
            return  # frontmatter 오류는 check_proposal_meta가 낸다
        sections = split_revision_sections((self.root / rel).read_text(encoding="utf-8"))
        titles = []
        for title, _ in sections:
            m = REVISION_TITLE_RE.match(title)
            if not m or parse_version(m.group(1)) is None or wikilib.date_str(m.group(2)) is None:
                self.error(rel, f"버전 절 제목 `{title}`은 `1.1.0 (YYYY-MM-DD)` 형식이어야 한다")
                return
            titles.append((m.group(1), m.group(2)))
        expected = [(str(r.get("version")), wikilib.date_str(r.get("date"))) for r in reversed(revisions)]
        if titles != expected:
            show = lambda pairs: ", ".join(f"{v} ({d})" for v, d in pairs) or "없음"
            self.error(rel, f"버전 절이 기획서의 개정 기록과 다르다. 최신 버전부터 {show(expected)}여야 하는데 {show(titles)}다")
            return
        for (title, body), revision in zip(sections, reversed(revisions)):
            where = f"{rel} {title.split()[0]}"
            entries, stray, duplicates = revision_entries(body)
            items = revision.get("items")
            if not isinstance(items, dict):
                if entries:
                    self.error(where, "첫 개정에는 항목 줄을 두지 않는다. 등급을 매긴 개정이 아니다")
                continue
            for line in stray:
                self.error(where, f"`{line.strip()}`은 항목 줄 형식이 아니다. "
                                  "`- **[ID] 이름** (추가|수정|삭제, 등급)`이나 `- **항목 밖** (수정, 등급)` 아래에 설명을 들여 쓴다")
            for key in sorted(set(duplicates)):
                self.error(where, f"`{key}`가 두 번 있다")
            for key in sorted(set(items) - set(entries)):
                self.error(where, f"`{key}`의 변경 설명이 없다")
            for key in sorted(set(entries) - set(items)):
                self.error(where, f"`{key}`는 기획서 개정 기록에 없는 항목이다")
            for key in sorted(set(entries) & set(items)):
                entry = entries[key]
                if entry["grade"] != items[key]:
                    self.error(where, f"`{key}`의 등급 `{entry['grade']}`가 기획서 개정 기록의 `{items[key]}`와 다르다")
                if entry["action"] not in ACTIONS:
                    self.error(where, f"`{key}`의 `{entry['action']}`은 {' | '.join(ACTIONS)} 중 하나여야 한다")
                elif key == OUTSIDE and entry["action"] != "수정":
                    self.error(where, f"`{OUTSIDE}`(항목 밖)은 `수정`만 쓴다")
                if not entry["described"]:
                    self.error(where, f"`{key}`에 무엇이 바뀌었는지 들여 쓴 설명이 없다")

    def check_proposal_sources(self, rel: str, version, item_ids: set[str]) -> None:
        try:
            data = wikilib.yaml.safe_load((self.root / rel).read_text(encoding="utf-8"))
        except wikilib.yaml.YAMLError as e:
            self.error(rel, f"읽을 수 없다: {e}")
            return
        if not isinstance(data, dict) or not isinstance(data.get("items"), dict):
            self.error(rel, "`version`과 `items`(항목 ID → 근거 경로 목록)가 있어야 한다")
            return
        if version and parse_version(str(data.get("version"))) != version:
            self.error(rel, f"`version` {data.get('version')}이 기획서의 버전 {version_str(version)}과 다르다")
        cited: set[str] = set()
        for key, paths in data["items"].items():
            where = f"{rel} {key}"
            if key != OUTSIDE and key not in item_ids:
                self.error(where, "기획서에 없는 항목이다")
            if not isinstance(paths, list) or not paths:
                self.error(where, "근거 경로가 1개 이상인 목록이어야 한다")
                continue
            for path in paths:
                path = nfc(path) if isinstance(path, str) else path
                cited.add(path)
                self.check_proposal_source(where, key, path)
        self.check_proposal_lag(rel, cited)

    def check_proposal_source(self, where: str, key: str, path) -> None:
        if not isinstance(path, str) or path not in self.files:
            self.error(where, f"근거 `{path}`가 없다")
            return
        if path.startswith(wikilib.DECISIONS_DIR + "/"):
            data = self.decisions.get(path, {})
            if data.get("kind") == "tech":
                self.error(where, f"근거 `{path}`는 `tech` 결정이다. 기획서는 `product` 결정만 쓴다")
            if data.get("status") == "superseded":
                self.warning(where, f"근거 `{path}`가 `{data.get('superseded_by')}`로 대체됐다. proposal로 기획서를 갱신한다")
        elif path.startswith(wikilib.OPEN_QUESTIONS_DIR + "/"):
            if path in self.open_questions and not self.open_product_questions(path):
                self.warning(where, f"근거 `{path}`의 `product` 미결이 모두 해소됐다. proposal로 TBD를 갱신한다")
        elif path.startswith(wikilib.BASELINE_DIR + "/"):
            if key != OUTSIDE:
                self.error(where, f"이관 기준선 `{path}`는 `{OUTSIDE}`에만 쓴다")
        else:
            self.error(where, f"근거 `{path}`는 결정, 미결, 이관 기준선이어야 한다")

    def open_product_questions(self, rel: str) -> list[dict]:
        items = self.open_questions.get(rel, {}).get("items")
        if not isinstance(items, list):
            return []
        return [i for i in items if isinstance(i, dict) and i.get("kind") == "product" and i.get("status") == "open"]

    def check_proposal_lag(self, rel: str, cited: set[str]) -> None:
        """대응표에 없는 유효한 기획 결정과 열린 기획 미결을 경고한다."""
        for path, data in sorted(self.decisions.items()):
            if data.get("status") == "decided" and data.get("kind") == "product" and path not in cited:
                self.warning(rel, f"기획서에 반영하지 않은 결정 `{path}`가 있다. proposal로 기획서를 갱신한다")
        for path in sorted(self.open_questions):
            if path not in cited and self.open_product_questions(path):
                self.warning(rel, f"기획서에 반영하지 않은 미결 `{path}`가 있다. proposal로 기획서를 갱신한다")

    # PR 변경 검사

    def check_changes(self, base: str) -> None:
        out = subprocess.run(
            ["git", "-C", str(self.root), "diff", "--name-status", "--no-renames", "-z", f"{base}...HEAD"],
            check=True,
            capture_output=True,
        ).stdout.decode("utf-8")
        fields = [f for f in out.split("\0") if f]
        for status, raw_rel in zip(fields[0::2], fields[1::2]):
            rel = nfc(raw_rel)
            # `.gitkeep`은 빈 폴더를 남기는 자리표시자라 원본이 아니다. 폴더 구조를 바꿀 때 지울 수 있다
            if rel.startswith("raw/") and posixpath.basename(rel) != ".gitkeep" and status in ("M", "D", "T"):
                action = "지웠다" if status == "D" else "고쳤다"
                self.error(rel, f"raw/의 기존 파일을 {action}. 원본은 넣은 뒤 고치거나 지우지 않는다")
            if wikilib.is_generated(rel) and status in ("A", "M", "T"):
                self.error(rel, "생성 파일을 추가하거나 고쳤다. merge 뒤 CI가 다시 만든다")
            if rel.startswith("raw/notes/") and rel.endswith(".md") and status == "A":
                self.check_note(rel, self.root / raw_rel)
            if rel.startswith(wikilib.ACTION_ITEMS_DIR + "/") and rel.endswith(".md") and status in ("A", "M"):
                self.check_new_action_items(rel, self.root / raw_rel)
            if rel == wikilib.PROPOSAL_FILE and status == "D":
                self.error(rel, "기획서를 지웠다")
            if rel == wikilib.PROPOSAL_FILE and status in ("M", "T"):
                self.check_proposal_revision(base, rel)
            if rel == wikilib.PROPOSAL_REVISIONS and status == "D":
                self.error(rel, "개정 기록을 지웠다")
            if rel == wikilib.PROPOSAL_REVISIONS and status in ("M", "T"):
                self.check_revision_log_frozen(base, rel)
            if rel == wikilib.DIAGNOSES_FILE and status == "D":
                self.error(rel, "판정 기록을 지웠다")
            if rel == wikilib.DIAGNOSES_FILE and status in ("M", "T"):
                self.check_diagnoses_frozen(base, rel)

    def check_proposal_revision(self, base: str, rel: str) -> None:
        """본문이 바뀌면 개정 기록이 하나 늘고, 바뀐 항목마다 등급이 있어야 한다. 손으로 고친 기획서를 막는다."""
        old = subprocess.run(
            ["git", "-C", str(self.root), "show", f"{base}:{rel}"], capture_output=True,
        )
        if old.returncode != 0:
            return
        with_errors = len(self.errors)
        before = self.load_proposal(rel, old.stdout.decode("utf-8"))
        after = self.load_proposal(rel, (self.root / rel).read_text(encoding="utf-8"))
        del self.errors[with_errors:]  # 형식 오류는 check_docs가 낸다
        if before is None or after is None:
            return
        (old_meta, old_body), (new_meta, new_body) = before, after
        old_revisions = old_meta.get("revisions") if isinstance(old_meta.get("revisions"), list) else []
        new_revisions = new_meta.get("revisions") if isinstance(new_meta.get("revisions"), list) else []
        if new_revisions[: len(old_revisions)] != old_revisions:
            self.error(rel, "기존 개정 기록을 고쳤다. 개정 기록은 끝에만 더한다")
            return
        added_revisions = new_revisions[len(old_revisions):]

        old_split, new_split = wikilib.split_items(old_body), wikilib.split_items(new_body)
        added = set(new_split.items) - set(old_split.items)
        removed = set(old_split.items) - set(new_split.items)
        changed = {i for i in set(old_split.items) & set(new_split.items) if old_split.items[i] != new_split.items[i]}
        if old_split.outside != new_split.outside:
            changed.add(OUTSIDE)
        touched = added | removed | changed

        if not touched:
            if added_revisions:
                self.error(rel, "본문이 바뀌지 않았는데 개정 기록을 더했다")
            return
        if len(added_revisions) != 1 or not isinstance(added_revisions[0], dict):
            self.error(rel, "본문을 고치면 개정 기록을 하나 더한다. 기획서는 proposal 규칙으로만 고친다")
            return
        items = added_revisions[0].get("items")
        items = items if isinstance(items, dict) else {}
        for item_id in sorted(touched - set(items)):
            self.error(rel, f"바뀐 `{item_id}`의 등급이 개정 기록에 없다")
        for item_id in sorted(set(items) - touched):
            self.error(rel, f"바뀌지 않은 `{item_id}`에 등급을 매겼다")
        for item_id in sorted(added):
            if items.get(item_id) not in ("minor", "major"):
                self.error(rel, f"새 항목 `{item_id}`는 `minor` 이상이다")
        for item_id in sorted(removed):
            if item_id in items and items[item_id] != "major":
                self.error(rel, f"지운 항목 `{item_id}`는 `major`다")
        self.check_revision_actions(str(added_revisions[0].get("version")), added, removed, changed)

    def check_revision_actions(self, version: str, added: set[str], removed: set[str], changed: set[str]) -> None:
        """개정 기록 맨 위 절의 추가·수정·삭제가 실제 본문 변경과 같은지 본다. 절이나 항목 줄이 없는 것은 check_docs가 낸다."""
        rel = wikilib.PROPOSAL_REVISIONS
        if rel not in self.files:
            return
        sections = split_revision_sections((self.root / rel).read_text(encoding="utf-8"))
        if not sections or sections[0][0].split()[0] != version:
            return
        title, body = sections[0]
        entries, _, _ = revision_entries(body)
        actual = {**{i: "추가" for i in added}, **{i: "삭제" for i in removed}, **{i: "수정" for i in changed}}
        for key in sorted(set(entries) & set(actual)):
            if entries[key]["action"] != actual[key]:
                self.error(f"{rel} {title.split()[0]}", f"`{key}`의 하는 일은 `{actual[key]}`이다(적은 값: `{entries[key]['action']}`)")

    def check_revision_log_frozen(self, base: str, rel: str) -> None:
        """기존 버전 절은 고치지 않는다. 새 버전 절은 맨 위에만 더한다."""
        old = subprocess.run(
            ["git", "-C", str(self.root), "show", f"{base}:{rel}"], capture_output=True,
        )
        if old.returncode != 0:
            return
        old_sections = split_revision_sections(old.stdout.decode("utf-8"))
        new_sections = split_revision_sections((self.root / rel).read_text(encoding="utf-8"))
        if len(new_sections) < len(old_sections) or new_sections[len(new_sections) - len(old_sections):] != old_sections:
            self.error(rel, "기존 버전 절을 고쳤다. 개정 기록은 새 버전 절만 맨 위에 더한다")

    def check_diagnoses_frozen(self, base: str, rel: str) -> None:
        """판정 기록은 끝에 덧붙이기만 한다."""
        old = subprocess.run(
            ["git", "-C", str(self.root), "show", f"{base}:{rel}"], capture_output=True,
        )
        if old.returncode != 0:
            return
        try:
            old_items = yaml.safe_load(old.stdout.decode("utf-8")).get("items") or []
            new_items = wikilib.load_diagnoses(self.root)
        except (AttributeError, yaml.YAMLError, FormatError):
            return  # 형식 오류는 check_diagnoses가 낸다
        if new_items[: len(old_items)] != old_items:
            self.error(rel, "기존 판정을 고치거나 지웠다. 판정 기록은 끝에만 더한다")

    def check_note(self, rel: str, path: Path) -> None:
        """새로 추가한 채팅 원본에 말한 사람이 있는지 본다."""
        data = self.load(rel, path)
        if data is None:
            return
        author = data.get("author")
        if not author:
            self.error(rel, "`author`가 없거나 비어 있다. 말한 사람을 적는다")
        elif not isinstance(author, str) or author not in self.person_names | {wikilib.UNKNOWN_PERSON}:
            self.error(rel, f"`author` 값 `{author}`가 people.yml에 없다. 말한 사람 한 명의 name이나 `{wikilib.UNKNOWN_PERSON}`을 적는다")


    def check_new_action_items(self, rel: str, path: Path) -> None:
        """새로 추가하거나 고친 액션 아이템의 담당자를 본다.

        frontmatter와 항목 형식 오류는 check_docs가 이미 내므로 여기서는 담당자만 본다.
        """
        try:
            data = wikilib.parse_frontmatter(path)
        except FormatError:
            return
        items = data.get("items")
        if not isinstance(items, list):
            return
        for i, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                continue
            where = f"{rel} items[{i}]"
            if "assignee" not in item:
                self.error(where, f"필수 필드 `assignee`가 없다. 정해지지 않았으면 `[{wikilib.UNDECIDED_PERSON}]`으로 쓴다")
            else:
                self.assignee(where, item["assignee"])


def main() -> int:
    parser = argparse.ArgumentParser(description="위키 문서 형식 검사")
    parser.add_argument("--root", type=Path, default=wikilib.REPO_ROOT)
    parser.add_argument("--base", help="PR의 base ref. 주면 raw/와 생성 파일 변경도 검사한다")
    args = parser.parse_args()

    try:
        checker = Checker(args.root.resolve())
    except FormatError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    checker.check_docs()
    if args.base:
        checker.check_changes(args.base)

    # GitHub Actions에서는 경고를 PR 화면에 주석으로 띄운다
    prefix = "::warning::" if os.environ.get("GITHUB_ACTIONS") == "true" else "warning: "
    for message in checker.warnings:
        print(f"{prefix}{message}")
    for message in checker.errors:
        print(f"error: {message}", file=sys.stderr)
    if checker.errors:
        print(f"\n형식 검사 실패: {len(checker.errors)}건", file=sys.stderr)
        return 1
    print("형식 검사 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
