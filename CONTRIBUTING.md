# Contribuindo para `genealogia-familia`

Obrigado pelo interesse em contribuir! Este repositorio segue um limite rigoroso de separacao entre codigo reutilizavel e dados familiares privados.

## Regras Inegociaveis antes de qualquer PR/Commit

1. **Zero PII e zero binarios reais:** nunca inclua nomes/sobrenomes de familiares reais, e-mails pessoais, caminhos absolutos da sua maquina (`/home/<usuario>/`, `/Users/<usuario>/`, `C:\Users\<usuario>\`), CPFs, documentos escaneados (`.pdf`, `.jpg`, `.png`, `.docx`, `.xlsx`, ...) ou arquivos `.ged` reais.
2. **Testes 100% sinteticos:** use apenas nomes ficticios padronizados nos testes e exemplos (`Silva`, `Santos`, `Oliveira`, `Alves`, `Costa`).
3. **E-mail de commit seguro:** utilize e-mail `noreply` do GitHub (ex.: `git config user.email "<id>+<usuario>@users.noreply.github.com"`).

## Configuracao Local de Desenvolvimento

```bash
uv sync --group dev
git config core.hooksPath .githooks
```

Se voce usa este repositorio conectado ao seu Vault Obsidian privado, gere a denylist local (armazenada em `.work/pii-denylist.txt`, fora do Git) antes de trabalhar:

```bash
VAULT_ROOT=/caminho/do/seu/vault python3 scripts/sync-pii-denylist.py
```

Para instrucoes especificas do seu vault pessoal, crie `CLAUDE.local.md` na raiz do clone (ja listado no `.gitignore`).

## Verificacoes Obrigatorias

Rode antes de abrir um Pull Request:

```bash
bash scripts/check-pii.sh --all
uv run ruff check src tests
uv run mypy src tests
uv run pytest
```
