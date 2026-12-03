"""scripts/의 형식 검사, 생성, 위키 점검 스크립트 테스트.

    python -m unittest discover -s scripts/tests
"""

from __future__ import annotations

import datetime as dt
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

import yaml

SCRIPTS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS))

import check  # noqa: E402
import generate  # noqa: E402
import report  # noqa: E402
import wikilib  # noqa: E402

REPO = SCRIPTS.parent
SOURCE = "raw/baseline/2026-11-06-mvp-prd.md"
# domains.yml에 없는 도메인. TempRepo가 실제 domains.yml을 복사하므로 실제 도메인이 될 수 있는 이름(예: payment)은 쓰지 않는다
UNKNOWN_DOMAIN = "not-a-domain"
# 테스트용 팀원 목록. 실제 people.yml이 바뀌어도 테스트가 흔들리지 않게 따로 둔다
PEOPLE = "- name: 홍길동\n  github: gildong\n  role: [android]\n- name: 김철수\n  role: [design]\n"

# 템플릿의 빈 값을 채울 샘플
SAMPLE = {
    "title": "방 이름 정책",
    "decided_at": "2026-11-06",
    "source": SOURCE,
    "durability": "permanent",
    "kind": "product",
    "task": "방 이름 검증 추가",
    "assignee": ["홍길동", wikilib.UNDECIDED_PERSON],
    "question": "방 변경 시 라벨인가 툴팁인가",
    "date": "2026-11-06",
    "author": "홍길동",
    "domains": ["room"],
    "platforms": ["server", "android", "ios"],
    "attendees": ["홍길동"],
}


def frontmatter_lines(template: str) -> list[str]:
    text = (REPO / "templates" / template).read_text(encoding="utf-8")
    return text.split("---\n")[1].splitlines()


def template_keys(template: str) -> set[str]:
    """주석으로 처리하지 않은 키(필수 필드). items 아래 키는 `items.` 접두어를 붙인다."""
    keys = set()
    for line in frontmatter_lines(template):
        m = re.match(r"^(\s*)(?:- )?(\w+):", line)
        if m:
            keys.add(("items." if m.group(1) else "") + m.group(2))
    return keys - {"items"}


def template_enum(template: str, key: str) -> set[str]:
    """`status: open  # open(...) | done(...)` 같은 주석에서 값 목록을 뽑는다."""
    for line in frontmatter_lines(template):
        m = re.match(rf"^\s*{key}:[^#]*#\s*(.+)$", line)
        if m:
            return set(re.findall(r"([a-z_]+)\(", m.group(1)))
    raise AssertionError(f"{template}에 {key} 주석이 없다")


def fill(value, key=None):
    if isinstance(value, dict):
        return {k: fill(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [fill(v) for v in value] if value else SAMPLE[key]
    if value is None:
        return SAMPLE[key]
    return value


def filled_template(template: str) -> str:
    text = (REPO / "templates" / template).read_text(encoding="utf-8")
    _, fm, body = text.split("---\n", 2)
    data = fill(yaml.safe_load(fm))
    return "---\n" + yaml.safe_dump(data, allow_unicode=True, sort_keys=False) + "---\n" + body


class TempRepo:
    def __init__(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        shutil.copy(REPO / "domains.yml", self.root / "domains.yml")
        shutil.copy(REPO / "platform-repository.yml", self.root / "platform-repository.yml")
        self.write("people.yml", PEOPLE)
        self.write(SOURCE, "# MVP PRD\n")

    def write(self, rel: str, content: str) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def doc(self, rel: str, frontmatter: dict, body: str = "") -> Path:
        fm = yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False)
        return self.write(rel, f"---\n{fm}---\n{body}")

    def errors(self, base: str | None = None) -> list[str]:
        checker = check.Checker(self.root)
        checker.check_docs()
        if base:
            checker.check_changes(base)
        return checker.errors

    def git(self, *args: str) -> None:
        subprocess.run(
            ["git", "-c", "user.name=test", "-c", "user.email=test@example.com", *args],
            cwd=self.root, check=True, capture_output=True,
        )

    def commit_base(self) -> None:
        """지금 파일을 main에 커밋하고 PR 브랜치로 옮긴다."""
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.git("checkout", "-q", "-b", "pr")

    def commit_base_from_head(self) -> None:
        """PR 브랜치를 main에 합치고 새 PR 브랜치로 옮긴다."""
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "pr")
        self.git("checkout", "-q", "-B", "pr")

    def commit_pr(self) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "pr")

    def cleanup(self):
        self.dir.cleanup()


def decision(**overrides) -> dict:
    data = {
        "title": "방 이름 정책",
        "status": "decided",
        "kind": "product",
        "decided_at": "2026-11-06",
        "domains": ["room"],
        "platforms": ["server", "android", "ios"],
        "source": SOURCE,
        "durability": "permanent",
    }
    data.update(overrides)
    return {k: v for k, v in data.items() if v is not ...}


class RepoTestCase(unittest.TestCase):
    def setUp(self):
        self.repo = TempRepo()

    def tearDown(self):
        self.repo.cleanup()

    def assertHasError(self, errors: list[str], fragment: str):
        self.assertTrue(any(fragment in e for e in errors), f"`{fragment}` 오류가 없다: {errors}")


class TemplateTest(RepoTestCase):
    """템플릿과 검사 코드가 어긋나지 않는지 본다."""

    def test_filled_templates_pass(self):
        self.repo.write("wiki/decisions/2026-11-06-방-이름-정책.md", filled_template("decision.md"))
        self.repo.write("wiki/action-items/baseline/2026-11-06-mvp-prd.md", filled_template("action-items.md"))
        self.repo.write("wiki/open-questions/baseline/2026-11-06-mvp-prd.md", filled_template("open-questions.md"))
        self.assertEqual(self.repo.errors(), [])
        generate.generate(self.repo.root)

    def test_required_fields_match(self):
        self.assertEqual(template_keys("decision.md"), set(check.DECISION_REQUIRED))
        self.assertEqual(
            template_keys("action-items.md"),
            {k for k in check.ACTION_REQUIRED if k != "items"} | {f"items.{k}" for k in check.NEW_ACTION_ITEM_REQUIRED},
        )
        self.assertLess(set(check.ACTION_ITEM_REQUIRED), set(check.NEW_ACTION_ITEM_REQUIRED))
        self.assertEqual(
            template_keys("open-questions.md"),
            {k for k in check.OPEN_QUESTION_REQUIRED if k != "items"}
            | {f"items.{k}" for k in check.OPEN_QUESTION_ITEM_REQUIRED},
        )

    def test_status_values_match(self):
        self.assertEqual(template_enum("decision.md", "status"), set(check.DECISION_STATUS))
        self.assertEqual(template_enum("decision.md", "durability"), set(check.DURABILITY))
        self.assertEqual(template_enum("decision.md", "kind"), set(check.KINDS))
        self.assertEqual(template_enum("open-questions.md", "kind"), set(check.KINDS))
        self.assertEqual(template_enum("action-items.md", "status"), set(check.ACTION_STATUS))
        self.assertEqual(template_enum("open-questions.md", "status"), set(check.OPEN_QUESTION_STATUS))


class UnicodeTest(RepoTestCase):
    """macOS(NFD)에서 만든 한글 파일 이름과 NFC로 적은 경로를 같게 다룬다."""

    def test_nfd_file_with_nfc_source(self):
        nfc_source = "raw/meetings/2026-11-10-결제-정책.md"
        self.repo.write(unicodedata.normalize("NFD", nfc_source), "# 회의록\n")
        self.repo.doc("wiki/decisions/2026-11-10-환불.md", decision(source=nfc_source, decided_at="2026-11-10"))
        self.assertEqual(self.repo.errors(), [])

    def test_nfd_decision_file(self):
        name = unicodedata.normalize("NFD", "wiki/decisions/2026-11-06-방-이름-정책.md")
        self.repo.doc(name, decision())
        self.assertEqual(self.repo.errors(), [])
        page = generate.generate(self.repo.root)["wiki/domains/room.md"]
        self.assertIn("(../decisions/2026-11-06-방-이름-정책.md)", page)


