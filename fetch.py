"""Get standalone x86-64 binaries from emqx/MQTTX. No binary is run with a token."""
import hashlib
import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = "emqx/MQTTX"
BINS = Path("bin")


def api(path):
    return subprocess.check_output(["gh", "api", f"repos/{REPO}/{path}"])


def verify(data, expected):
    actual = "sha256:" + hashlib.sha256(data).hexdigest()
    if not expected or actual != expected:
        raise ValueError(f"SHA256 mismatch: expected {expected}, got {actual}")
    return actual


def release(tag, name):
    if not re.fullmatch(r"(?:cli-rs-)?v\d+\.\d+\.\d+(?:-preview-rs\.\d+)?", tag):
        raise ValueError("Use an MQTTX release tag")
    meta = json.loads(api(f"releases/tags/{tag}"))
    asset, = [a for a in meta["assets"] if a["name"] == name]
    url = asset["browser_download_url"]
    if url.lower() != f"https://github.com/{REPO}/releases/download/{tag}/{name}".lower():
        raise ValueError("Unexpected release URL")
    data = subprocess.check_output(["curl", "-fsSL", "--proto", "=https", "--retry", "3", url])
    verify(data, asset["digest"])
    return data, dict(source=meta["html_url"], tag=tag, asset=name)


def artifact(spec, name):
    match = re.fullmatch(r"ci:(\d+):([a-f0-9]{64})", spec)
    if not match:
        raise ValueError("Use ci:<artifact ID>:<binary SHA256> for a trusted CI build")
    asset_id, expected = match.groups()
    path = f"actions/artifacts/{asset_id}"
    meta = json.loads(api(path))
    if meta["name"] != name or meta["expired"]:
        raise ValueError("Wrong or expired Linux artifact")
    blob = api(path + "/zip")
    verify(blob, meta["digest"])
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        member, = archive.infolist()
        if member.filename != name or member.file_size > 100_000_000:
            raise ValueError("Unexpected CI archive")
        data = archive.read(member)
    verify(data, "sha256:" + expected)
    run = meta["workflow_run"]
    return data, dict(source=f"https://github.com/{REPO}/actions/runs/{run['id']}",
                      commit=run["head_sha"], artifact_id=asset_id, asset=name,
                      archive_sha256=meta["digest"].split(":")[1])


def built(sha, name):
    root = Path("source")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    if sha != head:
        raise ValueError("Unexpected Rust commit")
    data = (root / "cli-rs/target/x86_64-unknown-linux-gnu/release/mqttx").read_bytes()
    return data, dict(source=f"https://github.com/{REPO}/commit/{sha}", commit=sha,
                      rustc="1.94.0", asset=name)


def main(node, rust):
    sources = {}
    for edition, spec, name in [("node", node, "mqttx-cli-linux-x64"),
                                ("rust", rust, "mqttx-cli-rs-linux-x64")]:
        fetch = artifact if edition == "rust" and spec.startswith("ci:") else release
        if edition == "rust" and re.fullmatch("[a-f0-9]{40}", spec):
            fetch = built
        data, info = fetch(spec, name)
        if data[:5] != b"\x7fELF\x02" or data[18:20] != b"\x3e\x00":
            raise ValueError("Expected an x86-64 Linux ELF executable")
        dest = BINS / edition / "mqttx"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        dest.chmod(0o755)
        sources[edition] = dict(info, sha256=hashlib.sha256(data).hexdigest(), size=len(data))
        print(edition, sources[edition])
    (BINS / "sources.json").write_text(json.dumps(sources, indent=2) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
