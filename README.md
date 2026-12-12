# Ocnos Corpus Skill (`ocnos-skill`)

Skill instalable para agentes LLM (**Codex, Claude Code, Cursor, Antigravity, Gemini CLI**, etc.) que permite consultar de forma rigurosa el corpus completo de la revista académica **Ocnos (Revista de Estudios sobre Lectura)**: **347 artículos (2005–2026)**, 639 autores, 4 121 secciones, 13 197 referencias bibliográficas y 16 286 citas en contexto.

* **Cero dependencias externas:** usa únicamente la librería estándar de Python 3 (`sqlite3` + `FTS5`).
* **Sin GPU ni servidores:** funciona 100 % en local y sin conexión tras la primera consulta.
* **Descarga automática ligera:** en el primer uso descarga `ocnos.db.gz` (~18 MB) desde GitHub Releases y la guarda en `~/.cache/ocnos-corpus/ocnos.db`.
* **Actualizaciones automáticas:** comprueba en segundo plano cada **30 días** si se ha publicado una nueva Release con números recientes de la revista.

## Instalación rápida

```bash
npx skills add sebastianmiras/ocnos-skill
```

Una vez instalada, puedes invocarla mencionando *Ocnos* en tu consulta o escribiendo `$ocnos-corpus` (en agentes como Codex).

## Qué puedes preguntar

* **Temáticas (priorizando los últimos 3 años de publicación):** *"¿Qué tendencias identifica Ocnos sobre la lectura por placer en adolescentes y la cultura digital?"*
* **Secciones concretas:** *"Busca el artículo de Felipe Munita de 2013 y resume su Metodología."*
* **Citas y bibliografía:** *"¿Qué artículos de Ocnos citan a Johan Galtung y con qué propósito?"*
* **Autores y estadísticas:** *"¿Cuáles son los artículos de Ocnos más citados por otros artículos de la propia revista?"*

## Actualización del corpus

* **Automática (cada 30 días):** la skill verifica automáticamente mediante una petición ligera a GitHub Releases si existe una versión nueva del corpus y actualiza la caché local sin intervención del usuario (si no hay conexión a internet, continúa trabajando offline con la versión en caché). Puedes cambiar la frecuencia con la variable de entorno `OCNOS_CHECK_INTERVAL_DAYS` (o desactivarla con `0`).
* **Manual (al instante):** si acaba de salir un nuevo número y quieres descargarlo sin esperar al ciclo de 30 días, ejecuta:

```bash
python3 ~/.agents/skills/ocnos-corpus/scripts/ocnos_query.py actualizar
```
