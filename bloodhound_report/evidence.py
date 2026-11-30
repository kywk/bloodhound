"""Version-bound evidence references and a reader's approved excerpts."""

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re


def canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode("ascii")).hexdigest()


@dataclass(frozen=True)
class EvidenceRef:
    snapshot: str
    commit: str
    content_digest: str
    file: str
    line: int | None = None
    symbol: str | None = None

    @property
    def id(self) -> str:
        return "e-" + digest([
            self.snapshot, self.commit, self.content_digest, self.file, self.line, self.symbol,
        ])

    @property
    def location(self) -> str:
        point = f"{self.file}:{self.line}" if self.line is not None else self.file
        return f"{point} · {self.symbol}" if self.symbol else point

    @property
    def versioned(self) -> bool:
        return bool(self.commit and self.content_digest)

    @classmethod
    def at(cls, snapshot: dict, source: dict) -> "EvidenceRef":
        return cls(
            snapshot["id"], snapshot.get("commit", ""), snapshot.get("content_digest", ""),
            source["file"], source.get("line"), source.get("symbol"),
        )


class ExcerptGrants:
    """The manifest is prepared by the deployment for its authorized reader scope."""

    def __init__(self, excerpts: dict[EvidenceRef, str] | None = None):
        self._excerpts = dict(excerpts or {})
        for ref, excerpt in self._excerpts.items():
            valid_line = type(ref.line) is int and ref.line > 0
            valid_symbol = isinstance(ref.symbol, str) and bool(ref.symbol)
            if (not isinstance(ref.snapshot, str) or not ref.snapshot
                    or not isinstance(ref.file, str) or "\\" in ref.file or "\0" in ref.file
                    or any(part in ("", ".", "..") for part in ref.file.split("/"))
                    or not isinstance(ref.commit, str)
                    or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", ref.commit)
                    or not isinstance(ref.content_digest, str)
                    or not re.fullmatch(r"sha256:[0-9a-f]{64}", ref.content_digest)
                    or (ref.line is not None and not valid_line)
                    or (ref.symbol is not None and not valid_symbol)
                    or not (valid_line or valid_symbol)):
                raise ValueError("證據授權須指定快照、提交、內容摘要、檔案及行號或符號。")
            if (not isinstance(excerpt, str) or not excerpt.strip()
                    or len(excerpt) > 1200 or len(excerpt.splitlines()) > 12):
                raise ValueError("每個證據節錄須為非空文字，至多 1,200 字元和 12 行。")

    @classmethod
    def load(cls, path: Path) -> "ExcerptGrants":
        records = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(records, list):
            raise ValueError("證據授權須為 JSON 陣列。")
        excerpts = {}
        for record in records:
            ref = EvidenceRef(
                record["snapshot"], record["commit"], record["content_digest"],
                record["file"], record.get("line"), record.get("symbol"),
            )
            if ref in excerpts:
                raise ValueError("證據授權包含重複的來源位置。")
            excerpts[ref] = record["excerpt"]
        return cls(excerpts)

    def read(self, ref: EvidenceRef) -> str | None:
        return self._excerpts.get(ref) if ref.versioned else None
