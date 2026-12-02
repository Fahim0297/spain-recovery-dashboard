"""Test-wide settings: never touch the real cache, never start background refreshes."""

import os
import tempfile
from pathlib import Path

os.environ["RECOVERY_DB"] = str(Path(tempfile.mkdtemp()) / "test.sqlite")
os.environ["DISABLE_SCHEDULER"] = "1"
