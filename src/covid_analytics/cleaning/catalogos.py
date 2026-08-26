"""Catálogos canónicos cerrados: municipio (FR-006), resultado_prueba y
estatus_paciente (FR-009)."""

from __future__ import annotations

import unicodedata

from covid_analytics.models import EstatusPaciente, ResultadoPrueba

_MUNICIPIO_OTROS = "OTROS"

# FR-006: catálogo explícito de equivalencias (mapeo directo de nombres), no
# filtros regex amplios ni fuzzy-matching. El dato crudo de
# `municipio_residencia` casi siempre trae el nombre de la entidad
# (Estado de México / Ciudad de México) pegado al del municipio, con
# puntuación y abreviaturas inconsistentes -- "EDO. DE MEX. NEZAHUALCOYOTL",
# "EDO. DE MEXNEZAHUALCOYOTL" (sin separador), "CD DE MEX. - IZTAPALAPA",
# "CHIMALHUACAN-ESTADO DE MEXICO" (sufijo), etc. Por eso el lookup ya no es
# de un solo paso: antes de buscar en este diccionario, `_clave_municipio`
# (a) normaliza (mayúsculas, sin acentos), (b) quita puntuación y dígitos
# sueltos (artefactos de captura en la hoja de cálculo, ej. "CHIMALHUACAN5")
# y (c) quita, si está al inicio o al final, un sinónimo explícito de la
# entidad (`_SINONIMOS_ENTIDAD`) -- nunca un regex abierto, solo la lista
# cerrada de abreviaturas realmente observadas en el dataset. Ese mismo
# `_clave_municipio` se aplica también a las CLAVES de este catálogo al
# construir `_INDICE_MUNICIPIO`, así que "GUSTAVO A. MADERO" (con punto) y
# una variante cruda sin punto siguen matcheando igual.
#
# Fuente de los municipios: `mapa_mexico/Division_Municipal_Mexico_2010.shp`
# (INEGI, la misma fuente que ya lee `ui/data_loader.py` para el mapa),
# acotado a los estados "D.F." y "MEXICO" (`NOMEDO`) -- 138 municipios/
# alcaldías (16 CDMX + 122 Edomex). Los primeros 17 pares de abajo son el
# catálogo original (nombres cortos ya usados en Gold, ej. "ECATEPEC" en vez
# del oficial "Ecatepec de Morelos" -- `ui/data_loader.py::
# _ALIAS_MUNICIPIO_SHAPEFILE` traduce de vuelta al nombre del shapefile solo
# para el join del mapa). El resto son los 127 municipios oficiales
# restantes (mapeo identidad: la clave normalizada es su propio valor
# canónico) más alias explícitos para las abreviaturas, nombres coloquiales
# y errores de captura reales encontrados iterando `just gates` contra el
# Excel real (ver docs/adr/0002-duplicados-de-identidad.md).
_CATALOGO_MUNICIPIO: dict[str, str] = {
    "GAM": "GUSTAVO A. MADERO",
    "GUSTAVO A MADERO": "GUSTAVO A. MADERO",
    "GUSTAVO A. MADERO": "GUSTAVO A. MADERO",
    "IZTAPALAPA": "IZTAPALAPA",
    "IZTAP": "IZTAPALAPA",
    "TLALNEPANTLA": "TLALNEPANTLA",
    "TLALNEPANTLA DE BAZ": "TLALNEPANTLA",
    "NAUCALPAN": "NAUCALPAN",
    "NAUCALPAN DE JUAREZ": "NAUCALPAN",
    "ECATEPEC": "ECATEPEC",
    "ECATEPEC DE MORELOS": "ECATEPEC",
    "COYOACAN": "COYOACAN",
    "TLALPAN": "TLALPAN",
    "CUAUHTEMOC": "CUAUHTEMOC",
    "AZCAPOTZALCO": "AZCAPOTZALCO",
    "NEZAHUALCOYOTL": "NEZAHUALCOYOTL",
    "TOLUCA": "TOLUCA",
    # -- Resto del catálogo oficial INEGI (CDMX + Edomex), mapeo identidad --
    "ACAMBAY": "ACAMBAY",
    "ACOLMAN": "ACOLMAN",
    "ACULCO": "ACULCO",
    "ALMOLOYA DE ALQUISIRAS": "ALMOLOYA DE ALQUISIRAS",
    "ALMOLOYA DE JUAREZ": "ALMOLOYA DE JUAREZ",
    "ALMOLOYA DEL RIO": "ALMOLOYA DEL RIO",
    "ALVARO OBREGON": "ALVARO OBREGON",
    "AMANALCO": "AMANALCO",
    "AMATEPEC": "AMATEPEC",
    "AMECAMECA": "AMECAMECA",
    "APAXCO": "APAXCO",
    "ATENCO": "ATENCO",
    "ATIZAPAN": "ATIZAPAN",
    "ATIZAPAN DE ZARAGOZA": "ATIZAPAN DE ZARAGOZA",
    "ATLACOMULCO": "ATLACOMULCO",
    "ATLAUTLA": "ATLAUTLA",
    "AXAPUSCO": "AXAPUSCO",
    "AYAPANGO": "AYAPANGO",
    "BENITO JUAREZ": "BENITO JUAREZ",
    "CALIMAYA": "CALIMAYA",
    "CAPULHUAC": "CAPULHUAC",
    "CHALCO": "CHALCO",
    "CHAPA DE MOTA": "CHAPA DE MOTA",
    "CHAPULTEPEC": "CHAPULTEPEC",
    "CHIAUTLA": "CHIAUTLA",
    "CHICOLOAPAN": "CHICOLOAPAN",
    "CHICONCUAC": "CHICONCUAC",
    "CHIMALHUACAN": "CHIMALHUACAN",
    "COACALCO DE BERRIOZABAL": "COACALCO DE BERRIOZABAL",
    "COATEPEC HARINAS": "COATEPEC HARINAS",
    "COCOTITLAN": "COCOTITLAN",
    "COYOTEPEC": "COYOTEPEC",
    "CUAJIMALPA DE MORELOS": "CUAJIMALPA DE MORELOS",
    "CUAUTITLAN": "CUAUTITLAN",
    "CUAUTITLAN IZCALLI": "CUAUTITLAN IZCALLI",
    "DONATO GUERRA": "DONATO GUERRA",
    "ECATZINGO": "ECATZINGO",
    "EL ORO": "EL ORO",
    "HUEHUETOCA": "HUEHUETOCA",
    "HUEYPOXTLA": "HUEYPOXTLA",
    "HUIXQUILUCAN": "HUIXQUILUCAN",
    "ISIDRO FABELA": "ISIDRO FABELA",
    "IXTAPALUCA": "IXTAPALUCA",
    "IXTAPAN DE LA SAL": "IXTAPAN DE LA SAL",
    "IXTAPAN DEL ORO": "IXTAPAN DEL ORO",
    "IXTLAHUACA": "IXTLAHUACA",
    "IZTACALCO": "IZTACALCO",
    "JALTENCO": "JALTENCO",
    "JILOTEPEC": "JILOTEPEC",
    "JILOTZINGO": "JILOTZINGO",
    "JIQUIPILCO": "JIQUIPILCO",
    "JOCOTITLAN": "JOCOTITLAN",
    "JOQUICINGO": "JOQUICINGO",
    "JUCHITEPEC": "JUCHITEPEC",
    "LA MAGDALENA CONTRERAS": "LA MAGDALENA CONTRERAS",
    "LA PAZ": "LA PAZ",
    "LERMA": "LERMA",
    "MALINALCO": "MALINALCO",
    "MELCHOR OCAMPO": "MELCHOR OCAMPO",
    "METEPEC": "METEPEC",
    "MEXICALTZINGO": "MEXICALTZINGO",
    "MIGUEL HIDALGO": "MIGUEL HIDALGO",
    "MILPA ALTA": "MILPA ALTA",
    "MORELOS": "MORELOS",
    "NEXTLALPAN": "NEXTLALPAN",
    "NICOLAS ROMERO": "NICOLAS ROMERO",
    "NOPALTEPEC": "NOPALTEPEC",
    "OCOYOACAC": "OCOYOACAC",
    "OCUILAN": "OCUILAN",
    "OTUMBA": "OTUMBA",
    "OTZOLOAPAN": "OTZOLOAPAN",
    "OTZOLOTEPEC": "OTZOLOTEPEC",
    "OZUMBA": "OZUMBA",
    "PAPALOTLA": "PAPALOTLA",
    "POLOTITLAN": "POLOTITLAN",
    "RAYON": "RAYON",
    "SAN ANTONIO LA ISLA": "SAN ANTONIO LA ISLA",
    "SAN FELIPE DEL PROGRESO": "SAN FELIPE DEL PROGRESO",
    "SAN MARTIN DE LAS PIRAMIDES": "SAN MARTIN DE LAS PIRAMIDES",
    "SAN MATEO ATENCO": "SAN MATEO ATENCO",
    "SAN SIMON DE GUERRERO": "SAN SIMON DE GUERRERO",
    "SANTO TOMAS": "SANTO TOMAS",
    "SOYANIQUILPAN DE JUAREZ": "SOYANIQUILPAN DE JUAREZ",
    "SULTEPEC": "SULTEPEC",
    # "Tecámac" en el shapefile: `NOM_MUN` trae un byte 0xA0 que, leído en
    # latin-1 (el encoding que usa `ui/data_loader.py`), produce "Tec\xa0mac"
    # en vez de "Tecámac" (el shapefile parece haberse generado en code page
    # 850, donde 0xA0 sí es "á"). En vez de depender de ese byte, se declara
    # aquí directo con el nombre correcto sin acento.
    "TECAMAC": "TECAMAC",
    "TEJUPILCO": "TEJUPILCO",
    "TEMAMATLA": "TEMAMATLA",
    "TEMASCALAPA": "TEMASCALAPA",
    "TEMASCALCINGO": "TEMASCALCINGO",
    "TEMASCALTEPEC": "TEMASCALTEPEC",
    "TEMOAYA": "TEMOAYA",
    "TENANCINGO": "TENANCINGO",
    "TENANGO DEL AIRE": "TENANGO DEL AIRE",
    "TENANGO DEL VALLE": "TENANGO DEL VALLE",
    "TEOLOYUCAN": "TEOLOYUCAN",
    "TEOTIHUACAN": "TEOTIHUACAN",
    "TEPETLAOXTOC": "TEPETLAOXTOC",
    "TEPETLIXPA": "TEPETLIXPA",
    "TEPOTZOTLAN": "TEPOTZOTLAN",
    "TEQUIXQUIAC": "TEQUIXQUIAC",
    "TEXCALTITLAN": "TEXCALTITLAN",
    "TEXCALYACAC": "TEXCALYACAC",
    "TEXCOCO": "TEXCOCO",
    "TEZOYUCA": "TEZOYUCA",
    "TIANGUISTENCO": "TIANGUISTENCO",
    "TIMILPAN": "TIMILPAN",
    "TLAHUAC": "TLAHUAC",
    "TLALMANALCO": "TLALMANALCO",
    "TLATLAYA": "TLATLAYA",
    "TONATICO": "TONATICO",
    "TULTEPEC": "TULTEPEC",
    "TULTITLAN": "TULTITLAN",
    "VALLE DE BRAVO": "VALLE DE BRAVO",
    "VALLE DE CHALCO SOLIDARIDAD": "VALLE DE CHALCO SOLIDARIDAD",
    "VENUSTIANO CARRANZA": "VENUSTIANO CARRANZA",
    "VILLA DE ALLENDE": "VILLA DE ALLENDE",
    "VILLA DEL CARBON": "VILLA DEL CARBON",
    "VILLA GUERRERO": "VILLA GUERRERO",
    "VILLA VICTORIA": "VILLA VICTORIA",
    "XALATLACO": "XALATLACO",
    "XOCHIMILCO": "XOCHIMILCO",
    "XONACATLAN": "XONACATLAN",
    "ZACAZONAPAN": "ZACAZONAPAN",
    "ZACUALPAN": "ZACUALPAN",
    "ZINACANTEPEC": "ZINACANTEPEC",
    "ZUMPAHUACAN": "ZUMPAHUACAN",
    "ZUMPANGO": "ZUMPANGO",
    # -- Alias explícitos: typos y abreviaturas reales del dataset --
    "CHIMALHUCAN": "CHIMALHUACAN",
    "CHIMALHUACACAN": "CHIMALHUACAN",
    "CHINMALHUACAN": "CHIMALHUACAN",
    "CHIMALHJUACAN": "CHIMALHUACAN",
    "CHUIMALHUACAN": "CHIMALHUACAN",
    "IZXTAPALUCA": "IXTAPALUCA",
    "IZTAPALUCA": "IXTAPALUCA",  # variante con Z en vez de X
    "TLANEPANTLA": "TLALNEPANTLA",
    "TLANEPANTAL": "TLALNEPANTLA",
    "TLALNEPLANTLA DE BAZ": "TLALNEPANTLA",
    "CUAHUTEMOC": "CUAUHTEMOC",
    "CUAHTEMOC": "CUAUHTEMOC",
    "NEZAHHUALCOYOTL": "NEZAHUALCOYOTL",
    "NEZAHUALCOY": "NEZAHUALCOYOTL",
    "IXTAPALAPA": "IZTAPALAPA",  # variante con X en vez de Z
    "IZTALAPA": "IZTAPALAPA",
    "IZTALCO": "IZTACALCO",
    "LOS REYES LA PAZ": "LA PAZ",  # cabecera municipal de "La Paz"
    # "LOS REYES" a secas (sin "LA PAZ"/"ACAQUILPAN") es ambiguo en general
    # -- existe "Los Reyes" en Coyoacán y "Los Reyes Ixtacala" en
    # Tlalnepantla además de este -- pero en el dataset real las 6 filas que
    # llegan a esta forma bare ("EDO. DE MEX- LOS REYES", etc.) vienen todas
    # de la misma unidad notificante, "HOSPITAL GENERAL DR. GUSTAVO BAZ
    # PRADA", jurisdicción NEZAHUALCOYOTL -- el mismo hospital/jurisdicción
    # que en este mismo dataset solo reporta "LOS REYES LA PAZ" y
    # "LOS REYES ACAQUILPAN" como variantes completas (nunca "Los Reyes" de
    # Coyoacán ni de Tlalnepantla, fuera de esa jurisdicción). Evidencia
    # real del Excel, no una suposición.
    "LOS REYES": "LA PAZ",
    "LOS REYES ACAQUILPAN": "LA PAZ",
    "LAPAZ": "LA PAZ",
    "VALLE DE CHALCO": "VALLE DE CHALCO SOLIDARIDAD",
    "SAN VICENTE CHICOLOAPAN": "CHICOLOAPAN",  # nombre histórico de Chicoloapan
    "CHICOLOAPN": "CHICOLOAPAN",
    "VENUSTIANO CARRANZ": "VENUSTIANO CARRANZA",
    "VENUZTIANO CARRANZA": "VENUSTIANO CARRANZA",
    "VENUSTUANO CARRANZA": "VENUSTIANO CARRANZA",
    "TLAMANALCO": "TLALMANALCO",
    "TLALMANANCO": "TLALMANALCO",
    "CHINCONCUAC": "CHICONCUAC",
    # "LA MAGDALENA" a secas se quitó de este catálogo (no se agrega alias):
    # la única fila real del dataset que llega a esta forma bare
    # ("EDO. DE MEX- LA MAGDALENA") viene del mismo hospital/jurisdicción de
    # Nezahualcóyotl que sí respalda "LOS REYES" (arriba) -- pero, a
    # diferencia de "Los Reyes La Paz"/"Los Reyes Acaquilpan", ninguna otra
    # fila del dataset usa una forma completa tipo "LA MAGDALENA X" que
    # apunte a qué "La Magdalena" es. "La Magdalena Contreras" es una
    # alcaldía de CDMX geográficamente lejana de esa jurisdicción de Edomex
    # oriente, y cuando el dataset sí se refiere a ella lo hace explícito
    # ("MAGDALENA CONTRERAS", ver abajo) -- que esta fila NO lo diga es
    # evidencia en contra, no a favor. Con una sola fila y sin corroboración
    # geográfica real, se prefiere que caiga en OTROS a clasificarla con
    # confianza a un municipio que podría ser el incorrecto.
    "MAGDALENA CONTRERAS": "LA MAGDALENA CONTRERAS",
    "ALCALDIA COYOACAN": "COYOACAN",
    "ALCALDIA IZTACALCO": "IZTACALCO",
    "SAN MARCO ATENCO": "SAN MATEO ATENCO",  # typo (distancia de edición 2)
    "CUAJIMALPA": "CUAJIMALPA DE MORELOS",
    "TEOLUYUCAN": "TEOLOYUCAN",
    "COACALCO": "COACALCO DE BERRIOZABAL",
    "TESUPILCO": "TEJUPILCO",
    "TEPETIXPLA": "TEPETLIXPA",  # transposición de letras
    # Localidades/colonias bien documentadas dentro de un único municipio
    # (mismo patrón que "Los Reyes La Paz" / "San Vicente Chicoloapan"
    # arriba: nombre de una localidad, no del municipio que la contiene).
    "AGRICOLA ORIENTAL": "IZTACALCO",  # colonia de la alcaldía Iztacalco
    "SAN PABLO DE LAS SALINAS": "TULTITLAN",  # localidad del municipio
}

