"""Configuration shared by the GUI and the user service."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import math
import os
from pathlib import Path
import tempfile

MAX_TEXT_BYTES = 50
MIN_SECONDS, MAX_SECONDS = 1, 600


@dataclass
class Page:
    source: str
    label: str
    seconds: float = 5
    enabled: bool = True


def config_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "ryuo-oled" / "config.json"


def default_pages(sensors) -> list[Page]:
    wanted = ("CPU TEMP", "GPU TEMP", "GPU POWER", "GPU FAN", "GPU USAGE")
    by_label = {sensor.default_label: sensor for sensor in sensors}
    return [Page(by_label[label].id, label) for label in wanted if label in by_label]


def check_label(label: str) -> str:
    """Return a label the display protocol can carry, or raise ValueError."""
    if not isinstance(label, str) or not label.strip():
        raise ValueError("the label is empty")
    if any(ord(char) < 32 for char in label):
        raise ValueError("the label contains invalid characters")
    if len(label.encode("utf-8")) > MAX_TEXT_BYTES:
        raise ValueError(f"the label exceeds {MAX_TEXT_BYTES} bytes")
    return label


def parse(data: object) -> list[Page]:
    if not isinstance(data, dict) or not isinstance(data.get("pages"), list):
        raise ValueError("invalid configuration: missing 'pages' list")
    pages = []
    for item in data["pages"]:
        if not isinstance(item, dict) or not isinstance(item.get("source"), str):
            raise ValueError("invalid configuration: page without 'source'")
        seconds, enabled = item.get("seconds", 5), item.get("enabled", True)
        if (isinstance(seconds, bool) or not isinstance(seconds, (int, float))
                or not math.isfinite(seconds) or not MIN_SECONDS <= seconds <= MAX_SECONDS):
            raise ValueError(f"the duration must be between {MIN_SECONDS} and {MAX_SECONDS} seconds")
        if not isinstance(enabled, bool):
            raise ValueError("'enabled' must be true or false")
        pages.append(Page(item["source"], check_label(item.get("label")), seconds, enabled))
    return pages


def load(path: Path | None = None) -> list[Page] | None:
    """Return the saved pages, or None when nothing was saved yet."""
    try:
        text = (path or config_path()).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    return parse(json.loads(text))


def save(pages: list[Page], path: Path | None = None) -> None:
    path = path or config_path()
    data = {"pages": [asdict(page) for page in pages]}
    parse(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Replace atomically: the running service may read the file at any moment.
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".config-")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise
