"""Fixtures del hold-out. NO visible para agentes de código (ver AGENTS.md).

Construye un Excel 100% sintético (mismo generador que usan los tests
visibles, `tests/fixtures/excel_sintetico.py` -- ningún dato real de
paciente entra nunca a la suite de pruebas) y corre el pipeline completo
una sola vez por sesión, para que los tests de este directorio verifiquen
invariantes sobre un artefacto real de punta a punta, no sobre mocks.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from covid_analytics.pipeline import ejecutar_pipeline
from tests.fixtures.excel_sintetico import construir_excel_sintetico

_FILAS_SEGUIMIENTO: list[dict[str, object]] = [
    {
        "NO. (consecutivo)": 1,
        "CASO (nombre,apellido paterno, apellido materno)": "Paciente Uno Sintetico",
        "SEXO (M/F)": "F",
        "EDAD (ej: anos: 3;meses-3M)": "34",
        "MUNICIPIO/PAIS RESIDENCIA": "NEZAHUALCOYOTL",
        "DERECHOHABIENCIA (IMSS, ISSSTE, ISSEMYM, SEDENA, NINGUNO)": "IMSS",
        "FECHA DE NOTIFICACION (dd/mm/aaaa)": "15/03/2020",
        "RESULTADO (POSITIVO, NEGATIVO, PENDIENTE)": "POSITIVO",
        "ESTATUS": "AMBULATORIO",
    },
    {
        "NO. (consecutivo)": 2,
        "CASO (nombre,apellido paterno, apellido materno)": "Paciente Dos Sintetico",
        "SEXO (M/F)": "M",
        "EDAD (ej: anos: 3;meses-3M)": "45",
        "MUNICIPIO/PAIS RESIDENCIA": "PUEBLO SINTETICO SIN CATALOGO",
        "FECHA DE NOTIFICACION (dd/mm/aaaa)": "20/06/2021",
        "RESULTADO (POSITIVO, NEGATIVO, PENDIENTE)": "NEGATIVO",
        "ESTATUS": "AMBULATORIO",
    },
    {
        "NO. (consecutivo)": 3,
        "CASO (nombre,apellido paterno, apellido materno)": "Paciente Tres Sintetico",
        "SEXO (M/F)": "F",
        "EDAD (ej: anos: 3;meses-3M)": "5 DIAS",
        "FECHA DE NOTIFICACION (dd/mm/aaaa)": "10/01/2022",
        "RESULTADO (POSITIVO, NEGATIVO, PENDIENTE)": "PENDIENTE",
        "ESTATUS": "AMBULATORIO",
    },
    {
        "NO. (consecutivo)": 4,
        "CASO (nombre,apellido paterno, apellido materno)": "Paciente Cuatro Sintetico",
        "SEXO (M/F)": "M",
        "EDAD (ej: anos: 3;meses-3M)": "70",
        "DERECHOHABIENCIA (IMSS, ISSSTE, ISSEMYM, SEDENA, NINGUNO)": "ISSSTE",
        "FECHA DE NOTIFICACION (dd/mm/aaaa)": "05/09/2022",
        "RESULTADO (POSITIVO, NEGATIVO, PENDIENTE)": "POSITIVO",
        "ESTATUS": "AMBULATORIO",
    },
    {
        "NO. (consecutivo)": 5,
        "CASO (nombre,apellido paterno, apellido materno)": "Paciente Cinco Sintetico",
        "SEXO (M/F)": "F",
        "EDAD (ej: anos: 3;meses-3M)": "18",
        "FECHA DE NOTIFICACION (dd/mm/aaaa)": "01/12/2023",
        "RESULTADO (POSITIVO, NEGATIVO, PENDIENTE)": "NEGATIVO",
        "ESTATUS": "AMBULATORIO",
    },
    {
        "NO. (consecutivo)": 6,
        "CASO (nombre,apellido paterno, apellido materno)": "Paciente Seis Sintetico",
        "SEXO (M/F)": "M",
        "EDAD (ej: anos: 3;meses-3M)": "25",
        "FECHA DE NOTIFICACION (dd/mm/aaaa)": "01/01/2020",
        "RESULTADO (POSITIVO, NEGATIVO, PENDIENTE)": "POSITIVO",
        "ESTATUS": "AMBULATORIO",
    },
]

_FILAS_NOMINAL: list[dict[str, object]] = [
    {
        "HOSPITAL": "Hospital Sintetico",
        "NO.": 7,
        "NOMBRE DEL PACIENTE": "Paciente Siete Sintetico",
        "F": "60",
        "FECHA DE INGRESO O DE ATENCION": "18/03/2020",
        "RESULTADO": "POSITIVO",
    },
    {
        "HOSPITAL": "Hospital Sintetico",
        "NO.": 8,
        "NOMBRE DEL PACIENTE": "Paciente Ocho Sintetico",
        "M": "50",
        "FECHA DE INGRESO O DE ATENCION": "22/06/2021",
        "RESULTADO": "NEGATIVO",
    },
    {
        "HOSPITAL": "Hospital Sintetico",
        "NO.": 9,
        "NOMBRE DEL PACIENTE": "Paciente Nueve Sintetico",
        "F": "80",
        "FECHA DE INGRESO O DE ATENCION": "12/09/2022",
        "RESULTADO": "POSITIVO",
    },
]

_ARCHIVOS_GOLD = [
    "kpis_generales",
    "metricas_demografia",
    "distribucion_geografica",
    "metricas_derechohabiencia",
    "series_temporales",
]


@pytest.fixture(scope="session")
def _pipeline_ejecutado(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    base = tmp_path_factory.mktemp("holdout_pipeline")
    excel = construir_excel_sintetico(base / "sintetico.xlsx", _FILAS_SEGUIMIENTO, _FILAS_NOMINAL)
    silver_dir = base / "silver"
    gold_dir = base / "gold"

    ejecutar_pipeline(excel, silver_dir, salt="sal-holdout", layer="gold", gold_output_dir=gold_dir)
    return silver_dir, gold_dir


@pytest.fixture(scope="session")
def silver(_pipeline_ejecutado: tuple[Path, Path]) -> pd.DataFrame:
    silver_dir, _ = _pipeline_ejecutado
    return pd.read_parquet(silver_dir / "casos_unificados.parquet")


@pytest.fixture(scope="session")
def gold(_pipeline_ejecutado: tuple[Path, Path]) -> dict[str, pd.DataFrame]:
    _, gold_dir = _pipeline_ejecutado
    return {nombre: pd.read_parquet(gold_dir / f"{nombre}.parquet") for nombre in _ARCHIVOS_GOLD}


@pytest.fixture(scope="session")
def nombres_sinteticos_crudos() -> list[str]:
    """Los nombres 100% sintéticos usados para construir el Excel de este
    fixture -- fuente única de verdad para verificar que ningún fragmento
    sobrevive, en texto reconocible, al otro lado del hash de PII."""
    return [
        str(fila["CASO (nombre,apellido paterno, apellido materno)"]) for fila in _FILAS_SEGUIMIENTO
    ] + [str(fila["NOMBRE DEL PACIENTE"]) for fila in _FILAS_NOMINAL]
