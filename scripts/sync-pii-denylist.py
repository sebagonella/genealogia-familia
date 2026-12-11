#!/usr/bin/env python3
"""Gera .work/pii-denylist.txt localmente a partir das fichas do vault (nunca versionar)."""

from __future__ import annotations

import argparse
import os
import re
import unicodedata
from pathlib import Path

import yaml

_STOPWORDS: set[str] = {
    "almeida",
    "alves",
    "ana",
    "anno",
    "anos",
    "antes",
    "antiga",
    "antigo",
    "antonio",
    "araujo",
    "arquivado",
    "arvore",
    "avo",
    "bahia",
    "baptista",
    "batista",
    "beatriz",
    "brasil",
    "brasilia",
    "busca",
    "buscas",
    "carlos",
    "casa",
    "casada",
    "casado",
    "castro",
    "ceara",
    "clara",
    "com",
    "como",
    "comprovado",
    "conjuge",
    "costa",
    "cruz",
    "cunhada",
    "cunhado",
    "dado",
    "dados",
    "das",
    "declarante",
    "depois",
    "desconhecida",
    "desconhecido",
    "dos",
    "entre",
    "evento",
    "eventos",
    "exemplo",
    "familia",
    "familiares",
    "ferreira",
    "ficha",
    "fichas",
    "filha",
    "filho",
    "folha",
    "fonte",
    "fontes",
    "francisco",
    "freitas",
    "genova",
    "genro",
    "gerais",
    "goias",
    "hipotese",
    "homonimo",
    "irma",
    "irmao",
    "italia",
    "janeiro",
    "joao",
    "jose",
    "julia",
    "junior",
    "leao",
    "lima",
    "linha",
    "livro",
    "local",
    "lucas",
    "luis",
    "luiz",
    "madrinha",
    "mae",
    "maranhao",
    "marcos",
    "maria",
    "marques",
    "melo",
    "mello",
    "milano",
    "minas",
    "morador",
    "moradora",
    "nascimento",
    "natural",
    "neta",
    "neto",
    "niteroi",
    "nome",
    "nora",
    "nota",
    "notas",
    "nova",
    "novo",
    "oliveira",
    "outra",
    "outro",
    "padrinho",
    "pai",
    "pais",
    "para",
    "parana",
    "paulo",
    "pedro",
    "perfil",
    "pernambuco",
    "pessoa",
    "petropolis",
    "pinto",
    "por",
    "portugal",
    "prima",
    "primo",
    "provavel",
    "registro",
    "registros",
    "residente",
    "revisar",
    "rio",
    "rocha",
    "rodrigues",
    "roma",
    "rosa",
    "santa",
    "santo",
    "santos",
    "sao",
    "saopaulo",
    "sem",
    "silva",
    "sob",
    "sobre",
    "sobrinha",
    "sobrinho",
    "sogra",
    "sogro",
    "solteira",
    "solteiro",
    "sousa",
    "souza",
    "tempo",
    "termo",
    "test",
    "teste",
    "testemunha",
    "tia",
    "tio",
    "torino",
    "vigente",
    "viuva",
    "viuvo",
}


