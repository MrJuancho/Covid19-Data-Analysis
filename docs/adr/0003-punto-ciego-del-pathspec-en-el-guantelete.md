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

Pendiente al momento de escribir la sección anterior. Ver actualización al final de esta ADR una
vez corrido `mutmut` sobre `covid_analytics.models` y `covid_analytics.pipeline` — con
`tests/unit/test_pipeline_cli.py` ya en el árbol, hay tests directos contra los cuales medir
mutantes sobrevivientes en la parte de `pipeline.py` que antes tenía 0% de cobertura.

## Decisión

1. Se documenta el bug del pathspec (`'src/covid_analytics/**/*.py'` no matchea archivos sueltos
   en la raíz del paquete) y el diff-vacío-en-CI como deuda separada de esta auditoría de
   contenido — arreglarlos es un cambio de infraestructura del guantelete (`justfile`), no de
   `covid_analytics`, y queda fuera del alcance de esta ADR.
2. No se modifica `models.py` ni `pipeline.py` a partir de las capas estáticas: no encontraron
   defectos que justifiquen un cambio. Esta decisión queda condicionada al resultado de mutation
   testing (sección anterior) antes de considerar la auditoría de contenido cerrada.
3. Sí se agrega `tests/unit/test_pipeline_cli.py` para cerrar la brecha de cobertura real
   (`main()`/`_parsear_argumentos` en 0%) descubierta durante la auditoría — independiente del
   resultado (verde), la CLI no tenía ningún test directo antes de esto.

## Consecuencias

- Cualquier archivo `.py` nuevo que se agregue directo en `src/covid_analytics/` (sin subpaquete)
  quedará fuera de `gauntlet-fast` y `mutation-diff` hasta que se arregle el pathspec. Un agente o
  persona que agregue un archivo así debe correr `ruff check`/`mypy --strict` a mano sobre ese
  archivo hasta que el fix de infraestructura exista.
- El diff-vacío-en-CI implica que, hoy, el único lugar donde `ruff check`/`mypy --strict` corren
  de verdad es en el hook de pre-commit local (working tree con cambios) — CI actualmente no
  repite esa validación de forma independiente. Vale la pena una línea propia en el backlog de
  infraestructura del guantelete, separada de esta ADR.
