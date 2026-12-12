---
name: ocnos-corpus
description: Consulta el corpus académico completo de la revista Ocnos (347 artículos, 2005–2026) mediante SQLite + FTS5 sin dependencias externas. Úsala cuando el usuario pregunte sobre temáticas, autores, secciones concretas de artículos, citas, referencias bibliográficas o estadísticas de la revista Ocnos.
---

# Ocnos Corpus — Skill de Consulta Académica

Esta skill te permite responder preguntas sobre el corpus completo de la revista científica *Ocnos* (Revista de Estudios sobre Lectura, 347 artículos entre 2005 y 2026) consultando una base SQLite local con índice de texto completo `FTS5` (sin necesidad de GPU, Ollama ni librerías externas).

## Herramienta disponible

Ejecuta el script `scripts/ocnos_query.py` (relativo a esta carpeta de skill) con Python 3 (`python3` en Linux/macOS; en Windows usa `python` o `py` si `python3` no está disponible).
En la primera ejecución, si `ocnos.db` no existe en local ni en la caché del usuario (`~/.cache/ocnos-corpus/ocnos.db` en Linux/macOS o `%LOCALAPPDATA%\ocnos-corpus\ocnos.db` en Windows), el script la descarga automáticamente (~18 MB comprimido) desde la última Release de `sebastianmiras/ocnos-skill` y la guarda en caché para funcionar sin conexión en consultas posteriores. Además, comprueba automáticamente cada 30 días (de forma silenciosa y sin bloquear si no hay conexión) si existe una nueva Release para actualizar la base.

Para actualizar manualmente la base cuando se publiquen nuevos números de *Ocnos*:
```bash
python3 scripts/ocnos_query.py actualizar
```

### Subcomandos

1. **Búsqueda de artículos por filtros exactos y texto:**
   ```bash
   python3 scripts/ocnos_query.py buscar --autor "Cassany" --anio-desde 2010 --limite 15
   python3 scripts/ocnos_query.py buscar --idioma pt
   python3 scripts/ocnos_query.py buscar --texto "biblioteca escolar"
   ```

2. **Búsqueda de pasajes por relevancia BM25 (temáticas abiertas y expansión conceptual):**
   ```bash
   python3 scripts/ocnos_query.py buscar-texto --consulta "lectura placer adolescentes jóvenes secundaria ocio hábitos" --modo any --limite 10
   ```
   *Estrategia recomendada para preguntas temáticas o conceptuales:* como esta skill funciona 100 % offline con `SQLite + FTS5` (sin vectores), amplía siempre la consulta con **sinónimos, variantes léxicas y conceptos cercanos** usando `--modo any` (1 o 2 llamadas enfocadas), y luego profundiza leyendo las secciones clave con `seccion` o el artículo completo con `articulo`.

3. **Índice, resúmenes y palabras clave de un artículo:**
   ```bash
   python3 scripts/ocnos_query.py indice <article_id_o_doi>
   ```

4. **Leer una sección completa (y sus subsecciones):**
   ```bash
   python3 scripts/ocnos_query.py seccion <article_id_o_doi> "Metodología"
   ```

5. **Leer un artículo completo en Markdown limpio (reconstruido al vuelo desde SQLite):**
   ```bash
   python3 scripts/ocnos_query.py articulo <article_id_o_doi>
   python3 scripts/ocnos_query.py articulo <article_id_o_doi> --con-referencias
   ```

6. **Citas en contexto y referencias bibliográficas:**
   ```bash
   python3 scripts/ocnos_query.py citas --consulta "Galtung" --limite 20
   python3 scripts/ocnos_query.py citas --article-id <article_id> --limite 30
   python3 scripts/ocnos_query.py citas --consulta "Paladines-Paredes" --solo-en-corpus
   ```

7. **Estadísticas del corpus:**
   ```bash
   python3 scripts/ocnos_query.py estadisticas --metrica resumen
   python3 scripts/ocnos_query.py estadisticas --metrica por_anio
   python3 scripts/ocnos_query.py estadisticas --metrica top_autores --limite 15
   python3 scripts/ocnos_query.py estadisticas --metrica idiomas
   python3 scripts/ocnos_query.py estadisticas --metrica articulos_mas_citados_en_corpus --limite 10
   ```

## Reglas estrictas de respuesta

1. **Basado exclusivamente en el corpus:** consulta siempre la base de datos antes de responder. Nunca inventes artículos, autores, citas ni datos numéricos.
2. **Citación limpia (sin `article_id` ni página del PDF):** cita siempre **autores, año, título, volumen/número y nombre de la sección** cuando estén disponibles. Cuando el artículo tenga DOI en los resultados, formatéalo siempre como enlace Markdown clicable (`[DOI: 10.18239/...](https://doi.org/10.18239/...)`); si el artículo no tiene DOI en los resultados, simplemente omite el DOI sin inventarlo ni escribir «sin DOI disponible». **No muestres el identificador interno `article_id` ni menciones la página del PDF al usuario**; usa `article_id` solo internamente en los comandos `indice`, `seccion` y `articulo`.
3. **Prioridad a los últimos 3 años de publicación:**
   - Salvo que el usuario pida explícitamente un año, periodo, autor o artículo anterior concreto (o una evolución histórica), **prioriza y desarrolla primero los artículos de los últimos 3 años** (`reciente: true`, actualmente 2024–2026).
   - Si hay tanto resultados recientes como anteriores, desarrolla primero los recientes y **cierra con una pregunta de seguimiento ofreciendo ampliar con los estudios de años anteriores**.
   - Si solo existen resultados de años anteriores, preséntalos con normalidad indicando que las publicaciones del corpus sobre ese tema corresponden a esos años.
4. **Temas ausentes o fuera de dominio:**
   - Si el corpus no contiene información sobre lo que pide el usuario (o solo menciones marginales), indícalo claramente desde el principio.
   - No incluyas artículos de relleno que no respondan a la pregunta.
   - Propón **2 o 3 temas o artículos concretos cercanos** que sí existan en *Ocnos* y cierra con una **pregunta de seguimiento concreta** (`¿...?`) para ayudar al usuario a continuar dentro del corpus.
5. **Eficiencia:** con 2–4 llamadas bien dirigidas suele bastar para sintetizar con rigor.
