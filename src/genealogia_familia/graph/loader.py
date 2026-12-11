"""Leitura e indexacao do grafo genealogico a partir das notas Markdown do vault."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from genealogia_familia.models import (
    NoteDoc,
    extract_wikilink_list,
    extract_wikilink_stem,
    parse_markdown_note,
)


def _as_str(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip()


def _as_str_list(val: Any) -> list[str]:
    if isinstance(val, list):
        return [str(v).strip() for v in val if str(v).strip()]
    if isinstance(val, str) and val.strip():
        return [val.strip()]
    return []


@dataclass
class PersonRecord:
    """Representacao estruturada de uma nota de pessoa em PESSOAS/."""

    stem: str
    rel_path: str
    path: Path
    cr_id: str
    nome_completo: str
    nome_nascimento: str
    sexo: str
    vivo: bool
    ramo: str
    aliases: list[str]
    familias: list[str]
    father_stem: str
    mother_stem: str
    spouse_stems: list[str]
    children_stems: list[str]
    born: str
    born_display: str
    born_precision: str
    born_place: str
    died: str
    died_display: str
    died_precision: str
    died_place: str
    familysearch_id: str
    myheritage_id: str
    gedcom_xref: str
    confianca: str
    status: str
    fontes_stems: list[str]
    raw: NoteDoc


@dataclass
class EventRecord:
    """Representacao estruturada de uma nota de evento em EVENTOS/."""

    stem: str
    rel_path: str
    path: Path
    cr_id: str
    tipo_evento: str
    data_ordenacao: str
    data_exibicao: str
    precisao: str
    local: str
    pessoas_stems: list[str]
    fontes_stems: list[str]
    confianca: str
    familias: list[str]
    raw: NoteDoc
    status: str = "vigente"


@dataclass
class SourceRecord:
    """Representacao estruturada de uma fonte ou noticia em FONTES/ ou NOTICIAS/."""

    stem: str
    rel_path: str
    path: Path
    cr_id: str
    subtipo: str
    data_ordenacao: str
    data_exibicao: str
    pessoas_stems: list[str]
    incluir_timeline: bool
    armazenamento: str
    sha256: str
    resultado_busca: str
    familias: list[str]
    raw: NoteDoc
    status: str = "vigente"


@dataclass
class FamilyGraph:
    """Grafo genealogico carregado de uma ou mais pastas de familia."""

    persons_by_stem: dict[str, PersonRecord] = field(default_factory=dict)
    persons_by_cr_id: dict[str, PersonRecord] = field(default_factory=dict)
    events_by_stem: dict[str, EventRecord] = field(default_factory=dict)
    sources_by_stem: dict[str, SourceRecord] = field(default_factory=dict)
    all_notes: list[NoteDoc] = field(default_factory=list)
    all_notes_by_stem: dict[str, NoteDoc] = field(default_factory=dict)


def _rel_to_vault(path: Path, vault_root: Path | None, fallback_root: Path) -> str:
    if vault_root is not None:
        try:
            return path.resolve().relative_to(vault_root.resolve()).as_posix()
        except ValueError:
            pass
    try:
        return path.resolve().relative_to(fallback_root.resolve()).as_posix()
    except ValueError:
        return path.name


def load_family_graph(
    family_dir: Path,
    vault_root: Path | None = None,
    include_archived: bool = False,
) -> FamilyGraph:
    """Carrega todas as notas de PESSOAS/, EVENTOS/, FONTES/ e NOTICIAS/."""
    return load_multi_family_graph(
        [family_dir],
        vault_root=vault_root,
        include_archived=include_archived,
    )


def load_multi_family_graph(
    family_dirs: list[Path],
    vault_root: Path | None = None,
    include_archived: bool = False,
) -> FamilyGraph:
    """Carrega e unifica o grafo de multiplas pastas GENEALOGIA para links entre ramos."""
    graph = FamilyGraph()
    for family_dir in family_dirs:
        if not family_dir.is_dir():
            continue

        for md in sorted(family_dir.rglob("*.md")):
            if ".trash" in md.parts:
                continue
            doc = parse_markdown_note(md)
            graph.all_notes.append(doc)
            graph.all_notes_by_stem[md.stem] = doc

            fm = doc.frontmatter
            cr_type = _as_str(fm.get("cr_type")).lower()
            cr_type_arch = _as_str(fm.get("cr_type_arquivado")).lower()
            status = _as_str(fm.get("status")).lower() or "revisar"
            in_archived_dir = "ARQUIVADOS" in md.parts
            if (status == "arquivado" or in_archived_dir) and not include_archived:
                continue

            effective_type = cr_type or (cr_type_arch if include_archived else "")
            rel_path = _rel_to_vault(md, vault_root, family_dir)

            if effective_type == "person" or (not in_archived_dir and "PESSOAS" in md.parts):
                person = PersonRecord(
                    stem=md.stem,
                    rel_path=rel_path,
                    path=md,
                    cr_id=_as_str(fm.get("cr_id")),
                    nome_completo=_as_str(fm.get("nome_completo")) or md.stem,
                    nome_nascimento=_as_str(fm.get("nome_nascimento")),
                    sexo=_as_str(fm.get("sexo")).upper(),
                    vivo=bool(fm.get("vivo", False)),
                    ramo=_as_str(fm.get("ramo")),
                    aliases=_as_str_list(fm.get("aliases")),
                    familias=_as_str_list(fm.get("familias")),
                    father_stem=extract_wikilink_stem(fm.get("father")),
                    mother_stem=extract_wikilink_stem(fm.get("mother")),
                    spouse_stems=extract_wikilink_list(fm.get("spouse")),
                    children_stems=extract_wikilink_list(fm.get("children")),
                    born=_as_str(fm.get("born")),
                    born_display=_as_str(fm.get("born_display")),
                    born_precision=_as_str(fm.get("born_precision")) or "desconhecida",
                    born_place=_as_str(fm.get("born_place")),
                    died=_as_str(fm.get("died")),
                    died_display=_as_str(fm.get("died_display")),
                    died_precision=_as_str(fm.get("died_precision")) or "desconhecida",
                    died_place=_as_str(fm.get("died_place")),
                    familysearch_id=_as_str(fm.get("familysearch_id")),
                    myheritage_id=_as_str(fm.get("myheritage_id")),
                    gedcom_xref=_as_str(fm.get("gedcom_xref")),
                    confianca=_as_str(fm.get("confianca")) or "hipotese",
                    status=status,
                    fontes_stems=extract_wikilink_list(fm.get("fontes")),
                    raw=doc,
                )
                graph.persons_by_stem[person.stem] = person
                if person.cr_id:
                    graph.persons_by_cr_id[person.cr_id] = person

            elif effective_type == "event" or (not in_archived_dir and "EVENTOS" in md.parts):
                event = EventRecord(
                    stem=md.stem,
                    rel_path=rel_path,
                    path=md,
                    cr_id=_as_str(fm.get("cr_id")),
                    tipo_evento=_as_str(fm.get("tipo_evento")),
                    data_ordenacao=_as_str(fm.get("data_ordenacao")),
                    data_exibicao=_as_str(fm.get("data_exibicao")),
                    precisao=_as_str(fm.get("precisao")) or "desconhecida",
                    local=_as_str(fm.get("local")),
                    pessoas_stems=extract_wikilink_list(fm.get("pessoas")),
                    fontes_stems=extract_wikilink_list(fm.get("fontes")),
                    confianca=_as_str(fm.get("confianca")) or "provavel",
                    familias=_as_str_list(fm.get("familias")),
                    raw=doc,
                    status=status,
                )
                graph.events_by_stem[event.stem] = event

            elif effective_type == "source" or (
                not in_archived_dir and ("FONTES" in md.parts or "NOTICIAS" in md.parts)
            ):
                source = SourceRecord(
                    stem=md.stem,
                    rel_path=rel_path,
                    path=md,
                    cr_id=_as_str(fm.get("cr_id")),
                    subtipo=_as_str(fm.get("subtipo")),
                    data_ordenacao=_as_str(fm.get("data_ordenacao")),
                    data_exibicao=_as_str(fm.get("data_exibicao")),
                    pessoas_stems=extract_wikilink_list(fm.get("pessoas")),
                    incluir_timeline=bool(fm.get("incluir_timeline", False)),
                    armazenamento=_as_str(fm.get("armazenamento")),
                    sha256=_as_str(fm.get("sha256")),
                    resultado_busca=_as_str(fm.get("resultado_busca")),
                    familias=_as_str_list(fm.get("familias")),
                    raw=doc,
                    status=status,
                )
                graph.sources_by_stem[source.stem] = source

    return graph
