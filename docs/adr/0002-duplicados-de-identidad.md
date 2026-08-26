# ADR-0002: Duplicados de identidad en `paciente_id`

**Estado:** Aceptado
**Fecha:** 2026-08-24
**Contexto del hallazgo:** Paso 1.1 del guantelete de mutation testing (property tests sobre
`cleaning/fechas.py`, `ingestion/pii.py`, `cleaning/demografia.py`).

## Contexto

Mutmut señaló `ingestion/pii.py::obtener_salt` con 12 mutantes sin ningún test. Al escribir
property tests de seguridad para `generar_hash_pii` (que produce `paciente_id` como
`SHA256(normalizar_nombre(nombre) + str(folio) + salt)`), una prueba dirigida reveló que la
concatenación no usa delimitador: `generar_hash_pii("AB", "C", salt)` y
`generar_hash_pii("A", "BC", salt)` producen el mismo hash. Medir el impacto real de ese defecto
sobre el dataset (`RED-NEGATIVA-COVID-02_VIGILANCIA-HOSPITALARIA 11.01.21.xlsx`, 20,148 pacientes
Silver antes de este ADR) llevó a un hallazgo mucho más grande: **18.79% de los registros Silver
comparten `paciente_id` con otro registro sin ser la misma persona en el mismo evento clínico.**

Esta ADR documenta lo que se investigó, lo que se descartó, lo que se arregló y lo que queda
como deuda documentada — para que un agente o persona futura no repita la investigación antes de
tocar `cleaning/merge.py`, `cleaning/demografia.py` o `ingestion/pii.py`.

## Hipótesis descartadas (con evidencia, no por intuición)

**1. ¿Es el defecto de concatenación sin delimitador?** No, es cosmético para este dataset.
Reingerido el Excel real con `generar_hash_pii` parcheado en memoria (delimitador `\x00`, sin
tocar ningún archivo), el conteo de colisión en Bronze fue **byte-idéntico**: 28,118 de 32,314
filas (87.01%) en ambos casos. El fix no cambia ningún resultado real porque, cuando dos filas
comparten `paciente_id`, el nombre normalizado y el folio ya son textualmente idénticos entre
ellas — no hay ambigüedad de concatenación que un delimitador resuelva. El test que documenta el
defecto sigue en `tests/property/test_pii_property.py` como
`@pytest.mark.xfail(strict=True)`: el bug es real y está probado, pero no se arregla porque
cambiar la fórmula del hash invalida todos los `paciente_id` ya calculados en Silver, y aquí no
tiene ningún beneficio medible que lo justifique.

**2. ¿`normalizar_nombre` colapsa nombres distintos?** No, en un 99.18% de los casos. Sobre los
14,059 grupos duplicados en Bronze (crudo, antes del cruce Seguimiento↔Nominal), **13,944
(99.18%) tienen texto crudo de nombre idéntico** entre las dos fuentes — ninguna normalización
de por medio. Solo 115 (0.82%) tienen nombre distinto que colapsa al mismo valor normalizado, y
su perfil (mismo número de palabras, 1-2 caracteres de diferencia, uno suele ser prefijo del
otro) es consistente con variante de captura del mismo nombre real, no con una normalización
agresiva perdiendo información — `normalizar_nombre` solo aplica mayúsculas, quita acentos y
colapsa espacios; no trunca ni descarta texto. `folio` es idéntico en el 100% de los 14,059
grupos. **Conclusión: el folio no es un identificador único de paciente en esta fuente.**

## Lo que sí se arregló: `cleaning/demografia.py`

Mutmut también señaló 6 mutantes vivos en `_parece_edad` y 1 en `unificar_demografia`
(`and`→`or` en la condición de intercambio sexo↔edad). Al escribir los property tests se
encontraron dos defectos reales y reproducibles, no solo huecos de cobertura:

- `_PATRON_MESES`/`_PATRON_DIAS` solo reconocían el formato compacto exacto (`"5D"`, `"3M"`).
  Cualquier variante en texto libre (`"5 DIAS"`, `"3 meses"`, `"1 DÍA"` con acento) caía al
  extractor genérico de dígitos y un bebé de 5 días quedaba con `edad=5.0` años.
- El mismo extractor genérico no tenía cota superior: una celda de fecha vacía/mal alineada que
  llega como string (`"1900-02-15 00:00:00"`) hacía que se extrajera `"1900"` como si fuera la
  edad. 11 de los 13 registros con `edad > 120` en el dataset real caían exactamente en `1900.0`
  — la firma de este defecto, no ruido aleatorio.

Ambos se corrigieron (regex permisivo + normalización de acentos + `_EDAD_MAXIMA_PLAUSIBLE=120`,
que convierte un valor implausible en el sentinel `-1.0` ya existente en vez de en un dato
incorrecto). Property tests en `tests/property/test_demografia_property.py`,
`test_analytics_demografia_property.py`; mutmut en 0 sobrevivientes en `cleaning/demografia.py`.

## El acoplamiento no anticipado: `demografia.py` → `merge.py`

El cruce heurístico (`cleaning/merge.py::cruzar_seguimiento_nominal`) empareja registros por la
llave sintética `(paciente_id, edad, sexo)`. Corregir `edad` cambia qué pares coinciden, lo que
cambia cuántas fusiones ocurren, lo que cambia el total de filas en Silver — un acoplamiento real
entre un módulo de limpieza y el módulo de cruce que ninguna prueba unitaria aislada podía ver.

Verificado exhaustivamente comparando la lógica vieja y la nueva sobre el mismo Excel:

