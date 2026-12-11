"""Cache deterministico por SHA-256 para evitar reprocessamento de documentos."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from genealogia_familia.models import atomic_write_text


def sha256_file(path: Path) -> str:
    """Calcula SHA-256 em streaming para arquivos de qualquer tamanho."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


class IngestCache:
    """Armazena resultados indexados por ``<sha256>:<op_key>`` em JSON."""

    def __init__(self, cache_path: Path) -> None:
        self.cache_path = cache_path
        self._data: dict[str, dict[str, Any]] = self._load()

    def _load(self) -> dict[str, dict[str, Any]]:
        if not self.cache_path.is_file():
            return {}
        try:
            raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        entries = raw.get("entries") if isinstance(raw, dict) else None
        if not isinstance(entries, dict):
            return {}
        return {
            str(k): v
            for k, v in entries.items()
            if isinstance(k, str) and isinstance(v, dict)
        }

    def get(self, sha256: str, op_key: str) -> dict[str, Any] | None:
        """Retorna entrada em cache se existir."""
        entry = self._data.get(f"{sha256}:{op_key}")
        return dict(entry) if entry is not None else None

    def put(self, sha256: str, op_key: str, payload: dict[str, Any]) -> None:
        """Grava entrada no cache com escrita atomica."""
        self._data[f"{sha256}:{op_key}"] = dict(payload)
        serialized = json.dumps(
            {"version": 1, "entries": self._data},
            indent=2,
            ensure_ascii=False,
        )
        atomic_write_text(self.cache_path, serialized + "\n")
