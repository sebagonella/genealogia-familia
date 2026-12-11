---
data: <% tp.date.now("YYYY-MM-DD") %>
data_atualizacao: <% tp.date.now("YYYY-MM-DD HH:mm") %>
tipo: referencia
status: vigente
area: familia
familias:
  - "{{FAMILIA}}"
cr_id: "{{CR_ID}}"
cr_type: source
subtipo: "{{SUBTIPO}}"
acervo: "{{ACERVO}}"
data_ordenacao: "{{DATA_ORDENACAO}}"
data_exibicao: "{{DATA_EXIBICAO}}"
precisao: exata
formato: "{{FORMATO}}"
armazenamento: "{{ARMAZENAMENTO}}"
arquivo_vault: ""
url_externa: ""
sha256: ""
qualidade_evidencia: primaria
resultado_busca: positivo
incluir_timeline: false
pessoas: []
tags:
  - area/familia
  - familia/{{FAMILIA}}
  - tipo/referencia
  - genealogia/fonte
---

# {{TITULO}}

> **Hub do ramo:** [[30_AREAS/FAMILIA/{{FAMILIA_UPPER}}/GENEALOGIA/MOC-genealogia-{{FAMILIA}}|Genealogia {{FAMILIA_TITULO}}]]

## Identificacao da Fonte
- **Acervo:** `= this.acervo`
- **Armazenamento:** `= this.armazenamento`
- **Arquivo / Link:** `= choice(this.arquivo_vault, this.arquivo_vault, this.url_externa)`
- **SHA-256:** `= this.sha256`

## Transcricao / Extrato

## Fatos Extraidos e Pessoas Citadas

## Observacoes Metodologicas
