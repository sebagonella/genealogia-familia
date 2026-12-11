"""Bootstrap multi-familia para criacao padronizada de novos ramos no vault."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from genealogia_familia.config import slugify
from genealogia_familia.models import atomic_write_text


def _render_moc(slug: str, nome: str, hoje: str, agora: str) -> str:
    slug_upper = slug.upper()
    pasta_rel = f"30_AREAS/FAMILIA/{slug_upper}/GENEALOGIA"
    return f"""---
data: {hoje}
data_atualizacao: {agora}
tipo: moc
status: vigente
painel: v1
area: familia
familias:
  - {slug}
estado: "Estrutura inicial criada — pronto para cadastro de pessoas, fontes e noticias"
proximo_marco: "Cadastrar fichas iniciais e reconciliar registros existentes"
ultima_sessao: ""
engine: automacao
tags:
  - area/familia
  - familia/{slug}
  - origem/automacao
  - tipo/moc
---

# Genealogia — {nome}

Acervo genealogico perene do ramo **{nome}**.

## Painel

```dataviewjs
await dv.view("00_SISTEMA/05_VIEWS/painel-contexto", {{ pasta: "{pasta_rel}" }});
```

## Foco agora

```tasks
not done
(path includes {pasta_rel}) OR (tags include familia/{slug})
path does not include 00_SISTEMA
sort by priority
limit 7
```

## Navegacao
- [[{pasta_rel}/_VISAO|Visao completa]]
- [[{pasta_rel}/ARVORE/BASE-pessoas-{slug}.base|Tabela de Pessoas (Bases)]]
- [[{pasta_rel}/ARVORE/linha-do-tempo-{slug}|Linha do Tempo]]
- [[{pasta_rel}/ARVORE/linha-do-tempo-comparada|Comparada]]
- [[{pasta_rel}/ARVORE/painel-noticias-e-historias|Noticias e Historias]]
- [[{pasta_rel}/ARVORE/painel-lacunas-e-buscas|Lacunas]]
- **Motor:** [[genealogia-familia]] · [[30_AREAS/MOC-areas|Areas]] · [[MOC-inicio|Inicio]]

## Recentes

```dataview
TABLE WITHOUT ID file.link AS "Nota", tipo AS "Tipo", data_atualizacao AS "Atualizado"
FROM "{pasta_rel}"
WHERE tipo != "moc" AND file.name != "_VISAO"
SORT data_atualizacao DESC
LIMIT 5
```
"""


def _render_visao(slug: str, nome: str, hoje: str, agora: str) -> str:
    slug_upper = slug.upper()
    pasta_rel = f"30_AREAS/FAMILIA/{slug_upper}/GENEALOGIA"
    return f"""---
data: {hoje}
data_atualizacao: {agora}
tipo: moc
status: vigente
area: familia
familias:
  - {slug}
engine: automacao
tags:
  - area/familia
  - familia/{slug}
  - origem/automacao
  - tipo/moc
---

# Visao Completa — {nome}

> Voltar ao painel: [[{pasta_rel}/MOC-genealogia-{slug}|Genealogia {nome}]]
> Motor: [[genealogia-familia]]

## Tarefas de Pesquisa Abertas

```tasks
not done
(path includes {pasta_rel}) OR (tags include familia/{slug})
path does not include 00_SISTEMA
group by filename
sort by priority
```

## Pessoas Cadastradas

```dataview
TABLE WITHOUT ID
  file.link AS "Pessoa",
  born_display AS "Nascimento",
  died_display AS "Obito",
  confianca AS "Confianca",
  status AS "Status"
FROM "{pasta_rel}"
WHERE cr_type = "person" AND status != "arquivado"
SORT nome_completo ASC
```

## Noticias, Relatos e Fontes

```dataview
TABLE WITHOUT ID
  data_exibicao AS "Data",
  subtipo AS "Tipo",
  file.link AS "Registro",
  armazenamento AS "Onde"
FROM "{pasta_rel}"
WHERE cr_type = "source" AND status != "arquivado"
SORT data_ordenacao DESC
```
"""


def _render_timeline_familia(slug: str, nome: str, hoje: str, agora: str) -> str:
    slug_upper = slug.upper()
    pasta_rel = f"30_AREAS/FAMILIA/{slug_upper}/GENEALOGIA"
    return f"""---
data: {hoje}
data_atualizacao: {agora}
tipo: referencia
status: vigente
area: familia
familias:
  - {slug}
engine: automacao
tags:
  - area/familia
  - familia/{slug}
  - origem/automacao
  - tipo/referencia
---

# Linha do Tempo — {nome}

> Voltar ao painel: [[{pasta_rel}/MOC-genealogia-{slug}|Genealogia {nome}]]

```dataviewjs
await dv.view("00_SISTEMA/05_VIEWS/genealogia/timeline-familia", {{
  familia: "{slug}",
  pasta: "{pasta_rel}"
}});
```
"""


def _render_timeline_comparada(slug: str, nome: str, hoje: str, agora: str) -> str:
    slug_upper = slug.upper()
    pasta_rel = f"30_AREAS/FAMILIA/{slug_upper}/GENEALOGIA"
    return f"""---
data: {hoje}
data_atualizacao: {agora}
tipo: referencia
status: vigente
area: familia
familias:
  - {slug}
pessoas_comparadas: []
engine: automacao
tags:
  - area/familia
  - familia/{slug}
  - origem/automacao
  - tipo/referencia
---

# Linha do Tempo Comparada — {nome}

