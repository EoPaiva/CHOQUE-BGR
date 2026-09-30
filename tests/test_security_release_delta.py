"""Release payloads must be verified even on the idempotent path."""
import shutil
from pathlib import Path

import pytest

from scripts import install_security_release_delta as delta


def stage(root: Path) -> None:
    repository = Path(__file__).resolve().parents[1]
    for name in delta.PAYLOAD:
        destination = root / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repository / name, destination)
    for name in delta.SOURCE:
        for prefix in (root, root / "_shield_release" / "source"):
            destination = prefix / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(repository / name, destination)


def test_idempotent_delta_still_verifies_payloads(tmp_path, monkeypatch, capsys):
    stage(tmp_path)
    before = {name: (tmp_path / name).read_bytes() for name in delta.SOURCE}
    monkeypatch.setattr("sys.argv", ["delta", "--root", str(tmp_path), "--apply"])
    delta.main()
    output = capsys.readouterr().out
    assert "PAYLOAD_VERIFIED files=6" in output
    assert "DELTA_ALREADY_APPLIED" in output
    assert all((tmp_path / name).read_bytes() == value for name, value in before.items())
    assert not (tmp_path / "data").exists()


def test_tampered_payload_fails_before_any_write(tmp_path, monkeypatch):
    stage(tmp_path)
    before = {name: (tmp_path / name).read_bytes() for name in delta.SOURCE}
    payload = tmp_path / next(iter(delta.PAYLOAD))
    payload.write_text(payload.read_text(encoding="utf-8") + "\n# corruption\n", encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["delta", "--root", str(tmp_path), "--apply"])
    with pytest.raises(RuntimeError, match="payload fingerprint mismatch"):
        delta.main()
    assert all((tmp_path / name).read_bytes() == value for name, value in before.items())
    assert not (tmp_path / "data").exists()
