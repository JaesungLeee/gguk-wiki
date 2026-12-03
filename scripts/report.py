"""docs/ci.md의 "위키 점검"을 따른다.

    python scripts/report.py build --repo-url https://github.com/<조직>/<레포> --out issue.md [--previous prev.md] [--today YYYY-MM-DD]
    python scripts/report.py card --body issue.md   # 디스코드 카드 내용(JSON)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import wikilib
from wikilib import FormatError, nfc

# procedures/doctor.md의 「점검 종류」
STALE_DAYS = 90
# 이슈에 놓는 순서
KINDS = {"contradiction": "모순", "evidence": "근거", "stale": "오래됨", "overdue": "기한 지남"}
CARD_LINES = 5

KEY_RE = re.compile(r"<!--\s*key:\s*(.+?)\s*-->")
ITEM_RE = re.compile(r"^- \[[ xX]\] \*\*\[(.+?)\]\*\*\s+(.*)$")
LINK_RE = re.compile(r"\[((?:\\.|[^\]\\])*)\]\([^)]*\)")
SECTION_RE = re.compile(r"^## (.+)$")
# procedures/doctor.md 「이슈 형식」의 `## 처리` 문구
HANDLING_RE = re.compile(r"^```markdown\n(## 처리\n.*?)^```", re.MULTILINE | re.DOTALL)
HANDLING_FILE = "procedures/doctor.md"


@dataclass(frozen=True)
class Finding:
    check: str
    key: str
    text: str


def link_text(text: str) -> str:
    return re.sub(r"([\[\]])", r"\\\1", text)


class Report:
    def __init__(self, root: Path, repo_url: str, today: dt.date):
        self.root = root
        self.repo_url = repo_url.rstrip("/")
        self.today = today
        self.decisions = {rel: self.frontmatter(path) for rel, path in wikilib.list_docs(root, wikilib.DECISIONS_DIR)}
        self.records = self.latest_records()

    @staticmethod
    def frontmatter(path: Path) -> dict:
        try:
            return wikilib.parse_frontmatter(path)
        except FormatError:
            return {}

    def link(self, text: str, rel: str) -> str:
        return f"[{link_text(text)}]({self.repo_url}/blob/HEAD/{quote(rel)})"

    def latest_records(self) -> dict[str, dict]:
        """발견 키 → 가장 늦은 판정. 형식 오류는 check.py가 내므로 읽을 수 없는 항목은 건너뛴다."""
        records: dict[str, dict] = {}
        for item in wikilib.load_diagnoses(self.root):
            if not isinstance(item, dict) or not isinstance(item.get("targets"), list):
                continue
            reviewed = wikilib.date_str(item.get("reviewed_at"))
            if reviewed is None:
                continue
            key = f"{item.get('check')}:" + "+".join(nfc(str(t)) for t in item["targets"])
            if key not in records or reviewed >= records[key]["reviewed_at"]:
                records[key] = {**item, "reviewed_at": reviewed}
        return records

    def alive(self, record: dict) -> bool:
        """대상 결정이 모두 decided이고 대상 미결 항목이 모두 open인지. templates/diagnoses.yml의 유효 기간을 따른다."""
        for target in record["targets"]:
            path, _, index = nfc(str(target)).partition("#")
            if path.startswith(wikilib.DECISIONS_DIR + "/"):
                if self.decisions.get(path, {}).get("status") != "decided":
                    return False
            elif not (self.root / path).is_file():
                return False
            elif index:
                items = self.frontmatter(self.root / path).get("items")
                i = int(index) if index.isdigit() else 0
                if not isinstance(items, list) or not 1 <= i <= len(items) or not isinstance(items[i - 1], dict) or items[i - 1].get("status") != "open":
                    return False
        return True

    def stale(self) -> list[Finding]:
        findings = []
        for rel, data in self.decisions.items():
            if data.get("status") != "decided" or data.get("durability") != "temporal":
                continue
            last = wikilib.date_str(data.get("decided_at"))
            if last is None:
                continue
            key = f"stale:{rel}"
            record = self.records.get(key)
            if record and self.alive(record):
                if record.get("verdict") != "confirmed":
                    continue
                last = max(last, record["reviewed_at"])
            if dt.date.fromisoformat(last) + dt.timedelta(days=STALE_DAYS) > self.today:
                continue
            title = str(data.get("title") or rel)
            findings.append(Finding("stale", key, f"{self.link(title, rel)} · 마지막 확인 {last}"))
        return findings

    def overdue(self) -> list[Finding]:
        findings = []
        for rel, path in wikilib.list_docs(self.root, wikilib.ACTION_ITEMS_DIR):
            items = self.frontmatter(path).get("items")
            if not isinstance(items, list):
                continue
            for i, item in enumerate(items, start=1):
                if not isinstance(item, dict) or item.get("status") != "open":
                    continue
                due = wikilib.date_str(item.get("due"))
                if due is None or dt.date.fromisoformat(due) >= self.today:
                    continue
                assignee = item.get("assignee")
                names = ", ".join(map(str, assignee)) if isinstance(assignee, list) else str(assignee or wikilib.UNDECIDED_PERSON)
                text = f"{self.link(str(item.get('task')), rel)} · 기한 {due} · 담당 {names}"
                findings.append(Finding("overdue", f"overdue:{rel}#{i}", text))
        return findings

    def findings(self) -> list[Finding]:
        order = list(KINDS)
        return sorted(self.stale() + self.overdue(), key=lambda f: (order.index(f.check), f.key))


def handling(root: Path, repo_url: str) -> str:
    """이슈 끝에 두는 `## 처리` 절. 문구를 규칙 문서 한 곳에만 두려고 거기서 읽는다."""
    m = HANDLING_RE.search((root / HANDLING_FILE).read_text(encoding="utf-8"))
    if not m:
        raise FormatError(f"{HANDLING_FILE}에 `## 처리` 문구가 없다")
    return m.group(1).replace("<레포 주소>", repo_url.rstrip("/"))


def build(findings: list[Finding], previous: str | None, footer: str = "") -> str:
    """이슈 본문. 발견이 없으면 빈 문자열이다. 형식은 procedures/doctor.md의 「이슈 형식」을 따른다."""
    if not findings:
        return ""
    seen = set(KEY_RE.findall(previous)) if previous is not None else set()
    new = [f for f in findings if f.key not in seen]
    remaining = [f for f in findings if f.key in seen]
    counts = " · ".join(
        f"{label} {n}" for check, label in KINDS.items() if (n := sum(f.check == check for f in findings))
    )
    lines = ["## 요약", "", f"새로 나옴 {len(new)} · 남은 항목 {len(remaining)}", counts]
    for title, group in (("새로 나옴", new), ("남은 항목", remaining)):
        if group:
            lines += ["", f"## {title}", ""]
            lines += [f"- [ ] **[{KINDS[f.check]}]** {f.text} <!-- key: {f.key} -->" for f in group]
    if footer:
        lines += ["", footer.rstrip("\n")]
    return "\n".join(lines) + "\n"


def sections(body: str) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    current = None
    for line in body.replace("\r\n", "\n").split("\n"):
        m = SECTION_RE.match(line)
        if m:
            current = m.group(1).strip()
            result[current] = []
        elif current:
            result[current].append(line)
    return result


def card(body: str) -> dict:
    """이슈 본문에서 디스코드 카드 내용을 뽑는다. 주간 검사와 doctor 이슈가 같은 형식이라 함께 쓴다."""
    parts = sections(body)
    summary = "\n".join(line for line in parts.get("요약", []) if line.strip())
    new = [m for line in parts.get("새로 나옴", []) if (m := ITEM_RE.match(line))]
    remaining = [line for line in parts.get("남은 항목", []) if ITEM_RE.match(line)]
    shown = []
    for m in new[:CARD_LINES]:
        text = LINK_RE.sub(lambda l: re.sub(r"\\([\[\]])", r"\1", l.group(1)), KEY_RE.sub("", m.group(2))).strip()
        shown.append(f"• [{m.group(1)}] {text}")
    if len(new) > CARD_LINES:
        shown.append(f"외 {len(new) - CARD_LINES}건")
    description = "\n\n".join(p for p in (summary, "\n".join(shown)) if p)
    return {"new": len(new), "remaining": len(remaining), "description": description}


def main() -> int:
    parser = argparse.ArgumentParser(description="위키 점검 이슈와 알림 카드")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="주간 검사 이슈 본문을 만든다")
    b.add_argument("--root", type=Path, default=wikilib.REPO_ROOT)
    b.add_argument("--repo-url", required=True, help="이슈 링크에 쓰는 위키 레포 주소")
    b.add_argument("--previous", type=Path, help="지난 주간 이슈 본문. 없으면 모두 새로 나옴이다")
    b.add_argument("--today", type=dt.date.fromisoformat, default=dt.date.today())
    b.add_argument("--out", type=Path, required=True)
    c = sub.add_parser("card", help="이슈 본문으로 디스코드 카드 내용을 만든다")
    c.add_argument("--body", type=Path, required=True)
    args = parser.parse_args()

    if args.command == "card":
        print(json.dumps(card(args.body.read_text(encoding="utf-8")), ensure_ascii=False))
        return 0
    root = args.root.resolve()
    try:
        report = Report(root, args.repo_url, args.today)
        footer = handling(root, args.repo_url)
    except FormatError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    previous = args.previous.read_text(encoding="utf-8") if args.previous else None
    args.out.write_text(build(report.findings(), previous, footer), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
