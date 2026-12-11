"""Testes smoke do CLI (sem dados pessoais ou dependencias do vault real)."""

from pathlib import Path

from typer.testing import CliRunner

from genealogia_familia import __version__
from genealogia_familia.cli import app

runner = CliRunner()


def test_version_command() -> None:
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout


def test_doctor_with_synthetic_config(tmp_path: Path) -> None:
    vault_dir = tmp_path / "vault"
    fam_dir = vault_dir / "30_AREAS" / "FAMILIA" / "SILVA" / "GENEALOGIA"
    fam_dir.mkdir(parents=True)

    cfg = tmp_path / "familias.yaml"
    cfg.write_text(
        "familias:\n"
        "  silva:\n"
        "    nome: Familia Silva\n"
        "    vault_dir: 30_AREAS/FAMILIA/SILVA/GENEALOGIA\n"
        "    drive_dir: Genealogia-Acervo/SILVA\n",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["doctor", "--config", str(cfg), "--vault", str(vault_dir)])
    assert result.exit_code == 0
    assert "silva" in result.stdout
    assert "OK (30_AREAS/FAMILIA/SILVA/GENEALOGIA)" in result.stdout
