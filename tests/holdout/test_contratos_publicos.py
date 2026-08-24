"""Tests de retención. NO visibles para agentes de código (ver AGENTS.md).

Verifican contratos públicos del artefacto final -- lo que cualquier
consumidor de `data/gold/*.parquet` (el dashboard, un análisis externo)
puede asumir sin conocer el código que los produjo. Si un cambio pasa la
suite visible pero falla aquí, revisa si el cambio se afinó a los tests
en vez de resolver el problema.
"""

from __future__ import annotations

import pandas as pd

_COLUMNAS_PII_PROHIBIDAS = {
    "nombre",
    "telefono",
    "direccion",
    "calle",
    "curp",
    "domicilio",
    "folio",
    "apellido",
}


def test_gold_no_contiene_columnas_de_pii(gold: dict[str, pd.DataFrame]) -> None:
    """La afirmación central del README ('100% PII Anonimizado'), verificada
    sobre el artefacto -- no sobre la promesa de que el código lo garantiza."""
    for nombre, df in gold.items():
        columnas = {c.lower() for c in df.columns}
        interseccion = _COLUMNAS_PII_PROHIBIDAS & columnas
        assert not interseccion, f"{nombre} tiene columnas prohibidas: {interseccion}"


def test_paciente_id_nunca_contiene_fragmentos_de_los_nombres_de_origen(
    silver: pd.DataFrame, nombres_sinteticos_crudos: list[str]
) -> None:
    """La propiedad de seguridad de `ingestion/pii.py` (ver
    tests/property/test_pii_property.py), verificada de punta a punta a
    través del pipeline completo -- no de forma aislada sobre la función."""
    hashes = " ".join(silver["paciente_id"].str.lower())
    for nombre in nombres_sinteticos_crudos:
        for palabra in nombre.upper().split():
            if len(palabra) >= 4:  # evita falsos positivos con fragmentos cortos
                assert palabra.lower() not in hashes, f"'{palabra}' aparece en un paciente_id"


def test_los_marginales_del_cubo_de_demografia_suman_el_total_publicado(
    gold: dict[str, pd.DataFrame],
) -> None:
    """Consistencia entre dos tablas Gold agregadas de forma independiente
    (kpis_generales cuenta filas de Silver directamente; metricas_demografia
    las agrupa en un cubo) -- detecta un groupby roto o un cubo con
    categorías perdidas aunque cada test unitario de cada tabla pase por
    separado."""
    total_publicado = gold["kpis_generales"]["total_pacientes_atendidos"].iloc[0]
    total_del_cubo = gold["metricas_demografia"]["total_casos"].sum()
    assert total_del_cubo == total_publicado
