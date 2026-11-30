"""Immutable document versions with FTS5 retrieval and passage-level provenance."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
import base64
import hashlib
from io import BytesIO
from pathlib import Path
import re
import unicodedata

from pypdf import PdfReader

from .knowledge_web import F1, fia_documents, wikipedia_documents
from .rules import InputError, string
from .sources import now, iso

MAX_BYTES = 5 * 1024 * 1024
HAN = re.compile(r"[\u3400-\u9fff]")
FIELDS = """p.id, p.doc_id, p.page, p.paragraph, p.section, p.text, d.name, d.kind, d.task_id, o.url AS source_url, o.publisher"""


def tokens(text, *, indexing=False):
    text = unicodedata.normalize("NFKC", text).casefold()
    for run in re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+|[^\W\d_a-z\u3400-\u9fff]+", text):
        if HAN.match(run):
            if indexing or len(run) == 1:
                yield from run
            yield from (run[i:i+2] for i in range(len(run)-1))
        else:
            yield run


def blocks(text, markdown):
    section = ""
    paragraph = 0
    # A heading starts a new block even if it directly follows a paragraph.
    parts = re.split(r"\n[ \t]*\n+|\n(?=#{1,6}[ \t])", text.replace("\r\n", "\n").replace("\r", "\n"))
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if markdown and (heading := re.match(r"^#{1,6}\s+([^\n]+)", part)):
            section = heading[1].strip()[:180]
        paragraph += 1
        for start in range(0, len(part), 1000):
            yield paragraph, section, part[start:start+1000]


def extract(raw, kind):
    if kind == "md":
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise InputError("Markdown 文件须为 UTF-8 编码。") from exc
        if "\0" in text:
            raise InputError("Markdown 文件须为 UTF-8 编码。")
        pages = [(None, text)]
    else:
        try:
            reader = PdfReader(BytesIO(raw))
            if reader.is_encrypted or len(reader.pages) > 300:
                raise InputError("请上传未加密且不超过 300 页的文本型 PDF。")
            pages = ((i, page.extract_text() or "") for i, page in enumerate(reader.pages, 1))
        except InputError:
            raise
        except Exception as exc:
            raise InputError("PDF 解析失败。") from exc
    chunks = []
    length = 0
    try:
        for page, text in pages:
            length += len(text)
            if length > 1_000_000:
                raise InputError("提取的文档文本超过上限。")
            chunks.extend((page, n, section, body) for n, section, body in blocks(text, kind == "md"))
            if len(chunks) > 10000:
                raise InputError("提取的文档文本超过上限。")
    except InputError:
        raise
    except Exception as exc:
        raise InputError("PDF 解析失败。") from exc
    if not chunks:
        raise InputError("没有可索引文本。扫描 PDF 请先进行 OCR。")
    return chunks


class Knowledge:
    def __init__(self, db):
        self.db = db

    def documents(self, scope=None):
        with self.db.connect() as conn:
            return [dict(row) for row in conn.execute("""
                SELECT d.id,d.name,d.kind,d.task_id,d.added,COUNT(p.id) AS passages,MIN(p.id) AS first_id, o.url AS source_url, o.publisher
                FROM knowledge_documents d JOIN knowledge_passages p ON p.doc_id=d.id
                LEFT JOIN knowledge_origins o ON o.doc_id=d.id
                WHERE d.task_id IS NULL OR d.task_id=? GROUP BY d.id ORDER BY d.added DESC,d.rowid DESC
            """, (scope,))]

    def upload(self, name, encoded, scope=None):
        name = Path(string(name, "文件名", 240, True)).name
        extension = Path(name).suffix.lower()
        if extension not in {".md", ".markdown", ".pdf"}:
            raise InputError("请选择 Markdown 或文本型 PDF。")
        if scope:
            self.db.task(scope)
        if not isinstance(encoded, str) or len(encoded) > 4*((MAX_BYTES+2)//3):
            raise InputError("文件须在 5 MB 以内。")
        try:
            raw = base64.b64decode(encoded, validate=True)
        except ValueError as exc:
            raise InputError("文件编码无效。") from exc
        if not 0 < len(raw) <= MAX_BYTES:
            raise InputError("文件须在 5 MB 以内。")
        return self.index(name, raw, scope)

    def index(self, name, raw, scope, origin=None):
        extension = Path(name).suffix.lower()
        kind = "pdf" if extension == ".pdf" else "md"
        doc_id = hashlib.sha256(f"{scope or ''}\0{kind}\0".encode()+raw).hexdigest()
        with self.db.connect() as conn:
            duplicate = conn.execute("SELECT 1 FROM knowledge_documents WHERE id=?", (doc_id,)).fetchone()
        chunks = [] if duplicate else extract(raw, kind)
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            inserted = conn.execute("INSERT OR IGNORE INTO knowledge_documents VALUES(?,?,?,?,?,?)",
                                    (doc_id, scope, name, kind, iso(now()), raw)).rowcount
            if origin:
                conn.execute("INSERT OR IGNORE INTO knowledge_origins VALUES(?,?,?)", (doc_id, origin.url, origin.publisher))
            if inserted:
                if duplicate:  # Removed between the lookup and this transaction.
                    chunks = extract(raw, kind)
                title = " ".join(tokens(Path(name).stem, indexing=True))
                for page, n, section, text in chunks:
                    row = conn.execute("INSERT INTO knowledge_passages(doc_id,page,paragraph,section,text) VALUES(?,?,?,?,?)",
                                       (doc_id, page, n, section, text))
                    conn.execute("INSERT INTO knowledge_fts(rowid,name,section,body) VALUES(?,?,?,?)",
                                 (row.lastrowid, title, " ".join(tokens(section, indexing=True)),
                                  " ".join(tokens(text, indexing=True))))
            count, first = conn.execute("SELECT COUNT(*), MIN(id) FROM knowledge_passages WHERE doc_id=?", (doc_id,)).fetchone()
        return {"id": doc_id, "passages": count, "first_id": first, "existing": not inserted}

    def discover(self, query, scope=None):
        query = string(query, "检索词", 240, True)
        if scope:
            self.db.task(scope)
        providers = [("FIA", fia_documents)] if F1.search(query) else []
        providers.append(("Wikipedia", wikipedia_documents))
        docs, sources = [], []
        with ThreadPoolExecutor(max_workers=len(providers)) as pool:
            jobs = [(label, pool.submit(provider, query)) for label, provider in providers]
            for label, job in jobs:
                try:
                    results = job.result()
                    for item in results:
                        saved = self.index(item.name, item.content, scope, origin=item)
                        docs.append({**saved, "name":item.name, "publisher":item.publisher, "source_url":item.url})
                    sources.append({"source":label, "status":"ok", "count":len(results)})
                except (OSError, ValueError, HTTPException):
                    sources.append({"source":label, "status":"failed"})
        return {"documents":docs, "sources":sources}

    def search(self, query, scope=None, limit=12):
        query = string(query, "检索词", 240, True)
        bilingual = {"安全车": "safety car", "进站": "pit lane", "排位赛": "qualifying", "黄旗": "yellow flag"}
        expansion = " ".join(en for zh, en in bilingual.items() if zh in query)
        terms = list(dict.fromkeys(tokens(query + " " + expansion)))[:80]
        if not terms:
            return []
        expression = " OR ".join(f'"{word}"' for word in terms)
        with self.db.connect() as conn:
            return [dict(row) for row in conn.execute(f"""
                SELECT {FIELDS} FROM knowledge_fts JOIN knowledge_passages p ON p.id=knowledge_fts.rowid
                JOIN knowledge_documents d ON d.id=p.doc_id
                LEFT JOIN knowledge_origins o ON o.doc_id=d.id
                WHERE knowledge_fts MATCH ? AND (d.task_id IS NULL OR d.task_id=?)
                ORDER BY bm25(knowledge_fts,1,2,4),p.id LIMIT ?
            """, (expression, scope, limit))]

    def passage(self, key):
        with self.db.connect() as conn:
            row = conn.execute(f"SELECT {FIELDS} FROM knowledge_passages p JOIN knowledge_documents d ON d.id=p.doc_id "
                               "LEFT JOIN knowledge_origins o ON o.doc_id=d.id WHERE p.id=?", (key,)).fetchone()
            if row:
                neighbors = conn.execute("""
                    SELECT MAX(CASE WHEN id<? THEN id END), MIN(CASE WHEN id>? THEN id END)
                    FROM knowledge_passages WHERE doc_id=?
                """, (row["id"], row["id"], row["doc_id"])).fetchone()
                return {**dict(row), "prev": neighbors[0], "next": neighbors[1]}
        return None

    def pdf(self, doc_id):
        with self.db.connect() as conn:
            row = conn.execute("SELECT original FROM knowledge_documents WHERE id=? AND kind='pdf'", (doc_id,)).fetchone()
            return row[0] if row else None
