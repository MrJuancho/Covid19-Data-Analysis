import json
from pathlib import Path

import pandas as pd

from covid_analytics.quality.determinismo import verificar_determinismo

_ARCHIVOS_GOLD = [
    "kpis_generales.parquet",
    "metricas_demografia.parquet",
    "distribucion_geografica.parquet",
    "metricas_derechohabiencia.parquet",
    "series_temporales.parquet",
]


def _escribir_corrida(
    base: Path, sufijo: str, *, total_casos: int, timestamp: str
) -> tuple[Path, Path]:
    silver_dir = base / f"silver_{sufijo}"
    gold_dir = base / f"gold_{sufijo}"
    silver_dir.mkdir()
    gold_dir.mkdir()

    pd.DataFrame({"paciente_id": ["a" * 64], "edad": [30.0]}).to_parquet(
        silver_dir / "casos_unificados.parquet"
    )
    (silver_dir / "data_quality_summary.json").write_text(
        json.dumps({"registros_hasheados": total_casos, "timestamp_ejecucion": timestamp})
    )
    for nombre in _ARCHIVOS_GOLD:
        pd.DataFrame({"total_casos": [total_casos]}).to_parquet(gold_dir / nombre)
    (gold_dir / "resumen_ejecutivo.json").write_text(
        json.dumps({"total_pacientes_atendidos": total_casos, "timestamp_generacion": timestamp})
    )
    return silver_dir, gold_dir


def test_dos_corridas_identicas_salvo_timestamp_son_deterministas(tmp_path: Path) -> None:
    silver_a, gold_a = _escribir_corrida(
        tmp_path, "a", total_casos=100, timestamp="2026-08-24T01:00:00Z"
    )
    silver_b, gold_b = _escribir_corrida(
        tmp_path, "b", total_casos=100, timestamp="2026-08-24T02:00:00Z"
    )

    resultado = verificar_determinismo(silver_a, gold_a, silver_b, gold_b)

    assert resultado.es_determinista is True
    assert resultado.diferencias == []


def test_corridas_con_datos_distintos_no_son_deterministas(tmp_path: Path) -> None:
    silver_a, gold_a = _escribir_corrida(
        tmp_path, "a", total_casos=100, timestamp="2026-08-24T01:00:00Z"
    )
    silver_b, gold_b = _escribir_corrida(
        tmp_path, "b", total_casos=101, timestamp="2026-08-24T02:00:00Z"
    )

    resultado = verificar_determinismo(silver_a, gold_a, silver_b, gold_b)

    assert resultado.es_determinista is False
    assert resultado.diferencias  # al menos una diferencia real, no de timestamp
