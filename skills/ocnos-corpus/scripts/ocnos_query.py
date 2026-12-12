#!/usr/bin/env python3
"""CLI autocontenido (solo Python 3 stdlib) para consultar el corpus de Ocnos en SQLite + FTS5.

Diseñado para ser invocado por agentes LLM (Claude Code, Codex, Cursor, Antigravity)
como parte de la skill `ocnos-corpus`, sin dependencias externas ni GPU.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import time
import unicodedata
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_DB_URL = (
    "https://github.com/sebastianmiras/ocnos-skill/releases/latest/download/ocnos.db.gz"
)
DEFAULT_RELEASES_LATEST_URL = (
    "https://github.com/sebastianmiras/ocnos-skill/releases/latest"
)
DEFAULT_CHECK_INTERVAL_DAYS = 30


def normalize_text(value: str) -> str:
    nfkd = unicodedata.normalize("NFKD", value)
    without = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return " ".join(without.lower().split())


def query_tokens(text: str) -> list[str]:
    return re.findall(r"[\w]+", text, flags=re.UNICODE)


def fts_expr(text: str, operator: str = "AND") -> str:
    tokens = query_tokens(text)
    if not tokens:
        return ""
    return f" {operator} ".join(f'"{t}"' for t in tokens)


def default_cache_db_path() -> Path:
    """Devuelve la ruta de caché local multiplataforma para `ocnos.db`."""
    if os.name == "nt":
        base = Path(os.getenv("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.getenv("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    return base / "ocnos-corpus" / "ocnos.db"


def _meta_path(db_path: Path) -> Path:
    return db_path.with_name("meta.json")


def _read_meta(db_path: Path) -> dict[str, Any]:
    mp = _meta_path(db_path)
    if not mp.is_file():
        return {}
    try:
        return json.loads(mp.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _write_meta(db_path: Path, data: dict[str, Any]) -> None:
    mp = _meta_path(db_path)
    try:
        mp.parent.mkdir(parents=True, exist_ok=True)
        mp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def _fetch_latest_release_tag(
    latest_url: str = DEFAULT_RELEASES_LATEST_URL,
    timeout: float = 2.5,
) -> str | None:
    """Comprueba la etiqueta de la última Release vía HEAD (sin usar la API con límites)."""
    req = urllib.request.Request(
        latest_url,
        method="HEAD",
        headers={"User-Agent": "ocnos-corpus-skill/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            final_url = resp.geturl()
        marker = "/releases/tag/"
        if marker in final_url:
            return final_url.split(marker, 1)[1].split("?", 1)[0].strip("/")
    except Exception:  # noqa: BLE001
        return None
    return None


def download_and_extract_db(
    url: str,
    dest_path: Path,
    expected_sha256: str | None = None,
    release_tag: str | None = None,
) -> dict[str, Any]:
    """Descarga `ocnos.db.gz`, verifica SHA-256 opcional y descomprime de forma atómica."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    gz_tmp = dest_path.with_suffix(".db.gz.tmp")
    db_tmp = dest_path.with_suffix(".db.tmp")

    req = urllib.request.Request(url, headers={"User-Agent": "ocnos-corpus-skill/1.0"})
    hasher = hashlib.sha256()
    bytes_downloaded = 0

    try:
        with urllib.request.urlopen(req, timeout=60) as resp, gz_tmp.open("wb") as out_gz:
            while True:
                chunk = resp.read(1024 * 64)
                if not chunk:
                    break
                out_gz.write(chunk)
                hasher.update(chunk)
                bytes_downloaded += len(chunk)

        actual_sha256 = hasher.hexdigest()
        if expected_sha256 and actual_sha256.lower() != expected_sha256.strip().lower():
            raise ValueError(
                f"SHA-256 no coincide: esperado {expected_sha256}, obtenido {actual_sha256}"
            )

        with gzip.open(gz_tmp, "rb") as src_gz, db_tmp.open("wb") as out_db:
            shutil.copyfileobj(src_gz, out_db, length=1024 * 256)

        db_tmp.replace(dest_path)

        tag = release_tag or (_fetch_latest_release_tag() if url == DEFAULT_DB_URL else None)
        _write_meta(
            dest_path,
            {
                "tag": tag,
                "last_checked": time.time(),
                "sha256_gz": actual_sha256,
                "url": url,
            },
        )
        return {
            "status": "ok",
            "url": url,
            "path": str(dest_path),
            "tag": tag,
            "downloaded_bytes": bytes_downloaded,
            "sha256_gz": actual_sha256,
        }
    finally:
        if gz_tmp.exists():
            gz_tmp.unlink()
        if db_tmp.exists():
            db_tmp.unlink()


