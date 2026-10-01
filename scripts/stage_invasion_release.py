"""Build only the reviewed isolated release. No environment or user data is copied."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from install_invasion_release_delta import CERBERUS, INTEGRATIONS, NEW_FILES, digest


def stage(source, destination, preflight):
    manifest = json.loads(preflight.read_text("utf-8"))
    if set(manifest["preimages"]) != INTEGRATIONS or set(manifest["updates"]) != CERBERUS:
        raise RuntimeError("Preflight scope mismatch")
    if len(manifest.get("backup_sha256", "")) != 64:
        raise RuntimeError("Verified production backup required")
    destination.mkdir(parents=True, exist_ok=False)
    release = destination / "_invasion_release"
    manifest["payload"] = {}
    for name in sorted(INTEGRATIONS | CERBERUS | NEW_FILES):
        data = (source / name).read_bytes()
        target = release / "source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        manifest["payload"][name] = digest(data)
    for name in (
        "install_invasion_release_delta.py",
        "verify_invasion_release.py",
        "activate_invasion_panel.py",
    ):
        shutil.copyfile(source / "scripts" / name, release / name)
    (release / "manifest.json").write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
    # CLI app commit needs application metadata, never runtime config/environment.
    shutil.copyfile(source / "discloud.config", destination / "discloud.config")
    print(f"INVASION_BUNDLE_READY files={len(manifest['payload'])} destination={destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--preflight", type=Path, required=True)
    args = parser.parse_args()
    stage(args.source.resolve(), args.destination.resolve(), args.preflight.resolve())
