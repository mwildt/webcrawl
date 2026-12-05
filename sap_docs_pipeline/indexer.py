import hashlib
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY,
    url TEXT NOT NULL,
    title TEXT,
    section TEXT,
    content_hash TEXT UNIQUE,
    text TEXT NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    text, content=chunks, content_rowid=id, tokenize='unicode61'
);
CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
    INSERT INTO chunks_fts(rowid, text) VALUES (new.id, new.text);
END;
CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, text) VALUES ('delete', old.id, old.text);
END;
CREATE TRIGGER IF NOT EXISTS chunks_au AFTER UPDATE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, text) VALUES ('delete', old.id, old.text);
    INSERT INTO chunks_fts(rowid, text) VALUES (new.id, new.text);
END;
"""


class Indexer:
    def __init__(self, db_path: Path):
        self.db = sqlite3.connect(str(db_path))
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def add_chunks(self, chunks: list[dict]) -> int:
        added = 0
        for c in chunks:
            digest = hashlib.sha256(c["text"].encode("utf-8")).hexdigest()
            cur = self.db.execute(
                "INSERT OR IGNORE INTO chunks (url, title, section, content_hash, text)"
                " VALUES (?, ?, ?, ?, ?)",
                (c["url"], c.get("title", ""), c.get("section", ""), digest, c["text"]),
            )
            added += cur.rowcount
        self.db.commit()
        return added

    def search(self, query: str, limit: int = 5) -> list[dict]:
        rows = self.db.execute(
            "SELECT c.url, c.title, c.section, c.text,"
            "       bm25(chunks_fts) AS score"
            " FROM chunks_fts f JOIN chunks c ON c.id = f.rowid"
            " WHERE chunks_fts MATCH ?"
            " ORDER BY score LIMIT ?",
            (query, limit),
        ).fetchall()
        return [
            {"url": r["url"], "title": r["title"], "section": r["section"],
             "score": r["score"], "text": r["text"]}
            for r in rows
        ]

    def count(self) -> int:
        return self.db.execute("SELECT COUNT(*) AS n FROM chunks").fetchone()["n"]

    def close(self):
        self.db.close()
