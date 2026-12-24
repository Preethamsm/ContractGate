import csv
import io
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path


@dataclass
class Source:
    name: str
    digest: str
    header: list[str]
    rows: list[list[str]]


def snapshot(path: Path) -> Source:
    content = path.read_bytes()
    reader = csv.reader(
        io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True
    )
    return Source(
        path.name, sha256(content).hexdigest(), next(reader, []), list(reader)
    )
