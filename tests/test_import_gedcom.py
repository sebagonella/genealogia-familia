"""Testes do parser e reconciliador GEDCOM 5.5.1 (MyHeritage / FamilySearch)."""

from pathlib import Path

from genealogia_familia.graph.loader import load_family_graph
from genealogia_familia.import_gedcom.parser import parse_gedcom_text
from genealogia_familia.import_gedcom.reconciler import reconcile_gedcom
from genealogia_familia.models import write_markdown_note

_SAMPLE_GED = """0 HEAD
1 SOUR FamilySearch
1 GEDC
2 VERS 5.5.1
1 CHAR UTF-8
0 @I1@ INDI
1 NAME Joao /Silva/
1 SEX M
1 BIRT
2 DATE 10 MAY 1882
2 PLAC Sao Paulo, Brasil
1 DEAT
2 DATE 01 AUG 1940
1 _FSFTID LXYZ-123
1 FAMS @F1@
0 @I2@ INDI
1 NAME Maria /Santos/
1 SEX F
1 BIRT
2 DATE ABT 1886
1 FAMS @F1@
0 @I3@ INDI
1 NAME Beatriz /Silva/
1 SEX F
1 BIRT
2 DATE 1912
1 FAMC @F1@
0 @F1@ FAM
1 HUSB @I1@
1 WIFE @I2@
1 CHIL @I3@
0 TRLR
"""


def test_gedcom_parser_extracts_persons_and_families() -> None:
    doc = parse_gedcom_text(_SAMPLE_GED)
    assert len(doc.persons) == 3
    assert len(doc.families) == 1
    assert doc.persons["@I1@"].name == "Joao Silva"
    assert doc.persons["@I1@"].familysearch_id == "LXYZ-123"
    assert doc.families["@F1@"].children == ["@I3@"]


