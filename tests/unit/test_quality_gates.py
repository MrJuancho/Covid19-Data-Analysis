from datetime import datetime

from covid_analytics.quality.gates import (
    GOLD_GATES,
    _patron_fecha_clave,
    evaluar_gates,
    medir_metricas_calidad,
)
from tests.fixtures.silver_sintetico import construir_silver_sintetico

_PID_A = "a" * 64
_PID_B = "b" * 64
_PID_C = "c" * 64


def test_sin_duplicados_todos_los_gates_de_identidad_en_cero() -> None:
    df = construir_silver_sintetico(
        [
            {"paciente_id": _PID_A, "edad": 30.0, "sexo": "F"},
            {"paciente_id": _PID_B, "edad": 40.0, "sexo": "M"},
        ]
    )
    metricas = medir_metricas_calidad(df)
    assert metricas["paciente_id_duplicados_total"] == 0
    assert metricas["duplicados_por_registro_hueco"] == 0
    assert metricas["duplicados_fuera_de_ventana"] == 0
    assert metricas["duplicados_por_demografia"] == 0


def test_duplicado_por_registro_hueco() -> None:
    """Un registro con fecha clave pareado con uno sin ninguna (ni
    notificación ni ingreso) se clasifica como registro hueco."""
    df = construir_silver_sintetico(
        [
            {"paciente_id": _PID_A, "fecha_notificacion": datetime(2021, 1, 1)},
            {"paciente_id": _PID_A, "fecha_notificacion": None, "fecha_ingreso_hospital": None},
        ]
    )
    metricas = medir_metricas_calidad(df)
    assert metricas["duplicados_por_registro_hueco"] == 1
    assert metricas["duplicados_fuera_de_ventana"] == 0
    assert metricas["duplicados_por_demografia"] == 0


def test_patron_fecha_clave_sin_notificacion_ni_ingreso_es_sin_fecha_clave() -> None:
    """El valor centinela `"sin_fecha_clave"` en sí mismo no cambia la
    clasificación de `_clasificar_grupo_duplicado` -- ahí solo importa que no
    sea igual a "ambulatorio"/"hospitalizado" (ver
    `test_duplicado_por_registro_hueco`), así que el literal exacto no es
    observable a través de `medir_metricas_calidad`. Se comprueba llamando a
    `_patron_fecha_clave` directamente sobre una fila sin ninguna de las dos
    fechas clave."""
    fila = construir_silver_sintetico(
        [{"paciente_id": _PID_A, "fecha_notificacion": None, "fecha_ingreso_hospital": None}]
    ).iloc[0]
    assert _patron_fecha_clave(fila) == "sin_fecha_clave"


def test_duplicado_de_grupo_mayor_a_dos_es_registro_hueco() -> None:
    """No se observaron grupos de 3+ filas con el mismo paciente_id en el
    dataset real (siempre pares), pero _clasificar_grupo_duplicado los
    clasifica como registro_hueco por no encajar en la fusión
    ambulatorio+hospitalizado, que asume exactamente 2 filas."""
    df = construir_silver_sintetico(
        [
            {"paciente_id": _PID_A, "fecha_notificacion": datetime(2021, 1, 1)},
            {"paciente_id": _PID_A, "fecha_ingreso_hospital": datetime(2021, 1, 2)},
            {"paciente_id": _PID_A, "fecha_notificacion": datetime(2021, 1, 3)},
        ]
    )
    metricas = medir_metricas_calidad(df)
    assert metricas["duplicados_por_registro_hueco"] == 1
    assert metricas["duplicados_fuera_de_ventana"] == 0
    assert metricas["duplicados_por_demografia"] == 0


def test_duplicado_fuera_de_ventana() -> None:
    """Mismo paciente_id, misma edad y sexo, un ambulatorio y un
    hospitalizado -- pero separados por más de la ventana de fusión."""
    df = construir_silver_sintetico(
        [
            {
                "paciente_id": _PID_A,
                "edad": 30.0,
                "sexo": "F",
                "fecha_notificacion": datetime(2021, 1, 1),
            },
            {
                "paciente_id": _PID_A,
                "edad": 30.0,
                "sexo": "F",
                "fecha_ingreso_hospital": datetime(2021, 3, 1),
            },
        ]
    )
    metricas = medir_metricas_calidad(df)
    assert metricas["duplicados_fuera_de_ventana"] == 1
    assert metricas["duplicados_por_demografia"] == 0
    assert metricas["duplicados_por_registro_hueco"] == 0


def test_duplicado_por_demografia_inconsistente() -> None:
    """Mismo paciente_id, un ambulatorio y un hospitalizado, pero con
    sexo (o edad) distintos entre los dos registros de origen."""
    df = construir_silver_sintetico(
        [
            {
                "paciente_id": _PID_A,
                "edad": 30.0,
                "sexo": "F",
                "fecha_notificacion": datetime(2021, 1, 1),
            },
            {
                "paciente_id": _PID_A,
                "edad": 30.0,
                "sexo": "M",
                "fecha_ingreso_hospital": datetime(2021, 1, 3),
            },
        ]
    )
    metricas = medir_metricas_calidad(df)
    assert metricas["duplicados_por_demografia"] == 1
    assert metricas["duplicados_fuera_de_ventana"] == 0
    assert metricas["duplicados_por_registro_hueco"] == 0


def test_edad_fuera_de_rango_biologico_cuenta_valores_implausibles() -> None:
    df = construir_silver_sintetico(
        [
            {"paciente_id": _PID_A, "edad": 45.0},
            {"paciente_id": _PID_B, "edad": 1900.0},
            {"paciente_id": _PID_C, "edad": 121.0},
        ]
    )
    metricas = medir_metricas_calidad(df)
    assert metricas["edad_fuera_de_rango_biologico"] == 2


def test_pct_edad_sentinel_y_catalogos() -> None:
    df = construir_silver_sintetico(
        [
            {"paciente_id": _PID_A, "edad": -1.0, "municipio_residencia": "OTROS"},
            {
                "paciente_id": _PID_B,
                "edad": 30.0,
                "municipio_residencia": "TOLUCA",
                "derechohabiencia": "IMSS",
            },
        ]
    )
    metricas = medir_metricas_calidad(df)
    assert metricas["pct_edad_sentinel"] == 0.5
    assert metricas["pct_municipios_no_catalogados"] == 0.5
    assert metricas["pct_derechohabiencia_ninguna"] == 0.5


def test_evaluar_gates_aprueba_cuando_el_valor_esta_dentro_del_presupuesto() -> None:
    df = construir_silver_sintetico([{"paciente_id": _PID_A, "municipio_residencia": "TOLUCA"}])
    resultados = evaluar_gates(df)
    por_nombre = {r.nombre: r for r in resultados}
    assert por_nombre["paciente_id_duplicados_total"].aprueba is True
    assert set(por_nombre) == set(GOLD_GATES) - {"pipeline_es_determinista"}


def test_evaluar_gates_reprueba_cuando_el_valor_excede_el_presupuesto() -> None:
    """`pct_municipios_no_catalogados` debe fallar en rojo con el catálogo
    incompleto actual -- ese rojo es intencional, no un defecto del gate."""
    df = construir_silver_sintetico([{"paciente_id": _PID_A, "municipio_residencia": "OTROS"}])
    resultados = evaluar_gates(df)
    por_nombre = {r.nombre: r for r in resultados}
    assert por_nombre["pct_municipios_no_catalogados"].aprueba is False