def maybe_refresh_cached_db(cache_path: Path) -> None:
    """Comprueba cada 30 días (configurable) si hay una nueva Release y actualiza la caché."""
    try:
        interval_days = float(
            os.getenv("OCNOS_CHECK_INTERVAL_DAYS", str(DEFAULT_CHECK_INTERVAL_DAYS))
        )
    except ValueError:
        interval_days = float(DEFAULT_CHECK_INTERVAL_DAYS)

    if interval_days <= 0:
        return

    meta = _read_meta(cache_path)
    last_checked = float(meta.get("last_checked") or 0)
    now = time.time()
    if last_checked and (now - last_checked) < interval_days * 86400:
        return

    remote_tag = _fetch_latest_release_tag()
    if not remote_tag:
        return

    saved_tag = meta.get("tag")
    if saved_tag and remote_tag == saved_tag:
        meta["last_checked"] = now
        _write_meta(cache_path, meta)
        return

    # Si hay nueva Release (o la caché previa no tenía etiqueta), descargar nueva versión
    if saved_tag is None:
        # Primera vez que se crea meta.json sobre una caché ya existente: registrar tag actual
        meta["tag"] = remote_tag
        meta["last_checked"] = now
        _write_meta(cache_path, meta)
        return

    url = os.getenv("OCNOS_DB_URL", DEFAULT_DB_URL)
    print(
        f"Nueva versión del corpus Ocnos detectada ({saved_tag} -> {remote_tag}). Actualizando...",
        file=sys.stderr,
        flush=True,
    )
    try:
        download_and_extract_db(url=url, dest_path=cache_path, release_tag=remote_tag)
    except Exception:  # noqa: BLE001
        # Si falla la descarga, mantener la caché actual sin interrumpir la consulta
        pass


def resolve_db_path(explicit: Path | None, auto_download: bool = True) -> Path:
    """Localiza `ocnos.db` en rutas locales/caché o la descarga automáticamente en el primer uso."""
    candidates: list[Path] = []
    if explicit is not None:
        candidates.append(explicit)
    env_path = os.getenv("OCNOS_SQLITE_PATH")
    if env_path:
        candidates.append(Path(env_path))

    script_dir = Path(__file__).resolve().parent
    skill_dir = script_dir.parent
    repo_root = skill_dir.parent.parent
    cache_path = default_cache_db_path()

    candidates.extend(
        [
            skill_dir / "data" / "ocnos.db",
            repo_root / "data" / "ocnos.db",
            Path.cwd() / "data" / "ocnos.db",
            cache_path,
        ]
    )

    for path in candidates:
        if path.is_file():
            if path == cache_path and auto_download:
                maybe_refresh_cached_db(cache_path)
            return path

    if auto_download and explicit is None:
        url = os.getenv("OCNOS_DB_URL", DEFAULT_DB_URL)
        expected_sha = os.getenv("OCNOS_DB_SHA256")
        print(
            f"Descargando base de datos del corpus Ocnos desde {url}...",
            file=sys.stderr,
            flush=True,
        )
        download_and_extract_db(url=url, dest_path=cache_path, expected_sha256=expected_sha)
        return cache_path

    searched = ", ".join(str(p) for p in candidates)
    raise FileNotFoundError(
        f"No se encontró `ocnos.db`. Rutas comprobadas: {searched}. "
        "Indica la ruta con `--db`, `OCNOS_SQLITE_PATH` o ejecuta el subcomando `actualizar`."
    )


