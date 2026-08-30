# ADR-0003: Punto ciego del pathspec del guantelete sobre archivos sueltos en `src/covid_analytics/`

**Estado:** Aceptado
**Fecha:** 2026-08-30
**Contexto del hallazgo:** Auditoría manual disparada por sospecha de que `models.py`,
`pipeline.py` y `__init__.py` (paquete raíz) nunca pasaron por el guantelete completo.

## Contexto

El pathspec `'src/covid_analytics/**/*.py'`, usado tanto en `gauntlet-fast` (justfile:28) como en
`mutation-diff` (justfile:73), no matchea archivos que viven directamente en
`src/covid_analytics/` — solo los que están dentro de un subpaquete (`cleaning/`, `ingestion/`,
etc.). Es un comportamiento documentado de glob-star doble en Git (`**/` exige al menos un
directorio intermedio en la mayoría de sus implementaciones), no una particularidad de este
justfile, pero nadie lo había verificado contra el árbol real.

Verificado empíricamente contra el commit `122ea27` (el que creó los tres archivos): el pathspec
matcheó los 19 archivos en subcarpetas y **cero** de los 3 sueltos en la raíz del paquete
(`models.py`, `pipeline.py`, `__init__.py`).

Se descartó primero la hipótesis de que esto fuera un problema de plantilla desactualizada
(`copier update`): Covid19 es anterior a la plantilla de la que se derivó el guantelete, el arnés
se retrofiteó a mano, y no existe `.copier-answers.yml` en este repo — no hay una plantilla de la
que "actualizar".

## Qué capas del guantelete corrieron sobre `models.py`/`pipeline.py`, y cuáles no

`__init__.py` del paquete raíz se excluye de esta tabla: está vacío (0 bytes), no hay nada que
auditar en su contenido.

| Capa | ¿Corrió antes de esta ADR? | Por qué |
|---|---|---|
| Formato (`ruff format --check`) | Sí | Corre sobre el árbol completo (`src tests`), sin pathspec — no le afecta el bug. |
| Arquitectura (`lint-imports`) | Sí | Mismo motivo: analiza el árbol completo. |
| Lint (`ruff check`) | **No, nunca** | Depende del pathspec roto en `gauntlet-fast`. |
| Tipos (`mypy --strict`) | **No, nunca** | Mismo motivo. |
| Tests dirigidos a `pipeline.py` | Parcial | `tests/integration/test_pipeline_end_to_end.py` cubre `ejecutar_pipeline`, pero nunca `main()` ni `_parsear_argumentos` (0% de cobertura en esas líneas). |
| Tests dirigidos a `models.py` | Sí, indirectamente | `tests/unit/test_resumen_calidad.py` ya prueba `construir_resumen_calidad` directo; el resto de las clases se ejercitan a través de `cleaning`/`analytics`. 100% de cobertura de línea, medido. |
| Mutation testing | **No, nunca** | Depende del mismo pathspec en `mutation-diff`. |

Razón de fondo: ninguno de los dos archivos se volvió a tocar desde `122ea27`, commit anterior a
que existieran los hooks de pre-commit (`22820eb`, `27b6fdf`) — todos los disparadores del
guantelete son diff-based, y nunca hubo un diff que los incluyera.

## Hallazgo separado: `gauntlet-fast` en CI corre sobre un diff vacío

`gauntlet-fast` calcula su diff contra `HEAD` (`git diff --name-only --diff-filter=d HEAD`). En un
checkout limpio — el estado normal de cualquier runner de CI que no tenga cambios sin commitear —
ese diff está vacío por construcción, verificado empíricamente. Esto es más amplio que el bug del
pathspec: significa que `ruff check` y `mypy --strict` **nunca han corrido en CI sobre ningún
archivo del proyecto**, no solo sobre estos tres. `gauntlet` (el target de pre-commit, que sí
corre con cambios sin commitear en el working tree) no tiene este problema — el vacío es
específico de invocar `gauntlet-fast`/`gauntlet-full` en un pipeline de CI post-checkout.

## Resultado de la auditoría de contenido (capas estáticas)

Con el pathspec roto evitado (invocando `ruff check` y `mypy --strict` directo sobre los dos
archivos, no vía `just`), ambos pasan limpio:

