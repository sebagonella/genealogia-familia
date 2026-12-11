"""Pipeline economico de ingestao documental (Niveis 0, 1 e 2)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

import pymupdf
import yaml
from PIL import Image, ImageDraw
from rapidfuzz import fuzz

from genealogia_familia.config import normalizar_texto
from genealogia_familia.ingest.cache import IngestCache, sha256_file
from genealogia_familia.models import atomic_write_text

ModoIngest = Literal["auto", "texto", "impresso", "manuscrito"]

_TEXT_EXTS = {".txt", ".md", ".csv", ".html", ".htm"}
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp"}


@dataclass(frozen=True)
class PresetConfig:
    """Perfil de recorte e renderizacao para livros digitalizados."""

    name: str
    description: str = ""
    render_dpi: int = 125
    crop_box: tuple[float, float, float, float] = (0.03, 0.08, 0.97, 0.97)
    strip_box: tuple[float, float, float, float] = (0.05, 0.20, 0.97, 0.65)
    sheet_cols: int = 2
    sheet_rows: int = 2
    sheet_cell_width: int = 960
    strip_per_sheet: int = 12
    strip_cell_width: int = 900
    jpeg_quality: int = 85
    checkpoint_ratios: tuple[float, ...] = (0.02, 0.25, 0.50, 0.75, 0.99)
    min_first_page: int = 1


@dataclass
class TextMatch:
    """Ocorrencia textual ou fuzzy encontrada em pagina ou documento."""

    pagina: int
    termo: str
    score: float
    trecho: str


@dataclass
class IngestResult:
    """Resultado consolidado da execucao do pipeline de ingestao."""

    arquivo: str
    sha256: str
    modo_efetivo: str
    nivel_executado: int
    cached: bool
    total_paginas: int
    has_text_layer: bool
    ocr_status: str
    matches: list[TextMatch] = field(default_factory=list)
    artefatos: list[str] = field(default_factory=list)
    manifest_path: str = ""
    observacoes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Converte resultado para dicionario serializavel em JSON."""
        data = asdict(self)
        data["matches"] = [asdict(m) for m in self.matches]
        return data


def _presets_dir() -> Path:
    return Path(__file__).resolve().parent / "presets"


def _to_box(
    raw: Any,
    default: tuple[float, float, float, float],
) -> tuple[float, float, float, float]:
    if isinstance(raw, list) and len(raw) == 4:
        return (float(raw[0]), float(raw[1]), float(raw[2]), float(raw[3]))
    return default


def load_preset(preset_name_or_path: str) -> PresetConfig:
    """Carrega preset embutido pelo nome ou por caminho para arquivo YAML."""
    candidate = Path(preset_name_or_path)
    if candidate.is_file():
        path = candidate
    else:
        nome = preset_name_or_path.removesuffix(".yaml")
        path = _presets_dir() / f"{nome}.yaml"
        if not path.is_file():
            msg = f"Preset nao encontrado: {preset_name_or_path}"
            raise FileNotFoundError(msg)

    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    ratios_raw = raw.get("checkpoint_ratios", [0.02, 0.25, 0.50, 0.75, 0.99])
    ratios = (
        tuple(float(r) for r in ratios_raw)
        if isinstance(ratios_raw, list)
        else (0.02, 0.5, 0.99)
    )
    return PresetConfig(
        name=str(raw.get("name", path.stem)),
        description=str(raw.get("description", "")),
        render_dpi=int(raw.get("render_dpi", 125)),
        crop_box=_to_box(raw.get("crop_box"), (0.03, 0.08, 0.97, 0.97)),
        strip_box=_to_box(raw.get("strip_box"), (0.05, 0.20, 0.97, 0.65)),
        sheet_cols=int(raw.get("sheet_cols", 2)),
        sheet_rows=int(raw.get("sheet_rows", 2)),
        sheet_cell_width=int(raw.get("sheet_cell_width", 960)),
        strip_per_sheet=int(raw.get("strip_per_sheet", 12)),
        strip_cell_width=int(raw.get("strip_cell_width", 900)),
        jpeg_quality=int(raw.get("jpeg_quality", 85)),
        checkpoint_ratios=ratios,
        min_first_page=int(raw.get("min_first_page", 1)),
    )