| | Antes → Después |
|---|---|
| 9 fusiones **ganadas** | Bebés reales cuya edad estaba mal parseada en una de las dos hojas (`"5 DIAS"`→5.0 vs `"5 D"`→0.0), impidiendo un cruce que debía ocurrir. Con el fix, ambos lados llegan a `0.0` y el par se fusiona correctamente. |
| 3 fusiones **perdidas** | Un paciente real de 1 año (`"1"`→1.0) y un recién nacido de "1 día" (`"1 DIA"`, mal parseado a 1.0 por el bug) se fusionaban por una coincidencia del bug, no porque fueran la misma persona. Con el fix, `"1 DIA"` da correctamente `0.0` y el par deja de coincidir. |

Las 3 fusiones perdidas no son una regresión: eran errores clínicos — un neonato y un niño de un
año son categorías de riesgo distintas en vigilancia epidemiológica, y el bug los estaba
fusionando en un solo registro. **Un gate del tipo "el total de pacientes no debe cambiar" habría
marcado en rojo exactamente el arreglo correcto.** Es la razón por la que `gates.py` protege
causas (`duplicados_por_registro_hueco`, `duplicados_fuera_de_ventana`, `duplicados_por_demografia`),
no la cifra total de pacientes.

## Los tres buckets del duplicado residual (después del cruce)

Sobre los grupos de `paciente_id` que siguen duplicados tras `cruzar_seguimiento_nominal`
(siempre pares, nunca grupos de 3+ en este dataset), la causa se separa así:

| Causa | Qué significa | Gate |
|---|---|---|
| **Registro hueco** | Un registro con fecha clave (notificación o ingreso) pareado con uno sin ninguna de las dos (`estatus_paciente="NO_ESPECIFICADO"`). ~96% comparte edad+sexo exacto con su par — casi con certeza el mismo evento real, capturado de forma incompleta en una de las dos hojas fuente. | `duplicados_por_registro_hueco` |
| **Fuera de ventana** | Misma llave sintética exacta `(paciente_id, edad, sexo)`, pero la separación temporal excede los 7 días de `_VENTANA_MAXIMA_DIAS` (mediana ~30 días, hasta 366 en el dataset de referencia). | `duplicados_fuera_de_ventana` — **owner: epidemiologia**, ver "Pregunta abierta" abajo |
| **Demografía inconsistente** | Mismo `paciente_id` (mismo hash nombre+folio), pero edad y/o sexo distintos entre los dos registros de origen — ej. sexo `F` en Seguimiento vs `M` en Nominal, misma edad exacta. No es error de captura ambiguo: los valores crudos suelen ser limpios (`F`/`M` exacto en ambos lados), lo que apunta a que el folio se reutilizó entre dos personas reales distintas, no a un defecto de parseo. | `duplicados_por_demografia` |

Los presupuestos exactos medidos y su justificación viven en
`src/covid_analytics/quality/gates.py::GOLD_GATES`, no se repiten aquí para no tener dos fuentes
de verdad que puedan desincronizarse — ese módulo se re-evalúa en cada corrida del pipeline.

## Pregunta abierta (bucket "fuera de ventana")

¿Dos hospitalizaciones del mismo paciente separadas por 30+ días son un reingreso (deben seguir
siendo 2 registros) o el mismo episodio mal capturado (deberían fusionarse)? Es una decisión
clínica/epidemiológica, no técnica. Hasta que se decida, ese presupuesto tiene `owner:
"epidemiologia"` en `gates.py` y no se intenta bajar a 0 automáticamente.

## Decisión

1. No se arregla el delimitador de `generar_hash_pii` — es cosmético, probado, y el costo
   (invalidar todo `paciente_id` publicado) no tiene contrapartida en este dataset.
2. Sí se arregló `cleaning/demografia.py` — tenía impacto real y medible, y no invalida
   identidades ya calculadas de la misma manera (cambia clasificación de edad, no el hash de PII).
3. El acoplamiento demografia↔merge se documenta, no se revierte: el comportamiento nuevo es el
   correcto, aunque mueva el total de pacientes publicado.
4. El duplicado de identidad residual se acepta como deuda con presupuesto explícito en
   `gates.py`, categorizada por causa. No se intenta resolver en este ADR.
5. El README debe reportar identidades únicas junto al total de registros (ver README), porque
   "20,141 pacientes" ya no es una afirmación exacta sin ese matiz.

## Consecuencias

- `gates.py::pct_municipios_no_catalogados` falla en rojo intencionalmente (98.4% de los
  registros caen en el catálogo `"OTROS"`, catálogo con 17 municipios reales). No es parte de
  este ADR, pero comparte el mismo principio: el gate existe para que el número sea visible, no
  para que sea cero.
- Cualquier cambio futuro a `cleaning/merge.py` o a la extracción de `edad`/`sexo` en
  `ingestion/__init__.py` debe volver a correr `covid_analytics.quality.determinismo` (dos
  corridas del mismo Excel) antes de publicar — el acoplamiento documentado aquí es evidencia de
  que este pipeline tiene más interdependencias entre módulos de las que sugiere su separación en
  archivos.

### Actualización (2026-08-26)

La nota de arriba sobre `pct_municipios_no_catalogados` (98.4%, catálogo de 17 municipios) describe
el estado en la fecha original de este ADR, no el estado actual — se deja intacta por ser registro
histórico, pero ya no es una afirmación vigente. El catálogo se amplió a 138 municipios/alcaldías
(ver README, sección de hallazgos del tablero) y el sentinel `"OTROS"` bajó a ~20% de los
registros. El gate sigue siendo deuda documentada, no resuelta: ahora el margen contra el
presupuesto de 20% es de una fracción de un solo registro sobre 20,141 (ver `owner`/`trend` en
`gates.py::GOLD_GATES`), lo bastante ajustado como para que un solo alias del catálogo sin
evidencia real en el dataset (agregado o quitado) mueva el gate de lado.
