#!/usr/bin/env python3
"""Run the shared Linux Backup CLI directly from a checkout."""
from integrity_backup.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
