# ADR-0004: Adopción de `gauntlet-template` -- rechazada, con evidencia

**Estado:** Rechazado
**Fecha:** 2026-08-26
**Contexto del hallazgo:** Paso 6 del guantelete (cierre del piloto de subagentes) -- se pidió
evaluar formalmente si este repositorio podía empezar a recibir actualizaciones del template
(`https://github.com/MrJuancho/gauntlet-template`) vía `copier update`, en vez de propagar a
mano cada mejora del template (como ya se hizo con las reglas de worktree/property tests de la
v1.2.0).

## Contexto

`gauntlet-template` se extrajo **de** este repositorio (Paso 4), no al revés: los archivos
portables (`justfile`, hooks, subagentes, CI) se generalizaron a partir de sus equivalentes
reales aquí, y los archivos específicos de dominio (`quality/gates.py`,
`quality/determinismo.py`, contratos de import-linter, `tests/property/`, `tests/holdout/`) se
reemplazaron en el template por un esqueleto genérico de ejemplo. Este repositorio nunca se
generó con `copier copy` -- no tiene `.copier-answers.yml`, y por lo tanto `copier update` no
funciona aquí sin fabricar ese archivo a mano.

## Procedimiento seguido

Todo el trabajo se hizo en copias desechables (`cp -r` a `/tmp/`), nunca en el repositorio real,
siguiendo el procedimiento pedido. Dos pruebas, no una:

**Prueba 1 -- adopción fijando `_commit: v1.1.1`** (para forzar un cambio real y verificable al
actualizar a v1.2.0, según lo pedido). Resultado: `copier update` tocó exactamente los 4 archivos
esperados (`.copier-answers.yml`, `.gitignore`, `AGENTS.md`, `justfile`) -- **ninguno** de la
lista de riesgo (`gates.py`, `determinismo.py`, contratos de import-linter, `tests/property/`,
`tests/holdout/`, `README.md`) se tocó. Pero dentro de esos 4 archivos:

- `justfile`: merge limpio, solo inserción (las dos recipes nuevas). Sin problema.
- `.gitignore`: el merge **borró silenciosamente**, sin generar conflicto ni archivo `.rej`,
  las reglas de protección de PII (`data/bronze/`, `data/silver/`, `*.xlsx`, `*.csv`, el
  allow-list de la capa Gold) y las entradas `SSHKey`/`SSHKey.pub`. No hubo ninguna señal de que
  algo se había perdido -- solo comparando `git diff` contra el original se nota.
- `AGENTS.md`: sí generó conflicto (`.rej`), y el contenido real de este repo (la sección
  "Deuda conocida" real) sobrevivió intacta -- pero el merge también **añadió** una segunda
  sección "## Deuda conocida" genérica del template, con marcadores `<!-- PROJECT-SPECIFIC -->`
  que no tienen sentido en un documento que no se generó desde el template. Resultado utilizable
  solo después de limpieza manual.

**Prueba 2 -- adopción fijando `_commit: v1.2.0`** (la versión actual, esperando que fuera un
no-op ya que no hay diferencia de plantilla entre "antes" y "después"). Resultado: **mucho peor**.
`copier update` sobrescribió, sin generar ningún conflicto ni `.rej`, contenido real de producción
con el esqueleto de ejemplo del template:

- `src/covid_analytics/quality/gates.py` -- el `GOLD_GATES` real (calibrado contra datos reales,
  documentado con ADR-0002) reemplazado por el gate de ejemplo `pct_valores_vacios` del template.
- `tests/holdout/conftest.py` y `tests/holdout/test_invariantes_dominio.py` -- las invariantes de
  dominio reales reemplazadas por el ejemplo sintético del template (150 y 74 líneas borradas
  respectivamente).
