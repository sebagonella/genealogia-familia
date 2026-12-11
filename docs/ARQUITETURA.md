# Arquitetura — `genealogia-familia`

## 1. Visao Geral (Multi-Familia em 3 Camadas)

O sistema separa rigorosamente **codigo/automacao**, **conhecimento estruturado** e **binarios pesados**:

1. **Repositorio Git (`genealogia-familia`):** CLI Python, presets YAML de formularios historicos, templates Markdown, views DataviewJS, skills para Claude Code/Agy e testes com fixtures sinteticas. Zero PII e zero binarios reais.
2. **Vault Obsidian (`$VAULT_ROOT`):**
   - `30_AREAS/FAMILIA/<FAMILIA>/GENEALOGIA/`: acervo perene por familia (`PESSOAS/`, `EVENTOS/`, `FONTES/`, `NOTICIAS/`, `ARVORE/`, `ANEXOS/`, `PESQUISAS/`, `ARQUIVADOS/`), com `area: familia` e `familias: [<slug>]`. Pessoas na intersecao de duas familias vivem em nota unica com `familias: [familia-a, familia-b]`.
   - Documentacao tecnica e catalogo de acervos: pasta opcional no vault configurada pelo usuario (via `CLAUDE.local.md` fora do Git).
3. **Armazenamento externo (cold storage privado, ex.: Google Drive):** livros cartoriais inteiros, scans > 5 MB e acervos brutos de buscas negativas, referenciados nas notas de `FONTES/` por caminho logico + hash SHA-256. Artefatos intermediarios de processamento (paginas renderizadas, pranchas) vivem em `.work/` (local e descartavel).

## 2. Modelo de Dados (SSOT em Frontmatter YAML)

Todas as notas de acervo respeitam simultaneamente:
- A matriz canonica de `tipo x status` do vault (`tipo: referencia` / `pesquisa` / `moc`);
- O contrato do plugin **Charted Roots** (`cr_id`, `cr_type: person|event|source|place`, `father`, `mother`, `spouse`, `children`, `born`, `died`);
- Datas historicas imprecisas via trio `data_ordenacao` (ISO ancora), `data_exibicao` (texto humano) e `precisao` (`exata | mes | ano | aproximada | estimada | antes_de | depois_de | intervalo`);
- IDs externos para reconciliacao anti-duplicata (`familysearch_id`, `myheritage_id`, `gedcom_xref`);
- Nivel de confianca (`comprovado | provavel | hipotese | descartado`) e flag de privacidade (`vivo: true|false`).

## 3. Pipeline Economico de Documentos (Cascata)

1. **Nivel 0 (Python puro, 0 tokens):** SHA-256 + cache de indice + deteccao de camada de texto (`pymupdf`/`pdftotext`) + busca fuzzy (`rapidfuzz`) com variacoes de sobrenome.
2. **Nivel 1 (OCR offline gratuito, 0 tokens):** Tesseract (`por`/`ita`) exclusivamente para textos impressos/jornais escaneados sem camada de texto. Nunca usado como filtro eliminatorio em cursiva manuscrita.
3. **Nivel 2 (Fatiamento deterministico, 0 tokens):** amostragem por checkpoints de data + recorte por preset YAML do formulario + montagem de pranchas compactas (4 a 12 registros/imagem).
4. **Nivel 3 (VLM/LLM sob demanda):** leitura de poucas pranchas da janela-alvo e abertura em alta resolucao apenas nos candidatos suspeitos, registrando tambem buscas negativas para evitar retrabalho.

## 4. Fases de Implementacao

- **Fase 1 (Base/Setup):** repo Git + `uv` + CLI `doctor`, estrutura do vault, templates, ADR-001 e triagem em 3 camadas.
- **Fase 2 (Core):** CLI `init-familia`, `ingest`, `import-gedcom` (MyHeritage/FamilySearch), `validate`, `export canvas|gedcom`, `gaps`; views DataviewJS (timelines individual/comparada/familiar, feed de noticias, lacunas); Charted Roots + Bases; carga inicial real.
- **Fase 3 (Testes e Polimento):** suite `pytest` completa com fixtures sinteticas, `ruff`/`mypy --strict`, 4 skills compartilhadas (Claude Code + Agy) e catalogo de acervos genealogicos.
