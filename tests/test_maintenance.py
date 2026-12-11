"""Testes de manutencao do grafo: arquivados, mesclagem, remocao e refresh (sintetico)."""

import json
from pathlib import Path

from typer.testing import CliRunner

from genealogia_familia.cli import app
from genealogia_familia.graph.loader import load_family_graph
from genealogia_familia.graph.maintenance import (
    merge_persons,
    refresh_family,
    remove_event,
    remove_person,
)
from genealogia_familia.graph.validator import validate_family_graph
from genealogia_familia.models import parse_markdown_note, write_markdown_note

runner = CliRunner()


def _mk_person(
    pessoas_dir: Path,
    slug: str,
    nome: str,
    *,
    sexo: str = "M",
    vivo: bool = False,
    status: str = "revisar",
    confianca: str = "hipotese",
    father: str = "",
    mother: str = "",
    spouse: list[str] | None = None,
    children: list[str] | None = None,
    born: str = "",
    died: str = "",
    fontes: list[str] | None = None,
    aliases: list[str] | None = None,
    familysearch_id: str = "",
    myheritage_id: str = "",
    body_extra: str = "",
) -> Path:
    path = pessoas_dir / f"{slug}.md"
    write_markdown_note(
        path,
        {
            "data": "2026-12-11",
            "data_atualizacao": "2026-12-11 01:00",
            "tipo": "referencia",
            "status": status,
            "area": "familia",
            "familias": ["silva"],
            "cr_id": f"silva-{slug}",
            "cr_type": "person",
            "nome_completo": nome,
            "nome_nascimento": nome,
            "sexo": sexo,
            "vivo": vivo,
            "aliases": aliases or [nome],
            "father": father,
            "mother": mother,
            "spouse": spouse or [],
            "children": children or [],
            "born": born,
            "born_display": born,
            "born_precision": "exata" if born else "desconhecida",
            "born_place": "Brasil" if born else "",
            "died": died,
            "died_display": died,
            "died_precision": "exata" if died else "desconhecida",
            "died_place": "",
            "familysearch_id": familysearch_id,
            "myheritage_id": myheritage_id,
            "confianca": confianca,
            "fontes": fontes or [],
        },
        f"# {nome}\n{body_extra}\n",
    )
    return path


def _mk_event(
    eventos_dir: Path,
    stem: str,
    pessoas: list[str],
    *,
    status: str = "vigente",
) -> Path:
    path = eventos_dir / f"{stem}.md"
    write_markdown_note(
        path,
        {
            "data": "2026-12-11",
            "tipo": "referencia",
            "status": status,
            "area": "familia",
            "familias": ["silva"],
            "cr_id": f"evt-{stem}",
            "cr_type": "event",
            "tipo_evento": "casamento",
            "data_ordenacao": "1910-05-01",
            "data_exibicao": "1910-05-01",
            "precisao": "exata",
            "local": "Brasil",
            "pessoas": pessoas,
            "fontes": [],
        },
        f"# Evento {stem}\n",
    )
    return path


def _mk_source(
    folder: Path,
    stem: str,
    pessoas: list[str],
    *,
    status: str = "vigente",
    incluir_timeline: bool = False,
    body_extra: str = "",
) -> Path:
    path = folder / f"{stem}.md"
    write_markdown_note(
        path,
        {
            "data": "2026-12-11",
            "tipo": "referencia",
            "status": status,
            "area": "familia",
            "familias": ["silva"],
            "cr_id": f"src-{stem}",
            "cr_type": "source",
            "subtipo": "noticia" if folder.name == "NOTICIAS" else "registro_civil",
            "data_ordenacao": "1925-03-01",
            "data_exibicao": "1925-03-01",
            "incluir_timeline": incluir_timeline,
            "pessoas": pessoas,
        },
        f"# Fonte {stem}\n{body_extra}\n",
    )
    return path


def _link(stem: str, nome: str = "") -> str:
    base = f"30_AREAS/FAMILIA/SILVA/GENEALOGIA/PESSOAS/{stem}"
    return f"[[{base}|{nome}]]" if nome else f"[[{base}]]"