- `ruff check src/covid_analytics/models.py src/covid_analytics/pipeline.py` → sin hallazgos.
- `mypy --strict` sobre los mismos dos archivos → sin hallazgos.
- Cobertura de línea: `models.py` 100%, `pipeline.py` 98% después de agregar
  `tests/unit/test_pipeline_cli.py` (antes: `main()` y `_parsear_argumentos` en 0%, sin ningún
  test que pasara por `argparse` o por el manejo de excepciones de la CLI).
- Los tests nuevos son dirigidos, no exploratorios: cubren valores por defecto de argparse, el
  argumento requerido `--excel-path`, el choice inválido en `--layer`, el camino de error de
  `main()` (código de salida 1, mensaje con prefijo `"Error ejecutando el pipeline:"`, sin
  traceback crudo en stderr) y el camino de éxito para `--layer=silver` y `--layer=gold`. Los 6
  pasaron en verde en la primera corrida.

**Importante — esto no cierra la auditoría por sí solo.** Ruff y mypy encuentran estilo y tipos;
los dos defectos de contenido reales documentados en [[0002-duplicados-de-identidad|ADR-0002]]
(el patrón de edad incompleto en `_parece_edad`, el `and`/`or` invertido en
`unificar_demografia`) salieron de mutation testing y property tests, no del linter. Declarar
`models.py`/`pipeline.py` "limpios" con solo estas dos capas sería prematuro — falta la capa que
demostró ser la que realmente encuentra defectos de contenido en este proyecto. Ver
"Mutation testing" más abajo para el resultado de esa capa.

**Lo que sí es evidencia real, incluso antes de mutación**: que ruff/mypy nunca hubieran corrido
sobre estos archivos y, al correrlos, no aparezca nada, dice algo sobre la disciplina con la que
se escribieron originalmente (sin el arnés automatizado detrás) — es un resultado distinto de "no
encontramos nada porque no buscamos con la herramienta correcta". Esta distinción es la razón por
la que la capa de mutación abajo no es opcional para poder cerrar esta ADR.

## Mutation testing

Corrido con `just mutation models` / `just mutation pipeline` (`uv run mutmut run
'covid_analytics.<módulo>.*'`, que sí usa el propio filtro de mutmut, no el pathspec de Git roto
descrito arriba — no le afecta el mismo bug).

**`models.py`: 3 mutantes sobrevivientes iniciales, los 3 sobre `construir_resumen_calidad`,
ninguno un bug de producción, los 3 huecos de test reales.** Cada uno se cerró con un test
dirigido nuevo en `tests/unit/test_resumen_calidad.py`:

| Mutante | Qué cambiaba | Por qué sobrevivía | Test que lo mata |
|---|---|---|---|
| `fechas_anomalas_fuera_ventana: int = 0` → `= 1` | Default del parámetro | Ningún test lo omite para ejercitar el default (todos lo pasan explícito o no lo verifican) | `test_construir_resumen_calidad_fechas_anomalas_por_defecto_es_cero` |
| `total > 0` → `total > 1` | Guarda contra división entre cero | Ningún test cubre `total == 1` (los existentes usan 0, 2 y 4) — con `total == 1` y 1 huérfano, el original da 100% y el mutante da 0% | `test_construir_resumen_calidad_con_un_solo_registro_huerfano_da_cien_por_ciento` + su contraparte con `cruces_exitosos=1` |
| `datetime.now(UTC)` → `datetime.now(None)` | Timezone-awareness del timestamp | Nada verificaba `tzinfo` | `test_construir_resumen_calidad_timestamp_es_utc` |

Confirmado: **0 sobrevivientes** en `models.py` tras agregar los 4 tests.

**`pipeline.py`: se dividió por función.**

`_construir_dataframe_silver` — 3 sobrevivientes iniciales, los 3 reales: `columns=None` en vez
de la lista explícita de campos del modelo (con `casos=[]` esto produce un DataFrame **sin
columnas**, no con el schema vacío correcto), y `pd.to_datetime(None)` en el loop de columnas de
fecha (nada comprobaba que la conversión preservara el valor real, solo que no explotara).
Cerrados en `tests/unit/test_pipeline_dataframe.py` (orden/presencia de columnas con y sin casos,
dtype y valor de las columnas de fecha). **0 sobrevivientes** tras el fix.

