"""Testes de validacao de grafo, exportacao Canvas/GEDCOM e analise de lacunas."""

import json
from pathlib import Path

from genealogia_familia.graph.canvas_export import export_canvas
from genealogia_familia.graph.gaps import analyze_gaps
from genealogia_familia.graph.gedcom_export import render_gedcom
from genealogia_familia.graph.loader import load_family_graph
from genealogia_familia.graph.validator import validate_family_graph
from genealogia_familia.models import write_markdown_note


def _write_person(
    pessoas_dir: Path,
    slug: str,
    nome: str,
    sexo: str = "M",
    vivo: bool = False,
    father: str = "",
    mother: str = "",
    spouse: list[str] | None = None,
    children: list[str] | None = None,
    born: str = "",
    died: str = "",
    confianca: str = "comprovado",
    fontes: list[str] | None = None,
) -> None:
    fm = {
        "data": "2026-12-11",
        "data_atualizacao": "2026-12-11 01:00",
        "tipo": "referencia",
        "status": "revisar",
        "area": "familia",
        "familias": ["silva"],
        "cr_id": f"silva-{slug}",
        "cr_type": "person",
        "nome_completo": nome,
        "sexo": sexo,
        "vivo": vivo,
        "father": father,
        "mother": mother,
        "spouse": spouse or [],
        "children": children or [],
        "born": born,
        "born_display": born,
        "born_precision": "exata" if born else "desconhecida",
        "born_place": "Brasil",
        "died": died,
        "died_display": died,
        "died_precision": "exata" if died else "desconhecida",
        "died_place": "",
        "familysearch_id": "",
        "myheritage_id": "",
        "confianca": confianca,
        "fontes": fontes or [],
    }
    write_markdown_note(pessoas_dir / f"{slug}.md", fm, f"# {nome}\n")


def test_valid_graph_canvas_gedcom_and_gaps(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    fam_dir = vault / "30_AREAS" / "FAMILIA" / "SILVA" / "GENEALOGIA"
    pessoas = fam_dir / "PESSOAS"
    fontes = fam_dir / "FONTES"
    pessoas.mkdir(parents=True)
    fontes.mkdir(parents=True)

    write_markdown_note(
        fontes / "1900-certidao.md",
        {
            "data": "2026-12-11",
            "tipo": "referencia",
            "status": "vigente",
            "area": "familia",
            "familias": ["silva"],
            "cr_id": "src-1900",
            "cr_type": "source",
            "pessoas": ["[[PESSOAS/joao-silva|Joao Silva]]"],
        },
        "# Fonte\n",
    )

    _write_person(
        pessoas,
        "joao-silva",
        "Joao Silva",
        sexo="M",
        spouse=["[[PESSOAS/maria-santos|Maria Santos]]"],
        children=["[[PESSOAS/lucas-silva|Lucas Silva]]"],
        born="1880-05-10",
        died="1940-08-01",
        fontes=["[[FONTES/1900-certidao]]"],
    )
    _write_person(
        pessoas,
        "maria-santos",
        "Maria Santos",
        sexo="F",
        spouse=["[[PESSOAS/joao-silva|Joao Silva]]"],
        children=["[[PESSOAS/lucas-silva|Lucas Silva]]"],
        born="1885-03-20",
        died="1950-01-15",
        fontes=["[[FONTES/1900-certidao]]"],
    )
    _write_person(
        pessoas,
        "lucas-silva",
        "Lucas Silva",
        sexo="M",
        vivo=True,
        father="[[PESSOAS/joao-silva|Joao Silva]]",
        mother="[[PESSOAS/maria-santos|Maria Santos]]",
        born="1980-02-02",
        fontes=["[[FONTES/1900-certidao]]"],
    )
    _write_person(
        pessoas,
        "ana-costa",
        "Ana Costa",
        sexo="F",
        confianca="hipotese",
    )

    graph = load_family_graph(fam_dir, vault)
    issues = validate_family_graph(graph, vault)
    # Sem erros (pode haver warning de idade parental para o exemplo sintetico)
    assert [i for i in issues if i.severity == "error"] == []

    canvas_out = fam_dir / "ARVORE" / "arvore-silva.canvas"
    data = export_canvas(graph, canvas_out)
    parsed = json.loads(canvas_out.read_text(encoding="utf-8"))
    assert len(parsed["nodes"]) == 5  # 4 pessoas + 1 grupo de desconectados
    assert any(n["type"] == "group" for n in data["nodes"])
    assert len(parsed["edges"]) == 3  # 1 conjuge + 2 genitores->filho

    ged_hidden = render_gedcom(graph, ocultar_vivos=True)
    assert "0 HEAD" in ged_hidden
    assert "1 NAME Privado /Silva/" in ged_hidden
    assert "1980" not in ged_hidden
    assert "0 TRLR" in ged_hidden

    ged_full = render_gedcom(graph, ocultar_vivos=False)
    assert "1 NAME Lucas /Silva/" in ged_full
    assert "2 DATE 2 FEB 1980" in ged_full

    gaps = analyze_gaps(graph)
    assert gaps[0].stem == "ana-costa"
    assert "sem_pais" in gaps[0].lacunas


def test_validator_detects_asymmetry_cycle_broken_link_and_bad_dates(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    fam_dir = vault / "30_AREAS" / "FAMILIA" / "SILVA" / "GENEALOGIA"
    pessoas = fam_dir / "PESSOAS"
    pessoas.mkdir(parents=True)

    _write_person(
        pessoas,
        "carlos-silva",
        "Carlos Silva",
        father="[[PESSOAS/pedro-silva|Pedro Silva]]",
        born="1950-01-01",
        died="1940-01-01",  # erro: nascimento apos obito
        spouse=["[[PESSOAS/inexistente]]"],  # erro: link quebrado
    )
    _write_person(
        pessoas,
        "pedro-silva",
        "Pedro Silva",
        father="[[PESSOAS/carlos-silva|Carlos Silva]]",  # erro: ciclo e assimetria
        children=["[[PESSOAS/carlos-silva|Carlos Silva]]"],
    )

    graph = load_family_graph(fam_dir, vault)
    codes = {i.code for i in validate_family_graph(graph, vault)}
    assert "LINK_PESSOA_QUEBRADO" in codes
    assert "ASSIMETRIA_PAI_FILHO" in codes
    assert "CICLO_ANCESTRAL" in codes
    assert "DATA_NASC_APOS_OBITO" in codes