def parse_page_range(raw: str, total_pages: int) -> tuple[int, int]:
    """Valida e converte intervalo ``INICIO-FIM`` ou pagina unica ``N`` (1-based)."""
    limpo = raw.strip()
    if m := re.match(r"^(\d+)-(\d+)$", limpo):
        start, end = int(m.group(1)), int(m.group(2))
    elif m := re.match(r"^(\d+)$", limpo):
        start = end = int(m.group(1))
    else:
        msg = f"Intervalo de paginas invalido: '{raw}'. Use INICIO-FIM (ex.: 20-90)."
        raise ValueError(msg)

    if start < 1 or end < start or end > total_pages:
        msg = f"Paginas fora do limite do PDF (1..{total_pages}): {start}-{end}."
        raise ValueError(msg)
    return start, end


def search_fuzzy_in_text(
    text: str,
    terms: list[str],
    pagina: int = 1,
    threshold: int = 82,
) -> list[TextMatch]:
    """Busca termos com tolerancia a erros tipograficos e variacoes de grafia."""
    if not text.strip() or not terms:
        return []

    matches: list[TextMatch] = []
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        lines = [text.strip()]

    for termo in terms:
        termo_norm = normalizar_texto(termo)
        if not termo_norm:
            continue
        melhor_score = 0.0
        melhor_trecho = ""
        for ln in lines:
            ln_norm = normalizar_texto(ln)
            if termo_norm in ln_norm:
                melhor_score = 100.0
                melhor_trecho = ln[:160]
                break
            score = float(fuzz.partial_ratio(termo_norm, ln_norm))
            if score > melhor_score:
                melhor_score = score
                melhor_trecho = ln[:160]
        if melhor_score >= threshold:
            matches.append(
                TextMatch(
                    pagina=pagina,
                    termo=termo,
                    score=round(melhor_score, 1),
                    trecho=melhor_trecho,
                )
            )
    return matches


