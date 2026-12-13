"""Entry point used by the packaged executable and by ``python -m vyra``."""

from __future__ import annotations

import sys

from vyra.cli import main

if __name__ == "__main__":
    sys.exit(main())
