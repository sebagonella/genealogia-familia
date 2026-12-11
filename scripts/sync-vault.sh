#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VAULT="${VAULT_ROOT:-}"
if [[ -z "$VAULT" ]]; then
  echo "Erro: VAULT_ROOT nao definido no ambiente." >&2
  exit 2
fi
if [[ ! -d "$VAULT" ]]; then
  echo "Erro: diretorio do vault nao encontrado: $VAULT" >&2
  exit 2
fi

MODE="dry-run"
for arg in "$@"; do
  case "$arg" in
    --apply) MODE="apply" ;;
    --dry-run) MODE="dry-run" ;;
    -h|--help)
      echo "Uso: $0 [--dry-run | --apply]"
      exit 0
      ;;
    *)
      echo "Argumento desconhecido: $arg" >&2
      exit 2
      ;;
  esac
done

python3 - "$REPO_ROOT" "$VAULT" "$MODE" <<'PY'
import hashlib
import os
import sys
import tempfile
from pathlib import Path

repo_root = Path(sys.argv[1])
vault_root = Path(sys.argv[2])
mode = sys.argv[3]


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def render_template_for_vault(src: Path) -> str:
    raw = src.read_text(encoding="utf-8")
    header = f"<!-- AUTO-GERADO de genealogia-familia/templates/{src.name} — editar na origem -->"
    if raw.startswith("---\n"):
        end = raw.find("\n---\n", 3)
        if end != -1:
            fm_part = raw[: end + 5]
            rest = raw[end + 5 :].lstrip("\n")
            return f"{fm_part}{header}\n\n{rest}"
    return f"{header}\n\n{raw}"


def render_view_for_vault(src: Path, view_name: str) -> str:
    raw = src.read_text(encoding="utf-8")
    header = (
        f"// AUTO-GERADO de genealogia-familia/views/genealogia/{view_name}/view.js "
        "— editar na origem"
    )
    return f"{header}\n{raw}"


targets: list[tuple[Path, str, str]] = []

tpl_dst_dir = vault_root / "00_SISTEMA" / "01_TEMPLATES" / "GENEALOGIA"
for tpl in sorted((repo_root / "templates").glob("*.md")):
    expected = render_template_for_vault(tpl)
    dst = tpl_dst_dir / tpl.name
    targets.append((dst, expected, f"templates/{tpl.name}"))

views_dst_dir = vault_root / "00_SISTEMA" / "05_VIEWS" / "genealogia"
for view_file in sorted((repo_root / "views" / "genealogia").glob("*/view.js")):
    view_name = view_file.parent.name
    expected = render_view_for_vault(view_file, view_name)
    dst = views_dst_dir / view_name / "view.js"
    targets.append((dst, expected, f"views/genealogia/{view_name}/view.js"))

drift_count = 0
updated_count = 0

print(f"# sync-vault ({mode}) — {len(targets)} artefato(s)")
for dst, expected, label in targets:
    rel_dst = dst.relative_to(vault_root).as_posix()
    if dst.is_file():
        current = dst.read_text(encoding="utf-8", errors="replace")
        if sha256_text(current) == sha256_text(expected):
            print(f"  [OK] {label} -> {rel_dst} (em dia)")
            continue
    if mode == "apply":
        atomic_write(dst, expected)
        updated_count += 1
        print(f"  [ATUALIZADO] {label} -> {rel_dst}")
    else:
        drift_count += 1
        estado = "divergente" if dst.exists() else "ausente"
        print(f"  [DRIFT:{estado}] {label} -> {rel_dst}")

if mode == "dry-run" and drift_count > 0:
    print(f"\nDetectado(s) {drift_count} arquivo(s) com drift. Rode com --apply para sincronizar.")
    sys.exit(1)

print(f"\nConcluido: {updated_count} atualizado(s), {drift_count} drift(s).")
PY