def _run_tesseract_ocr(image_path: Path) -> tuple[str, str]:
    """Executa OCR offline com Tesseract apenas para material impresso."""
    tess_bin = shutil.which("tesseract")
    if tess_bin is None:
        return "", "tesseract_ausente"

    for lang_args in (["-l", "por"], []):
        proc = subprocess.run(
            [tess_bin, str(image_path), "stdout", *lang_args],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            return proc.stdout, "ok"
    return "", "ocr_erro"


def _render_pdf_page(doc: pymupdf.Document, page_num_1based: int, dpi: int, out_jpg: Path) -> Path:
    if out_jpg.is_file():
        return out_jpg
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    page = doc.load_page(page_num_1based - 1)  # type: ignore[no-untyped-call]
    zoom = dpi / 72.0
    matrix = pymupdf.Matrix(zoom, zoom)  # type: ignore[no-untyped-call]
    pix = page.get_pixmap(matrix=matrix, alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    img.save(out_jpg, format="JPEG", quality=88)
    return out_jpg


def _crop_and_label(
    page_jpg: Path,
    label: str,
    box: tuple[float, float, float, float],
    target_width: int,
) -> Image.Image:
    with Image.open(page_jpg) as raw:
        im = raw.convert("RGB")
        w, h = im.size
        left = int(w * box[0])
        top = int(h * box[1])
        right = max(left + 10, int(w * box[2]))
        bottom = max(top + 10, int(h * box[3]))
        cropped = im.crop((left, top, right, bottom))
        ratio = target_width / max(1, cropped.width)
        resized = cropped.resize(
            (target_width, max(1, int(cropped.height * ratio))),
            Image.Resampling.LANCZOS,
        )
        draw = ImageDraw.Draw(resized)
        badge_w = min(resized.width, max(90, len(label) * 8 + 18))
        draw.rectangle([0, 0, badge_w, 26], fill=(255, 255, 175), outline=(180, 0, 0))
        draw.text((6, 6), label, fill=(180, 0, 0))
        return resized


def _build_grid_sheet(
    cells: list[Image.Image],
    cols: int,
    out_path: Path,
    quality: int,
) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cw = max(c.width for c in cells)
    ch = max(c.height for c in cells)
    actual_cols = min(cols, len(cells))
    rows = (len(cells) + actual_cols - 1) // actual_cols
    canvas = Image.new(
        "RGB",
        (cw * actual_cols + 8 * (actual_cols - 1), ch * rows + 8 * (rows - 1)),
        (85, 85, 85),
    )
    for idx, cell in enumerate(cells):
        r, col = divmod(idx, actual_cols)
        canvas.paste(cell, (col * (cw + 8), r * (ch + 8)))
    canvas.save(out_path, format="JPEG", quality=quality)
    return out_path


def _select_checkpoint_pages(total_pages: int, preset: PresetConfig) -> list[int]:
    if total_pages <= 1:
        return [1]
    first_pg = preset.min_first_page if total_pages >= preset.min_first_page * 2 else 1
    pages: list[int] = [first_pg]
    for ratio in preset.checkpoint_ratios:
        pg = max(1, min(total_pages, round(total_pages * ratio)))
        if pg not in pages:
            pages.append(pg)
    if total_pages not in pages:
        pages.append(total_pages)
    return sorted(pages)


def _merge_search_terms(queries: list[str], extra_variacoes: tuple[str, ...]) -> list[str]:
    merged: list[str] = []
    for item in [*queries, *extra_variacoes]:
        limpo = item.strip()
        if limpo and limpo not in merged:
            merged.append(limpo)
    return merged


def run_ingest(
    source_path: Path,
    preset: PresetConfig,
    work_dir: Path,
    modo: ModoIngest = "auto",
    queries: list[str] | None = None,
    extra_variacoes: tuple[str, ...] = (),
    checkpoints: bool = False,
    paginas: str | None = None,
    strips: bool = False,
    force: bool = False,
) -> IngestResult:
    """Executa o pipeline de ingestao em cascata (Niveis 0, 1 e 2) com cache SHA-256."""
    src = source_path.expanduser().resolve()
    if not src.is_file():
        msg = f"Arquivo nao encontrado: {src}"
        raise FileNotFoundError(msg)

    sha = sha256_file(src)
    terms = _merge_search_terms(queries or [], extra_variacoes)
    has_tess = shutil.which("tesseract") is not None
    op_key = (
        f"m={modo}|p={preset.name}|cp={checkpoints}|pg={paginas or ''}|"
        f"st={strips}|q={','.join(sorted(terms))}|tess={has_tess}"
    )

    cache = IngestCache(work_dir / "cache_index.json")
    if not force and (cached := cache.get(sha, op_key)) is not None:
        matches = [TextMatch(**m) for m in cached.get("matches", [])]
        return IngestResult(
            arquivo=str(src),
            sha256=sha,
            modo_efetivo=str(cached.get("modo_efetivo", modo)),
            nivel_executado=int(cached.get("nivel_executado", 0)),
            cached=True,
            total_paginas=int(cached.get("total_paginas", 1)),
            has_text_layer=bool(cached.get("has_text_layer", False)),
            ocr_status=str(cached.get("ocr_status", "nao_aplicavel")),
            matches=matches,
            artefatos=[str(a) for a in cached.get("artefatos", [])],
            manifest_path=str(cached.get("manifest_path", "")),
            observacoes=[str(o) for o in cached.get("observacoes", [])],
        )

    ext = src.suffix.lower()
    if ext in _TEXT_EXTS:
        texto = src.read_text(encoding="utf-8", errors="replace")
        matches = search_fuzzy_in_text(texto, terms, pagina=1)
        res = IngestResult(
            arquivo=str(src),
            sha256=sha,
            modo_efetivo="texto",
            nivel_executado=0,
            cached=False,
            total_paginas=1,
            has_text_layer=True,
            ocr_status="nao_necessario",
            matches=matches,
        )
        cache.put(sha, op_key, res.to_dict())
        return res

    if ext in _IMAGE_EXTS:
        if modo == "manuscrito":
            res = IngestResult(
                arquivo=str(src),
                sha256=sha,
                modo_efetivo="manuscrito",
                nivel_executado=2,
                cached=False,
                total_paginas=1,
                has_text_layer=False,
                ocr_status="ignorado_manuscrito",
                artefatos=[str(src)],
                observacoes=[
                    "Imagem manuscrita preservada sem OCR classico (evita falso negativo)."
                ],
            )
            cache.put(sha, op_key, res.to_dict())
            return res

        texto_ocr, ocr_status = _run_tesseract_ocr(src)
        matches = search_fuzzy_in_text(texto_ocr, terms, pagina=1) if texto_ocr else []
        obs: list[str] = []
        if ocr_status == "tesseract_ausente":
            obs.append(
                "Tesseract nao instalado; imagem preservada para inspecao visual ou VLM."
            )
        res = IngestResult(
            arquivo=str(src),
            sha256=sha,
            modo_efetivo="impresso",
            nivel_executado=1,
            cached=False,
            total_paginas=1,
            has_text_layer=False,
            ocr_status=ocr_status,
            matches=matches,
            artefatos=[str(src)],
            observacoes=obs,
        )
        cache.put(sha, op_key, res.to_dict())
        return res

    if ext != ".pdf":
        msg = f"Formato nao suportado: {ext}"
        raise ValueError(msg)

    with pymupdf.open(src) as doc:  # type: ignore[no-untyped-call]
        total_pages = len(doc)
        if total_pages == 0:
            msg = f"PDF sem paginas: {src}"
            raise ValueError(msg)

        page_texts = [doc.load_page(i).get_text("text") for i in range(total_pages)]
        avg_chars = sum(len(t.strip()) for t in page_texts) / max(1, total_pages)
        has_text = avg_chars >= 30.0

        # Nivel 0: PDF com camada de texto
        if has_text and modo in ("auto", "texto"):
            matches = []
            for idx, pg_txt in enumerate(page_texts, 1):
                matches.extend(search_fuzzy_in_text(pg_txt, terms, pagina=idx))
            res = IngestResult(
                arquivo=str(src),
                sha256=sha,
                modo_efetivo="texto",
                nivel_executado=0,
                cached=False,
                total_paginas=total_pages,
                has_text_layer=True,
                ocr_status="nao_necessario",
                matches=matches,
            )
            cache.put(sha, op_key, res.to_dict())
            return res

        job_dir = work_dir / "ingest" / sha[:12]

        # Nivel 1: PDF sem camada de texto, explicitamente em modo impresso
        if modo == "impresso":
            start, end = parse_page_range(paginas, total_pages) if paginas else (1, total_pages)
            ocr_matches: list[TextMatch] = []
            artefatos_ocr: list[str] = []
            ocr_status = "ok"
            for pg in range(start, end + 1):
                pg_img = _render_pdf_page(
                    doc, pg, preset.render_dpi, job_dir / "pages" / f"p{pg:03d}.jpg"
                )
                artefatos_ocr.append(str(pg_img))
                txt_pg, status_pg = _run_tesseract_ocr(pg_img)
                if status_pg != "ok":
                    ocr_status = status_pg
                if txt_pg:
                    ocr_matches.extend(search_fuzzy_in_text(txt_pg, terms, pagina=pg))
            obs_ocr: list[str] = []
            if ocr_status == "tesseract_ausente":
                obs_ocr.append(
                    "Tesseract nao instalado; paginas renderizadas prontas para VLM/revisao visual."
                )
            res = IngestResult(
                arquivo=str(src),
                sha256=sha,
                modo_efetivo="impresso",
                nivel_executado=1,
                cached=False,
                total_paginas=total_pages,
                has_text_layer=has_text,
                ocr_status=ocr_status,
                matches=ocr_matches,
                artefatos=artefatos_ocr,
                observacoes=obs_ocr,
            )
            cache.put(sha, op_key, res.to_dict())
            return res

        # Nivel 2: Manuscrito / livro cartorial — checkpoints ou janela fatiada
        artefatos: list[str] = []
        manifest_data: dict[str, Any] = {
            "arquivo": str(src),
            "sha256": sha,
            "preset": preset.name,
            "total_paginas": total_pages,
            "sheets": [],
        }

        if checkpoints or not paginas:
            cp_pages = _select_checkpoint_pages(total_pages, preset)
            cells: list[Image.Image] = []
            for pg in cp_pages:
                pg_img = _render_pdf_page(
                    doc, pg, preset.render_dpi, job_dir / "pages" / f"p{pg:03d}.jpg"
                )
                artefatos.append(str(pg_img))
                cells.append(
                    _crop_and_label(pg_img, f"p.{pg}", preset.crop_box, preset.sheet_cell_width)
                )
            grid_path = _build_grid_sheet(
                cells,
                cols=preset.sheet_cols,
                out_path=job_dir / "checkpoints" / "grid_checkpoints.jpg",
                quality=preset.jpeg_quality,
            )
            artefatos.insert(0, str(grid_path))
            manifest_data["checkpoints"] = cp_pages
            manifest_data["grid_checkpoints"] = str(grid_path)

        if paginas:
            start, end = parse_page_range(paginas, total_pages)
            page_nums = list(range(start, end + 1))
            box = preset.strip_box if strips else preset.crop_box
            cell_w = preset.strip_cell_width if strips else preset.sheet_cell_width
            per_sheet = (
                preset.strip_per_sheet
                if strips
                else (preset.sheet_cols * preset.sheet_rows)
            )
            cols = 2 if strips else preset.sheet_cols
            sub_dir = "strips" if strips else "sheets"
            prefix = "strip" if strips else "sheet"

            cropped_cells: list[Image.Image] = []
            for pg in page_nums:
                pg_img = _render_pdf_page(
                    doc, pg, preset.render_dpi, job_dir / "pages" / f"p{pg:03d}.jpg"
                )
                cropped_cells.append(_crop_and_label(pg_img, f"p.{pg}", box, cell_w))

            sheet_paths: list[str] = []
            for idx in range(0, len(cropped_cells), per_sheet):
                chunk = cropped_cells[idx : idx + per_sheet]
                pg_chunk = page_nums[idx : idx + per_sheet]
                sname = (
                    f"{prefix}_{idx // per_sheet + 1:02d}_"
                    f"p{pg_chunk[0]:03d}-p{pg_chunk[-1]:03d}.jpg"
                )
                spath = _build_grid_sheet(
                    chunk,
                    cols=cols,
                    out_path=job_dir / sub_dir / sname,
                    quality=preset.jpeg_quality,
                )
                sheet_paths.append(str(spath))
                artefatos.append(str(spath))

            manifest_data["window"] = {"start": start, "end": end, "strips": strips}
            manifest_data["sheets"] = sheet_paths

        manifest_file = job_dir / "manifest.json"
        manifest_txt = json.dumps(manifest_data, indent=2, ensure_ascii=False) + "\n"
        atomic_write_text(manifest_file, manifest_txt)

        res = IngestResult(
            arquivo=str(src),
            sha256=sha,
            modo_efetivo="manuscrito",
            nivel_executado=2,
            cached=False,
            total_paginas=total_pages,
            has_text_layer=has_text,
            ocr_status="ignorado_manuscrito",
            artefatos=artefatos,
            manifest_path=str(manifest_file),
            observacoes=[
                "Nivel 2 deterministico concluido (pranchas prontas para revisao visual/VLM)."
            ],
        )
        cache.put(sha, op_key, res.to_dict())
        return res
