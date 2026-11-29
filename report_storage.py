from datetime import datetime
from pathlib import Path


def save_report(base_dir: Path, filename: str, content: str) -> Path:
    latest_dir = base_dir / "reports" / "latest"
    archive_dir = base_dir / "reports" / "archive" / datetime.now().strftime("%Y-%m-%d")
    latest_dir.mkdir(parents=True, exist_ok=True)
    archive_dir.mkdir(parents=True, exist_ok=True)

    latest_path = latest_dir / filename
    archive_path = archive_dir / filename
    latest_path.write_text(content, encoding="utf-8")
    archive_path.write_text(content, encoding="utf-8")
    return latest_path
