# Phase 3 synthetic database benchmark

Run: `.venv\Scripts\python.exe scripts\phase3_benchmark.py` on 2026-12-28.

The benchmark used temporary SQLite databases and synthetic `.invalid` addresses. It measured batched inserts, one indexed page query, and concurrent status updates with 10 and 20 Python workers. It made no scraping, SMTP, or AI calls. This does not measure the end-to-end lead pipeline or prove the stated daily API workload.

| Leads | Workers | Insert rows/s | Indexed 1,000-row query | Update rows/s | Peak Python memory | Missing/duplicate | Errors |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | 10 | 60,665.99 | 4.289 ms | 7,533.87 | 0.144 MiB | 0 | 0 |
| 1,000 | 20 | 46,102.71 | 6.522 ms | 4,377.38 | 0.076 MiB | 0 | 0 |
| 5,000 | 10 | 73,336.58 | 4.660 ms | 27,836.09 | 0.107 MiB | 0 | 0 |
| 5,000 | 20 | 65,722.45 | 3.892 ms | 14,347.49 | 0.107 MiB | 0 | 0 |
| 10,000 | 10 | 59,594.44 | 4.483 ms | 27,294.55 | 0.107 MiB | 0 | 0 |
| 10,000 | 20 | 77,511.09 | 3.810 ms | 20,332.53 | 0.107 MiB | 0 | 0 |

These are local synthetic SQLite measurements on this machine. Concurrent write throughput was lower with 20 workers in the 1,000- and 5,000-row cases, consistent with SQLite serializing writers. No performance claim is made for PostgreSQL or external APIs.
