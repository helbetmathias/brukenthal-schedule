"""Run a live import without publishing, notifying or overwriting the feed."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import scraper


def main():
    with TemporaryDirectory() as folder:
        output = Path(folder) / "timetable.json"
        with patch.object(scraper, "OUTPUT_FILE", output), patch.object(scraper, "WORKER_AUTH_KEY", ""):
            scraper.main()
        feed = json.loads(output.read_text(encoding="utf-8"))
        print(f"Previewed {len(feed['calendar'])} classes. No changes published.")


if __name__ == "__main__":
    main()
