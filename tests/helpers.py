import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from integrity_backup.config import Config


class TemporarySource(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="cit244-tests-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        environment = patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.root / "app-state")})
        environment.start()
        self.addCleanup(environment.stop)
        self.source = self.root / "source"
        self.source.mkdir()
        self.config = Config(self.source, self.root / "repository", self.root / "restored", 0, 26)

    def write(self, name, content=b"approved\n", mode=0o640):
        path = self.source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        path.chmod(mode)
        return path

    def config_file(self, **changes):
        path = self.root / "config.json"
        raw = {"source_dir": "source", "repository_dir": "repository", "restore_dir": "restored",
               "minimum_free_mib": 0, "overdue_hours": 26, **changes}
        path.write_text(json.dumps(raw), encoding="utf-8")
        return path
