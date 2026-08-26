# justfile — la interfaz del guantelete.
#
# Los comandos viven aquí, no en la memoria de nadie.
# Cambiar una herramienta o su configuración no cambia la interfaz.

default:
    @just --list

# ---------------------------------------------------------------
# Guantelete escalonado
# ---------------------------------------------------------------

# Bucle interno — corre en cada edición vía hook.
# Objetivo: <5s EN CALIENTE. mypy --strict sobre TODO src/ tarda ~12.6s en
# frío y ~4.3s incluso acotado a 1-2 archivos (el costo es cargar los stubs
# de pandas/pydantic, no el análisis del archivo) -- medido esta sesión, no
# supuesto. Por eso: (a) se acota a los .py con cambios sin commitear (o a
# los que pasa el hook como argumento) en vez de todo src/, y (b) NUNCA se
# borra .mypy_cache/ en este camino -- una vez caliente (primera corrida de
# la sesión), las siguientes corridas son ~0.2s sea cual sea el archivo.
# Ese primer ~4s de la sesión es el costo real que queda; no hay forma de
# evitarlo sin perder --strict.
gauntlet-fast *files:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ -z "{{files}}" ]; then
        targets=$(git diff --name-only --diff-filter=d HEAD -- \
            'src/covid_analytics/**/*.py' 'tests/**/*.py' 2>/dev/null || true)
    else
        targets="{{files}}"
    fi
    if [ -z "$targets" ]; then
        echo "Sin cambios .py que revisar."
        exit 0
    fi
    uv run ruff check $targets
    py_src=$(printf '%s\n' $targets | grep '^src/' | grep '\.py$' || true)
    if [ -n "$py_src" ]; then
        uv run mypy --strict $py_src
    fi

# Cierre de slice — antes de commit. Objetivo: < 2min
gauntlet: gauntlet-fast
    uv run ruff format --check src tests
    uv run lint-imports
    uv run pytest tests/unit tests/integration tests/property --cov=src --cov-fail-under=90

# Pre-merge / CI. Incluye retención y mutación del diff.
gauntlet-full: gauntlet
    uv run pytest tests/holdout
    just mutation-diff

# Auditoría completa — nocturno. Sin límite de tiempo.
audit: gauntlet-full
    uv run mutmut run
    uv run mutmut results

# ---------------------------------------------------------------
# Mutation testing
# ---------------------------------------------------------------

# just mutation cleaning.fechas
mutation module:
    uv run mutmut run 'covid_analytics.{{module}}.*'
    uv run mutmut results

# Solo los módulos tocados en el diff contra main. El proyecto genera miles
# de mutantes; correrlos todos en cada PR es inviable (ver `just audit`
# para la corrida completa, nocturna).
mutation-diff:
    #!/usr/bin/env bash
    set -euo pipefail
    mods=$(git diff --name-only --diff-filter=d origin/main...HEAD -- 'src/covid_analytics/**/*.py' \
           | sed 's|src/||; s|/|.|g; s|\.py$||; s|\.__init__$||' | sort -u)
    if [ -z "$mods" ]; then echo "Sin módulos modificados."; exit 0; fi
    for m in $mods; do
        # covid_analytics/__init__.py (el paquete raíz) colapsa a "covid_analytics"
        # sin puntos -- mutmut nombra sus mutantes igual que los de CUALQUIER
        # submódulo (covid_analytics.x_foo, no covid_analytics.__init__.x_foo),
        # así que no existe un patrón fnmatch que lo acote sin matchear TODO
        # el proyecto (los miles de mutantes que este target existe para
        # evitar correr). Se detecta y se omite en vez de correr "todo" en
        # silencio disfrazado de "acotado". Verificado contra el árbol real:
        # los __init__.py de subpaquetes (covid_analytics.cleaning, etc.) no
        # tienen este problema -- ahí "*" solo alcanza a ese subpaquete.
        if [ "$m" = "covid_analytics" ]; then
            echo "AVISO: cambió src/covid_analytics/__init__.py (paquete raíz)."
            echo "  No hay patrón que lo acote sin correr TODO el proyecto -- se omite."
            echo "  Revisa ese archivo a mano, o corre 'just audit' para la corrida completa."
            continue
        fi
        echo "→ $m"
        uv run mutmut run "$m.*" || true
    done
    # `mutmut results` sin filtro lista TODO el proyecto (sobrevivientes +
    # nunca corridos de módulos que este target ni tocó) -- puro ruido acá.
    # Se filtra a los prefijos justo procesados, no al proyecto completo.
    echo
    echo "=== resumen (solo módulos de este diff) ==="
    for m in $mods; do
        [ "$m" = "covid_analytics" ] && continue
        uv run mutmut results 2>&1 | grep -E "^\s*${m//./\\.}\." || true
    done