# FR-009: diccionarios canónicos cerrados de resultado_prueba.
_RESULTADO_PRUEBA: dict[ResultadoPrueba, list[str]] = {
    "POSITIVO": ["POSITIVO", "SARS-COV-2", "DETECTADO", "POS", "CONFIRMADO", "+", "REACTIVO"],
    "NEGATIVO": ["NEGATIVO", "NO DETECTADO", "NEG", "-", "NO REACTIVO"],
    "PENDIENTE": [
        "PENDIENTE",
        "PEDIENTE",
        "EN PROCESO",
        "EN ANALISIS",
        "S/R",
        "SIN RESULTADO",
        "TRAMITE",
        "NO SE TOMO",
        "NO SE TOMÓ",
    ],
    "NO_CONCLUYENTE": [
        "INSUFICIENTE",
        "NO CONCLUYENTE",
        "INDETERMINADO",
        "MUESTRA INADECUADA",
        "REPETIR",
        "RECHAZO",
        "RECHAZADA",
    ],
}

# FR-009: diccionarios canónicos cerrados de estatus_paciente.
_ESTATUS_PACIENTE: dict[EstatusPaciente, list[str]] = {
    "AMBULATORIO": ["AMBULATORIO", "DOMICILIO", "CASA", "ALTA", "ESTABLE"],
    "HOSPITALIZADO": [
        "HOSPITALIZADO",
        "HOSPITAL",
        "INTERNADO",
        "UCI",
        "TERAPIA INTENSIVA",
        "URGENCIAS",
    ],
    "DEFUNCION": ["DEFUNCION", "FINADO", "FALLECIDO", "MUERTE", "OBITO", "DECEDIDO"],
}


