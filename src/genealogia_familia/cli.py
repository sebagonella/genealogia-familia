"""CLI principal do projeto genealogia-familia."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Annotated

import typer

from genealogia_familia import __version__
from genealogia_familia.bootstrap import init_familia
from genealogia_familia.config import (
    carregar_config,
    exigir_vault,
    obter_familia,
    resolver_vault,
    slugify,
)
from genealogia_familia.graph.canvas_export import export_canvas
from genealogia_familia.graph.gaps import analyze_gaps
from genealogia_familia.graph.gedcom_export import export_gedcom
from genealogia_familia.graph.loader import load_family_graph, load_multi_family_graph
from genealogia_familia.graph.maintenance import (
    MaintenanceReport,
    RemovalMode,
    merge_persons,
    refresh_family,
    remove_event,
    remove_person,
)
from genealogia_familia.graph.validator import validate_family_graph
from genealogia_familia.import_gedcom.reconciler import OrigemGedcom, reconcile_gedcom
from genealogia_familia.ingest.pipeline import ModoIngest, load_preset, run_ingest

app = typer.Typer(
    name="genealogia",
    help=(
        "CLI multi-familia para pesquisa genealogica, ingestao documental "
        "e sincronizacao com Obsidian."
    ),
    no_args_is_help=True,
)
export_app = typer.Typer(
    name="export",
    help="Exportadores a partir do SSOT YAML no vault (Canvas nativo e GEDCOM 5.5.1).",
    no_args_is_help=True,
)
person_app = typer.Typer(
    name="person",
    help="Operacoes de manutencao em fichas de PESSOAS (mesclar duplicados e remover).",
    no_args_is_help=True,
)
event_app = typer.Typer(
    name="event",
    help="Operacoes de manutencao em EVENTOS e marcos de timeline.",
    no_args_is_help=True,
)
app.add_typer(export_app, name="export")
app.add_typer(person_app, name="person")
app.add_typer(event_app, name="event")

_DEFAULT_CONFIG = Path("config/familias.yaml")


def _discover_all_family_dirs(vault_path: Path, fallback_dir: Path) -> list[Path]:
    dirs: list[Path] = []
    fam_root = vault_path / "30_AREAS" / "FAMILIA"
    if fam_root.is_dir():
        for gen_dir in sorted(fam_root.glob("*/GENEALOGIA")):
            if gen_dir.is_dir():
                dirs.append(gen_dir)
    if fallback_dir not in dirs:
        dirs.append(fallback_dir)
    return dirs


def _clean_stem(raw: str) -> str:
    s = raw.strip()
    return s[:-3] if s.lower().endswith(".md") else s


def _emit_maintenance_report(report: MaintenanceReport, *, as_json: bool) -> None:
    if as_json:
        typer.echo(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
        return
    modo_str = "DRY-RUN" if report.dry_run else "APLICADO"
    typer.echo(
        f"[{modo_str}] {report.operation} ({report.familia}, modo={report.mode})\n"
        f"Atualizados: {len(report.updated_files)} | "
        f"Arquivados: {len(report.archived_files)} | "
        f"Deletados: {len(report.deleted_files)}"
    )
    for p in report.updated_files:
        typer.echo(f"  [atualizado] {p}")
    for p in report.archived_files:
        typer.echo(f"  [arquivado]  {p}")
    for p in report.deleted_files:
        typer.echo(f"  [deletado]   {p}")
    for c in report.conflicts:
        typer.echo(f"  [conflito]   {c}")
    for w in report.warnings:
        typer.echo(f"  [aviso]      {w}")


def _resolver_family_dir(
    familia: str,
    config: Path,
    vault_opt: Path | None,
) -> tuple[Path, Path, str, tuple[str, ...]]:
    vault_path = exigir_vault(vault_opt)
    cfg = carregar_config(config)
    fam_cfg = obter_familia(cfg, familia, vault_path=vault_path)
    family_dir = vault_path / fam_cfg.vault_dir
    return vault_path, family_dir, fam_cfg.slug, fam_cfg.sobrenomes_variacoes


@app.command()
def version() -> None:
    """Exibe a versao atual do CLI."""
    typer.echo(f"genealogia-familia {__version__}")


@app.command()
def doctor(
    config: Annotated[
        Path,
        typer.Option(
            "--config",
            "-c",
            help="Caminho do arquivo local de configuracao das familias.",
        ),
    ] = _DEFAULT_CONFIG,
    vault: Annotated[
        Path | None,
        typer.Option(
            "--vault",
            help="Caminho do vault Obsidian (default: $VAULT_ROOT).",
        ),
    ] = None,
) -> None:
    """Verifica ambiente local, dependencias externas, vault e configuracao das familias."""
    typer.echo(f"genealogia-familia v{__version__} — diagnostico de ambiente\n")

    ferramentas = ("git", "uv", "pdftoppm", "pdftotext", "tesseract")
    for bin_name in ferramentas:
        encontrado = shutil.which(bin_name)
        if encontrado:
            status = f"OK ({encontrado})"
        elif bin_name == "tesseract":
            status = "AUSENTE (opcional p/ OCR impresso)"
        else:
            status = "AUSENTE"
        typer.echo(f"  [bin] {bin_name:10s}: {status}")

    vault_path = resolver_vault(vault)
    if vault_path and vault_path.is_dir():
        typer.echo(f"  [vault]         : OK ({vault_path})")
    else:
        typer.echo("  [vault]         : NAO ENCONTRADO (exporte VAULT_ROOT ou passe --vault)")

    if config.is_file():
        app_cfg = carregar_config(config)
        nomes = ", ".join(sorted(app_cfg.familias.keys())) if app_cfg.familias else "(nenhuma)"
        typer.echo(f"  [config]        : OK ({config}) — familias: {nomes}")
        if vault_path:
            for slug, fcfg in sorted(app_cfg.familias.items()):
                alvo = vault_path / fcfg.vault_dir
                ok = alvo.is_dir()
                typer.echo(
                    f"    - {slug:12s}: {'OK' if ok else 'PASTA AUSENTE'} ({fcfg.vault_dir})"
                )
    else:
        typer.echo(
            f"  [config]        : AUSENTE ({config} — copie de config/familias.example.yaml)"
        )


@app.command("init-familia")
def cmd_init_familia(
    slug: Annotated[str, typer.Argument(help="Identificador do ramo familiar (ex.: santos).")],
    nome: Annotated[
        str,
        typer.Option("--nome", "-n", help="Nome de exibicao da familia."),
    ] = "",
    vault: Annotated[
        Path | None,
        typer.Option("--vault", help="Caminho do vault Obsidian (default: $VAULT_ROOT)."),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Simula sem gravar arquivos."),
    ] = False,
    force: Annotated[
        bool,
        typer.Option("--force", help="Sobrescreve arquivos existentes se houver."),
    ] = False,
) -> None:
    """Cria a estrutura inicial padronizada no vault para um novo ramo familiar."""
    try:
        vault_path = exigir_vault(vault)
    except FileNotFoundError as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    slug_clean = slugify(slug)
    nome_eff = nome.strip() or f"Familia {slug_clean.title()}"
    escritos = init_familia(slug_clean, nome_eff, vault_path, dry_run=dry_run, force=force)
    prefixo = "[DRY-RUN] " if dry_run else ""
    typer.echo(f"{prefixo}Ramo '{slug_clean}' — {len(escritos)} arquivo(s) processado(s):")
    for p in escritos:
        typer.echo(f"  - {p.relative_to(vault_path).as_posix()}")


@app.command()
def ingest(
    arquivo: Annotated[Path, typer.Argument(help="PDF, imagem ou arquivo texto a processar.")],
    familia: Annotated[
        str | None,
        typer.Option("--familia", "-f", help="Slug da familia (carrega variacoes de sobrenome)."),
    ] = None,
    modo: Annotated[
        ModoIngest,
        typer.Option("--modo", "-m", help="Modo: auto | texto | impresso | manuscrito."),
    ] = "auto",
    preset: Annotated[
        str,
        typer.Option("--preset", "-p", help="Nome do preset embutido ou caminho YAML."),
    ] = "sian_obito_df_1940s",
    query: Annotated[
        list[str] | None,
        typer.Option("--query", "-q", help="Termo(s) de busca fuzzy (pode repetir)."),
    ] = None,
    checkpoints: Annotated[
        bool,
        typer.Option("--checkpoints", help="Renderiza apenas paginas de checkpoint do livro."),
    ] = False,
    paginas: Annotated[
        str | None,
        typer.Option("--paginas", help="Janela 1-based para fatiar (ex.: 20-90)."),
    ] = None,
    strips: Annotated[
        bool,
        typer.Option("--strips", help="Gera tiras compactas (strip_box) na janela informada."),
    ] = False,
    force: Annotated[
        bool,
        typer.Option("--force", help="Ignora cache SHA-256 e reprocessa."),
    ] = False,
    work_dir: Annotated[
        Path,
        typer.Option("--work-dir", help="Diretorio local de cache e pranchas."),
    ] = Path(".work"),
    config: Annotated[
        Path,
        typer.Option("--config", "-c", help="Arquivo de configuracao das familias."),
    ] = _DEFAULT_CONFIG,
    as_json: Annotated[
        bool,
        typer.Option("--json", help="Emite saida estruturada JSON."),
    ] = False,
) -> None:
    """Executa pipeline economico de ingestao documental (Niveis 0, 1 e 2)."""
    extra_vars: tuple[str, ...] = ()
    if familia:
        app_cfg = carregar_config(config)
        fcfg = app_cfg.familias.get(slugify(familia))
        if fcfg is not None:
            extra_vars = fcfg.sobrenomes_variacoes

    try:
        preset_cfg = load_preset(preset)
        res = run_ingest(
            source_path=arquivo,
            preset=preset_cfg,
            work_dir=work_dir,
            modo=modo,
            queries=query or [],
            extra_variacoes=extra_vars,
            checkpoints=checkpoints,
            paginas=paginas,
            strips=strips,
            force=force,
        )
    except (FileNotFoundError, ValueError) as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    if as_json:
        typer.echo(json.dumps(res.to_dict(), indent=2, ensure_ascii=False))
        return

    cache_lbl = "SIM (0 reprocessamento)" if res.cached else "NAO"
    typer.echo(
        f"Arquivo: {res.arquivo}\n"
        f"SHA-256: {res.sha256[:16]}... | Paginas: {res.total_paginas} | "
        f"Modo: {res.modo_efetivo} (Nivel {res.nivel_executado}) | Cache: {cache_lbl}"
    )
    typer.echo(f"Texto embutido: {res.has_text_layer} | OCR: {res.ocr_status}")
    if res.matches:
        typer.echo(f"Ocorrencias fuzzy ({len(res.matches)}):")
        for m in res.matches:
            typer.echo(f"  - p.{m.pagina} [{m.termo} score={m.score}]: {m.trecho}")
    if res.artefatos:
        typer.echo(f"Artefatos ({len(res.artefatos)}):")
        for art in res.artefatos[:10]:
            typer.echo(f"  - {art}")
        if len(res.artefatos) > 10:
            typer.echo(f"  ... e mais {len(res.artefatos) - 10} arquivo(s)")
    if res.manifest_path:
        typer.echo(f"Manifesto: {res.manifest_path}")
    for obs in res.observacoes:
        typer.echo(f"Obs: {obs}")


@app.command("import-gedcom")
def cmd_import_gedcom(
    arquivo: Annotated[
        Path,
        typer.Argument(help="Arquivo .ged exportado (MyHeritage/FamilySearch)."),
    ],
    familia: Annotated[str, typer.Option("--familia", "-f", help="Slug da familia destino.")],
    origem: Annotated[
        OrigemGedcom,
        typer.Option("--origem", help="Origem: myheritage | familysearch | outro."),
    ] = "outro",
    apply: Annotated[
        bool,
        typer.Option("--apply", help="Grava notas no vault (sem --apply roda apenas dry-run)."),
    ] = False,
    ignorar_xref: Annotated[
        list[str] | None,
        typer.Option(
            "--ignorar-xref",
            help="Xref(s) INDI a ignorar na importacao (ex.: @I500010@).",
        ),
    ] = None,
    config: Annotated[
        Path,
        typer.Option("--config", "-c", help="Arquivo de configuracao das familias."),
    ] = _DEFAULT_CONFIG,
    vault: Annotated[
        Path | None,
        typer.Option("--vault", help="Caminho do vault Obsidian (default: $VAULT_ROOT)."),
    ] = None,
    as_json: Annotated[
        bool,
        typer.Option("--json", help="Emite saida estruturada JSON."),
    ] = False,
) -> None:
    """Reconcilia GEDCOM 5.5.1 contra o vault (dry-run por padrao; protege 'comprovado')."""
    try:
        vault_path, family_dir, slug, _ = _resolver_family_dir(familia, config, vault)
        if not arquivo.is_file():
            raise FileNotFoundError(f"Arquivo GEDCOM nao encontrado: {arquivo}")
        report = reconcile_gedcom(
            gedcom_path=arquivo,
            family_dir=family_dir,
            familia_slug=slug,
            origem=origem,
            vault_root=vault_path,
            apply=apply,
            ignore_xrefs=set(ignorar_xref or []),
        )
    except (FileNotFoundError, KeyError, ValueError) as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    if as_json:
        typer.echo(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
        return

    modo_str = "DRY-RUN" if report.dry_run else "APLICADO"
    ign_str = f" | Ignorados: {report.ignorados}" if report.ignorados else ""
    typer.echo(
        f"[{modo_str}] Reconciliacao GEDCOM ({report.origem}) -> {report.familia}\n"
        f"Total INDI: {report.total_gedcom} | Novas: {report.novas} | "
        f"Matches: {report.matches_exatos} | Duplicatas possiveis: {report.possiveis_duplicatas} | "
        f"Conflitos: {report.conflitos}{ign_str}"
    )
    for act in report.actions:
        extra = f" | conflitos: {'; '.join(act.conflicts)}" if act.conflicts else ""
        typer.echo(
            f"  - [{act.kind}] {act.ged_xref} ({act.ged_name}) -> {act.target_stem} "
            f"[{act.match_reason}]{extra}"
        )


@app.command()
def validate(
    familia: Annotated[
        str | None,
        typer.Option("--familia", "-f", help="Slug da familia a validar."),
    ] = None,
    todas: Annotated[
        bool,
        typer.Option("--todas", help="Valida todos os ramos em 30_AREAS/FAMILIA/*/GENEALOGIA."),
    ] = False,
    config: Annotated[
        Path,
        typer.Option("--config", "-c", help="Arquivo de configuracao das familias."),
    ] = _DEFAULT_CONFIG,
    vault: Annotated[
        Path | None,
        typer.Option("--vault", help="Caminho do vault Obsidian (default: $VAULT_ROOT)."),
    ] = None,
    as_json: Annotated[
        bool,
        typer.Option("--json", help="Emite saida estruturada JSON."),
    ] = False,
) -> None:
    """Valida metadados do vault, links quebrados, simetria de parentesco, ciclos e datas."""
    if not familia and not todas:
        typer.echo("Erro: informe --familia <slug> ou --todas.", err=True)
        raise typer.Exit(code=2)

    try:
        vault_path = exigir_vault(vault)
        targets: list[tuple[str, Path]] = []
        if todas:
            fam_root = vault_path / "30_AREAS" / "FAMILIA"
            if fam_root.is_dir():
                for gen_dir in sorted(fam_root.glob("*/GENEALOGIA")):
                    if gen_dir.is_dir():
                        targets.append((gen_dir.parent.name.lower(), gen_dir))
        elif familia is not None:
            _, fdir, slug, _ = _resolver_family_dir(familia, config, vault_path)
            targets.append((slug, fdir))
    except (FileNotFoundError, KeyError) as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    if todas:
        unified_graph = load_multi_family_graph([fdir for _, fdir in targets], vault_path)
        all_issues = validate_family_graph(unified_graph, vault_path)
        errors_count = sum(1 for i in all_issues if i.severity == "error")
        warnings_count = sum(1 for i in all_issues if i.severity == "warning")
        summaries = [
            {
                "familia": "todas (" + ", ".join(slug for slug, _ in targets) + ")",
                "pessoas": len(unified_graph.persons_by_stem),
                "eventos": len(unified_graph.events_by_stem),
                "fontes": len(unified_graph.sources_by_stem),
                "errors": errors_count,
                "warnings": warnings_count,
            }
        ]
    else:
        all_issues = []
        summaries = []
        for slug, fdir in targets:
            graph = load_family_graph(fdir, vault_path)
            issues = validate_family_graph(graph, vault_path)
            all_issues.extend(issues)
            summaries.append(
                {
                    "familia": slug,
                    "pessoas": len(graph.persons_by_stem),
                    "eventos": len(graph.events_by_stem),
                    "fontes": len(graph.sources_by_stem),
                    "errors": sum(1 for i in issues if i.severity == "error"),
                    "warnings": sum(1 for i in issues if i.severity == "warning"),
                }
            )
        errors_count = sum(1 for i in all_issues if i.severity == "error")
        warnings_count = sum(1 for i in all_issues if i.severity == "warning")

    if as_json:
        typer.echo(
            json.dumps(
                {
                    "summaries": summaries,
                    "errors": errors_count,
                    "warnings": warnings_count,
                    "issues": [i.to_dict() for i in all_issues],
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        if errors_count > 0:
            raise typer.Exit(code=1)
        return

    for s in summaries:
        typer.echo(
            f"Validacao '{s['familia']}': {s['pessoas']} pessoas, {s['eventos']} eventos, "
            f"{s['fontes']} fontes -> {s['errors']} erro(s), {s['warnings']} aviso(s)"
        )
    for iss in all_issues:
        typer.echo(f"  [{iss.severity.upper()}] {iss.code} ({iss.path}): {iss.message}")

    if errors_count > 0:
        raise typer.Exit(code=1)


@export_app.command("canvas")
def cmd_export_canvas(
    familia: Annotated[str, typer.Option("--familia", "-f", help="Slug da familia.")],
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Arquivo .canvas destino (default: ARVORE/arvore-<familia>.canvas).",
        ),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Calcula estrutura sem gravar arquivo."),
    ] = False,
    config: Annotated[
        Path,
        typer.Option("--config", "-c", help="Arquivo de configuracao das familias."),
    ] = _DEFAULT_CONFIG,
    vault: Annotated[
        Path | None,
        typer.Option("--vault", help="Caminho do vault Obsidian (default: $VAULT_ROOT)."),
    ] = None,
) -> None:
    """Gera arquivo JSON Canvas 1.0 da arvore genealogica a partir do YAML das pessoas."""
    try:
        vault_path, family_dir, slug, _ = _resolver_family_dir(familia, config, vault)
    except (FileNotFoundError, KeyError) as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    graph = load_family_graph(family_dir, vault_path)
    out_path = output or (family_dir / "ARVORE" / f"arvore-{slug}.canvas")
    data = export_canvas(graph, out_path, dry_run=dry_run)
    prefixo = "[DRY-RUN] " if dry_run else ""
    typer.echo(
        f"{prefixo}Canvas gerado: {out_path} "
        f"({len(data['nodes'])} nos, {len(data['edges'])} arestas)"
    )


@export_app.command("gedcom")
def cmd_export_gedcom(
    familia: Annotated[str, typer.Option("--familia", "-f", help="Slug da familia.")],
    output: Annotated[Path, typer.Option("--output", "-o", help="Arquivo .ged de saida.")],
    ocultar_vivos: Annotated[
        bool,
        typer.Option(
            "--ocultar-vivos/--incluir-vivos",
            help="Redige dados de pessoas com vivo: true (default: ocultar).",
        ),
    ] = True,
    config: Annotated[
        Path,
        typer.Option("--config", "-c", help="Arquivo de configuracao das familias."),
    ] = _DEFAULT_CONFIG,
    vault: Annotated[
        Path | None,
        typer.Option("--vault", help="Caminho do vault Obsidian (default: $VAULT_ROOT)."),
    ] = None,
) -> None:
    """Exporta o ramo familiar para GEDCOM 5.5.1 UTF-8."""
    try:
        vault_path, family_dir, _, _ = _resolver_family_dir(familia, config, vault)
    except (FileNotFoundError, KeyError) as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    graph = load_family_graph(family_dir, vault_path)
    export_gedcom(graph, output, ocultar_vivos=ocultar_vivos)
    typer.echo(
        f"GEDCOM 5.5.1 exportado: {output} ({len(graph.persons_by_stem)} individuos, "
        f"ocultar_vivos={ocultar_vivos})"
    )


@app.command()
def gaps(
    familia: Annotated[str, typer.Option("--familia", "-f", help="Slug da familia.")],
    config: Annotated[
        Path,
        typer.Option("--config", "-c", help="Arquivo de configuracao das familias."),
    ] = _DEFAULT_CONFIG,
    vault: Annotated[
        Path | None,
        typer.Option("--vault", help="Caminho do vault Obsidian (default: $VAULT_ROOT)."),
    ] = None,
    as_json: Annotated[
        bool,
        typer.Option("--json", help="Emite saida estruturada JSON."),
    ] = False,
) -> None:
    """Lista lacunas por pessoa e sugere acervos historicos priorizados."""
    try:
        vault_path, family_dir, slug, _ = _resolver_family_dir(familia, config, vault)
    except (FileNotFoundError, KeyError) as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    graph = load_family_graph(family_dir, vault_path)
    report = analyze_gaps(graph)
    if as_json:
        payload_gaps = {
            "familia": slug,
            "total_com_lacunas": len(report),
            "itens": [g.to_dict() for g in report],
        }
        typer.echo(json.dumps(payload_gaps, indent=2, ensure_ascii=False))
        return

    typer.echo(f"Lacunas de pesquisa — '{slug}' ({len(report)} pessoa(s)):")
    for item in report:
        typer.echo(
            f"  - [prio {item.score_prioridade}] {item.nome_completo} ({item.confianca}): "
            f"{', '.join(item.lacunas)}"
        )
        if item.acervos_sugeridos:
            typer.echo(f"      Sugestoes: {' | '.join(item.acervos_sugeridos)}")


@person_app.command("merge")
def cmd_person_merge(
    origem: Annotated[str, typer.Argument(help="Stem da pessoa duplicada a mesclar.")],
    destino: Annotated[str, typer.Argument(help="Stem da pessoa principal que permanecera.")],
    familia: Annotated[str, typer.Option("--familia", "-f", help="Slug da familia.")],
    archive: Annotated[
        bool,
        typer.Option(
            "--archive/--delete",
            help="Arquiva a ficha duplicada em ARQUIVADOS/ (padrao) ou apaga o arquivo.",
        ),
    ] = True,
    apply: Annotated[
        bool,
        typer.Option("--apply", help="Aplica mudancas no vault (sem --apply roda apenas dry-run)."),
    ] = False,
    config: Annotated[
        Path,
        typer.Option("--config", "-c", help="Arquivo de configuracao das familias."),
    ] = _DEFAULT_CONFIG,
    vault: Annotated[
        Path | None,
        typer.Option("--vault", help="Caminho do vault Obsidian (default: $VAULT_ROOT)."),
    ] = None,
    as_json: Annotated[
        bool,
        typer.Option("--json", help="Emite saida estruturada JSON."),
    ] = False,
) -> None:
    """Mescla pessoa duplicada em outra ficha mantendo links, fontes e simetria."""
    mode: RemovalMode = "archive" if archive else "delete"
    try:
        vault_path, family_dir, slug, _ = _resolver_family_dir(familia, config, vault)
        all_dirs = _discover_all_family_dirs(vault_path, family_dir)
        report = merge_persons(
            all_dirs,
            family_dir,
            vault_path,
            slug,
            _clean_stem(origem),
            _clean_stem(destino),
            mode=mode,
            apply=apply,
        )
    except (FileNotFoundError, KeyError, ValueError) as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    _emit_maintenance_report(report, as_json=as_json)


@person_app.command("remove")
def cmd_person_remove(
    pessoa: Annotated[str, typer.Argument(help="Stem da pessoa a remover ou arquivar.")],
    familia: Annotated[str, typer.Option("--familia", "-f", help="Slug da familia.")],
    cascade_events: Annotated[
        bool,
        typer.Option(
            "--cascade-events",
            help="Arquiva/remove tambem eventos que ficarem sem participantes.",
        ),
    ] = False,
    archive: Annotated[
        bool,
        typer.Option(
            "--archive/--delete",
            help="Arquiva a ficha em ARQUIVADOS/ (padrao) ou apaga o arquivo.",
        ),
    ] = True,
    apply: Annotated[
        bool,
        typer.Option("--apply", help="Aplica mudancas no vault (sem --apply roda apenas dry-run)."),
    ] = False,
    config: Annotated[
        Path,
        typer.Option("--config", "-c", help="Arquivo de configuracao das familias."),
    ] = _DEFAULT_CONFIG,
    vault: Annotated[
        Path | None,
        typer.Option("--vault", help="Caminho do vault Obsidian (default: $VAULT_ROOT)."),
    ] = None,
    as_json: Annotated[
        bool,
        typer.Option("--json", help="Emite saida estruturada JSON."),
    ] = False,
) -> None:
    """Remove/arquiva uma pessoa e limpa todas as referencias em parentes, eventos e fontes."""
    mode: RemovalMode = "archive" if archive else "delete"
    try:
        vault_path, family_dir, slug, _ = _resolver_family_dir(familia, config, vault)
        all_dirs = _discover_all_family_dirs(vault_path, family_dir)
        report = remove_person(
            all_dirs,
            family_dir,
            vault_path,
            slug,
            _clean_stem(pessoa),
            cascade_events=cascade_events,
            mode=mode,
            apply=apply,
        )
    except (FileNotFoundError, KeyError, ValueError) as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    _emit_maintenance_report(report, as_json=as_json)


@event_app.command("remove")
def cmd_event_remove(
    evento: Annotated[str, typer.Argument(help="Stem do evento (ou noticia/fonte).")],
    familia: Annotated[str, typer.Option("--familia", "-f", help="Slug da familia.")],
    pessoa: Annotated[
        str | None,
        typer.Option("--pessoa", "-p", help="Desvincula apenas esta pessoa do evento/noticia."),
    ] = None,
    archive: Annotated[
        bool,
        typer.Option(
            "--archive/--delete",
            help="Arquiva o evento em ARQUIVADOS/ (padrao) ou apaga o arquivo.",
        ),
    ] = True,
    apply: Annotated[
        bool,
        typer.Option("--apply", help="Aplica mudancas no vault (sem --apply roda apenas dry-run)."),
    ] = False,
    config: Annotated[
        Path,
        typer.Option("--config", "-c", help="Arquivo de configuracao das familias."),
    ] = _DEFAULT_CONFIG,
    vault: Annotated[
        Path | None,
        typer.Option("--vault", help="Caminho do vault Obsidian (default: $VAULT_ROOT)."),
    ] = None,
    as_json: Annotated[
        bool,
        typer.Option("--json", help="Emite saida estruturada JSON."),
    ] = False,
) -> None:
    """Remove um evento (ou desvincula uma pessoa especifica mantendo os demais)."""
    mode: RemovalMode = "archive" if archive else "delete"
    try:
        vault_path, family_dir, slug, _ = _resolver_family_dir(familia, config, vault)
        all_dirs = _discover_all_family_dirs(vault_path, family_dir)
        report = remove_event(
            all_dirs,
            family_dir,
            vault_path,
            slug,
            _clean_stem(evento),
            person_stem=_clean_stem(pessoa) if pessoa else None,
            mode=mode,
            apply=apply,
        )
    except (FileNotFoundError, KeyError, ValueError) as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    _emit_maintenance_report(report, as_json=as_json)


@app.command("refresh")
def cmd_refresh(
    familia: Annotated[str, typer.Option("--familia", "-f", help="Slug da familia.")],
    atualizar_moc: Annotated[
        bool,
        typer.Option(
            "--atualizar-moc/--sem-moc",
            help="Atualiza o campo 'estado' no MOC da familia (padrao: atualizar).",
        ),
    ] = True,
    config: Annotated[
        Path,
        typer.Option("--config", "-c", help="Arquivo de configuracao das familias."),
    ] = _DEFAULT_CONFIG,
    vault: Annotated[
        Path | None,
        typer.Option("--vault", help="Caminho do vault Obsidian (default: $VAULT_ROOT)."),
    ] = None,
    as_json: Annotated[
        bool,
        typer.Option("--json", help="Emite saida estruturada JSON."),
    ] = False,
) -> None:
    """Revalida o grafo, regenera o Canvas e atualiza o estado no MOC da familia."""
    try:
        vault_path, family_dir, slug, _ = _resolver_family_dir(familia, config, vault)
        all_dirs = _discover_all_family_dirs(vault_path, family_dir)
        report = refresh_family(
            family_dir,
            vault_path,
            slug,
            all_family_dirs=all_dirs,
            update_moc=atualizar_moc,
        )
    except (FileNotFoundError, KeyError, ValueError) as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    if as_json:
        typer.echo(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
        if report.errors > 0:
            raise typer.Exit(code=1)
        return

    moc_str = "sim" if report.moc_updated else "nao"
    typer.echo(
        f"Refresh '{report.familia}': {report.pessoas} pessoas, {report.eventos} eventos, "
        f"{report.fontes} fontes, {report.pesquisas} pesquisas\n"
        f"Canvas: {report.canvas_path} ({report.canvas_nodes} nos, "
        f"{report.canvas_edges} arestas) | MOC atualizado: {moc_str}\n"
        f"Validacao: {report.errors} erro(s), {report.warnings} aviso(s)"
    )
    for iss in report.issues:
        typer.echo(f"  [{iss['severity'].upper()}] {iss['code']} ({iss['path']}): {iss['message']}")

    if report.errors > 0:
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