> Edite `pessoas_comparadas` acima com os nomes ou wikilinks para comparar lado a lado.
> Voltar ao painel: [[{pasta_rel}/MOC-genealogia-{slug}|Genealogia {nome}]]

```dataviewjs
await dv.view("00_SISTEMA/05_VIEWS/genealogia/timeline-familia", {{
  familia: "{slug}",
  pasta: "{pasta_rel}",
  pessoas: dv.current().pessoas_comparadas || []
}});
```
"""


def _render_painel_noticias(slug: str, nome: str, hoje: str, agora: str) -> str:
    slug_upper = slug.upper()
    pasta_rel = f"30_AREAS/FAMILIA/{slug_upper}/GENEALOGIA"
    return f"""---
data: {hoje}
data_atualizacao: {agora}
tipo: referencia
status: vigente
area: familia
familias:
  - {slug}
engine: automacao
tags:
  - area/familia
  - familia/{slug}
  - origem/automacao
  - tipo/referencia
---

# Noticias, Relatos e Memorias — {nome}

> Voltar ao painel: [[{pasta_rel}/MOC-genealogia-{slug}|Genealogia {nome}]]

```dataviewjs
await dv.view("00_SISTEMA/05_VIEWS/genealogia/feed-noticias", {{
  familia: "{slug}",
  pasta: "{pasta_rel}"
}});
```
"""


def _render_painel_lacunas(slug: str, nome: str, hoje: str, agora: str) -> str:
    slug_upper = slug.upper()
    pasta_rel = f"30_AREAS/FAMILIA/{slug_upper}/GENEALOGIA"
    return f"""---
data: {hoje}
data_atualizacao: {agora}
tipo: referencia
status: vigente
area: familia
familias:
  - {slug}
engine: automacao
tags:
  - area/familia
  - familia/{slug}
  - origem/automacao
  - tipo/referencia
---

# Painel de Lacunas e Buscas — {nome}

> Voltar ao painel: [[{pasta_rel}/MOC-genealogia-{slug}|Genealogia {nome}]]

```dataviewjs
await dv.view("00_SISTEMA/05_VIEWS/genealogia/painel-lacunas", {{
  familia: "{slug}",
  pasta: "{pasta_rel}"
}});
```
"""


def _render_base(slug: str) -> str:
    slug_upper = slug.upper()
    pessoas_folder = f"30_AREAS/FAMILIA/{slug_upper}/GENEALOGIA/PESSOAS"
    return f"""filters:
  and:
    - 'file.inFolder("{pessoas_folder}")'
    - 'cr_type == "person"'
    - 'status != "arquivado"'
views:
  - type: table
    name: Todas as Pessoas
    order:
      - file.name
      - nome_completo
      - born_display
      - died_display
      - confianca
      - status
    sort:
      - property: nome_completo
        direction: ASC
  - type: table
    name: Pendentes de Revisao
    filters:
      and:
        - 'status == "revisar"'
    order:
      - file.name
      - nome_completo
      - confianca
      - born_display
      - died_display
    sort:
      - property: nome_completo
        direction: ASC
  - type: table
    name: Datas e Locais
    order:
      - file.name
      - born_display
      - born_place
      - died_display
      - died_place
      - vivo
    sort:
      - property: born
        direction: ASC
  - type: table
    name: IDs Externos FS e MH
    order:
      - file.name
      - nome_completo
      - familysearch_id
      - myheritage_id
      - gedcom_xref
    sort:
      - property: nome_completo
        direction: ASC
"""


def init_familia(
    slug: str,
    nome: str,
    vault: Path,
    dry_run: bool = False,
    force: bool = False,
) -> list[Path]:
    """Cria a estrutura inicial de um ramo familiar em 30_AREAS/FAMILIA/<SLUG>/GENEALOGIA/."""
    slug_norm = slugify(slug)
    nome_clean = nome.strip() or f"Familia {slug_norm.title()}"
    agora_dt = datetime.now()
    hoje = agora_dt.strftime("%Y-%m-%d")
    agora = agora_dt.strftime("%Y-%m-%d %H:%M")

    base_dir = vault / "30_AREAS" / "FAMILIA" / slug_norm.upper() / "GENEALOGIA"
    arvore_dir = base_dir / "ARVORE"

    alvos: list[tuple[Path, str]] = [
        (
            base_dir / f"MOC-genealogia-{slug_norm}.md",
            _render_moc(slug_norm, nome_clean, hoje, agora),
        ),
        (base_dir / "_VISAO.md", _render_visao(slug_norm, nome_clean, hoje, agora)),
        (
            arvore_dir / f"linha-do-tempo-{slug_norm}.md",
            _render_timeline_familia(slug_norm, nome_clean, hoje, agora),
        ),
        (
            arvore_dir / "linha-do-tempo-comparada.md",
            _render_timeline_comparada(slug_norm, nome_clean, hoje, agora),
        ),
        (
            arvore_dir / "painel-noticias-e-historias.md",
            _render_painel_noticias(slug_norm, nome_clean, hoje, agora),
        ),
        (
            arvore_dir / "painel-lacunas-e-buscas.md",
            _render_painel_lacunas(slug_norm, nome_clean, hoje, agora),
        ),
        (arvore_dir / f"BASE-pessoas-{slug_norm}.base", _render_base(slug_norm)),
    ]

    escritos: list[Path] = []
    for path, content in alvos:
        if path.exists() and not force:
            continue
        if not dry_run:
            atomic_write_text(path, content)
        escritos.append(path)
    return escritos