def _normalizar_texto(texto: str) -> str:
    mayusculas = texto.upper()
    descompuesto = unicodedata.normalize("NFD", mayusculas)
    sin_acentos = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return " ".join(sin_acentos.split())


# Caracteres de puntuación que separan (o deberían separar) el nombre de la
# entidad del nombre del municipio en el dato crudo -- se reemplazan por un
# espacio, nunca se borran sin más, para no pegar dos palabras entre sí
# (ej. "EDO.DE MEX-CHICOLOAPAN" -> "EDO DE MEX CHICOLOAPAN", no
# "EDODE MEXCHICOLOAPAN").
_PUNTUACION_A_ESPACIO = str.maketrans({c: " " for c in ".,-'"})


def _quitar_puntuacion_y_digitos(texto: str) -> str:
    """Quita puntuación (reemplazada por espacio) y dígitos sueltos
    (borrados) -- artefactos de captura en la hoja de cálculo, ej.
    "CHIMALHUACAN5" o "CHA0LCO" en vez de "CHALCO". Nunca puede producir un
    falso match: ninguna clave de `_CATALOGO_MUNICIPIO` contiene dígitos."""
    sin_puntuacion = texto.translate(_PUNTUACION_A_ESPACIO)
    sin_digitos = "".join(c for c in sin_puntuacion if not c.isdigit())
    return " ".join(sin_digitos.split())


