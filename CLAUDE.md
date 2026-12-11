# CLAUDE.md — `genealogia-familia`

> Nucleo operacional portavel para Claude Code e Antigravity (`agy`). Para customizacoes locais do seu vault pessoal, use `CLAUDE.local.md` (gitignored, nunca versionado).

## Visao Geral

**genealogia-familia** e um motor multi-familia em Python + templates/views/skills Obsidian para pesquisa genealogica, ingestao documental economica (PDFs, imagens, textos), gestao de fontes/noticias e manutencao de arvore genealogica (YAML-first + plugin **Charted Roots** + Canvas + GEDCOM 5.5.1).

- **Repositorio Git (`genealogia-familia`, publico):** contem exclusivamente codigo Python, presets YAML, templates, views DataviewJS, skills genericas e testes com dados sinteticos. **ZERO dados pessoais reais (PII) e ZERO arquivos binarios da familia no Git.**
- **Vault Obsidian (`$VAULT_ROOT`):** centralizador local dos dados do usuario:
  - Acervo genealogico por familia: `30_AREAS/FAMILIA/<FAMILIA>/GENEALOGIA/` (`area: familia`, `familias: [<slug>]`, tags `area/familia`, `familia/<slug>`).
  - Documentacao e notas de gestao do usuario: pasta configuravel no vault (ex.: `DOCUMENTACOES/` ou pasta de projetos local em `CLAUDE.local.md`).
- **Armazenamento externo em nuvem (ex.: Google Drive, OneDrive, NAS):** acervo bruto pesado (> 5 MB: livros cartoriais completos, scans originais, buscas negativas), referenciado nas notas de `FONTES/` por caminho logico + SHA-256.
- **`.work/` (gitignored):** cache efemero de renderizacao/pranchas, cache SHA-256 e `pii-denylist.txt`.

## Stack e Comandos Essenciais

- **Python:** 3.12+ gerenciado por `uv` (`pyproject.toml`, `uv.lock`).
- **Qualidade:** `ruff` (lint/format), `mypy --strict`, `pytest`.
- **Obsidian:** Core `Canvas` + `Bases`; Community `Charted Roots` (desktop), `Dataview`, `Tasks`, `Templater`.

```bash
uv sync --group dev
git config core.hooksPath .githooks
uv run genealogia doctor
uv run genealogia validate --todas
uv run genealogia refresh --familia <slug>
uv run pytest && uv run ruff check src tests && uv run mypy src tests
bash scripts/sync-vault.sh --dry-run
python3 scripts/sync-pii-denylist.py
bash scripts/check-pii.sh --all
```

## Skills do Projeto (`.claude/skills/`, expostas ao `agy` via `.agents/skills.json`)

- `genealogia-analisar-doc`: cascata economica `ingest` (Niveis 0→1→2) antes de abrir imagens no modelo + registro de busca negativa.
- `genealogia-registrar`: cria/atualiza `PESSOAS/`, `EVENTOS/` e `FONTES/` mantendo simetria YAML e validando com `validate`.
- `genealogia-manutencao`: mescla duplicados (`person merge`), remove/arquiva pessoas e eventos (`person remove`, `event remove`) e executa `refresh`.
- `genealogia-capturar-noticia`: absorve noticias de jornal, materias web, fotos e relatos orais em `NOTICIAS/`.
- `genealogia-sugerir-busca`: executa `gaps`, consulta o catalogo de acervos configurado e propoe buscas/tarefas.

## Principios Inegociaveis

1. **Zero PII e zero binarios no Git:** nunca commitar nomes reais de familiares, `config/familias.yaml`, `CLAUDE.local.md`, PDFs, fotos, recortes, planilhas ou `.ged` reais. Ative `.githooks/` (`git config core.hooksPath .githooks`) e rode `bash scripts/check-pii.sh --all` antes de publicar atualizacoes. Todos os exemplos e testes usam dados sinteticos (`silva`/`santos`/`costa`/`alves`/`oliveira`).
2. **SSOT no YAML das notas de Pessoas:** relacionamentos (`father`, `mother`, `spouse`, `children`) e metadados vivem no frontmatter das notas em `PESSOAS/`. Arvore (Charted Roots / `.canvas`) e timelines (DataviewJS) refletem esse SSOT.
3. **Eficiencia de tokens/creditos (cascata obrigatoria):**
   - Nivel 0 (0 tokens): dedup SHA-256 + cache + extracao de texto nativo (`pymupdf`) + busca fuzzy (`rapidfuzz`).
   - Nivel 1 (0 tokens): OCR offline (Tesseract) **apenas para impressos/jornais**, nunca como filtro eliminatorio em manuscritos cursivos.
   - Nivel 2 (0 tokens): checkpoints de datas + recorte deterministico por preset YAML + pranchas compactas (4–12 registros/imagem).
   - Nivel 3 (VLM/LLM sob demanda): abrir apenas as pranchas da janela e full-res somente nos candidatos suspeitos; gravar resultado (inclusive negativo) no cache/vault.
4. **Conformidade estrita com o Vault:**
   - Diretorios UPPERCASE (`PESSOAS/`, `EVENTOS/`, `FONTES/`, `NOTICIAS/`, `ARVORE/`, `ANEXOS/`, `PESQUISAS/`, `ARQUIVADOS/`).
   - Usar `tipo: referencia` (ou `pesquisa`/`moc`/`decisao`/`tarefa`) da matriz canonica + `cr_type: person|event|source|place` (nunca inventar `tipo:` fora da matriz suportada pelo `validator.py`).
   - Em `30_AREAS/FAMILIA/...`, toda nota carrega `area: familia` e `tags` com `area/familia` + `familia/<slug>`.
   - Nunca escrever no vault sem confirmacao explicita do usuario; prefira `status: arquivado` + `ARQUIVADOS/` a delecoes fisicas; sempre links `[[wikilink]]`.
   - Mudou `templates/*.md` ou `views/genealogia/*`? Edite no repo e propague com `bash scripts/sync-vault.sh --apply`.
5. **Evidencia primaria vence secundaria:** importacoes de GEDCOM (MyHeritage/FamilySearch) nunca sobrescrevem fatos `comprovado` de fontes primarias sem revisao humana (`--dry-run` obrigatorio).
6. **Privacidade de pessoas vivas:** toda nota de pessoa declara `vivo: true|false`; exportacoes externas respeitam redacao de vivos.

## Estrutura do Repositorio

```text
├── CLAUDE.md · AGENTS.md · .claude/ · .agents/ · .githooks/ · .github/
├── LICENSE · CONTRIBUTING.md · SECURITY.md · pyproject.toml
├── config/familias.example.yaml     # modelo sem PII (copiar p/ config/familias.yaml local)
├── src/genealogia_familia/          # CLI Python (bootstrap, ingest, graph, import_gedcom)
├── scripts/                         # sync-vault.sh, sync-pii-denylist.py e check-pii.sh
├── templates/ · views/              # fontes de verdade sincronizadas com o vault
├── docs/ARQUITETURA.md              # referencia tecnica detalhada
├── tests/                           # pytest com fixtures 100% sinteticas
└── .work/                           # gitignored (cache efemero, pranchas e pii-denylist.txt)
```
