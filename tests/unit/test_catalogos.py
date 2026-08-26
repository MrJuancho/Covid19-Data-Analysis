from covid_analytics.cleaning.catalogos import (
    _CATALOGO_MUNICIPIO,
    _SINONIMOS_ENTIDAD,
    estandarizar_estatus_paciente,
    estandarizar_municipio,
    estandarizar_resultado_prueba,
)


def test_estandarizar_municipio_mapeo_directo() -> None:
    assert estandarizar_municipio("GAM") == "GUSTAVO A. MADERO"
    assert estandarizar_municipio("TLALNEPANTLA DE BAZ") == "TLALNEPANTLA"


def test_estandarizar_municipio_no_reconocido_es_otros() -> None:
    assert estandarizar_municipio("MUNICIPIO INEXISTENTE XYZ") == "OTROS"
    assert estandarizar_municipio(None) == "OTROS"


def test_estandarizar_municipio_prefijo_entidad_con_puntuacion() -> None:
    # Casos reales del Excel (ver exploración documentada en el PR que
    # amplió el catálogo): el prefijo de entidad viene con puntuación y
    # abreviaturas inconsistentes.
    assert estandarizar_municipio("EDO. DE MEX. NEZAHUALCOYOTL") == "NEZAHUALCOYOTL"
    assert estandarizar_municipio("EDO. DE MEX- NEZAHUALCOYOTL") == "NEZAHUALCOYOTL"
    assert estandarizar_municipio("CD DE MEX. - IZTAPALAPA") == "IZTAPALAPA"
    assert estandarizar_municipio("CDMX IZTACALCO") == "IZTACALCO"


def test_estandarizar_municipio_prefijo_entidad_sin_separador() -> None:
    # "EDO. DE MEXNEZAHUALCOYOTL" (1617 filas en el dataset real): el
    # nombre del municipio queda pegado al de la entidad sin espacio ni
    # puntuación entre "MEX" y el municipio.
    assert estandarizar_municipio("EDO. DE MEXNEZAHUALCOYOTL") == "NEZAHUALCOYOTL"


def test_estandarizar_municipio_sufijo_entidad() -> None:
    # El prefijo de entidad también aparece como sufijo.
    assert estandarizar_municipio("CHIMALHUACAN -EDO. DE MEX.") == "CHIMALHUACAN"
    assert estandarizar_municipio("IXTAPALUCA-EDO.MEX.") == "IXTAPALUCA"


def test_estandarizar_municipio_typos_reales() -> None:
    # Errores de captura reales encontrados iterando contra el Excel.
    assert estandarizar_municipio("TLANEPANTLA") == "TLALNEPANTLA"
    assert estandarizar_municipio("CUAHTEMOC") == "CUAUHTEMOC"
    assert estandarizar_municipio("NEZAHHUALCOYOTL") == "NEZAHUALCOYOTL"
    assert estandarizar_municipio("IXTAPALAPA") == "IZTAPALAPA"
    assert estandarizar_municipio("CHIMALHUCAN") == "CHIMALHUACAN"
    assert estandarizar_municipio("CHIMALHUACACAN") == "CHIMALHUACAN"


def test_estandarizar_municipio_nombre_coloquial_distinto_del_oficial() -> None:
    # El municipio oficial (fuente: shapefile INEGI) difiere del nombre
    # coloquial usado en la captura.
    assert estandarizar_municipio("LOS REYES LA PAZ") == "LA PAZ"
    assert estandarizar_municipio("VALLE DE CHALCO") == "VALLE DE CHALCO SOLIDARIDAD"
    assert estandarizar_municipio("SAN VICENTE CHICOLOAPAN") == "CHICOLOAPAN"
    assert estandarizar_municipio("GUSTAVO A MADERO") == "GUSTAVO A. MADERO"


