# AGENTS.md — `genealogia-familia`

A fonte unica de verdade das regras deste repositorio e o `CLAUDE.md`.
Para customizacoes locais do vault pessoal, consulte `CLAUDE.local.md` (gitignored, se presente).
Em conflito entre `CLAUDE.md` e `docs/`, o `CLAUDE.md` vence.

## Regras Essenciais para Agentes

- Leia `CLAUDE.md` na raiz antes de agir no repositorio.
- Zero PII e zero binarios no Git: antes de todo commit/PR, rode `bash scripts/check-pii.sh --all`, `uv run ruff check src tests`, `uv run mypy src tests` e `uv run pytest`.
- Use apenas dados sinteticos (`silva`, `santos`, `oliveira`, `alves`, `costa`) em testes e exemplos.
- Skills compartilhadas ficam em `.claude/skills/` e sao registradas via `.agents/skills.json`.