def _norm(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    ascii_txt = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", ascii_txt).strip().lower()


def _parse_frontmatter(path: Path) -> dict[str, object]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    if not raw.startswith("---\n"):
        return {}
    end = raw.find("\n---", 3)
    if end == -1:
        return {}
    loaded = yaml.safe_load(raw[4:end])
    return loaded if isinstance(loaded, dict) else {}


def _read_lines(path: Path | None) -> list[str]:
    if path is None or not path.is_file():
        return []
    out: list[str] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if s and not s.startswith("#"):
            out.append(s)
    return out


def _add_name_variants(name: str, terms: set[str], allow_norm: set[str]) -> None:
    cleaned = re.sub(r"\([^)]*\)", " ", name)
    cleaned = re.sub(r"[—–\-]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return
    full_norm = _norm(cleaned)
    words_norm = [w for w in re.findall(r"[a-z0-9]+", full_norm)]
    if len(words_norm) >= 2 and full_norm not in allow_norm and full_norm not in _STOPWORDS:
        terms.add(full_norm)
    for tok in words_norm:
        if len(tok) >= 4 and tok not in _STOPWORDS and tok not in allow_norm and not tok.isdigit():
            terms.add(tok)


def build_denylist(
    *,
    vault_root: Path | None,
    config_path: Path | None,
    extra_path: Path | None,
    allowlist_path: Path | None,
) -> list[str]:
    """Coleta nomes/termos sensiveis para bloquear no Git sem expor dados no repo."""
    allow_norm = {_norm(x) for x in _read_lines(allowlist_path)}
    terms: set[str] = set()

    if vault_root is not None and vault_root.is_dir():
        v_name = _norm(vault_root.name)
        if len(v_name) >= 4 and v_name not in _STOPWORDS and v_name not in allow_norm and v_name != "vault":
            terms.add(v_name)
        fam_root = vault_root / "30_AREAS" / "FAMILIA"
        if fam_root.is_dir():
            for md in sorted(fam_root.glob("*/GENEALOGIA/PESSOAS/*.md")):
                fm = _parse_frontmatter(md)
                for key in ("nome_completo", "nome_nascimento"):
                    val = fm.get(key)
                    if isinstance(val, str):
                        _add_name_variants(val, terms, allow_norm)
                aliases = fm.get("aliases")
                if isinstance(aliases, list):
                    for item in aliases:
                        if isinstance(item, str):
                            _add_name_variants(item, terms, allow_norm)

    if config_path is not None and config_path.is_file():
        cfg = yaml.safe_load(config_path.read_text(encoding="utf-8", errors="replace")) or {}
        if isinstance(cfg, dict) and isinstance(cfg.get("familias"), dict):
            for slug, fcfg in cfg["familias"].items():
                s_norm = _norm(str(slug))
                if len(s_norm) >= 4 and s_norm not in _STOPWORDS and s_norm not in allow_norm:
                    terms.add(s_norm)
                if isinstance(fcfg, dict):
                    nome = str(fcfg.get("nome", ""))
                    _add_name_variants(nome, terms, allow_norm)
                    vars_raw = fcfg.get("sobrenomes_variacoes")
                    if isinstance(vars_raw, list):
                        for v in vars_raw:
                            _add_name_variants(str(v), terms, allow_norm)

    for extra in _read_lines(extra_path):
        e_norm = _norm(extra)
        if e_norm and e_norm not in allow_norm:
            terms.add(e_norm)

    home_user = _norm(Path.home().name)
    if len(home_user) >= 4 and home_user not in _STOPWORDS and home_user not in allow_norm:
        terms.add(home_user)

    return sorted(terms)


def main() -> int:
    parser = argparse.ArgumentParser(description="Gera .work/pii-denylist.txt local a partir do vault.")
    parser.add_argument("--vault", type=Path, default=None, help="Raiz do vault (default: $VAULT_ROOT).")
    parser.add_argument("--config", type=Path, default=Path("config/familias.yaml"))
    parser.add_argument("--extra", type=Path, default=Path(".work/pii-extra.txt"))
    parser.add_argument("--allowlist", type=Path, default=Path(".work/pii-allowlist.txt"))
    parser.add_argument("--output", type=Path, default=Path(".work/pii-denylist.txt"))
    args = parser.parse_args()

    vault_path: Path | None = args.vault
    if vault_path is None:
        env_v = os.environ.get("VAULT_ROOT", "").strip()
        if env_v:
            vault_path = Path(env_v).expanduser().resolve()

    terms = build_denylist(
        vault_root=vault_path,
        config_path=args.config,
        extra_path=args.extra,
        allowlist_path=args.allowlist,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    header = "# Gerado automaticamente por scripts/sync-pii-denylist.py (gitignored)\n"
    args.output.write_text(header + "\n".join(terms) + ("\n" if terms else ""), encoding="utf-8")
    print(f"OK: {len(terms)} termo(s) gravado(s) em {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
