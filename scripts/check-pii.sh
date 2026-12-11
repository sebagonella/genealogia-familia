#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DENYLIST="${REPO_ROOT}/.work/pii-denylist.txt"
MODE="worktree"
COMMIT_RANGE=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --worktree|--staged|--commits|--all)
      MODE="${1#--}"
      shift
      if [[ "$MODE" == "commits" && $# -gt 0 && "$1" != --* ]]; then
        COMMIT_RANGE="$1"
        shift
      fi
      ;;
    --denylist=*)
      DENYLIST="${1#*=}"
      shift
      ;;
    -h|--help)
      echo "Uso: $0 [--worktree|--staged|--commits [range]|--all] [--denylist=/caminho/arquivo.txt]"
      exit 0
      ;;
    *)
      echo "Argumento desconhecido: $1" >&2
      exit 2
      ;;
  esac
done

cd "$REPO_ROOT"

python3 - "$REPO_ROOT" "$MODE" "$COMMIT_RANGE" "$DENYLIST" <<'PY'
from __future__ import annotations

import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

repo_root = Path(sys.argv[1])
mode = sys.argv[2]
commit_range = sys.argv[3]
denylist_path = Path(sys.argv[4])

FORBIDDEN_EXT_RE = re.compile(
    r"\.(pdf|jpe?g|png|tiff?|webp|ged|gedcom|gramps|gpkg|zip|tar\.gz|docx?|xlsx?|csv|kmz|db|sqlite3?|canvas|bak|ini)$",
    re.IGNORECASE,
)
FORBIDDEN_EXACT = {"config/familias.yaml", "CLAUDE.local.md", ".claude/CLAUDE.local.md", ".claude/CLAUDE.md"}
MAX_BYTES = 204800

PATH_RE = re.compile(
    r"(?:/home/[A-Za-z0-9._-]+/|/Users/[A-Za-z0-9._-]+/|[A-Za-z]:\\Users\\[A-Za-z0-9._-]+\\)"
)
PRIVATE_SYNC_RE = re.compile(
    r"(?:" + "insync" + "-gdrive" + r"|" + "02_SYNC" + "-ALIVE" + r")",
    re.IGNORECASE,
)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
SAFE_EMAIL_DOMAINS = {"example.com", "example.org", "users.noreply.github.com"}
PERSONAL_EMAIL_RE = re.compile(
    r"@(?:gmail|googlemail|hotmail|outlook|live|msn|yahoo|ymail|icloud|me|uol|bol|terra|globo|protonmail)\.|@proton\.me$",
    re.IGNORECASE,
)
CPF_RE = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
DRIVE_URL_RE = re.compile(r"drive\.google\.com/(?:file/d|drive/folders)/[A-Za-z0-9_-]{15,}")
SECRET_RE = re.compile(
    r"(?:ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AIza[0-9A-Za-z_-]{35}|"
    r"sk-[A-Za-z0-9]{20,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)"
)


def _norm(txt: str) -> str:
    nfkd = unicodedata.normalize("NFKD", txt)
    ascii_txt = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return ascii_txt.lower()


def _git_lines(*args: str) -> list[str]:
    res = subprocess.run(
        ["git", *args],
        cwd=repo_root,
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )
    if res.returncode != 0:
        return []
    return [ln for ln in res.stdout.splitlines() if ln.strip()]


def _load_denylist() -> list[tuple[str, re.Pattern[str]]]:
    if not denylist_path.is_file():
        return []
    patterns: list[tuple[str, re.Pattern[str]]] = []
    for raw in denylist_path.read_text(encoding="utf-8", errors="replace").splitlines():
        term = raw.strip()
        if not term or term.startswith("#"):
            continue
        t_norm = _norm(term)
        pat = re.compile(r"(?<!\w)" + re.escape(t_norm) + r"(?!\w)")
        patterns.append((t_norm, pat))
    return patterns


DENYLIST = _load_denylist()
errors: list[str] = []


