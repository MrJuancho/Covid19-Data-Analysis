"""Compuertas de calidad sobre los ARTEFACTOS (capa Silver), no sobre el código.

Cada presupuesto no-cero es deuda documentada con dueño y fecha, no un
umbral calibrado al estado actual -- ver docs/adr/0002-duplicados-de-identidad.md.

Los gates de identidad (`duplicados_*`) replican la taxonomía usada para
diagnosticar el bucket de `paciente_id` colisionado: un registro "hueco"
pareado con uno completo, una fusión perdida por ventana de tiempo, o
demografía inconsistente entre los dos registros de origen (ADR-0002).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from covid_analytics.cleaning.demografia import _EDAD_MAXIMA_PLAUSIBLE

GOLD_GATES: dict[str, dict[str, object]] = {
    # Identidad -- deuda documentada en ADR-0002. Los presupuestos son el
    # valor medido en la corrida de referencia (2026-08), no un techo
    # arbitrario: bajan cuando se resuelve la causa correspondiente.
    "duplicados_fuera_de_ventana": {"max": 468, "owner": "epidemiologia"},
    "duplicados_por_registro_hueco": {"max": 840},
    "duplicados_por_demografia": {"max": 615},
    "paciente_id_duplicados_total": {"max": 1893, "trend": "decreasing"},
    # Calidad de datos
    "edad_fuera_de_rango_biologico": {"max": 0},  # pasa por construcción (demografia.py)
    "pct_edad_sentinel": {"max": 0.02, "trend": "decreasing"},
    # Deuda documentada, mismo patrón que los gates de identidad de arriba.
    # El catálogo de municipios se amplió de 17 a 138 nombres (INEGI) y de
    # 98.4% a ~20% de OTROS (ver ADR-0002), pero el margen contra el 20% de
    # presupuesto es de un solo registro sobre 20,141 -- cualquier alias
    # nuevo que se quite (por falta de evidencia real, ver
    # cleaning/catalogos.py::_CATALOGO_MUNICIPIO, entrada "LA MAGDALENA") o
    # cualquier residencia adicional que caiga en OTROS puede tumbar el gate
    # sin que el catálogo en sí haya empeorado -- de hecho ya lo tumbó una
    # vez (2026-08-26, ver historial de commits). No se sube el `max`: es
    # la fragilidad real del margen, no un techo mal calibrado. Piso
    # conocido: ~19.8% de los registros no traen ningún dato de municipio en
    # la fuente (campo vacío o literalmente "OTROS").
    "pct_municipios_no_catalogados": {
        "max": 0.20,
        "owner": "epidemiologia",
        "trend": "decreasing",
    },
    "pct_derechohabiencia_ninguna": {"max": 0.95, "severity": "warn"},
    # Reproducibilidad -- NO se evalúa desde un solo DataFrame: compara dos
    # corridas completas del pipeline (ver `covid_analytics.quality.determinismo`).
    "pipeline_es_determinista": {"max": 0},
}


@dataclass(frozen=True)
class ResultadoGate:
    nombre: str
    valor: float
    presupuesto: dict[str, object]

    @property
    def aprueba(self) -> bool:
        maximo = self.presupuesto["max"]
        assert isinstance(maximo, int | float)
        return self.valor <= maximo

    @property
    def severity(self) -> str:
        return str(self.presupuesto.get("severity", "error"))


def _patron_fecha_clave(fila: pd.Series) -> str:
    if pd.notna(fila["fecha_notificacion"]):
        return "ambulatorio"
    if pd.notna(fila["fecha_ingreso_hospital"]):
        return "hospitalizado"
    return "sin_fecha_clave"


def _clasificar_grupo_duplicado(grupo: pd.DataFrame) -> str:
    """Clasifica un grupo de 2 filas con `paciente_id` idéntico por causa
    (ADR-0002). Grupos de tamaño != 2 no se observaron en el dataset real,
    pero se clasifican como "registro_hueco" por no encajar en la fusión
    ambulatorio+hospitalizado que las otras dos categorías sí requieren."""
    if len(grupo) != 2:
        return "registro_hueco"

    a, b = grupo.iloc[0], grupo.iloc[1]
    patrones = {_patron_fecha_clave(a), _patron_fecha_clave(b)}
    es_mezcla_fusionable = patrones == {"ambulatorio", "hospitalizado"}
    if not es_mezcla_fusionable:
        return "registro_hueco"

    if a["edad"] != b["edad"] or a["sexo"] != b["sexo"]:
        return "demografia"
    return "fuera_de_ventana"


def _medir_duplicados_identidad(df_silver: pd.DataFrame) -> dict[str, int]:
    conteos = df_silver.groupby("paciente_id").size()
    ids_duplicados = conteos[conteos > 1].index
    dup = df_silver[df_silver["paciente_id"].isin(ids_duplicados)]

    causas = {"registro_hueco": 0, "fuera_de_ventana": 0, "demografia": 0}
    for _, grupo in dup.groupby("paciente_id"):
        causas[_clasificar_grupo_duplicado(grupo)] += 1

    return {
        "duplicados_por_registro_hueco": causas["registro_hueco"],
        "duplicados_fuera_de_ventana": causas["fuera_de_ventana"],
        "duplicados_por_demografia": causas["demografia"],
        "paciente_id_duplicados_total": len(ids_duplicados),
    }


def medir_metricas_calidad(df_silver: pd.DataFrame) -> dict[str, float]:
    """Calcula el valor real de cada métrica de `GOLD_GATES` (salvo
    `pipeline_es_determinista`) a partir de la capa Silver ya persistida."""
    total = len(df_silver)
    metricas: dict[str, float] = dict(_medir_duplicados_identidad(df_silver))

    metricas["edad_fuera_de_rango_biologico"] = int(
        (df_silver["edad"] > _EDAD_MAXIMA_PLAUSIBLE).sum()
    )
    if total > 0:
        metricas["pct_edad_sentinel"] = float((df_silver["edad"] == -1.0).sum() / total)
        metricas["pct_municipios_no_catalogados"] = float(
            (df_silver["municipio_residencia"] == "OTROS").sum() / total
        )
        metricas["pct_derechohabiencia_ninguna"] = float(
            (df_silver["derechohabiencia"] == "NINGUNO").sum() / total
        )
    else:
        metricas["pct_edad_sentinel"] = 0.0
        metricas["pct_municipios_no_catalogados"] = 0.0
        metricas["pct_derechohabiencia_ninguna"] = 0.0

    return metricas


def evaluar_gates(df_silver: pd.DataFrame) -> list[ResultadoGate]:
    """Evalúa cada gate de `GOLD_GATES` (salvo `pipeline_es_determinista`,
    que requiere dos corridas) contra la capa Silver dada."""
    metricas = medir_metricas_calidad(df_silver)
    return [
        ResultadoGate(nombre, metricas[nombre], presupuesto)
        for nombre, presupuesto in GOLD_GATES.items()
        if nombre in metricas
    ]


def main() -> int:
    """CLI: evalúa los gates sobre `data/silver/casos_unificados.parquet`
    (invocada por `just gates`). No corre `pipeline_es_determinista` -- ver
    `just determinismo`, que necesita dos corridas completas y por eso vive
    fuera de `quality/` (evita que este paquete dependa de `pipeline`, que
    a su vez depende de `analytics` -- prohibido por el contrato de
    import-linter "quality es transversal")."""
    silver_path = Path("data/silver/casos_unificados.parquet")
    if not silver_path.exists():
        print(f"No existe {silver_path}. Corre 'just pipeline' primero.", file=sys.stderr)
        return 1

    df_silver = pd.read_parquet(silver_path)
    resultados = evaluar_gates(df_silver)

    hubo_falla = False
    for resultado in resultados:
        if resultado.aprueba:
            estado = "PASA"
        elif resultado.severity == "warn":
            estado = "WARN"
        else:
            estado = "FALLA"
            hubo_falla = True
        maximo = resultado.presupuesto["max"]
        print(f"{resultado.nombre:35s} valor={resultado.valor!r:12} max={maximo!r:8} [{estado}]")

    return 1 if hubo_falla else 0


if __name__ == "__main__":
    sys.exit(main())
