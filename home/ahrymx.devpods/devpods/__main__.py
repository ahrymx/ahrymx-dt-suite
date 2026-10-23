"""`python -m devpods`, which is also what `devpods-run` and the launcher call."""

from __future__ import annotations

import sys

from devpods.cli import main

if __name__ == "__main__":
    sys.exit(main())
