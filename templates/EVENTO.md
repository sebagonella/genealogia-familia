---
data: <% tp.date.now("YYYY-MM-DD") %>
data_atualizacao: <% tp.date.now("YYYY-MM-DD HH:mm") %>
tipo: referencia
status: vigente
area: familia
familias:
  - "{{FAMILIA}}"
cr_id: "{{CR_ID}}"
cr_type: event
tipo_evento: "{{TIPO_EVENTO}}"
data_ordenacao: "{{DATA_ORDENACAO}}"
data_exibicao: "{{DATA_EXIBICAO}}"
precisao: exata
local: "{{LOCAL}}"
pessoas: []
confianca: provavel
fontes: []
tags:
  - area/familia
  - familia/{{FAMILIA}}
  - tipo/referencia
  - genealogia/evento
---

# {{TITULO}}

> **Hub do ramo:** [[30_AREAS/FAMILIA/{{FAMILIA_UPPER}}/GENEALOGIA/MOC-genealogia-{{FAMILIA}}|Genealogia {{FAMILIA_TITULO}}]]

## Descricao do Evento

## Pessoas Envolvidas

## Fontes e Evidencias