def _check_filename(rel: str, size: int | None) -> None:
    norm_rel = rel.lstrip("./")
    if norm_rel in FORBIDDEN_EXACT or (
        (norm_rel == ".env" or norm_rel.startswith(".env.")) and norm_rel != ".env.example"
    ):
        errors.append(f"[CONFIG_PROIBIDA] Arquivo local/privado versionado/staged: {norm_rel}")
        return
    if FORBIDDEN_EXT_RE.search(norm_rel) and not norm_rel.startswith("tests/fixtures/"):
        errors.append(f"[BINARIO_PROIBIDO] Extensao bloqueada no Git: {norm_rel}")
        return
    if size is not None and size > MAX_BYTES and norm_rel != "uv.lock":
        errors.append(f"[TAMANHO] Arquivo > 200 KiB ({size} B): {norm_rel}")


def _strip_allowed_denylist_context(line: str) -> str:
    # Permite URLs do repositorio GitHub e linhas de copyright sem liberar o termo no resto do codigo
    cleaned = re.sub(r"https?://github\.com/[^\s)>\]\"']+", " ", line)
    cleaned = re.sub(r"Copyright\s*\(c\)\s*\d{4}[^\n]*", " ", cleaned, flags=re.IGNORECASE)
    return cleaned


def _scan_text_line(location: str, rel: str, line: str) -> None:
    if rel == "uv.lock":
        return
    home_lbl = _strip_allowed_denylist_context(line)
    if PATH_RE.search(line):
        errors.append(f"[CAMINHO_LOCAL] {location}")
    if PRIVATE_SYNC_RE.search(home_lbl):
        errors.append(f"[VAULT_PRIVADO] {location}")
    for m in EMAIL_RE.finditer(line):
        domain = m.group(1).lower()
        if domain not in SAFE_EMAIL_DOMAINS:
            errors.append(f"[EMAIL_PESSOAL] {location} ({domain})")
    if CPF_RE.search(line):
        errors.append(f"[CPF] {location}")
    if DRIVE_URL_RE.search(line):
        errors.append(f"[DRIVE_URL] {location}")
    if SECRET_RE.search(line):
        errors.append(f"[SEGREDO] {location}")

    if DENYLIST and rel != "LICENSE":
        line_norm = _norm(_strip_allowed_denylist_context(line))
        for term, pat in DENYLIST:
            if pat.search(line_norm):
                errors.append(f"[DENYLIST:{term}] {location}")


def _audit_worktree(*, staged_only: bool) -> None:
    if staged_only:
        files = _git_lines("diff", "--cached", "--name-only", "--diff-filter=ACMR")
    else:
        tracked = set(_git_lines("ls-files"))
        staged = set(_git_lines("diff", "--cached", "--name-only", "--diff-filter=ACMR"))
        files = sorted(tracked | staged)

    for rel in files:
        if staged_only:
            sz_proc = subprocess.run(
                ["git", "cat-file", "-s", f":{rel}"],
                cwd=repo_root,
                capture_output=True,
                text=True,
                check=False,
            )
            size = int(sz_proc.stdout.strip()) if sz_proc.returncode == 0 and sz_proc.stdout.strip().isdigit() else None
            _check_filename(rel, size)
            if rel == "uv.lock":
                continue
            blob = subprocess.run(
                ["git", "show", f":{rel}"],
                cwd=repo_root,
                capture_output=True,
                check=False,
            )
            if blob.returncode != 0 or b"\x00" in blob.stdout:
                continue
            text = blob.stdout.decode("utf-8", errors="replace")
        else:
            p = repo_root / rel
            size = p.stat().st_size if p.is_file() else None
            _check_filename(rel, size)
            if rel == "uv.lock" or not p.is_file():
                continue
            raw = p.read_bytes()
            if b"\x00" in raw:
                continue
            text = raw.decode("utf-8", errors="replace")

        for idx, line in enumerate(text.splitlines(), 1):
            _scan_text_line(f"{rel}:{idx}", rel, line)


