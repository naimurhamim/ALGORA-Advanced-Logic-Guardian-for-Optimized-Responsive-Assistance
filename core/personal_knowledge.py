# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 — Offline Personal Knowledge & Local Document RAG Store
CPU-only SQLite FTS5 + NumPy Char-3gram/Word Cosine Hybrid Retrieval (0 MB VRAM, 0 API tokens).
Supports .pdf (pypdf), .docx (stdlib zipfile/xml), and plain text/code/markdown files.
"""

from collections import Counter
from datetime import datetime
import json
import os
import re
import sqlite3
from threading import Lock
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
from rapidfuzz import fuzz

from config import DATA_DIR

KNOWLEDGE_DB = os.path.join(DATA_DIR, "algora_knowledge.db")

_db_lock = Lock()

_SUPPORTED_TEXT_EXTS = {
    ".txt", ".md", ".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".c", ".cpp",
    ".h", ".hpp", ".cs", ".go", ".rs", ".html", ".css", ".json", ".csv",
    ".yml", ".yaml", ".xml", ".log", ".ini", ".toml", ".sql", ".sh", ".bat",
}
_SKIP_DIRS = {"venv", "venv2", ".venv", "node_modules", ".git", "__pycache__", "_reference", "dist", "build"}

_SENSITIVE_RE = re.compile(
    r"(?:"
    r"\b(?:password|passwd|passcode|pin\s*number|atm\s*pin|cvv|otp|secret_key|api_key)\b"
    r"|পাসওয়ার্ড|পিন\s*নম্বর|ওটিপি"
    r"|\b(?:sk-[a-zA-Z0-9_-]{12,}|gsk_[a-zA-Z0-9_-]{12,}|AIza[0-9A-Za-z_-]{20,}|AQ\.[A-Za-z0-9\-_.]{16,}|ghp_[0-9A-Za-z]{20,}|xox[baprs]-[0-9A-Za-z-]{12,})"
    r"|\bBearer\s+[A-Za-z0-9._-]{16,}"
    r"|\b(?:\d[ -]*?){13,16}\b"
    r")",
    re.IGNORECASE,
)

_TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+|[\u0980-\u09FF]+")


def is_sensitive_text(text: str) -> bool:
    """Return True if text appears to contain secrets, passwords, OTPs, card numbers, or API keys."""
    if not text or not isinstance(text, str):
        return False
    return bool(_SENSITIVE_RE.search(text))


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _connect() -> sqlite3.Connection:
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(KNOWLEDGE_DB, timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = DELETE")
    _init_schema(conn)
    return conn


def _init_schema(conn: sqlite3.Connection):
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            key TEXT NOT NULL,
            content TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT 'manual',
            confidence REAL NOT NULL DEFAULT 1.0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(category, key)
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
            mem_id UNINDEXED,
            category,
            key_text,
            content
        );
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            filepath TEXT NOT NULL UNIQUE,
            doc_type TEXT NOT NULL,
            chunk_count INTEGER NOT NULL DEFAULT 0,
            char_count INTEGER NOT NULL DEFAULT 0,
            indexed_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS doc_chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            doc_id INTEGER NOT NULL,
            chunk_idx INTEGER NOT NULL,
            content TEXT NOT NULL,
            FOREIGN KEY(doc_id) REFERENCES documents(id) ON DELETE CASCADE
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS doc_chunks_fts USING fts5(
            chunk_id UNINDEXED,
            doc_id UNINDEXED,
            filename,
            content
        );
        CREATE TABLE IF NOT EXISTS episodes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_text TEXT NOT NULL,
            assistant_text TEXT NOT NULL,
            intent TEXT NOT NULL DEFAULT 'unknown',
            language TEXT NOT NULL DEFAULT 'auto',
            hour INTEGER NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )


def _tokenize(text: str) -> set[str]:
    return {tok.lower() for tok in _TOKEN_RE.findall(text or "") if len(tok) >= 2}


def _char_3grams(text: str) -> Counter:
    clean = re.sub(r"\s+", " ", (text or "").lower()).strip()
    if len(clean) < 3:
        return Counter({clean: 1}) if clean else Counter()
    return Counter(clean[i : i + 3] for i in range(len(clean) - 2))


def _char_cosine_np(q_text: str, t_text: str) -> float:
    c1 = _char_3grams(q_text)
    c2 = _char_3grams(t_text)
    if not c1 or not c2:
        return 0.0
    common = set(c1.keys()) & set(c2.keys())
    if not common:
        return 0.0
    vocab = list(set(c1.keys()) | set(c2.keys()))
    v1 = np.fromiter((c1.get(g, 0) for g in vocab), dtype=np.float32)
    v2 = np.fromiter((c2.get(g, 0) for g in vocab), dtype=np.float32)
    denom = float(np.linalg.norm(v1) * np.linalg.norm(v2))
    return float(np.dot(v1, v2) / denom) if denom > 0.0 else 0.0


def _hybrid_score(query: str, target: str) -> float:
    """Multilingual score combining token overlap, NumPy 3-gram cosine, and partial fuzzy ratio."""
    q_low = (query or "").strip().lower()
    t_low = (target or "").strip().lower()
    if not q_low or not t_low:
        return 0.0

    q_toks = _tokenize(q_low)
    t_toks = _tokenize(t_low)
    if q_toks and t_toks:
        word_score = len(q_toks & t_toks) / len(q_toks)
    else:
        word_score = 0.0

    cos_score = _char_cosine_np(q_low, t_low[:900])
    fz_score = fuzz.partial_ratio(q_low, t_low[:900]) / 100.0
    return round(0.45 * word_score + 0.35 * cos_score + 0.20 * fz_score, 4)


def _safe_fts_query(query: str) -> str:
    tokens = [tok for tok in _TOKEN_RE.findall(query or "") if len(tok) >= 2]
    if not tokens:
        return ""
    seen: list[str] = []
    for tok in tokens[:10]:
        safe_tok = tok.replace('"', "")
        if safe_tok and safe_tok not in seen:
            seen.append(safe_tok)
    return " OR ".join(f'"{t}"' for t in seen)


# ── Long-Term Structured Memory Operations ────────────────────────────────────
def upsert_memory(
    category: str,
    key: str,
    content: str,
    source: str = "manual",
    confidence: float = 1.0,
) -> int | None:
    """Insert or update a memory item safely (returns row ID, or None if rejected/empty)."""
    cat = (category or "notes").strip().lower()[:40] or "notes"
    k = (key or "").strip()[:80]
    val = (content or "").strip()
    if not k or not val or is_sensitive_text(val) or is_sensitive_text(k):
        return None
    if len(val) > 500:
        val = val[:497].rstrip() + "..."
    now = _now_str()

    with _db_lock:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT id FROM memories WHERE category = ? AND key = ?",
                (cat, k),
            ).fetchone()
            if row:
                mem_id = int(row["id"])
                conn.execute(
                    """
                    UPDATE memories
                    SET content = ?, source = ?, confidence = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (val, source, float(confidence), now, mem_id),
                )
                conn.execute("DELETE FROM memories_fts WHERE mem_id = ?", (mem_id,))
            else:
                cur = conn.execute(
                    """
                    INSERT INTO memories (category, key, content, source, confidence, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (cat, k, val, source, float(confidence), now, now),
                )
                mem_id = int(cur.lastrowid)

            conn.execute(
                "INSERT INTO memories_fts (mem_id, category, key_text, content) VALUES (?, ?, ?, ?)",
                (mem_id, cat, k.replace("_", " "), val),
            )
            conn.commit()
            return mem_id
        finally:
            conn.close()


def sync_from_legacy_long_memory() -> int:
    """Import existing entries from data/long_term.json into SQLite if missing (non-destructive)."""
    from core.long_memory import load as load_legacy

    legacy = load_legacy()
    imported = 0
    with _db_lock:
        conn = _connect()
        try:
            existing = {
                (r["category"], r["key"])
                for r in conn.execute("SELECT category, key FROM memories").fetchall()
            }
        finally:
            conn.close()

    for cat, items in legacy.items():
        if not isinstance(items, dict):
            continue
        for k, entry in items.items():
            val = entry.get("value", "") if isinstance(entry, dict) else str(entry)
            if val and (cat, k) not in existing:
                if upsert_memory(cat, k, val, source="legacy_sync", confidence=0.95) is not None:
                    imported += 1
    return imported


def list_memories(category: str | None = None, limit: int = 80) -> list[dict]:
    with _db_lock:
        conn = _connect()
        try:
            if category:
                rows = conn.execute(
                    "SELECT * FROM memories WHERE category = ? ORDER BY updated_at DESC, id DESC LIMIT ?",
                    (category.strip().lower(), int(limit)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM memories ORDER BY category ASC, updated_at DESC, id DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def delete_memory(mem_id_or_key: int | str) -> bool:
    """Delete memory entry by numeric ID (#3 or 3) or exact key name."""
    raw = str(mem_id_or_key or "").strip().lstrip("#")
    if not raw:
        return False

    with _db_lock:
        conn = _connect()
        try:
            if raw.isdigit():
                mid = int(raw)
                cur = conn.execute("DELETE FROM memories WHERE id = ?", (mid,))
                conn.execute("DELETE FROM memories_fts WHERE mem_id = ?", (mid,))
                conn.commit()
                return cur.rowcount > 0

            rows = conn.execute(
                "SELECT id FROM memories WHERE LOWER(key) = LOWER(?)",
                (raw,),
            ).fetchall()
            if not rows:
                return False
            for r in rows:
                conn.execute("DELETE FROM memories_fts WHERE mem_id = ?", (int(r["id"]),))
                conn.execute("DELETE FROM memories WHERE id = ?", (int(r["id"]),))
            conn.commit()
            return True
        finally:
            conn.close()


def search_memories(query: str, limit: int = 5, min_score: float = 0.14) -> list[dict]:
    """Hybrid FTS5 + NumPy/fuzzy memory search returning top relevant facts."""
    q = (query or "").strip()
    if not q:
        return []
    fts_q = _safe_fts_query(q)

    with _db_lock:
        conn = _connect()
        try:
            candidates: dict[int, dict] = {}
            if fts_q:
                try:
                    rows = conn.execute(
                        """
                        SELECT m.* FROM memories_fts f
                        JOIN memories m ON m.id = f.mem_id
                        WHERE memories_fts MATCH ?
                        LIMIT 25
                        """,
                        (fts_q,),
                    ).fetchall()
                    for r in rows:
                        d = dict(r)
                        candidates[int(d["id"])] = d
                except Exception:
                    pass

            if len(candidates) < 10:
                rows = conn.execute(
                    "SELECT * FROM memories ORDER BY updated_at DESC, id DESC LIMIT 120"
                ).fetchall()
                for r in rows:
                    d = dict(r)
                    candidates.setdefault(int(d["id"]), d)
        finally:
            conn.close()

    scored: list[dict] = []
    for item in candidates.values():
        combined = f"{item['key'].replace('_', ' ')} {item['content']}"
        sc = _hybrid_score(q, combined)
        if sc >= min_score:
            entry = dict(item)
            entry["score"] = sc
            scored.append(entry)

    scored.sort(key=lambda x: (x["score"], x["confidence"]), reverse=True)
    return scored[:limit]


# ── Episodic Conversation Storage ──────────────────────────────────────────────
def record_episode(user_text: str, assistant_text: str, intent: str = "unknown", language: str = "auto"):
    u = (user_text or "").strip()
    a = (assistant_text or "").strip()
    if not u or not a or is_sensitive_text(u):
        return
    hour = datetime.now().hour
    now = _now_str()

    with _db_lock:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO episodes (user_text, assistant_text, intent, language, hour, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (u[:800], a[:1200], (intent or "unknown")[:60], (language or "auto")[:16], hour, now),
            )
            conn.execute(
                """
                DELETE FROM episodes
                WHERE id NOT IN (SELECT id FROM episodes ORDER BY id DESC LIMIT 2000)
                """
            )
            conn.commit()
        finally:
            conn.close()


# ── Local Document RAG (PDF / DOCX / Text / Code) ──────────────────────────────
def extract_text_from_file(filepath: str) -> tuple[str, str]:
    """Extract clean Unicode text and normalized doc_type from PDF, DOCX, or text/code files."""
    if not filepath or not os.path.isfile(filepath):
        raise FileNotFoundError(f"File not found: {filepath}")

    ext = os.path.splitext(filepath)[1].lower()
    if ext == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(filepath)
        pages = []
        for page in reader.pages:
            txt = page.extract_text() or ""
            if txt.strip():
                pages.append(txt.strip())
        return "\n\n".join(pages), "pdf"

    if ext == ".docx":
        paras: list[str] = []
        with zipfile.ZipFile(filepath, "r") as zf:
            xml_bytes = zf.read("word/document.xml")
        root = ET.fromstring(xml_bytes)
        for p_node in root.iter():
            if p_node.tag.endswith("}p") or p_node.tag == "p":
                texts = [
                    t.text for t in p_node.iter()
                    if (t.tag.endswith("}t") or t.tag == "t") and t.text
                ]
                line = "".join(texts).strip()
                if line:
                    paras.append(line)
        return "\n".join(paras), "docx"

    if ext in _SUPPORTED_TEXT_EXTS or ext == "":
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            return f.read(), (ext.lstrip(".") or "txt")

    raise ValueError(f"Unsupported file format: {ext}")


def chunk_text(text: str, chunk_size: int = 700, overlap: int = 120) -> list[str]:
    """Split text into overlapping sentence/paragraph-aware chunks for local RAG."""
    clean = re.sub(r"\r\n?", "\n", (text or "")).strip()
    if not clean:
        return []
    if len(clean) <= chunk_size:
        return [clean]

    chunks: list[str] = []
    n = len(clean)
    start = 0
    while start < n:
        end = min(n, start + chunk_size)
        if end < n:
            # Prefer clean break near paragraph, newline, or sentence end
            window = clean[start + chunk_size // 2 : end]
            brk = max(window.rfind("\n\n"), window.rfind("\n"), window.rfind(". "), window.rfind("। "))
            if brk != -1:
                end = start + (chunk_size // 2) + brk + 1

        piece = clean[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= n:
            break
        nxt_start = max(start + 1, end - overlap)
        start = nxt_start
    return chunks


def ingest_file(filepath: str) -> dict:
    """Index or re-index a single document (.pdf, .docx, .txt, .md, code) cleanly into SQLite."""
    abs_path = os.path.abspath(filepath or "")
    fname = os.path.basename(abs_path)
    try:
        raw_text, doc_type = extract_text_from_file(abs_path)
    except Exception as e:
        return {"ok": False, "filename": fname, "error": str(e)}

    raw_text = raw_text.strip()
    if not raw_text:
        return {"ok": False, "filename": fname, "error": "No extractable text found in file."}

    chunks = chunk_text(raw_text)
    if not chunks:
        return {"ok": False, "filename": fname, "error": "Document produced 0 text chunks."}

    now = _now_str()
    with _db_lock:
        conn = _connect()
        try:
            old = conn.execute("SELECT id FROM documents WHERE filepath = ?", (abs_path,)).fetchone()
            if old:
                old_id = int(old["id"])
                conn.execute("DELETE FROM doc_chunks_fts WHERE doc_id = ?", (old_id,))
                conn.execute("DELETE FROM doc_chunks WHERE doc_id = ?", (old_id,))
                conn.execute("DELETE FROM documents WHERE id = ?", (old_id,))

            cur = conn.execute(
                """
                INSERT INTO documents (filename, filepath, doc_type, chunk_count, char_count, indexed_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (fname, abs_path, doc_type, len(chunks), len(raw_text), now),
            )
            doc_id = int(cur.lastrowid)

            for idx, body in enumerate(chunks):
                c_cur = conn.execute(
                    "INSERT INTO doc_chunks (doc_id, chunk_idx, content) VALUES (?, ?, ?)",
                    (doc_id, idx, body),
                )
                chunk_id = int(c_cur.lastrowid)
                conn.execute(
                    "INSERT INTO doc_chunks_fts (chunk_id, doc_id, filename, content) VALUES (?, ?, ?, ?)",
                    (chunk_id, doc_id, fname, body),
                )
            conn.commit()
            return {"ok": True, "doc_id": doc_id, "filename": fname, "chunks": len(chunks), "chars": len(raw_text)}
        finally:
            conn.close()


def ingest_folder(folder_path: str, max_files: int = 40) -> dict:
    """Recursively index supported documents/notes in a folder (skipping venv/git/node_modules)."""
    base = os.path.abspath(folder_path or "")
    if not os.path.isdir(base):
        return {"ok": False, "indexed": 0, "failed": 0, "error": "Folder not found."}

    allowed_exts = _SUPPORTED_TEXT_EXTS | {".pdf", ".docx"}
    indexed = 0
    failed = 0
    files_seen = 0

    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in _SKIP_DIRS]
        for fname in sorted(files):
            if fname.startswith("."):
                continue
            ext = os.path.splitext(fname)[1].lower()
            if ext not in allowed_exts:
                continue
            files_seen += 1
            if files_seen > max_files:
                break
            res = ingest_file(os.path.join(root, fname))
            if res.get("ok"):
                indexed += 1
            else:
                failed += 1
        if files_seen > max_files:
            break

    return {"ok": True, "indexed": indexed, "failed": failed}


def list_documents() -> list[dict]:
    with _db_lock:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM documents ORDER BY indexed_at DESC, id DESC"
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def delete_document(doc_id_or_name: int | str) -> bool:
    raw = str(doc_id_or_name or "").strip().lstrip("#")
    if not raw:
        return False

    with _db_lock:
        conn = _connect()
        try:
            if raw.isdigit():
                did = int(raw)
                conn.execute("DELETE FROM doc_chunks_fts WHERE doc_id = ?", (did,))
                conn.execute("DELETE FROM doc_chunks WHERE doc_id = ?", (did,))
                cur = conn.execute("DELETE FROM documents WHERE id = ?", (did,))
                conn.commit()
                return cur.rowcount > 0

            rows = conn.execute(
                "SELECT id FROM documents WHERE LOWER(filename) = LOWER(?)",
                (raw,),
            ).fetchall()
            if not rows:
                return False
            for r in rows:
                did = int(r["id"])
                conn.execute("DELETE FROM doc_chunks_fts WHERE doc_id = ?", (did,))
                conn.execute("DELETE FROM doc_chunks WHERE doc_id = ?", (did,))
                conn.execute("DELETE FROM documents WHERE id = ?", (did,))
            conn.commit()
            return True
        finally:
            conn.close()


def search_documents(query: str, limit: int = 3, min_score: float = 0.18) -> list[dict]:
    """Hybrid FTS5 + NumPy/fuzzy local RAG retrieval across indexed documents."""
    q = (query or "").strip()
    if not q:
        return []
    fts_q = _safe_fts_query(q)

    with _db_lock:
        conn = _connect()
        try:
            doc_cnt = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            if not doc_cnt:
                return []

            candidates: dict[int, dict] = {}
            if fts_q:
                try:
                    rows = conn.execute(
                        """
                        SELECT dc.id AS chunk_id, dc.doc_id, d.filename, dc.content
                        FROM doc_chunks_fts f
                        JOIN doc_chunks dc ON dc.id = f.chunk_id
                        JOIN documents d ON d.id = dc.doc_id
                        WHERE doc_chunks_fts MATCH ?
                        LIMIT 24
                        """,
                        (fts_q,),
                    ).fetchall()
                    for r in rows:
                        d = dict(r)
                        candidates[int(d["chunk_id"])] = d
                except Exception:
                    pass

            if len(candidates) < 8:
                rows = conn.execute(
                    """
                    SELECT dc.id AS chunk_id, dc.doc_id, d.filename, dc.content
                    FROM doc_chunks dc
                    JOIN documents d ON d.id = dc.doc_id
                    ORDER BY dc.id DESC
                    LIMIT 400
                    """
                ).fetchall()
                for r in rows:
                    d = dict(r)
                    candidates.setdefault(int(d["chunk_id"]), d)
        finally:
            conn.close()

    scored: list[dict] = []
    for item in candidates.values():
        sc = _hybrid_score(q, f"{item['filename']} {item['content']}")
        if sc >= min_score:
            entry = dict(item)
            entry["score"] = sc
            scored.append(entry)

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:limit]


def get_knowledge_stats() -> dict:
    with _db_lock:
        conn = _connect()
        try:
            cat_rows = conn.execute(
                "SELECT category, COUNT(*) AS cnt FROM memories GROUP BY category"
            ).fetchall()
            cats = {r["category"]: int(r["cnt"]) for r in cat_rows}
            docs = int(conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0])
            chunks = int(conn.execute("SELECT COUNT(*) FROM doc_chunks").fetchone()[0])
            episodes = int(conn.execute("SELECT COUNT(*) FROM episodes").fetchone()[0])
            return {
                "memories_total": sum(cats.values()),
                "memories_by_cat": cats,
                "documents": docs,
                "chunks": chunks,
                "episodes": episodes,
            }
        finally:
            conn.close()
