"""Unificación demográfica (edad/sexo) y corrector de intercambio sexo↔edad (FR-004)."""

from __future__ import annotations

import re
import unicodedata

from covid_analytics.models import Sexo

_PATRON_MESES = re.compile(r"^\d+\s*(MESES|MES|M)$")
_PATRON_DIAS = re.compile(r"^\d+\s*(DIAS|DIA|D)$")
_PATRON_DIGITOS = re.compile(r"\d+")

_CODIGOS_SEXO = {"F", "M"}

# Cota superior de edad humana plausible. Sin esta cota, una celda de fecha
# vacía/mal alineada que llega como string ("1900-02-15 00:00:00") deja que
# el extractor genérico de dígitos tome "1900" como si fuera la edad -- el
# defecto detrás de los 13 registros con edad > 120 encontrados en el
# dataset real (11 de ellos con el valor exacto 1900.0, la firma de este bug).
_EDAD_MAXIMA_PLAUSIBLE = 120


def _sin_acentos(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


def _es_codigo_sexo(texto: str | None) -> bool:
    return texto is not None and texto.strip().upper() in _CODIGOS_SEXO


def _parece_edad(texto: str | None) -> bool:
    if texto is None:
        return False
    normalizado = texto.strip().upper()
    if normalizado == "RN":
        return True
    return bool(_PATRON_DIGITOS.search(normalizado))


def _parsear_edad(edad_raw: str | None) -> float | None:
    if edad_raw is None:
        return None
    normalizado = _sin_acentos(edad_raw.strip().upper())
    if normalizado == "RN":
        return 0.0
    if _PATRON_MESES.fullmatch(normalizado) or _PATRON_DIAS.fullmatch(normalizado):
        return 0.0
    if normalizado.isdigit():
        valor = float(normalizado)
        return valor if valor <= _EDAD_MAXIMA_PLAUSIBLE else None
    match = _PATRON_DIGITOS.search(normalizado)
    if match:
        valor = float(match.group())
        return valor if valor <= _EDAD_MAXIMA_PLAUSIBLE else None
    return None


def _parsear_sexo(sexo_raw: str | None) -> Sexo:
    if sexo_raw is None or not sexo_raw.strip():
        return "INDETERMINADO"
    normalizado = sexo_raw.strip().upper()
    if normalizado == "F":
        return "F"
    if normalizado == "M":
        return "M"
    return "OTRO"


def unificar_demografia(edad_raw: str | None, sexo_raw: str | None) -> tuple[float, Sexo]:
    """Consolida edad/sexo (FR-004), corrigiendo el intercambio sexo↔edad
    documentado en docs/audit_legacy.md, y aplicando los sentinels del Edge
    Case de spec.md (`-1.0`/`INDETERMINADO`) cuando ambos son nulos."""
    if _es_codigo_sexo(edad_raw) and _parece_edad(sexo_raw):
        edad_raw, sexo_raw = sexo_raw, edad_raw

    edad = _parsear_edad(edad_raw)
    edad_final = -1.0 if edad is None else edad
    sexo_final = _parsear_sexo(sexo_raw)
    return edad_final, sexo_final