- `pyproject.toml::[tool.importlinter]` -- el contrato real de 5 capas Medallion ("Medallion:
  las capas no se saltan ni se invierten") reemplazado por el contrato de ejemplo de 2 capas del
  template.

Ambas pruebas se verificaron con `git diff`/`git status`, no de oídas. La segunda prueba se
confirmó además corriendo `just pipeline`/`just gates`/`just determinismo` sobre el estado
correcto (post-limpieza del `.venv` copiado, que inicialmente daba falsos 0% de cobertura por
apuntar a la ruta absoluta del repo original -- un artefacto del método de copia con `cp -r`, no
del propio `copier update`, descartado antes de sacar conclusiones).

## Por qué pasa esto

`copier update` asume que el archivo `_commit` registrado en `.copier-answers.yml` refleja con
precisión lo que el proyecto realmente tenía en el momento de esa generación -- calcula un merge
de tres vías entre (a) lo que el template habría generado en `_commit`, (b) lo que el template
genera en la versión nueva, y (c) el archivo real actual. Cuando (c) nunca fue realmente
generado por el template y diverge por completo de (a) -- que es exactamente la situación de
este repositorio, para casi todo `src/`, `tests/`, y `pyproject.toml` -- esa suposición se rompe.
El resultado no es un error visible ni un conflicto seguro: es una sobrescritura silenciosa,
porque desde el punto de vista de Copier, el archivo real "diverge de (a) tanto como (b)
diverge de (a)", así que aplicar (b) directamente parece una operación válida.

Fijar un `_commit` distinto (v1.1.1 vs. v1.2.0) no resuelve el problema de fondo -- cambia
*cuáles* archivos se ven afectados (los que cambiaron entre esas dos versiones del template),
pero no cambia el mecanismo que causa la sobrescritura. La Prueba 2 lo confirma: fijar la versión
"correcta" (la actual) no evitó el daño, lo empeoró, porque tocó archivos que la Prueba 1 nunca
alcanzó a comprometer.

## Decisión

**No se adopta `copier update` para este repositorio.** No se crea `.copier-answers.yml` en el
árbol real. La causa no es "hay que excluir 2 o 3 archivos" -- es que la lista de archivos en
riesgo real resultó ser prácticamente **todo** el código y los tests de dominio, no el pequeño
subconjunto anticipado al inicio de esta tarea. Intentar excluir suficientes rutas para que
`copier update` fuera seguro habría dejado la lista de exclusión más grande que la lista de
archivos que sí se podrían actualizar con seguridad (`justfile`, y posiblemente archivos nuevos
que el template agregue en el futuro y que este repo no tenga todavía) -- exactamente la señal
que este mismo encargo pedía reportar en vez de forzar.

Este repositorio sigue recibiendo mejoras del template **a mano**, revisando el `CHANGELOG`/diff
de versiones del template y portando manualmente lo que aplique -- el mismo proceso ya usado para
traer las reglas de worktree/property-tests de la v1.2.0 (Paso 6). Es más trabajo por mejora, pero
no arriesga corromper silenciosamente código de producción real.

## Consecuencias

- `gauntlet-template` sigue siendo la fuente de verdad para proyectos **nuevos** (`copier copy`
  desde cero) -- ahí el mecanismo de `copier update` sí es seguro, porque el proyecto generado
  parte exactamente de lo que el template produjo, sin la divergencia acumulada que rompe el
  supuesto de Copier.
- Si en el futuro se quiere retomar la idea de adopción retroactiva, la única vía segura
  observada sería regenerar los archivos específicos de dominio para que coincidan
  estructuralmente con el esqueleto del template antes de fijar `.copier-answers.yml` -- en la
  práctica, reescribir el propio dominio para encajar en la plantilla, lo cual no tiene sentido
  para un proyecto ya maduro. No se recomienda perseguir esto sin una razón de negocio concreta.
- Hallazgo para `gauntlet-template` en sí (reportado, no corregido aquí): el template no ofrece
  ninguna salvaguarda contra este escenario -- ni una validación de que el `_commit` fijado
  corresponda a contenido real, ni un modo de "solo advertir, nunca sobrescribir sin `.rej`" para
  archivos no declarados `.jinja`. Vale la pena documentarlo en el propio template como limitación
  conocida de `copier update` en general (no específica de este proyecto), para que quien lo use
  no asuma que fijar cualquier `_commit` "razonable" es sin riesgo.
