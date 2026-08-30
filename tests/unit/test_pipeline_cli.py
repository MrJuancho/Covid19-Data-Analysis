"""Cubre la CLI del pipeline (_parsear_argumentos, main) -- 0% de cobertura
previa a esta auditoría (nunca ejercitada por tests/integration/test_pipeline_end_to_end.py,
que llama a `ejecutar_pipeline` directo, sin pasar por argparse ni por `main`).
"""

from pathlib import Path

import pytest

from covid_analytics.pipeline import _parsear_argumentos, main
from tests.fixtures.excel_sintetico import construir_excel_sintetico


def test_parsear_argumentos_valores_por_defecto() -> None:
    args = _parsear_argumentos(["--excel-path", "archivo.xlsx"])

    assert args.excel_path == "archivo.xlsx"
    assert args.output_dir == "data/silver"
    assert args.layer == "silver"
    assert args.gold_output_dir == "data/gold"


def test_parsear_argumentos_requiere_excel_path() -> None:
    with pytest.raises(SystemExit):
        _parsear_argumentos([])


def test_parsear_argumentos_rechaza_layer_invalido() -> None:
    with pytest.raises(SystemExit):
        _parsear_argumentos(["--excel-path", "archivo.xlsx", "--layer", "bronze"])


@pytest.mark.parametrize("layer", ["silver", "gold"])
def test_parsear_argumentos_acepta_los_choices_documentados_de_layer(layer: str) -> None:
    # El default ("silver") nunca pasa por la validación de `choices` de argparse
    # -- solo un valor pasado explícito la ejercita. Sin este test, un typo de
    # mayúsculas en `choices=["silver", "gold"]` pasaba inadvertido.
    args = _parsear_argumentos(["--excel-path", "archivo.xlsx", "--layer", layer])

    assert args.layer == layer


def test_main_excel_inexistente_retorna_1_sin_traceback(capsys: pytest.CaptureFixture[str]) -> None:
    codigo = main(["--excel-path", "no_existe_este_archivo.xlsx"])

    salida = capsys.readouterr()
    assert codigo == 1
    assert salida.err.startswith("Error ejecutando el pipeline:")
    assert "Traceback" not in salida.err
    # El mensaje debe nombrar la excepción real, no un placeholder -- confirma
    # que `main` propaga `type(exc).__name__`, no un valor fijo.
    assert "FileNotFoundError" in salida.err


def test_main_ejecuta_pipeline_completo_y_retorna_0(tmp_path: Path) -> None:
    filas_seguimiento = [
        {
            "NO. (consecutivo)": 1,
            "SEXO (M/F)": "F",
            "EDAD (ej: anos: 3;meses-3M)": "34",
            "FECHA DE NOTIFICACION (dd/mm/aaaa)": "18/03/2020",
            "RESULTADO (POSITIVO, NEGATIVO, PENDIENTE)": "POSITIVO",
        }
    ]
    excel = construir_excel_sintetico(tmp_path / "sintetico.xlsx", filas_seguimiento, [])
    output_dir = tmp_path / "salida"

    codigo = main(["--excel-path", str(excel), "--output-dir", str(output_dir)])

    assert codigo == 0
    assert (output_dir / "casos_unificados.parquet").exists()
    assert (output_dir / "data_quality_summary.json").exists()


def test_main_layer_gold_genera_capa_gold(tmp_path: Path) -> None:
    filas_seguimiento = [
        {
            "NO. (consecutivo)": 1,
            "SEXO (M/F)": "F",
            "EDAD (ej: anos: 3;meses-3M)": "34",
            "FECHA DE NOTIFICACION (dd/mm/aaaa)": "18/03/2020",
            "RESULTADO (POSITIVO, NEGATIVO, PENDIENTE)": "POSITIVO",
        }
    ]
    excel = construir_excel_sintetico(tmp_path / "sintetico.xlsx", filas_seguimiento, [])
    output_dir = tmp_path / "salida"
    gold_dir = tmp_path / "gold"

    codigo = main(
        [
            "--excel-path",
            str(excel),
            "--output-dir",
            str(output_dir),
            "--layer",
            "gold",
            "--gold-output-dir",
            str(gold_dir),
        ]
    )

    assert codigo == 0
    assert gold_dir.exists()
    assert any(gold_dir.iterdir())
