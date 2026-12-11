---
name: genealogia-registrar
description: Cria ou atualiza fichas de PESSOAS, EVENTOS e FONTES no Vault Obsidian seguindo a taxonomia do vault, o contrato YAML do Charted Roots e simetria estrita entre parentescos, validando ao final com o CLI. Use apos extrair dados de certidoes, livros ou GEDCOMs.
---

# Skill: Registro Estruturado no Vault Genealogico

Ao cadastrar ou atualizar pessoas, eventos ou fontes em `$VAULT_ROOT/30_AREAS/FAMILIA/<FAMILIA_UPPER>/GENEALOGIA/`:

## 1. Regras de Ouro do Modelo

- **Fonte unica de verdade (SSOT):** todos os vinculos vivem no frontmatter YAML de `PESSOAS/`.
- **Matriz canonica do vault:** use sempre `tipo: referencia` (nunca invente `tipo: pessoa` ou `tipo: evento`), `area: familia`, `familias: [<slug>]`, `cr_type: person|event|source|place` e `cr_id` unico (ex.: `<familia>-<slug>`).
- **Status permitido:** `revisar` (pessoa com pendencias) ou `vigente` (nota consolidada).
- **Tags obrigatorias (minusculas, sem acentos):** `area/familia`, `familia/<slug>`, `tipo/referencia`, `genealogia/{pessoa|evento|fonte}` e `pessoa/<slug>` (nas fichas individuais).
- **Nao inventar parentescos:** preencha `father`, `mother`, `spouse` e `children` apenas quando houver prova documental (ou consenso claro indicado como `hipotese`). Parentescos incertos ficam descritos na secao `## Lacunas e Hipoteses em Aberto` do corpo da nota.
- **Datas historicas:** preencha o trio (`born` / `born_display` / `born_precision` e `died` / `died_display` / `died_precision`) com `precisao` em `{exata, mes, ano, aproximada, estimada, antes_de, depois_de, intervalo, desconhecida}`.
- **Privacidade:** toda pessoa deve declarar `vivo: true|false`.
- **Wikilinks:** use sempre caminhos completos do vault (`[[30_AREAS/FAMILIA/<FAMILIA_UPPER>/GENEALOGIA/PESSOAS/<slug>|Nome]]`), nunca caminhos absolutos locais ou URLs `file://`.

## 2. Procedimento Passo a Passo

1. Leia antes os templates em `templates/PESSOA.md`, `templates/EVENTO.md` e `templates/FONTE.md` para preservar campos e a view `dataviewjs` (`timeline-pessoa`).
2. Verifique se a pessoa ja existe (inclusive por `aliases` ou variacoes de sobrenome) antes de criar nova nota — pessoas na intersecao de duas familias vivem em **uma unica nota** com `familias: [familia-a, familia-b]`.
3. Mantenha **simetria bidirecional** ao atualizar vinculos:
   - `father` / `mother` na ficha do filho ↔ `children` na ficha do pai / mae;
   - `spouse` reciproco nas duas fichas.
4. **Peca confirmacao ao usuario antes de escrever no vault** (regra do vault).
5. Apos gravar, valide e atualize Canvas/MOC no terminal:
   ```bash
   uv run genealogia refresh --familia <slug>
   ```
   *(Opcional: caso seu vault utilize validadores proprios de frontmatter, execute-os tambem.)*
6. Se houver erros de simetria, links quebrados ou metadados, corrija antes de encerrar.
