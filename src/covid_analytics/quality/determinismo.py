"""Verificación de determinismo del pipeline (gate `pipeline_es_determinista`).

Compara dos corridas completas del mismo Excel de origen. Si cualquier
artefacto difiere en algo que no sea un timestamp de generación, el
pipeline no es reproducible y ninguna cifra publicada con él es confiable.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

_CAMPOS_IGNORADOS = {"timestamp_generacion", "timestamp_ejecucion"}

_ARCHIVOS_GOLD = [
    "kpis_generales.parquet",
    "metricas_demografia.parquet",
    "distribucion_geografica.parquet",
    "metricas_derechohabiencia.parquet",
    "series_temporales.parquet",
]


@dataclass(frozen=True)
class ResultadoDeterminismo:
    es_determinista: bool
    diferencias: list[str] = field(default_factory=list)


def _comparar_json(path_a: Path, path_b: Path) -> list[str]:
    a = json.loads(path_a.read_text())
    b = json.loads(path_b.read_text())
    return [
        f"{path_a.name}:{clave}: {a.get(clave)!r} != {b.get(clave)!r}"
        for clave in sorted(set(a) | set(b))
        if clave not in _CAMPOS_IGNORADOS and a.get(clave) != b.get(clave)
    ]


def _comparar_parquet(path_a: Path, path_b: Path) -> list[str]:
    df_a = pd.read_parquet(path_a)
    df_b = pd.read_parquet(path_b)
    if list(df_a.columns) != list(df_b.columns):
        return [f"{path_a.name}: columnas distintas"]
    columnas = [c for c in df_a.columns if c not in _CAMPOS_IGNORADOS]
    if not df_a[columnas].equals(df_b[columnas]):
        return [f"{path_a.name}: contenido distinto (excluyendo timestamps)"]
    return []


def verificar_determinismo(
    silver_dir_a: str | Path,
    gold_dir_a: str | Path,
    silver_dir_b: str | Path,
    gold_dir_b: str | Path,
) -> ResultadoDeterminismo:
    """Compara dos corridas completas del pipeline (Silver + Gold) sobre el
    mismo Excel de origen. Solo se ignoran campos de timestamp -- cualquier
    otra diferencia significa que el pipeline no es reproducible."""
    silver_dir_a, gold_dir_a = Path(silver_dir_a), Path(gold_dir_a)
    silver_dir_b, gold_dir_b = Path(silver_dir_b), Path(gold_dir_b)

    diferencias: list[str] = []
    diferencias += _comparar_parquet(
        silver_dir_a / "casos_unificados.parquet", silver_dir_b / "casos_unificados.parquet"
    )
    diferencias += _comparar_json(
        silver_dir_a / "data_quality_summary.json", silver_dir_b / "data_quality_summary.json"
    )
    for nombre in _ARCHIVOS_GOLD:
        diferencias += _comparar_parquet(gold_dir_a / nombre, gold_dir_b / nombre)
    diferencias += _comparar_json(
        gold_dir_a / "resumen_ejecutivo.json", gold_dir_b / "resumen_ejecutivo.json"
    )

    return ResultadoDeterminismo(es_determinista=not diferencias, diferencias=diferencias)