`_escribir_parquet` — 7 sobrevivientes iniciales; 2 reales, 5 equivalentes (verificado
empíricamente, no por intuición):

| Mutante | ¿Real? | Evidencia |
|---|---|---|
| `index=False` → `index=True` | **Real** | Agrega una columna `__index_level_0__` al schema crudo del Parquet (`pq.read_schema`), invisible vía `pd.read_parquet` porque pandas la restaura como índice de forma transparente — por eso el primer intento de test no lo mataba. Cerrado en `test_escribir_parquet_no_agrega_columna_de_indice`, inspeccionando el schema con pyarrow directo. |
| `compression="snappy"` → `None` | **Real** | Metadata del Parquet cambia de `SNAPPY` a `UNCOMPRESSED` (verificado con `pq.ParquetFile(...).metadata`). Cerrado en `test_escribir_parquet_usa_compresion_snappy`. |
| `compression="snappy"` → `"SNAPPY"` (mayúsculas) | Equivalente | El codec de pyarrow es case-insensitive — probado: ambos producen el mismo tag `SNAPPY` en metadata. No hay comportamiento que un test pueda distinguir. |
| Elimina `engine="pyarrow"` | Equivalente en este entorno | `pandas.to_parquet` sin `engine=` resuelve a pyarrow igual (único engine instalado / preferido). Solo dejaría de ser equivalente si el entorno tuviera fastparquet también instalado. |
| Elimina `compression="snappy"` | Equivalente | El default de pandas/pyarrow para Parquet ya es `snappy`. |
| `index=False` → `index=None` | Equivalente para este caso | El DataFrame siempre llega con `RangeIndex` por defecto (sin nombre) desde `pd.DataFrame.from_records`; con ese shape, `index=None` se comporta igual que `index=False`. Dejaría de ser equivalente si `_construir_dataframe_silver` alguna vez asignara un índice explícito. |
| Elimina `index=False` (queda en el default `None`) | Equivalente | Mismo razonamiento que el anterior. |

`ejecutar_pipeline` — inicialmente ~113 sobrevivientes combinados con `main`/`_parsear_argumentos`
(la primera cuenta estaba contaminada: un `grep` por `x_main__` también matcheaba
`covid_analytics.ui.app.x_main__...`, que tiene su propia función `main()` — corregido acotando el
grep al prefijo completo `covid_analytics.pipeline.`). De los reales:

- `destino_dir.mkdir(parents=True, exist_ok=True)` — 5 variantes mutando `parents`/`exist_ok` a
  `False`/`None`/ausente sobrevivían porque ningún test corría el pipeline contra un `output_dir`
  con varios niveles de carpetas faltantes, ni lo re-ejecutaba sobre un `output_dir` que ya
  existía. Ambos son escenarios reales (un usuario apuntando a una ruta nueva anidada, o
  reejecutando el pipeline sobre la misma salida). Cerrados en
  `test_pipeline_crea_directorios_de_salida_anidados_que_no_existen` y
  `test_pipeline_es_reejecutable_sobre_un_directorio_de_salida_existente`.
- `ingerir_bronze(excel_path, salt=salt)` — 2 variantes (quitando el forwarding de `salt`, o
  fijándolo a `None`) sobrevivían porque el test end-to-end existente pasaba un `salt` fijo pero
  nunca verificaba que afectara el hash resultante. Es la propiedad de seguridad más importante de
  esta función (Principio I) y no tenía ningún test que la protegiera. Cerrado en
  `test_pipeline_usa_el_salt_recibido_para_hashear_pii` (dos salts distintos → dos `paciente_id`
  distintos para el mismo registro).
- El resto (67 sobrevivientes) son, verificado uno por uno vía `mutmut show`, mutaciones del
  *contenido de los mensajes de `logger.info(...)`* (strings y argumentos de formato) — no hay
  ninguna aserción sobre logs en este proyecto, ni debería haberla: es observabilidad, no contrato,
  y Principio I es una razón adicional para no acoplar tests al contenido exacto de los logs. Se
  documentan como aceptados, no se persiguen.

