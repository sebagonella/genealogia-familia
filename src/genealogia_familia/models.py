"""Modelos de notas Markdown, escrita atomica e normalizacao de datas historicas."""

from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml

from genealogia_familia.config import normalizar_texto

_MESES_MAP: dict[str, int] = {
    "jan": 1,
    "janeiro": 1,
    "fev": 2,
    "feb": 2,
    "fevereiro": 2,
    "mar": 3,
    "marco": 3,
    "abr": 4,
    "apr": 4,
    "abril": 4,
    "mai": 5,
    "may": 5,
    "maio": 5,
    "jun": 6,
    "junho": 6,
    "jul": 7,
    "julho": 7,
    "ago": 8,
    "aug": 8,
    "agosto": 8,
    "set": 9,
    "sep": 9,
    "sept": 9,
    "setembro": 9,
    "out": 10,
    "oct": 10,
    "outubro": 10,
    "nov": 11,
    "novembro": 11,
    "dez": 12,
    "dec": 12,
    "dezembro": 12,
}

_RE_WIKILINK = re.compile(r"^\[\[([^\]|]+)(?:\|[^\]]*)?\]\]$")
_RE_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_RE_ISO_YM = re.compile(r"^(\d{4})-(\d{2})$")
_RE_BR = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
_RE_BR_MY = re.compile(r"^(\d{1,2})/(\d{4})$")
_RE_GED_DMY = re.compile(r"^(\d{1,2})\s+([a-z]+)\s+(\d{4})$")
_RE_GED_MY = re.compile(r"^([a-z]+)\s+(?:de\s+)?(\d{4})$")
_RE_YEAR = re.compile(r"^(\d{4})$")


@dataclass
class NoteDoc:
    """Representa uma nota Markdown com frontmatter YAML e corpo textual."""

    path: Path
    frontmatter: dict[str, Any]
    body: str


