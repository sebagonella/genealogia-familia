# Arquitetura — `genealogia-familia`

## 1. Visao Geral (Multi-Familia em 3 Camadas)

O sistema separa rigorosamente **codigo/automacao reutilizavel**, **conhecimento estruturado** e **binarios pesados**:

1. **Repositorio Git (`genealogia-familia`, licenca MIT):** CLI Python, presets YAML de formularios historicos, templates Markdown, views DataviewJS, skills para Claude Code e Antigravity (`agy`), scripts de auditoria/sync e testes com fixtures sinteticas. Zero PII e zero binarios reais.
2. **Vault Obsidian (`$VAULT_ROOT`):**
   - `30_AREAS/FAMILIA/<FAMILIA>/GENEALOGIA/`: acervo perene por familia (`PESSOAS/`, `EVENTOS/`, `FONTES/`, `NOTICIAS/`, `ARVORE/`, `ANEXOS/`, `PESQUISAS/`, `ARQUIVADOS/`), com `area: familia` e `familias: [<slug>]`. Pessoas na intersecao de duas familias vivem em nota unica com `familias: [familia-a, familia-b]`.
   - `ANEXOS/`: recebe apenas evidencias leves e positivas de pessoas falecidas (teto tecnico do Obsidian Sync de `<= 5 MB`; recomendacao operacional de `<= 2 MiB`). Documentos recentes ou financeiros de pessoas vivas nao devem ser replicados fora de armazenamento privado.
   - Configuracao local do usuario (`CLAUDE.local.md`, `config/familias.yaml`): mantida fora do Git via `.gitignore`.
3. **Armazenamento externo (cold storage privado, ex.: Google Drive, OneDrive, NAS):** livros cartoriais inteiros, scans originais `> 5 MB`, copias de documentos pessoais/vivos e acervos brutos de buscas negativas, referenciados nas notas de `FONTES/` por caminho logico + hash SHA-256. Artefatos intermediarios de processamento (paginas renderizadas, pranchas, cache e denylist local) vivem em `.work/` (gitignored).

```mermaid
flowchart LR
    GIT["Repo Git Publico (MIT) — CLI, Presets, Templates, Views, 5 Skills e Testes Sinteticos"]
    CFG["Config Local (gitignored) — config/familias.yaml, CLAUDE.local.md e .work/"]
    VAULT["Vault Obsidian ($VAULT_ROOT) — 30_AREAS/FAMILIA/&lt;FAMILIA&gt;/GENEALOGIA/ (SSOT YAML, Charted Roots, Canvas, ANEXOS &lt;=2MiB, ARQUIVADOS)"]
    EXT["Armazenamento Externo Privado — Livros SIAN &gt;5MB, Scans Brutos, Buscas Negativas e Docs de Vivos"]

    GIT -->|"sync-vault.sh + CLI"| VAULT
    CFG -->|"Leitura local + sync-pii-denylist.py"| GIT
    VAULT -->|"sync-pii-denylist.py"| CFG
    EXT -. "Caminho logico + SHA-256" .-> VAULT
```

## 2. Modelo de Dados (SSOT em Frontmatter YAML)

Todas as notas de acervo respeitam simultaneamente:
- A matriz canonica de `tipo x status` validada por `graph/validator.py`:
  - `referencia` (`revisar`, `vigente`, `concluido`, `arquivado`), `pesquisa` (`revisar`, `concluido`, `superado`, `arquivado`), `moc` (`vigente`, `pausado`, `arquivado`), `nota`, `tarefa`, `decisao` e `documentacao`;
- O contrato do plugin **Charted Roots** (`cr_id`, `cr_type: person|event|source|place`, `father`, `mother`, `spouse`, `children`, `born`, `died`) e a chave `cr_type_arquivado` quando uma ficha e arquivada para impedir exibicao na arvore sem apagar historico;
- **Leitura defensiva de vinculos (`loader.py` e `maintenance.py`):** quando o Obsidian/Charted Roots reescreve `spouse` ou `children` com 1 item como string escalar (`"[[...]]"`) em vez de lista YAML, os parsers aceitam ambos os formatos transparentemente;
- Datas historicas imprecisas via trio `data_ordenacao` (ISO ancora), `data_exibicao` (texto humano) e `precisao` (`exata | mes | ano | aproximada | estimada | antes_de | depois_de | intervalo | desconhecida`);
- IDs externos para reconciliacao anti-duplicata (`familysearch_id`, `myheritage_id`, `gedcom_xref`);
- Nivel de confianca (`comprovado | provavel | hipotese | descartado`) e flag de privacidade (`vivo: true|false`, respeitada por `--ocultar-vivos` em `export gedcom`).

## 3. Pipeline Economico de Documentos (Cascata)