# ---------------------------------------------------------------
# Pipeline y datos
# ---------------------------------------------------------------

excel := "RED-NEGATIVA-COVID-02_VIGILANCIA-HOSPITALARIA 11.01.21.xlsx"

pipeline:
    uv run python -m covid_analytics.pipeline \
      --excel-path "{{excel}}" --output-dir data/silver \
      --layer gold --gold-output-dir data/gold

# Evalúa GOLD_GATES sobre data/silver/casos_unificados.parquet (corre
# `just pipeline` primero si no existe). No incluye pipeline_es_determinista
# -- ver `just determinismo`.
gates:
    uv run python -m covid_analytics.quality.gates

# Corre el pipeline dos veces (a un scratch temporal, no toca data/) y
# compara los artefactos byte a byte salvo timestamps. La orquestación de
# "correr dos veces" vive aquí y no dentro de quality/determinismo.py a
# propósito: ese módulo solo puede leer artefactos, no importar
# covid_analytics.pipeline -- pipeline.py importa analytics, y el contrato
# de import-linter "quality es transversal" prohíbe esa cadena transitiva
# (verificado: import-linter sí sigue cadenas de imports, no solo directos).
determinismo:
    #!/usr/bin/env bash
    set -euo pipefail
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    uv run python -m covid_analytics.pipeline \
        --excel-path "{{excel}}" --output-dir "$tmp/silver_a" \
        --layer gold --gold-output-dir "$tmp/gold_a"
    uv run python -m covid_analytics.pipeline \
        --excel-path "{{excel}}" --output-dir "$tmp/silver_b" \
        --layer gold --gold-output-dir "$tmp/gold_b"
    uv run python -c "from covid_analytics.quality.determinismo import verificar_determinismo as v; import sys; r = v('$tmp/silver_a', '$tmp/gold_a', '$tmp/silver_b', '$tmp/gold_b'); print('Pipeline determinista: dos corridas produjeron artefactos idénticos (salvo timestamps).') if r.es_determinista else print('Pipeline NO determinista:\n  ' + '\n  '.join(r.diferencias), file=sys.stderr); sys.exit(0 if r.es_determinista else 1)"

dashboard:
    uv run streamlit run src/covid_analytics/ui/app.py

# ---------------------------------------------------------------
# Entorno
# ---------------------------------------------------------------

setup:
    uv sync
    @just doctor

# Verifica que las herramientas del guantelete existan.
# Un guantelete con una herramienta ausente falla abierto (fue exactamente
# el hallazgo de esta sesión con jq: ausente, y el hook que dependía de él
# habría dejado pasar cualquier edición sin avisar).
doctor:
    #!/usr/bin/env bash
    fallo=0
    for t in uv git python3 just; do
        command -v $t >/dev/null || { echo "FALTA: $t"; fallo=1; }
    done
    for m in ruff mypy pytest mutmut importlinter hypothesis pandera; do
        uv run python -c "import ${m//-/_}" 2>/dev/null || { echo "FALTA (paquete Python): $m"; fallo=1; }
    done
    [ $fallo -eq 0 ] && echo "Guantelete completo." || exit 1

clean:
    rm -rf mutants/ .hypothesis/ .mutmut-cache .coverage htmlcov/

# ---------------------------------------------------------------
# Aislamiento de roles de verificación (Paso 5)
# ---------------------------------------------------------------

# Crea un worktree aparte, en el commit actual (detached, no comparte rama
# con el árbol principal -- git no permite la misma rama en dos worktrees a
# la vez), para que `reviewer`/`data-auditor` trabajen sin interferir con
# `generator` ni entre sí. Ver AGENTS.md, "Aislamiento de roles" -- nace de
# un incidente real: dos roles de verificación corriendo en paralelo sobre
# el mismo árbol, uno cambiando de rama mientras el otro leía.
worktree-revision nombre:
    git worktree add --detach ".worktrees/{{nombre}}" HEAD
    @echo "Worktree listo en .worktrees/{{nombre}} (commit: $(git rev-parse --short HEAD))"

# Elimina el worktree de revisión cuando el rol termina. --force porque
# `uv sync`/`just doctor` dentro del worktree pueden dejar archivos sin
# trackear (uv.lock regenerado, .venv/) que `git worktree remove` sin
# forzar rechaza borrar -- es seguro forzarlo aquí porque estos worktrees
# son desechables por diseño: reviewer/data-auditor nunca escriben código
# fuente ahí (no tienen Edit/Write), así que no hay nada de valor que
# perder. Verificado: sin --force, `git worktree remove` falla en cuanto
# `uv sync` toca uv.lock dentro del worktree.
worktree-limpiar nombre:
    git worktree remove --force ".worktrees/{{nombre}}"
