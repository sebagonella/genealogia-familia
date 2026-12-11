"""Parser puro Python para arquivos GEDCOM 5.5.1."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

_RE_LINE = re.compile(r"^\s*(\d+)\s+(?:(@[^@]+@)\s+)?([A-Za-z0-9_]+)(?:\s(.*))?$")


@dataclass
class GedcomPerson:
    """Individuo extraido de um registro INDI GEDCOM."""

    xref: str
    name: str = ""
    sex: str = ""
    birth_raw: str = ""
    birth_place: str = ""
    death_raw: str = ""
    death_place: str = ""
    is_deceased: bool = False
    former_names: list[str] = field(default_factory=list)
    chr_raw: str = ""
    chr_place: str = ""
    occupation: str = ""
    familysearch_id: str = ""
    external_uid: str = ""
    famc: str = ""
    fams: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class GedcomFamily:
    """Nucleo familiar extraido de um registro FAM GEDCOM."""

    xref: str
    husb: str = ""
    wife: str = ""
    children: list[str] = field(default_factory=list)
    marriage_raw: str = ""
    marriage_place: str = ""


@dataclass
class GedcomDocument:
    """Documento GEDCOM completo com individuos e familias."""

    persons: dict[str, GedcomPerson] = field(default_factory=dict)
    families: dict[str, GedcomFamily] = field(default_factory=dict)


def _clean_gedcom_name(raw: str) -> str:
    return re.sub(r"\s+", " ", raw.replace("/", " ")).strip()


def parse_gedcom_text(content: str) -> GedcomDocument:
    """Faz o parsing de texto GEDCOM 5.5.1 em GedcomDocument."""
    doc = GedcomDocument()
    current_type = ""
    current_person: GedcomPerson | None = None
    current_family: GedcomFamily | None = None
    ctx_level1 = ""

    for raw_line in content.splitlines():
        line = raw_line.lstrip("\ufeff").rstrip("\r\n")
        if not line.strip():
            continue
        m = _RE_LINE.match(line)
        if not m:
            continue

        level = int(m.group(1))
        xref = (m.group(2) or "").strip()
        tag = m.group(3).upper()
        val = (m.group(4) or "").strip()

        if level == 0:
            ctx_level1 = ""
            current_person = None
            current_family = None
            current_type = tag if xref else ""
            if tag == "INDI" and xref:
                current_person = GedcomPerson(xref=xref)
                doc.persons[xref] = current_person
            elif tag == "FAM" and xref:
                current_family = GedcomFamily(xref=xref)
                doc.families[xref] = current_family
            continue

        if current_type == "INDI" and current_person is not None:
            if level == 1:
                ctx_level1 = tag
                if tag == "NAME" and not current_person.name:
                    current_person.name = _clean_gedcom_name(val)
                elif tag == "SEX":
                    current_person.sex = val.upper()[:1]
                elif tag == "DEAT":
                    current_person.is_deceased = True
                elif tag == "OCCU" and val and not current_person.occupation:
                    current_person.occupation = val
                elif tag == "_FSFTID":
                    current_person.familysearch_id = val
                elif tag in ("_UID", "RIN", "AFN") and not current_person.external_uid:
                    current_person.external_uid = val
                elif tag == "FAMC" and val:
                    current_person.famc = val
                elif tag == "FAMS" and val:
                    current_person.fams.append(val)
                elif tag == "NOTE" and val:
                    current_person.notes.append(val)
            elif level == 2:
                if ctx_level1 == "BIRT":
                    if tag == "DATE":
                        current_person.birth_raw = val
                    elif tag == "PLAC":
                        current_person.birth_place = val
                elif ctx_level1 == "DEAT":
                    current_person.is_deceased = True
                    if tag == "DATE":
                        current_person.death_raw = val
                    elif tag == "PLAC":
                        current_person.death_place = val
                elif ctx_level1 == "CHR":
                    if tag == "DATE":
                        current_person.chr_raw = val
                    elif tag == "PLAC":
                        current_person.chr_place = val
                    elif tag == "NOTE" and val:
                        current_person.notes.append(f"Batismo: {val}")
                elif ctx_level1 == "OCCU":
                    if tag == "NOTE" and val and not current_person.occupation:
                        current_person.occupation = val
                elif ctx_level1 == "NOTE":
                    if tag == "CONT" and current_person.notes:
                        current_person.notes[-1] = f"{current_person.notes[-1]}\n{val}"
                    elif tag == "CONC" and current_person.notes:
                        current_person.notes[-1] = f"{current_person.notes[-1]}{val}"
                elif ctx_level1 == "NAME":
                    if tag == "GIVN" and not current_person.name:
                        current_person.name = val
                    elif tag in ("_FORMERNAME", "_AKA", "_RNAME") and val:
                        cleaned = _clean_gedcom_name(val)
                        if (
                            cleaned
                            and cleaned != current_person.name
                            and cleaned not in current_person.former_names
                        ):
                            current_person.former_names.append(cleaned)

        elif current_type == "FAM" and current_family is not None:
            if level == 1:
                ctx_level1 = tag
                if tag == "HUSB" and val:
                    current_family.husb = val
                elif tag == "WIFE" and val:
                    current_family.wife = val
                elif tag == "CHIL" and val:
                    current_family.children.append(val)
            elif level == 2 and ctx_level1 == "MARR":
                if tag == "DATE":
                    current_family.marriage_raw = val
                elif tag == "PLAC":
                    current_family.marriage_place = val

    return doc


def parse_gedcom(path: Path) -> GedcomDocument:
    """Le um arquivo .ged e retorna GedcomDocument."""
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    return parse_gedcom_text(raw)
