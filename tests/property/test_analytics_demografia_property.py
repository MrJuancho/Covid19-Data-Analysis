"""Property tests para analytics/demografia.py.

Verifica que el sentinel -1.0 nunca se clasifique como un bin demográfico
real (la preocupación concreta antes de remedir el hallazgo #1 del README
tras el fix de cleaning/demografia.py), y mata los mutantes reales
encontrados en `asignar_grupo_edad_ui`.
"""

from __future__ import annotations

import pandas as pd

from covid_analytics.analytics.demografia import (
    GRUPOS_EDAD_UI_CANONICOS,
    asignar_grupo_edad,
    asignar_grupo_edad_ui,
)


def test_sentinel_nunca_cae_en_un_bin_demografico_real() -> None:
    """El sentinel -1.0 de la capa Silver (edad faltante/inválida) debe
    clasificarse como SIN_DATO en ambos esquemas de bins, nunca en un rango
    de edad real -- de lo contrario un dato faltante se cuenta como un
    paciente de una edad que no tiene."""
    edades = pd.Series([-1.0])
    assert list(asignar_grupo_edad(edades)) == ["SIN_DATO"]
    assert list(asignar_grupo_edad_ui(edades)) == ["SIN_DATO"]


def test_asignar_grupo_edad_ui_preserva_las_5_categorias_aunque_no_se_observen() -> None:
    """MATA mutmut_4 (`categories=GRUPOS_EDAD_UI_CANONICOS` -> `categories=None`).

    Con `categories=None`, `pd.Categorical` infiere solo las categorías
    observadas -- si un bin no aparece en los datos de entrada, desaparece
    del dtype, y el `groupby(..., observed=False)` de
    `calcular_metricas_demografia` deja de poder producir su fila en cero
    en vez de omitirla (el mismo defecto de "bins vacíos invisibles" que
    ya se prueba para `asignar_grupo_edad`, pero no para esta función).
    """
    edades = pd.Series([20.0])  # solo cae en "18-39"
    grupos = asignar_grupo_edad_ui(edades)
    assert list(grupos.categories) == GRUPOS_EDAD_UI_CANONICOS


# mutmut_5 (`right=False` -> `right=None`) es un mutante equivalente: en
# pandas, `pd.cut(right=None)` se evalúa como falsy internamente y produce
# resultados idénticos a `right=False` en todo el rango de valores (barrido
# de -5 a 100 en pasos de 0.5, sin diferencias, sin warnings). No tiene un
# pragma de mutmut en el código porque comparte línea con el argumento
# `categories=` de la mutación anterior (mutmut_4, sí real) -- un pragma en
# esa línea taparía ambas mutaciones, no solo la equivalente. Se documenta
# aquí en vez de perseguirlo con un test.