class CheckTest(RepoTestCase):
    def test_decision_errors(self):
        self.repo.doc("wiki/decisions/a.md", decision(status="proposed"))
        self.repo.doc("wiki/decisions/b.md", decision(domains=[]))
        self.repo.doc("wiki/decisions/c.md", decision(domains=[UNKNOWN_DOMAIN]))
        self.repo.doc("wiki/decisions/d.md", decision(source="raw/baseline/없음.md"))
        self.repo.doc("wiki/decisions/e.md", decision(durability=..., decided_at="2026-13-01"))
        self.repo.doc("wiki/decisions/f.md", decision(supersedes=None))
        self.repo.doc("wiki/decisions/g.md", decision(platforms=["web"]))
        self.repo.write("wiki/decisions/h.md", "# frontmatter 없음\n")
        self.repo.doc("wiki/decisions/i.md", decision(supersedes=["wiki/decisions/a.md", "wiki/decisions/a.md"]))
        self.repo.doc("wiki/decisions/j.md", decision(
            status="superseded", superseded_by=["wiki/decisions/a.md", "wiki/decisions/b.md"]))
        errors = self.repo.errors()
        self.assertHasError(errors, "a.md: `status` 값 `proposed`")
        self.assertHasError(errors, "b.md: `domains`가 1개 이상")
        self.assertHasError(errors, f"c.md: 도메인 `{UNKNOWN_DOMAIN}`이 domains.yml에 없다")
        self.assertHasError(errors, "d.md: `source`가 가리키는 파일")
        self.assertHasError(errors, "e.md: 필수 필드 `durability`")
        self.assertHasError(errors, "e.md: `decided_at`은 YYYY-MM-DD")
        self.assertHasError(errors, "f.md: `supersedes` 값이 비어 있다")
        self.assertHasError(errors, "g.md: `platforms` 값 `web`")
        self.assertHasError(errors, "h.md: frontmatter가 없다")
        self.assertHasError(errors, "i.md: `supersedes`에 `wiki/decisions/a.md`가 두 번 있다")
        self.assertHasError(errors, "j.md: `superseded_by`는 경로 하나여야 한다")

    def test_decision_file_name_and_platforms(self):
        self.repo.doc("wiki/decisions/2026-11-07-날짜-다름.md", decision())
        self.repo.doc("wiki/decisions/날짜-없음.md", decision())
        self.repo.doc("wiki/decisions/2026-11-06-플랫폼-없음.md", decision(platforms=[]))
        errors = self.repo.errors()
        self.assertHasError(errors, "2026-11-07-날짜-다름.md: 파일 이름의 날짜 2026-11-07가 `decided_at` 2026-11-06와 다르다")
        self.assertHasError(errors, "날짜-없음.md: 파일 이름은 `YYYY-MM-DD-제목.md`")
        self.assertHasError(errors, "2026-11-06-플랫폼-없음.md: `platforms`가 1개 이상")

    def test_decision_kind(self):
        self.repo.doc("wiki/decisions/2026-11-06-종류-없음.md", decision(kind=...))
        self.repo.doc("wiki/decisions/2026-11-06-종류-틀림.md", decision(kind="contract"))
        self.repo.doc("wiki/decisions/2026-11-06-한-플랫폼.md", decision(kind="tech", platforms=["android", "design"]))
        self.repo.doc("wiki/decisions/2026-11-06-공통-계약.md", decision(kind="tech", platforms=["server", "android"]))
        self.repo.doc("wiki/decisions/2026-11-06-한-플랫폼-기획.md", decision(platforms=["android"]))
        errors = self.repo.errors()
        self.assertHasError(errors, "2026-11-06-종류-없음.md: 필수 필드 `kind`")
        self.assertHasError(errors, "2026-11-06-종류-틀림.md: `kind` 값 `contract`")
        self.assertHasError(errors, "2026-11-06-한-플랫폼.md: `tech` 결정은 `platforms`에 android, ios, server 중 2개 이상")
        self.assertFalse(any("공통-계약.md" in e for e in errors), errors)
        self.assertFalse(any("한-플랫폼-기획.md" in e for e in errors), errors)

    def test_supersede_links(self):
        old = "wiki/decisions/2026-10-01-덱.md"
        new = "wiki/decisions/2026-11-06-덱.md"
        # 새 결정만 supersedes를 달고 옛 결정은 그대로 둔, 반만 처리한 대체
        self.repo.doc(old, decision(decided_at="2026-10-01"))
        self.repo.doc(new, decision(supersedes=old))
        self.repo.doc("wiki/decisions/2026-11-06-상태만.md", decision(status="superseded"))
        self.repo.doc("wiki/decisions/2026-11-06-포인터만.md", decision(superseded_by=new))
        # 여러 결정을 대체한 새 결정에서 목록의 이전 결정 하나만 superseded_by를 안 단 경우
        old_a = "wiki/decisions/2026-10-01-방-가.md"
        old_b = "wiki/decisions/2026-10-01-방-나.md"
        many = "wiki/decisions/2026-11-06-방.md"
        self.repo.doc(old_a, decision(decided_at="2026-10-01", status="superseded", superseded_by=many))
        self.repo.doc(old_b, decision(decided_at="2026-10-01"))
        self.repo.doc(many, decision(supersedes=[old_a, old_b]))
        # superseded_by로 새 결정을 가리키지만 새 결정의 supersedes 목록에 없는 결정
        stray = "wiki/decisions/2026-10-01-방-다.md"
        self.repo.doc(stray, decision(decided_at="2026-10-01", status="superseded", superseded_by=many))
        errors = self.repo.errors()
        self.assertHasError(errors, f"{new}: 이 결정이 대체한 `{old}`의 `superseded_by`가 이 결정을 가리키지 않는다")
        self.assertHasError(errors, "상태만.md: `superseded`이면 `superseded_by`가 있어야 한다")
        self.assertHasError(errors, "포인터만.md: `superseded_by`가 있으면 `status`가 `superseded`여야 한다")
        self.assertHasError(errors, f"포인터만.md: 이 결정을 대체한 `{new}`의 `supersedes`에 이 결정이 없다")
        self.assertHasError(errors, f"{many}: 이 결정이 대체한 `{old_b}`의 `superseded_by`가 이 결정을 가리키지 않는다")
        self.assertFalse(any(e.startswith(f"{many}: 이 결정이 대체한 `{old_a}`") for e in errors), errors)
        self.assertHasError(errors, f"{stray}: 이 결정을 대체한 `{many}`의 `supersedes`에 이 결정이 없다")

    def test_supersede_links_complete(self):
        old = "wiki/decisions/2026-10-01-덱.md"
        new = "wiki/decisions/2026-11-06-덱.md"
        self.repo.doc(old, decision(decided_at="2026-10-01", status="superseded", superseded_by=new))
        self.repo.doc(new, decision(supersedes=old))
        # 새 결정 하나가 이전 결정 둘을 목록으로 대체
        old_a = "wiki/decisions/2026-10-01-방-가.md"
        old_b = "wiki/decisions/2026-10-01-방-나.md"
        many = "wiki/decisions/2026-11-06-방.md"
        self.repo.doc(old_a, decision(decided_at="2026-10-01", status="superseded", superseded_by=many))
        self.repo.doc(old_b, decision(decided_at="2026-10-01", status="superseded", superseded_by=many))
        self.repo.doc(many, decision(supersedes=[old_a, old_b]))
        self.assertEqual(self.repo.errors(), [])

    def test_supersede_split_rejected(self):
        # 결정 하나를 두 결정으로 나눠 대체(1:N)하면 superseded_by가 하나만 가리켜 다른 쪽 짝이 맞지 않는다
        old = "wiki/decisions/2026-10-01-덱.md"
        new_a = "wiki/decisions/2026-11-06-덱-가.md"
        new_b = "wiki/decisions/2026-11-06-덱-나.md"
        self.repo.doc(old, decision(decided_at="2026-10-01", status="superseded", superseded_by=new_a))
        self.repo.doc(new_a, decision(supersedes=old))
        self.repo.doc(new_b, decision(supersedes=old))
        errors = self.repo.errors()
        self.assertEqual(len(errors), 1, errors)
        self.assertHasError(errors, f"{new_b}: 이 결정이 대체한 `{old}`의 `superseded_by`가 이 결정을 가리키지 않는다")

    def test_supersede_cycle(self):
        a = "wiki/decisions/2026-11-06-가.md"
        b = "wiki/decisions/2026-11-06-나.md"
        c = "wiki/decisions/2026-11-06-다.md"
        # 짝은 모두 맞지만 가 → 나 → 다 → 가로 돌아 decided 결정이 없다
        self.repo.doc(a, decision(status="superseded", supersedes=c, superseded_by=b))
        self.repo.doc(b, decision(status="superseded", supersedes=a, superseded_by=c))
        self.repo.doc(c, decision(status="superseded", supersedes=b, superseded_by=a))
        self.repo.doc("wiki/decisions/2026-11-06-자기.md", decision(
            status="superseded",
            supersedes="wiki/decisions/2026-11-06-자기.md",
            superseded_by="wiki/decisions/2026-11-06-자기.md",
        ))
        errors = self.repo.errors()
        self.assertEqual(len(errors), 2, errors)
        self.assertHasError(errors, f"{a}: 대체 관계가 순환한다: {a} → {b} → {c} → {a}")
        self.assertHasError(errors, "자기.md: 대체 관계가 순환한다")

    def test_links_point_to_decisions(self):
        self.repo.doc("wiki/decisions/2026-11-06-원본-대체.md", decision(status="superseded", superseded_by=SOURCE))
        self.repo.doc("wiki/open-questions/baseline/2026-11-06-mvp-prd.md", {
            "source": SOURCE,
            "items": [{"question": "q", "domains": ["deck"], "kind": "product", "status": "resolved", "resolved_by": SOURCE}],
        })
        errors = self.repo.errors()
        self.assertHasError(errors, "원본-대체.md: `superseded_by`는 `wiki/decisions/` 아래 결정 문서")
        self.assertHasError(errors, "items[1]: `resolved_by`는 `wiki/decisions/` 아래 결정 문서")

    def test_path_mirrors_source(self):
        self.repo.doc("wiki/open-questions/meetings/다른-이름.md", {
            "source": SOURCE,
            "items": [{"question": "q", "domains": ["deck"], "kind": "product", "status": "open", "resolved_by": SOURCE}],
        })
        self.repo.doc("wiki/action-items/baseline/2026-11-06-mvp-prd.md", {
            "source": SOURCE, "items": [{"task": "t", "assignee": ["홍길동"], "status": "open"}],
        })
        errors = self.repo.errors()
        self.assertHasError(errors, "다른-이름.md: 경로는 원본 경로를 따라 `wiki/open-questions/baseline/2026-11-06-mvp-prd.md`여야 한다")
        self.assertHasError(errors, "items[1]: `resolved_by`는 `resolved`일 때만 쓴다")
        self.assertFalse(any("wiki/action-items/" in e for e in errors), errors)

    def test_domains_file(self):
        self.repo.write("domains.yml", "- name: room\n  scope: 방\n- name: Push_Notification\n  scope: 푸시\n- name: room\n  scope: 중복\n")
        errors = self.repo.errors()
        self.assertHasError(errors, "domains.yml: 도메인 이름 `Push_Notification`은 영어 소문자와 하이픈으로 쓴다")
        self.assertHasError(errors, "domains.yml: 도메인 `room`이 두 번 있다")

    def test_repositories_file(self):
        self.repo.write("platform-repository.yml", (
            "- platform: server\n  url: https://github.com/org/Server\n"
            "- platform: server\n  url: https://github.com/org/server-2\n"
            "- platform: design\n  url: https://github.com/org/design\n"
            "- platform: android\n  url: git@github.com:org/android.git\n"
            "- platform: ios\n  url: https://github.com/other/server\n"
        ))
        errors = self.repo.errors()
        self.assertHasError(errors, "platform-repository.yml: 플랫폼 `server`이 두 번 있다")
        self.assertHasError(errors, "platform-repository.yml: `platform` 값 `design`은")
        self.assertHasError(errors, "platform-repository.yml: `url` `git@github.com:org/android.git`은")
        self.assertHasError(errors, "platform-repository.yml: 레포 이름 `server`이 두 번 있다")

    def test_repository_name(self):
        repo = wikilib.Repository("server", "https://github.com/mash-up-kr/Team-MINO-Node")
        self.assertEqual(repo.name, "Team-MINO-Node")

    def test_tech_platforms_follow_repositories(self):
        # 레포가 없는 플랫폼은 `tech` 결정의 2개에 세지 않는다
        self.repo.write("platform-repository.yml", (
            "- platform: server\n  url: https://github.com/org/server\n"
            "- platform: android\n  url: https://github.com/org/android\n"
        ))
        self.repo.doc("wiki/decisions/2026-11-06-앱-공통.md", decision(kind="tech", platforms=["android", "ios"]))
        self.repo.doc("wiki/decisions/2026-11-06-서버-앱.md", decision(kind="tech", platforms=["server", "android"]))
        errors = self.repo.errors()
        self.assertHasError(errors, "2026-11-06-앱-공통.md: `tech` 결정은 `platforms`에 android, server 중 2개 이상")
        self.assertFalse(any("서버-앱.md" in e for e in errors), errors)

    def test_people_file(self):
        self.repo.write("people.yml", (
            "- name: 홍길동\n  github: gildong\n  role: [android]\n"
            "- name: 홍길동\n  role: [design]\n"
            "- name: 김철수\n  github: GilDong\n  role: [backend]\n"
            "- name: 이영희\n  role: [design, marketing, design]\n"
        ))
        errors = self.repo.errors()
        self.assertHasError(errors, "people.yml: 이름 `홍길동`이 두 번 있다")
        self.assertHasError(errors, "people.yml: GitHub 아이디 `GilDong`가 두 번 있다")
        self.assertHasError(errors, "people.yml: `role` 값 `backend`")
        self.assertHasError(errors, "people.yml: `이영희`의 `role`에 같은 값이 두 번 있다")
        self.assertFalse(any("`marketing`" in e for e in errors), errors)

    def test_people_file_role_not_list(self):
        self.repo.write("people.yml", "- name: 홍길동\n  role: android\n")
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "check.py"), "--root", str(self.repo.root)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, "error: people.yml: 1번째 항목의 role은 목록으로 쓴다\n")

    def test_people_file_reserved_name(self):
        self.repo.write("people.yml", PEOPLE + "- name: 알 수 없음\n  role: [ios]\n- name: 미정\n  role: [ios]\n")
        errors = self.repo.errors()
        self.assertHasError(errors, "people.yml: `알 수 없음`은 이름으로 쓸 수 없다")
        self.assertHasError(errors, "people.yml: `미정`은 이름으로 쓸 수 없다")

    def test_people_file_missing_name(self):
        self.repo.write("people.yml", "- name: 홍길동\n  role: [android]\n- role: [design]\n")
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "check.py"), "--root", str(self.repo.root)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, "error: people.yml: 2번째 항목에 name과 role이 필요하다\n")

    def test_open_question_errors(self):
        self.repo.doc("wiki/open-questions/baseline/x.md", {
            "source": SOURCE,
            "items": [
                {"question": "q1", "domains": ["deck"], "kind": "product", "status": "resolved"},
                {"question": "q2", "domains": ["deck"], "kind": "product", "status": "resolved",
                 "resolved_by": "wiki/decisions/없음.md"},
                {"question": "q3", "domains": [], "kind": "product", "status": "open"},
                {"question": "q4", "domains": ["deck"], "status": "open"},
                {"question": "q5", "domains": ["deck"], "kind": "contract", "status": "open"},
            ],
        })
        errors = self.repo.errors()
        self.assertHasError(errors, "items[1]: `resolved`이면 `resolved_by`")
        self.assertHasError(errors, "items[2]: `resolved_by`가 가리키는 파일")
        self.assertHasError(errors, "items[3]: `domains`가 1개 이상")
        self.assertHasError(errors, "items[4]: 필수 필드 `kind`")
        self.assertHasError(errors, "items[5]: `kind` 값 `contract`")

    def test_action_item_errors(self):
        self.repo.doc("wiki/action-items/baseline/x.md", {
            "source": SOURCE,
            "items": [
                {"task": "t", "status": "closed", "due": "내일"},
                {"task": "t", "assignee": "", "status": "open"},
                {"task": "t", "assignee": [], "status": "open"},
            ],
        })
        errors = self.repo.errors()
        self.assertHasError(errors, "items[1]: `status` 값 `closed`")
        self.assertHasError(errors, "items[1]: `due`는 YYYY-MM-DD")
        # 레포 전체 검사는 담당자를 보지 않는다. 담당자는 PR에서 추가하거나 고친 파일만 본다
        self.assertFalse(any("`assignee`" in e for e in errors), errors)

    def test_old_action_items_not_checked(self):
        # 담당자 목록 규칙 전에 들어간 파일. PR에서 바뀌지 않았으면 담당자를 검사하지 않는다
        old = "wiki/action-items/baseline/2026-11-06-mvp-prd.md"
        self.repo.doc(old, {"source": SOURCE, "items": [
            {"task": "t", "assignee": "디자인 팀", "status": "open"},
            {"task": "t", "status": "open"},
            {"task": "t", "assignee": "윤지", "status": "done"},
        ]})
        self.repo.commit_base()
        self.repo.write("raw/meetings/2026-11-10-회의.md", "# 회의\n")
        self.repo.commit_pr()
        self.assertEqual(self.repo.errors(base="main"), [])

    def test_new_action_item_assignee_errors(self):
        old = "wiki/action-items/baseline/2026-11-06-mvp-prd.md"
        self.repo.doc(old, {"source": SOURCE, "items": [{"task": "t", "assignee": "디자인 팀", "status": "open"}]})
        self.repo.commit_base()
        new_source = "raw/meetings/2026-11-10-회의.md"
        self.repo.write(new_source, "# 회의\n")
        new = "wiki/action-items/meetings/2026-11-10-회의.md"
        self.repo.doc(new, {"source": new_source, "items": [
            {"task": "t", "status": "open"},
            {"task": "t", "assignee": [], "status": "open"},
            {"task": "t", "assignee": "홍길동", "status": "open"},
            {"task": "t", "assignee": ["길동", "디자인 팀", "gildong"], "status": "open"},
            {"task": "t", "assignee": ["홍길동", "홍길동"], "status": "open"},
        ]})
        # 기존 파일을 고치면(완료 표시 등) 새 규칙으로 검사한다
        self.repo.doc(old, {"source": SOURCE, "items": [{"task": "t", "assignee": "디자인 팀", "status": "done"}]})
        self.repo.commit_pr()
        errors = self.repo.errors(base="main")
        self.assertHasError(errors, f"{new} items[1]: 필수 필드 `assignee`가 없다")
        # 빈 목록은 "줄을 뺀다" 없이 이 오류 한 건만 낸다
        self.assertEqual([e for e in errors if e.startswith(f"{new} items[2]:")],
                         [f"{new} items[2]: `assignee`는 1명 이상인 목록이어야 한다. 정해지지 않았으면 `[{wikilib.UNDECIDED_PERSON}]`으로 쓴다"])
        self.assertHasError(errors, f"{new} items[3]: `assignee`는 1명 이상인 목록이어야 한다")
        # 이름 부분, 팀 이름, GitHub 아이디는 name이 아니다
        for value in ("길동", "디자인 팀", "gildong"):
            self.assertHasError(errors, f"{new} items[4]: `assignee` 값 `{value}`이 people.yml에 없다")
        self.assertHasError(errors, f"{new} items[5]: `assignee`에 `홍길동`이 두 번 있다")
        self.assertHasError(errors, f"{old} items[1]: `assignee`는 1명 이상인 목록이어야 한다")
        # 레포 전체 검사는 같은 파일을 오류로 보지 않는다
        self.assertEqual(self.repo.errors(), [])

    def test_new_action_item_assignee_values(self):
        self.repo.commit_base()
        self.repo.doc("wiki/action-items/baseline/2026-11-06-mvp-prd.md", {
            "source": SOURCE,
            "items": [
                {"task": "t", "assignee": ["홍길동", "김철수"], "status": "open"},
                {"task": "t", "assignee": ["홍길동", wikilib.UNKNOWN_PERSON], "status": "open"},
                {"task": "t", "assignee": ["홍길동", wikilib.UNDECIDED_PERSON], "status": "open"},
                {"task": "t", "assignee": [wikilib.UNDECIDED_PERSON], "status": "open"},
            ],
        })
        self.repo.commit_pr()
        self.assertEqual(self.repo.errors(base="main"), [])

    def test_pr_changes(self):
        self.repo.write("raw/meetings/old.md", "원본\n")
        self.repo.write("raw/meetings/gone.md", "원본\n")
        self.repo.write("raw/specs/.gitkeep", "")
        self.repo.write("raw/notes/2026-11-01-예전-채팅.md", "---\ndate: 2026-11-01\n---\n예전 원본\n")
        self.repo.write("wiki/log.md", "생성\n")
        self.repo.write("wiki/domains/old.md", "생성\n")
        self.repo.commit_base()
        self.repo.write("raw/meetings/old.md", "고침\n")
        (self.repo.root / "raw/meetings/gone.md").unlink()
        (self.repo.root / "raw/specs/.gitkeep").unlink()
        self.repo.write("raw/meetings/new.md", "새 원본\n")
        self.repo.write("raw/notes/2026-11-06-작성자-있음.md", filled_template("note.md"))
        self.repo.write("raw/notes/2026-11-06-작성자-빔.md", "---\ndate: 2026-11-06\nauthor:\n---\n메시지\n")
        self.repo.write("raw/notes/2026-11-06-작성자-없음.md", "---\ndate: 2026-11-06\n---\n메시지\n")
        self.repo.write("raw/notes/2026-11-06-작성자-알-수-없음.md", "---\ndate: 2026-11-06\nauthor: 알 수 없음\n---\n메시지\n")
        self.repo.write("raw/notes/2026-11-06-작성자-목록-밖.md", "---\ndate: 2026-11-06\nauthor: 최다은\n---\n메시지\n")
        self.repo.write("raw/notes/2026-11-06-작성자-여럿.md", "---\ndate: 2026-11-06\nauthor: [홍길동, 김철수]\n---\n메시지\n")
        self.repo.write("wiki/index.md", "손으로 만듦\n")
        (self.repo.root / "wiki/log.md").unlink()
        self.repo.write("wiki/domains/room.md", "손으로 만듦\n")
        self.repo.commit_pr()
        errors = self.repo.errors(base="main")
        self.assertHasError(errors, "raw/meetings/old.md: raw/의 기존 파일을 고쳤다")
        self.assertHasError(errors, "raw/meetings/gone.md: raw/의 기존 파일을 지웠다")
        self.assertHasError(errors, "wiki/index.md: 생성 파일을 추가하거나 고쳤다")
        self.assertHasError(errors, "wiki/domains/room.md: 생성 파일을 추가하거나 고쳤다")
        self.assertHasError(errors, "raw/notes/2026-11-06-작성자-빔.md: `author`가 없거나 비어 있다")
        self.assertHasError(errors, "raw/notes/2026-11-06-작성자-없음.md: `author`가 없거나 비어 있다")
        self.assertHasError(errors, "raw/notes/2026-11-06-작성자-목록-밖.md: `author` 값 `최다은`가 people.yml에 없다")
        self.assertHasError(errors, "raw/notes/2026-11-06-작성자-여럿.md: `author` 값")
        self.assertFalse(any(n in e for e in errors for n in ("작성자-있음", "작성자-알-수-없음", "예전-채팅")), errors)
        self.assertFalse(any("raw/meetings/new.md" in e for e in errors))
        self.assertFalse(any(".gitkeep" in e for e in errors), errors)
        self.assertFalse(any("wiki/log.md" in e for e in errors))