def _audit_git_user_email(*, require_configured: bool = True) -> None:
    proc = subprocess.run(
        ["git", "config", "user.email"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    email = proc.stdout.strip()
    if proc.returncode != 0 or not email:
        if require_configured:
            errors.append("[GIT_EMAIL] git config user.email nao configurado neste repositorio.")
    elif PERSONAL_EMAIL_RE.search(email):
        errors.append(
            f"[GIT_EMAIL] E-mail pessoal bloqueado em git config user.email ({email}). "
            "Use um endereco @users.noreply.github.com."
        )


def _resolve_commit_args() -> list[str]:
    if commit_range:
        return [commit_range]
    if mode == "all":
        return ["--branches", "--tags", "HEAD"]
    has_head = subprocess.run(
        ["git", "rev-parse", "--verify", "HEAD"], cwd=repo_root, capture_output=True
    ).returncode == 0
    if not has_head:
        return []
    has_up = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"],
        cwd=repo_root,
        capture_output=True,
    ).returncode == 0
    return ["@{u}..HEAD"] if has_up else ["--all"]


def _audit_commits() -> None:
    rev_args = _resolve_commit_args()
    if not rev_args:
        return
    commits = _git_lines("rev-list", *rev_args)
    if not commits:
        return

    meta = subprocess.run(
        ["git", "log", "--format=%H\t%ae\t%ce\t%s%n%b\x1e", *rev_args],
        cwd=repo_root,
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )
    for rec in meta.stdout.split("\x1e"):
        rec = rec.strip("\n")
        if not rec.strip():
            continue
        first_nl = rec.find("\n")
        header = rec if first_nl == -1 else rec[:first_nl]
        msg_body = "" if first_nl == -1 else rec[first_nl + 1 :]
        parts = header.split("\t", 3)
        if len(parts) < 4:
            continue
        sha, ae, ce, subj = parts
        short = sha[:8]
        for role, em in (("Author", ae), ("Committer", ce)):
            if PERSONAL_EMAIL_RE.search(em):
                errors.append(f"[COMMIT_EMAIL] {short} {role} usa e-mail pessoal ({em}).")
        for line in (subj + "\n" + msg_body).splitlines():
            _scan_text_line(f"commit:{short}:msg", "", line)

    # Auditar diffs adicionados nos commits do range
    diff_proc = subprocess.run(
        ["git", "log", "-p", "--no-renames", *rev_args, "--", ".", ":(exclude)uv.lock"],
        cwd=repo_root,
        capture_output=True,
        check=False,
    )
    cur_commit = "?"
    cur_file = ""
    for raw_line in diff_proc.stdout.decode("utf-8", errors="replace").splitlines():
        if raw_line.startswith("commit "):
            cur_commit = raw_line.split()[1][:8]
        elif raw_line.startswith("+++ b/"):
            cur_file = raw_line[6:]
            _check_filename(cur_file, None)
        elif raw_line.startswith("+") and not raw_line.startswith("+++"):
            _scan_text_line(f"commit:{cur_commit}:{cur_file}", cur_file, raw_line[1:])


is_ci = (
    os.environ.get("CI", "").strip().lower() in {"1", "true", "yes"}
    or os.environ.get("GITHUB_ACTIONS", "").strip().lower() == "true"
)

if mode == "worktree":
    _audit_worktree(staged_only=False)
elif mode == "staged":
    _audit_git_user_email(require_configured=True)
    _audit_worktree(staged_only=True)
elif mode == "commits":
    _audit_commits()
elif mode == "all":
    _audit_git_user_email(require_configured=not is_ci)
    _audit_worktree(staged_only=False)
    _audit_commits()

if errors:
    unique_errors = list(dict.fromkeys(errors))
    for err in unique_errors[:40]:
        print(f"ERRO {err}", file=sys.stderr)
    if len(unique_errors) > 40:
        print(f"... e mais {len(unique_errors) - 40} ocorrencia(s).", file=sys.stderr)
    sys.exit(1)

deny_msg = f"denylist={denylist_path}" if denylist_path.is_file() else "sem denylist local"
print(f"OK [{mode}]: 0 binarios proibidos, 0 config real, 0 PII/caminhos/segredos ({deny_msg}).")
PY
