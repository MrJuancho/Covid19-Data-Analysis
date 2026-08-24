"""Property tests para ingestion/pii.py — propiedades de SEGURIDAD.

Las invariantes aquí no son de corrección funcional: son la evidencia
que respalda la afirmación de anonimización del README.
"""

from __future__ import annotations

import hashlib
import logging
import os
from unittest.mock import patch

import pytest
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from covid_analytics.ingestion.pii import (
    _SALT_ENV_VAR,
    generar_hash_pii,
    normalizar_nombre,
    obtener_salt,
)

nombre_realista = st.text(
    alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Zs")),
    min_size=3,
    max_size=60,
).filter(lambda s: s.strip())

# Excluye "Cs" (surrogates aislados) y el byte nulo: ninguno de los dos es
# texto Unicode válido -- solo aparecen por decodificación de bytes crudos
# (p. ej. `os.environ` con `surrogateescape`) y `str.encode("utf-8")` no
# puede representarlos. Se cubren aparte en tests dirigidos.
_alfabeto_texto_valido = st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00")

folio_realista = st.one_of(
    st.none(), st.text(min_size=1, max_size=20, alphabet=_alfabeto_texto_valido), st.integers()
)
salt_realista = st.text(min_size=8, max_size=64, alphabet=_alfabeto_texto_valido).filter(
    lambda s: s.strip()
)


# --------------------------------------------------------------------
# obtener_salt — los 12 mutantes sin tests
# --------------------------------------------------------------------


def test_lee_el_salt_del_entorno(monkeypatch: pytest.MonkeyPatch) -> None:
    """MATA mutmut_1 (`os.environ.get(...)` -> `None`)."""
    monkeypatch.setenv(_SALT_ENV_VAR, "salt-de-produccion-12345")
    assert obtener_salt() == "salt-de-produccion-12345"


