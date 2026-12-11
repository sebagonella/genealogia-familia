"""Exportador GEDCOM 5.5.1 UTF-8 com controle de privacidade para pessoas vivas."""

from __future__ import annotations

import re
from pathlib import Path

from genealogia_familia.graph.loader import FamilyGraph, PersonRecord
from genealogia_familia.models import atomic_write_text

_MONTHS_GED = {
    1: "JAN",
    2: "FEB",
    3: "MAR",
    4: "APR",
    5: "MAY",
    6: "JUN",
    7: "JUL",
    8: "AUG",
    9: "SEP",
    10: "OCT",
    11: "NOV",
    12: "DEC",
}


def _format_gedcom_name(nome: str) -> str:
    parts = [p for p in nome.strip().split() if p]
    if not parts:
        return "Desconhecido //"
    if len(parts) == 1:
        return f"/{parts[0]}/"
    given = " ".join(parts[:-1])
    surname = parts[-1]
    return f"{given} /{surname}/"


def _format_gedcom_date(iso_str: str, precision: str, display: str) -> str:
    s = iso_str.strip()
    if not s:
        return ""
    if m := re.match(r"^(\d{4})-(\d{2})-(\d{2})$", s):
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        mon = _MONTHS_GED.get(mo, "JAN")
        if precision == "ano":
            base = f"{y:04d}"
        elif precision == "mes":
            base = f"{mon} {y:04d}"
        else:
            base = f"{d} {mon} {y:04d}"
        if precision in ("aproximada", "estimada"):
            if "c." in display.lower() or precision == "estimada":
                return f"ABT {y:04d}"
            return f"ABT {base}"
        if precision == "antes_de":
            return f"BEF {base}"
        if precision == "depois_de":
            return f"AFT {base}"
        return base
    return ""


def _build_families(
    persons: dict[str, PersonRecord],
) -> tuple[list[tuple[str, str, str, list[str]]], dict[str, list[str]], dict[str, str]]:
    """Agrupa pares de genitores e conjuges em registros FAM."""
    # chave = (father_stem, mother_stem) ordenado para conjuges sem filho unico
    fam_members: dict[tuple[str, str], list[str]] = {}

    for p in sorted(persons.values(), key=lambda x: x.stem):
        if p.father_stem or p.mother_stem:
            key = (p.father_stem, p.mother_stem)
            fam_members.setdefault(key, []).append(p.stem)

    for p in sorted(persons.values(), key=lambda x: x.stem):
        for sp_stem in p.spouse_stems:
            if sp_stem not in persons:
                continue
            sp = persons[sp_stem]
            if p.sexo == "M" or sp.sexo == "F":
                husb, wife = p.stem, sp_stem
            elif sp.sexo == "M" or p.sexo == "F":
                husb, wife = sp_stem, p.stem
            else:
                husb, wife = sorted([p.stem, sp_stem])
            if (husb, wife) not in fam_members and (wife, husb) not in fam_members:
                fam_members[(husb, wife)] = []

    families: list[tuple[str, str, str, list[str]]] = []
    fams_by_person: dict[str, list[str]] = {s: [] for s in persons}
    famc_by_person: dict[str, str] = {}

    for idx, ((husb, wife), children) in enumerate(sorted(fam_members.items()), 1):
        fxref = f"@F{idx}@"
        families.append((fxref, husb, wife, sorted(set(children))))
        if husb in fams_by_person:
            fams_by_person[husb].append(fxref)
        if wife in fams_by_person:
            fams_by_person[wife].append(fxref)
        for ch in children:
            famc_by_person[ch] = fxref

    return families, fams_by_person, famc_by_person


def render_gedcom(graph: FamilyGraph, ocultar_vivos: bool = True) -> str:
    """Serializa o grafo familiar para string GEDCOM 5.5.1 UTF-8."""
    persons = graph.persons_by_stem
    xref_map: dict[str, str] = {}
    used_xrefs: set[str] = set()
    next_id = 1

    for stem in sorted(persons):
        candidate = persons[stem].gedcom_xref
        if candidate and re.match(r"^@I\d+@$", candidate) and candidate not in used_xrefs:
            xref_map[stem] = candidate
            used_xrefs.add(candidate)
        else:
            while f"@I{next_id}@" in used_xrefs:
                next_id += 1
            xref = f"@I{next_id}@"
            xref_map[stem] = xref
            used_xrefs.add(xref)
            next_id += 1

    families, fams_by_person, famc_by_person = _build_families(persons)

    lines: list[str] = [
        "0 HEAD",
        "1 SOUR genealogia-familia",
        "2 VERS 0.1.0",
        "1 GEDC",
        "2 VERS 5.5.1",
        "2 FORM LINEAGE-LINKED",
        "1 CHAR UTF-8",
    ]

    for stem in sorted(persons):
        p = persons[stem]
        ixref = xref_map[stem]
        lines.append(f"0 {ixref} INDI")

        if ocultar_vivos and p.vivo:
            surname = p.nome_completo.strip().split()[-1] if p.nome_completo.strip() else ""
            lines.append(f"1 NAME Privado /{surname}/" if surname else "1 NAME Privado //")
            if p.sexo in ("M", "F"):
                lines.append(f"1 SEX {p.sexo}")
            lines.append("1 NOTE Registro omitido por privacidade (pessoa viva)")
        else:
            lines.append(f"1 NAME {_format_gedcom_name(p.nome_completo)}")
            if p.sexo in ("M", "F"):
                lines.append(f"1 SEX {p.sexo}")
            b_date = _format_gedcom_date(p.born, p.born_precision, p.born_display)
            if b_date or p.born_place:
                lines.append("1 BIRT")
                if b_date:
                    lines.append(f"2 DATE {b_date}")
                if p.born_place:
                    lines.append(f"2 PLAC {p.born_place}")

            d_date = _format_gedcom_date(p.died, p.died_precision, p.died_display)
            if d_date or p.died_place:
                lines.append("1 DEAT")
                if d_date:
                    lines.append(f"2 DATE {d_date}")
                if p.died_place:
                    lines.append(f"2 PLAC {p.died_place}")

            if p.familysearch_id:
                lines.append(f"1 _FSFTID {p.familysearch_id}")

            lines.append(f"1 NOTE confianca={p.confianca}; fontes={len(p.fontes_stems)}")

        for fxref in fams_by_person.get(stem, []):
            lines.append(f"1 FAMS {fxref}")
        if stem in famc_by_person:
            lines.append(f"1 FAMC {famc_by_person[stem]}")

    for fxref, husb, wife, children in families:
        lines.append(f"0 {fxref} FAM")
        if husb in xref_map:
            lines.append(f"1 HUSB {xref_map[husb]}")
        if wife in xref_map:
            lines.append(f"1 WIFE {xref_map[wife]}")
        for ch in children:
            if ch in xref_map:
                lines.append(f"1 CHIL {xref_map[ch]}")

    lines.append("0 TRLR")
    return "\n".join(lines) + "\n"


def export_gedcom(
    graph: FamilyGraph,
    output_path: Path,
    ocultar_vivos: bool = True,
) -> Path:
    """Gera e salva arquivo GEDCOM 5.5.1 UTF-8."""
    content = render_gedcom(graph, ocultar_vivos=ocultar_vivos)
    atomic_write_text(output_path, content)
    return output_path