DECIDED = "wiki/decisions/2026-11-06-방-이름-정책.md"
OPEN = "wiki/open-questions/baseline/2026-11-06-mvp-prd.md"


def proposal_meta(revisions: list[dict], version: str | None = None) -> dict:
    return {
        "version": version or revisions[-1]["version"],
        "status": "created",
        "created": "2026-12-01",
        "updated": revisions[-1]["date"],
        "revisions": revisions,
    }


def proposal_body(items: dict[str, str], overview: str = "방에 장소를 모은다.") -> str:
    """items: 항목 ID → 항목 본문. 2장 목표와 3장 항목을 함께 만든다."""
    goals = "\n".join(f"- **[{i}] 항목 {i}**: 한 줄" for i in items)
    specs = "\n\n".join(f"### [{i}] 항목 {i}\n\n- **역할**: {text}" for i, text in items.items())
    return (
        f"# GGUK 기획서\n\n# 1. 개요\n\n{overview}\n\n---\n\n# 2. 목표 / 비목표\n\n## 목표\n\n{goals}\n\n---\n\n"
        f"# 3. 기능 명세\n\n## 방\n\n{specs}\n\n---\n\n# 4. 참고 자료\n\n- **위키**: 링크\n"
    )


FIRST = {"version": "1.0.0", "date": "2026-12-01"}


