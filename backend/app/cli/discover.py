"""Run one discovery cycle from the command line.

python -m app.cli.discover                 # every enabled source
python -m app.cli.discover remotive lever  # only these
"""

import json
import sys

from app.core.config import get_settings
from app.core.db import system_session
from app.core.logging import configure_logging
from app.modules.discovery.runner import run_discovery


def main(argv: list[str]) -> int:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    with system_session() as db:
        result = run_discovery(db, trigger="manual", sources=argv or None)
    print(json.dumps(result, indent=2, default=str))
    return 0 if any(run["status"] != "failed" for run in result["runs"]) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