def test_estandarizar_municipio_alias_corto_de_nombre_oficial_largo() -> None:
    # El nombre oficial del shapefile es más largo que el alias corto usado
    # en la captura (mismo patrón que "ECATEPEC" -> "ECATEPEC DE MORELOS").
    assert estandarizar_municipio("ECATEPEC") == "ECATEPEC"
    assert estandarizar_municipio("CUAJIMALPA") == "CUAJIMALPA DE MORELOS"
    assert estandarizar_municipio("COACALCO") == "COACALCO DE BERRIOZABAL"


def test_estandarizar_municipio_los_reyes_bare_respaldado_por_jurisdiccion() -> None:
    # "LOS REYES" a secas (sin "LA PAZ"/"ACAQUILPAN") mapea a "LA PAZ" --
    # respaldado por evidencia real del dataset: las 6 filas que llegan a
    # esta forma vienen todas del mismo hospital/jurisdicción
    # (Nezahualcóyotl) que en este mismo Excel solo reporta "LOS REYES LA
    # PAZ" / "LOS REYES ACAQUILPAN" como variantes completas (ver
    # comentario en _CATALOGO_MUNICIPIO).
    assert estandarizar_municipio("LOS REYES") == "LA PAZ"


def test_estandarizar_municipio_la_magdalena_bare_sin_respaldo_es_otros() -> None:
    # A diferencia de "LOS REYES" (arriba), "LA MAGDALENA" a secas NO tiene
    # respaldo real en el dataset para asumir "LA MAGDALENA CONTRERAS" (una
    # alcaldía de CDMX lejana de la jurisdicción de Edomex oriente de la
    # única fila real que llega a esta forma) -- se prefiere OTROS a
    # clasificar con confianza a un municipio que podría ser el incorrecto.
    assert estandarizar_municipio("LA MAGDALENA") == "OTROS"
    # "MAGDALENA CONTRERAS" (sin "LA") sigue siendo un alias explícito y sí
    # respaldado -- es simplemente la forma completa sin el artículo.
    assert estandarizar_municipio("MAGDALENA CONTRERAS") == "LA MAGDALENA CONTRERAS"


def test_estandarizar_municipio_digitos_sueltos_de_captura() -> None:
    # Artefactos de captura en la hoja de cálculo (ej. un número de fila
    # pegado al texto).
    assert estandarizar_municipio("CHIMALHUACAN5") == "CHIMALHUACAN"
    assert estandarizar_municipio("CHA0LCO") == "CHALCO"


def test_estandarizar_municipio_prefijo_ambiguo_no_corta_residuo_invalido() -> None:
    # Hallazgo de reviewer/data-auditor: "EDO DE MEX" (10 caracteres) calza
    # como prefijo de "EDO DE MEXALATLACO" porque la X inicial de XALATLACO
    # completa el patrón por accidente -- deja el residuo INVALIDO
    # "ALATLACO" en vez de probar el sinónimo más corto "EDO DE ME" (9
    # caracteres), que sí deja el residuo correcto "XALATLACO". Mismo
    # patrón con cualquier municipio real que empiece con "X" (Xochimilco,
    # Xonacatlán) -- los tres son municipios reales del Estado de México.
    assert estandarizar_municipio("EDO DE MEXALATLACO") == "XALATLACO"
    assert estandarizar_municipio("EDO DE MEXOCHIMILCO") == "XOCHIMILCO"
    assert estandarizar_municipio("EDO DE MEXONACATLAN") == "XONACATLAN"
    assert estandarizar_municipio("EDO. DE MEXALATLACO") == "XALATLACO"


def test_estandarizar_municipio_ningun_sinonimo_x_municipio_pegado_produce_otros() -> None:
    # Barrido sistemático: para cada sinónimo de entidad y cada municipio
    # real del catálogo, pegar sinónimo+municipio (sin separador, el mismo
    # patrón real que "EDO. DE MEXNEZAHUALCOYOTL") debe resolver siempre al
    # municipio correcto -- nunca a OTROS ni a otro municipio distinto. Esto
    # habría atrapado el caso de las X (Xalatlaco/Xochimilco/Xonacatlán) sin
    # tener que pensarlo a mano, y sigue vigente para cualquier municipio
    # que se agregue al catálogo en el futuro.
    municipios = sorted(set(_CATALOGO_MUNICIPIO.values()))
    fallos = [
        (sinonimo, municipio)
        for sinonimo in _SINONIMOS_ENTIDAD
        for municipio in municipios
        if estandarizar_municipio(f"{sinonimo}{municipio}") != municipio
    ]
    assert fallos == []


