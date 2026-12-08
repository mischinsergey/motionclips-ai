"""Точка входа: python -m app.worker"""

from __future__ import annotations

import sys

from app.worker.runner import main

if __name__ == "__main__":
    sys.exit(main())
