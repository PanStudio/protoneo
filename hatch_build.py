"""Build the UI for source checkouts; release sdists already contain it."""

import os
import subprocess
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version, build_data):
        root = Path(self.root)
        environment = {key: value for key, value in os.environ.items() if key != "VIRTUAL_ENV"}
        if not (root / "ui/dist/index.html").is_file():
            subprocess.run(
                ["uv", "run", "--locked", "scripts/ui.py", "install"],
                cwd=root,
                check=True,
                env=environment,
            )
            subprocess.run(
                ["uv", "run", "--locked", "scripts/ui.py", "build"],
                cwd=root,
                check=True,
                env=environment,
            )
