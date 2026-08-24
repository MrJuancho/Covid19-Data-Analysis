"""Property tests para cleaning/demografia.py.

Cada test dirigido nombra el mutante que mata. Los tests de regresión
documentan defectos encontrados al diagnosticar el bucket de paciente_id
duplicados en Silver (edades de bebé en texto libre, fuga de fecha al
campo edad) -- confirmados contra el dataset real antes de escribir el fix.
"""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from covid_analytics.cleaning.demografia import (
    _EDAD_MAXIMA_PLAUSIBLE,
    _parece_edad,
    _parsear_edad,
    unificar_demografia,
)

# --------------------------------------------------------------------
# _parece_edad -- mata mutmut_2, 4, 5, 6, 7, 8
# --------------------------------------------------------------------


def test_parece_edad_none_es_false() -> None:
    """MATA mutmut_2 (`return False` -> `return True` para texto None)."""
    assert _parece_edad(None) is False


def test_parece_edad_rn_mayuscula_es_true() -> None:
    """MATA mutmut_6, mutmut_7, mutmut_8 (literal 'RN' corrompido o negado)."""
    assert _parece_edad("RN") is True


def test_parece_edad_rn_minuscula_es_true() -> None:
    """MATA mutmut_4 (`.upper()` -> `.lower()`): 'rn' debe reconocerse
    igual que 'RN' porque el código normaliza a mayúsculas antes de comparar."""
    assert _parece_edad("rn") is True


def test_parece_edad_texto_sin_digitos_ni_rn_es_false() -> None:
    """MATA mutmut_5 (`==` -> `!=` en la comparación con 'RN')."""
    assert _parece_edad("ABC") is False


# --------------------------------------------------------------------
# unificar_demografia -- mata mutmut_1 (`and` -> `or`)
# --------------------------------------------------------------------


def test_no_intercambia_cuando_solo_una_condicion_del_swap_se_cumple() -> None:
    """MATA mutmut_1 (`and` -> `or` en la condición de intercambio).

    `edad_raw="34"` no es código de sexo (no dispara `_es_codigo_sexo`), y
    `sexo_raw="RN"` sí "parece edad" (dispara `_parece_edad`). Con `and`
    (original) no se cumplen ambas condiciones -> no hay intercambio. Con
    `or` (mutante) basta una -> intercambia y corrompe la edad real.
    """
    edad, sexo = unificar_demografia("34", "RN")
    assert edad == 34.0


# --------------------------------------------------------------------
# Regresión: unidades de bebé en texto libre (defecto confirmado)
# --------------------------------------------------------------------
# `_PATRON_MESES`/`_PATRON_DIAS` solo reconocían el formato compacto exacto
# ("5D", "3M"). Cualquier variante en texto libre ("5 DIAS", "3 meses") caía
# al extractor genérico de dígitos y un bebé de 5 días quedaba con edad=5.0
# años -- encontrado al diagnosticar por qué colisionaban pacientes con
# `paciente_id` idéntico pero edades muy distintas en el dataset real
# (RED-NEGATIVA-COVID-02_VIGILANCIA-HOSPITALARIA 11.01.21.xlsx).


def test_edad_en_dias_texto_libre_no_se_confunde_con_anios() -> None:
    assert _parsear_edad("5 DIAS") == 0.0
    assert _parsear_edad("5 dias") == 0.0
    assert _parsear_edad("1 DIA") == 0.0


def test_edad_en_meses_texto_libre_no_se_confunde_con_anios() -> None:
    assert _parsear_edad("3 meses") == 0.0
    assert _parsear_edad("3 MESES") == 0.0
    assert _parsear_edad("1 MES") == 0.0


def test_edad_en_dias_y_meses_formato_compacto_sigue_funcionando() -> None:
    """No romper el formato ya soportado al ampliar el regex."""
    assert _parsear_edad("5D") == 0.0
    assert _parsear_edad("3M") == 0.0


def test_edad_en_dias_con_acento_no_se_confunde_con_anios() -> None:
    """Encontrado al remedir el hallazgo #1 del README: el dataset real usa
    tanto 'DIA'/'DIAS' como 'DÍA'/'DÍAS' (con acento). El regex sin
    normalizar acentos solo reconocía la forma sin acento -- 16 registros
    reales del dataset seguían mal clasificados tras el primer fix."""
    assert _parsear_edad("1 DÍA") == 0.0
    assert _parsear_edad("1DÍA") == 0.0
    assert _parsear_edad("2 DÍAS") == 0.0


# --------------------------------------------------------------------
# Regresión: fuga de fecha completa al campo edad (defecto confirmado)
# --------------------------------------------------------------------
# El extractor genérico de dígitos no tenía cota superior: una celda de
# fecha vacía/mal alineada que llega como string ("1900-02-15 00:00:00")
# hace que se extraiga "1900" y se registre como edad=1900.0 años. 11 de
# los 13 registros con edad > 120 en el dataset real caen exactamente en
# 1900.0 -- la firma de este defecto, no ruido aleatorio.


def test_fecha_filtrada_al_campo_edad_no_produce_edad_implausible() -> None:
    assert _parsear_edad("1900-02-15 00:00:00") is None


def test_edad_nunca_excede_el_maximo_biologico_plausible() -> None:
    assert _parsear_edad(str(_EDAD_MAXIMA_PLAUSIBLE + 1)) is None
    assert _parsear_edad(str(_EDAD_MAXIMA_PLAUSIBLE)) == _EDAD_MAXIMA_PLAUSIBLE


def test_edad_en_el_limite_via_texto_con_ruido_no_se_descarta() -> None:
    """Cubre la rama de `_PATRON_DIGITOS.search` (texto con ruido alrededor
    del número), no solo la rama `normalizado.isdigit()` -- ambas ramas
    aplican la misma cota y deben tratar el límite igual (`<=`, no `<`)."""
    assert _parsear_edad(f"años: {_EDAD_MAXIMA_PLAUSIBLE}") == _EDAD_MAXIMA_PLAUSIBLE
    assert _parsear_edad(f"años: {_EDAD_MAXIMA_PLAUSIBLE + 1}") is None


# --------------------------------------------------------------------
# Property test: ninguna edad parseada sale del rango biológico plausible
# --------------------------------------------------------------------


@given(st.integers(min_value=0, max_value=200))
def test_parsear_edad_respeta_cota_superior_para_cualquier_numero(n: int) -> None:
    resultado = _parsear_edad(str(n))
    if n > _EDAD_MAXIMA_PLAUSIBLE:
        assert resultado is None
    else:
        assert resultado == float(n)
