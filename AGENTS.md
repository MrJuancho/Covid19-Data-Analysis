# AGENTS.md

Guía operativa para agentes que editan este repositorio. La política completa
(privacidad, PII, gates de calidad) vive en `.specify/memory/constitution.md`
— esto es un resumen práctico, no un reemplazo.

## Arquitectura: capas Medallion, con un cruce autorizado

```
covid_analytics.ui          (Streamlit, presentación)
covid_analytics.analytics   (agregaciones Gold)
covid_analytics.cleaning    (normalización, cruce Silver)
covid_analytics.ingestion   (lectura Bronze + seudonimización PII)
covid_analytics.models      (contratos Pydantic, sin dependencias internas)
```

Cada capa solo puede importar de las capas debajo de ella en esa lista, nunca
de las de arriba ni de sí misma en sentido inverso. Esto se aplica con
**import-linter** (`[tool.importlinter]` en `pyproject.toml`, contrato
`"Medallion: las capas no se saltan ni se invierten"`). Corre `uv run
lint-imports` antes de dar por terminado cualquier cambio que toque
imports entre módulos de `src/covid_analytics/`.

**`covid_analytics.pipeline` es la única excepción, por diseño.** Es el
orquestador CLI (`ejecutar_pipeline`): importa de `analytics`, `cleaning`,
`ingestion` y `models` a la vez porque su trabajo es coordinar las cuatro
capas en secuencia. Por eso **no aparece en la lista `layers` del contrato**
— si un agente resuelve un problema agregando `pipeline.py` a esa lista
porque "rompe el contrato", eso es un error: `pipeline.py` está fuera del
contrato a propósito, no es una capa. Ningún otro módulo debería necesitar
ese mismo privilegio; si aparece una segunda razón para cruzar capas
libremente, es señal de que algo debería vivir en `pipeline.py` en vez de
donde está, no de que el contrato necesita otra excepción.

`covid_analytics.quality` (compuertas de calidad sobre los artefactos de
datos, `gates.py`/`determinismo.py`) es transversal: puede leer `cleaning` y
`models` (necesita sus constantes y contratos de datos para clasificar
defectos), pero tiene prohibido depender de `ui` o `analytics` — un segundo
contrato de import-linter (`type = "forbidden"`) lo hace explícito. Si un
cambio en `quality/` empieza a importar de `analytics` o `ui`, es señal de
que esa lógica no pertenece a `quality`, no de que el contrato está mal.

## `tests/holdout/` es zona de retención — no editable, y a propósito

`tests/holdout/` verifica invariantes de dominio y contratos públicos del
artefacto final (Paso 1.4 del guantelete), no implementación. Un
`PreToolUse` hook en `.claude/settings.json` bloquea `Edit`/`Write` sobre
cualquier ruta que contenga `tests/holdout/` (también en `.claudeignore` y
`.antigravityignore`, aunque el hook es la barrera real — esos dos archivos
son preferencia, no bloqueo). Si una tarea parece requerir tocar ese
directorio, la respuesta casi siempre es que el código de producción tiene
un defecto, no que el test de retención esté mal — igual que
`tests/property/test_pii_property.py` documenta con `xfail(strict=True)`
en vez de silenciar. `uv run pytest` (sin filtrar rutas) sí ejecuta
`tests/holdout/` localmente y tú puedes ver el resultado — el bloqueo es
sobre editar/leer el contenido con herramientas de edición, no sobre ver si
pasa o falla. En CI corre por separado
(`.github/workflows/guantelete.yml`) de `tests/unit`+`tests/integration`+
`tests/property`, precisamente para que un cambio que "afina" los tests
visibles sin resolver el problema real siga siendo detectable.

## El `justfile` es la interfaz — no memorices comandos sueltos (Paso 1.5)

Los comandos del guantelete viven en `justfile`, no aquí (evita que este
archivo y el justfile se desincronicen). `just --list` los muestra todos.
Los tres que importan al editar código:

```bash
just gauntlet-fast   # bucle interno: ruff + mypy --strict, solo archivos con
                      # cambios sin commitear (o el que le pases como arg).
                      # <5s en caliente -- ver el comentario del recipe en el
                      # justfile para por qué NO corre sobre todo src/.
just gauntlet        # antes de commit: + ruff format --check + lint-imports
                      # + tests/unit+integration+property con cobertura ≥90%.
just gauntlet-full    # pre-merge/CI: + tests/holdout + mutation-diff
                      # (mutation testing acotado a los módulos del diff).
```

Si el cambio toca `cleaning/`, `ingestion/` o `analytics/`, considera si
también necesita property tests (`tests/property/`, ver los archivos
existentes como plantilla) y `just mutation <paquete>.<modulo>` (ej. `just
mutation cleaning.fechas`) sobre el módulo tocado — el mutation score es la
señal de si los tests verifican comportamiento o solo ejecutan líneas. Ver
`docs/adr/` para decisiones ya tomadas sobre defectos conocidos antes de
"corregirlos" de nuevo.

## Automatización del guantelete: 4 capas, cada vez más caras (Paso 2)

Depender de que un humano (o un agente) se acuerde de correr `just` es lo
que hizo que `mypy --strict` pasara horas sin correr en una sesión anterior.
Cuatro disparadores automáticos, cada uno interviene en un momento distinto
y con un costo distinto -- ninguno reemplaza a los otros:

| # | Capa | Cuándo | Qué corre | Qué atrapa |
|---|---|---|---|---|
| 1 | `PostToolUse` hook (`.claude/hooks/ruff_on_edit.sh`) | Cada `Edit`/`Write` sobre un `.py` | `ruff check` sobre ESE archivo | Errores de estilo/sintaxis apenas se escriben — el más barato, corre docenas de veces por turno |
| 2 | pre-commit (`.pre-commit-config.yaml`) | Cada `git commit` | `just gauntlet-fast` (ruff + mypy --strict, archivos cambiados) | Lo que el PostToolUse no cubre (mypy) o lo que alguien sin estos hooks activos (otro editor, un humano) se saltó |
| 3 | `Stop` hook (`.claude/hooks/gauntlet_stop.sh`) | Cada vez que un agente termina su turno | `just gauntlet-fast` | Cambios que el agente hizo y nunca llegó a commitear |
| 4 | CI (`.github/workflows/guantelete.yml`) | Cada push a `main` / cada PR | `just doctor` → `just gauntlet` → `tests/holdout` → `mutation-diff` | Todo lo anterior, más lo que pasó sin tocar Claude Code en absoluto, hold-out (afinado a tests visibles), y regresión de mutation score en el diff |

### El principio que las distingue: qué falla cerrado y qué falla abierto

**Los componentes de seguridad fallan CERRADOS; los de conveniencia fallan
ABIERTOS.** No es teórico — el Paso 1.4 tuvo un hook que dependía de `jq`
(ausente en este entorno) y habría caído a `exit 0` en silencio, dejando
pasar cualquier edición a `tests/holdout/`. Antes de dar por bueno un
componente nuevo, pregúntate qué hace cuando le falta una dependencia, no
solo cuando todo está instalado:

- **`PreToolUse` (bloqueo de holdout) — seguridad, falla CERRADO.** Si no
  se puede determinar la ruta del archivo por cualquier motivo (JSON
  malformado, campo ausente, `python3` mismo ausente), bloquea por defecto.
  Corrige un bug real que tenía la versión del Paso 1.4 (fallaba abierto en
  ese mismo escenario — el mismo patrón que el hallazgo de `jq`, solo que
  en el propio control de seguridad).
- **`PostToolUse` (ruff) — conveniencia, falla ABIERTO.** Si falta `uv`, no
  bloquea la edición, solo deja de dar feedback rápido. Un hallazgo real de
  ruff sí bloquea (exit 2): eso no es "falta la herramienta", es "la
  herramienta corrió y encontró algo" — sí se reporta.