def revisions_md(revisions: list[dict], actions: dict[str, str] | None = None) -> str:
    """frontmatter 개정 기록에 맞는 개정 기록 파일. actions: 항목 ID → 추가 | 수정 | 삭제(기본 수정)."""
    actions = actions or {}
    sections = []
    for revision in reversed(revisions):
        lines = [f"## {revision['version']} ({revision['date']})", ""]
        items = revision.get("items")
        if not isinstance(items, dict):
            lines.append("- 첫 기획서.")
        for key, grade in (items or {}).items():
            label = "항목 밖" if key == "*" else f"[{key}] 항목 {key}"
            lines += [f"- **{label}** ({actions.get(key, '수정')}, {grade})", "    - 바뀐 내용을 적는다.",
                      f"    - 근거: [결정](../{DECIDED})"]
        sections.append("\n".join(lines))
    return "# 기획서 개정 기록\n\n" + "\n\n".join(sections) + "\n"


class ProposalTest(RepoTestCase):
    def setUp(self):
        super().setUp()
        self.repo.doc(DECIDED, decision())
        self.repo.doc(OPEN, {"source": SOURCE, "items": [
            {"question": "라벨인가 툴팁인가", "domains": ["room"], "kind": "product", "status": "open"},
        ]})

    def write_proposal(self, meta: dict, body: str, sources: dict | None = None,
                       revisions: str | None = None, actions: dict[str, str] | None = None) -> None:
        self.repo.doc(wikilib.PROPOSAL_FILE, meta, body)
        if sources is None:
            sources = {"version": meta["version"], "items": {"*": [SOURCE], "SCR-001": [DECIDED, OPEN]}}
        self.repo.write(wikilib.PROPOSAL_SOURCES, yaml.safe_dump(sources, allow_unicode=True, sort_keys=False))
        if revisions is None:
            revisions = revisions_md(meta["revisions"], actions)
        self.repo.write(wikilib.PROPOSAL_REVISIONS, revisions)

    def checker(self) -> check.Checker:
        checker = check.Checker(self.repo.root)
        checker.check_docs()
        return checker

    def test_template_meta_passes(self):
        text = (REPO / "templates" / "proposal.md").read_text(encoding="utf-8")
        meta, _ = wikilib.split_frontmatter(text)
        revisions = (REPO / "templates" / "proposal-revisions.md").read_text(encoding="utf-8")
        self.write_proposal(meta, proposal_body({"SCR-001": "방을 만든다"}), revisions=revisions)
        self.assertEqual(self.repo.errors(), [])
        sources = yaml.safe_load((REPO / "templates" / "proposal-sources.yml").read_text(encoding="utf-8"))
        self.assertEqual(set(sources), {"version", "items"})

    def test_no_proposal_yet(self):
        checker = self.checker()
        self.assertEqual(checker.errors, [])
        self.assertEqual(checker.warnings, [])

    def test_valid_proposal(self):
        self.write_proposal(proposal_meta([FIRST]), proposal_body({"SCR-001": "방을 만든다"}))
        checker = self.checker()
        self.assertEqual(checker.errors, [])
        self.assertEqual(checker.warnings, [])

    def test_missing_pair(self):
        self.repo.doc(wikilib.PROPOSAL_FILE, proposal_meta([FIRST]), proposal_body({"SCR-001": "방"}))
        errors = self.repo.errors()
        self.assertHasError(errors, "proposal/sources.yml: 기획서, 대응표, 개정 기록은 함께 있어야 한다")
        self.assertHasError(errors, "proposal/revisions.md: 기획서, 대응표, 개정 기록은 함께 있어야 한다")

    def test_meta_errors(self):
        meta = proposal_meta([
            FIRST,
            {"version": "1.2.0", "date": "2026-12-02", "items": {"SCR-001": "minor"}},
            {"version": "1.1.0", "date": "2026-12-03", "items": {"SCR-001": "patch"}},
            {"version": "1.2.1", "date": "2026-12-04"},
            {"version": "1.3.0", "date": "2026-12-05", "items": {"SCR-001": "big", "scr": "minor"}},
        ], version="1.2.9")
        meta["status"] = "draft"
        self.write_proposal(meta, proposal_body({"SCR-001": "방"}),
                            {"version": "1.2.9", "items": {"*": [SOURCE], "SCR-001": [DECIDED]}})
        errors = self.repo.errors()
        self.assertHasError(errors, "`status`는 `created`여야 한다")
        self.assertHasError(errors, "revisions[2]: 가장 큰 등급으로 올린 버전은 1.1.0다(1.0.0 다음)")
        self.assertHasError(errors, "revisions[3]: 버전이 순서대로가 아니다: 1.2.0 다음에 1.1.0")
        self.assertHasError(errors, "revisions[4]: 두 번째 개정부터는 `items`가 있어야 한다")
        self.assertHasError(errors, "revisions[5]: `SCR-001`의 등급 `big`는")
        self.assertHasError(errors, "revisions[5]: `scr`는 항목 ID나 `*`여야 한다")
        self.assertHasError(errors, "`version` 1.2.9이 개정 기록의 마지막 버전 1.3.0와 다르다")

    def test_first_revision_is_1_0_0(self):
        meta = proposal_meta([
            {"version": "0.1.0", "date": "2026-12-01"},
            {"version": "0.2.0", "date": "2026-12-02", "items": {"SCR-001": "major"}},
        ])
        self.write_proposal(meta, proposal_body({"SCR-001": "방"}))
        errors = self.repo.errors()
        self.assertHasError(errors, "revisions[1]: 첫 개정은 1.0.0이다. 0.1.0로 시작했다")
        self.assertHasError(errors, "revisions[2]: 가장 큰 등급으로 올린 버전은 1.0.0다(0.1.0 다음)")

    def test_body_errors(self):
        body = proposal_body({"SCR-001": "방을 `RoomEntity`로 만든다", "SCR-002": "보관"})
        body = body.replace("- **[SCR-002] 항목 SCR-002**: 한 줄", "- **[SYS-001] 항목**: 한 줄")
        body += "\n<!-- 주석의 `코드`는 괜찮다 -->\n\n### [SCR-001] 다시\n"
        self.write_proposal(proposal_meta([FIRST]), body)
        errors = self.repo.errors()
        self.assertHasError(errors, "항목 `SCR-001`가 두 번 있다")
        self.assertHasError(errors, "2장 목표의 `SYS-001`가 3장 기능 명세에 없다")
        self.assertHasError(errors, "3장 기능 명세의 `SCR-002`가 2장 목표에 없다")
        self.assertHasError(errors, "본문에 코드 표기(백틱)가 있다")

    def test_strikethrough_rejected(self):
        """본문은 현재 기준만 쓴다. 주석과 코드 블록 안, 물결표 하나는 취소선이 아니다."""
        for marked in ("만료는 ~~7일~~ 14일", "만료는 <del>7일</del> 14일", "만료는 <S>7일</S> 14일"):
            self.write_proposal(proposal_meta([FIRST]), proposal_body({"SCR-001": marked}))
            self.assertHasError(self.repo.errors(), "본문에 취소선이 있다")
        body = proposal_body({"SCR-001": "3~5개\n\n<!-- ~~예전 값~~ -->\n\n~~~\n~~코드~~\n~~~\n\n<strong>굵게</strong> <section>"})
        self.write_proposal(proposal_meta([FIRST]), body)
        self.assertEqual(self.repo.errors(), [])

    def test_revision_log_must_match_meta(self):
        meta = proposal_meta([FIRST, {"version": "1.1.0", "date": "2026-12-02", "items": {"SCR-001": "minor", "*": "patch"}}])
        body = proposal_body({"SCR-001": "방"})
        self.write_proposal(meta, body, revisions=revisions_md([FIRST]))
        self.assertHasError(self.repo.errors(), "proposal/revisions.md: 버전 절이 기획서의 개정 기록과 다르다. "
                                                "최신 버전부터 1.1.0 (2026-12-02), 1.0.0 (2026-12-01)여야 하는데 1.0.0 (2026-12-01)다")
        self.write_proposal(meta, body, revisions="## 1.1.0 2026-12-02\n")
        self.assertHasError(self.repo.errors(), "버전 절 제목 `1.1.0 2026-12-02`은 `1.1.0 (YYYY-MM-DD)` 형식이어야 한다")
        text = revisions_md(meta["revisions"]).replace("(수정, minor)", "(바꿈, major)").replace(
            "- **항목 밖** (수정, patch)\n    - 바뀐 내용을 적는다.\n", "- **항목 밖** (추가, patch)\n")
        text = text.replace("## 1.0.0 (2026-12-01)\n\n- 첫 기획서.", "## 1.0.0 (2026-12-01)\n\n- **[SCR-001] 방** (추가, minor)")
        text = text.replace("## 1.0.0", "- **[SCR-009] 없음** (수정, patch)\n    - 설명\n- 그냥 줄\n\n## 1.0.0")
        self.write_proposal(meta, body, revisions=text)
        errors = self.repo.errors()
        self.assertHasError(errors, "1.1.0: `SCR-001`의 등급 `major`가 기획서 개정 기록의 `minor`와 다르다")
        self.assertHasError(errors, "1.1.0: `SCR-001`의 `바꿈`은 추가 | 수정 | 삭제 중 하나여야 한다")
        self.assertHasError(errors, "1.1.0: `*`(항목 밖)은 `수정`만 쓴다")
        self.assertHasError(errors, "1.1.0: `SCR-009`는 기획서 개정 기록에 없는 항목이다")
        self.assertHasError(errors, "1.1.0: `- 그냥 줄`은 항목 줄 형식이 아니다")
        self.assertHasError(errors, "1.0.0: 첫 개정에는 항목 줄을 두지 않는다")
        self.write_proposal(meta, body, revisions=revisions_md([FIRST]).replace(
            "# 기획서 개정 기록\n\n", "# 기획서 개정 기록\n\n## 1.1.0 (2026-12-02)\n\n- **항목 밖** (수정, patch)\n    - 설명\n\n"))
        self.assertHasError(self.repo.errors(), "1.1.0: `SCR-001`의 변경 설명이 없다")

    def test_nested_item_heading_rejected(self):
        """항목 안의 항목 제목은 sdd-android가 바깥 항목의 일부로 본다. 템플릿 규칙의 바깥 항목을 함께 보여 준다."""
        body = proposal_body({"SCR-001": "방", "SCR-003": "공유", "SCR-004": "초대"})
        body = body.replace("### [SCR-003]", "#### [SCR-003]").replace("### [SCR-004]", "##### [SCR-004]")
        self.write_proposal(proposal_meta([FIRST]), body)
        errors = self.repo.errors()
        self.assertHasError(errors, "항목 `SCR-001` 안에 항목 제목 `SCR-003`이 있다. 항목은 같은 수준의 제목(### [ID])으로 나란히 둔다")
        self.assertHasError(errors, "항목 `SCR-001` 안에 항목 제목 `SCR-004`이 있다")
        self.assertEqual(len(errors), 2)

    def test_nested_check_ignores_siblings_code_and_plain_headings(self):
        """같은 수준의 항목, 코드 블록 안의 항목 제목, 항목이 아닌 더 깊은 제목은 중첩이 아니다.

        백틱 코드 블록은 백틱 검사에 걸리므로 나누기만 본다.
        """
        fenced = proposal_body({"SCR-001": "방\n\n```\n#### [SCR-009] 예시\n```"})
        self.assertEqual(wikilib.split_items(fenced).nested, [])
        body = proposal_body({"SCR-001": "방\n\n#### 세부\n\n~~~\n#### [SCR-009] 예시\n~~~", "SCR-002": "보관"})
        split = wikilib.split_items(body)
        self.assertEqual(split.nested, [])
        self.assertEqual(set(split.items), {"SCR-001", "SCR-002"})
        self.write_proposal(proposal_meta([FIRST]), body)
        self.assertEqual(self.repo.errors(), [])

    def test_sources_errors(self):
        self.repo.doc("wiki/decisions/2026-11-06-응답-형식.md", decision(title="응답 형식", kind="tech"))
        self.repo.write("raw/meetings/2026-11-06-회의.md", "회의\n")
        self.write_proposal(proposal_meta([FIRST]), proposal_body({"SCR-001": "방"}), {"version": "1.0.1", "items": {
            "*": [DECIDED, OPEN],
            "SCR-001": [SOURCE, "wiki/decisions/2026-11-06-응답-형식.md", "raw/meetings/2026-11-06-회의.md", "wiki/decisions/없음.md"],
            "SCR-009": [DECIDED],
            "SYS-001": [],
        }})
        errors = self.repo.errors()
        self.assertHasError(errors, "`version` 1.0.1이 기획서의 버전 1.0.0과 다르다")
        self.assertHasError(errors, "SCR-001: 이관 기준선 `raw/baseline/2026-11-06-mvp-prd.md`는 `*`에만 쓴다")
        self.assertHasError(errors, "SCR-001: 근거 `wiki/decisions/2026-11-06-응답-형식.md`는 `tech` 결정이다")
        self.assertHasError(errors, "SCR-001: 근거 `raw/meetings/2026-11-06-회의.md`는 결정, 미결, 이관 기준선이어야 한다")
        self.assertHasError(errors, "SCR-001: 근거 `wiki/decisions/없음.md`가 없다")
        self.assertHasError(errors, "SCR-009: 기획서에 없는 항목이다")
        self.assertHasError(errors, "SYS-001: 근거 경로가 1개 이상인 목록이어야 한다")

    def test_lag_is_warning(self):
        """위키가 기획서보다 앞서 나가면 경고만 한다. ingest PR을 막지 않는다."""
        self.write_proposal(proposal_meta([FIRST]), proposal_body({"SCR-001": "방"}))
        new = "wiki/decisions/2026-11-20-방-이름-정책.md"
        self.repo.doc(DECIDED, decision(status="superseded", superseded_by=new))
        self.repo.doc(new, decision(decided_at="2026-11-20", supersedes=DECIDED))
        self.repo.doc(OPEN, {"source": SOURCE, "items": [
            {"question": "라벨인가 툴팁인가", "domains": ["room"], "kind": "product", "status": "resolved", "resolved_by": new},
        ]})
        self.repo.doc("wiki/open-questions/meetings/2026-11-20-회의.md", {"source": "raw/meetings/2026-11-20-회의.md", "items": [
            {"question": "방 개수 제한", "domains": ["room"], "kind": "product", "status": "open"},
        ]})
        self.repo.write("raw/meetings/2026-11-20-회의.md", "회의\n")
        checker = self.checker()
        self.assertEqual(checker.errors, [])
        self.assertHasError(checker.warnings, f"근거 `{DECIDED}`가 `{new}`로 대체됐다")
        self.assertHasError(checker.warnings, f"근거 `{OPEN}`의 `product` 미결이 모두 해소됐다")
        self.assertHasError(checker.warnings, f"기획서에 반영하지 않은 결정 `{new}`")
        self.assertHasError(checker.warnings, "기획서에 반영하지 않은 미결 `wiki/open-questions/meetings/2026-11-20-회의.md`")

    def revise(self, items: dict[str, str], revision: dict | None, overview: str = "방에 장소를 모은다.",
               actions: dict[str, str] | None = None) -> list[str]:
        """1.0.0을 main에 두고, PR에서 본문과 개정 기록을 바꾼다."""
        base = {"SCR-001": "방을 만든다", "SCR-002": "방을 보관한다"}
        self.write_proposal(proposal_meta([FIRST]), proposal_body(base),
                            {"version": "1.0.0", "items": {"*": [SOURCE], "SCR-001": [DECIDED, OPEN], "SCR-002": [DECIDED]}})
        self.repo.commit_base()
        revisions = [FIRST] + ([revision] if revision else [])
        sources = {"*": [SOURCE], **{i: [DECIDED] for i in items}}
        self.write_proposal(proposal_meta(revisions), proposal_body(items, overview),
                            {"version": revisions[-1]["version"], "items": sources}, actions=actions)
        self.repo.commit_pr()
        return self.repo.errors(base="main")

    def test_revision_matches_changes(self):
        errors = self.revise(
            {"SCR-001": "방을 만든다", "SCR-002": "방을 보관하고 되살린다", "SCR-003": "방을 공유한다"},
            {"version": "1.1.0", "date": "2026-12-02", "items": {"SCR-002": "minor", "SCR-003": "minor", "*": "patch"}},
            actions={"SCR-003": "추가"},
        )
        self.assertEqual(errors, [])

    def test_revision_actions_match_changes(self):
        errors = self.revise(
            {"SCR-001": "방을 바꿔 만든다", "SCR-003": "새 항목"},
            {"version": "2.0.0", "date": "2026-12-02",
             "items": {"SCR-001": "minor", "SCR-002": "major", "SCR-003": "minor", "*": "patch"}},
            actions={"SCR-001": "추가", "SCR-002": "수정", "SCR-003": "수정"},
        )
        self.assertHasError(errors, "proposal/revisions.md 2.0.0: `SCR-001`의 하는 일은 `수정`이다(적은 값: `추가`)")
        self.assertHasError(errors, "`SCR-002`의 하는 일은 `삭제`이다(적은 값: `수정`)")
        self.assertHasError(errors, "`SCR-003`의 하는 일은 `추가`이다(적은 값: `수정`)")

    def test_old_revision_sections_frozen(self):
        self.write_proposal(proposal_meta([FIRST]), proposal_body({"SCR-001": "방"}))
        self.repo.commit_base()
        self.repo.write(wikilib.PROPOSAL_REVISIONS, revisions_md([FIRST]).replace("첫 기획서.", "첫 기획서를 고쳤다."))
        self.repo.commit_pr()
        self.assertHasError(self.repo.errors(base="main"), "기존 버전 절을 고쳤다")

    def test_revision_log_header_and_new_section_allowed(self):
        """머리말은 고칠 수 있고, 새 버전 절은 맨 위에 더한다."""
        errors = self.revise(
            {"SCR-001": "방을 만든다", "SCR-002": "방을 보관하고 되살린다"},
            {"version": "1.1.0", "date": "2026-12-02", "items": {"SCR-002": "minor"}},
        )
        self.assertEqual(errors, [])

    def test_hand_edit_rejected(self):
        errors = self.revise({"SCR-001": "방을 만든다", "SCR-002": "방을 지운다"}, None)
        self.assertHasError(errors, "본문을 고치면 개정 기록을 하나 더한다")

    def test_revision_items_must_match(self):
        errors = self.revise(
            {"SCR-001": "방을 바꿔 만든다", "SCR-003": "새 항목"},
            {"version": "1.1.0", "date": "2026-12-02", "items": {"SCR-002": "minor", "SCR-003": "patch", "SCR-009": "patch"}},
            overview="바뀐 개요",
        )
        self.assertHasError(errors, "바뀐 `SCR-001`의 등급이 개정 기록에 없다")
        self.assertHasError(errors, "바뀐 `*`의 등급이 개정 기록에 없다")
        self.assertHasError(errors, "바뀌지 않은 `SCR-009`에 등급을 매겼다")
        self.assertHasError(errors, "새 항목 `SCR-003`는 `minor` 이상이다")
        self.assertHasError(errors, "지운 항목 `SCR-002`는 `major`다")

    def test_trailing_item_append_keeps_previous_hash(self):
        """장의 마지막 항목 뒤에 새 항목을 더해도 앞 항목은 바뀌지 않은 것으로 본다."""
        before = wikilib.split_items(proposal_body({"SCR-001": "방"}))
        after = wikilib.split_items(proposal_body({"SCR-001": "방", "SCR-002": "보관"}))
        self.assertEqual(before.items["SCR-001"], after.items["SCR-001"])

    def test_old_revisions_frozen(self):
        self.write_proposal(proposal_meta([FIRST]), proposal_body({"SCR-001": "방"}))
        self.repo.commit_base()
        self.write_proposal(proposal_meta([{"version": "1.0.0", "date": "2026-12-09"}]), proposal_body({"SCR-001": "방"}))
        self.repo.commit_pr()
        self.assertHasError(self.repo.errors(base="main"), "기존 개정 기록을 고쳤다")

    def test_deleted(self):
        self.write_proposal(proposal_meta([FIRST]), proposal_body({"SCR-001": "방"}))
        self.repo.commit_base()
        (self.repo.root / wikilib.PROPOSAL_FILE).unlink()
        (self.repo.root / wikilib.PROPOSAL_SOURCES).unlink()
        (self.repo.root / wikilib.PROPOSAL_REVISIONS).unlink()
        self.repo.commit_pr()
        errors = self.repo.errors(base="main")
        self.assertHasError(errors, "기획서를 지웠다")
        self.assertHasError(errors, "개정 기록을 지웠다")


