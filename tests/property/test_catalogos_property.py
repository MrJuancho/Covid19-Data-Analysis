"""Property tests para cleaning/catalogos.py -- limpieza de prefijo/sufijo
de entidad (Estado de México / Ciudad de México) antes del lookup en el
catálogo de municipios (FR-006, ampliación del catálogo original de 17
nombres a los 138 municipios/alcaldías de CDMX + Estado de México).
"""

from __future__ import annotations

import string

from hypothesis import given, settings
from hypothesis import strategies as st

from covid_analytics.cleaning.catalogos import (
    _CATALOGO_MUNICIPIO,
    _SINONIMOS_ENTIDAD,
    _clave_municipio,
    _quitar_prefijo_entidad,
    _quitar_puntuacion_y_digitos,
    estandarizar_municipio,
)

# Nombres canónicos de municipio, ya en su forma "limpia" (sin puntuación ni
# acentos -- `_clave_municipio` es idempotente sobre su propia salida, ver
# `test_clave_municipio_es_idempotente` abajo) para poder pegarlos
# directamente contra un sinónimo sin pasar primero por `_clave_municipio`.
# Antes esto muestreaba de una lista fija de solo 3 nombres
# (IXTAPALUCA/TOLUCA/LERMA) -- Hypothesis nunca generaba el caso real que
# rompía "EDO DE MEXALATLACO" (Xalatlaco) porque XALATLACO no estaba en la
# lista. Muestrear del catálogo completo (138 nombres) es lo que hace que
# este tipo de colisión sea detectable por el property test en vez de
# depender de que alguien piense en el caso a mano.
_MUNICIPIOS_LIMPIOS = sorted({_clave_municipio(m) for m in _CATALOGO_MUNICIPIO.values()})

texto_ascii_con_ruido = st.text(
    alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Zs", "Nd"), whitelist_characters="."),
    min_size=0,
    max_size=40,
)


# --------------------------------------------------------------------
# _quitar_puntuacion_y_digitos -- idempotente y sin dígitos/puntuación
# --------------------------------------------------------------------


@given(texto_ascii_con_ruido)
def test_quitar_puntuacion_y_digitos_es_idempotente(texto: str) -> None:
    una_vez = _quitar_puntuacion_y_digitos(texto)
    dos_veces = _quitar_puntuacion_y_digitos(una_vez)
    assert una_vez == dos_veces


@given(texto_ascii_con_ruido)
def test_quitar_puntuacion_y_digitos_no_deja_digitos(texto: str) -> None:
    resultado = _quitar_puntuacion_y_digitos(texto)
    assert not any(c.isdigit() for c in resultado)


@given(texto_ascii_con_ruido)
def test_quitar_puntuacion_y_digitos_no_deja_puntuacion(texto: str) -> None:
    resultado = _quitar_puntuacion_y_digitos(texto)
    assert not any(c in ".,-'" for c in resultado)


# --------------------------------------------------------------------
# _quitar_prefijo_entidad -- idempotente (aplicarlo dos veces no debería
# quitar un segundo sinónimo -- ya no queda ninguno tras la primera pasada)
# --------------------------------------------------------------------

texto_limpio = st.text(alphabet=string.ascii_uppercase + " ", min_size=0, max_size=40).map(
    lambda t: " ".join(t.split())
)


@given(texto_limpio)
def test_quitar_prefijo_entidad_es_idempotente(texto: str) -> None:
    una_vez = _quitar_prefijo_entidad(texto)
    dos_veces = _quitar_prefijo_entidad(una_vez)
    assert una_vez == dos_veces


# El dominio (sinónimo x municipio) es finito y moderado (~2600 combos) --
# `max_examples` explícito y por encima del tamaño del dominio para que
# Hypothesis lo cubra de forma prácticamente exhaustiva en vez de dejarlo al
# muestreo aleatorio por defecto (100 ejemplos), que puede no tocar nunca la
# combinación específica que rompe (confirmado: con el `max_examples` por
# defecto, este mismo test NO detectó el caso "EDO DE ME" + "XALATLACO").
_MAX_EXAMPLES_PRODUCTO_COMPLETO = 3000


@settings(max_examples=_MAX_EXAMPLES_PRODUCTO_COMPLETO)
@given(st.sampled_from(_SINONIMOS_ENTIDAD), st.sampled_from(_MUNICIPIOS_LIMPIOS))
def test_quitar_prefijo_entidad_quita_sinonimo_pegado_sin_espacio(
    sinonimo: str, municipio: str
) -> None:
    """El dato crudo a veces pega el nombre de la entidad al del municipio
    sin separador (ej. "EDO DE MEXNEZAHUALCOYOTL" ya sin puntuación) --
    `_quitar_prefijo_entidad` debe reconocerlo igual que con espacio, incluso
    cuando la primera letra del municipio completa por accidente un
    sinónimo más largo (ej. "EDO DE MEX" + "ALATLACO" = "EDO DE MEXALATLACO",
    que también calza como "EDO DE ME" + "XALATLACO")."""
    assert _quitar_prefijo_entidad(f"{sinonimo}{municipio}") == municipio


@settings(max_examples=_MAX_EXAMPLES_PRODUCTO_COMPLETO)
@given(st.sampled_from(_SINONIMOS_ENTIDAD), st.sampled_from(_MUNICIPIOS_LIMPIOS))
def test_quitar_prefijo_entidad_quita_sinonimo_como_sufijo(sinonimo: str, municipio: str) -> None:
    assert _quitar_prefijo_entidad(f"{municipio} {sinonimo}") == municipio


# --------------------------------------------------------------------
# _clave_municipio / estandarizar_municipio -- casos reales del dataset
# (ver exploración documentada en el PR que amplió el catálogo)
# --------------------------------------------------------------------


@given(texto_ascii_con_ruido)
def test_clave_municipio_es_idempotente(texto: str) -> None:
    una_vez = _clave_municipio(texto)
    dos_veces = _clave_municipio(una_vez)
    assert una_vez == dos_veces


@given(texto_ascii_con_ruido)
def test_estandarizar_municipio_nunca_lanza(texto: str) -> None:
    # No debe existir ninguna entrada cruda que rompa el pipeline -- el
    # sentinel "OTROS" es el único fallback aceptado.
    resultado = estandarizar_municipio(texto)
    assert isinstance(resultado, str)
