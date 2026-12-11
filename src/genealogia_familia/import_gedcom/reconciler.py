"""Reconciliador anti-duplicata entre GEDCOM (MyHeritage/FamilySearch) e o vault."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from rapidfuzz import fuzz

from genealogia_familia.config import normalizar_texto, slugify
from genealogia_familia.graph.loader import FamilyGraph, PersonRecord, load_family_graph
from genealogia_familia.import_gedcom.parser import GedcomDocument, GedcomPerson, parse_gedcom
from genealogia_familia.models import (
    extract_wikilink_list,
    extract_wikilink_stem,
    normalize_historical_date,
    parse_iso_year,
    write_markdown_note,
)

OrigemGedcom = Literal["myheritage", "familysearch", "outro"]
ActionKind = Literal["NOVA_PESSOA", "MATCH_EXATO", "POSSIVEL_DUPLICATA", "CONFLITO_DADOS"]


@dataclass
class ReconcileAction:
    """Resultado individual de reconciliacao para um registro INDI."""

    kind: ActionKind
    ged_xref: str
    ged_name: str
    target_stem: str
    match_reason: str
    conflicts: list[str] = field(default_factory=list)
    written: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Converte acao para dicionario."""
        return asdict(self)


@dataclass
class ReconcileReport:
    """Relatorio consolidado de reconciliacao GEDCOM."""

    familia: str
    origem: str
    dry_run: bool
    total_gedcom: int
    novas: int
    matches_exatos: int
    possiveis_duplicatas: int
    conflitos: int
    ignorados: int = 0
    actions: list[ReconcileAction] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Converte relatorio para dicionario."""
        data = asdict(self)
        data["actions"] = [a.to_dict() for a in self.actions]
        return data


def _years_compatible(y1: int | None, y2: int | None) -> bool | None:
    if y1 is None or y2 is None:
        return None
    return abs(y1 - y2) <= 5


def _detect_conflicts(ged: GedcomPerson, existing: PersonRecord) -> list[str]:
    conflicts: list[str] = []
    b_iso, b_disp, _ = normalize_historical_date(ged.birth_raw)
    d_iso, d_disp, _ = normalize_historical_date(ged.death_raw)

    ged_by = parse_iso_year(b_iso)
    ex_by = parse_iso_year(existing.born)
    if ged_by is not None and ex_by is not None and ged_by != ex_by:
        v_born = existing.born_display or existing.born
        g_born = b_disp or ged.birth_raw
        conflicts.append(f"nascimento: vault='{v_born}' vs gedcom='{g_born}'")

    ged_dy = parse_iso_year(d_iso)
    ex_dy = parse_iso_year(existing.died)
    if ged_dy is not None and ex_dy is not None and ged_dy != ex_dy:
        v_died = existing.died_display or existing.died
        g_died = d_disp or ged.death_raw
        conflicts.append(f"obito: vault='{v_died}' vs gedcom='{g_died}'")

    if ged.birth_place and existing.born_place:
        np1 = normalizar_texto(existing.born_place)
        np2 = normalizar_texto(ged.birth_place)
        if np1 != np2 and np1 not in np2 and np2 not in np1:
            conflicts.append(
                f"local_nascimento: vault='{existing.born_place}' vs gedcom='{ged.birth_place}'"
            )

    if ged.death_place and existing.died_place:
        np1 = normalizar_texto(existing.died_place)
        np2 = normalizar_texto(ged.death_place)
        if np1 != np2 and np1 not in np2 and np2 not in np1:
            conflicts.append(
                f"local_obito: vault='{existing.died_place}' vs gedcom='{ged.death_place}'"
            )

    return conflicts


def _find_best_match(
    ged: GedcomPerson,
    graph: FamilyGraph,
    origem: OrigemGedcom,
    reserved_mh_ids: set[str] | None = None,
    reserved_fs_ids: set[str] | None = None,
) -> tuple[PersonRecord | None, str, bool]:
    """Retorna (pessoa_encontrada, motivo, eh_match_incerto)."""
    # 1. Matching exato por IDs externos
    for p in graph.persons_by_stem.values():
        if ged.familysearch_id and p.familysearch_id and ged.familysearch_id == p.familysearch_id:
            return p, f"familysearch_id:{ged.familysearch_id}", False
        if (
            origem == "myheritage"
            and ged.xref
            and p.myheritage_id
            and ged.xref.strip("@") == p.myheritage_id.strip("@")
        ):
            return p, f"myheritage_id:{p.myheritage_id}", False
        if ged.xref and p.gedcom_xref and ged.xref == p.gedcom_xref:
            return p, f"gedcom_xref:{ged.xref}", False

    # 2. Matching fuzzy por nome + janela cronologica
    ged_norm = normalizar_texto(ged.name)
    if not ged_norm:
        return None, "", False

    b_iso, _, _ = normalize_historical_date(ged.birth_raw)
    d_iso, _, _ = normalize_historical_date(ged.death_raw)
    ged_by = parse_iso_year(b_iso)
    ged_dy = parse_iso_year(d_iso)

    melhor: PersonRecord | None = None
    melhor_score = 0.0
    melhor_comp: bool | None = None

    res_mh = reserved_mh_ids or set()
    res_fs = reserved_fs_ids or set()
    for p in graph.persons_by_stem.values():
        if p.familysearch_id and p.familysearch_id in res_fs:
            continue
        if (
            origem == "myheritage"
            and p.myheritage_id
            and p.myheritage_id.strip().strip("@").upper() in res_mh
        ):
            continue
        candidatos = [p.nome_completo, *p.aliases]
        score = max(
            float(fuzz.token_sort_ratio(ged_norm, normalizar_texto(nome_cand)))
            for nome_cand in candidatos
            if nome_cand
        )
        if score < 85.0:
            continue

        comp_b = _years_compatible(ged_by, parse_iso_year(p.born))
        comp_d = _years_compatible(ged_dy, parse_iso_year(p.died))
        if comp_b is False or comp_d is False:
            # Nome quase identico mas datas claramente incompativeis -> flag possivel duplicata
            if score >= 92.0 and score > melhor_score:
                melhor = p
                melhor_score = score
                melhor_comp = False
            continue

        comp = True if (comp_b is True or comp_d is True) else None
        if score > melhor_score:
            melhor = p
            melhor_score = score
            melhor_comp = comp

    if melhor is None:
        return None, "", False

    if melhor_comp is False:
        return melhor, f"nome_fuzzy={melhor_score:.0f}_data_divergente", True
    if melhor_score >= 95.0 or melhor_comp is True:
        return melhor, f"nome_fuzzy={melhor_score:.0f}", False
    return melhor, f"nome_fuzzy={melhor_score:.0f}_sem_ancora_ano", True


def _unique_person_stem(base_slug: str, occupied: set[str]) -> str:
    if base_slug not in occupied:
        return base_slug
    idx = 2
    while f"{base_slug}-{idx}" in occupied:
        idx += 1
    return f"{base_slug}-{idx}"


def _sanitize_note_text(raw: str) -> str:
    txt = re.sub(r"</?(?:p|br|div)\b[^>]*>", "\n", raw, flags=re.IGNORECASE)
    txt = re.sub(r"<[^>]+>", " ", txt)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in txt.splitlines()]
    return "; ".join(ln for ln in lines if ln)


def _infer_vivo(ged: GedcomPerson, b_iso: str, d_iso: str, current_year: int) -> bool:
    if ged.is_deceased or d_iso or ged.death_raw.strip():
        return False
    born_year = parse_iso_year(b_iso)
    if born_year is not None:
        if (current_year - born_year) >= 110:
            return False
        if born_year >= 1930:
            return True
    return False


def _build_new_person_note(
    ged: GedcomPerson,
    stem: str,
    familia_slug: str,
    origem: OrigemGedcom,
    hoje: str,
    agora: str,
) -> tuple[dict[str, Any], str]:
    b_iso, b_disp, b_prec = normalize_historical_date(ged.birth_raw)
    d_iso, d_disp, d_prec = normalize_historical_date(ged.death_raw)
    nome = ged.name or f"Pessoa {ged.xref.strip('@')}"
    mh_id = ged.xref.strip("@") if origem == "myheritage" else ""
    current_year = int(hoje[:4])
    vivo = _infer_vivo(ged, b_iso, d_iso, current_year)

    aliases: list[str] = [nome]
    seen_norm = {normalizar_texto(nome)}
    for former in ged.former_names:
        fn_norm = normalizar_texto(former)
        if former and fn_norm not in seen_norm:
            aliases.append(former)
            seen_norm.add(fn_norm)

    fm: dict[str, Any] = {
        "data": hoje,
        "data_atualizacao": agora,
        "tipo": "referencia",
        "status": "revisar",
        "area": "familia",
        "familias": [familia_slug],
        "cr_id": f"{familia_slug}-{stem}",
        "cr_type": "person",
        "nome_completo": nome,
        "nome_nascimento": nome,
        "sexo": ged.sex if ged.sex in ("M", "F") else "",
        "vivo": vivo,
        "ramo": familia_slug.title(),
        "aliases": aliases,
        "father": "",
        "mother": "",
        "spouse": [],
        "children": [],
        "born": b_iso,
        "born_display": b_disp,
        "born_precision": b_prec,
        "born_place": ged.birth_place,
        "died": d_iso,
        "died_display": d_disp,
        "died_precision": d_prec,
        "died_place": ged.death_place,
        "familysearch_id": ged.familysearch_id,
        "myheritage_id": mh_id,
        "gedcom_xref": ged.xref,
        "confianca": "hipotese",
        "fontes": [],
        "engine": "automacao",
        "tags": [
            "area/familia",
            f"familia/{familia_slug}",
            "tipo/referencia",
            "genealogia/pessoa",
            f"pessoa/{stem}",
        ],
    }

    fam_upper = familia_slug.upper()
    notas_itens: list[str] = []
    if ged.occupation:
        notas_itens.append(f"- Ocupacao (GEDCOM): {ged.occupation}")
    if ged.chr_raw or ged.chr_place:
        _, chr_disp, _ = normalize_historical_date(ged.chr_raw) if ged.chr_raw else ("", "", "")
        chr_partes = [p for p in (chr_disp, ged.chr_place) if p]
        if chr_partes:
            notas_itens.append(f"- Batismo/Crisma (GEDCOM): {', '.join(chr_partes)}")
    for n in ged.notes:
        clean_n = _sanitize_note_text(n)
        if clean_n:
            notas_itens.append(f"- {clean_n}")
    notas_txt = "\n".join(notas_itens) if notas_itens else "- Importado via GEDCOM."
    resumo_extra = f" Ocupacao registrada: {ged.occupation}." if ged.occupation else ""
    body = (
        f"# {nome}\n\n"
        f"> **Hub do ramo:** [[30_AREAS/FAMILIA/{fam_upper}/GENEALOGIA/"
        f"MOC-genealogia-{familia_slug}|Genealogia {familia_slug.title()}]]\n\n"
        "## Resumo Biografico\n"
        f"Perfil importado de GEDCOM ({origem}, xref `{ged.xref}`), "
        f"pendente de verificacao primaria.{resumo_extra}\n\n"
        "## Relacoes Familiares\n"
        "- **Pai:** `= this.father`\n"
        "- **Mae:** `= this.mother`\n"
        "- **Conjuge(s):** `= this.spouse`\n"
        "- **Filho(a)s:** `= this.children`\n\n"
        "## Linha do Tempo Individual\n\n"
        "```dataviewjs\n"
        'await dv.view("00_SISTEMA/05_VIEWS/genealogia/timeline-pessoa");\n'
        "```\n\n"
        "## Noticias, Relatos e Mencoes\n\n"
        "```dataview\n"
        "TABLE WITHOUT ID\n"
        '  data_exibicao AS "Data",\n'
        '  subtipo AS "Tipo",\n'
        '  veiculo_ou_origem AS "Origem",\n'
        '  file.link AS "Nota"\n'
        'FROM "30_AREAS/FAMILIA"\n'
        'WHERE cr_type = "source"\n'
        '  AND status != "arquivado"\n'
        "  AND contains(pessoas, this.file.link)\n"
        "SORT data_ordenacao DESC\n"
        "LIMIT 30\n"
        "```\n\n"
        "## Evidencias e Transcricoes\n"
        f"{notas_txt}\n\n"
        "## Lacunas e Hipoteses em Aberto\n"
        f"- [ ] Confirmar fontes primarias de {nome} "
        f"#area/familia #familia/{familia_slug} #pessoa/{stem}\n"
    )
    return fm, body


def _wikilink_person(familia_slug: str, stem: str, label: str) -> str:
    fam_upper = familia_slug.upper()
    return f"[[30_AREAS/FAMILIA/{fam_upper}/GENEALOGIA/PESSOAS/{stem}|{label}]]"


def _apply_external_ids_and_empty_fields(
    existing: PersonRecord,
    ged: GedcomPerson,
    origem: OrigemGedcom,
    agora: str,
) -> bool:
    """Atualiza nota existente respeitando regra inviolavel de evidencia primaria."""
    fm = dict(existing.raw.frontmatter)
    changed = False

    if ged.familysearch_id and not str(fm.get("familysearch_id", "")).strip():
        fm["familysearch_id"] = ged.familysearch_id
        changed = True
    if origem == "myheritage" and ged.xref and not str(fm.get("myheritage_id", "")).strip():
        fm["myheritage_id"] = ged.xref.strip("@")
        changed = True
    if ged.xref and not str(fm.get("gedcom_xref", "")).strip():
        fm["gedcom_xref"] = ged.xref
        changed = True

    # Evidencia primaria (confianca == comprovado) NUNCA recebe alteracao de dados biograficos
    if existing.confianca != "comprovado":
        b_iso, b_disp, b_prec = normalize_historical_date(ged.birth_raw)
        d_iso, d_disp, d_prec = normalize_historical_date(ged.death_raw)
        if b_iso and not str(fm.get("born", "")).strip():
            fm["born"] = b_iso
            fm["born_display"] = b_disp
            fm["born_precision"] = b_prec
            changed = True
        if ged.birth_place and not str(fm.get("born_place", "")).strip():
            fm["born_place"] = ged.birth_place
            changed = True
        if d_iso and not str(fm.get("died", "")).strip():
            fm["died"] = d_iso
            fm["died_display"] = d_disp
            fm["died_precision"] = d_prec
            changed = True
        if ged.death_place and not str(fm.get("died_place", "")).strip():
            fm["died_place"] = ged.death_place
            changed = True

    if changed:
        fm["data_atualizacao"] = agora
        write_markdown_note(existing.path, fm, existing.raw.body)
    return changed


def _as_link_list(raw: Any) -> list[str]:
    """Normaliza campo de wikilinks (lista ou escalar legado) sem fatiar strings."""
    if raw is None:
        return []
    if isinstance(raw, str):
        s = raw.strip()
        return [s] if s else []
    if isinstance(raw, list):
        return [str(x) for x in raw if str(x).strip()]
    return []


def _link_gedcom_families(
    doc: GedcomDocument,
    xref_to_stem: dict[str, str],
    family_dir: Path,
    vault_root: Path | None,
    familia_slug: str,
    agora: str,
) -> None:
    """Propaga vinculos pai/mae/conjuges/filhos de modo aditivo, sem sobrescrever existentes."""
    graph = load_family_graph(family_dir, vault_root)
    updates: dict[str, dict[str, Any]] = {}

    def get_fm(stem: str) -> dict[str, Any] | None:
        rec = graph.persons_by_stem.get(stem)
        if rec is None:
            return None
        if stem not in updates:
            updates[stem] = dict(rec.raw.frontmatter)
        return updates[stem]

    for fam in doc.families.values():
        husb_stem = xref_to_stem.get(fam.husb, "")
        wife_stem = xref_to_stem.get(fam.wife, "")

        # Conjuge simetrico aditivo: adiciona apenas se ausente em cada ponta
        if husb_stem and wife_stem:
            h_rec = graph.persons_by_stem.get(husb_stem)
            w_rec = graph.persons_by_stem.get(wife_stem)
            if h_rec and w_rec:
                h_link = _wikilink_person(familia_slug, husb_stem, h_rec.nome_completo)
                w_link = _wikilink_person(familia_slug, wife_stem, w_rec.nome_completo)
                h_fm = get_fm(husb_stem)
                w_fm = get_fm(wife_stem)
                if h_fm is not None and w_fm is not None:
                    h_spouses = extract_wikilink_list(h_fm.get("spouse"))
                    w_spouses = extract_wikilink_list(w_fm.get("spouse"))
                    if wife_stem not in h_spouses:
                        sp_list = _as_link_list(h_fm.get("spouse"))
                        sp_list.append(w_link)
                        h_fm["spouse"] = sp_list
                    if husb_stem not in w_spouses:
                        sp_list = _as_link_list(w_fm.get("spouse"))
                        sp_list.append(h_link)
                        w_fm["spouse"] = sp_list

        # Genitores <-> filhos aditivo: nunca sobrescreve pai/mae ja preenchidos
        for ch_xref in fam.children:
            ch_stem = xref_to_stem.get(ch_xref, "")
            ch_rec = graph.persons_by_stem.get(ch_stem)
            if not ch_rec:
                continue
            ch_fm = get_fm(ch_stem)
            if ch_fm is None:
                continue
            ch_link = _wikilink_person(familia_slug, ch_stem, ch_rec.nome_completo)

            h_rec = graph.persons_by_stem.get(husb_stem) if husb_stem else None
            if h_rec is not None:
                h_fm = get_fm(husb_stem)
                cur_father = extract_wikilink_stem(ch_fm.get("father"))
                if not cur_father and h_fm is not None:
                    ch_fm["father"] = _wikilink_person(
                        familia_slug, husb_stem, h_rec.nome_completo
                    )
                    cur_father = husb_stem
                if cur_father == husb_stem and h_fm is not None:
                    h_children = extract_wikilink_list(h_fm.get("children"))
                    if ch_stem not in h_children:
                        ch_list = _as_link_list(h_fm.get("children"))
                        ch_list.append(ch_link)
                        h_fm["children"] = ch_list

            w_rec = graph.persons_by_stem.get(wife_stem) if wife_stem else None
            if w_rec is not None:
                w_fm = get_fm(wife_stem)
                cur_mother = extract_wikilink_stem(ch_fm.get("mother"))
                if not cur_mother and w_fm is not None:
                    ch_fm["mother"] = _wikilink_person(
                        familia_slug, wife_stem, w_rec.nome_completo
                    )
                    cur_mother = wife_stem
                if cur_mother == wife_stem and w_fm is not None:
                    w_children = extract_wikilink_list(w_fm.get("children"))
                    if ch_stem not in w_children:
                        ch_list = _as_link_list(w_fm.get("children"))
                        ch_list.append(ch_link)
                        w_fm["children"] = ch_list

    for stem, new_fm in updates.items():
        rec = graph.persons_by_stem[stem]
        if new_fm != rec.raw.frontmatter:
            new_fm["data_atualizacao"] = agora
            write_markdown_note(rec.path, new_fm, rec.raw.body)


def reconcile_gedcom(
    gedcom_path: Path,
    family_dir: Path,
    familia_slug: str,
    origem: OrigemGedcom = "outro",
    vault_root: Path | None = None,
    apply: bool = False,
    ignore_xrefs: set[str] | None = None,
) -> ReconcileReport:
    """Reconcilia um arquivo GEDCOM contra o acervo do vault (dry-run por padrao)."""
    doc = parse_gedcom(gedcom_path)
    graph = load_family_graph(family_dir, vault_root)
    occupied_stems = set(graph.persons_by_stem.keys())
    pessoas_dir = family_dir / "PESSOAS"
    ignored_norm = {
        x.strip().strip("@").upper() for x in (ignore_xrefs or set()) if x.strip()
    }
    reserved_mh_ids = (
        {
            k.strip().strip("@").upper()
            for k in doc.persons
            if k.strip().strip("@").upper() not in ignored_norm
        }
        if origem == "myheritage"
        else set()
    )
    reserved_fs_ids = {
        p.familysearch_id
        for p in doc.persons.values()
        if p.familysearch_id and p.xref.strip().strip("@").upper() not in ignored_norm
    }
    ignored_count = 0

    agora_dt = datetime.now()
    hoje = agora_dt.strftime("%Y-%m-%d")
    agora = agora_dt.strftime("%Y-%m-%d %H:%M")

    actions: list[ReconcileAction] = []
    xref_to_stem: dict[str, str] = {}

    for ged in doc.persons.values():
        if ged.xref.strip().strip("@").upper() in ignored_norm:
            ignored_count += 1
            continue
        matched, reason, uncertain = _find_best_match(
            ged,
            graph,
            origem,
            reserved_mh_ids=reserved_mh_ids,
            reserved_fs_ids=reserved_fs_ids,
        )

        if matched is None:
            stem = _unique_person_stem(slugify(ged.name or ged.xref.strip("@")), occupied_stems)
            occupied_stems.add(stem)
            xref_to_stem[ged.xref] = stem
            written = False
            if apply:
                fm, body = _build_new_person_note(ged, stem, familia_slug, origem, hoje, agora)
                write_markdown_note(pessoas_dir / f"{stem}.md", fm, body)
                written = True
            actions.append(
                ReconcileAction(
                    kind="NOVA_PESSOA",
                    ged_xref=ged.xref,
                    ged_name=ged.name,
                    target_stem=stem,
                    match_reason="sem_correspondencia_no_vault",
                    written=written,
                )
            )
            continue

        if uncertain:
            actions.append(
                ReconcileAction(
                    kind="POSSIVEL_DUPLICATA",
                    ged_xref=ged.xref,
                    ged_name=ged.name,
                    target_stem=matched.stem,
                    match_reason=reason,
                    conflicts=_detect_conflicts(ged, matched),
                    written=False,
                )
            )
            continue

        xref_to_stem[ged.xref] = matched.stem
        conflicts = _detect_conflicts(ged, matched)
        written = False
        if apply:
            written = _apply_external_ids_and_empty_fields(matched, ged, origem, agora)

        kind: ActionKind = "CONFLITO_DADOS" if conflicts else "MATCH_EXATO"
        actions.append(
            ReconcileAction(
                kind=kind,
                ged_xref=ged.xref,
                ged_name=ged.name,
                target_stem=matched.stem,
                match_reason=reason,
                conflicts=conflicts,
                written=written,
            )
        )

    if apply and xref_to_stem:
        _link_gedcom_families(doc, xref_to_stem, family_dir, vault_root, familia_slug, agora)

    return ReconcileReport(
        familia=familia_slug,
        origem=origem,
        dry_run=not apply,
        total_gedcom=len(actions),
        novas=sum(1 for a in actions if a.kind == "NOVA_PESSOA"),
        matches_exatos=sum(1 for a in actions if a.kind == "MATCH_EXATO"),
        possiveis_duplicatas=sum(1 for a in actions if a.kind == "POSSIVEL_DUPLICATA"),
        conflitos=sum(1 for a in actions if a.kind == "CONFLITO_DADOS"),
        ignorados=ignored_count,
        actions=actions,
    )