class GenerateTest(RepoTestCase):
    def setUp(self):
        super().setUp()
        self.repo.doc("wiki/decisions/2026-10-01-덱-장수.md", decision(
            title="덱 8장", decided_at="2026-10-01", domains=["deck"], status="superseded",
            superseded_by="wiki/decisions/2026-11-06-덱-장수.md"))
        self.repo.doc("wiki/decisions/2026-11-06-덱-장수.md", decision(
            title="덱 최대 10장", domains=["deck"], supersedes="wiki/decisions/2026-10-01-덱-장수.md"))
        self.repo.doc("wiki/decisions/2026-11-06-합류-알림.md", decision(
            title="합류 | 푸시", domains=["invitation", "notification"]))
        self.repo.doc("wiki/decisions/2026-11-06-초대-실패-응답.md", decision(
            title="초대 실패 응답 형식", kind="tech", domains=["invitation"], platforms=["server", "android", "ios"]))
        self.repo.doc("wiki/open-questions/baseline/2026-11-06-mvp-prd.md", {"source": SOURCE, "items": [
            {"question": "라벨인가 툴팁인가", "domains": ["deck"], "kind": "product", "status": "open"},
            {"question": "정렬 기준을 서버가 주나", "domains": ["deck"], "kind": "tech", "status": "open"},
            {"question": "풀린 질문", "domains": ["deck"], "kind": "product", "status": "resolved",
             "resolved_by": "wiki/decisions/2026-11-06-덱-장수.md"},
        ]})
        self.repo.doc("wiki/action-items/baseline/2026-11-06-mvp-prd.md", {"source": SOURCE, "items": [
            {"task": "기한 없음", "assignee": [wikilib.UNDECIDED_PERSON], "status": "open"},
            {"task": "늦은 일", "assignee": ["홍길동", "김철수"], "status": "open", "due": "2026-12-01"},
            {"task": "이른 일", "assignee": ["김철수"], "status": "open", "due": "2026-11-20"},
            {"task": "끝난 일", "assignee": ["홍길동"], "status": "done"},
            # 담당자 목록 규칙 전에 들어간 문자열 담당자
            {"task": "예전 일", "assignee": "디자인 팀", "status": "open", "due": "2026-11-25"},
        ]})
        self.assertEqual(self.repo.errors(), [])
        self.outputs = generate.generate(self.repo.root)

    def test_deterministic(self):
        self.assertEqual(self.outputs, generate.generate(self.repo.root))

    def test_domain_page(self):
        page = self.outputs["wiki/domains/deck.md"]
        self.assertIn("## 결정 (1)", page)
        self.assertIn("[덱 최대 10장](../decisions/2026-11-06-덱-장수.md)", page)
        self.assertNotIn("덱 8장", page)
        self.assertIn("| [덱 최대 10장](../decisions/2026-11-06-덱-장수.md) | 기획 | 2026-11-06 |", page)
        self.assertIn("## 미결 (2)", page)
        self.assertIn("- [기획] 라벨인가 툴팁인가 ([원본](../../raw/baseline/2026-11-06-mvp-prd.md))", page)
        self.assertIn("- [기술] 정렬 기준을 서버가 주나", page)
        self.assertIn("| [초대 실패 응답 형식](../decisions/2026-11-06-초대-실패-응답.md) | 기술 |", self.outputs["wiki/domains/invitation.md"])
        self.assertNotIn("풀린 질문", page)
        # 여러 도메인에 걸친 결정은 각 도메인 페이지에 나온다
        self.assertIn("합류 \\| 푸시", self.outputs["wiki/domains/invitation.md"])
        self.assertIn("합류 \\| 푸시", self.outputs["wiki/domains/notification.md"])
        self.assertIn("## 결정 (0)\n\n없음", self.outputs["wiki/domains/auth.md"])

    def test_index(self):
        index = self.outputs["wiki/index.md"]
        self.assertIn("| [deck](domains/deck.md) | 홈 카드 덱 구성, 정렬, 라벨 | 1 | 2 |", index)
        names = [d.name for d in wikilib.load_domains(self.repo.root)]
        self.assertEqual(re.findall(r"^\| \[([\w-]+)\]", index, re.M), names)

    def test_log(self):
        log = self.outputs["wiki/log.md"]
        rows = [line for line in log.splitlines() if line.startswith("| 2026")]
        self.assertTrue(rows[-1].startswith("| 2026-10-01"))
        self.assertIn("대체됨 → [덱 최대 10장](decisions/2026-11-06-덱-장수.md)", rows[-1])
        self.assertIn("| [초대 실패 응답 형식](decisions/2026-11-06-초대-실패-응답.md) | 기술 | invitation | 유효 |", log)

    def test_log_many_superseded(self):
        new = "wiki/decisions/2026-11-06-방-정책.md"
        olds = ["wiki/decisions/2026-10-02-방-이름.md", "wiki/decisions/2026-10-02-방-색상.md"]
        for old, title in zip(olds, ["방 이름", "방 색상"]):
            self.repo.doc(old, decision(title=title, decided_at="2026-10-02", status="superseded", superseded_by=new))
        self.repo.doc(new, decision(title="방 정책 통합", supersedes=olds))
        self.assertEqual(self.repo.errors(), [])
        log = generate.generate(self.repo.root)["wiki/log.md"]
        rows = [line for line in log.splitlines() if line.startswith("| 2026-10-02")]
        self.assertEqual(len(rows), 2, log)
        for row in rows:
            self.assertIn("대체됨 → [방 정책 통합](decisions/2026-11-06-방-정책.md)", row)

    def test_action_items(self):
        page = self.outputs["wiki/action-items.md"]
        tasks = re.findall(r"^\| [^|]+ \| ([^|]+) \|", page, re.M)[2:]  # 머리글과 구분선 제외
        self.assertEqual([t.strip() for t in tasks], ["이른 일", "예전 일", "늦은 일", "기한 없음"])
        self.assertNotIn("끝난 일", page)
        self.assertIn("| — | 기한 없음 | 미정 |", page)
        self.assertIn("| 2026-12-01 | 늦은 일 | 홍길동, 김철수 |", page)
        self.assertIn("| 2026-11-25 | 예전 일 | 디자인 팀 |", page)

    def test_write_removes_stale_domain_page(self):
        self.repo.write(f"wiki/domains/{UNKNOWN_DOMAIN}.md", "옛 도메인\n")
        generate.write(self.repo.root, self.outputs)
        self.assertFalse((self.repo.root / f"wiki/domains/{UNKNOWN_DOMAIN}.md").exists())
        self.assertEqual((self.repo.root / "wiki/index.md").read_text(encoding="utf-8"), self.outputs["wiki/index.md"])


