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

## Antes de dar por terminado un cambio

```bash
uv run mypy --strict src
uv run ruff check src tests && uv run ruff format --check src tests
uv run pytest --cov=src --cov-fail-under=90
uv run lint-imports
```

Si el cambio toca `cleaning/`, `ingestion/` o `analytics/`, considera si
también necesita property tests (`tests/property/`, ver los archivos
existentes como plantilla) y una corrida de `mutmut` acotada al módulo
tocado (`uv run mutmut run 'covid_analytics.<paquete>.<modulo>.*'`) — el
mutation score es la señal de si los tests verifican comportamiento o solo
ejecutan líneas. Ver `docs/adr/` para decisiones ya tomadas sobre defectos
conocidos antes de "corregirlos" de nuevo.