# FR-006: sinónimos explícitos y acotados de "Estado de México" / "Ciudad de
# México" / "Distrito Federal" realmente observados en el dataset (ver
# exploración documentada en el PR que amplió este catálogo). Ordenados del
# más largo al más corto para que, ante un prefijo ambiguo, se pruebe primero
# el sinónimo más específico (evita dejar un residuo como "ICO" al matchear
# "EDO MEX" dentro de "EDO MEXICO ...").
_SINONIMOS_ENTIDAD: tuple[str, ...] = tuple(
    sorted(
        (
            "ESTADO DE MEXICO",
            "EDO DE MEXICO",
            "EDO MEXICO",
            "EDO DE MEX",
            "EDO MEX",
            "EDO D MEX",
            "EDO DE ME",
            "EDO DE MRX",
            "EDOMEX",
            "CIUDAD DE MEXICO",
            "CIUDAD DE MEX",
            "DISTRITO FEDERAL",
            "CD DE MEXICO",
            "CD DE MEX",
            "CD MEXICO",
            "CD MEX",
            "CD MX",
            "CDMX",
            "C DE MEX",
        ),
        key=len,
        reverse=True,
    )
)


def _candidatos_sin_prefijo_entidad(texto_limpio: str) -> list[str]:
    """Todos los residuos posibles de quitar, del inicio o del final de
    `texto_limpio`, un sinónimo de `_SINONIMOS_ENTIDAD` -- puede haber más de
    un candidato cuando el nombre real del municipio empieza o termina con
    las mismas letras con las que termina/empieza un sinónimo más largo (ej.
    "EDO DE MEXALATLACO": tanto "EDO DE MEX" (10 caracteres) como el más
    corto "EDO DE ME" (9) calzan como prefijo, dejando "ALATLACO" y
    "XALATLACO" respectivamente -- solo el segundo es un municipio real,
    Xalatlaco). Se devuelven en el mismo orden que `_SINONIMOS_ENTIDAD` (más
    largo primero); quien llama decide cuál usar."""
    candidatos = []
    for sinonimo in _SINONIMOS_ENTIDAD:
        if texto_limpio.startswith(sinonimo):
            candidatos.append(texto_limpio[len(sinonimo) :].strip())
        if texto_limpio.endswith(sinonimo):
            candidatos.append(texto_limpio[: -len(sinonimo)].strip())
    return candidatos


