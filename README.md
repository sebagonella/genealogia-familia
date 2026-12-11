# genealogia-familia

Motor multi-familia em Python e conjunto de templates, views DataviewJS e skills para pesquisa genealogica integrada ao **Obsidian** (YAML-first + **Charted Roots** + Canvas + DataviewJS + Bases), **Claude Code** e **Antigravity (`agy`)**.

> **Politica de privacidade:** este repositorio contem exclusivamente codigo, templates, presets, skills e testes sinteticos. Dados pessoais, notas de familiares, certidoes, imagens e arquivos GEDCOM vivem exclusivamente no **Vault Obsidian** local (evidencias leves de falecidos — teto de `5 MB` no Obsidian Sync, recomendavel `<= 2 MiB` em `ANEXOS/`) e em **armazenamento externo privado** (livros completos, scans > 5 MB e documentos recentes/financeiros de pessoas vivas).

## Setup rapido

```bash
cp config/familias.example.yaml config/familias.yaml
# edite config/familias.yaml com os ramos desejados (arquivo no .gitignore)

uv sync --group dev
git config core.hooksPath .githooks   # ativa auditoria automatica pre-commit e pre-push
uv run genealogia doctor
uv run pytest
```

## Comandos do CLI (`genealogia` / `gen`)

| Comando | Uso |
|---|---|
| `doctor` | Verifica ferramentas externas (`git`, `uv`, `pdftoppm`, `pdftotext`, `tesseract`), `$VAULT_ROOT` e ramos |
| `init-familia <slug> --nome "..."` | Cria estrutura inicial em `30_AREAS/FAMILIA/<SLUG>/GENEALOGIA/` (MOC, `_VISAO`, timelines, Base) |
| `ingest <arquivo>` | Pipeline economico em cascata: Nivel 0 (texto/fuzzy + cache SHA-256), Nivel 1 (OCR impressos), Nivel 2 (checkpoints e pranchas/tiras para manuscritos) |
| `import-gedcom <arquivo.ged> -f <slug>` | Reconcilia MyHeritage/FamilySearch contra o vault (`--dry-run` default; protege dados `comprovado`) |
| `person merge <origem> <destino> -f <slug>` | Mescla pessoa duplicada mantendo parentescos, fontes e simetria (`--dry-run` default; `--archive` move p/ `ARQUIVADOS/` com `status: arquivado` + `cr_type_arquivado`, ou `--delete`) |
| `person remove <pessoa> -f <slug>` | Arquiva em `ARQUIVADOS/` (ou remove com `--delete`) pessoa e limpa vinculos (`--cascade-events` para eventos exclusivos) |
| `event remove <evento> -f <slug>` | Desvincula `--pessoa` ou arquiva/remove evento (ou desativa `incluir_timeline` em fonte/noticia) |
| `refresh -f <slug>` | Revalida grafo ativo, regenera `arvore-<slug>.canvas` e atualiza `estado` no MOC |
| `validate [--familia <slug> \| --todas]` | Valida metadados do vault, links quebrados, simetria pai/mae/conjuge, ciclos e cronologia |
| `export canvas -f <slug>` | Gera/atualiza `ARVORE/arvore-<slug>.canvas` (JSON Canvas 1.0 sem sobreposicao) |
| `export gedcom -f <slug> -o <arq.ged>` | Exporta GEDCOM 5.5.1 UTF-8 (`--ocultar-vivos` por padrao) |
| `gaps -f <slug>` | Lista lacunas por pessoa e sugere acervos historicos priorizados |

## Skills Compartilhadas (`.claude/skills/` + `.agents/skills.json`)

- `/genealogia-analisar-doc` — analisa PDFs/imagens/textos em cascata economica e registra evidencias/buscas negativas
- `/genealogia-registrar` — cria/atualiza `PESSOAS/`, `EVENTOS/` e `FONTES/` mantendo simetria e validando no CLI
- `/genealogia-manutencao` — mescla duplicados (`person merge`), remove/arquiva pessoas e eventos (`person remove` / `event remove`) e executa `refresh`
- `/genealogia-capturar-noticia` — absorve recortes de jornal, materias web, fotos e relatos em `NOTICIAS/`
- `/genealogia-sugerir-busca` — analisa lacunas via `gaps`, consulta o catalogo de acervos e gera plano de busca

## Seguranca, Privacidade e Auditoria

```bash
# Gera/atualiza .work/pii-denylist.txt a partir das fichas do seu vault (nunca versionado)
VAULT_ROOT=/caminho/do/vault python3 scripts/sync-pii-denylist.py

# Audita worktree, commits, binarios, regex de PII/caminhos/e-mails e denylist local
bash scripts/check-pii.sh --all

# Verifica ou propaga templates/ e views/ no vault
bash scripts/sync-vault.sh --dry-run
```

Para usar instrucoes proprias do seu vault sem poluir o Git, crie `CLAUDE.local.md` na raiz (ignorado pelo `.gitignore`).

## Documentacao e Governanca

- [docs/ARQUITETURA.md](docs/ARQUITETURA.md) — arquitetura em 3 camadas, modelo de dados e pipeline economico de documentos.
- [CLAUDE.md](CLAUDE.md) — regras operacionais e convencoes de integracao com o vault.
- [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [LICENSE](LICENSE) (MIT).
