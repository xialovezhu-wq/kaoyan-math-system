from __future__ import annotations

from contextlib import closing, contextmanager
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import unicodedata
from zoneinfo import ZoneInfo

ENTITY = "topic-sprint-review"
ENTRY = "/math/topic/" + ENTITY
BASE = Path(".private/math-prestudy/sprint")
WIKI = Path("错题知识网络")
PERSONAL = WIKI / "个人知识点索引"
LIBRARY = Path("真题数据库")
BEIJING = ZoneInfo("Asia/Shanghai")


def today():
    return datetime.now(BEIJING).date().isoformat()


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(value if isinstance(value, bytes) else encode(value).encode()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


@contextmanager
def ro(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=20)) as conn:
        conn.row_factory = sqlite3.Row
        yield conn


def norm(value):
    return re.sub(r"[\s·\-—–_（）()]+", "", unicodedata.normalize("NFKC", str(value))).casefold()


def named(kind, name):
    return kind + "-" + digest(str(name))[:20]


def strings(value):
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [s.strip() for s in value if isinstance(s, str) and s.strip()]
    return []


def sections(text):
    found = list(re.finditer(r"(?m)^#{2,4}\s+(.+?)\s*$", text))
    return {m[1].strip(): text[m.end():found[i+1].start() if i+1 < len(found) else None].strip()
            for i, m in enumerate(found)}


def pick(blocks, *names):
    return next((blocks[n] for n in names if blocks.get(n)), "")


_NUMS = dict(zip("一二三四五六七八九", "123456789"))
_ROMAN = {label: str(i) for i, label in enumerate(("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX"), 1)}
_PART_MARK = r"[1-9一二三四五六七八九ⅠⅡⅢⅣⅤⅥⅦⅧⅨ]|VIII|VII|VI|IV|IX|V|I{1,3}"


def part_no(value):
    s = unicodedata.normalize("NFKC", str(value)).strip().upper()
    m = re.fullmatch(rf"(?:第)?[\s(]*({_PART_MARK})[)\s]*(?:小问|问)?", s)
    if not m:
        return ""
    return _NUMS.get(m[1], _ROMAN.get(m[1], m[1]))


def split_problem(text):
    """Keep shared givens and ordered printed parts. Formula arguments are not item numbers."""
    markers = list(re.finditer(
        rf"(?:^|(?<=[\n。；;：:，,]))[ \t]*(?:[（(]({_PART_MARK})[）)]|([1-9])[.、](?=\s))\s*", text))
    # Match the source's sequence, including inline parts after a space.
    if not markers or part_no(markers[0][1] or markers[0][2]) != "1":
        markers = []
    if len(markers) < 2:
        markers = list(re.finditer(rf"(?:^|(?<=[\s；;。:：]))[（(]({_PART_MARK})[)）]\s*(?=[\u4e00-\u9fff\\$])", text))
    nums = [part_no(m[1] or (m[2] if m.lastindex and m.lastindex > 1 else "")) for m in markers]
    if len(nums) < 2 or nums != [str(i+1) for i in range(len(nums))]:
        # Older TeX and image locators render Roman II as I1, Ⅱ or 11. Require a full sequence.
        markers=list(re.finditer(r"(?:^|(?<=[\s。；;:：]))(I1I|III|I1|II|Ⅰ{1,3}|Ⅱ|Ⅲ|I|[123])\s*[.．、]\s*(?=[\u4e00-\u9fff])",text))
        nums=[part_no(m[1].replace("I1I","III").replace("I1","II")) for m in markers]
        if len(nums)<2 or nums!=[str(i+1) for i in range(len(nums))]:
            return "", {"": text.strip()}
    common = text[:markers[0].start()].strip()
    return common, {n: text[m.end():markers[i+1].start() if i+1 < len(markers) else None].strip()
                    for i,(n,m) in enumerate(zip(nums,markers))}


def markup_lines(text):
    """Split prose at paragraph boundaries while retaining whole display-math environments."""
    if not text:
        return []
    chunks = re.split(r"(\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\])", str(text))
    lines = []
    for i, chunk in enumerate(chunks):
        if i % 2:
            lines.append(chunk.strip())
        else:
            lines.extend(s.strip() for s in re.split(r"\n\s*\n|(?<=[。；])(?=[^\s$])", chunk) if s.strip())
    return lines
