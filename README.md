# Ocnos Corpus Skill (`ocnos-skill`)

Skill instalable para agentes de IA (**Codex, Claude Code, Cursor, Antigravity, Gemini CLI, GitHub Copilot, OpenCode**, etc.) que permite consultar de forma rigurosa el corpus completo de la revista académica **Ocnos (Revista de Estudios sobre Lectura)**.

* **Cobertura completa:** 347 artículos (2005–2026), 639 autores, 4 121 secciones, 13 197 referencias bibliográficas y 16 286 citas en contexto.
* **Cero dependencias externas:** funciona solo con la librería estándar de Python 3 (`sqlite3` + `FTS5`), sin GPU, sin servidores ni claves de API.
* **Ligera y offline:** en la primera consulta descarga automáticamente la base comprimida (`ocnos.db.gz`, ~18 MB) desde GitHub Releases y la guarda en caché local; a partir de ahí responde en milisegundos y sin conexión.
* **Actualizaciones automáticas:** comprueba cada 30 días si se ha publicado un nuevo número de la revista.

---

## Requisitos

| Requisito | Necesario para… | Notas por sistema operativo |
| :--- | :--- | :--- |
| **Python 3.9+** | Ejecutar las consultas sobre el corpus (obligatorio) | **Linux/macOS:** `python3` (suele venir instalado).<br>**Windows:** instalar desde [python.org](https://www.python.org/downloads/) o Microsoft Store (suele invocarse como `python` o `py`). |
| **Node.js (con `npx`)** | Solo para el instalador rápido en 1 comando (opcional) | Si no tienes Node.js, usa la **Vía 2 (Git)** o la **Vía 3 (ZIP)** sin instalar nada extra. |

> **Nota sobre compatibilidad:** esta skill requiere un agente con capacidad de ejecutar comandos locales (como **Codex Desktop / CLI, Claude Code, Cursor, Antigravity, Gemini CLI** o **OpenCode**). No funciona en chats web cerrados sin terminal.

---

## Instalación

Elige el método que mejor encaje con tu equipo:

### Vía 1 — Instalación rápida en 1 comando (recomendada si tienes Node.js)

Funciona igual en **Windows, macOS y Linux**:

```bash
npx skills add sebastianmiras/ocnos-skill
```

1. En **Installation scope**, selecciona **Global** para tenerla disponible en todos tus proyectos y chats.
2. En **Which agents do you want to install to?**, **Universal (`.agents/skills`)** ya incluye Codex, Cursor, Gemini CLI, GitHub Copilot, OpenCode y otros; basta pulsar **Enter** (o marcar además *Claude Code* / *Antigravity* si los usas).
3. Reinicia tu agente (p. ej. Codex Desktop) si ya estaba abierto.

---

### Vía 2 — Sin `npx` (usando Git)

**macOS / Linux:**
```bash
git clone https://github.com/sebastianmiras/ocnos-skill.git /tmp/ocnos-skill
mkdir -p ~/.agents/skills
cp -r /tmp/ocnos-skill/skills/ocnos-corpus ~/.agents/skills/
```
*(Si usas Claude Code, cópiala también en `~/.claude/skills/`).*

**Windows (PowerShell):**
```powershell
git clone https://github.com/sebastianmiras/ocnos-skill.git $env:TEMP\ocnos-skill
New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\.agents\skills" | Out-Null
Copy-Item -Recurse -Force "$env:TEMP\ocnos-skill\skills\ocnos-corpus" "$env:USERPROFILE\.agents\skills\"
```

---

### Vía 3 — Sin terminal (descarga directa en ZIP)

1. En esta página de GitHub, pulsa el botón verde **Code → Download ZIP** y descomprime el archivo.
2. Copia la carpeta `skills/ocnos-corpus` dentro de la carpeta de skills de tu usuario:
   * **Linux / macOS:** `~/.agents/skills/ocnos-corpus` *(o `~/.claude/skills/ocnos-corpus`)*
   * **Windows:** `C:\Users\<tu-usuario>\.agents\skills\ocnos-corpus`
3. Reinicia tu agente.

---

### Vía 4 — Uso dentro de un proyecto específico (`AGENTS.md`)

Si prefieres instalar la skill solo en una carpeta de investigación concreta, copia `skills/ocnos-corpus` dentro de tu proyecto y añade esta línea a tu archivo `AGENTS.md`:

```markdown
Para consultas sobre artículos, citas, autores o temáticas de la revista Ocnos, sigue las instrucciones de `skills/ocnos-corpus/SKILL.md`.
```

---

## Cómo usarla

Una vez instalada, puedes invocarla de dos maneras:

* **De forma explícita (p. ej. en Codex Desktop / CLI):** escribe `$ocnos-corpus` al principio de tu pregunta.
  > `$ocnos-corpus ¿Qué tendencias identifica Ocnos sobre la lectura por placer en adolescentes?`
* **De forma natural:** menciona *Ocnos* en tu consulta y el agente activará la skill automáticamente.

### Qué ocurre la primera vez
En tu primera consulta, el script descarga automáticamente `ocnos.db.gz` (~18 MB) desde la última Release de este repositorio y la guarda descomprimida en:
* **Linux / macOS:** `~/.cache/ocnos-corpus/ocnos.db`
* **Windows:** `%LOCALAPPDATA%\ocnos-corpus\ocnos.db`

Las consultas siguientes son instantáneas y funcionan **100 % sin conexión**.

### Ejemplos de preguntas

| Tipo de consulta | Ejemplo |
| :--- | :--- |
| **Temáticas abiertas** | *«¿Qué tendencias identifica Ocnos sobre la lectura por placer en adolescentes y la cultura digital?»* |
| **Secciones concretas (ej. Metodología)** | *«Busca el artículo de Felipe Munita de 2013 y extrae en detalle su apartado de Metodología.»* |
| **Artículo completo en Markdown** | *«Recupera el contenido completo del artículo sobre BookTok de 2024 para revisar su marco teórico y resultados.»* |
| **Citas y bibliografía** | *«¿Qué artículos de Ocnos citan a Johan Galtung y con qué propósito?»* |
| **Autores y estadísticas** | *«¿Cuáles son los 5 artículos de Ocnos más citados por otros artículos de la propia revista?»* |
| **Idiomas y filtros** | *«¿Qué artículos publicados en portugués existen en Ocnos y de qué tratan?»* |

---

## Comportamiento y rigor académico

* **Prioridad a los últimos 3 años de publicación:** salvo que preguntes por un año, autor o artículo concreto anterior, la skill prioriza y desarrolla primero los artículos de los últimos 3 años (actualmente **2024–2026**) y te ofrece ampliar con trabajos anteriores en una pregunta de seguimiento. Si solo existen artículos de años anteriores sobre un tema, los devuelve con total normalidad.
* **Citación limpia y verificable:** cita siempre autores, año, título, volumen/número, DOI y nombre de la sección, sin mostrar identificadores internos ni páginas del PDF.
* **Transparencia ante temas fuera del corpus:** si preguntas por algo que *Ocnos* no trata, lo indica explícitamente sin inventar referencias y propone temas cercanos que sí existen en la revista.

---

## Actualización del corpus

* **Automática (cada 30 días):** la skill comprueba silenciosamente cada 30 días si hay una nueva Release en GitHub (cuando salen nuevos números de *Ocnos*) y actualiza la caché local sin intervención del usuario. Si no tienes conexión en ese momento, sigue funcionando offline con la versión en caché. Puedes cambiar el intervalo con `OCNOS_CHECK_INTERVAL_DAYS` (o desactivarlo con `0`).
* **Manual (al instante):** si acaba de publicarse un nuevo número y quieres actualizar en el momento:

  * **Linux / macOS:**
    ```bash
    python3 ~/.agents/skills/ocnos-corpus/scripts/ocnos_query.py actualizar
    ```
  * **Windows (PowerShell):**
    ```powershell
    python "$env:USERPROFILE\.agents\skills\ocnos-corpus\scripts\ocnos_query.py" actualizar
    ```

---

## Resolución rápida de problemas

* **`npx` no reconocido:** instala [Node.js](https://nodejs.org/) o usa directamente la **Vía 2 (Git)** o la **Vía 3 (ZIP)** de arriba.
* **En Windows el agente dice que `python3` no existe:** asegúrate de tener Python 3 instalado y en el `PATH` (o indícale al agente que ejecute `python` / `py`).
* **La skill no aparece en Codex / Claude:** reinicia la aplicación tras copiar la carpeta o ejecutar `npx skills add`.
* **Comprobar que la descarga funciona manualmente:** ejecuta desde cualquier carpeta `python3 ~/.agents/skills/ocnos-corpus/scripts/ocnos_query.py estadisticas --metrica resumen` (en Windows usa `python`). Debería devolver el resumen JSON con los 347 artículos.
