"""Property tests para cleaning/fechas.py (Paso 1.1 del guantelete).

Cada test dirigido nombra el mutante que mata, para que el vínculo
entre la medición y el test sobreviva a futuras refactorizaciones.
"""

from __future__ import annotations

from datetime import date

from hypothesis import given
from hypothesis import strategies as st

from covid_analytics.cleaning.fechas import corregir_resultado_fecha_intercambiados

# --------------------------------------------------------------------
# Estrategias
# --------------------------------------------------------------------

TEXTOS_CATEGORICOS = [
    "POSITIVO",
    "NEGATIVO",
    "PENDIENTE",
    "NO ADECUADA",
    "EN PROCESO",
    "SOSPECHOSO",
]

texto_categorico = st.sampled_from(TEXTOS_CATEGORICOS)


@st.composite
def fecha_texto(draw: st.DrawFn) -> str:
    """Fecha válida dentro de la ventana epidemiológica, como texto dd/mm/yyyy."""
    d = draw(st.dates(min_value=date(2020, 1, 1), max_value=date(2023, 12, 31)))
    return d.strftime("%d/%m/%Y")


valor_cualquiera = st.one_of(fecha_texto(), texto_categorico, st.none())


# --------------------------------------------------------------------
# Tests dirigidos: matan mutantes específicos
# --------------------------------------------------------------------


def test_no_intercambia_cuando_fecha_resultado_es_none() -> None:
    """MATA mutmut_1 (`or` -> `and`).

    Un dato faltante no debe disparar un intercambio.
    """
    resultado, fecha = corregir_resultado_fecha_intercambiados("18/03/2020", None)
    assert resultado == "18/03/2020"
    assert fecha is None


def test_intercambia_cuando_las_columnas_estan_invertidas() -> None:
    """MATA mutmut_3 (`not isinstance` -> `isinstance`).

    Este es el caso de uso central de la función y no tenía ningún test.
    """
    resultado, fecha = corregir_resultado_fecha_intercambiados("18/03/2020", "POSITIVO")
    assert resultado == "POSITIVO"
    assert fecha == "18/03/2020"


def test_no_intercambia_cuando_ambos_son_fechas_aunque_una_tenga_typo() -> None:
    """Regresión del defecto encontrado durante el guantelete: una fecha con
    typo de año no debe confundirse con texto categórico y disparar un
    intercambio espurio.

    `parse_fecha_polimorfica` descarta "0208-05-15" por caer fuera de la
    ventana epidemiológica, indistinguible de "no es una fecha". La detección
    de intercambio necesita reconocimiento estructural
    (`_parse_sin_validar_ventana`), no validación de ventana.
    """
    resultado, fecha = corregir_resultado_fecha_intercambiados("18/03/2020", "0208-05-15")
    assert resultado == "18/03/2020"
    assert fecha == "0208-05-15"


# --------------------------------------------------------------------
# Property tests: invariantes que valen para cualquier entrada
# --------------------------------------------------------------------


@given(f=fecha_texto(), t=texto_categorico)
def test_intercambio_siempre_ocurre_con_columnas_invertidas(f: str, t: str) -> None:
    """Para CUALQUIER fecha válida y CUALQUIER texto categórico, hay intercambio."""
    resultado, fecha = corregir_resultado_fecha_intercambiados(f, t)
    assert resultado == t
    assert fecha == f


@given(a=valor_cualquiera, b=valor_cualquiera)
def test_preserva_los_valores(a: str | None, b: str | None) -> None:
    """La función intercambia o no, pero nunca inventa ni pierde datos."""
    resultado, fecha = corregir_resultado_fecha_intercambiados(a, b)
    assert (resultado, fecha) in {(a, b), (b, a)}


@given(a=valor_cualquiera, b=valor_cualquiera)
def test_es_idempotente(a: str | None, b: str | None) -> None:
    """Aplicarla dos veces da lo mismo que aplicarla una: no oscila."""
    r1, f1 = corregir_resultado_fecha_intercambiados(a, b)
    r2, f2 = corregir_resultado_fecha_intercambiados(r1, f1)
    assert (r1, f1) == (r2, f2)


@given(t=texto_categorico, f=fecha_texto())
def test_no_intercambia_cuando_el_orden_ya_es_correcto(t: str, f: str) -> None:
    """Si las columnas ya están bien, no se tocan."""
    resultado, fecha = corregir_resultado_fecha_intercambiados(t, f)
    assert resultado == t
    assert fecha == f
