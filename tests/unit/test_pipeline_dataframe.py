"""Cubre `_construir_dataframe_silver` y `_escribir_parquet` -- sin tests directos
antes de esta auditoría (ver ADR-0003). Mutation testing sobre `pipeline.py` mostró
mutantes sobrevivientes en `columns=`, en la conversión de fechas y en `index=` de
`to_parquet`: nada verificaba el orden/presencia de columnas con `casos=[]`, que las
fechas realmente se conviertan (no solo que no truene), ni que el parquet publicado
no traiga una columna de índice de más.
"""

from datetime import datetime
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

from covid_analytics.models import CasoUnificadoSilver
from covid_analytics.pipeline import (
    _COLUMNAS_FECHA_SILVER,
    _construir_dataframe_silver,
    _escribir_parquet,
)


def _caso_de_ejemplo(**overrides: object) -> CasoUnificadoSilver:
    base: dict[str, object] = {
        "paciente_id": "a" * 64,
        "edad": 34.0,
        "sexo": "F",
        "municipio_residencia": "TOLUCA",
        "derechohabiencia": "IMSS",
        "fecha_notificacion": datetime(2020, 3, 18),
        "resultado_prueba": "POSITIVO",
        "estatus_paciente": "AMBULATORIO",
    }
    base.update(overrides)
    return CasoUnificadoSilver(**base)  # type: ignore[arg-type]


def test_construir_dataframe_silver_columnas_en_orden_del_modelo() -> None:
    df = _construir_dataframe_silver([_caso_de_ejemplo()])

    assert df.columns.tolist() == list(CasoUnificadoSilver.model_fields.keys())


def test_construir_dataframe_silver_sin_casos_conserva_columnas() -> None:
    df = _construir_dataframe_silver([])

    assert df.columns.tolist() == list(CasoUnificadoSilver.model_fields.keys())
    assert len(df) == 0


def test_construir_dataframe_silver_convierte_fechas_preservando_el_valor() -> None:
    df = _construir_dataframe_silver([_caso_de_ejemplo(fecha_notificacion=datetime(2020, 3, 18))])

    for columna in _COLUMNAS_FECHA_SILVER:
        assert pd.api.types.is_datetime64_any_dtype(df[columna])
    assert df["fecha_notificacion"].iloc[0] == pd.Timestamp("2020-03-18")


def test_escribir_parquet_no_agrega_columna_de_indice(tmp_path: Path) -> None:
    df = _construir_dataframe_silver([_caso_de_ejemplo()])
    destino = tmp_path / "casos.parquet"

    _escribir_parquet(df, destino)

    # `pd.read_parquet` restaura el índice de forma transparente y lo excluye de
    # `.columns` incluso si quedó grabado en el archivo -- hay que mirar el
    # schema crudo para detectar una columna "__index_level_0__" de más.
    schema = pq.read_schema(destino)
    assert "__index_level_0__" not in schema.names
    assert schema.names == df.columns.tolist()

    releido = pd.read_parquet(destino)
    assert len(releido) == len(df)


def test_escribir_parquet_usa_compresion_snappy(tmp_path: Path) -> None:
    df = _construir_dataframe_silver([_caso_de_ejemplo()])
    destino = tmp_path / "casos.parquet"

    _escribir_parquet(df, destino)

    metadata = pq.ParquetFile(destino).metadata
    assert metadata.row_group(0).column(0).compression == "SNAPPY"
