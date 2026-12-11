"""Validacao de integridade genealogica, simetria de vinculos e metadados do vault."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from genealogia_familia.graph.loader import FamilyGraph, PersonRecord
from genealogia_familia.models import parse_iso_year

Severity = Literal["error", "warning"]

_RE_RAW_MACRO = re.compile(r"<%|\{\{")

_MATRIZ_STATUS: dict[str, set[str]] = {
    "referencia": {"revisar", "vigente", "concluido", "arquivado"},
    "pesquisa": {"revisar", "concluido", "superado", "arquivado"},
    "moc": {"vigente", "pausado", "arquivado"},
    "tarefa": {"pendente", "execucao", "concluido", "arquivado"},
    "nota": {"revisar", "vigente", "concluido", "arquivado"},
    "decisao": {"proposto", "decidido", "superado", "arquivado"},
    "documentacao": {"revisar", "vigente", "superado", "arquivado"},
}

_VALID_CR_TYPES = {"person", "event", "source", "place"}


@dataclass(frozen=True)
class ValidationIssue:
    """Apontamento de erro ou aviso encontrado na validacao do acervo."""

    severity: Severity
    code: str
    path: str
    message: str

    def to_dict(self) -> dict[str, str]:
        """Converte apontamento para dicionario."""
        return asdict(self)


def _display_path(path: Path, vault_root: Path | None) -> str:
    if vault_root is not None:
        try:
            return path.resolve().relative_to(vault_root.resolve()).as_posix()
        except ValueError:
            pass
    return path.name


def _validate_vault_metadata(
    graph: FamilyGraph,
    vault_root: Path | None,
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    seen_cr_ids: dict[str, str] = {}

    for doc in graph.all_notes:
        rel = _display_path(doc.path, vault_root)
        fm = doc.frontmatter
        if not fm:
            issues.append(
                ValidationIssue("error", "SEM_FRONTMATTER", rel, "Nota sem frontmatter YAML.")
            )
            continue

        raw_fm_text = doc.path.read_text(encoding="utf-8", errors="replace").split("\n---", 2)[0]
        if _RE_RAW_MACRO.search(raw_fm_text):
            issues.append(
                ValidationIssue(
                    "error",
                    "MACRO_CRUA",
                    rel,
                    "Frontmatter contem macro nao resolvida (<% ou {{).",
                )
            )

        area = str(fm.get("area", "")).strip().lower()
        if area != "familia":
            issues.append(
                ValidationIssue(
                    "error",
                    "AREA_INVALIDA",
                    rel,
                    f"Campo 'area' esperado 'familia', encontrado '{area or '(vazio)'}'.",
                )
            )

        tipo = str(fm.get("tipo", "")).strip().lower()
        status = str(fm.get("status", "")).strip().lower()
        permitidos = _MATRIZ_STATUS.get(tipo)
        if permitidos is None:
            issues.append(
                ValidationIssue(
                    "error",
                    "TIPO_INVALIDO",
                    rel,
                    f"Campo 'tipo' '{tipo}' fora da matriz canonica do vault.",
                )
            )
        elif status not in permitidos:
            esperado = sorted(permitidos)
            issues.append(
                ValidationIssue(
                    "error",
                    "STATUS_INVALIDO",
                    rel,
                    f"Status '{status}' invalido para tipo '{tipo}' (esperado: {esperado}).",
                )
            )

        in_archived_dir = "ARQUIVADOS" in doc.path.parts
        is_genealogy_entity = not in_archived_dir and (
            bool(fm.get("cr_type"))
            or (
                status != "arquivado"
                and any(p in doc.path.parts for p in ("PESSOAS", "EVENTOS", "FONTES", "NOTICIAS"))
            )
        )
        if is_genealogy_entity:
            cr_id = str(fm.get("cr_id", "")).strip()
            cr_type = str(fm.get("cr_type", "")).strip().lower()
            if not cr_id:
                issues.append(
                    ValidationIssue("error", "CR_ID_AUSENTE", rel, "Entidade sem 'cr_id'.")
                )
            elif status != "arquivado":
                if cr_id in seen_cr_ids:
                    issues.append(
                        ValidationIssue(
                            "error",
                            "CR_ID_DUPLICADO",
                            rel,
                            f"cr_id '{cr_id}' duplicado com '{seen_cr_ids[cr_id]}'.",
                        )
                    )
                else:
                    seen_cr_ids[cr_id] = rel

            if cr_type not in _VALID_CR_TYPES:
                issues.append(
                    ValidationIssue(
                        "error",
                        "CR_TYPE_INVALIDO",
                        rel,
                        f"cr_type '{cr_type}' invalido (esperado: {sorted(_VALID_CR_TYPES)}).",
                    )
                )

            familias = fm.get("familias")
            if not isinstance(familias, list) or not familias:
                issues.append(
                    ValidationIssue(
                        "error",
                        "FAMILIAS_VAZIO",
                        rel,
                        "Entidade genealogica deve declarar lista nao vazia em 'familias'.",
                    )
                )

    return issues


def _validate_links_and_symmetry(graph: FamilyGraph) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    persons = graph.persons_by_stem

    for p in persons.values():
        if p.father_stem:
            dad = persons.get(p.father_stem)
            if dad is None:
                issues.append(
                    ValidationIssue(
                        "error",
                        "LINK_PESSOA_QUEBRADO",
                        p.rel_path,
                        f"Campo 'father' aponta para pessoa inexistente: '{p.father_stem}'.",
                    )
                )
            elif p.stem not in dad.children_stems:
                issues.append(
                    ValidationIssue(
                        "error",
                        "ASSIMETRIA_PAI_FILHO",
                        p.rel_path,
                        f"'{p.stem}' cita '{dad.stem}' em 'father', sem retorno em 'children'.",
                    )
                )

        if p.mother_stem:
            mom = persons.get(p.mother_stem)
            if mom is None:
                issues.append(
                    ValidationIssue(
                        "error",
                        "LINK_PESSOA_QUEBRADO",
                        p.rel_path,
                        f"Campo 'mother' aponta para pessoa inexistente: '{p.mother_stem}'.",
                    )
                )
            elif p.stem not in mom.children_stems:
                issues.append(
                    ValidationIssue(
                        "error",
                        "ASSIMETRIA_MAE_FILHO",
                        p.rel_path,
                        f"'{p.stem}' cita '{mom.stem}' em 'mother', sem retorno em 'children'.",
                    )
                )

        for child_stem in p.children_stems:
            child = persons.get(child_stem)
            if child is None:
                issues.append(
                    ValidationIssue(
                        "error",
                        "LINK_PESSOA_QUEBRADO",
                        p.rel_path,
                        f"Campo 'children' aponta para pessoa inexistente: '{child_stem}'.",
                    )
                )
            elif child.father_stem != p.stem and child.mother_stem != p.stem:
                issues.append(
                    ValidationIssue(
                        "error",
                        "ASSIMETRIA_FILHO_GENITOR",
                        p.rel_path,
                        (
                            f"'{p.stem}' lista '{child.stem}' em 'children', "
                            "mas filho nao aponta para este genitor."
                        ),
                    )
                )

        for sp_stem in p.spouse_stems:
            sp = persons.get(sp_stem)
            if sp is None:
                issues.append(
                    ValidationIssue(
                        "error",
                        "LINK_PESSOA_QUEBRADO",
                        p.rel_path,
                        f"Campo 'spouse' aponta para pessoa inexistente: '{sp_stem}'.",
                    )
                )
            elif p.stem not in sp.spouse_stems:
                issues.append(
                    ValidationIssue(
                        "error",
                        "ASSIMETRIA_CONJUGE",
                        p.rel_path,
                        f"'{p.stem}' cita '{sp.stem}' em 'spouse', mas falta reciprocidade.",
                    )
                )

        for f_stem in p.fontes_stems:
            if f_stem not in graph.sources_by_stem and f_stem not in graph.all_notes_by_stem:
                issues.append(
                    ValidationIssue(
                        "error",
                        "LINK_FONTE_QUEBRADO",
                        p.rel_path,
                        f"Fonte referenciada nao encontrada: '{f_stem}'.",
                    )
                )

    for ev in graph.events_by_stem.values():
        for ps in ev.pessoas_stems:
            if ps not in persons:
                issues.append(
                    ValidationIssue(
                        "error",
                        "LINK_PESSOA_QUEBRADO",
                        ev.rel_path,
                        f"Evento cita pessoa inexistente: '{ps}'.",
                    )
                )
        for fs in ev.fontes_stems:
            if fs not in graph.sources_by_stem and fs not in graph.all_notes_by_stem:
                issues.append(
                    ValidationIssue(
                        "error",
                        "LINK_FONTE_QUEBRADO",
                        ev.rel_path,
                        f"Evento cita fonte inexistente: '{fs}'.",
                    )
                )

    for src in graph.sources_by_stem.values():
        for ps in src.pessoas_stems:
            if ps not in persons:
                issues.append(
                    ValidationIssue(
                        "error",
                        "LINK_PESSOA_QUEBRADO",
                        src.rel_path,
                        f"Fonte/noticia cita pessoa inexistente: '{ps}'.",
                    )
                )

    return issues


def _validate_cycles(persons: dict[str, PersonRecord]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    state: dict[str, int] = {}  # 0=nao visitado, 1=visitando, 2=concluido

    def dfs(stem: str) -> None:
        state[stem] = 1
        p = persons[stem]
        for parent_stem in (p.father_stem, p.mother_stem):
            if not parent_stem or parent_stem not in persons:
                continue
            st = state.get(parent_stem, 0)
            if st == 1:
                issues.append(
                    ValidationIssue(
                        "error",
                        "CICLO_ANCESTRAL",
                        p.rel_path,
                        f"Ciclo detectado na linhagem envolvendo '{stem}' -> '{parent_stem}'.",
                    )
                )
            elif st == 0:
                dfs(parent_stem)
        state[stem] = 2

    for s in sorted(persons):
        if state.get(s, 0) == 0:
            dfs(s)
    return issues


def _validate_chronology(persons: dict[str, PersonRecord]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for p in persons.values():
        by = parse_iso_year(p.born)
        dy = parse_iso_year(p.died)
        if p.born and p.died and re.match(r"^\d{4}-\d{2}-\d{2}$", p.born) and re.match(
            r"^\d{4}-\d{2}-\d{2}$", p.died
        ):
            if p.born > p.died:
                issues.append(
                    ValidationIssue(
                        "error",
                        "DATA_NASC_APOS_OBITO",
                        p.rel_path,
                        f"Nascimento ({p.born}) posterior ao obito ({p.died}).",
                    )
                )
        elif by is not None and dy is not None and by > dy:
            issues.append(
                ValidationIssue(
                    "error",
                    "DATA_NASC_APOS_OBITO",
                    p.rel_path,
                    f"Ano de nascimento ({by}) posterior ao ano de obito ({dy}).",
                )
            )

        if by is not None:
            for label, parent_stem in (("pai", p.father_stem), ("mae", p.mother_stem)):
                parent = persons.get(parent_stem)
                if parent is None:
                    continue
                p_by = parse_iso_year(parent.born)
                if p_by is not None and (by - p_by) < 12:
                    issues.append(
                        ValidationIssue(
                            "warning",
                            "IDADE_PARENTAL_IMPROVAVEL",
                            p.rel_path,
                            f"Nascimento ({by}) proximo/anterior ao do(a) {label} ({p_by}).",
                        )
                    )
                p_dy = parse_iso_year(parent.died)
                if p_dy is not None and by > (p_dy + 1):
                    issues.append(
                        ValidationIssue(
                            "warning",
                            "FILHO_APOS_OBITO_GENITOR",
                            p.rel_path,
                            f"Nascimento ({by}) posterior ao obito do(a) {label} ({p_dy}).",
                        )
                    )
    return issues


def validate_family_graph(
    graph: FamilyGraph,
    vault_root: Path | None = None,
) -> list[ValidationIssue]:
    """Executa todas as validacoes de metadados, links, simetria, ciclos e cronologia."""
    issues: list[ValidationIssue] = []
    issues.extend(_validate_vault_metadata(graph, vault_root))
    issues.extend(_validate_links_and_symmetry(graph))
    issues.extend(_validate_cycles(graph.persons_by_stem))
    issues.extend(_validate_chronology(graph.persons_by_stem))
    return issues