def _quitar_prefijo_entidad(texto_limpio: str) -> str:
    """Quita, si está presente, un sinónimo de `_SINONIMOS_ENTIDAD` al
    inicio o al final de `texto_limpio` (ya sin puntuación ni dígitos, ver
    `_quitar_puntuacion_y_digitos`). No requiere espacio entre el sinónimo y
    el resto -- el dato crudo a veces pega el nombre del municipio
    directamente al de la entidad sin separador ("EDO DE MEXNEZAHUALCOYOTL",
    ya sin puntuación), y `str.startswith`/`str.endswith` lo cubren igual.

    Cuando el texto admite más de un candidato (ver
    `_candidatos_sin_prefijo_entidad`), se prefiere el primero cuyo residuo
    resuelve a una entrada real de `_INDICE_MUNICIPIO` -- elegir solo por
    longitud del sinónimo (probar primero el más largo y quedarse con el
    primero que calce, sin más) puede cortar de más cuando la letra inicial
    o final del municipio completa por accidente un sinónimo más largo. Si
    ningún candidato resuelve a un municipio real, no se adivina: se
    devuelve el texto intacto (el lookup posterior en `_INDICE_MUNICIPIO`
    cae a `OTROS` de todas formas)."""
    candidatos = _candidatos_sin_prefijo_entidad(texto_limpio)
    for candidato in candidatos:
        if candidato in _INDICE_MUNICIPIO:
            return candidato
    return texto_limpio