`main` — 7 sobrevivientes iniciales; 1 real (`type(exc).__name__` → `type(None).__name__` en el
mensaje de error de la CLI: sin fix, el mensaje siempre habría dicho `"NoneType"` en vez del
nombre real de la excepción). Cerrado agregando `assert "FileNotFoundError" in salida.err` al test
existente. Los 6 restantes son mutaciones del string de `logging.basicConfig(format=...)` —
mismo criterio que arriba, aceptados.

`_parsear_argumentos` — 31 sobrevivientes iniciales; 1 real: `choices=["silver", "gold"]` mutado a
`choices=["SILVER", "gold"]` sobrevivía porque el *default* (`"silver"`) nunca pasa por la
validación de `choices` de argparse — solo un valor pasado explícito la ejercita, y ningún test
pasaba `--layer silver` de forma explícita (solo el inválido `"bronze"` y, en otro archivo,
`--layer gold`). Un typo de mayúsculas en esa lista habría roto silenciosamente el valor
documentado y por default sin que ningún test lo notara. Cerrado con
`test_parsear_argumentos_acepta_los_choices_documentados_de_layer` (parametrizado sobre `silver` y
`gold`). Los 30 restantes son texto de `help=`/`description=`/`prog=` de argparse — no afecta
comportamiento, aceptados por el mismo criterio.

**Resumen: de ~154 mutantes sobrevivientes reales (excluyendo la contaminación del grep) sobre los
dos archivos, 13 representaban huecos de test genuinos — cerrados con 13 tests nuevos entre
`test_resumen_calidad.py`, `test_pipeline_dataframe.py`, `test_pipeline_cli.py` y
`test_pipeline_end_to_end.py` — y el resto son mutantes equivalentes o sobre contenido cosmético
(logs, help text) sin comportamiento observable que un test pueda diferenciar razonablemente. Cero
bugs de producción encontrados en ninguno de los dos archivos.**

## Decisión

1. Se documenta el bug del pathspec (`'src/covid_analytics/**/*.py'` no matchea archivos sueltos
   en la raíz del paquete) y el diff-vacío-en-CI como deuda separada de esta auditoría de
   contenido — arreglarlos es un cambio de infraestructura del guantelete (`justfile`), no de
   `covid_analytics`, y queda fuera del alcance de esta ADR.
2. No se modifica el código de `models.py` ni `pipeline.py`: ni las capas estáticas ni mutation
   testing encontraron defectos de producción que justifiquen un cambio. Esta vez sí se considera
   la auditoría de contenido cerrada — las tres capas corrieron (estático, cobertura, mutación) y
   las tres coinciden.
3. Sí se agregan tests nuevos en `tests/unit/test_pipeline_cli.py`,
   `tests/unit/test_pipeline_dataframe.py`, `tests/unit/test_resumen_calidad.py` y
   `tests/integration/test_pipeline_end_to_end.py` — 13 en total — para cerrar los huecos reales
   que mutation testing sí encontró (ver sección anterior). Ninguno cambia el comportamiento
   documentado; todos pasaron en verde contra el código ya existente.
4. Los mutantes sobrevivientes restantes (equivalentes, o sobre contenido cosmético como logs y
   help text de argparse) se documentan como aceptados en la sección anterior, no se persiguen —
   perseguirlos no compraría ninguna protección real, solo tests frágiles acoplados a texto.

## Consecuencias

- Cualquier archivo `.py` nuevo que se agregue directo en `src/covid_analytics/` (sin subpaquete)
  quedará fuera de `gauntlet-fast` y `mutation-diff` hasta que se arregle el pathspec. Un agente o
  persona que agregue un archivo así debe correr `ruff check`/`mypy --strict` a mano sobre ese
  archivo hasta que el fix de infraestructura exista.
- El diff-vacío-en-CI implica que, hoy, el único lugar donde `ruff check`/`mypy --strict` corren
  de verdad es en el hook de pre-commit local (working tree con cambios) — CI actualmente no
  repite esa validación de forma independiente. Vale la pena una línea propia en el backlog de
  infraestructura del guantelete, separada de esta ADR.
