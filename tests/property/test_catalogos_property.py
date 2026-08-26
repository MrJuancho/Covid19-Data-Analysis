"""Property tests para cleaning/catalogos.py -- limpieza de prefijo/sufijo
de entidad (Estado de México / Ciudad de México) antes del lookup en el
catálogo de municipios (FR-006, ampliación del catálogo original de 17
nombres a los 138 municipios/alcaldías de CDMX + Estado de México).
"""

from __future__ import annotations

import string

from hypothesis import given
from hypothesis import strategies as st

from covid_analytics.cleaning.catalogos import (
    _SINONIMOS_ENTIDAD,
    _clave_municipio,
    _quitar_prefijo_entidad,
    _quitar_puntuacion_y_digitos,
    estandarizar_municipio,
)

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


@given(st.sampled_from(_SINONIMOS_ENTIDAD), st.sampled_from(["IXTAPALUCA", "TOLUCA", "LERMA"]))
def test_quitar_prefijo_entidad_quita_sinonimo_pegado_sin_espacio(
    sinonimo: str, municipio: str
) -> None:
    """El dato crudo a veces pega el nombre de la entidad al del municipio
    sin separador (ej. "EDO DE MEXNEZAHUALCOYOTL" ya sin puntuación) --
    `_quitar_prefijo_entidad` debe reconocerlo igual que con espacio."""
    assert _quitar_prefijo_entidad(f"{sinonimo}{municipio}") == municipio


@given(st.sampled_from(_SINONIMOS_ENTIDAD), st.sampled_from(["IXTAPALUCA", "TOLUCA", "LERMA"]))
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
