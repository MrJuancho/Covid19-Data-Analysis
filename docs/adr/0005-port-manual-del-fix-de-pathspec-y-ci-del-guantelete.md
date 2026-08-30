# ADR-0005: Port manual del fix de pathspec y CI del guantelete desde `gauntlet-template`

**Estado:** Aceptado
**Fecha:** 2026-08-30
**Contexto del hallazgo:** Continuación directa de [[0003-punto-ciego-del-pathspec-en-el-guantelete|ADR-0003]] — ese ADR auditó el *contenido* de `models.py`/`pipeline.py` invocando las
herramientas directo, sin arreglar la causa (el pathspec roto del `justfile`) porque quedó
anotada como deuda separada. Esta ADR cierra esa deuda: porta a mano, desde
`~/proyectos/gauntlet-template` (rama `main`, tags `v1.4.1` y `v1.5.0`), los dos fixes que ese
repo ya tiene publicados para el mismo patrón de bug.

**Nota de numeración:** existe una ADR-0004 real y anterior a esta (`docs/adr/0004-adopcion-del-template.md`, PR #3, `docs/adr-0004-rechazo-adopcion-template`, abierta desde 2026-08-27) que
investiga a fondo, con `copier update` corrido de verdad sobre copias desechables, por qué este
repo no puede adoptar `copier update`. Esta ADR **no repite esa investigación** -- la referencia y
se limita al port puntual de dos fixes. Si tu sesión ve esta ADR sin ver la 0004 en el árbol, es
porque su PR todavía no mergeó a `main`; no es un número libre para reusar.

## Por qué "portar a mano" y no `copier update`

Covid19-Data-Analysis es el proyecto de referencia **del cual se extrajo** `gauntlet-template` —
es anterior a la plantilla, no un proyecto generado por ella. No existe `.copier-answers.yml` en
este repo. La razón completa, con evidencia de dos corridas reales de `copier update` sobre
copias desechables (`_commit: v1.1.1` y `_commit: v1.2.0`, ambas con sobrescrituras silenciosas de
código de dominio real), está en ADR-0004 -- no se repite aquí. Lo que sí importa para esta ADR:
`copier update` no tiene con qué operar en este árbol, y el mecanismo correcto para traer un fix
de `gauntlet-template` hacia acá es leer el `justfile`/workflow de origen y adaptar los nombres a
mano, como se hizo en esta sesión.

## Cambio 1: pathspec `**/*.py` sin `:(glob)` (`justfile`, `gauntlet-fast` y `mutation-diff`)

Origen: `gauntlet-template` v1.4.1 (`template/justfile`, comentario en `gauntlet-fast`) y su
aplicación equivalente en `mutation-diff`. Sin el prefijo `:(glob)`, git exige un `/` literal
entre `**` y `*.py`, así que un archivo directamente bajo `src/covid_analytics/` (sin
subcarpeta) nunca matcheaba `'src/covid_analytics/**/*.py'`. Eso dejaba `__init__.py`,
`models.py` y `pipeline.py` fuera de `ruff check`, `mypy --strict` y mutation testing desde que
existe el proyecto — exactamente el hallazgo de ADR-0003, ahora con la causa arreglada en la
fuente, no solo rodeada.

Arreglo (idéntico en espíritu al de `gauntlet-template`, con `covid_analytics` en vez del
placeholder): pedirle a git el árbol completo (`-- src tests` / `-- src`) y filtrar la extensión
`.py` afuera con `grep`, sin depender de la semántica de wildmatch de git. Aplicado en
`justfile:gauntlet-fast` (antes calculaba `targets` con el pathspec roto) y
`justfile:mutation-diff` (antes calculaba `mods` igual). El resto de la lógica de
`mutation-diff` (diff contra `origin/main...HEAD`, sin el fallback de `gauntlet-template` v1.3.1
para un remoto ausente) **no se tocó** — está fuera del alcance de esta ADR porque Covid19 ya
tiene un remoto real desde siempre; ese fallback resuelve un problema de "proyecto recién
generado sin remoto" que este repo nunca tuvo.

## Cambio 2: recipe `gauntlet-ci` y el job `verificacion` de CI

Origen: `gauntlet-template` v1.5.0 (`template/justfile`, `template/.github/workflows/guantelete.yml`, ADR-0001 sección 7.2). El job `verificacion` de
`.github/workflows/guantelete.yml` llamaba a `just gauntlet`, que depende de `gauntlet-fast`
**sin argumentos** — su diff se calcula contra `HEAD`, vacío por construcción en cualquier
checkout limpio de CI. `ruff check` y `mypy --strict` nunca corrían en ese job, para ningún
archivo, en ningún PR de este repo — el mismo patrón de compuerta en verde sin haber verificado
nada, en la capa que menos margen de error tolera (bloquea merges a `main`).

Agregado el recipe `gauntlet-ci` (corre siempre sobre TODO el árbol, sin diff) y apuntado el job
`verificacion` a ese recipe en vez de a `gauntlet`. `gauntlet-fast`/`gauntlet` no se tocan para
uso local — siguen siendo diff-based a propósito, ese es el comportamiento correcto para el hook
de cada edición.

## Verificación: los dos escenarios reproducidos, no razonados

**Escenario 1 — violación pendiente sin commitear.** `echo "import os" > src/covid_analytics/__init__.py`, sin commitear, luego `just gauntlet-fast`:

```
F401 `os` imported but unused
 --> src/covid_analytics/__init__.py:1:8
  |
1 | import os
  |        ^^
help: Remove unused import: `os`

Found 1 error.
error: recipe `gauntlet-fast` failed with exit code 1
```

Falla, exit code 1, y **no** imprime "Sin cambios .py que revisar." — confirma que el pathspec
arreglado ahora sí ve `__init__.py`.

**Escenario 2 — la misma violación ya commiteada, sin diff pendiente (el escenario exacto de CI).** Se commiteó `__init__.py` con la violación en un commit temporal (`06f9df3`, revertido después de
verificar — ver más abajo), confirmando `git status --short src/covid_analytics/__init__.py` sin
salida (working tree limpio contra `HEAD`), y se corrió `just gauntlet-ci`:

```
uv run ruff check src tests
F401 `os` imported but unused
 --> src/covid_analytics/__init__.py:1:8
  |
1 | import os
  |        ^^
help: Remove unused import: `os`

Found 1 error.
error: recipe `gauntlet-ci` failed on line 67 with exit code 1
```

Falla, exit code 1, con el working tree limpio — confirma que `gauntlet-ci` no depende de ningún
diff, a diferencia de `gauntlet-fast`.

Nota lateral no planeada pero informativa: al commitear la violación para el Escenario 2, el
hook de pre-commit de este mismo repo (`gauntlet-fast (ruff + mypy --strict, archivos
cambiados)`) reportó **"Passed"** — porque `pre-commit` stashea los archivos sin commitear antes
de correr (en ese momento, el `justfile` con el fix todavía estaba sin commitear), así que corrió
la versión *vieja* de `gauntlet-fast` contra el pathspec roto, que no vio `__init__.py`. Es una
demostración en vivo, no buscada, del bug exacto que este ADR cierra.

Ambas violaciones se revirtieron después de verificar: `git reset --soft HEAD~1` deshizo el
commit temporal, `git reset HEAD -- src/covid_analytics/__init__.py` + `git checkout --
src/covid_analytics/__init__.py` devolvió el archivo a su estado original (0 bytes). `git status`
y `git log` confirman que no queda rastro del commit temporal ni de ninguna de las dos
violaciones.

## Resultado de `just gauntlet-ci` sobre el repo ya arreglado

Primera vez que `ruff check`/`mypy --strict` ven `__init__.py`, `models.py` y `pipeline.py` por
la vía normal del guantelete (no por invocación directa, como en ADR-0003):

```
uv run ruff check src tests
All checks passed!
uv run mypy --strict src
Success: no issues found in 25 source files
```

25 archivos fuente (antes 22, con el pathspec roto solo contaba lo que sí matcheaba). Sin
hallazgos nuevos — consistente con la auditoría de contenido de ADR-0003, que ya había corrido
estas mismas herramientas por invocación directa y tampoco encontró nada. `just gauntlet-ci`
completo (ruff + mypy + format + lint-imports + pytest, cobertura 94.75%) pasa limpio.

**Advertencia sobre el 22/25: es un conteo local, no de CI.** El job `verificacion` nunca había
corrido `mypy --strict` -- ni sobre 22 archivos ni sobre ningún otro número -- porque ese era
exactamente el bug que este ADR cierra. El "22" no tiene ninguna corrida de CI contra la cual
compararse; es el resultado de invocar `mypy --strict src` a mano, en esta máquina, antes del fix.
El número de referencia real es el que produzca la **primera** corrida de Actions con
`gauntlet-ci` ya en el workflow -- ver "Verificación en CI real" más abajo.

## Verificación en CI real (no solo local)

Correr `gauntlet-fast`/`gauntlet-ci` en esta máquina confirma que las recetas están bien escritas,
pero no confirma que el workflow las invoque bien dentro de GitHub Actions -- son cosas distintas,
y este repo nunca había tenido un PR donde `verificacion` corriera `ruff`/`mypy` de verdad. Este
commit se llevó al [PR #4](https://github.com/MrJuancho/Covid19-Data-Analysis/pull/4) (no a un
push directo a `main`) precisamente para disparar el evento `pull_request` del workflow y
obtener esa corrida real, en vez de asumir que el YAML hace lo que el comentario dice.

**Resultado, run [33303354864](https://github.com/MrJuancho/Covid19-Data-Analysis/actions/runs/33303354864), job `verificacion`, 2026-08-30T09:10Z (log literal, no resumido):**

```
uv run ruff check src tests
All checks passed!
uv run mypy --strict src
Success: no issues found in 25 source files
...
Contracts: 2 kept, 0 broken.
uv run pytest tests/unit tests/integration tests/property --cov=src --cov-fail-under=90
...
Required test coverage of 90% reached. Total coverage: 94.75%
206 passed, 2 xfailed, 2 warnings in 25.89s
```

Idéntico al resultado local (25 archivos, 206 tests, 94.75%) -- **el "25" ya no es un número
local sin contraparte de CI, es el número de la primera corrida real de Actions con
`gauntlet-ci` en el workflow.** Los cuatro jobs (`doctor`, `verificacion`, `mutacion`, `holdout`)
pasaron en verde en esa misma corrida. Esto cierra la pregunta abierta de la sección anterior: no
hubo un "22 de CI" nunca -- el primer número de CI que existió para estos archivos es este 25.

## Decisión

1. Se portan los dos fixes (pathspec en `gauntlet-fast`/`mutation-diff`, recipe `gauntlet-ci` +
   workflow) adaptando únicamente el nombre del paquete (`covid_analytics`) y las referencias a
   ADRs propias de este repo — sin adoptar cambios de `gauntlet-template` fuera de ese alcance
   (p.ej. el fallback de `origin/main` de la sección 7.1, que no aplica aquí).
2. No se modifica ningún archivo fuente de `covid_analytics` — esta ADR es sobre el arnés, no
   sobre el código que audita. El contenido de `models.py`/`pipeline.py` ya se auditó en
   ADR-0003 y sigue vigente.
3. No se repite mutation testing sobre `models.py`/`pipeline.py` en esta sesión: ADR-0003 ya lo
   corrió por invocación directa (bypaseando el pathspec roto) y esa conclusión no cambia por
   arreglar el pathspec en sí. Verificar que `just mutation-diff` (ahora con el pathspec
   arreglado) reproduzca ese mismo resultado end-to-end queda como deuda separada, anotada en
   `AGENTS.md`, no resuelta aquí.
4. Cualquier fix futuro de `gauntlet-template` que deba llegar aquí se porta a mano, leyendo el
   `justfile`/workflow de origen, igual que esta vez -- ver ADR-0004 para el porqué completo de
   por qué `copier update` no es una alternativa, no repetido aquí.

## Consecuencias

- `AGENTS.md`, sección "Deuda conocida", se actualiza con un puntero a esta ADR y la nota
  explícita de "sin Copier" para que nadie vuelva a buscar `copier update` en este repo.
- Cualquier archivo `.py` nuevo que se agregue directo en `src/covid_analytics/` (sin subpaquete)
  ya queda cubierto por `gauntlet-fast`/`mutation-diff`/`gauntlet-ci` — el punto ciego que motivó
  ADR-0003 no puede repetirse para archivos nuevos.
- El job `verificacion` de CI (`.github/workflows/guantelete.yml`) corre `ruff check`/
  `mypy --strict` sobre el árbol completo a partir de este commit -- confirmado con una corrida
  real de Actions (PR #4, run 33303354864), no solo con la lectura del YAML. Antes de esta ADR,
  ese job nunca los había corrido, para ningún archivo, desde que existe el workflow.
