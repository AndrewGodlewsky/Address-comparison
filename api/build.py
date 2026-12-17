"""Stage only the files needed for a Linux remote build on Azure Functions."""

import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def stage():
    cache = ROOT / ".cache"
    cache.mkdir(exist_ok=True)
    target = Path(tempfile.mkdtemp(prefix="function-", dir=cache))
    for name in ("function_app.py", "host.json"):
        shutil.copyfile(ROOT / "api" / name, target / name)
    (target / "address_match").mkdir()
    for name in ("__init__.py", "normalize.py", "china.py", "calibration.py", "reference.json"):
        shutil.copyfile(ROOT / "address_match" / name, target / "address_match" / name)
    subprocess.run(
        [
            "uv",
            "export",
            "--locked",
            "--no-dev",
            "--group",
            "api",
            "--no-emit-project",
            "--no-header",
            "--no-annotate",
            "--no-hashes",
            "--output-file",
            str(target / "requirements.txt"),
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        check=True,
    )
    return target


if __name__ == "__main__":
    print(stage())
