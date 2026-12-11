"""Testes do pipeline economico de ingestao documental (Niveis 0, 1 e 2 + cache)."""

from pathlib import Path

import pymupdf
from PIL import Image

from genealogia_familia.ingest.pipeline import load_preset, run_ingest


def _make_text_pdf(path: Path) -> None:
    doc = pymupdf.open()  # type: ignore[no-untyped-call]
    p1 = doc.new_page()
    p1.insert_text((72, 72), "Registro historico sem ocorrencia relevante nesta pagina.")
    p2 = doc.new_page()
    p2.insert_text(
        (72, 72),
        "Certidao de casamento de Joao Sylva e Maria Santos em 1912 no Rio de Janeiro.",
    )
    doc.save(path)  # type: ignore[no-untyped-call]
    doc.close()  # type: ignore[no-untyped-call]


def _make_scanned_image_pdf(path: Path, pages: int = 8) -> None:
    doc = pymupdf.open()  # type: ignore[no-untyped-call]
    for idx in range(1, pages + 1):
        img = Image.new("RGB", (600, 800), (240, 238, 230))
        img_path = path.parent / f"_tmp_pg_{idx}.png"
        img.save(img_path)
        page = doc.new_page(width=600, height=800)
        page.insert_image(page.rect, filename=str(img_path))  # type: ignore[no-untyped-call]
        img_path.unlink()
    doc.save(path)  # type: ignore[no-untyped-call]
    doc.close()  # type: ignore[no-untyped-call]


def test_ingest_pdf_with_text_layer_and_cache(tmp_path: Path) -> None:
    pdf_path = tmp_path / "texto.pdf"
    _make_text_pdf(pdf_path)
    work = tmp_path / ".work"
    preset = load_preset("generico_livro")

    res1 = run_ingest(
        source_path=pdf_path,
        preset=preset,
        work_dir=work,
        modo="auto",
        queries=["Joao Silva"],
        extra_variacoes=("Sylva",),
    )
    assert res1.cached is False
    assert res1.nivel_executado == 0
    assert res1.has_text_layer is True
    assert any(m.pagina == 2 for m in res1.matches)

    res2 = run_ingest(
        source_path=pdf_path,
        preset=preset,
        work_dir=work,
        modo="auto",
        queries=["Joao Silva"],
        extra_variacoes=("Sylva",),
    )
    assert res2.cached is True
    assert len(res2.matches) == len(res1.matches)


def test_ingest_manuscript_pdf_checkpoints_strips_and_cache(tmp_path: Path) -> None:
    pdf_path = tmp_path / "manuscrito.pdf"
    _make_scanned_image_pdf(pdf_path, pages=8)
    work = tmp_path / ".work"
    preset = load_preset("sian_obito_df_1940s")

    res_cp = run_ingest(
        source_path=pdf_path,
        preset=preset,
        work_dir=work,
        modo="manuscrito",
        checkpoints=True,
    )
    assert res_cp.cached is False
    assert res_cp.nivel_executado == 2
    assert res_cp.ocr_status == "ignorado_manuscrito"
    assert res_cp.manifest_path and Path(res_cp.manifest_path).is_file()
    assert any("grid_checkpoints.jpg" in a for a in res_cp.artefatos)

    # Segunda chamada identica deve bater cache SHA-256
    res_cp2 = run_ingest(
        source_path=pdf_path,
        preset=preset,
        work_dir=work,
        modo="manuscrito",
        checkpoints=True,
    )
    assert res_cp2.cached is True

    # Janela fatiada com --strips
    res_st = run_ingest(
        source_path=pdf_path,
        preset=preset,
        work_dir=work,
        modo="manuscrito",
        paginas="2-5",
        strips=True,
    )
    assert res_st.cached is False
    assert any("strip_01_p002-p005.jpg" in a for a in res_st.artefatos)
    assert all(Path(a).is_file() for a in res_st.artefatos)