def atomic_write_text(path: Path, content: str) -> None:
    """Grava arquivo de texto de forma atomica no mesmo diretorio."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def parse_markdown_note(path: Path) -> NoteDoc:
    """Le uma nota Markdown e extrai frontmatter YAML e corpo."""
    texto = path.read_text(encoding="utf-8", errors="replace")
    if not texto.startswith("---\n"):
        return NoteDoc(path=path, frontmatter={}, body=texto)
    end = texto.find("\n---", 3)
    if end == -1:
        return NoteDoc(path=path, frontmatter={}, body=texto)
    raw_yaml = texto[4:end]
    body = texto[end + 4 :].lstrip("\n")
    loaded = yaml.safe_load(raw_yaml)
    fm: dict[str, Any] = loaded if isinstance(loaded, dict) else {}
    return NoteDoc(path=path, frontmatter=fm, body=body)


def write_markdown_note(path: Path, frontmatter: dict[str, Any], body: str) -> None:
    """Serializa frontmatter YAML e corpo em nota Markdown com escrita atomica."""
    yaml_str = yaml.safe_dump(
        frontmatter,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=120,
    ).strip()
    body_clean = body.lstrip("\n").rstrip() + "\n"
    conteudo = f"---\n{yaml_str}\n---\n\n{body_clean}"
    atomic_write_text(path, conteudo)


def extract_wikilink_stem(raw: Any) -> str:
    """Extrai o basename/stem de um wikilink ou string de referencia."""
    if not isinstance(raw, str):
        return ""
    s = raw.strip().strip("\"'")
    if not s:
        return ""
    m = _RE_WIKILINK.match(s)
    alvo = m.group(1) if m else s
    if "/" in alvo:
        alvo = alvo.rsplit("/", 1)[-1]
    if alvo.lower().endswith(".md"):
        alvo = alvo[:-3]
    return alvo.strip()


def extract_wikilink_path(raw: Any) -> str:
    """Extrai o caminho interno relativo de um wikilink (sem alias nem colchetes)."""
    if not isinstance(raw, str):
        return ""
    s = raw.strip().strip("\"'")
    if not s:
        return ""
    m = _RE_WIKILINK.match(s)
    return m.group(1).strip() if m else ""


def extract_wikilink_list(raw: Any) -> list[str]:
    """Extrai lista de stems de um campo YAML string ou lista de wikilinks."""
    if isinstance(raw, str):
        stem = extract_wikilink_stem(raw)
        return [stem] if stem else []
    if isinstance(raw, list):
        out: list[str] = []
        for item in raw:
            stem = extract_wikilink_stem(item)
            if stem:
                out.append(stem)
        return out
    return []


def parse_iso_year(raw: Any) -> int | None:
    """Extrai ano inteiro (4 digitos) de string ou date YAML."""
    if isinstance(raw, date):
        return raw.year
    if not isinstance(raw, str):
        return None
    m = re.match(r"^\s*(\d{4})\b", raw)
    return int(m.group(1)) if m else None


def _parse_single_date(expr: str) -> tuple[str, str, str]:
    """Analisa uma data simples (ISO, BR, GEDCOM ou mes/ano) em (iso, exibicao, precisao)."""
    s = expr.strip()
    norm = normalizar_texto(s)
    if not norm:
        return "", "", "desconhecida"

    if m := _RE_ISO.match(norm):
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        iso = date(y, mo, d).isoformat()
        return iso, iso, "exata"

    if m := _RE_BR.match(norm):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        iso = date(y, mo, d).isoformat()
        return iso, iso, "exata"

    if m := _RE_ISO_YM.match(norm):
        y, mo = int(m.group(1)), int(m.group(2))
        iso = date(y, mo, 1).isoformat()
        return iso, f"{y:04d}-{mo:02d}", "mes"

    if m := _RE_BR_MY.match(norm):
        mo, y = int(m.group(1)), int(m.group(2))
        iso = date(y, mo, 1).isoformat()
        return iso, f"{y:04d}-{mo:02d}", "mes"

    if m := _RE_GED_DMY.match(norm):
        d, mon_txt, y = int(m.group(1)), m.group(2), int(m.group(3))
        mo_opt = _MESES_MAP.get(mon_txt)
        if mo_opt is not None:
            iso = date(y, mo_opt, d).isoformat()
            return iso, iso, "exata"

    if m := _RE_GED_MY.match(norm):
        mon_txt, y = m.group(1), int(m.group(2))
        mo_opt = _MESES_MAP.get(mon_txt)
        if mo_opt is not None:
            iso = date(y, mo_opt, 1).isoformat()
            return iso, f"{y:04d}-{mo_opt:02d}", "mes"

    if m := _RE_YEAR.match(norm):
        y = int(m.group(1))
        return f"{y:04d}-01-01", f"{y:04d}", "ano"

    return "", s, "desconhecida"


def _step_day_before(iso_str: str) -> str:
    try:
        dt = date.fromisoformat(iso_str)
        return (dt - timedelta(days=1)).isoformat()
    except ValueError:
        return iso_str


def normalize_historical_date(raw: str) -> tuple[str, str, str]:
    """Converte datas ISO, BR, GEDCOM ou expressoes PT-BR em (ordenacao, exibicao, precisao).

    Suporta formatos exatos e historicos imprecisos como ``ABT 1865``, ``BEF JUL 1943``,
    ``AFT 1904``, ``BET 22 JUL 1943 AND 25 JUL 1943``, ``antes de ...``, ``c. 1882``.
    """
    raw_clean = raw.strip()
    if not raw_clean:
        return "", "", "desconhecida"

    norm = normalizar_texto(raw_clean)

    # Intervalo GEDCOM: BET <d1> AND <d2>
    if m := re.match(r"^bet\s+(.+?)\s+and\s+(.+)$", norm):
        iso1, disp1, prec1 = _parse_single_date(m.group(1))
        _, disp2, _ = _parse_single_date(m.group(2))
        if iso1:
            return iso1, f"entre {disp1} e {disp2}", "intervalo"
        return "", raw_clean, "intervalo" if prec1 == "desconhecida" else prec1

    # Intervalo PT-BR: entre <d1> e <d2>
    if m := re.match(r"^entre\s+(.+?)\s+e\s+(.+)$", norm):
        iso1, disp1, _ = _parse_single_date(m.group(1))
        _, disp2, _ = _parse_single_date(m.group(2))
        if iso1:
            return iso1, f"entre {disp1} e {disp2}", "intervalo"
        return "", raw_clean, "intervalo"

    # Antes de / BEF
    for pat in (r"^bef\s+(.+)$", r"^antes\s+de\s+(.+)$"):
        if m := re.match(pat, norm):
            iso, disp, prec = _parse_single_date(m.group(1))
            if iso:
                anchor = _step_day_before(iso) if prec == "exata" else iso
                return anchor, f"antes de {disp}", "antes_de"
            return "", raw_clean, "antes_de"

    # Depois de / AFT
    for pat in (r"^aft\s+(.+)$", r"^depois\s+de\s+(.+)$", r"^apos\s+(.+)$"):
        if m := re.match(pat, norm):
            iso, disp, _ = _parse_single_date(m.group(1))
            if iso:
                return iso, f"depois de {disp}", "depois_de"
            return "", raw_clean, "depois_de"

    # Estimada / EST / CAL
    for pat in (r"^est\s+(.+)$", r"^cal\s+(.+)$"):
        if m := re.match(pat, norm):
            iso, disp, _ = _parse_single_date(m.group(1))
            if iso:
                return iso, f"c. {disp}", "estimada"
            return "", raw_clean, "estimada"

    # Aproximada / ABT / c. / circa
    for pat in (r"^abt\s+(.+)$", r"^c\.\s*(.+)$", r"^circa\s+(.+)$", r"^aprox\.?\s+(.+)$"):
        if m := re.match(pat, norm):
            iso, disp, _ = _parse_single_date(m.group(1))
            if iso:
                return iso, f"c. {disp}", "aproximada"
            return "", raw_clean, "aproximada"

    return _parse_single_date(raw_clean)