def test_loader_ignores_archived_by_default_and_validates_metadata(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    fam_dir = vault / "30_AREAS" / "FAMILIA" / "SILVA" / "GENEALOGIA"
    pessoas = fam_dir / "PESSOAS"
    eventos = fam_dir / "EVENTOS"
    arch_p = fam_dir / "ARQUIVADOS" / "PESSOAS"
    pessoas.mkdir(parents=True)
    eventos.mkdir(parents=True)
    arch_p.mkdir(parents=True)

    _mk_person(pessoas, "joao-silva", "Joao Silva", confianca="comprovado")
    _mk_person(pessoas, "fantasma-arquivado", "Fantasma Arquivado", status="arquivado")
    _mk_event(
        eventos,
        "1904-evento-superado",
        [_link("joao-silva", "Joao Silva")],
        status="arquivado",
    )

    # Nota movida para ARQUIVADOS/ com cr_type_arquivado nao pode gerar erro de CR_TYPE_INVALIDO
    write_markdown_note(
        arch_p / "antigo-duplicado.md",
        {
            "data": "2026-12-11",
            "tipo": "referencia",
            "status": "arquivado",
            "area": "familia",
            "familias": ["silva"],
            "cr_id": "silva-antigo-duplicado",
            "cr_type_arquivado": "person",
            "nome_completo": "Antigo Duplicado",
        },
        "# Arquivado\n",
    )

    graph = load_family_graph(fam_dir, vault)
    assert list(graph.persons_by_stem.keys()) == ["joao-silva"]
    assert list(graph.events_by_stem.keys()) == []
    assert len(graph.all_notes) == 4  # continua checando metadados de todas

    issues = validate_family_graph(graph, vault)
    assert [i for i in issues if i.severity == "error"] == []

    graph_all = load_family_graph(fam_dir, vault, include_archived=True)
    assert "fantasma-arquivado" in graph_all.persons_by_stem
    assert "antigo-duplicado" in graph_all.persons_by_stem
    assert "1904-evento-superado" in graph_all.events_by_stem


def test_merge_persons_dry_run_archive_and_delete(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    fam_dir = vault / "30_AREAS" / "FAMILIA" / "SILVA" / "GENEALOGIA"
    pessoas = fam_dir / "PESSOAS"
    eventos = fam_dir / "EVENTOS"
    fontes = fam_dir / "FONTES"
    noticias = fam_dir / "NOTICIAS"
    for d in (pessoas, eventos, fontes, noticias):
        d.mkdir(parents=True)

    _mk_person(
        pessoas, "pai-silva", "Antonio Silva", sexo="M", children=[_link("joao-dup", "Joao Dup")]
    )
    _mk_person(
        pessoas, "esposa-alves", "Maria Alves", sexo="F", spouse=[_link("joao-dup", "Joao Dup")]
    )
    _mk_person(
        pessoas,
        "filho-silva",
        "Lucas Silva",
        sexo="M",
        father=_link("joao-dup", "Joao Dup"),
    )
    _mk_person(
        pessoas,
        "joao-silva",
        "Joao Silva",
        sexo="M",
        born="1880-05-10",
        confianca="comprovado",
        fontes=["[[30_AREAS/FAMILIA/SILVA/GENEALOGIA/FONTES/1900-certidao]]"],
    )
    _mk_person(
        pessoas,
        "joao-dup",
        "Joao da Silva",
        sexo="M",
        born="1882-01-01",
        died="1940-08-01",
        father=_link("pai-silva", "Antonio Silva"),
        spouse=[_link("esposa-alves", "Maria Alves")],
        children=[_link("filho-silva", "Lucas Silva")],
        confianca="hipotese",
        myheritage_id="I99",
        fontes=["[[30_AREAS/FAMILIA/SILVA/GENEALOGIA/FONTES/1920-recorte]]"],
    )
    _mk_event(
        eventos,
        "1910-casamento",
        [_link("joao-dup", "Joao Dup"), _link("esposa-alves", "Maria Alves")],
    )
    _mk_source(
        fontes,
        "1900-certidao",
        [_link("joao-silva", "Joao Silva"), _link("joao-dup", "Joao Dup")],
    )
    _mk_source(
        noticias,
        "1920-recorte",
        [_link("joao-dup", "Joao Dup")],
        incluir_timeline=True,
        body_extra=(
            "Citacao a [[30_AREAS/FAMILIA/SILVA/GENEALOGIA/PESSOAS/joao-dup|Joao da Silva]]."
        ),
    )

    # 1. Dry-run nao grava nada
    rep_dry = merge_persons(
        [fam_dir], fam_dir, vault, "silva", "joao-dup", "joao-silva", mode="archive", apply=False
    )
    assert rep_dry.dry_run is True
    assert (pessoas / "joao-dup.md").is_file()
    assert not (fam_dir / "ARQUIVADOS" / "PESSOAS" / "joao-dup.md").exists()
    assert any("born" in c for c in rep_dry.conflicts)

    # 2. Apply no modo archive
    rep_app = merge_persons(
        [fam_dir], fam_dir, vault, "silva", "joao-dup", "joao-silva", mode="archive", apply=True
    )
    assert rep_app.dry_run is False
    assert not (pessoas / "joao-dup.md").exists()
    arch_doc = parse_markdown_note(fam_dir / "ARQUIVADOS" / "PESSOAS" / "joao-dup.md")
    assert arch_doc.frontmatter["status"] == "arquivado"
    assert arch_doc.frontmatter["cr_type_arquivado"] == "person"
    assert "cr_type" not in arch_doc.frontmatter

    # Dados comprovados preservados e lacunas preenchidas
    tgt_doc = parse_markdown_note(pessoas / "joao-silva.md")
    assert tgt_doc.frontmatter["born"] == "1880-05-10"
    assert tgt_doc.frontmatter["died"] == "1940-08-01"
    assert tgt_doc.frontmatter["myheritage_id"] == "I99"
    assert "Joao da Silva" in tgt_doc.frontmatter["aliases"]
    assert len(tgt_doc.frontmatter["fontes"]) == 2

    # Validacao completa passa com 0 erros de simetria/link
    graph_after = load_family_graph(fam_dir, vault)
    issues = validate_family_graph(graph_after, vault)
    assert [i for i in issues if i.severity == "error"] == []
    assert "joao-silva" in graph_after.events_by_stem["1910-casamento"].pessoas_stems
    assert graph_after.sources_by_stem["1900-certidao"].pessoas_stems == ["joao-silva"]
    noticia_txt = (noticias / "1920-recorte.md").read_text(encoding="utf-8")
    assert "joao-dup" not in noticia_txt
    assert "joao-silva|Joao Silva" in noticia_txt

    # 3. Modo delete remove arquivo definitivamente
    _mk_person(pessoas, "joao-dup-2", "Joao Dup Dois", sexo="M", myheritage_id="I100")
    rep_del = merge_persons(
        [fam_dir], fam_dir, vault, "silva", "joao-dup-2", "joao-silva", mode="delete", apply=True
    )
    assert len(rep_del.deleted_files) == 1
    assert not (pessoas / "joao-dup-2.md").exists()
    assert not (fam_dir / "ARQUIVADOS" / "PESSOAS" / "joao-dup-2.md").exists()


def test_remove_person_and_cascade_events(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    fam_dir = vault / "30_AREAS" / "FAMILIA" / "SILVA" / "GENEALOGIA"
    pessoas = fam_dir / "PESSOAS"
    eventos = fam_dir / "EVENTOS"
    fontes = fam_dir / "FONTES"
    for d in (pessoas, eventos, fontes):
        d.mkdir(parents=True)

    _mk_person(
        pessoas,
        "joao-silva",
        "Joao Silva",
        spouse=[_link("pessoa-errada", "Pessoa Errada")],
        children=[_link("lucas-silva", "Lucas Silva")],
    )
    _mk_person(
        pessoas,
        "pessoa-errada",
        "Pessoa Errada",
        sexo="F",
        spouse=[_link("joao-silva", "Joao Silva")],
        children=[_link("lucas-silva", "Lucas Silva")],
    )
    _mk_person(
        pessoas,
        "lucas-silva",
        "Lucas Silva",
        father=_link("joao-silva", "Joao Silva"),
        mother=_link("pessoa-errada", "Pessoa Errada"),
    )
    _mk_event(eventos, "1905-evento-exclusivo", [_link("pessoa-errada", "Pessoa Errada")])
    _mk_event(
        eventos,
        "1910-evento-compartilhado",
        [_link("pessoa-errada", "Pessoa Errada"), _link("joao-silva", "Joao Silva")],
    )
    _mk_source(
        fontes,
        "1910-fonte",
        [_link("pessoa-errada", "Pessoa Errada"), _link("joao-silva", "Joao Silva")],
    )

    # Sem --cascade-events gera aviso de evento orfao (em dry-run nao altera nada)
    rep_dry = remove_person(
        [fam_dir],
        fam_dir,
        vault,
        "silva",
        "pessoa-errada",
        cascade_events=False,
        mode="archive",
        apply=False,
    )
    assert len(rep_dry.warnings) == 1
    assert "1905-evento-exclusivo" in rep_dry.warnings[0]
    assert (pessoas / "pessoa-errada.md").is_file()

    # Com --cascade-events arquiva pessoa e evento exclusivo, mantendo compartilhado
    rep_app = remove_person(
        [fam_dir],
        fam_dir,
        vault,
        "silva",
        "pessoa-errada",
        cascade_events=True,
        mode="archive",
        apply=True,
    )
    assert len(rep_app.archived_files) == 2
    assert (fam_dir / "ARQUIVADOS" / "PESSOAS" / "pessoa-errada.md").is_file()
    assert (fam_dir / "ARQUIVADOS" / "EVENTOS" / "1905-evento-exclusivo.md").is_file()
    assert not (pessoas / "pessoa-errada.md").exists()
    assert not (eventos / "1905-evento-exclusivo.md").exists()

    graph = load_family_graph(fam_dir, vault)
    assert "pessoa-errada" not in graph.persons_by_stem
    assert graph.persons_by_stem["lucas-silva"].mother_stem == ""
    assert graph.persons_by_stem["joao-silva"].spouse_stems == []
    assert graph.events_by_stem["1910-evento-compartilhado"].pessoas_stems == ["joao-silva"]
    assert graph.sources_by_stem["1910-fonte"].pessoas_stems == ["joao-silva"]
    assert [i for i in validate_family_graph(graph, vault) if i.severity == "error"] == []


def test_remove_event_partial_total_and_noticia(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    fam_dir = vault / "30_AREAS" / "FAMILIA" / "SILVA" / "GENEALOGIA"
    pessoas = fam_dir / "PESSOAS"
    eventos = fam_dir / "EVENTOS"
    noticias = fam_dir / "NOTICIAS"
    for d in (pessoas, eventos, noticias):
        d.mkdir(parents=True)

    _mk_person(pessoas, "joao-silva", "Joao Silva")
    _mk_person(pessoas, "ana-costa", "Ana Costa", sexo="F")
    _mk_event(
        eventos,
        "1912-viagem",
        [_link("joao-silva", "Joao Silva"), _link("ana-costa", "Ana Costa")],
    )
    _mk_source(noticias, "1930-nota", [_link("joao-silva", "Joao Silva")], incluir_timeline=True)

    # 1. Desvincular apenas joao-silva de 1912-viagem -> ana-costa permanece
    rep1 = remove_event(
        [fam_dir],
        fam_dir,
        vault,
        "silva",
        "1912-viagem",
        person_stem="joao-silva",
        mode="archive",
        apply=True,
    )
    assert len(rep1.updated_files) == 1
    assert (eventos / "1912-viagem.md").is_file()
    graph1 = load_family_graph(fam_dir, vault)
    assert graph1.events_by_stem["1912-viagem"].pessoas_stems == ["ana-costa"]

    # 2. Desvincular ana-costa -> evento fica vazio e eh arquivado
    rep2 = remove_event(
        [fam_dir],
        fam_dir,
        vault,
        "silva",
        "1912-viagem",
        person_stem="ana-costa",
        mode="archive",
        apply=True,
    )
    assert len(rep2.archived_files) == 1
    assert not (eventos / "1912-viagem.md").exists()
    assert (fam_dir / "ARQUIVADOS" / "EVENTOS" / "1912-viagem.md").is_file()

    # 3. Remover noticia da timeline sem apagar a fonte
    rep3 = remove_event(
        [fam_dir], fam_dir, vault, "silva", "1930-nota", mode="delete", apply=True
    )
    assert len(rep3.warnings) == 1
    assert (noticias / "1930-nota.md").is_file()
    assert parse_markdown_note(noticias / "1930-nota.md").frontmatter["incluir_timeline"] is False


def test_cli_maintenance_and_refresh_e2e(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    res_init = runner.invoke(
        app, ["init-familia", "silva", "--nome", "Familia Silva", "--vault", str(vault)]
    )
    assert res_init.exit_code == 0, res_init.stdout

    fam_dir = vault / "30_AREAS" / "FAMILIA" / "SILVA" / "GENEALOGIA"
    pessoas = fam_dir / "PESSOAS"
    eventos = fam_dir / "EVENTOS"
    pesq = fam_dir / "PESQUISAS"
    pessoas.mkdir(parents=True)
    eventos.mkdir(parents=True)
    pesq.mkdir(parents=True)

    _mk_person(pessoas, "joao-silva", "Joao Silva", confianca="comprovado")
    _mk_person(pessoas, "joao-silva-dup", "Joao da Silva", born="1880-01-01")
    _mk_event(eventos, "1900-ato", [_link("joao-silva-dup", "Joao da Silva")])
    write_markdown_note(
        pesq / "2026-12-11-busca.md",
        {
            "data": "2026-12-11",
            "tipo": "pesquisa",
            "status": "concluido",
            "area": "familia",
            "familias": ["silva"],
        },
        "# Busca\n",
    )

    res_merge = runner.invoke(
        app,
        [
            "person",
            "merge",
            "joao-silva-dup",
            "joao-silva",
            "-f",
            "silva",
            "--vault",
            str(vault),
            "--apply",
            "--json",
        ],
    )
    assert res_merge.exit_code == 0, res_merge.stdout
    assert len(json.loads(res_merge.stdout)["archived_files"]) == 1

    res_evt = runner.invoke(
        app,
        ["event", "remove", "1900-ato", "-f", "silva", "--vault", str(vault), "--apply", "--json"],
    )
    assert res_evt.exit_code == 0, res_evt.stdout
    assert len(json.loads(res_evt.stdout)["archived_files"]) == 1

    res_ref = runner.invoke(
        app, ["refresh", "--familia", "silva", "--vault", str(vault), "--json"]
    )
    assert res_ref.exit_code == 0, res_ref.stdout
    ref_payload = json.loads(res_ref.stdout)
    assert ref_payload["pessoas"] == 1
    assert ref_payload["eventos"] == 0
    assert ref_payload["pesquisas"] == 1
    assert ref_payload["errors"] == 0
    assert ref_payload["moc_updated"] is True
    assert (fam_dir / "ARVORE" / "arvore-silva.canvas").is_file()
    moc_fm = parse_markdown_note(fam_dir / "MOC-genealogia-silva.md").frontmatter
    assert "1 pessoas, 0 eventos" in moc_fm["estado"]

    # Confirmar person remove via CLI tambem funciona
    _mk_person(pessoas, "extra-silva", "Extra Silva")
    res_rem = runner.invoke(
        app,
        [
            "person",
            "remove",
            "extra-silva",
            "-f",
            "silva",
            "--vault",
            str(vault),
            "--delete",
            "--apply",
            "--json",
        ],
    )
    assert res_rem.exit_code == 0, res_rem.stdout
    assert len(json.loads(res_rem.stdout)["deleted_files"]) == 1
    res_ref2 = refresh_family(fam_dir, vault, "silva")
    assert res_ref2.pessoas == 1
