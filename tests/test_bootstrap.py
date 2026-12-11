"""Testes do comando init-familia (bootstrap multi-familia)."""

from pathlib import Path

from typer.testing import CliRunner

from genealogia_familia.bootstrap import init_familia
from genealogia_familia.cli import app

runner = CliRunner()


def test_init_familia_creates_expected_files_without_empty_subfolders(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()

    criados = init_familia("santos-teste", "Familia Santos", vault)
    assert len(criados) == 7

    base = vault / "30_AREAS" / "FAMILIA" / "SANTOS-TESTE" / "GENEALOGIA"
    assert (base / "MOC-genealogia-santos-teste.md").is_file()
    assert (base / "_VISAO.md").is_file()
    assert (base / "ARVORE" / "linha-do-tempo-santos-teste.md").is_file()
    assert (base / "ARVORE" / "linha-do-tempo-comparada.md").is_file()
    assert (base / "ARVORE" / "painel-noticias-e-historias.md").is_file()
    assert (base / "ARVORE" / "painel-lacunas-e-buscas.md").is_file()
    assert (base / "ARVORE" / "BASE-pessoas-santos-teste.base").is_file()

    # Nao deve antecipar subpastas vazias
    for sub in ("PESSOAS", "EVENTOS", "FONTES", "NOTICIAS", "ANEXOS", "PESQUISAS"):
        assert not (base / sub).exists()

    # Idempotencia: segunda execucao sem --force nao reescreve arquivos
    segunda = init_familia("santos-teste", "Familia Santos", vault)
    assert segunda == []


def test_cli_init_familia_dry_run(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    res = runner.invoke(
        app,
        ["init-familia", "costa", "--nome", "Familia Costa", "--vault", str(vault), "--dry-run"],
    )
    assert res.exit_code == 0
    assert "[DRY-RUN]" in res.stdout
    assert not (vault / "30_AREAS" / "FAMILIA" / "COSTA").exists()
