import json
import os
from pathlib import Path


def save(directory: Path, report: dict):
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f'{report["id"]}.json'
    temporary = target.with_suffix(".tmp")
    with temporary.open("w") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(target)


def read(directory: Path, execution_id: str) -> dict:
    from uuid import UUID
    execution_id = str(UUID(execution_id))
    return json.loads((directory / f"{execution_id}.json").read_text())


def list_reports(directory: Path) -> list[dict]:
    if not directory.exists():
        return []
    return sorted(
        (json.loads(path.read_text()) for path in directory.glob("*.json")),
        key=lambda report: report["started_at"], reverse=True,
    )
