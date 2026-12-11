---
name: genealogia-sugerir-busca
description: Analisa lacunas de uma pessoa ou ramo familiar via `genealogia gaps`, consulta o catalogo de acervos Brasil/Italia/Portugal, gera variacoes ortograficas de sobrenomes e propoe buscas concretas e tarefas no vault.
---

# Skill: Sugestao de Buscas e Fontes para Lacunas Genealogicas

Use esta skill quando faltar uma data, local, filiacao ou certidao primaria para uma pessoa ou ramo familiar.

## 1. Coleta de Diagnostico

1. Execute o analisador de lacunas do CLI:
   ```bash
   uv run genealogia gaps --familia <slug> --json
   ```
2. Leia o catalogo de acervos genealogicos do vault (se configurado no ambiente local do usuario).
3. Confira as pesquisas negativas ja registradas em `PESQUISAS/` e `FONTES/` do ramo para **nao** sugerir reabrir livros ja descartados.

## 2. Estrategia de Expansao de Busca

Para cada alvo selecionado:
1. **Variacoes de nome e sobrenome:** monte variantes foneticas comuns (duplas consoantes `ll/l`, `tt/t`, `nn/n`, `y/i`, `z/s`, troca de vogais finais, supressao do sobrenome de solteira ou grafia aportuguesada).
2. **Pivoteamento por contexto:** liste pistas secundarias disponiveis (conjuge, irmaos, filhos, cunhados, enderecos antigos, cemiterio, profissao, patente militar, paroquia/circunscricao).
3. **Acervos priorizados (gratuitos primeiro):**
   - **Brasil / RJ:** SIAN (distinguir 14 circunscricoes do DF vs. municipios do antigo Estado do RJ como Niteroi/Sao Goncalo/Petropolis), Hemeroteca Digital BN (queries por sobrenome isolado, rua e nomes de parentes), FamilySearch (registros civis e livros de sepultamento da Santa Casa), Museu da Imigracao / Hospedaria (SP).
   - **Italia:** Portale Antenati, FamilySearch Italia, CISEI (Genova), Cognomix (distribuicao geografica do sobrenome para descobrir comune provavel).
   - **Portugal:** Tombo.pt, Digitarq / Arquivos Distritais, passaportes por distrito.
4. Quando o usuario pedir pesquisa ativa ou houver duvida sobre disponibilidade de um fundo especifico, use busca web para confirmar em qual acervo/cartorio digitalizado o periodo esta disponivel.

## 3. Entrega Acionavel

Apresente um plano curto com:
- Top 3–5 buscas ranqueadas por probabilidade e custo zero;
- Queries prontas para colar na Hemeroteca BN, FamilySearch, SIAN ou Antenati;
- Proposta de tarefas no padrao do vault (`- [ ] ... #area/familia #familia/<slug> #pessoa/<slug>` ou nota em `TAREFAS/`), gravando no vault somente apos confirmacao do usuario.