def _clave_municipio(valor: str) -> str:
    """Transforma un valor crudo -- o una clave de `_CATALOGO_MUNICIPIO` --
    a la forma usada para el lookup en `_INDICE_MUNICIPIO`: normalizado, sin
    puntuación ni dígitos sueltos, y sin el prefijo/sufijo de entidad si
    estaba presente. Se aplica por igual a ambos lados (ver comentario de
    FR-006 arriba) para que el resultado no dependa de si la clave del
    catálogo tiene puntuación (ej. "GUSTAVO A. MADERO")."""
    normalizado = _normalizar_texto(valor)
    sin_puntuacion = _quitar_puntuacion_y_digitos(normalizado)
    return _quitar_prefijo_entidad(sin_puntuacion)


def _construir_indice[T: str](catalogo: dict[T, list[str]]) -> dict[str, T]:
    indice: dict[str, T] = {}
    for canonico, sinonimos in catalogo.items():
        for sinonimo in sinonimos:
            indice[_normalizar_texto(sinonimo)] = canonico
    return indice


_INDICE_RESULTADO_PRUEBA = _construir_indice(_RESULTADO_PRUEBA)
_INDICE_ESTATUS_PACIENTE = _construir_indice(_ESTATUS_PACIENTE)
_INDICE_MUNICIPIO = {_clave_municipio(k): v for k, v in _CATALOGO_MUNICIPIO.items()}


def estandarizar_municipio(valor: str | None) -> str:
    """FR-006: catálogo explícito de mapeo directo (ver `_clave_municipio`
    para el paso de limpieza de prefijo de entidad); residencias no
    identificadas -> `OTROS`."""
    if valor is None:
        return _MUNICIPIO_OTROS
    return _INDICE_MUNICIPIO.get(_clave_municipio(valor), _MUNICIPIO_OTROS)


def estandarizar_resultado_prueba(valor: str | None) -> ResultadoPrueba:
    """FR-009: diccionario canónico cerrado; fallback -> `NO_ESPECIFICADO`."""
    if valor is None:
        return "NO_ESPECIFICADO"
    resultado = _INDICE_RESULTADO_PRUEBA.get(_normalizar_texto(valor))
    return resultado if resultado is not None else "NO_ESPECIFICADO"


def estandarizar_estatus_paciente(valor: str | None) -> EstatusPaciente:
    """FR-009: diccionario canónico cerrado; fallback -> `NO_ESPECIFICADO`."""
    if valor is None:
        return "NO_ESPECIFICADO"
    estatus = _INDICE_ESTATUS_PACIENTE.get(_normalizar_texto(valor))
    return estatus if estatus is not None else "NO_ESPECIFICADO"
