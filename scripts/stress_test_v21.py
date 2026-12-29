"""SMART LAWYER v2.1.0 isolated stress-test benchmark.
Simulates 10,000 cases and 100,000 document rows inside a temporary SQLite DB
without touching any production or user data.
"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import time
from pathlib import Path


def run_benchmark(num_cases: int = 10_000, num_docs: int = 100_000) -> dict:
    with tempfile.TemporaryDirectory(prefix="sl_stress_") as tmp:
        db_path = Path(tmp) / "stress_test.db"
        con = sqlite3.connect(str(db_path))
        con.execute("PRAGMA journal_mode=WAL;")
        con.execute("PRAGMA synchronous=NORMAL;")
        con.execute("""
            CREATE TABLE cases (
                id INTEGER PRIMARY KEY,
                case_number TEXT NOT NULL,
                title TEXT NOT NULL,
                court_name TEXT NOT NULL,
                status TEXT NOT NULL
            )
        """)
        con.execute("""
            CREATE TABLE documents (
                id INTEGER PRIMARY KEY,
                case_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                doc_type TEXT NOT NULL
            )
        """)
        con.execute("CREATE INDEX idx_docs_case_id ON documents(case_id);")
        con.execute("CREATE INDEX idx_cases_number ON cases(case_number);")

        # Bulk insert cases
        t0 = time.perf_counter()
        case_rows = [
            (i, f"2026/{i:05d}", f"قضية مدنية رقم {i} مطالبة مالية", "المحكمة التجارية - عدن", "OPEN" if i % 4 else "CLOSED")
            for i in range(1, num_cases + 1)
        ]
        con.executemany("INSERT INTO cases VALUES (?, ?, ?, ?, ?)", case_rows)
        con.commit()
        t_cases = time.perf_counter() - t0

        # Bulk insert documents
        t1 = time.perf_counter()
        docs_per_case = max(1, num_docs // num_cases)
        batch = []
        did = 1
        for cid in range(1, num_cases + 1):
            for j in range(docs_per_case):
                batch.append((did, cid, f"مستند {j+1} للقضية 2026/{cid:05d} محضر جلسة", "PDF"))
                did += 1
                if len(batch) >= 10_000:
                    con.executemany("INSERT INTO documents VALUES (?, ?, ?, ?)", batch)
                    batch.clear()
        if batch:
            con.executemany("INSERT INTO documents VALUES (?, ?, ?, ?)", batch)
        con.commit()
        t_docs = time.perf_counter() - t1

        # Exact case lookup latency
        t2 = time.perf_counter()
        con.execute("SELECT * FROM cases WHERE case_number = '2026/08765'").fetchone()
        t_exact_ms = (time.perf_counter() - t2) * 1000.0

        # Join pagination latency
        t3 = time.perf_counter()
        rows = con.execute(
            "SELECT c.case_number, d.title FROM cases c JOIN documents d ON d.case_id = c.id WHERE c.status = 'OPEN' LIMIT 100 OFFSET 2000"
        ).fetchall()
        t_join_ms = (time.perf_counter() - t3) * 1000.0

        # LIKE search benchmark
        t4 = time.perf_counter()
        hits = con.execute("SELECT id FROM cases WHERE title LIKE '%999%' LIMIT 50").fetchall()
        t_like_ms = (time.perf_counter() - t4) * 1000.0

        con.close()
        size_mb = db_path.stat().st_size / (1024 * 1024)

    return {
        "cases_inserted": num_cases,
        "documents_inserted": did - 1,
        "db_size_mb": round(size_mb, 2),
        "insert_cases_sec": round(t_cases, 3),
        "insert_docs_sec": round(t_docs, 3),
        "exact_lookup_ms": round(t_exact_ms, 3),
        "join_pagination_ms": round(t_join_ms, 3),
        "like_search_ms": round(t_like_ms, 3),
        "join_rows": len(rows),
        "like_hits": len(hits),
        "passed": t_exact_ms < 50 and t_join_ms < 250,
    }


if __name__ == "__main__":
    print(json.dumps(run_benchmark(), ensure_ascii=False, indent=2))
