---
name: genealogia-analisar-doc
description: Analisa PDFs, imagens ou textos historicos com consumo minimo de creditos/tokens usando o CLI `genealogia ingest` em cascata antes de abrir qualquer imagem no modelo, registrando evidencias e buscas negativas no vault. Use ao receber certidoes, livros do SIAN, jornais da Hemeroteca ou documentos de pesquisa.
---

# Skill: Analise Economica de Documentos Historicos

Siga esta cascata obrigatoria para economizar creditos de visao/LLM e nunca reprocessar o mesmo documento:

## 1. Preparacao (Niveis 0, 1 e 2 — 0 tokens via Python)

Antes de ler qualquer arquivo de imagem ou PDF com o modelo, execute `uv run genealogia ingest`:

- **PDF com texto ou arquivo TXT/HTML/CSV:**
  ```bash
  uv run genealogia ingest <arquivo> --familia <slug> --modo auto --query "<nome>" --json
  ```
  Se `has_text_layer: true`, inspecione apenas as paginas apontadas em `matches`.

- **Jornal ou documento impresso sem texto:**
  ```bash
  uv run genealogia ingest <arquivo> --familia <slug> --modo impresso --query "<nome>" --json
  ```
  Se `ocr_status: tesseract_ausente` ou houver baixa confianca, abra somente a imagem recortada/candidata no modelo.

- **Livro manuscrito digitalizado (ex.: taloes SIAN, livros paroquiais):**
  1. Primeiro localize fronteiras de datas com **checkpoints** (poucas paginas):
     ```bash
     uv run genealogia ingest <arquivo.pdf> --familia <slug> --modo manuscrito --preset sian_obito_df_1940s --checkpoints --json
     ```
     Leia **apenas** `grid_checkpoints.jpg` (e as paginas extremas necessarias) para determinar a janela exata de paginas (`INICIO-FIM`).
  2. Em seguida, fatie **somente** a janela-alvo em pranchas ou tiras compactas:
     ```bash
     uv run genealogia ingest <arquivo.pdf> --familia <slug> --modo manuscrito --preset sian_obito_df_1940s --paginas <INICIO>-<FIM> --strips --json
     ```
     *(Use sem `--strips` para pranchas 2x2 completas quando precisar ler o assento inteiro, ou com `--strips` para varredura rapida de nomes/datas.)*

## 2. Inspecao Seletiva (Nivel 3 — tokens minimos)

- Leia apenas as pranchas geradas na janela (ex.: 3 a 6 imagens compactas) e **nunca** use OCR classico como filtro eliminatorio em caligrafia cursiva manuscrita.
- Abra a pagina individual em `.work/ingest/<sha12>/pages/pXXX.jpg` **somente** para candidatos reais ou sobrenomes duvidosos.

## 3. Registro Obrigatorio no Vault (Positivo ou Negativo)

Com confirmacao do usuario antes de gravar no vault:
1. **Politica de 3 camadas:**
   - Evidencia leve e positiva (`<= 5 MB`): copie para `$VAULT_ROOT/30_AREAS/FAMILIA/<FAMILIA_UPPER>/GENEALOGIA/ANEXOS/`.
   - Acervo bruto pesado (`> 5 MB`, livros inteiros, buscas negativas): mova/mantenha na pasta de armazenamento externo (ex.: Google Drive) configurada em `drive_dir` de `config/familias.yaml`.
   - Artefatos intermediarios de processamento: permanecem em `.work/` (descartaveis).
2. **Crie/atualize a nota em `FONTES/`** (ou `PESQUISAS/` para buscas negativas consolidadas) com `sha256`, `armazenamento`, `resultado_busca: positivo|negativo|parcial` e transcricao fiel.
3. Para resultados positivos com novos fatos/pessoas, acione o fluxo de `/genealogia-registrar`.
