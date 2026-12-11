"""Operacoes de manutencao do grafo genealogico (mesclar, remover e atualizar)."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from genealogia_familia.graph.canvas_export import export_canvas
from genealogia_familia.graph.loader import (
    EventRecord,
    PersonRecord,
    SourceRecord,
    load_family_graph,
    load_multi_family_graph,
)
from genealogia_familia.graph.validator import validate_family_graph
from genealogia_familia.models import (
    extract_wikilink_stem,
    parse_markdown_note,
    write_markdown_note,
)

RemovalMode = Literal["archive", "delete"]

_CONFIANCA_RANK: dict[str, int] = {
    "descartado": 0,
    "hipotese": 1,
    "provavel": 2,
    "comprovado": 3,
}

_RE_WIKILINK_ANY = re.compile(r"\[\[([^\]|]+?)(?:\|[^\]]*)?\]\]")
_NON_PERSON_DIRS = ("EVENTOS/", "FONTES/", "NOTICIAS/", "PESQUISAS/", "ANEXOS/", "ARVORE/")


@dataclass
class MaintenanceReport:
    """Relatorio de operacao de mesclagem ou remocao no vault."""

    operation: str
    familia: str
    dry_run: bool
    mode: str
    updated_files: list[str] = field(default_factory=list)
    archived_files: list[str] = field(default_factory=list)
    deleted_files: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Converte relatorio para dicionario serializavel."""
        return asdict(self)


