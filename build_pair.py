"""Stage two locked release builds in separate target directories on one runner."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from benchmark import BINS, EDITIONS


def build(edition, sha):
    root = Path("sources") / edition
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    if not re.fullmatch("[0-9a-f]{40}", sha) or actual != sha:
        raise ValueError(f"Unexpected revision for {edition}")
    project = root / "cli-rs"
    target = "x86_64-unknown-linux-gnu"
    subprocess.run(["cargo", "build", "--locked", "--release", "--target", target,
                    "--target-dir", "target"], cwd=project, check=True)
    dest = BINS / edition / "mqttx"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(project / "target" / target / "release" / "mqttx", dest)
    return dict(source=f"https://github.com/emqx/MQTTX/commit/{sha}", commit=sha,
                rustc=subprocess.check_output(["rustc", "-V"], text=True).strip(),
                sha256=hashlib.sha256(dest.read_bytes()).hexdigest(), size=dest.stat().st_size)


if __name__ == "__main__":
    before, after = sys.argv[1:]
    if before == after:
        raise ValueError("Select two distinct MQTTX revisions")
    sources = {ed: build(ed, rev) for ed, rev in zip(EDITIONS, (before, after))}
    (BINS / "sources.json").write_text(json.dumps(sources, indent=2) + "\n")
