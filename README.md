# Ocnos Corpus Skill (`ocnos-skill`)

Skill instalable para agentes LLM (**Codex, Claude Code, Cursor, Antigravity**, etc.) que permite consultar de forma rigurosa el corpus completo de la revista académica **Ocnos (Revista de Estudios sobre Lectura)**: **347 artículos (2005–2026)**, 639 autores, 4 121 secciones, 13 197 referencias bibliográficas y 16 286 citas en contexto.

* **Cero dependencias externas:** usa únicamente la librería estándar de Python 3 (`sqlite3` + `FTS5`).
* **Sin GPU ni servidores:** funciona 100 % en local y sin conexión tras la primera consulta.
* **Descarga automática ligera:** en el primer uso descarga `ocnos.db.gz` (~18 MB) desde GitHub Releases y la guarda en `~/.cache/ocnos-corpus/ocnos.db`.

## Instalación rápida

```bash
npx skills add sebastianmiras/ocnos-skill
```

## Qué puedes preguntar

* **Temáticas (priorizando los últimos 3 años de publicación):** *"¿Qué tendencias identifica Ocnos sobre la lectura por placer en adolescentes y la cultura digital?"*
* **Secciones concretas:** *"Busca el artículo de Felipe Munita de 2013 y resume su Metodología."*
* **Citas y bibliografía:** *"¿Qué artículos de Ocnos citan a Johan Galtung y con qué propósito?"*
* **Autores y estadísticas:** *"¿Cuáles son los artículos de Ocnos más citados por otros artículos de la propia revista?"*

## Actualizar el corpus

Cuando se publique una nueva Release con números recientes de *Ocnos*, el usuario puede refrescar su caché local ejecutando:

```bash
python3 skills/ocnos-corpus/scripts/ocnos_query.py actualizar
```