DECISION_A = "wiki/decisions/2026-09-04-알림-목록-표시.md"
DECISION_B = "wiki/decisions/2026-09-04-코멘트-작성-시각-표기.md"
QUESTIONS = "wiki/open-questions/baseline/2026-11-06-mvp-prd.md"
ACTIONS = "wiki/action-items/baseline/2026-11-06-mvp-prd.md"


def diagnosis(**overrides) -> dict:
    data = {
        "check": "contradiction",
        "targets": [DECISION_A, DECISION_B],
        "verdict": "false-positive",
        "reviewed_at": "2026-12-08",
        "reviewer": "홍길동",
        "reason": "의도한 차이",
        "issue": 41,
    }
    data.update(overrides)
    return {k: v for k, v in data.items() if v is not ...}


class DiagnosesTest(RepoTestCase):
    def setUp(self):
        super().setUp()
        self.repo.doc(DECISION_A, decision(title="알림 목록", decided_at="2026-09-04"))
        self.repo.doc(DECISION_B, decision(title="코멘트 시각", decided_at="2026-09-04"))
        self.repo.doc(QUESTIONS, {"source": SOURCE, "items": [
            {"question": "라벨인가 툴팁인가", "domains": ["deck"], "kind": "product", "status": "open"},
        ]})

    def write(self, *items) -> None:
        self.repo.write(wikilib.DIAGNOSES_FILE, yaml.safe_dump({"items": list(items)}, allow_unicode=True, sort_keys=False))

    def test_template_passes(self):
        data = yaml.safe_load((REPO / "templates/diagnoses.yml").read_text(encoding="utf-8"))
        for item in data["items"]:
            item["reviewer"] = "홍길동"
        self.repo.write(wikilib.DIAGNOSES_FILE, yaml.safe_dump(data, allow_unicode=True))
        self.assertEqual(self.repo.errors(), [])

    def test_template_values_match(self):
        text = (REPO / "templates/diagnoses.yml").read_text(encoding="utf-8")
        check_line = next(line for line in text.splitlines() if line.strip().startswith("- check:"))
        verdict_line = next(line for line in text.splitlines() if line.strip().startswith("verdict:"))
        self.assertEqual(set(re.findall(r"[a-z-]+", check_line.split("#")[1].split(".")[0])), set(check.DIAGNOSIS_CHECKS))
        self.assertEqual(set(re.findall(r"([a-z-]+)\(", verdict_line)), set(check.DIAGNOSIS_VERDICTS))

    def test_no_file(self):
        self.assertEqual(self.repo.errors(), [])

    def test_valid(self):
        self.write(
            diagnosis(),
            diagnosis(check="stale", targets=[DECISION_A], verdict="confirmed"),
            diagnosis(check="contradiction", targets=[DECISION_A, f"{QUESTIONS}#1"], verdict="resolved", pr=43),
        )
        self.assertEqual(self.repo.errors(), [])

    def test_errors(self):
        self.write(
            diagnosis(check="overdue", verdict="maybe", reviewed_at="12/08", reviewer="최다은", issue="41"),
            diagnosis(verdict="confirmed"),
            diagnosis(verdict="resolved"),
            diagnosis(pr=43),
            diagnosis(targets=[DECISION_B, DECISION_A]),
            diagnosis(targets=[DECISION_A, DECISION_A]),
            diagnosis(targets=["wiki/decisions/없음.md", f"{DECISION_A}#1", f"{QUESTIONS}#2"]),
            diagnosis(reason=...),
        )
        errors = self.repo.errors()
        where = f"{wikilib.DIAGNOSES_FILE} items"
        self.assertHasError(errors, f"{where}[1]: `check` 값 `overdue`")
        self.assertHasError(errors, f"{where}[1]: `verdict` 값 `maybe`")
        self.assertHasError(errors, f"{where}[1]: `reviewed_at`은")
        self.assertHasError(errors, f"{where}[1]: `reviewer` 값 `최다은`")
        self.assertHasError(errors, f"{where}[1]: `issue`는")
        self.assertHasError(errors, f"{where}[2]: `confirmed`는 `stale`에만")
        self.assertHasError(errors, f"{where}[3]: `resolved`이면 `pr`")
        self.assertHasError(errors, f"{where}[4]: `pr`은 `resolved`일 때만")
        self.assertHasError(errors, f"{where}[5]: `targets`는 사전순")
        self.assertHasError(errors, f"{where}[6]: `targets`에 같은 경로")
        self.assertHasError(errors, f"{where}[7]: `targets`가 가리키는 파일 `wiki/decisions/없음.md`")
        self.assertHasError(errors, f"{where}[7]: `#순번`은 미결 파일에만")
        self.assertHasError(errors, f"{where}[7]: `{QUESTIONS}#2`의 순번")
        self.assertHasError(errors, f"{where}[8]: 필수 필드 `reason`")

    def test_not_a_list(self):
        self.repo.write(wikilib.DIAGNOSES_FILE, "check: stale\n")
        self.assertHasError(self.repo.errors(), f"{wikilib.DIAGNOSES_FILE}: `items` 목록이 없다")

    def test_append_only(self):
        self.write(diagnosis())
        self.repo.commit_base()
        self.write(diagnosis(), diagnosis(check="stale", targets=[DECISION_A], verdict="confirmed"))
        self.repo.commit_pr()
        self.assertEqual(self.repo.errors(base="main"), [])
        self.repo.commit_base_from_head()
        self.write(diagnosis(reason="바꾼 이유"))
        self.repo.commit_pr()
        self.assertHasError(self.repo.errors(base="main"), "기존 판정을 고치거나 지웠다")


