---
name: genealogia-capturar-noticia
description: Captura noticias de jornal, materias web (ou notas do Web Clipper em 99_INBOX/NOTAS), cartas, fotografias comentadas e relatos orais em NOTICIAS/, vinculando automaticamente as pessoas citadas, as imagens leves e a linha do tempo.
---

# Skill: Captura de Noticias, Materias e Memorias Familiares

Use esta skill para transformar recortes de jornal, links da web, triagens da pasta de inbox do vault (ex.: `99_INBOX/NOTAS/`, Web Clipper), fotos de familia e causos/entrevistas orais em registros estruturados em `30_AREAS/FAMILIA/<FAMILIA_UPPER>/GENEALOGIA/NOTICIAS/`.

## 1. Triagem e Enquadramento

1. Classifique o `subtipo`: `noticia` | `relato_oral` | `materia_web` | `carta` | `fotografia` | `curiosidade`.
2. Verifique o armazenamento da midia (se houver):
   - Imagem/recorte leve (`<= 5 MB`): salve em `ANEXOS/<YYYY-MM-DD>-<slug>.<ext>` e calcule o `sha256`.
   - Scan/arquivo bruto (`> 5 MB`): armazene na pasta de armazenamento externo privado (ex.: Google Drive) da familia e preencha `url_externa` / observacao de caminho logico.
   - Materia online: preencha `url_externa` com o link canonico e preserve o extrato relevante na nota.
3. Defina `incluir_timeline`:
   - `true` quando representar um marco relevante na vida dos citados ou da familia (aparecera automaticamente na **Linha do Tempo Individual** de cada citado e na **Linha do Tempo da Familia**);
   - `false` quando for duplicata/reimpressao de outro anuncio ja marcado na mesma data.

## 2. Criacao da Nota (`templates/NOTICIA.md`)

Com confirmacao do usuario antes de gravar no vault:
1. Nomeie o arquivo como `<YYYY-MM-DD>-<slug>.md` (use data aproximada ou data da captura se for relato oral atemporal).
2. Preencha o frontmatter completo: `tipo: referencia`, `status: vigente`, `area: familia`, `familias: [<slug>]`, `cr_id: "src-<slug>"`, `cr_type: source`, `subtipo`, `veiculo_ou_origem`, `data_ordenacao`, `data_exibicao`, `precisao`, `local`, `incluir_timeline`, `tipo_evento`, `pessoas: [...]`, e tags `area/familia`, `familia/<slug>`, `tipo/referencia`, `genealogia/noticia`.
3. Transcreva o conteudo integral e destaque pistas novas (enderecos, profissoes, parentes citados, datas).
4. Se a nota veio da pasta de inbox do vault (ex.: Web Clipper), mova ou consolide sem deixar duplicata solta e sem deletar arquivos sem autorizacao (siga regras do vault).

## 3. Validacao

```bash
uv run genealogia refresh --familia <slug>
```
*(Opcional: caso seu vault utilize scripts proprios de governanca/metadados, rode-os tambem apos o `refresh`.)*
