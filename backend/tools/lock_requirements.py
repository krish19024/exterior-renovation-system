"""Writes requirements.lock: every package the container installs, with its exact version and file hashes.

Run it from backend/ after changing requirements.txt:  .venv/Scripts/python tools/lock_requirements.py
"""

import json
import re
import subprocess
import sys
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
PLATFORMS = ["manylinux_2_28_x86_64", "manylinux_2_27_x86_64", "manylinux2014_x86_64", "manylinux_2_17_x86_64"]
# pip reads the markers of the computer it runs on, so what only Linux needs is named here
LINUX_ONLY = ["uvloop"]


def resolve() -> list[tuple[str, str]]:
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder) / "report.json"
        command = [sys.executable, "-m", "pip", "install", "--dry-run", "--ignore-installed", "--quiet"]
        command += ["--target", folder, "--python-version", "3.12", "--only-binary=:all:", "--report", str(report)]
        for p in PLATFORMS:
            command += ["--platform", p]
        subprocess.run([*command, "-r", str(HERE / "requirements.txt"), *LINUX_ONLY], check=True)
        found = json.loads(report.read_text(encoding="utf-8"))["install"]
    names = {re.sub(r"[-_.]+", "-", i["metadata"]["name"]).lower(): i["metadata"]["version"] for i in found}
    names.pop("colorama", None)  # Windows only
    return sorted(names.items())


def hashes(package: tuple[str, str]) -> list[str]:
    name, version = package
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=30) as r:
        files = json.load(r)["urls"]
    return sorted(f["digests"]["sha256"] for f in files if f["packagetype"] == "bdist_wheel" and not f["yanked"])


def main() -> None:
    packages = resolve()
    with ThreadPoolExecutor(8) as pool:
        found = list(pool.map(hashes, packages))
    lines = ["# Made by tools/lock_requirements.py for Linux and Python 3.12. Do not edit by hand"]
    for (name, version), digests in zip(packages, found, strict=True):
        lines.append(" \\\n".join([f"{name}=={version}", *(f"    --hash=sha256:{d}" for d in digests)]))
    (HERE / "requirements.lock").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(packages)} packages locked")


if __name__ == "__main__":
    main()