1. **Nivel 0 (Python puro, 0 tokens):** SHA-256 + cache de indice + deteccao de camada de texto (`pymupdf`/`pdftotext`) + busca fuzzy (`rapidfuzz`) com variacoes de sobrenome definidas por familia.
2. **Nivel 1 (OCR offline gratuito, 0 tokens):** Tesseract (`por`/`ita`) exclusivamente para textos impressos/jornais escaneados sem camada de texto. Nunca usado como filtro eliminatorio em cursiva manuscrita.
3. **Nivel 2 (Fatiamento deterministico, 0 tokens):** amostragem por checkpoints de data + recorte por preset YAML do formulario + montagem de pranchas compactas (4 a 12 registros/imagem) ou tiras (`--strips`).
4. **Nivel 3 (VLM/LLM sob demanda):** leitura de poucas pranchas da janela-alvo e abertura em alta resolucao apenas nos candidatos suspeitos, registrando tambem buscas negativas para evitar retrabalho.

## 4. Manutencao, Mesclagem e Arquivamento Nao-Destrutivo

O modulo `graph/maintenance.py` garante evolucao segura do grafo mantendo simetria bidirecional e zero links quebrados:

- **`genealogia person merge`:** unifica aliases, IDs externos, fontes, datas ausentes e parentescos na ficha principal preservando dados `comprovado`, registrando divergencias no historico, reescrevendo wikilinks em `PESSOAS/`, `EVENTOS/`, `FONTES/` e `NOTICIAS/`, e arquivando (padrao) ou removendo a ficha duplicada (`--dry-run` default).
- **`genealogia person remove` e `event remove`:** limpam referencias em parentes/eventos/fontes; com `--cascade-events`, arquivam eventos que ficaram sem participantes. Em fontes/noticias, permitem desvincular uma pessoa ou desativar `incluir_timeline: false`.
- **Arquivamento (`status: arquivado` + `ARQUIVADOS/`):** move o arquivo para `ARQUIVADOS/`, substitui `cr_type` por `cr_type_arquivado` e faz com que `loader.py`, `validator.py`, `canvas_export.py`, `gedcom_export.py`, `gaps.py`, Base e as views DataviewJS ignorem o registro arquivado automaticamente.
- **`genealogia refresh`:** revalida o grafo multi-familia, regenera `ARVORE/arvore-<slug>.canvas` e atualiza o campo `estado` no `MOC-genealogia-<slug>.md`.

## 5. Privacidade e Auditoria Open-Source em 4 Camadas

1. **Separacao estrutural (`.gitignore`):** `config/familias.yaml`, `CLAUDE.local.md`, `.env`, `.work/` e extensoes binarias ficam fora do rastreamento.
2. **Denylist local dinamica (`scripts/sync-pii-denylist.py`):** le o vault local (`$VAULT_ROOT`) e `config/familias.yaml` para gerar `.work/pii-denylist.txt` sem imprimir nomes reais em stdout.
3. **Scanner multi-modo (`scripts/check-pii.sh`):** bloqueia caminhos absolutos locais, URLs do Drive, e-mails pessoais, CPFs, segredos, binarios proibidos, arquivos > 200 KiB e termos da denylist nos modos `--worktree`, `--staged`, `--commits` e `--all` (em ambientes CI, valida Autores/Committers nos commits e bloqueia e-mails pessoais configurados sem falhar quando `git config user.email` esta vazio no runner).
4. **Barreiras automaticas:** `.githooks/pre-commit` (`--staged` + `ruff`), `.githooks/pre-push` (`--commits` + `pytest`) e `.github/workflows/ci.yml` (`--all`, `ruff`, `mypy --strict` e `pytest`).

## 6. Fases de Implementacao e Capacidades Atuais

- **Fase 1 (Base/Setup):** repo Git + `uv` + CLI `doctor`, estrutura do vault, templates e triagem em 3 camadas.
- **Fase 2 (Core):** CLI `init-familia`, `ingest`, `import-gedcom` (MyHeritage/FamilySearch), `validate`, `export canvas|gedcom`, `gaps`; 4 views DataviewJS (`timeline-pessoa`, `timeline-familia`, `feed-noticias`, `painel-lacunas`); Charted Roots + Bases.
- **Fase 3 (Testes, Skills e Catalogo):** suite `pytest` com fixtures sinteticas, `ruff`/`mypy --strict` e skills compartilhadas Claude Code + Agy.
- **Evolucao Pos-MVP (Manutencao & Open-Source):** `graph/maintenance.py` (`person merge|remove`, `event remove`, `refresh`), suporte a `status: arquivado` + `ARQUIVADOS/`, 5 skills compartilhadas (`genealogia-analisar-doc`, `genealogia-registrar`, `genealogia-manutencao`, `genealogia-capturar-noticia`, `genealogia-sugerir-busca`), separacao `CLAUDE.local.md`, auditoria PII em 4 camadas, Git hooks e CI.
