"""Allow running as `python3 -m rsynctui`."""

from __future__ import annotations

import sys

from rsynctui.cli import main

if __name__ == "__main__":
    sys.exit(main())