class ReportTest(RepoTestCase):
    TODAY = dt.date(2026, 12, 7)
    URL = "https://github.com/org/gguk-wiki"

    def setUp(self):
        super().setUp()
        # 2026-12-07 기준으로 2026-09-08 결정은 90일째라 걸리고, 2026-09-09 결정은 89일째라 걸리지 않는다
        self.old = "wiki/decisions/2026-09-04-덱-장수.md"
        self.edge = "wiki/decisions/2026-09-08-덱-정렬.md"
        self.fresh = "wiki/decisions/2026-09-09-덱-라벨.md"
        self.repo.doc(self.old, decision(title="덱 [8]장", decided_at="2026-09-04", durability="temporal"))
        self.repo.doc(self.edge, decision(title="덱 정렬", decided_at="2026-09-08", durability="temporal"))
        self.repo.doc(self.fresh, decision(title="덱 라벨", decided_at="2026-09-09", durability="temporal"))
        self.repo.doc("wiki/decisions/2026-09-04-원칙.md", decision(title="원칙", decided_at="2026-09-04"))
        self.repo.doc("wiki/decisions/2026-09-04-옛-결정.md", decision(
            title="옛 결정", decided_at="2026-09-04", durability="temporal", status="superseded",
            superseded_by=self.fresh))
        self.repo.doc(self.fresh, decision(
            title="덱 라벨", decided_at="2026-09-09", durability="temporal", supersedes="wiki/decisions/2026-09-04-옛-결정.md"))
        self.repo.doc(ACTIONS, {"source": SOURCE, "items": [
            {"task": "지난 일", "assignee": ["홍길동", "김철수"], "status": "open", "due": "2026-12-06"},
            {"task": "오늘 일", "assignee": ["홍길동"], "status": "open", "due": "2026-12-07"},
            {"task": "끝난 일", "assignee": ["홍길동"], "status": "done", "due": "2026-11-01"},
            {"task": "예전 일", "assignee": "디자인 팀", "status": "open", "due": "2026-11-01"},
        ]})

    def keys(self) -> list[str]:
        return [f.key for f in report.Report(self.repo.root, self.URL, self.TODAY).findings()]

    def test_findings(self):
        self.assertEqual(self.keys(), [
            f"stale:{self.old}", f"stale:{self.edge}", f"overdue:{ACTIONS}#1", f"overdue:{ACTIONS}#4",
        ])

    def test_confirmed_resets_clock(self):
        self.repo.write(wikilib.DIAGNOSES_FILE, yaml.safe_dump({"items": [
            diagnosis(check="stale", targets=[self.old], verdict="confirmed", reviewed_at="2026-09-10"),
            diagnosis(check="stale", targets=[self.edge], verdict="confirmed", reviewed_at="2026-09-08"),
        ]}, allow_unicode=True))
        self.assertNotIn(f"stale:{self.old}", self.keys())
        self.assertIn(f"stale:{self.edge}", self.keys())

    def test_latest_record_wins(self):
        self.repo.write(wikilib.DIAGNOSES_FILE, yaml.safe_dump({"items": [
            diagnosis(check="stale", targets=[self.old], verdict="false-positive", reviewed_at="2026-09-10"),
            diagnosis(check="stale", targets=[self.edge], verdict="confirmed", reviewed_at="2026-09-10"),
            diagnosis(check="stale", targets=[self.edge], verdict="false-positive", reviewed_at="2026-09-11"),
        ]}, allow_unicode=True))
        self.assertEqual([k for k in self.keys() if k.startswith("stale:")], [])

    def test_record_ends_when_target_superseded(self):
        new = "wiki/decisions/2026-12-01-덱-장수.md"
        self.repo.write(wikilib.DIAGNOSES_FILE, yaml.safe_dump({"items": [
            diagnosis(check="stale", targets=[self.old], verdict="false-positive"),
        ]}, allow_unicode=True))
        self.repo.doc(self.old, decision(
            title="덱 [8]장", decided_at="2026-09-04", durability="temporal", status="superseded", superseded_by=new))
        report_ = report.Report(self.repo.root, self.URL, self.TODAY)
        self.assertFalse(report_.alive(report_.records[f"stale:{self.old}"]))

    def test_issue_body(self):
        findings = report.Report(self.repo.root, self.URL, self.TODAY).findings()
        previous = f"- [ ] **[오래됨]** 예전 <!-- key: stale:{self.old} -->\n"
        body = report.build(findings, previous)
        self.assertTrue(body.startswith("## 요약\n\n새로 나옴 3 · 남은 항목 1\n오래됨 2 · 기한 지남 2\n"), body)
        new, remaining = body.split("## 남은 항목")
        self.assertIn(f"<!-- key: stale:{self.edge} -->", new)
        self.assertIn(f"<!-- key: stale:{self.old} -->", remaining)
        self.assertIn("- [ ] **[오래됨]** [덱 \\[8\\]장](https://github.com/org/gguk-wiki/blob/HEAD/wiki/decisions/", remaining)
        self.assertIn("· 마지막 확인 2026-09-04", remaining)
        self.assertIn("· 기한 2026-12-06 · 담당 홍길동, 김철수", new)
        self.assertNotIn("## 남은 항목", report.build(findings, None))
        self.assertEqual(report.build([], None), "")

    def test_card(self):
        findings = report.Report(self.repo.root, self.URL, self.TODAY).findings()
        card = report.card(report.build(findings * 2, "").replace("\n", "\r\n"))
        self.assertEqual((card["new"], card["remaining"]), (8, 0))
        lines = card["description"].split("\n")
        self.assertEqual(lines[:2], ["새로 나옴 8 · 남은 항목 0", "오래됨 4 · 기한 지남 4"])
        self.assertEqual(lines[3], "• [오래됨] 덱 [8]장 · 마지막 확인 2026-09-04")
        self.assertEqual(lines[-1], "외 3건")
        self.assertNotIn("key:", card["description"])

    def test_handling_footer(self):
        footer = report.handling(REPO, self.URL + "/")
        self.assertTrue(footer.startswith("## 처리\n"), footer)
        self.assertIn(f"]({self.URL}/blob/HEAD/docs/doctor.md#", footer)
        self.assertNotIn("<레포 주소>", footer)
        findings = report.Report(self.repo.root, self.URL, self.TODAY).findings()
        body = report.build(findings, None, footer)
        self.assertTrue(body.endswith(footer.rstrip("\n") + "\n"))
        self.assertEqual(report.card(body)["new"], 4)
        self.assertEqual(report.build([], None, footer), "")

    def test_card_without_new(self):
        findings = report.Report(self.repo.root, self.URL, self.TODAY).findings()
        body = report.build(findings, report.build(findings, None))
        self.assertEqual(report.card(body)["new"], 0)
        self.assertEqual(report.card(body)["remaining"], 4)


class RealRepoTest(unittest.TestCase):
    def test_repo_passes(self):
        checker = check.Checker(REPO)
        checker.check_docs()
        self.assertEqual(checker.errors, [])
        generate.generate(REPO)


if __name__ == "__main__":
    unittest.main()
