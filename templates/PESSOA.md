---
data: <% tp.date.now("YYYY-MM-DD") %>
data_atualizacao: <% tp.date.now("YYYY-MM-DD HH:mm") %>
tipo: referencia
status: revisar
area: familia
familias:
  - "{{FAMILIA}}"
cr_id: "{{CR_ID}}"
cr_type: person
nome_completo: "{{NOME_COMPLETO}}"
nome_nascimento: "{{NOME_NASCIMENTO}}"
sexo: "{{SEXO}}"
vivo: false
ramo: "{{RAMO}}"
aliases:
  - "{{NOME_COMPLETO}}"
father: ""
mother: ""
spouse: []
children: []
born: ""
born_display: ""
born_precision: "desconhecida"
born_place: ""
died: ""
died_display: ""
died_precision: "desconhecida"
died_place: ""
familysearch_id: ""
myheritage_id: ""
gedcom_xref: ""
confianca: hipotese
fontes: []
tags:
  - area/familia
  - familia/{{FAMILIA}}
  - tipo/referencia
  - genealogia/pessoa
  - pessoa/{{PESSOA_SLUG}}
---

# {{NOME_COMPLETO}}

> **Hub do ramo:** [[30_AREAS/FAMILIA/{{FAMILIA_UPPER}}/GENEALOGIA/MOC-genealogia-{{FAMILIA}}|Genealogia {{FAMILIA_TITULO}}]]

## Resumo Biografico

## Relacoes Familiares
- **Pai:** `= this.father`
- **Mae:** `= this.mother`
- **Conjuge(s):** `= this.spouse`
- **Filho(a)s:** `= this.children`

## Linha do Tempo Individual

```dataviewjs
await dv.view("00_SISTEMA/05_VIEWS/genealogia/timeline-pessoa");
```

## Noticias, Relatos e Mencoes

```dataview
TABLE WITHOUT ID
  data_exibicao AS "Data",
  subtipo AS "Tipo",
  veiculo_ou_origem AS "Origem",
  file.link AS "Nota"
FROM "30_AREAS/FAMILIA"
WHERE cr_type = "source"
  AND status != "arquivado"
  AND contains(pessoas, this.file.link)
SORT data_ordenacao DESC
LIMIT 30
```

## Evidencias e Transcricoes

## Lacunas e Hipoteses em Aberto
- [ ] Verificar fontes primarias pendentes #area/familia #familia/{{FAMILIA}} #pessoa/{{PESSOA_SLUG}}
