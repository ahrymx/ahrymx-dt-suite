"""`python -m flatpaks`, which is also what `flatpaks-run` and the launcher call."""

from __future__ import annotations

import sys

from flatpaks.cli import main

if __name__ == "__main__":
    sys.exit(main())
