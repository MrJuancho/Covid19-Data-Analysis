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

`just gauntlet-fast` corre automáticamente vía un hook `PostToolUse` en
`.claude/settings.json` después de cada `Edit`/`Write` sobre un `.py`. **Si
acabas de agregar o modificar un hook en `.claude/settings.json` en esta
misma sesión, puede que el harness no lo recargue solo** — se verificó el
comando manualmente (funciona, bloquea con el error real de ruff/mypy) pero
no se pudo confirmar en vivo que el harness lo dispare sin que el usuario
abra `/hooks` una vez o reinicie la sesión. No asumas que un hook recién
escrito ya está activo solo porque el JSON es válido.

Si el cambio toca `cleaning/`, `ingestion/` o `analytics/`, considera si
también necesita property tests (`tests/property/`, ver los archivos
existentes como plantilla) y `just mutation <paquete>.<modulo>` (ej. `just
mutation cleaning.fechas`) sobre el módulo tocado — el mutation score es la
señal de si los tests verifican comportamiento o solo ejecutan líneas. Ver
`docs/adr/` para decisiones ya tomadas sobre defectos conocidos antes de
"corregirlos" de nuevo.

**Pendiente, no resuelto:** el hook equivalente para Antigravity CLI. Su
config vive fuera de este repo (`~/.gemini/antigravity-cli/settings.json`,
global, no versionado) y su `settings.json` no tiene una clave `hooks`
visible en el schema actual -- no se fabricó una a ciegas por no tener
documentación de su formato. Si Antigravity sí soporta hooks, falta
wirearlo ahí a mano.
