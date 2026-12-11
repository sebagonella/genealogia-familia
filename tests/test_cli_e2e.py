"""Testes E2E multi-familia do CLI (100% sintetico, sem dados pessoais reais)."""

import json
from pathlib import Path

from typer.testing import CliRunner

from genealogia_familia.cli import app
from genealogia_familia.models import write_markdown_note

runner = CliRunner()


def test_cli_multi_family_end_to_end(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()

    # 1. Inicializar dois ramos distintos (silva e oliveira) via CLI
    res_s = runner.invoke(
        app, ["init-familia", "silva", "--nome", "Familia Silva", "--vault", str(vault)]
    )
    assert res_s.exit_code == 0, res_s.stdout

    res_o = runner.invoke(
        app, ["init-familia", "oliveira", "--nome", "Familia Oliveira", "--vault", str(vault)]
    )
    assert res_o.exit_code == 0, res_o.stdout

    silva_dir = vault / "30_AREAS" / "FAMILIA" / "SILVA" / "GENEALOGIA"
    oliveira_dir = vault / "30_AREAS" / "FAMILIA" / "OLIVEIRA" / "GENEALOGIA"
    (silva_dir / "PESSOAS").mkdir(parents=True)
    (silva_dir / "EVENTOS").mkdir(parents=True)
    (silva_dir / "NOTICIAS").mkdir(parents=True)
    (oliveira_dir / "PESSOAS").mkdir(parents=True)

    # Pessoa 1 (ramo silva)
    write_markdown_note(
        silva_dir / "PESSOAS" / "joao-silva.md",
        {
            "data": "2026-12-11",
            "tipo": "referencia",
            "status": "revisar",
            "area": "familia",
            "familias": ["silva"],
            "cr_id": "silva-joao",
            "cr_type": "person",
            "nome_completo": "Joao Silva",
            "sexo": "M",
            "vivo": False,
            "father": "",
            "mother": "",
            "spouse": [
                "[[30_AREAS/FAMILIA/OLIVEIRA/GENEALOGIA/PESSOAS/ana-oliveira|Ana Oliveira]]"
            ],
            "children": [
                "[[30_AREAS/FAMILIA/SILVA/GENEALOGIA/PESSOAS/carlos-silva-oliveira|Carlos]]"
            ],
            "born": "1890-02-10",
            "born_display": "1890-02-10",
            "born_precision": "exata",
            "died": "1955-08-20",
            "died_display": "1955-08-20",
            "died_precision": "exata",
            "confianca": "comprovado",
            "fontes": [],
        },
        "# Joao Silva\n",
    )

    # Pessoa 2 (ramo oliveira)
    write_markdown_note(
        oliveira_dir / "PESSOAS" / "ana-oliveira.md",
        {
            "data": "2026-12-11",
            "tipo": "referencia",
            "status": "revisar",
            "area": "familia",
            "familias": ["oliveira"],
            "cr_id": "oliveira-ana",
            "cr_type": "person",
            "nome_completo": "Ana Oliveira",
            "sexo": "F",
            "vivo": False,
            "father": "",
            "mother": "",
            "spouse": ["[[30_AREAS/FAMILIA/SILVA/GENEALOGIA/PESSOAS/joao-silva|Joao Silva]]"],
            "children": [
                "[[30_AREAS/FAMILIA/SILVA/GENEALOGIA/PESSOAS/carlos-silva-oliveira|Carlos]]"
            ],
            "born": "1895-04-01",
            "born_display": "1895-04-01",
            "born_precision": "exata",
            "confianca": "provavel",
            "fontes": [],
        },
        "# Ana Oliveira\n",
    )

    # Pessoa 3 na intersecao dos dois ramos (nota unica, duas familias)
    write_markdown_note(
        silva_dir / "PESSOAS" / "carlos-silva-oliveira.md",
        {
            "data": "2026-12-11",
            "tipo": "referencia",
            "status": "revisar",
            "area": "familia",
            "familias": ["silva", "oliveira"],
            "cr_id": "silva-oliveira-carlos",
            "cr_type": "person",
            "nome_completo": "Carlos Silva Oliveira",
            "sexo": "M",
            "vivo": True,
            "father": "[[30_AREAS/FAMILIA/SILVA/GENEALOGIA/PESSOAS/joao-silva|Joao Silva]]",
            "mother": (
                "[[30_AREAS/FAMILIA/OLIVEIRA/GENEALOGIA/PESSOAS/ana-oliveira|Ana Oliveira]]"
            ),
            "spouse": [],
            "children": [],
            "born": "1985-11-12",
            "born_display": "1985-11-12",
            "born_precision": "exata",
            "confianca": "comprovado",
            "fontes": [],
        },
        "# Carlos Silva Oliveira\n",
    )

    # Evento + noticia com incluir_timeline
    write_markdown_note(
        silva_dir / "EVENTOS" / "1920-05-01-casamento-joao-ana.md",
        {
            "data": "2026-12-11",
            "tipo": "referencia",
            "status": "vigente",
            "area": "familia",
            "familias": ["silva", "oliveira"],
            "cr_id": "evt-casamento-joao-ana",
            "cr_type": "event",
            "tipo_evento": "casamento",
            "data_ordenacao": "1920-05-01",
            "data_exibicao": "1920-05-01",
            "precisao": "exata",
            "local": "Rio de Janeiro",
            "pessoas": [
                "[[30_AREAS/FAMILIA/SILVA/GENEALOGIA/PESSOAS/joao-silva|Joao Silva]]",
                "[[30_AREAS/FAMILIA/OLIVEIRA/GENEALOGIA/PESSOAS/ana-oliveira|Ana Oliveira]]",
            ],
            "fontes": [],
        },
        "# Casamento\n",
    )
    write_markdown_note(
        silva_dir / "NOTICIAS" / "1930-09-10-nota-jornal.md",
        {
            "data": "2026-12-11",
            "tipo": "referencia",
            "status": "vigente",
            "area": "familia",
            "familias": ["silva"],
            "cr_id": "src-noticia-1930",
            "cr_type": "source",
            "subtipo": "noticia",
            "data_ordenacao": "1930-09-10",
            "data_exibicao": "1930-09-10",
            "incluir_timeline": True,
            "pessoas": ["[[30_AREAS/FAMILIA/SILVA/GENEALOGIA/PESSOAS/joao-silva|Joao Silva]]"],
        },
        "# Nota no Jornal\n",
    )

    # 2. Validate global (--todas) atravessando os dois ramos ligados na intersecao
    res_val = runner.invoke(
        app, ["validate", "--todas", "--vault", str(vault), "--json"]
    )
    assert res_val.exit_code == 0, res_val.stdout
    payload_val = json.loads(res_val.stdout)
    assert payload_val["errors"] == 0
    assert payload_val["summaries"][0]["pessoas"] == 3

    # 3. Export canvas + gedcom + gaps em oliveira via CLI
    res_can = runner.invoke(
        app, ["export", "canvas", "--familia", "oliveira", "--vault", str(vault)]
    )
    assert res_can.exit_code == 0
    assert (oliveira_dir / "ARVORE" / "arvore-oliveira.canvas").is_file()

    ged_out = tmp_path / "silva.ged"
    res_ged = runner.invoke(
        app,
        [
            "export",
            "gedcom",
            "--familia",
            "silva",
            "--vault",
            str(vault),
            "--output",
            str(ged_out),
            "--ocultar-vivos",
        ],
    )
    assert res_ged.exit_code == 0
    ged_txt = ged_out.read_text(encoding="utf-8")
    assert "Privado /Oliveira/" in ged_txt
    assert "1985" not in ged_txt

    res_gaps = runner.invoke(
        app, ["gaps", "--familia", "silva", "--vault", str(vault), "--json"]
    )
    assert res_gaps.exit_code == 0
    gaps_payload = json.loads(res_gaps.stdout)
    assert gaps_payload["total_com_lacunas"] >= 1

    # 4. Ingest JSON em documento texto sintetico + import-gedcom --json (dry-run & apply)
    doc_txt = tmp_path / "recorte.txt"
    doc_txt.write_text("Registro mencionando Joao Silva em 1910.", encoding="utf-8")
    res_ing = runner.invoke(
        app,
        [
            "ingest",
            str(doc_txt),
            "--query",
            "Joao Silva",
            "--work-dir",
            str(tmp_path / ".work"),
            "--json",
        ],
    )
    assert res_ing.exit_code == 0
    ing_payload = json.loads(res_ing.stdout)
    assert ing_payload["nivel_executado"] == 0
    assert len(ing_payload["matches"]) == 1

    ged_in = tmp_path / "import.ged"
    ged_in.write_text(
        "0 HEAD\n1 SOUR MyHeritage\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n"
        "0 @I1@ INDI\n1 NAME Joao /Silva/\n1 BIRT\n2 DATE 1890\n"
        "0 @I2@ INDI\n1 NAME Beatriz /Costa/\n1 SEX F\n1 BIRT\n2 DATE 1922\n0 TRLR\n",
        encoding="utf-8",
    )
    res_imp_dry = runner.invoke(
        app,
        [
            "import-gedcom",
            str(ged_in),
            "--familia",
            "oliveira",
            "--origem",
            "myheritage",
            "--vault",
            str(vault),
            "--json",
        ],
    )
    assert res_imp_dry.exit_code == 0
    imp_dry = json.loads(res_imp_dry.stdout)
    assert imp_dry["dry_run"] is True
    assert imp_dry["novas"] == 2

    res_imp_app = runner.invoke(
        app,
        [
            "import-gedcom",
            str(ged_in),
            "--familia",
            "oliveira",
            "--origem",
            "myheritage",
            "--vault",
            str(vault),
            "--apply",
            "--json",
        ],
    )
    assert res_imp_app.exit_code == 0
    imp_app = json.loads(res_imp_app.stdout)
    assert imp_app["dry_run"] is False
    assert (oliveira_dir / "PESSOAS" / "beatriz-costa.md").is_file()
