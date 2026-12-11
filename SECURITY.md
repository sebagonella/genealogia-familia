# Politica de Seguranca e Privacidade (`genealogia-familia`)

## Modelo de Privacidade

O projeto **genealogia-familia** foi arquitetado em 3 camadas para que **nenhum dado pessoal real (PII)** precise ser versionado neste repositorio:

1. **Repositorio Git (publico):** apenas codigo Python, templates Markdown, views DataviewJS, skills genericas e fixtures sinteticas.
2. **Vault Obsidian do usuario (`$VAULT_ROOT`):** notas de pessoas, eventos, fontes, noticias e anexos leves mantidos sob controle local do usuario.
3. **Armazenamento externo privado:** documentos originais grandes, imagens brutas e copias privadas.

### Protecoes para Pessoas Vivas

- Fichas em `PESSOAS/` declaram `vivo: true|false`.
- `genealogia export gedcom` aplica `--ocultar-vivos` por padrao, omitindo nome completo e datas de pessoas marcadas com `vivo: true`.
- Documentos recentes ou financeiros de pessoas vivas nao devem ser replicados para fora de diretorios privados.

## Reportando Vulnerabilidades ou Exposicao Acidental de Dados

Caso identifique uma falha de seguranca ou qualquer exposicao acidental de dados pessoais neste repositorio:

1. **Nao** exponha os dados sensiveis novamente em comentarios publicos.
2. Utilize **GitHub Security Advisories** (aba *Security -> Advisories* do repositorio) ou abra uma Issue indicando apenas o arquivo/commit afetado sem reproduzir o dado sensivel.

Para auditoria local continua em clones conectados a acervos reais, execute `python3 scripts/sync-pii-denylist.py` + `bash scripts/check-pii.sh --all` e ative os hooks com `git config core.hooksPath .githooks`.
