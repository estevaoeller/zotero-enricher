from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Iterable


def create_run_id(now: datetime | None = None, root: Path | None = None) -> str:
    now = now or datetime.now().astimezone()
    root = root or Path.cwd()
    prefix = f"RUN-{now:%Y%m%d}-"
    run_dir = root / "journal" / "runs"
    existing = list(run_dir.glob(f"{prefix}*.yaml")) if run_dir.exists() else []
    numbers: list[int] = []
    for path in existing:
        try:
            numbers.append(int(path.stem.rsplit("-", 1)[-1]))
        except ValueError:
            continue
    return f"{prefix}{(max(numbers, default=0) + 1):03d}"


def _yaml_scalar(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{text}"'


def write_manifest(path: Path, entries: Iterable[tuple[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = "\n".join(f"{key}: {_yaml_scalar(value)}" for key, value in entries) + "\n"
    path.write_text(content, encoding="utf-8")


def append_daily_journal(root: Path, *, run_id: str, summary: str, outputs: list[Path]) -> None:
    now = datetime.now().astimezone()
    journal_path = root / "journal" / f"{now:%Y-%m-%d}.md"
    journal_path.parent.mkdir(parents=True, exist_ok=True)
    block = [
        "",
        f"## {now:%H:%M} — {run_id}",
        "",
        summary,
        "",
        "Saídas:",
    ]
    block.extend(f"- `{path.as_posix()}`" for path in outputs)
    block.append("")
    with journal_path.open("a", encoding="utf-8") as handle:
        handle.write("\n".join(block))
