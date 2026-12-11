---
name: genealogia-manutencao
description: Mescla perfis duplicados, remove ou arquiva pessoas e eventos mantendo simetria do YAML, desvincula eventos de timelines e atualiza Canvas/MOC e validacoes do vault. Use sempre antes e depois de limpar duplicatas ou corrigir registros errados em PESSOAS/, EVENTOS/, FONTES/ ou NOTICIAS/.
---

# Skill: Manutencao, Mesclagem e Remocao no Grafo Genealogico

Use os subcomandos deterministas do CLI `genealogia` em `$VAULT_ROOT/30_AREAS/FAMILIA/<FAMILIA_UPPER>/GENEALOGIA/` para nunca deixar links quebrados nem assimetria entre parentescos.

> **Seguranca obrigatoria:**
> - Sempre rode primeiro em **dry-run** (padrao, sem `--apply`), mostre o resumo ao usuario e **peca confirmacao antes de gravar (`--apply`)**.
> - Prefira o modo padrao (`--archive`), que preserva historico em `ARQUIVADOS/` com `status: arquivado` e remove `cr_type` (trocando para `cr_type_arquivado`) em vez de apagar arquivos. Use `--delete` somente quando o usuario pedir exclusao fisica explicita.

## 1. Mesclar Pessoa Duplicada (`origem` → `destino`)

Unifica aliases, IDs externos (`familysearch_id`, `myheritage_id`, `gedcom_xref`), fontes, datas ausentes e parentescos (`father`, `mother`, `spouse`, `children`) na ficha `destino` (preservando dados com `confianca: comprovado` e registrando conflitos no historico), reescreve wikilinks em `PESSOAS/`, `EVENTOS/`, `FONTES/` e `NOTICIAS/`, e arquiva a ficha duplicada.

```bash
# 1. Previa segura (nao grava nada)
uv run genealogia person merge <stem-duplicada> <stem-principal> --familia <slug>

# 2. Aplicar apos confirmacao (padrao: --archive)
uv run genealogia person merge <stem-duplicada> <stem-principal> --familia <slug> --apply
```

## 2. Remover ou Arquivar uma Pessoa (e Registros Relacionados)

Remove a pessoa dos campos `father`, `mother`, `spouse` e `children` dos parentes e de `pessoas:` em `EVENTOS/`, `FONTES/` e `NOTICIAS/`. Eventos em que ela era o unico participante sao arquivados/removidos com `--cascade-events` (sem essa flag, o CLI lista os eventos orfaos como aviso).

```bash
# Previa
uv run genealogia person remove <stem-pessoa> --familia <slug> --cascade-events

# Aplicar apos confirmacao
uv run genealogia person remove <stem-pessoa> --familia <slug> --cascade-events --apply
```

## 3. Remover ou Desvincular um Evento da Timeline

- **Tirar um evento em `EVENTOS/` apenas de 1 pessoa** (mantendo os demais participantes; se ficar sem ninguem, o evento e arquivado):
  ```bash
  uv run genealogia event remove <stem-evento> --familia <slug> --pessoa <stem-pessoa> --apply
  ```
- **Arquivar/remover um evento inteiro em `EVENTOS/`:**
  ```bash
  uv run genealogia event remove <stem-evento> --familia <slug> --apply
  ```
- **Remover uma noticia/fonte em `NOTICIAS/` ou `FONTES/` da timeline** mantendo a nota documental:
  - Com `--pessoa <stem>`: desvincula apenas essa pessoa da lista `pessoas:`.
  - Sem `--pessoa`: define `incluir_timeline: false` (nao apaga a fonte).
- **Marcos automaticos (`Nascimento`, `Obito`, `[Familia]`):** derivam direto de `born`, `died`, `father`, `mother`, `spouse` e `children` na ficha em `PESSOAS/` e somem ao limpar ou corrigir esses campos.

## 4. Atualizar Tudo Apos a Alteracao

Sempre execute ao final:

```bash
uv run genealogia refresh --familia <slug>
```
*(Opcional: caso seu vault possua validador proprio de metadados, execute-o em seguida.)*

O comando `refresh` valida o grafo ativo (`validate`, ignorando `status: arquivado` e `ARQUIVADOS/`), regenera `ARVORE/arvore-<slug>.canvas` e atualiza o campo `estado` no `MOC-genealogia-<slug>.md`. No Obsidian desktop, caso uma aba do **Charted Roots** esteja aberta em cache, clique em *Refresh* na view.