class OcnosSQLite:
    def __init__(self, db_path: Path) -> None:
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._max_year: int | None = None

    def close(self) -> None:
        self.conn.close()

    def recent_window(self, years: int = 3) -> tuple[int, int]:
        if self._max_year is None:
            row = self.conn.execute("SELECT MAX(year) AS max_year FROM articles").fetchone()
            self._max_year = int(row["max_year"]) if row and row["max_year"] is not None else 2026
        return (self._max_year - years + 1, self._max_year)

    def _authors(self, article_id: str) -> list[str]:
        rows = self.conn.execute(
            """
            SELECT a.name
            FROM authors a
            JOIN article_authors aa ON aa.author_id = a.id
            WHERE aa.article_id = ?
            ORDER BY aa.position ASC
            """,
            (article_id,),
        ).fetchall()
        return [r["name"] for r in rows]

    def _resolve_id(self, identifier: str) -> str | None:
        raw = identifier.strip()
        if not raw:
            return None
        row = self.conn.execute(
            "SELECT article_id FROM articles WHERE article_id = ?", (raw,)
        ).fetchone()
        if row:
            return str(row["article_id"])
        row = self.conn.execute(
            "SELECT article_id FROM articles WHERE doi = ? OR doi LIKE ? LIMIT 1",
            (raw, f"%/{raw}"),
        ).fetchone()
        return str(row["article_id"]) if row else None

    def search_articles(
        self,
        author: str | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
        volume: str | None = None,
        issue: str | None = None,
        language: str | None = None,
        text: str | None = None,
        limit: int = 15,
    ) -> list[dict[str, Any]]:
        clauses = ["1=1"]
        params: list[Any] = []

        if author:
            clauses.append(
                """
                EXISTS (
                    SELECT 1 FROM article_authors aa
                    JOIN authors au ON au.id = aa.author_id
                    WHERE aa.article_id = a.article_id AND au.name_norm LIKE ?
                )
                """
            )
            params.append(f"%{normalize_text(author)}%")
        if year_from is not None:
            clauses.append("a.year >= ?")
            params.append(year_from)
        if year_to is not None:
            clauses.append("a.year <= ?")
            params.append(year_to)
        if volume is not None:
            clauses.append("a.volume = ?")
            params.append(volume)
        if issue is not None:
            clauses.append("a.issue = ?")
            params.append(issue)
        if language:
            clauses.append("LOWER(a.language) = LOWER(?)")
            params.append(language.strip())
        if text:
            expr = fts_expr(text, "AND")
            if expr:
                clauses.append(
                    """
                    (
                        a.article_id IN (SELECT article_id FROM fts_abstracts WHERE fts_abstracts MATCH ?)
                        OR a.article_id IN (SELECT article_id FROM fts_sections WHERE fts_sections MATCH ?)
                    )
                    """
                )
                params.extend([expr, expr])

        sql = f"""
            SELECT a.article_id, a.title, a.year, a.volume, a.issue, a.language, a.doi
            FROM articles a
            WHERE {' AND '.join(clauses)}
            ORDER BY a.year DESC, a.article_id ASC
            LIMIT ?
        """
        params.append(max(1, min(limit, 50)))
        rows = self.conn.execute(sql, params).fetchall()
        return [
            {
                "article_id": r["article_id"],
                "title": r["title"],
                "authors": self._authors(r["article_id"]),
                "year": r["year"],
                "volume": r["volume"],
                "issue": r["issue"],
                "language": r["language"],
                "doi": r["doi"],
            }
            for r in rows
        ]

    def search_passages(
        self,
        query: str,
        mode: str = "all",
        year_from: int | None = None,
        year_to: int | None = None,
        language: str | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Búsqueda de pasajes por relevancia BM25 en FTS5 con boost suave a los últimos 3 años."""
        op = "OR" if mode == "any" else "AND"
        expr = fts_expr(query, op)
        if not expr:
            return {"total_returned": 0, "hits": []}

        recent_from, recent_to = self.recent_window(3)
        apply_boost = year_to is None or year_to >= recent_from
        fetch_limit = min(limit * 3, 50) if apply_boost else max(1, min(limit, 25))

        def _query_sections(match_expr: str) -> list[sqlite3.Row]:
            clauses = ["fts_sections MATCH ?"]
            params: list[Any] = [match_expr]
            if year_from is not None:
                clauses.append("a.year >= ?")
                params.append(year_from)
            if year_to is not None:
                clauses.append("a.year <= ?")
                params.append(year_to)
            if language:
                clauses.append("LOWER(a.language) = LOWER(?)")
                params.append(language.strip())

            sql = f"""
                SELECT
                    f.article_id,
                    f.section_id,
                    f.heading,
                    snippet(fts_sections, 4, '[', ']', ' … ', 32) AS excerpt,
                    bm25(fts_sections) AS rank_score,
                    a.title,
                    a.year,
                    a.volume,
                    a.issue,
                    a.language,
                    a.doi,
                    s.pages_json
                FROM fts_sections f
                JOIN articles a ON a.article_id = f.article_id
                LEFT JOIN sections s
                  ON s.article_id = f.article_id AND s.section_id = f.section_id
                WHERE {' AND '.join(clauses)}
                ORDER BY rank_score ASC
                LIMIT ?
            """
            params.append(fetch_limit)
            return self.conn.execute(sql, params).fetchall()

        rows = _query_sections(expr)
        note: str | None = None
        if not rows and op == "AND" and len(query_tokens(query)) > 1:
            or_expr = fts_expr(query, "OR")
            rows = _query_sections(or_expr)
            if rows:
                note = "Sin coincidencias exactas con todos los términos; resultados ordenados por BM25 con coincidencia parcial (OR)."

        hits = []
        for r in rows:
            year_val = r["year"]
            is_recent = bool(isinstance(year_val, int) and year_val >= recent_from)
            bm25_val = float(r["rank_score"])
            # En FTS5 bm25() es negativo (más negativo = más relevante)
            adjusted = bm25_val * 1.25 if (apply_boost and is_recent) else bm25_val
            hits.append(
                {
                    "article_id": r["article_id"],
                    "title": r["title"],
                    "authors": self._authors(r["article_id"]),
                    "year": year_val,
                    "volume": r["volume"],
                    "issue": r["issue"],
                    "language": r["language"],
                    "doi": r["doi"],
                    "reciente": is_recent,
                    "section_id": r["section_id"],
                    "section_heading": r["heading"],
                    "pages": json.loads(r["pages_json"] or "[]"),
                    "excerpt": r["excerpt"],
                    "_adj": adjusted,
                }
            )

        if apply_boost:
            hits.sort(key=lambda h: h["_adj"])
            hits = hits[: max(1, min(limit, 25))]
        for h in hits:
            h.pop("_adj", None)

        n_recent = sum(1 for h in hits if h["reciente"])
        out: dict[str, Any] = {
            "total_returned": len(hits),
            "ventana_reciente": f"{recent_from}-{recent_to}",
            "resultados_recientes": n_recent,
            "resultados_anteriores": len(hits) - n_recent,
            "hits": hits,
        }
        if note:
            out["note"] = note
        return out

    def get_outline(self, identifier: str) -> dict[str, Any]:
        article_id = self._resolve_id(identifier)
        if not article_id:
            return {"error": f"No se encontró el artículo '{identifier}'."}
        row = self.conn.execute(
            "SELECT article_id, title, year, volume, issue, language, doi FROM articles WHERE article_id = ?",
            (article_id,),
        ).fetchone()
        abstracts = [
            {
                "language": ab["language"],
                "text": ab["text"],
                "keywords": json.loads(ab["keywords_json"] or "[]"),
            }
            for ab in self.conn.execute(
                "SELECT language, text, keywords_json FROM abstracts WHERE article_id = ?",
                (article_id,),
            ).fetchall()
        ]
        sections = [
            {
                "section_id": s["section_id"],
                "level": s["level"],
                "heading": s["heading"],
                "pages": json.loads(s["pages_json"] or "[]"),
                "char_count": len(s["text"] or ""),
            }
            for s in self.conn.execute(
                "SELECT section_id, level, heading, pages_json, text FROM sections WHERE article_id = ? ORDER BY seq ASC",
                (article_id,),
            ).fetchall()
        ]
        ref_count = self.conn.execute(
            "SELECT COUNT(*) FROM references_bib WHERE article_id = ?", (article_id,)
        ).fetchone()[0]
        return {
            "article_id": row["article_id"],
            "title": row["title"],
            "authors": self._authors(article_id),
            "year": row["year"],
            "volume": row["volume"],
            "issue": row["issue"],
            "language": row["language"],
            "doi": row["doi"],
            "abstracts": abstracts,
            "sections": sections,
            "references_count": ref_count,
        }

    def get_section(self, identifier: str, section_query: str) -> dict[str, Any]:
        article_id = self._resolve_id(identifier)
        if not article_id:
            return {"error": f"No se encontró el artículo '{identifier}'."}
        rows = self.conn.execute(
            """
            SELECT section_id, parent_section_id, seq, level, heading, pages_json, text
            FROM sections WHERE article_id = ? ORDER BY seq ASC
            """,
            (article_id,),
        ).fetchall()
        q_norm = normalize_text(section_query)
        matched = None
        for r in rows:
            if r["section_id"].lower() == section_query.strip().lower():
                matched = r
                break
        if matched is None:
            for r in rows:
                if q_norm and q_norm in normalize_text(r["heading"] or ""):
                    matched = r
                    break
        if matched is None:
            return {"error": f"Sección '{section_query}' no encontrada en '{article_id}'."}

        collected_ids = {matched["section_id"]}
        blocks: list[dict[str, Any]] = []
        acc = 0
        max_total = 16000
        for r in rows:
            if r["section_id"] == matched["section_id"] or r["parent_section_id"] in collected_ids:
                collected_ids.add(r["section_id"])
                txt = r["text"] or ""
                if acc + len(txt) > max_total:
                    txt = txt[: max(0, max_total - acc)] + "\n...[texto truncado]"
                    acc = max_total
                else:
                    acc += len(txt)
                blocks.append(
                    {
                        "section_id": r["section_id"],
                        "level": r["level"],
                        "heading": r["heading"],
                        "pages": json.loads(r["pages_json"] or "[]"),
                        "text": txt,
                    }
                )

        art = self.conn.execute(
            "SELECT title, year, volume, issue, doi FROM articles WHERE article_id = ?",
            (article_id,),
        ).fetchone()
        return {
            "article_id": article_id,
            "title": art["title"],
            "authors": self._authors(article_id),
            "year": art["year"],
            "volume": art["volume"],
            "issue": art["issue"],
            "doi": art["doi"],
            "matched_section": matched["heading"] or matched["section_id"],
            "blocks": blocks,
        }

    def get_article_markdown(
        self,
        identifier: str,
        include_references: bool = False,
        max_chars: int = 35000,
    ) -> dict[str, Any]:
        """Reconstruye un artículo completo en Markdown limpio al vuelo desde SQLite."""
        article_id = self._resolve_id(identifier)
        if not article_id:
            return {"error": f"No se encontró el artículo '{identifier}'."}

        art = self.conn.execute(
            """
            SELECT article_id, title, year, volume, issue, language, journal, doi,
                   acknowledgements, funding
            FROM articles WHERE article_id = ?
            """,
            (article_id,),
        ).fetchone()
        authors = self._authors(article_id)

        lines: list[str] = [f"# {art['title']}", ""]
        if authors:
            lines.append(f"**Autores:** {', '.join(authors)}")
            lines.append("")

        pub_bits: list[str] = []
        if art["journal"]:
            pub_bits.append(str(art["journal"]))
        if art["year"] is not None:
            pub_bits.append(f"Año {art['year']}")
        if art["volume"]:
            pub_bits.append(f"Vol. {art['volume']}")
        if art["issue"]:
            pub_bits.append(f"Núm. {art['issue']}")
        if art["doi"]:
            pub_bits.append(f"DOI: {art['doi']}")
        if pub_bits:
            lines.append(f"**Publicación:** {' · '.join(pub_bits)}")
            lines.append("")

        abstracts = self.conn.execute(
            "SELECT language, text, keywords_json FROM abstracts WHERE article_id = ?",
            (article_id,),
        ).fetchall()
        for ab in abstracts:
            ab_text = (ab["text"] or "").strip()
            kws = json.loads(ab["keywords_json"] or "[]")
            if not ab_text and not kws:
                continue
            heading = f"## Resumen ({ab['language']})" if ab["language"] else "## Resumen"
            lines.extend([heading, ""])
            if ab_text:
                lines.extend([ab_text, ""])
            if kws:
                lines.extend([f"**Palabras clave:** {', '.join(kws)}", ""])

        sections = self.conn.execute(
            "SELECT level, heading, text FROM sections WHERE article_id = ? ORDER BY seq ASC",
            (article_id,),
        ).fetchall()
        for sec in sections:
            heading = (sec["heading"] or "").strip()
            text = (sec["text"] or "").strip()
            if heading:
                hashes = "#" * min(int(sec["level"] or 1) + 1, 6)
                lines.extend([f"{hashes} {heading}", ""])
            if text:
                lines.extend([text, ""])

        if art["acknowledgements"]:
            lines.extend(["## Agradecimientos", "", str(art["acknowledgements"]).strip(), ""])
        if art["funding"]:
            lines.extend(["## Financiación", "", str(art["funding"]).strip(), ""])

        if include_references:
            refs = self.conn.execute(
                "SELECT raw FROM references_bib WHERE article_id = ? ORDER BY seq ASC",
                (article_id,),
            ).fetchall()
            if refs:
                lines.extend(["## Referencias bibliográficas", ""])
                for idx, ref in enumerate(refs, start=1):
                    if ref["raw"]:
                        lines.append(f"{idx}. {ref['raw']}")
                lines.append("")

        markdown = "\n".join(lines).strip()
        truncated = False
        if max_chars > 0 and len(markdown) > max_chars:
            markdown = markdown[:max_chars] + "\n\n...[artículo truncado por longitud]"
            truncated = True

        return {
            "article_id": article_id,
            "title": art["title"],
            "authors": authors,
            "year": art["year"],
            "volume": art["volume"],
            "issue": art["issue"],
            "doi": art["doi"],
            "truncated": truncated,
            "markdown": markdown,
        }

    def search_citations(
        self,
        query: str | None = None,
        article_id: str | None = None,
        only_in_corpus: bool = False,
        limit: int = 20,
    ) -> dict[str, Any]:
        limit = max(1, min(limit, 50))
        resolved_art = self._resolve_id(article_id) if article_id else None

        def _run(match_expr: str | None) -> list[sqlite3.Row]:
            clauses = ["1=1"]
            params: list[Any] = []
            if resolved_art:
                clauses.append("r.article_id = ?")
                params.append(resolved_art)
            if only_in_corpus:
                clauses.append("r.corpus_article_id IS NOT NULL")
            if match_expr:
                clauses.append(
                    "(r.article_id, r.ref_id) IN (SELECT article_id, ref_id FROM fts_references WHERE fts_references MATCH ?)"
                )
                params.append(match_expr)
            sql = f"""
                SELECT r.article_id, a.title AS article_title, a.year AS article_year,
                       a.volume AS article_volume, a.issue AS article_issue, a.doi AS article_doi,
                       r.ref_id, r.raw, r.corpus_article_id
                FROM references_bib r
                JOIN articles a ON a.article_id = r.article_id
                WHERE {' AND '.join(clauses)}
                ORDER BY a.year DESC, r.article_id ASC, r.seq ASC
                LIMIT ?
            """
            params.append(limit)
            return self.conn.execute(sql, params).fetchall()

        note: str | None = None
        if query:
            rows = _run(fts_expr(query, "AND"))
            tokens = [t for t in query_tokens(query) if len(t) >= 3]
            if not rows and len(tokens) > 1:
                rows = _run(f'"{tokens[-1]}"')
                if rows:
                    note = f"Sin coincidencias exactas para '{query}'; búsqueda ampliada por '{tokens[-1]}'."
                else:
                    rows = _run(" OR ".join(f'"{t}"' for t in tokens))
                    if rows:
                        note = f"Sin coincidencias exactas para '{query}'; búsqueda ampliada con OR."
        else:
            rows = _run(None)

        items = []
        for r in rows:
            cits = self.conn.execute(
                """
                SELECT c.marker_quote, c.context_quote, c.idea, cl.function
                FROM citation_links cl
                JOIN citations c ON c.article_id = cl.article_id AND c.citation_id = cl.citation_id
                WHERE cl.article_id = ? AND cl.reference_id = ?
                LIMIT 5
                """,
                (r["article_id"], r["ref_id"]),
            ).fetchall()
            items.append(
                {
                    "article_id": r["article_id"],
                    "article_title": r["article_title"],
                    "article_authors": self._authors(r["article_id"]),
                    "article_year": r["article_year"],
                    "article_volume": r["article_volume"],
                    "article_issue": r["article_issue"],
                    "article_doi": r["article_doi"],
                    "reference_raw": r["raw"],
                    "corpus_article_id": r["corpus_article_id"],
                    "in_text_citations": [
                        {
                            "marker": c["marker_quote"],
                            "context": (c["context_quote"] or "")[:400],
                            "idea": c["idea"],
                            "function": c["function"],
                        }
                        for c in cits
                    ],
                }
            )
        out: dict[str, Any] = {"total_returned": len(items), "items": items}
        if note:
            out["note"] = note
        return out

    def stats(
        self,
        metric: str = "resumen",
        year_from: int | None = None,
        year_to: int | None = None,
        limit: int = 15,
    ) -> dict[str, Any]:
        clauses = ["1=1"]
        params: list[Any] = []
        if year_from is not None:
            clauses.append("a.year >= ?")
            params.append(year_from)
        if year_to is not None:
            clauses.append("a.year <= ?")
            params.append(year_to)
        where_sql = " AND ".join(clauses)
        limit = max(1, min(limit, 50))

        if metric == "por_anio":
            rows = self.conn.execute(
                f"SELECT a.year, COUNT(*) AS count FROM articles a WHERE {where_sql} GROUP BY a.year ORDER BY a.year ASC",
                params,
            ).fetchall()
            return {"metric": metric, "data": [dict(r) for r in rows]}
        if metric == "top_autores":
            rows = self.conn.execute(
                f"""
                SELECT au.name, COUNT(*) AS articles_count
                FROM authors au
                JOIN article_authors aa ON aa.author_id = au.id
                JOIN articles a ON a.article_id = aa.article_id
                WHERE {where_sql}
                GROUP BY au.id
                ORDER BY articles_count DESC, au.name ASC
                LIMIT ?
                """,
                [*params, limit],
            ).fetchall()
            return {"metric": metric, "data": [dict(r) for r in rows]}
        if metric == "idiomas":
            rows = self.conn.execute(
                f"SELECT a.language, COUNT(*) AS count FROM articles a WHERE {where_sql} GROUP BY a.language ORDER BY count DESC",
                params,
            ).fetchall()
            return {"metric": metric, "data": [dict(r) for r in rows]}
        if metric == "articulos_mas_citados_en_corpus":
            rows = self.conn.execute(
                f"""
                SELECT r.corpus_article_id AS article_id, a.title, a.year, a.volume, a.issue, a.doi,
                       COUNT(*) AS citations_in_ocnos
                FROM references_bib r
                JOIN articles a ON a.article_id = r.corpus_article_id
                WHERE r.corpus_article_id IS NOT NULL AND {where_sql}
                GROUP BY r.corpus_article_id
                ORDER BY citations_in_ocnos DESC
                LIMIT ?
                """,
                [*params, limit],
            ).fetchall()
            return {
                "metric": metric,
                "data": [
                    {
                        "article_id": r["article_id"],
                        "title": r["title"],
                        "authors": self._authors(r["article_id"]),
                        "year": r["year"],
                        "volume": r["volume"],
                        "issue": r["issue"],
                        "doi": r["doi"],
                        "citations_in_ocnos": r["citations_in_ocnos"],
                    }
                    for r in rows
                ],
            }

        row = self.conn.execute(
            f"SELECT COUNT(*) AS articles, MIN(a.year) AS min_year, MAX(a.year) AS max_year FROM articles a WHERE {where_sql}",
            params,
        ).fetchone()
        return {
            "metric": "resumen",
            "articles": row["articles"],
            "min_year": row["min_year"],
            "max_year": row["max_year"],
            "authors": self.conn.execute("SELECT COUNT(*) FROM authors").fetchone()[0],
            "sections": self.conn.execute("SELECT COUNT(*) FROM sections").fetchone()[0],
            "references": self.conn.execute("SELECT COUNT(*) FROM references_bib").fetchone()[0],
            "citations": self.conn.execute("SELECT COUNT(*) FROM citations").fetchone()[0],
        }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Consultas SQLite + FTS5 sobre el corpus de Ocnos.")
    parser.add_argument("--db", type=Path, default=None, help="Ruta a ocnos.db (opcional).")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_buscar = sub.add_parser("buscar", help="Busca artículos por filtros y palabras clave.")
    p_buscar.add_argument("--autor", type=str)
    p_buscar.add_argument("--anio-desde", type=int)
    p_buscar.add_argument("--anio-hasta", type=int)
    p_buscar.add_argument("--volumen", type=str)
    p_buscar.add_argument("--numero", type=str)
    p_buscar.add_argument("--idioma", type=str)
    p_buscar.add_argument("--texto", type=str)
    p_buscar.add_argument("--limite", type=int, default=15)

    p_texto = sub.add_parser("buscar-texto", help="Busca pasajes por relevancia BM25 en secciones.")
    p_texto.add_argument("--consulta", type=str, required=True)
    p_texto.add_argument("--modo", choices=["all", "any"], default="all")
    p_texto.add_argument("--anio-desde", type=int)
    p_texto.add_argument("--anio-hasta", type=int)
    p_texto.add_argument("--idioma", type=str)
    p_texto.add_argument("--limite", type=int, default=10)

    p_ind = sub.add_parser("indice", help="Devuelve metadatos, resúmenes e índice de secciones.")
    p_ind.add_argument("article_id", type=str)

    p_sec = sub.add_parser("seccion", help="Devuelve el texto completo de una sección.")
    p_sec.add_argument("article_id", type=str)
    p_sec.add_argument("seccion", type=str)

    p_art = sub.add_parser(
        "articulo",
        help="Reconstruye y devuelve el artículo completo en Markdown limpio desde SQLite.",
    )
    p_art.add_argument("article_id", type=str)
    p_art.add_argument(
        "--con-referencias",
        action="store_true",
        help="Incluye también la lista completa de referencias bibliográficas.",
    )
    p_art.add_argument(
        "--max-chars",
        type=int,
        default=35000,
        help="Límite de caracteres de salida (0 para sin límite).",
    )

    p_cit = sub.add_parser("citas", help="Busca referencias bibliográficas y citas en contexto.")
    p_cit.add_argument("--consulta", type=str)
    p_cit.add_argument("--article-id", type=str)
    p_cit.add_argument("--solo-en-corpus", action="store_true")
    p_cit.add_argument("--limite", type=int, default=20)

    p_est = sub.add_parser("estadisticas", help="Calcula estadísticas del corpus.")
    p_est.add_argument(
        "--metrica",
        choices=["resumen", "por_anio", "top_autores", "idiomas", "articulos_mas_citados_en_corpus"],
        default="resumen",
    )
    p_est.add_argument("--anio-desde", type=int)
    p_est.add_argument("--anio-hasta", type=int)
    p_est.add_argument("--limite", type=int, default=15)

    p_act = sub.add_parser(
        "actualizar",
        help="Descarga (o actualiza) `ocnos.db.gz` en la caché local desde GitHub Releases.",
    )
    p_act.add_argument(
        "--url",
        type=str,
        default=os.getenv("OCNOS_DB_URL", DEFAULT_DB_URL),
        help="URL de descarga de ocnos.db.gz.",
    )
    p_act.add_argument("--sha256", type=str, default=None, help="SHA-256 esperado del archivo .gz.")
    p_act.add_argument("--destino", type=Path, default=None, help="Ruta destino para ocnos.db.")

    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.cmd == "actualizar":
        dest = args.destino or args.db or default_cache_db_path()
        try:
            info = download_and_extract_db(
                url=args.url,
                dest_path=dest,
                expected_sha256=args.sha256,
            )
            print(json.dumps(info, ensure_ascii=False, indent=2))
            return 0
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
            return 1

    try:
        db_path = resolve_db_path(args.db, auto_download=True)
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    store = OcnosSQLite(db_path)
    try:
        if args.cmd == "buscar":
            result: Any = store.search_articles(
                author=args.autor,
                year_from=args.anio_desde,
                year_to=args.anio_hasta,
                volume=args.volumen,
                issue=args.numero,
                language=args.idioma,
                text=args.texto,
                limit=args.limite,
            )
        elif args.cmd == "buscar-texto":
            result = store.search_passages(
                query=args.consulta,
                mode=args.modo,
                year_from=args.anio_desde,
                year_to=args.anio_hasta,
                language=args.idioma,
                limit=args.limite,
            )
        elif args.cmd == "indice":
            result = store.get_outline(args.article_id)
        elif args.cmd == "seccion":
            result = store.get_section(args.article_id, args.seccion)
        elif args.cmd == "articulo":
            result = store.get_article_markdown(
                args.article_id,
                include_references=args.con_referencias,
                max_chars=args.max_chars,
            )
        elif args.cmd == "citas":
            result = store.search_citations(
                query=args.consulta,
                article_id=args.article_id,
                only_in_corpus=args.solo_en_corpus,
                limit=args.limite,
            )
        elif args.cmd == "estadisticas":
            result = store.stats(
                metric=args.metrica,
                year_from=args.anio_desde,
                year_to=args.anio_hasta,
                limit=args.limite,
            )
        else:
            result = {"error": f"Comando no soportado: {args.cmd}"}

        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