def test_reconciler_dry_run_and_protects_comprovado(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    fam_dir = vault / "30_AREAS" / "FAMILIA" / "SILVA" / "GENEALOGIA"
    pessoas = fam_dir / "PESSOAS"
    pessoas.mkdir(parents=True)

    # Pessoa ja comprovada por certidao primaria com ano 1880 (GEDCOM diz 1882)
    write_markdown_note(
        pessoas / "joao-silva.md",
        {
            "data": "2026-12-11",
            "tipo": "referencia",
            "status": "revisar",
            "area": "familia",
            "familias": ["silva"],
            "cr_id": "silva-joao-silva",
            "cr_type": "person",
            "nome_completo": "Joao Silva",
            "sexo": "M",
            "vivo": False,
            "born": "1880-05-10",
            "born_display": "1880-05-10",
            "born_precision": "exata",
            "born_place": "Rio de Janeiro",
            "died": "1940-08-01",
            "familysearch_id": "LXYZ-123",
            "confianca": "comprovado",
        },
        "# Joao Silva\n",
    )

    ged_path = tmp_path / "export.ged"
    ged_path.write_text(_SAMPLE_GED, encoding="utf-8")

    # 1. Dry-run nao cria arquivos
    rep_dry = reconcile_gedcom(
        gedcom_path=ged_path,
        family_dir=fam_dir,
        familia_slug="silva",
        origem="familysearch",
        vault_root=vault,
        apply=False,
    )
    assert rep_dry.dry_run is True
    assert rep_dry.conflitos == 1
    assert rep_dry.novas == 2
    assert not (pessoas / "maria-santos.md").exists()

    # 2. Apply cria apenas novas e NAO sobrescreve dado comprovado
    rep_app = reconcile_gedcom(
        gedcom_path=ged_path,
        family_dir=fam_dir,
        familia_slug="silva",
        origem="familysearch",
        vault_root=vault,
        apply=True,
    )
    assert rep_app.dry_run is False
    assert (pessoas / "maria-santos.md").is_file()
    assert (pessoas / "beatriz-silva.md").is_file()

    graph = load_family_graph(fam_dir, vault)
    joao = graph.persons_by_stem["joao-silva"]
    assert joao.born == "1880-05-10"
    assert joao.born_place == "Rio de Janeiro"
    beatriz = graph.persons_by_stem["beatriz-silva"]
    assert beatriz.mother_stem == "maria-santos"


def test_reconciler_fuzzy_match_without_external_id(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    fam_dir = vault / "30_AREAS" / "FAMILIA" / "SILVA" / "GENEALOGIA"
    pessoas = fam_dir / "PESSOAS"
    pessoas.mkdir(parents=True)

    # Sem familysearch_id/myheritage_id: match por nome fuzzy + ano compativel
    write_markdown_note(
        pessoas / "joao-sylva.md",
        {
            "data": "2026-12-11",
            "tipo": "referencia",
            "status": "revisar",
            "area": "familia",
            "familias": ["silva"],
            "cr_id": "silva-joao-sylva",
            "cr_type": "person",
            "nome_completo": "Joao Sylva",
            "sexo": "M",
            "vivo": False,
            "born": "1882-05-10",
            "born_display": "1882-05-10",
            "born_precision": "exata",
            "confianca": "provavel",
        },
        "# Joao Sylva\n",
    )
    # Sem ancora de ano e nome com variacao leve -> POSSIVEL_DUPLICATA (nao duplica)
    write_markdown_note(
        pessoas / "maria-oliveira.md",
        {
            "data": "2026-12-11",
            "tipo": "referencia",
            "status": "revisar",
            "area": "familia",
            "familias": ["silva"],
            "cr_id": "silva-maria-oliveira",
            "cr_type": "person",
            "nome_completo": "Maria Oliveira",
            "sexo": "F",
            "vivo": False,
            "confianca": "hipotese",
        },
        "# Maria Oliveira\n",
    )

    ged_text = """0 HEAD
1 SOUR MyHeritage
1 GEDC
2 VERS 5.5.1
1 CHAR UTF-8
0 @I10@ INDI
1 NAME Joao /Silva/
1 SEX M
1 BIRT
2 DATE 10 MAY 1882
0 @I11@ INDI
1 NAME Maria /de Oliveira/
1 SEX F
0 TRLR
"""
    ged_path = tmp_path / "fuzzy.ged"
    ged_path.write_text(ged_text, encoding="utf-8")

    rep = reconcile_gedcom(
        gedcom_path=ged_path,
        family_dir=fam_dir,
        familia_slug="silva",
        origem="myheritage",
        vault_root=vault,
        apply=True,
    )
    assert rep.novas == 0
    assert rep.matches_exatos == 1
    assert rep.possiveis_duplicatas == 1
    by_xref = {a.ged_xref: a for a in rep.actions}
    assert by_xref["@I10@"].kind == "MATCH_EXATO"
    assert by_xref["@I10@"].target_stem == "joao-sylva"
    assert by_xref["@I11@"].kind == "POSSIVEL_DUPLICATA"
    assert by_xref["@I11@"].target_stem == "maria-oliveira"
    assert sorted(p.stem for p in pessoas.glob("*.md")) == ["joao-sylva", "maria-oliveira"]


def test_gedcom_deat_y_vivo_notes_ignore_and_comprovado_additive_symmetry(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    fam_dir = vault / "30_AREAS" / "FAMILIA" / "SILVA" / "GENEALOGIA"
    pessoas = fam_dir / "PESSOAS"
    pessoas.mkdir(parents=True)

    # Pessoa comprovada ja tem pai preenchido no vault (Carlos) mas ainda sem esposa nem mae
    write_markdown_note(
        pessoas / "marcos-silva.md",
        {
            "data": "2026-12-11",
            "tipo": "referencia",
            "status": "vigente",
            "area": "familia",
            "familias": ["silva"],
            "cr_id": "silva-marcos",
            "cr_type": "person",
            "nome_completo": "Marcos Silva",
            "sexo": "M",
            "vivo": False,
            "father": "",
            "mother": "",
            "spouse": [],
            "children": [],
            "born": "1885-01-01",
            "born_display": "1885-01-01",
            "born_precision": "exata",
            "died": "1945-01-01",
            "myheritage_id": "I1",
            "confianca": "comprovado",
        },
        "# Marcos Silva\n",
    )

    ged_text = """0 HEAD
1 SOUR MyHeritage
1 GEDC
2 VERS 5.5.1
1 CHAR UTF-8
0 @I1@ INDI
1 NAME Marcos /Silva/
2 _FORMERNAME Marcos Ferreira Silva
1 SEX M
1 BIRT
2 DATE 1885
1 DEAT Y
1 FAMS @F1@
1 FAMC @F2@
0 @I2@ INDI
1 NAME Lucia /Alves/
1 SEX F
1 DEAT Y
1 FAMS @F1@
0 @I3@ INDI
1 NAME Antonio /Silva/
1 SEX M
1 BIRT
2 DATE 1850
1 OCCU Engenheiro
1 CHR
2 DATE 10 JUN 1850
2 PLAC Paroquia Central
2 NOTE Padrinho Manoel Alves
1 NOTE <p>Resumo:</p><p><p>-Documento ok</p></p>
1 FAMS @F2@
0 @I4@ INDI
1 NAME Gabriel /Silva/
1 SEX M
1 BIRT
2 DATE 1985
1 FAMC @F1@
0 @I5@ INDI
1 NAME Duplicata /Ignorada/
1 SEX M
1 FAMC @F1@
0 @F1@ FAM
1 HUSB @I1@
1 WIFE @I2@
1 CHIL @I4@
1 CHIL @I5@
0 @F2@ FAM
1 HUSB @I3@
1 CHIL @I1@
0 TRLR
"""
    ged_path = tmp_path / "ext.ged"
    ged_path.write_text(ged_text, encoding="utf-8")

    doc = parse_gedcom_text(ged_text)
    assert doc.persons["@I1@"].is_deceased is True
    assert doc.persons["@I1@"].former_names == ["Marcos Ferreira Silva"]
    assert doc.persons["@I3@"].occupation == "Engenheiro"
    assert doc.persons["@I3@"].chr_raw == "10 JUN 1850"
    assert doc.persons["@I3@"].chr_place == "Paroquia Central"

    rep = reconcile_gedcom(
        gedcom_path=ged_path,
        family_dir=fam_dir,
        familia_slug="silva",
        origem="myheritage",
        vault_root=vault,
        apply=True,
        ignore_xrefs={"@I5@"},
    )
    assert rep.total_gedcom == 4
    assert rep.ignorados == 1
    assert not (pessoas / "duplicata-ignorada.md").exists()

    graph = load_family_graph(fam_dir, vault)
    antonio = graph.persons_by_stem["antonio-silva"]
    lucia = graph.persons_by_stem["lucia-alves"]
    gabriel = graph.persons_by_stem["gabriel-silva"]
    marcos = graph.persons_by_stem["marcos-silva"]

    assert antonio.vivo is False  # nascido em 1850 (>= 110 anos)
    assert lucia.vivo is False  # DEAT Y sem data
    assert gabriel.vivo is True  # nascido >= 1930 sem obito
    assert marcos.father_stem == "antonio-silva"
    assert "marcos-silva" in antonio.children_stems
    assert "lucia-alves" in marcos.spouse_stems
    assert "marcos-silva" in lucia.spouse_stems
    assert gabriel.father_stem == "marcos-silva"
    assert "gabriel-silva" in marcos.children_stems

    body_antonio = antonio.path.read_text(encoding="utf-8")
    assert "<p>" not in body_antonio
    assert "Documento ok" in body_antonio
    assert "Engenheiro" in body_antonio
    assert "Paroquia Central" in body_antonio


def test_reconciler_does_not_steal_reserved_myheritage_id_by_fuzzy_name(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    fam_dir = vault / "30_AREAS" / "FAMILIA" / "SILVA" / "GENEALOGIA"
    pessoas = fam_dir / "PESSOAS"
    pessoas.mkdir(parents=True)

    # Pessoa ja vinculada a @I500@ no MyHeritage e com alias coincidente com outro INDI (@I8@)
    write_markdown_note(
        pessoas / "ana-clara-silva.md",
        {
            "data": "2026-12-11",
            "tipo": "referencia",
            "status": "revisar",
            "area": "familia",
            "familias": ["silva"],
            "cr_id": "silva-ana-clara",
            "cr_type": "person",
            "nome_completo": "Ana Clara Silva",
            "aliases": ["Ana Silva"],
            "sexo": "F",
            "vivo": False,
            "myheritage_id": "I500",
            "confianca": "hipotese",
        },
        "# Ana Clara Silva\n",
    )

    ged_text = """0 HEAD
1 SOUR MyHeritage
1 GEDC
2 VERS 5.5.1
1 CHAR UTF-8
0 @I8@ INDI
1 NAME Ana /Silva/
1 SEX F
0 @I500@ INDI
1 NAME Ana Clara /Silva/
1 SEX F
0 TRLR
"""
    ged_path = tmp_path / "homonimos.ged"
    ged_path.write_text(ged_text, encoding="utf-8")

    rep = reconcile_gedcom(
        gedcom_path=ged_path,
        family_dir=fam_dir,
        familia_slug="silva",
        origem="myheritage",
        vault_root=vault,
        apply=True,
    )
    by_xref = {a.ged_xref: a for a in rep.actions}
    assert by_xref["@I8@"].kind == "NOVA_PESSOA"
    assert by_xref["@I8@"].target_stem == "ana-silva"
    assert by_xref["@I500@"].kind == "MATCH_EXATO"
    assert by_xref["@I500@"].target_stem == "ana-clara-silva"


def test_reconciler_preserves_scalar_string_spouse_and_children(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    fam_dir = vault / "30_AREAS" / "FAMILIA" / "SILVA" / "GENEALOGIA"
    pessoas = fam_dir / "PESSOAS"
    pessoas.mkdir(parents=True)

    write_markdown_note(
        pessoas / "carlos-silva.md",
        {
            "data": "2026-12-11",
            "tipo": "referencia",
            "status": "revisar",
            "area": "familia",
            "familias": ["silva"],
            "cr_id": "silva-carlos",
            "cr_type": "person",
            "nome_completo": "Carlos Silva",
            "sexo": "M",
            "vivo": False,
            "spouse": "[[outra-pessoa]]",
            "children": "[[filho-antigo]]",
            "myheritage_id": "I1",
            "confianca": "provavel",
        },
        "# Carlos Silva\n",
    )

    ged_text = """0 HEAD
1 SOUR MyHeritage
1 GEDC
2 VERS 5.5.1
1 CHAR UTF-8
0 @I1@ INDI
1 NAME Carlos /Silva/
1 SEX M
1 FAMS @F1@
0 @I2@ INDI
1 NAME Rosa /Alves/
1 SEX F
1 FAMS @F1@
0 @I3@ INDI
1 NAME Lucas /Silva/
1 SEX M
1 FAMC @F1@
0 @F1@ FAM
1 HUSB @I1@
1 WIFE @I2@
1 CHIL @I3@
0 TRLR
"""
    ged_path = tmp_path / "scalar.ged"
    ged_path.write_text(ged_text, encoding="utf-8")

    rep = reconcile_gedcom(
        gedcom_path=ged_path,
        family_dir=fam_dir,
        familia_slug="silva",
        origem="myheritage",
        vault_root=vault,
        apply=True,
    )
    assert rep.total_gedcom == 3

    graph = load_family_graph(fam_dir, vault)
    carlos_fm = graph.persons_by_stem["carlos-silva"].raw.frontmatter
    assert isinstance(carlos_fm["spouse"], list)
    assert carlos_fm["spouse"][0] == "[[outra-pessoa]]"
    assert len(carlos_fm["spouse"]) == 2
    assert isinstance(carlos_fm["children"], list)
    assert carlos_fm["children"][0] == "[[filho-antigo]]"
    assert len(carlos_fm["children"]) == 2