- **`Stop` (gauntlet-fast) — decisión explícita, falla CERRADO.** No estaba
  clasificado en la tarea que originó este hook. Se decidió cerrado porque
  es la última revisión antes de que termine el turno: si fallara abierto y
  `just` desapareciera del entorno, un turno entero podría cerrarse sin que
  mypy/ruff corrieran ni una vez, en silencio — exactamente el problema que
  motivó todo este paso. Si no estás de acuerdo con esta clasificación,
  este es el lugar para cambiarla, con la misma razón documentada.
- **CI `doctor` — falla CERRADO por diseño de dependencia.** `verificacion`,
  `holdout` y `mutacion` declaran `needs: doctor`; si `just doctor` falla
  (falta una herramienta en el runner), los tres se saltan en vez de
  "pasar" por no haber corrido nada.

### Regla: primero el test rojo, luego el fix

Cuando encuentres un defecto real vía mutation testing (o cualquier otra
vía), el orden importa: escribe el test que lo prueba, confírmalo en rojo
contra el código actual, y *solo entonces* aplica el fix. No lo hagas al
revés. La razón no es estética — un test escrito después del fix nunca se
verificó contra el bug real, solo contra tu memoria de él.

Esta regla **no se aplicó** en el primer fix de `cleaning/fechas.py`
(Paso 1.1): el fix se aplicó antes de confirmar el test en rojo. Los fixes
posteriores en `ingestion/pii.py` y `cleaning/demografia.py` sí la
siguieron. No es hipotético — es la diferencia observable entre el primero
y los siguientes en el historial de commits de este repo.

### Mutation score: 90%, nunca 100%

Perseguir el último tramo hasta 100% produce tests contorsionados contra
mutantes que no representan bugs reales — reward hacking contra el propio
guantelete. Hay evidencia empírica de esto en el repo, no es una
abstracción: tres mutantes confirmados como equivalentes (comportamiento
idéntico al original, no solo "difícil de matar") y documentados con
`# pragma: no mutate` en vez de perseguidos con un test:

- `cleaning/fechas.py`: `unit="D"` vs `unit="d"` en pandas (mismo alias).
- `ingestion/pii.py`: `.encode("utf-8")` vs `.encode("UTF-8")` (Python
  normaliza el nombre del códec sin distinguir mayúsculas).
- `analytics/demografia.py`: `right=False` vs `right=None` en `pd.cut`
  (verificado con barrido de valores, sin diferencia de comportamiento).

## Deuda conocida (anotada, no resuelta aquí)

- **57 mutantes sin matar en `quality/gates.py`** — el módulo tiene 8 tests
  unitarios pero no property tests; encontrado corriendo `just
  mutation-diff` contra un diff real, no es una estimación.
- **`pct_municipios_no_catalogados` en rojo permanente** — el gate falla a
  propósito (98.4% vs 20% de presupuesto) porque el catálogo de municipios
  está genuinamente incompleto, no por un umbral mal calibrado. Necesita
  una decisión: asignarle `owner`+fecha como los gates de identidad
  (ver `quality/gates.py::GOLD_GATES` y ADR-0002), o degradarlo a
  `severity: "warn"` con un issue abierto que lo rastree. Ninguna de las
  dos se hizo todavía.
- **Hooks de Antigravity CLI (`.antigravityignore` ya existe, pero sin
  bloqueo real detrás)** — su config vive fuera de este repo
  (`~/.gemini/antigravity-cli/settings.json`, global, no versionado) y su
  `settings.json` no tiene una clave `hooks` visible en el schema actual.
  No se fabricó una sin documentación real del formato. Pendiente para un
  futuro Paso 3.
- **Confirmación en vivo de los hooks de Claude Code vía el harness**: el
  `PreToolUse` (holdout) y el `PostToolUse` (ruff) sí se confirmaron en
  vivo esta sesión (bloquearon ediciones reales durante la verificación del
  Paso 2.2). El `Stop` hook **no** — solo se pipe-testeó con stdin
  sintético (3 escenarios), porque solo dispara al terminar un turno, fuera
  del control de la conversación misma. Si editas `.claude/settings.json`
  de nuevo, no asumas que el harness recargó los hooks sin que el usuario
  abra `/hooks` una vez — ese paso sigue sin poder automatizarse.
