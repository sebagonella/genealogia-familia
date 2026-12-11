"""Configuracao de familias, resolucao de caminhos do vault e normalizacao de texto."""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class FamiliaConfig:
    """Configuracao de um ramo familiar registrado localmente."""

    slug: str
    nome: str
    vault_dir: str
    drive_dir: str = ""
    sobrenomes_variacoes: tuple[str, ...] = ()
    paises_origem: tuple[str, ...] = ()


@dataclass(frozen=True)
class AppConfig:
    """Configuracao agregada de todas as familias locais."""

    familias: dict[str, FamiliaConfig] = field(default_factory=dict)


def normalizar_texto(texto: str) -> str:
    """Remove acentos e normaliza espacos em caixa baixa para comparacoes."""
    nfkd = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", sem_acento).strip().lower()


def slugify(texto: str) -> str:
    """Converte texto arbitrario em slug ASCII lowercase separado por hifens."""
    base = normalizar_texto(texto)
    limpo = re.sub(r"[^a-z0-9]+", "-", base).strip("-")
    return limpo or "sem-slug"


def resolver_vault(vault_opt: Path | None = None) -> Path | None:
    """Resolve o diretorio raiz do vault Obsidian a partir de parametro ou VAULT_ROOT."""
    if vault_opt is not None:
        return vault_opt.expanduser().resolve()
    env_vault = os.environ.get("VAULT_ROOT", "").strip()
    return Path(env_vault).expanduser().resolve() if env_vault else None


def exigir_vault(vault_opt: Path | None = None) -> Path:
    """Resolve o vault Obsidian e lanca erro claro se inexistente."""
    vault = resolver_vault(vault_opt)
    if vault is None or not vault.is_dir():
        msg = "Vault Obsidian nao encontrado. Exporte VAULT_ROOT ou passe --vault."
        raise FileNotFoundError(msg)
    return vault


def _tuple_str(raw: Any) -> tuple[str, ...]:
    if not isinstance(raw, list):
        return ()
    return tuple(str(item).strip() for item in raw if str(item).strip())


def carregar_config(config_path: Path) -> AppConfig:
    """Carrega configuracao das familias a partir de um arquivo YAML."""
    if not config_path.is_file():
        return AppConfig()
    bruto = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    if not isinstance(bruto, dict):
        return AppConfig()
    fams_raw = bruto.get("familias", {})
    if not isinstance(fams_raw, dict):
        return AppConfig()

    familias: dict[str, FamiliaConfig] = {}
    for raw_slug, val in fams_raw.items():
        if not isinstance(val, dict):
            continue
        slug = slugify(str(raw_slug))
        nome = str(val.get("nome", slug.title())).strip()
        vault_dir = str(val.get("vault_dir", f"30_AREAS/FAMILIA/{slug.upper()}/GENEALOGIA")).strip()
        drive_dir = str(val.get("drive_dir", "")).strip()
        familias[slug] = FamiliaConfig(
            slug=slug,
            nome=nome,
            vault_dir=vault_dir,
            drive_dir=drive_dir,
            sobrenomes_variacoes=_tuple_str(val.get("sobrenomes_variacoes")),
            paises_origem=_tuple_str(val.get("paises_origem")),
        )
    return AppConfig(familias=familias)


def obter_familia(
    cfg: AppConfig,
    slug: str,
    vault_path: Path | None = None,
) -> FamiliaConfig:
    """Retorna a configuracao da familia pelo slug ou infere caminho padrao no vault."""
    norm = slugify(slug)
    if norm in cfg.familias:
        return cfg.familias[norm]
    rel = f"30_AREAS/FAMILIA/{norm.upper()}/GENEALOGIA"
    if vault_path is not None and (vault_path / rel).is_dir():
        return FamiliaConfig(slug=norm, nome=f"Familia {norm.title()}", vault_dir=rel)
    msg = (
        f"Familia '{slug}' nao encontrada em config/familias.yaml "
        f"nem em '{rel}'."
    )
    raise KeyError(msg)
