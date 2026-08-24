"""Tests de retención. NO visibles para agentes de código (ver AGENTS.md).

Verifican invariantes del dominio epidemiológico, no de implementación --
propiedades que deben cumplirse sin importar cómo esté escrito el interior
del pipeline. Si un cambio pasa `tests/unit`, `tests/integration` y
`tests/property` pero falla aquí, el cambio se afinó a los tests visibles
en vez de resolver el problema real.

Corren sobre un pipeline completo ejecutado contra un Excel sintético
(`conftest.py`), no sobre mocks: son de punta a punta.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

_FECHA_MIN_VALIDA = date(2020, 1, 1)
_FECHA_MAX_VALIDA = date(2023, 12, 31)
_EDAD_MAXIMA_BIOLOGICA = 120


def test_toda_edad_es_biologicamente_plausible(silver: pd.DataFrame) -> None:
    """Ninguna edad real (excluyendo el sentinel -1.0 de dato faltante)
    puede exceder lo biológicamente posible. Encontrado como defecto real
    esta sesión: una fecha filtrada al campo edad producía valores como
    1900.0 -- este test no debe depender de cómo se parsea la edad, solo
    de que el resultado final sea plausible."""
    edades = silver.loc[silver["edad"] >= 0, "edad"]
    assert not edades.empty
    assert edades.max() <= _EDAD_MAXIMA_BIOLOGICA
    assert edades.min() >= 0


def test_toda_fecha_de_notificacion_cae_en_la_ventana_epidemiologica(
    silver: pd.DataFrame,
) -> None:
    """La ventana epidemiológica del dataset (2020-01-01 a 2023-12-31) es un
    hecho del dominio, no un detalle de implementación de `cleaning/fechas.py`
    -- por eso el límite se repite aquí como literal en vez de importarse."""
    fechas = silver["fecha_notificacion"].dropna()
    assert not fechas.empty
    assert fechas.min().date() >= _FECHA_MIN_VALIDA
    assert fechas.max().date() <= _FECHA_MAX_VALIDA


def test_toda_tasa_esta_en_rango_valido(gold: dict[str, pd.DataFrame]) -> None:
    """Ninguna tasa o porcentaje en ninguna tabla Gold puede caer fuera de
    [0, 1], ser NaN no controlado, o ser +/-inf -- independientemente de
    cuántas tablas Gold existan o cómo se agreguen."""
    columnas_evaluadas = 0
    for nombre, df in gold.items():
        columnas_tasa = [c for c in df.columns if "tasa" in c or "pct" in c or "porcentaje" in c]
        for columna in columnas_tasa:
            columnas_evaluadas += 1
            serie = df[columna].dropna()
            assert serie.between(0, 1).all(), f"{nombre}.{columna} fuera de [0,1]"
            assert not serie.isin([float("inf"), float("-inf")]).any(), (
                f"{nombre}.{columna} tiene +/-inf"
            )
    assert columnas_evaluadas > 0  # si esto es 0, el fixture dejó de generar tasas -- revisar