def test_estandarizar_municipio_bulk_import_del_shapefile() -> None:
    # Municipios del catálogo ampliado (no estaban en el catálogo de 17
    # nombres original) que ahora deben resolver directo.
    assert estandarizar_municipio("TEXCOCO") == "TEXCOCO"
    assert estandarizar_municipio("XOCHIMILCO") == "XOCHIMILCO"
    assert estandarizar_municipio("TULTITLAN") == "TULTITLAN"


def test_estandarizar_resultado_prueba_positivo() -> None:
    assert estandarizar_resultado_prueba("POSITIVO") == "POSITIVO"
    assert estandarizar_resultado_prueba("positivo") == "POSITIVO"
    assert estandarizar_resultado_prueba("REACTIVO") == "POSITIVO"


def test_estandarizar_resultado_prueba_negativo() -> None:
    assert estandarizar_resultado_prueba("NEGATIVO") == "NEGATIVO"


def test_estandarizar_resultado_prueba_pendiente_incluye_no_se_tomo() -> None:
    # FR-009: NO SE TOMO / NO SE TOMÓ / PEDIENTE deben mapear a PENDIENTE.
    assert estandarizar_resultado_prueba("PENDIENTE") == "PENDIENTE"
    assert estandarizar_resultado_prueba("NO SE TOMO") == "PENDIENTE"
    assert estandarizar_resultado_prueba("NO SE TOMÓ") == "PENDIENTE"
    assert estandarizar_resultado_prueba("PEDIENTE") == "PENDIENTE"


def test_estandarizar_resultado_prueba_no_concluyente_incluye_rechazo() -> None:
    # FR-009: RECHAZO / RECHAZADA deben mapear a NO_CONCLUYENTE.
    assert estandarizar_resultado_prueba("INDETERMINADO") == "NO_CONCLUYENTE"
    assert estandarizar_resultado_prueba("RECHAZO") == "NO_CONCLUYENTE"
    assert estandarizar_resultado_prueba("RECHAZADA") == "NO_CONCLUYENTE"


def test_estandarizar_resultado_prueba_fallback_no_especificado() -> None:
    assert estandarizar_resultado_prueba("VALOR-RARO-XYZ") == "NO_ESPECIFICADO"
    assert estandarizar_resultado_prueba(None) == "NO_ESPECIFICADO"


def test_estandarizar_estatus_paciente_ambulatorio_incluye_alta() -> None:
    assert estandarizar_estatus_paciente("AMBULATORIO") == "AMBULATORIO"
    assert estandarizar_estatus_paciente("ALTA") == "AMBULATORIO"
    assert estandarizar_estatus_paciente("ESTABLE") == "AMBULATORIO"


def test_estandarizar_estatus_paciente_hospitalizado() -> None:
    assert estandarizar_estatus_paciente("HOSPITALIZADO") == "HOSPITALIZADO"
    assert estandarizar_estatus_paciente("URGENCIAS") == "HOSPITALIZADO"


def test_estandarizar_estatus_paciente_defuncion_variantes_acento() -> None:
    assert estandarizar_estatus_paciente("DEFUNCION") == "DEFUNCION"
    assert estandarizar_estatus_paciente("DEFUNCIÓN") == "DEFUNCION"


def test_estandarizar_estatus_paciente_fallback_no_especificado() -> None:
    assert estandarizar_estatus_paciente("VALOR-RARO-XYZ") == "NO_ESPECIFICADO"
    assert estandarizar_estatus_paciente(None) == "NO_ESPECIFICADO"