def test_usa_fallback_y_advierte_si_falta_la_variable(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.delenv(_SALT_ENV_VAR, raising=False)
    with caplog.at_level(logging.WARNING):
        salt = obtener_salt()
    assert salt
    assert any(r.levelno == logging.WARNING for r in caplog.records)
    assert _SALT_ENV_VAR in caplog.text


def test_trata_el_salt_vacio_como_ausente(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv(_SALT_ENV_VAR, "")
    with caplog.at_level(logging.WARNING):
        salt = obtener_salt()
    assert salt
    assert any(r.levelno == logging.WARNING for r in caplog.records)
    assert _SALT_ENV_VAR in caplog.text


@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(valor=salt_realista)
def test_cualquier_salt_configurado_se_respeta_sin_advertencia(
    valor: str, caplog: pytest.LogCaptureFixture
) -> None:
    # `monkeypatch`/`caplog` son fixtures de alcance de función: Hypothesis
    # no los resetea entre ejemplos de `@given`. `patch.dict` sí se entra y
    # sale en cada llamada al cuerpo del test, y `caplog.clear()` evita que
    # un warning de un ejemplo anterior contamine la aserción de este.
    caplog.clear()
    with patch.dict(os.environ, {_SALT_ENV_VAR: valor}):
        with caplog.at_level(logging.WARNING):
            assert obtener_salt() == valor
    assert not [r for r in caplog.records if r.levelno == logging.WARNING]


# --------------------------------------------------------------------
# generar_hash_pii — propiedades de seguridad
# --------------------------------------------------------------------


_HEX_DIGITS = frozenset("0123456789abcdef")


def _es_hex_plausible(texto: str) -> bool:
    """True si `texto` podría aparecer, por puro azar, como substring de un
    hash hexadecimal -- es decir, si todos sus caracteres son dígitos hex."""
    return all(c in _HEX_DIGITS for c in texto.lower())


@given(nombre=nombre_realista, folio=folio_realista, salt=salt_realista)
def test_el_hash_nunca_contiene_fragmentos_del_nombre(
    nombre: str, folio: object, salt: str
) -> None:
    """LA propiedad. Para CUALQUIER nombre, el hash no filtra nada de él.

    `generar_hash_pii` devuelve un digest hexadecimal: solo contiene
    caracteres de "0123456789abcdef". Un nombre compuesto solo por letras
    hex-plausibles (p. ej. "ADA", "CAFE", "FED" -- nombres/fragmentos reales
    en español) puede aparecer como substring del hash por pura coincidencia
    de alfabeto, sin que eso implique ninguna fuga real: SHA256 es
    resistente a preimagen, y "el hex de la salida coincide con el hex del
    nombre" no es una fuga, es aritmética de base 16. Se excluyen esos casos
    con `assume` para que la propiedad mida fuga real, no ruido de alfabeto.
    """
    h = generar_hash_pii(nombre, folio, salt).lower()
    if not _es_hex_plausible(nombre.replace(" ", "")):
        assert nombre.lower() not in h
    for token in nombre.split():
        if len(token) >= 3 and not _es_hex_plausible(token):
            assert token.lower() not in h


@given(nombre=nombre_realista, folio=folio_realista, salt=salt_realista)
def test_formato_sha256(nombre: str, folio: object, salt: str) -> None:
    h = generar_hash_pii(nombre, folio, salt)
    assert len(h) == 64
    assert all(c in "0123456789abcdef" for c in h)


@given(nombre=nombre_realista, folio=folio_realista, salt=salt_realista)
def test_determinista(nombre: str, folio: object, salt: str) -> None:
    """El cruce de trayectorias del paciente depende de esto."""
    assert generar_hash_pii(nombre, folio, salt) == generar_hash_pii(nombre, folio, salt)


@given(nombre=nombre_realista, folio=folio_realista, s1=salt_realista, s2=salt_realista)
def test_el_salt_cambia_el_hash(nombre: str, folio: object, s1: str, s2: str) -> None:
    """Si el salt no influye, la seudonimización no sirve de nada."""
    assume(s1 != s2)
    assert generar_hash_pii(nombre, folio, s1) != generar_hash_pii(nombre, folio, s2)


@given(nombre=nombre_realista, folio=folio_realista, salt=salt_realista)
def test_no_es_sha256_crudo_del_nombre(nombre: str, folio: object, salt: str) -> None:
    """Sin salt, un diccionario de nombres revierte el hash trivialmente."""
    crudo = hashlib.sha256(nombre.encode("utf-8")).hexdigest()
    assert generar_hash_pii(nombre, folio, salt) != crudo


# --------------------------------------------------------------------
# Sospecha a confirmar
# --------------------------------------------------------------------


@given(
    n1=nombre_realista,
    f1=st.text(max_size=20, alphabet=_alfabeto_texto_valido),
    n2=nombre_realista,
    f2=st.text(max_size=20, alphabet=_alfabeto_texto_valido),
    salt=salt_realista,
)
def test_pacientes_distintos_no_colisionan(n1: str, f1: str, n2: str, f2: str, salt: str) -> None:
    """Dos pacientes distintos no deben compartir paciente_id."""
    assume((normalizar_nombre(n1), f1) != (normalizar_nombre(n2), f2))
    assert generar_hash_pii(n1, f1, salt) != generar_hash_pii(n2, f2, salt)


@pytest.mark.xfail(
    strict=True, reason="DEFECTO: concatenación sin delimitador — 'AB'+'C' == 'A'+'BC'"
)
def test_colision_por_concatenacion_sin_delimitador() -> None:
    """CONFIRMA la sospecha: `contenido = normalizar_nombre(nombre) + folio_str + salt`
    concatena sin delimitador, así que dos pacientes DISTINTOS con el mismo
    texto combinado nombre+folio producen el mismo `paciente_id`.

    Este test es intencionalmente determinista (no `@given`): el property
    test de arriba busca al azar y puede no tropezar con el límite exacto en
    pocos ejemplos; este prueba el caso concreto sin depender de la suerte.

    El fix (delimitador) cambia todos los `paciente_id` ya calculados en el
    Parquet de Silver existente -- ver el `reason=` del `xfail` arriba.
    """
    salt = "sal-test"
    hash_ab_c = generar_hash_pii("AB", "C", salt)
    hash_a_bc = generar_hash_pii("A", "BC", salt)
    assert hash_ab_c != hash_a_bc, (
        "Colisión confirmada: nombre='AB',folio='C' y nombre='A',folio='BC' "
        "producen el mismo paciente_id por falta de delimitador en la concatenación."
    )


@pytest.mark.xfail(
    strict=True, reason="DEFECTO: folio=None y folio='' se normalizan igual (mismo hash)"
)
def test_colision_por_folio_none_y_folio_vacio() -> None:
    """Caso más probable en el dataset real: `folio=None` y `folio=""` se
    normalizan al mismo `folio_str = ""`, así que dos pacientes con el mismo
    nombre pero folio ausente vs. folio vacío colapsan en un solo registro.

    Mismo motivo que el test anterior para no arreglarlo todavía -- ver el
    `reason=` del `xfail` arriba.
    """
    salt = "sal-test"
    hash_none = generar_hash_pii("Juan Perez", None, salt)
    hash_vacio = generar_hash_pii("Juan Perez", "", salt)
    assert hash_none != hash_vacio, (
        "Colisión confirmada: folio=None y folio='' producen el mismo paciente_id."
    )


def test_salt_con_bytes_invalidos_de_entorno_no_debe_tumbar_la_ingesta() -> None:
    """Hallazgo independiente de la sospecha original: una variable de entorno
    `COVID_PII_SALT` con bytes que no son UTF-8 válido (p. ej. un secreto de
    CI mal codificado) llega a Python como string con surrogates escapados
    -- `os.environ` usa `surrogateescape` en POSIX, reproducido aquí vía
    `os.environb` con bytes crudos, el mismo mecanismo real. `obtener_salt`
    lo deja pasar tal cual, y `generar_hash_pii` no lo maneja:
    `.encode("utf-8")` lanza `UnicodeEncodeError` y tumba la ingesta
    completa, no solo un registro.

    NO ARREGLAR TODAVÍA: mismo criterio que las colisiones -- se reporta,
    no se corrige sin decisión explícita.
    """
    with patch.dict(os.environ):
        os.environb[_SALT_ENV_VAR.encode()] = b"sal\xff\xferaw"
        salt = obtener_salt()
        with pytest.raises(UnicodeEncodeError):
            generar_hash_pii("Juan Perez", "123", salt)
