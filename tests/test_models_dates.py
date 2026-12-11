"""Testes de modelos Markdown, wikilinks e normalizacao de datas historicas."""

from pathlib import Path

from genealogia_familia.models import (
    extract_wikilink_list,
    extract_wikilink_stem,
    normalize_historical_date,
    parse_markdown_note,
    write_markdown_note,
)


def test_normalize_historical_dates() -> None:
    assert normalize_historical_date("1936-01-19") == ("1936-01-19", "1936-01-19", "exata")
    assert normalize_historical_date("19/01/1936") == ("1936-01-19", "1936-01-19", "exata")
    assert normalize_historical_date("19 JAN 1936") == ("1936-01-19", "1936-01-19", "exata")
    assert normalize_historical_date("JUN 1904") == ("1904-06-01", "1904-06", "mes")
    assert normalize_historical_date("1943") == ("1943-01-01", "1943", "ano")
    assert normalize_historical_date("ABT 1865") == ("1865-01-01", "c. 1865", "aproximada")
    assert normalize_historical_date("BEF JUL 1943") == (
        "1943-07-01",
        "antes de 1943-07",
        "antes_de",
    )
    assert normalize_historical_date("BEF 19/01/1936") == (
        "1936-01-18",
        "antes de 1936-01-19",
        "antes_de",
    )
    assert normalize_historical_date("AFT 1904") == ("1904-01-01", "depois de 1904", "depois_de")
    assert normalize_historical_date("BET 22 JUL 1943 AND 25 JUL 1943") == (
        "1943-07-22",
        "entre 1943-07-22 e 1943-07-25",
        "intervalo",
    )
    assert normalize_historical_date("c. 1882") == ("1882-01-01", "c. 1882", "aproximada")
    assert normalize_historical_date("antes de 1930") == ("1930-01-01", "antes de 1930", "antes_de")
    assert normalize_historical_date("") == ("", "", "desconhecida")


def test_wikilink_helpers_and_roundtrip(tmp_path: Path) -> None:
    link = "[[30_AREAS/FAMILIA/SILVA/GENEALOGIA/PESSOAS/joao-silva|Joao]]"
    assert extract_wikilink_stem(link) == "joao-silva"
    assert extract_wikilink_stem("[[maria-santos]]") == "maria-santos"
    assert extract_wikilink_list(
        ["[[PESSOAS/ana-costa|Ana]]", "[[lucas-souza]]"]
    ) == ["ana-costa", "lucas-souza"]

    nota = tmp_path / "teste.md"
    fm = {"tipo": "referencia", "status": "vigente", "area": "familia", "nome": "Joao Silva"}
    write_markdown_note(nota, fm, "# Joao Silva\n\nTexto de teste.\n")
    lida = parse_markdown_note(nota)
    assert lida.frontmatter["nome"] == "Joao Silva"
    assert "# Joao Silva" in lida.body