@dataclass
class RefreshReport:
    """Relatorio de revalidacao, regeneracao de Canvas e atualizacao do MOC."""

    familia: str
    pessoas: int
    eventos: int
    fontes: int
    pesquisas: int
    errors: int
    warnings: int
    canvas_path: str
    canvas_nodes: int
    canvas_edges: int
    moc_updated: bool
    issues: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Converte relatorio para dicionario serializavel."""
        return asdict(self)


def _display_path(path: Path, vault_root: Path | None) -> str:
    if vault_root is not None:
        try:
            return path.resolve().relative_to(vault_root.resolve()).as_posix()
        except ValueError:
            pass
    return path.as_posix()


def _infer_family_dir(doc_path: Path, fallback_dir: Path) -> Path:
    for parent in doc_path.parents:
        if parent.name == "GENEALOGIA":
            return parent
    return fallback_dir


def _as_link_list(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        s = raw.strip()
        return [s] if s else []
    if isinstance(raw, list):
        return [str(item) for item in raw if str(item).strip()]
    return []


def _dedup_links(links: list[str], exclude_stems: set[str] | None = None) -> list[str]:
    excluded = exclude_stems or set()
    seen: set[str] = set()
    out: list[str] = []
    for item in links:
        stem = extract_wikilink_stem(item)
        if not stem or stem in excluded or stem in seen:
            continue
        seen.add(stem)
        out.append(item)
    return out


def _replace_stem_in_links(
    raw: Any,
    old_stem: str,
    new_link: str | None,
    *,
    exclude_stems: set[str] | None = None,
) -> tuple[list[str], bool]:
    """Substitui ou remove old_stem de uma lista de wikilinks, deduplicando."""
    items = _as_link_list(raw)
    replaced: list[str] = []
    changed = False
    for item in items:
        if extract_wikilink_stem(item) == old_stem:
            changed = True
            if new_link is not None:
                replaced.append(new_link)
        else:
            replaced.append(item)
    deduped = _dedup_links(replaced, exclude_stems=exclude_stems)
    if deduped != items:
        changed = True
    return deduped, changed


def _canonical_person_link(person: PersonRecord) -> str:
    rel_no_ext = person.rel_path[:-3] if person.rel_path.endswith(".md") else person.rel_path
    return f"[[{rel_no_ext}|{person.nome_completo}]]"


def _rewrite_body_wikilinks(body: str, old_stem: str, new_link: str) -> str:
    def _sub(match: re.Match[str]) -> str:
        inner = match.group(1).strip()
        if any(folder in inner for folder in _NON_PERSON_DIRS):
            return match.group(0)
        if extract_wikilink_stem(match.group(0)) == old_stem:
            return new_link
        return match.group(0)

    return _RE_WIKILINK_ANY.sub(_sub, body)


def _unique_archive_path(family_dir: Path, subdir: str, filename: str) -> Path:
    arch_dir = family_dir / "ARQUIVADOS" / subdir
    candidate = arch_dir / filename
    if not candidate.exists():
        return candidate
    stem = Path(filename).stem
    suffix = Path(filename).suffix or ".md"
    idx = 2
    while (arch_dir / f"{stem}-{idx}{suffix}").exists():
        idx += 1
    return arch_dir / f"{stem}-{idx}{suffix}"


def _archive_note_to_dir(
    doc_path: Path,
    family_dir: Path,
    subdir: str,
    fm: dict[str, Any],
    body: str,
    *,
    apply: bool,
) -> Path:
    dst = _unique_archive_path(family_dir, subdir, doc_path.name)
    if apply:
        write_markdown_note(dst, fm, body)
        if doc_path.resolve() != dst.resolve() and doc_path.exists():
            doc_path.unlink()
    return dst


def _merge_date_triple(
    tgt_fm: dict[str, Any],
    src_fm: dict[str, Any],
    field_base: str,
    conflicts: list[str],
) -> None:
    disp_k = f"{field_base}_display"
    prec_k = f"{field_base}_precision"
    place_k = f"{field_base}_place"

    tgt_val = str(tgt_fm.get(field_base) or "").strip()
    src_val = str(src_fm.get(field_base) or "").strip()
    tgt_prec = str(tgt_fm.get(prec_k) or "desconhecida").strip()
    src_prec = str(src_fm.get(prec_k) or "desconhecida").strip()

    if not tgt_val and src_val:
        tgt_fm[field_base] = src_val
        if str(src_fm.get(disp_k) or "").strip():
            tgt_fm[disp_k] = src_fm[disp_k]
        if src_prec != "desconhecida":
            tgt_fm[prec_k] = src_prec
    elif tgt_val and src_val and tgt_val != src_val:
        conflicts.append(f"{field_base}: mantido '{tgt_val}', descartado '{src_val}'")
    elif not str(tgt_fm.get(disp_k) or "").strip() and str(src_fm.get(disp_k) or "").strip():
        tgt_fm[disp_k] = src_fm[disp_k]
        if tgt_prec == "desconhecida" and src_prec != "desconhecida":
            tgt_fm[prec_k] = src_prec

    tgt_place = str(tgt_fm.get(place_k) or "").strip()
    src_place = str(src_fm.get(place_k) or "").strip()
    if not tgt_place and src_place:
        tgt_fm[place_k] = src_place
    elif tgt_place and src_place and tgt_place.lower() != src_place.lower():
        conflicts.append(f"{place_k}: mantido '{tgt_place}', descartado '{src_place}'")


def merge_persons(
    family_dirs: list[Path],
    primary_family_dir: Path,
    vault_root: Path | None,
    familia_slug: str,
    source_stem: str,
    target_stem: str,
    *,
    mode: RemovalMode = "archive",
    apply: bool = False,
) -> MaintenanceReport:
    """Mescla pessoa duplicada (`source_stem`) em (`target_stem`), preservando integridade."""
    if source_stem == target_stem:
        raise ValueError("Origem e destino da mesclagem devem ser pessoas diferentes.")

    graph = load_multi_family_graph(family_dirs, vault_root, include_archived=False)
    if source_stem not in graph.persons_by_stem:
        raise KeyError(f"Pessoa origem '{source_stem}' nao encontrada no acervo ativo.")
    if target_stem not in graph.persons_by_stem:
        raise KeyError(f"Pessoa destino '{target_stem}' nao encontrada no acervo ativo.")

    source = graph.persons_by_stem[source_stem]
    target = graph.persons_by_stem[target_stem]
    target_link = _canonical_person_link(target)

    now = datetime.now()
    hoje = now.strftime("%Y-%m-%d")
    agora = now.strftime("%Y-%m-%d %H:%M")

    report = MaintenanceReport(
        operation="person_merge",
        familia=familia_slug,
        dry_run=not apply,
        mode=mode,
    )

    tgt_fm = dict(target.raw.frontmatter)
    src_fm = dict(source.raw.frontmatter)

    # 1. Promover confianca sem nunca rebaixar
    src_rank = _CONFIANCA_RANK.get(source.confianca.lower(), 1)
    tgt_rank = _CONFIANCA_RANK.get(target.confianca.lower(), 1)
    if src_rank > tgt_rank:
        tgt_fm["confianca"] = source.confianca

    # 2. Aliases e familias (uniao preservando ordem)
    aliases_seen: set[str] = set()
    merged_aliases: list[str] = []
    for cand in (
        list(tgt_fm.get("aliases") or [])
        + [source.nome_completo, source.nome_nascimento]
        + list(src_fm.get("aliases") or [])
    ):
        s_cand = str(cand).strip()
        if s_cand and s_cand.lower() not in aliases_seen:
            aliases_seen.add(s_cand.lower())
            merged_aliases.append(s_cand)
    tgt_fm["aliases"] = merged_aliases

    fam_seen: set[str] = set()
    merged_fams: list[str] = []
    for fam in list(tgt_fm.get("familias") or []) + list(src_fm.get("familias") or []):
        s_fam = str(fam).strip().lower()
        if s_fam and s_fam not in fam_seen:
            fam_seen.add(s_fam)
            merged_fams.append(s_fam)
    if merged_fams:
        tgt_fm["familias"] = merged_fams

    # 3. IDs externos e campos escalares simples
    for key in ("sexo", "ramo", "familysearch_id", "myheritage_id", "gedcom_xref"):
        tv = str(tgt_fm.get(key) or "").strip()
        sv = str(src_fm.get(key) or "").strip()
        if not tv and sv:
            tgt_fm[key] = sv
        elif tv and sv and tv != sv:
            report.conflicts.append(f"{key}: mantido '{tv}', descartado '{sv}'")

    _merge_date_triple(tgt_fm, src_fm, "born", report.conflicts)
    _merge_date_triple(tgt_fm, src_fm, "died", report.conflicts)

    if str(tgt_fm.get("died") or "").strip():
        tgt_fm["vivo"] = False

    # 4. Genitores em target (nao criar auto-referencia)
    invalid_self = {source_stem, target_stem}
    for parent_key in ("father", "mother"):
        cur_p_link = str(tgt_fm.get(parent_key) or "").strip()
        src_p_link = str(src_fm.get(parent_key) or "").strip()
        cur_p_stem = extract_wikilink_stem(cur_p_link)
        src_p_stem = extract_wikilink_stem(src_p_link)
        if not cur_p_stem and src_p_stem and src_p_stem not in invalid_self:
            tgt_fm[parent_key] = src_p_link
        elif cur_p_stem and src_p_stem and cur_p_stem != src_p_stem:
            report.conflicts.append(
                f"{parent_key}: mantido '{cur_p_stem}', descartado '{src_p_stem}'"
            )

    new_father_stem = extract_wikilink_stem(tgt_fm.get("father"))
    new_mother_stem = extract_wikilink_stem(tgt_fm.get("mother"))

    # 5. Conjuges, filhos e fontes em target
    merged_spouses = _dedup_links(
        _as_link_list(tgt_fm.get("spouse")) + _as_link_list(src_fm.get("spouse")),
        exclude_stems=invalid_self,
    )
    merged_children = _dedup_links(
        _as_link_list(tgt_fm.get("children")) + _as_link_list(src_fm.get("children")),
        exclude_stems=invalid_self,
    )
    merged_fontes = _dedup_links(
        _as_link_list(tgt_fm.get("fontes")) + _as_link_list(src_fm.get("fontes"))
    )
    tgt_fm["spouse"] = merged_spouses
    tgt_fm["children"] = merged_children
    tgt_fm["fontes"] = merged_fontes
    tgt_fm["data_atualizacao"] = agora

    merged_spouse_stems = {extract_wikilink_stem(s) for s in merged_spouses}
    merged_child_stems = {extract_wikilink_stem(c) for c in merged_children}

    merge_note_lines = [
        f"\n\n### Mesclagem registrada ({hoje})",
        f"- Perfil duplicado `{source_stem}` ({source.nome_completo}) mesclado nesta ficha.",
    ]
    if report.conflicts:
        merge_note_lines.append("- Conflitos preservados com prioridade ao perfil destino:")
        for c in report.conflicts:
            merge_note_lines.append(f"  - {c}")
    tgt_body = _rewrite_body_wikilinks(target.raw.body, source_stem, target_link).rstrip()
    tgt_body += "\n".join(merge_note_lines) + "\n"

    if apply:
        write_markdown_note(target.path, tgt_fm, tgt_body)
    report.updated_files.append(_display_path(target.path, vault_root))

    # 6. Reescrever todas as outras PESSOAS/ e garantir simetria bidirecional
    for stem, p in sorted(graph.persons_by_stem.items()):
        if stem in invalid_self:
            continue
        p_fm = dict(p.raw.frontmatter)
        changed = False

        for p_key in ("father", "mother"):
            if extract_wikilink_stem(p_fm.get(p_key)) == source_stem:
                p_fm[p_key] = target_link
                changed = True

        # Se target agora lista p em spouse (herdado de source), p tambem precisa listar target
        new_sp, sp_changed = _replace_stem_in_links(
            p_fm.get("spouse"),
            source_stem,
            target_link if stem in merged_spouse_stems else None,
            exclude_stems={stem},
        )
        if stem in merged_spouse_stems and target_stem not in {
            extract_wikilink_stem(x) for x in new_sp
        }:
            new_sp.append(target_link)
            sp_changed = True
        if sp_changed:
            p_fm["spouse"] = _dedup_links(new_sp, exclude_stems={stem})
            changed = True

        # Se p listava source em children, so troca para target se p for realmente genitor de target
        keep_child_link = target_link if stem in (new_father_stem, new_mother_stem) else None
        new_ch, ch_changed = _replace_stem_in_links(
            p_fm.get("children"),
            source_stem,
            keep_child_link,
            exclude_stems={stem},
        )
        # Se target herdou p como father/mother, garante target em p.children
        if stem in (new_father_stem, new_mother_stem) and target_stem not in {
            extract_wikilink_stem(x) for x in new_ch
        }:
            new_ch.append(target_link)
            ch_changed = True
        if ch_changed:
            p_fm["children"] = _dedup_links(new_ch, exclude_stems={stem})
            changed = True

        # Se target herdou filho de source mas o filho ainda nao aponta para target como genitor
        cur_f = extract_wikilink_stem(p_fm.get("father"))
        cur_m = extract_wikilink_stem(p_fm.get("mother"))
        if stem in merged_child_stems and target_stem not in (cur_f, cur_m):
            tgt_sex = str(tgt_fm.get("sexo") or "").strip().upper()
            if tgt_sex == "M" and not cur_f:
                p_fm["father"] = target_link
                changed = True
            elif tgt_sex == "F" and not cur_m:
                p_fm["mother"] = target_link
                changed = True

        new_body = _rewrite_body_wikilinks(p.raw.body, source_stem, target_link)
        if new_body != p.raw.body:
            changed = True

        if changed:
            p_fm["data_atualizacao"] = agora
            if apply:
                write_markdown_note(p.path, p_fm, new_body)
            report.updated_files.append(_display_path(p.path, vault_root))

    # 7. Reescrever EVENTOS/, FONTES/ e NOTICIAS/
    records: list[EventRecord | SourceRecord] = [
        *graph.events_by_stem.values(),
        *graph.sources_by_stem.values(),
    ]
    for rec in records:
        r_fm = dict(rec.raw.frontmatter)
        new_pessoas, p_changed = _replace_stem_in_links(
            r_fm.get("pessoas"), source_stem, target_link
        )
        new_body = _rewrite_body_wikilinks(rec.raw.body, source_stem, target_link)
        if p_changed or new_body != rec.raw.body:
            if p_changed:
                r_fm["pessoas"] = new_pessoas
            r_fm["data_atualizacao"] = agora
            if apply:
                write_markdown_note(rec.path, r_fm, new_body)
            report.updated_files.append(_display_path(rec.path, vault_root))

    # 8. Arquivar ou remover source
    if mode == "archive":
        arch_fm = dict(src_fm)
        arch_fm["status"] = "arquivado"
        arch_fm["data_atualizacao"] = agora
        if "cr_type" in arch_fm:
            arch_fm["cr_type_arquivado"] = arch_fm.pop("cr_type")
        arch_fm["father"] = ""
        arch_fm["mother"] = ""
        arch_fm["spouse"] = []
        arch_fm["children"] = []
        arch_fm["mesclado_em"] = target_link
        arch_body = (
            source.raw.body.rstrip()
            + f"\n\n> **Perfil mesclado e arquivado ({hoje}):** consolidado em {target_link}.\n"
        )
        src_fam_dir = _infer_family_dir(source.path, primary_family_dir)
        dst = _archive_note_to_dir(
            source.path, src_fam_dir, "PESSOAS", arch_fm, arch_body, apply=apply
        )
        report.archived_files.append(_display_path(dst, vault_root))
    else:
        if apply and source.path.exists():
            source.path.unlink()
        report.deleted_files.append(_display_path(source.path, vault_root))

    return report


def _archive_or_delete_event(
    ev: EventRecord,
    fallback_family_dir: Path,
    vault_root: Path | None,
    mode: RemovalMode,
    agora: str,
    hoje: str,
    reason: str,
    *,
    apply: bool,
    report: MaintenanceReport,
) -> None:
    if mode == "archive":
        fm = dict(ev.raw.frontmatter)
        fm["status"] = "arquivado"
        fm["data_atualizacao"] = agora
        fm["pessoas"] = []
        if "cr_type" in fm:
            fm["cr_type_arquivado"] = fm.pop("cr_type")
        body = ev.raw.body.rstrip() + f"\n\n> **Evento arquivado ({hoje}):** {reason}\n"
        ev_fam_dir = _infer_family_dir(ev.path, fallback_family_dir)
        dst = _archive_note_to_dir(ev.path, ev_fam_dir, "EVENTOS", fm, body, apply=apply)
        report.archived_files.append(_display_path(dst, vault_root))
    else:
        if apply and ev.path.exists():
            ev.path.unlink()
        report.deleted_files.append(_display_path(ev.path, vault_root))


def remove_person(
    family_dirs: list[Path],
    primary_family_dir: Path,
    vault_root: Path | None,
    familia_slug: str,
    person_stem: str,
    *,
    cascade_events: bool = False,
    mode: RemovalMode = "archive",
    apply: bool = False,
) -> MaintenanceReport:
    """Remove ou arquiva uma pessoa e limpa seus vinculos no grafo."""
    graph = load_multi_family_graph(family_dirs, vault_root, include_archived=False)
    if person_stem not in graph.persons_by_stem:
        raise KeyError(f"Pessoa '{person_stem}' nao encontrada no acervo ativo.")

    person = graph.persons_by_stem[person_stem]
    now = datetime.now()
    hoje = now.strftime("%Y-%m-%d")
    agora = now.strftime("%Y-%m-%d %H:%M")

    report = MaintenanceReport(
        operation="person_remove",
        familia=familia_slug,
        dry_run=not apply,
        mode=mode,
    )

    # 1. Limpar vinculos em outras PESSOAS/
    for stem, other in sorted(graph.persons_by_stem.items()):
        if stem == person_stem:
            continue
        o_fm = dict(other.raw.frontmatter)
        changed = False
        for p_key in ("father", "mother"):
            if extract_wikilink_stem(o_fm.get(p_key)) == person_stem:
                o_fm[p_key] = ""
                changed = True
        for list_key in ("spouse", "children"):
            new_list, lst_changed = _replace_stem_in_links(o_fm.get(list_key), person_stem, None)
            if lst_changed:
                o_fm[list_key] = new_list
                changed = True
        if changed:
            o_fm["data_atualizacao"] = agora
            if apply:
                write_markdown_note(other.path, o_fm, other.raw.body)
            report.updated_files.append(_display_path(other.path, vault_root))

    # 2. Limpar mencoes em FONTES/ e NOTICIAS/
    for src in sorted(graph.sources_by_stem.values(), key=lambda x: x.stem):
        if person_stem not in src.pessoas_stems:
            continue
        s_fm = dict(src.raw.frontmatter)
        new_p, _ = _replace_stem_in_links(s_fm.get("pessoas"), person_stem, None)
        s_fm["pessoas"] = new_p
        s_fm["data_atualizacao"] = agora
        if apply:
            write_markdown_note(src.path, s_fm, src.raw.body)
        report.updated_files.append(_display_path(src.path, vault_root))

    # 3. Limpar ou cascatear EVENTOS/
    for ev in sorted(graph.events_by_stem.values(), key=lambda x: x.stem):
        if person_stem not in ev.pessoas_stems:
            continue
        e_fm = dict(ev.raw.frontmatter)
        remaining, _ = _replace_stem_in_links(e_fm.get("pessoas"), person_stem, None)
        if remaining:
            e_fm["pessoas"] = remaining
            e_fm["data_atualizacao"] = agora
            if apply:
                write_markdown_note(ev.path, e_fm, ev.raw.body)
            report.updated_files.append(_display_path(ev.path, vault_root))
        elif cascade_events:
            _archive_or_delete_event(
                ev,
                primary_family_dir,
                vault_root,
                mode,
                agora,
                hoje,
                f"Removido em cascata junto com '{person_stem}'.",
                apply=apply,
                report=report,
            )
        else:
            e_fm["pessoas"] = []
            e_fm["data_atualizacao"] = agora
            if apply:
                write_markdown_note(ev.path, e_fm, ev.raw.body)
            report.updated_files.append(_display_path(ev.path, vault_root))
            report.warnings.append(
                f"Evento '{ev.stem}' ficou sem pessoas vinculadas "
                f"(use --cascade-events ou 'genealogia event remove {ev.stem}')."
            )

    # 4. Arquivar ou deletar a propria pessoa
    if mode == "archive":
        p_fm = dict(person.raw.frontmatter)
        p_fm["status"] = "arquivado"
        p_fm["data_atualizacao"] = agora
        if "cr_type" in p_fm:
            p_fm["cr_type_arquivado"] = p_fm.pop("cr_type")
        p_fm["father"] = ""
        p_fm["mother"] = ""
        p_fm["spouse"] = []
        p_fm["children"] = []
        p_body = (
            person.raw.body.rstrip()
            + f"\n\n> **Perfil arquivado ({hoje}):** removido do grafo ativo.\n"
        )
        p_fam_dir = _infer_family_dir(person.path, primary_family_dir)
        dst = _archive_note_to_dir(person.path, p_fam_dir, "PESSOAS", p_fm, p_body, apply=apply)
        report.archived_files.append(_display_path(dst, vault_root))
    else:
        if apply and person.path.exists():
            person.path.unlink()
        report.deleted_files.append(_display_path(person.path, vault_root))

    return report


def remove_event(
    family_dirs: list[Path],
    primary_family_dir: Path,
    vault_root: Path | None,
    familia_slug: str,
    event_stem: str,
    *,
    person_stem: str | None = None,
    mode: RemovalMode = "archive",
    apply: bool = False,
) -> MaintenanceReport:
    """Desvincula pessoa de um evento/noticia ou arquiva/remove o evento."""
    graph = load_multi_family_graph(family_dirs, vault_root, include_archived=False)
    ev: EventRecord | None = graph.events_by_stem.get(event_stem)
    src: SourceRecord | None = None if ev is not None else graph.sources_by_stem.get(event_stem)

    if ev is None and src is None:
        raise KeyError(f"Evento ou fonte '{event_stem}' nao encontrado no acervo ativo.")

    now = datetime.now()
    hoje = now.strftime("%Y-%m-%d")
    agora = now.strftime("%Y-%m-%d %H:%M")

    report = MaintenanceReport(
        operation="event_remove",
        familia=familia_slug,
        dry_run=not apply,
        mode=mode,
    )

    if ev is not None:
        if person_stem is not None:
            if person_stem not in ev.pessoas_stems:
                raise ValueError(
                    f"Pessoa '{person_stem}' nao esta vinculada ao evento '{event_stem}'."
                )
            e_fm = dict(ev.raw.frontmatter)
            remaining, _ = _replace_stem_in_links(e_fm.get("pessoas"), person_stem, None)
            if remaining:
                e_fm["pessoas"] = remaining
                e_fm["data_atualizacao"] = agora
                if apply:
                    write_markdown_note(ev.path, e_fm, ev.raw.body)
                report.updated_files.append(_display_path(ev.path, vault_root))
                return report

            reason = f"Sem participantes apos desvincular '{person_stem}'."
            _archive_or_delete_event(
                ev,
                primary_family_dir,
                vault_root,
                mode,
                agora,
                hoje,
                reason,
                apply=apply,
                report=report,
            )
            return report

        _archive_or_delete_event(
            ev,
            primary_family_dir,
            vault_root,
            mode,
            agora,
            hoje,
            "Evento removido manualmente do acervo ativo.",
            apply=apply,
            report=report,
        )
        return report

    assert src is not None
    s_fm = dict(src.raw.frontmatter)
    if person_stem is not None:
        if person_stem not in src.pessoas_stems:
            raise ValueError(
                f"Pessoa '{person_stem}' nao esta vinculada ao registro '{event_stem}'."
            )
        remaining, _ = _replace_stem_in_links(s_fm.get("pessoas"), person_stem, None)
        s_fm["pessoas"] = remaining
        s_fm["data_atualizacao"] = agora
        if apply:
            write_markdown_note(src.path, s_fm, src.raw.body)
        report.updated_files.append(_display_path(src.path, vault_root))
        return report

    s_fm["incluir_timeline"] = False
    s_fm["data_atualizacao"] = agora
    if mode == "delete":
        report.warnings.append(
            f"Nota documental '{event_stem}' mantida por seguranca com 'incluir_timeline: false'; "
            "exclua manualmente apenas se quiser descartar a fonte/noticia."
        )
    if apply:
        write_markdown_note(src.path, s_fm, src.raw.body)
    report.updated_files.append(_display_path(src.path, vault_root))
    return report


def _count_active_pesquisas(family_dir: Path) -> int:
    pesq_dir = family_dir / "PESQUISAS"
    if not pesq_dir.is_dir():
        return 0
    count = 0
    for md in sorted(pesq_dir.glob("*.md")):
        if ".trash" in md.parts:
            continue
        fm = parse_markdown_note(md).frontmatter
        status = str(fm.get("status", "")).strip().lower()
        if status != "arquivado":
            count += 1
    return count


def refresh_family(
    family_dir: Path,
    vault_root: Path | None,
    familia_slug: str,
    *,
    all_family_dirs: list[Path] | None = None,
    update_moc: bool = True,
) -> RefreshReport:
    """Revalida o grafo, regenera o Canvas e atualiza contadores no MOC da familia."""
    dirs = all_family_dirs or [family_dir]
    unified_graph = load_multi_family_graph(dirs, vault_root, include_archived=False)
    issues = validate_family_graph(unified_graph, vault_root)
    errors = sum(1 for i in issues if i.severity == "error")
    warnings = sum(1 for i in issues if i.severity == "warning")

    branch_graph = load_family_graph(family_dir, vault_root, include_archived=False)
    canvas_out = family_dir / "ARVORE" / f"arvore-{familia_slug}.canvas"
    canvas_data = export_canvas(branch_graph, canvas_out, dry_run=False)

    pessoas_cnt = len(branch_graph.persons_by_stem)
    eventos_cnt = len(branch_graph.events_by_stem)
    fontes_cnt = len(branch_graph.sources_by_stem)
    pesquisas_cnt = _count_active_pesquisas(family_dir)

    moc_updated = False
    moc_path = family_dir / f"MOC-genealogia-{familia_slug}.md"
    if update_moc and moc_path.is_file():
        moc_doc = parse_markdown_note(moc_path)
        moc_fm = dict(moc_doc.frontmatter)
        agora = datetime.now().strftime("%Y-%m-%d %H:%M")
        moc_fm["data_atualizacao"] = agora
        moc_fm["estado"] = (
            f"Acervo ativo — {pessoas_cnt} pessoas, {eventos_cnt} eventos, "
            f"{fontes_cnt} fontes/noticias, {pesquisas_cnt} pesquisas"
        )
        write_markdown_note(moc_path, moc_fm, moc_doc.body)
        moc_updated = True

    return RefreshReport(
        familia=familia_slug,
        pessoas=pessoas_cnt,
        eventos=eventos_cnt,
        fontes=fontes_cnt,
        pesquisas=pesquisas_cnt,
        errors=errors,
        warnings=warnings,
        canvas_path=_display_path(canvas_out, vault_root),
        canvas_nodes=len(canvas_data.get("nodes", [])),
        canvas_edges=len(canvas_data.get("edges", [])),
        moc_updated=moc_updated,
        issues=[i.to_dict() for i in issues],
    )
