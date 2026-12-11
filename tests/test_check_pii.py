"""Testes da auditoria automatica de PII, hooks e gerador de denylist (100% sintetico)."""

import os
import subprocess
from pathlib import Path

from genealogia_familia.models import write_markdown_note

REPO_ROOT = Path(__file__).resolve().parent.parent
CHECK_PII = REPO_ROOT / "scripts" / "check-pii.sh"
SYNC_DENYLIST = REPO_ROOT / "scripts" / "sync-pii-denylist.py"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


def _init_mini_repo(tmp_path: Path, email: str) -> Path:
    repo = tmp_path / "mini-repo"
    repo.mkdir()
    assert _git(repo, "init", "-b", "main").returncode == 0
    assert _git(repo, "config", "user.name", "Pessoa Teste").returncode == 0
    assert _git(repo, "config", "user.email", email).returncode == 0
    return repo


def test_check_pii_blocks_sensitive_patterns_and_personal_email(tmp_path: Path) -> None:
    safe_email = "123456+tester" + "@" + "users.noreply.github.com"
    repo = _init_mini_repo(tmp_path, safe_email)
    (repo / "src").mkdir()
    (repo / "src" / "app.py").write_text("def ok() -> int:\n    return 1\n", encoding="utf-8")
    assert _git(repo, "add", "src/app.py").returncode == 0

    # Copiar script dentro do repo temporario para testar em isolamento
    (repo / "scripts").mkdir()
    (repo / "scripts" / "check-pii.sh").write_text(
        CHECK_PII.read_text(encoding="utf-8"), encoding="utf-8"
    )
    assert _git(repo, "add", "scripts/check-pii.sh").returncode == 0

    res_ok = subprocess.run(
        ["bash", str(repo / "scripts" / "check-pii.sh"), "--staged"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_ok.returncode == 0, res_ok.stderr
    assert _git(repo, "commit", "-m", "chore: inicial").returncode == 0

    # 1. Bloquear caminho absoluto de maquina
    bad_home = "/ho" + "me/alguem/arquivo.txt"
    (repo / "src" / "leak.py").write_text(f"CAM = '{bad_home}'\n", encoding="utf-8")
    assert _git(repo, "add", "src/leak.py").returncode == 0
    res_home = subprocess.run(
        ["bash", str(repo / "scripts" / "check-pii.sh"), "--staged"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_home.returncode != 0
    assert "CAMINHO_LOCAL" in res_home.stderr

    # 2. Bloquear e-mail pessoal no conteudo e CPF
    bad_email = "usu" + "ario@" + "gma" + "il.com"
    bad_cpf = "123." + "456." + "789-00"
    (repo / "src" / "leak.py").write_text(
        f"E = '{bad_email}'\nC = '{bad_cpf}'\n", encoding="utf-8"
    )
    assert _git(repo, "add", "src/leak.py").returncode == 0
    res_email = subprocess.run(
        ["bash", str(repo / "scripts" / "check-pii.sh"), "--staged"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_email.returncode != 0
    assert "EMAIL_PESSOAL" in res_email.stderr
    assert "CPF" in res_email.stderr

    # 3. Limpar leak.py e testar bloqueio por git config user.email pessoal
    (repo / "src" / "leak.py").unlink()
    assert _git(repo, "reset", "--", "src/leak.py").returncode == 0
    assert _git(repo, "config", "user.email", bad_email).returncode == 0
    res_cfg = subprocess.run(
        ["bash", str(repo / "scripts" / "check-pii.sh"), "--staged"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_cfg.returncode != 0
    assert "GIT_EMAIL" in res_cfg.stderr

    # 4. Commit com autor Gmail deve falhar em --commits
    (repo / "src" / "app.py").write_text("def ok() -> int:\n    return 2\n", encoding="utf-8")
    assert _git(repo, "add", "src/app.py").returncode == 0
    assert _git(repo, "commit", "-m", "feat: muda retorno").returncode == 0
    res_hist = subprocess.run(
        ["bash", str(repo / "scripts" / "check-pii.sh"), "--commits"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_hist.returncode != 0
    assert "COMMIT_EMAIL" in res_hist.stderr


def test_check_pii_blocks_denylist_in_staged_and_commits(tmp_path: Path) -> None:
    safe_email = "123456+tester" + "@" + "users.noreply.github.com"
    repo = _init_mini_repo(tmp_path, safe_email)
    (repo / "scripts").mkdir()
    (repo / "scripts" / "check-pii.sh").write_text(
        CHECK_PII.read_text(encoding="utf-8"), encoding="utf-8"
    )
    assert _git(repo, "add", "scripts/check-pii.sh").returncode == 0
    assert _git(repo, "commit", "-m", "chore: base").returncode == 0

    deny = tmp_path / "deny.txt"
    deny.write_text("sobrenomeficticiox\n", encoding="utf-8")

    (repo / "README.md").write_text("Texto sobre SobrenomeFicticioX aqui.\n", encoding="utf-8")
    assert _git(repo, "add", "README.md").returncode == 0

    res_staged = subprocess.run(
        [
            "bash",
            str(repo / "scripts" / "check-pii.sh"),
            "--staged",
            f"--denylist={deny}",
        ],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_staged.returncode != 0
    assert "DENYLIST:sobrenomeficticiox" in res_staged.stderr

    assert _git(repo, "commit", "-m", "docs: add note").returncode == 0
    res_commits = subprocess.run(
        [
            "bash",
            str(repo / "scripts" / "check-pii.sh"),
            "--all",
            f"--denylist={deny}",
        ],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_commits.returncode != 0
    assert "DENYLIST:sobrenomeficticiox" in res_commits.stderr


def test_sync_pii_denylist_builds_without_leaking_names_on_stdout(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    pessoas = vault / "30_AREAS" / "FAMILIA" / "EXEMPLO" / "GENEALOGIA" / "PESSOAS"
    pessoas.mkdir(parents=True)
    write_markdown_note(
        pessoas / "fulano-exemplo.md",
        {
            "nome_completo": "Joao ValenteFicticio",
            "aliases": ["Zezinho RaroSobrenome"],
        },
        "# Ficha\n",
    )
    out = tmp_path / "pii-denylist.txt"
    res = subprocess.run(
        [
            "python3",
            str(SYNC_DENYLIST),
            "--vault",
            str(vault),
            "--output",
            str(out),
            "--config",
            str(tmp_path / "missing.yaml"),
            "--extra",
            str(tmp_path / "missing_extra.txt"),
            "--allowlist",
            str(tmp_path / "missing_allow.txt"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    assert "valenteficticio" not in res.stdout.lower()
    assert "rarosobrenome" not in res.stdout.lower()

    generated = out.read_text(encoding="utf-8")
    assert "valenteficticio" in generated
    assert "rarosobrenome" in generated
    assert "joao" not in generated.splitlines()


def test_check_pii_all_allows_unset_user_email_in_ci_only(tmp_path: Path) -> None:
    safe_email = "123456+tester" + "@" + "users.noreply.github.com"
    repo = _init_mini_repo(tmp_path, safe_email)
    (repo / "scripts").mkdir()
    (repo / "scripts" / "check-pii.sh").write_text(
        CHECK_PII.read_text(encoding="utf-8"), encoding="utf-8"
    )
    assert _git(repo, "add", "scripts/check-pii.sh").returncode == 0
    assert _git(repo, "commit", "-m", "chore: base").returncode == 0
    assert _git(repo, "config", "--unset", "user.email").returncode == 0

    base_env = os.environ.copy()
    base_env.pop("CI", None)
    base_env.pop("GITHUB_ACTIONS", None)
    base_env["GIT_CONFIG_GLOBAL"] = "/dev/null"
    base_env["GIT_CONFIG_SYSTEM"] = "/dev/null"

    # Sem CI definido, user.email ausente deve falhar em --all
    res_local = subprocess.run(
        ["bash", str(repo / "scripts" / "check-pii.sh"), "--all"],
        cwd=repo,
        env=base_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_local.returncode != 0
    assert "GIT_EMAIL" in res_local.stderr

    # Em CI=true, user.email ausente e permitido (commits ja sao auditados por _audit_commits)
    ci_env = dict(base_env, CI="true")
    res_ci = subprocess.run(
        ["bash", str(repo / "scripts" / "check-pii.sh"), "--all"],
        cwd=repo,
        env=ci_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_ci.returncode == 0, res_ci.stderr

    # Mesmo em CI=true, se user.email estiver configurado com e-mail pessoal, deve falhar
    bad_email = "usu" + "ario@" + "gma" + "il.com"
    assert _git(repo, "config", "user.email", bad_email).returncode == 0
    res_ci_bad = subprocess.run(
        ["bash", str(repo / "scripts" / "check-pii.sh"), "--all"],
        cwd=repo,
        env=ci_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_ci_bad.returncode != 0
    assert "GIT_EMAIL" in res_ci_bad.stderr
