# QA Report: Prism Practice 1.2.3

## 1. Summary

| | |
|---|---|
| **Result** | **PASS**: `1204 passed, 108 subtests passed, 0 failed` |
| **Before the work** | 77 tests: `75 passed, 2 failed` (duplicate-UI similarity-threshold tests) |
| **Stability** | On the final code, two full runs produced identical results in both forward and reverse file order (1204 passed) |
| **Bugs** | **35** found: **32 fixed** (6 Major, 20 Minor, 6 Trivial), **3 closed as Won't fix** by owner decision. No open bugs. No Blocker/Critical issues found |
| **Coverage** | **84%** of production code (up from **26%**) |
| **Date** | 2026-12-20 |
| **Stack (identified from code; README and CI were not present in the archive)** | Python, standard library `http.server` + SQLite (WAL). Dependencies: `pdfplumber`, `pypdfium2`, `Pillow`, `requests`, `numpy`. Vanilla JS UI with no build step (ru/en/zh). External service: LM Studio via OpenAI-compatible API (fully mocked in tests). Launch: `PrismPractice.bat` (Windows) or `python app.py` |
| **Test environment** | Linux (glibc 2.39), Python 3.12.3, pytest 9.2.0, pytest-cov 7.1.0, Pillow 13.0.0, numpy 2.5.4, requests 2.34.2, pdfplumber 0.11.10, pypdfium2 5.15.2, reportlab 5.0.1, html5lib 1.1, Node 22.23.5, ruff 0.17.8 |
| **Test framework** | The project already had tests using `unittest`; they are run through pytest. New tests were written using pytest (fixtures, parametrization, `tmp_path`, `monkeypatch`) |

### How to reproduce

Working directory: project root (where `app.py` is located).

```bash
pip install -r requirements-dev.txt
python3 -m pytest                              # full suite in one command
python3 -m pytest --cov --cov-report=term      # same + production-code coverage (.coveragerc)
```

Actual output from the final run:

```text
$ cd /home/claude/prism && python3 -m pytest -q --no-header -p no:cacheprovider --cov --cov-report=term
...
TOTAL                  6232   1023    84%
1204 passed, 108 subtests passed in 58.92s
```

The actual application was also launched: `python3 app.py --library /tmp/smoke_lib --no-window --port 8791`. Results: `/ping` → 200; the same `/ping` with a foreign `Host` → 403; `/api/library` without a cookie → 403, with a cookie → 200; `/files/images/../library.db` → 404; a second launch reported “already running” and opened the window. Shutdown via `SIGINT` was verified by an automated test using a real subprocess (in the shell session, the background process ignores SIGINT).

**What should be checked manually (unavailable in this environment):** Windows and `PrismPractice.bat`, real LM Studio and its model, and a real browser. The new UI code (section 7) was executed in Node with stubs, but not in a browser. See section 6 for details.

---

## 2. Coverage

Command: `python3 -m pytest --cov --cov-report=term` (`.coveragerc`: `source=.`, `omit=tests/*`). Statement coverage was measured.

| Module | Stmts | Miss | Cover |
|---|---:|---:|---:|
| about.py | 1 | 0 | 100% |
| analyzer.py | 258 | 14 | 95% |
| app.py | 131 | 13 | 90% |
| duplicate_jobs.py | 300 | 62 | 79% |
| duplicate_search.py | 386 | 13 | 97% |
| imagestats.py | 79 | 0 | 100% |
| import_book.py | 707 | 160 | 77% |
| jobs.py | 162 | 2 | 99% |
| langs.py | 48 | 0 | 100% |
| library_db.py | 305 | 38 | 88% |
| lmstudio_client.py | 217 | 8 | 96% |
| log_i18n.py | 319 | 53 | 83% |
| notes.py | 363 | 66 | 82% |
| pageimage.py | 539 | 156 | 71% |
| practice.py | 391 | 55 | 86% |
| prompts.py | 52 | 2 | 96% |
| report.py | 61 | 4 | 93% |
| server.py | 976 | 98 | 90% |
| taxonomy.py | 220 | 4 | 98% |
| translate.py | 654 | 275 | 58% |
| util.py | 63 | 0 | 100% |
| **Total** | **6232** | **1023** | **84%** |

Baseline (original archive, same settings): `TOTAL 6061 stmts, 4479 miss, 26%`, `2 failed, 75 passed`.

Coverage does not measure UI JavaScript: it was not run in a browser (see section 6).

---

## 3. Test Plan and Results by ID

A status of “PASS (BUG-xx)” means the test initially failed and exposed a bug (or verifies an owner-approved decision); the bug was fixed and the test now passes.

### Functionality

| ID | What was tested | Status | Notes |
|---|---|---|---|
| F-01 | `App` startup, `/ping`, `/api/bootstrap`, `/`, `/ui/*`; real launch and shutdown | PASS | `test_qa_server_api`, `test_qa_launcher`, smoke launch |
| F-02 | `/api/library` with populated and empty databases | PASS | |
| F-03 | Image editing, bulk editing, favorites, rating, tags, note | PASS (BUG-06, 13, 10, 29) | |
| F-04 | Collections, book rename and deletion, image and notes deletion | PASS | Original PDF remains |
| F-05 | Settings: save and reload after restart | PASS (BUG-10, 27) | |
| F-06 | Jobs API (start, progress, cancel, cleanup) | PASS (BUG-05) | |
| F-07 | Duplicates and Practice (existing + new tests, including set rebuild) | PASS (BUG-01, 32) | 2 previously failing tests now pass without modification |
| F-08 | End-to-end PDF import (scanned and text PDFs), pipeline with a fake model | PASS (BUG-16, 17, 18, 35) | |
| F-09 | `taxonomy`, `langs`, `imagestats` | PASS (BUG-10, 25) | |
| F-10 | LM Studio client, `analyzer` | PASS (BUG-20, 22, 33) | |
| F-11 | `report`, `library_db`, `translate`, `notes`, `pageimage` | PASS (BUG-02, 03, 21, 23, 34) | `translate_pages` is not fully covered (section 6) |

### Boundary values

| ID | What was tested | Status | Notes |
|---|---|---|---|
| B-01 | `Range`: `0-0`, `-5`, `5-2`, beyond EOF, empty file, invalid input | PASS | |
| B-02 | Settings clamping (workers 0 and 99, thumb 10 and 9999) | PASS | |
| B-03 | Duplicate threshold: 0, 32, −5, 500, a 400-digit number; UI scale 0.1–2.0 → 1..16 | PASS (BUG-01) | UI scale checked with static tests; not run in a browser |
| B-04 | Unicode, emoji, CJK, very long strings | PASS (BUG-25, 23) | |
| B-05 | Empty collections and query results | PASS | |
| B-06 | `delete_images`: 1…5000 IDs (SQLite parameter limit); 5003 IDs → warning | PASS (BUG-29) | |
| B-07 | Progress, rating, thumbnail dimensions | PASS | |

### Negative cases

| ID | What was tested | Status | Notes |
|---|---|---|---|
| N-01 | Malformed JSON, non-object JSON, `Content-Length`: `abc`, `-1`, `1e3` | PASS (BUG-08) | |
| N-02 | Non-numeric IDs and parameters across ~20 routes | PASS (BUG-09) | |
| N-03 | Invalid tasks (type, language, book, pages, level, `params` not an object) | PASS (BUG-11, 12) | |
| N-04 | Invalid settings and numbers from JSON (`Infinity`, `NaN`, lists, strings) | PASS (BUG-10, 27) | |
| N-05 | Upload: non-PDF, empty file, interrupted upload | PASS | `%PDF-` signature is not checked — owner decision (BUG-30, Won't fix) |
| N-06 | Duplicate merge: image with itself, nonexistent images, different books, more than 100 | PASS | |
| N-07 | Deleting nonexistent books, images, and notes | PASS | |
| N-08 | Practice: invalid payloads, starting without references, rebuilding unplanned tasks | PASS (BUG-10, 32) | |

### Error handling

| ID | What was tested | Status | Notes |
|---|---|---|---|
| E-01 | Exception, `SystemExit`, task return code; failure in task wrapper | PASS (BUG-05) | |
| E-02 | Task and annotation cancellation; model responses received before stopping | PASS (BUG-33) | Received results are saved |
| E-03 | LM Studio: connection refusal, timeout, HTTP 4xx and 5xx, malformed JSON, `message: null` | PASS (BUG-20, 24) | |
| E-04 | `/api/lm` with unavailable, malformed, and substituted URLs | PASS | |
| E-05 | Corrupt image file; corrupt, empty, and password-protected PDF | PASS (BUG-15, 16) | |
| E-06 | Corrupt `settings.json` | PASS | Defaults are used |
| E-07 | Client disconnect while serving a large file | PASS | No unhandled exceptions |

### State and idempotency

| ID | What was tested | Status | Notes |
|---|---|---|---|
| S-01 | Re-importing the same PDF, `--reimport`, PDF moved | PASS (BUG-17) | Manual edits are preserved |
| S-02 | Orphan records after deletion and edits to nonexistent IDs; Practice tasks with deleted references | PASS (BUG-13, 32) | Duplicate index is synchronized through triggers |
| S-03 | Merging the same pair again | PASS | Rejected; data remains unchanged |
| S-04 | Rollback after a failure during merge | PASS | Database and files are restored; retry succeeds |
| S-05 | One task at a time in the queue, 409 while a task is active | PASS (BUG-05) | |
| S-06 | Migration of old `body_part` schema, repeated calls | PASS | |
| S-07 | 60 concurrent requests (read, write, thumbnails) | PASS | No 500 or `database is locked` errors |

### Security

| ID | What was tested | Status | Notes |
|---|---|---|---|
| SEC-01 | `/files/`: `..`, `%2e%2e`, absolute paths, symlinks, `images/../library.db` | PASS (BUG-04) | |
| SEC-02 | `/ui/` path traversal | PASS | |
| SEC-03 | Cookie, `Host`, `Origin`; `/`, `/ping` with foreign `Host` | PASS (BUG-07) | |
| SEC-04 | Uploaded filename: `../`, `C:\`, NUL, `%2f` | PASS | |
| SEC-05 | SQL injection in parameters, tags, collections, filters | PASS | Parameterized queries used throughout |
| SEC-06 | `report.html`, reader: `</script>`, `<!--<script>`, HTML in text | PASS (BUG-03) | Checked with html5lib parser |
| SEC-07 | `/api/reveal` path traversal; `build_argv` without shell | PASS | |
| SEC-08 | 8 MB body limit → 413; secrets in `lm_url` | PASS (BUG-24) | Arbitrary URL in `/api/lm?url=` retained by owner decision (BUG-31, Won't fix) |
| SEC-09 | UI escaping | PASS | `esc` and `dupEsc` checked through Node + heuristic search for unescaped insertions. XSS was not executed in a browser |

### Performance

| ID | What was tested | Status | Notes |
|---|---|---|---|
| PERF-01 | `find_groups` vs. full scan (16 configurations) and 3000 hashes | PASS | Results match |
| PERF-02 | N+1: SQL query count does not grow; bulk-edit response | PASS (BUG-06) | 1500 images: **13.14 s → 0.06 s** |
| PERF-03 | Job history ≤ 60, log ≤ 6000 lines | PASS | |
| PERF-04 | Thumbnail cache | PASS | |

### Compatibility

| ID | What was tested | Status | Notes |
|---|---|---|---|
| C-01 | ru/en/zh dictionaries (common and Practice) | PASS | 399+ keys per language, `{n}` placeholders match, no Cyrillic in en/zh, all keys used by code are present |
| C-02 | Reader and notes filenames (reserved names, `..`, special characters, length) | PASS | |
| C-03 | Import without OCR packages, `node --check` for all JS, Pillow 13 | PASS (BUG-19) | |
| C-04 | Python 3.15 with `.bat` restriction 3.12–3.14 | SKIPPED | Only Python 3.12.3 was available. Owner decision: leave as is |

---

## 4. Change Log

Only standard tools were used; git was not used. A clean copy of the archive was unpacked and compared with the original using `diff`. Line numbers refer to the final files.

### Production code

| File | Lines | Type | Description | Bug |
|---|---|---|---|---|
| `server.py` | 55–70, 1018, 1063 | fix | `BULK_LIMIT`, `_bulk_ids`, `_truncation_info`: bulk deletion and edit responses include `truncated`, `requested`, and `limit` when capped at 5000 | BUG-29 |
| `server.py` | 72 (`_int_arg`) and ~25 call sites | fix | Non-numeric IDs and parameters → 400 | BUG-09 |
| `server.py` | 154 | fix | Boolean settings accept only bool/int | BUG-27 |
| `server.py` | 159 | fix | Handle `OverflowError` for `Infinity` in settings | BUG-10 |
| `server.py` | 186, 981 | fix | `rows(only_ids)`, `_row_response` in a single pass, preserving request order | BUG-06 |
| `server.py` | 251, 703 | fix | Corrupt image → 404 instead of 500; clean up `.tmp`; thumbnail size parsed through `_int_arg` | BUG-15, 09 |
| `server.py` | 259, 283–284, ~285–407 | fix | `params` must be an object; `workers` clamped to 1..12; option values passed as `--flag=value` | BUG-11, 12 |
| `server.py` | 515, 526 | fix | `_content_length()`: malformed and negative values → 400; no hanging | BUG-08 |
| `server.py` | 539, 603 | fix | `_host_ok()` also checked for `/`, `/index.html`, `/ping` | BUG-07 |
| `server.py` | 649 | fix | `/files/`: path must remain inside the allowed directory | BUG-04 |
| `server.py` | 840, 843–848, 860 | fix | Practice: `POST /api/practice/tasks/<id>/rebuild` route; `start_task` receives library directory; `start`/`heartbeat`/`finish` parsed through `_int_arg` | BUG-32, 10, 09 |
| `server.py` | 1104 | fix | `/api/reveal what=book`: non-numeric ID → 400 | BUG-09 |
| `practice.py` | 111–113 | fix | Add `missing_count` and `needs_rebuild` to task data | BUG-32 |
| `practice.py` | 282–300, 422–454 | fix | Extract `_base_filter` from `create_task`; `rebuild_task` rebuilds the set using task conditions | BUG-32 |
| `practice.py` | 319, 411–412 | fix | Handle `OverflowError` in `create_task`; reject start if no references remain | BUG-10, 32 |
| `util.py` | 69–105 | fix | `iter_done`: on cancellation, yields already completed results; `shield=True` does not interrupt saving | BUG-33 |
| `analyzer.py` | 198, 281, 339 | fix | Annotation and completion loops use `iter_done(..., shield=True)` | BUG-33 |
| `analyzer.py` | 349 | fix | `id="²"` in `fill_book_notes` | BUG-22 |
| `translate.py` | 272, 699 | fix | Card and page translation loops use `shield=True` | BUG-33 |
| `translate.py` | 57, 80–91 | fix | Identical word-containing lines are collapsed only from the fifth consecutive occurrence; table rows, list items, and separators are left untouched | BUG-34 |
| `translate.py` | 65–70, 100 | fix | Repetition without letters (numbers, symbols) is not treated as a loop; spaces are not merged | BUG-02, 26 |
| `translate.py` | 361–368 | fix | `split_text` splits at spaces, not in the middle of words | BUG-23 |
| `import_book.py` | 664–668, 765–766, 850–862 | fix | `--level` is unset by default; for a library book, `--translate-cards-to` without explicit `--level` translates cards only; further processing runs only when `--level` is explicit | BUG-35 |
| `import_book.py` | 814–820 | fix | Clear error for corrupt, non-PDF, and password-protected files | BUG-16 |
| `import_book.py` | 824–826 | fix | Book path is updated if the saved PDF is missing | BUG-17 |
| `import_book.py` | 942 | fix | Existing `report.html` is updated after `--translate-cards-to` | BUG-18 |
| `library_db.py` | 241 | fix | Handle `OverflowError` in `apply_image_edit` | BUG-10 |
| `library_db.py` | 295, 312, 361 | fix | `existing_image_ids()`; `set_user` and `collection_set` skip nonexistent IDs | BUG-13 |
| `library_db.py` | 337, 348 | fix | Collections: `name` and `color` are converted to `str` | BUG-14 |
| `report.py` | 27–57 | fix | `_rows(only_ids)`: one pass instead of reading tables for every ID; `only_id=0` no longer returns everything | BUG-06 |
| `report.py` | 111–113 | fix | `<` in embedded JSON → `\u003c` | BUG-03 |
| `jobs.py` | 147–157 | fix | `_loop` catches failures in `_run`; worker thread stays alive | BUG-05 |
| `taxonomy.py` | 645 | fix | Handle `OverflowError` in `normalize()` | BUG-10 |
| `langs.py` | 48 | fix | `resolve("   ")` → default language | BUG-25 |
| `imagestats.py` | 59–60 | fix | Use `get_flattened_data()` (`getdata()` will be removed in Pillow 14) | BUG-19 |
| `lmstudio_client.py` | 27, 75 | fix | Mask `user:pass@` in messages | BUG-24 |
| `lmstudio_client.py` | 157–165, 248–254 | fix | `message: null` and non-string `content` → `LMStudioError` | BUG-20 |
| `notes.py` | 243–254, 381–382, 395–396, 427–428 | fix | Model response types, long filenames, corrupted records | BUG-21 |
| `log_i18n.py` | 28–30 | fix | en/zh translations for the new PDF error message | BUG-16 |
| `ui/duplicates.js` | 3, 33, 55–57, 122–135, 187 | fix | Similarity threshold 0.1–2.0 → Hamming `round(x·8)` in [1,16], with validation | BUG-01 |
| `ui/boot.js` | 23–44 | fix | `BULK_LIMIT`; warning in delete confirmation; unprocessed items remain selected; notification when truncated | BUG-29 |
| `ui/app.js` | 564, 642–643 | fix | Notification when bulk edit is truncated; notification type `warn` | BUG-29 |
| `ui/practice.js` | 18, 40, 62 (dictionaries), 126–128, 301–304, 395–409 | fix | “References removed: N” warning, “Rebuild set” button, confirmation when starting with remaining references, ru/en/zh strings | BUG-32 |
| `ui/i18n.js` | 80, 161, 242 | fix | `bulk_limit_warn`, `bulk_limit_delete_note` strings (ru/en/zh) | BUG-29 |
| `ui/style.css` | 246, 467 | fix | `.toast.warn` and `.practice-task-warn` styles | BUG-29, 32 |

### Tests and configuration (new files)

| File | Type | Description | Tests |
|---|---|---|---:|
| `tests/conftest.py` | test | Fixtures: temporary library, live HTTP server, client with header control, test PDFs | — |
| `tests/test_qa_server_api.py` | test | REST API, settings, tasks, thumbnails, Practice, N+1, 5000-item limit, concurrency | 159 |
| `tests/test_qa_server_security.py` | test | Path traversal, authorization, uploads, injections, limits, client disconnect | 87 |
| `tests/test_qa_server_system.py` | test | File picker dialog, `open_in_os`, `reveal`, `system()`, exit | 25 |
| `tests/test_qa_jobs.py` | test | JobManager, progress, cancellation, `iter_done`, limits, `util` | 44 |
| `tests/test_qa_library_db.py` | test | Schema, migration, tags, collections, deletion | 66 |
| `tests/test_qa_core_modules.py` | test | `taxonomy`, `langs`, `imagestats`, dictionaries | 137 |
| `tests/test_qa_lmstudio_client.py` | test | Client with mocked HTTP, secrets | 74 |
| `tests/test_qa_analyzer.py` | test | Annotation loop with fake model, cancellation with saving | 33 |
| `tests/test_qa_duplicates.py` | test | Algorithm equivalence, rollback, idempotency | 60 |
| `tests/test_qa_import_e2e.py` | test | PDF import, re-import, corrupt files, lazy dependencies | 28 |
| `tests/test_qa_import_pipeline.py` | test | Full pipeline with fake model, further-processing level selection | 12 |
| `tests/test_qa_report_i18n.py` | test | `report.html`, i18n parity, escaping, execution of Practice card and deletion code in Node | 26 |
| `tests/test_qa_translate.py` | test | Loop protection, `split_text`, reader, PDF | 80 |
| `tests/test_qa_translate_llm.py` | test | Card and notes translation, `fill_*` | 27 |
| `tests/test_qa_notes.py` | test | Notes | 54 |
| `tests/test_qa_pageimage.py` | test | Page algorithms against reference | 119 |
| `tests/test_qa_practice.py` | test | Practice, set rebuild, monitoring (Windows branches mocked), numbers from JSON | 71 |
| `tests/test_qa_launcher.py` | test | `app.py`, including real process and SIGINT | 25 |
| `pytest.ini` | config | `testpaths = tests`, pdfminer warning filter | — |
| `requirements-dev.txt` | config | pytest, pytest-cov, reportlab, html5lib | — |
| `.coveragerc` | config | Production-code coverage only | — |

The 6 original test files (77 tests) were **not modified**; assertions were not weakened, and no `skip`/`xfail` markers were added.

Not modified: `app.py`, `about.py`, `duplicate_jobs.py`, `duplicate_search.py`, `pageimage.py`, `prompts.py`, `PrismPractice.bat`, and the remaining files in `ui/`.

---

## 5. Bugs

Severity: Major — a feature is broken, data is corrupted, or a security boundary can be bypassed; Minor — incorrect behavior with boundary inputs or a workaround exists; Trivial — cosmetic.

### Fixed

| ID | Sev | Reproduction steps | Actual result | Expected result | Status | Files:lines |
|---|---|---|---|---|---|---|
| BUG-01 | Major | Open “Duplicates”; inspect threshold field | Field showed 0–32 without conversion and warned above 8. i18n text (3 languages) and 2 tests described 0.1–2.0 (1.0 ↔ 8 bits). Two tests failed | 0.1–2.0 scale; API receives `round(x·8)` in [1,16] (confirmed by owner) | Fixed | `ui/duplicates.js:3,33,55-57,122-135,187` |
| BUG-02 | Major | Translate text containing `1,000,000`, `1000000`, `0.000000` | `dedupe_repeats` changed them to `1,0 0`, `10 0`, `0 0` (numbers corrupted in translations) | Numbers and symbols remain unchanged | Fixed | `translate.py:65-70,100` |
| BUG-03 | Major | A caption or book title contains `<!--<script>` → open “Report” | HTML parser swallowed the main script into the data block; page stopped working | Page works and text is preserved | Fixed | `report.py:111-113` |
| BUG-04 | Major | `GET /files/images/../library.db` with a valid cookie | 200; database was served. Same issue with `settings.json`, `pdfs/*`, `.browser/*` | 404 for paths outside the allowed directory | Fixed | `server.py:649` |
| BUG-05 | Major | Exception in `JobManager._run` wrapper (e.g. while localizing a string) | Worker thread died; queue remained stalled until restart | Thread stays alive and processes the next task | Fixed | `jobs.py:147-157` |
| BUG-06 | Major | “Select all” + “Favorite” on 1500 images | Response called `rows()` for every ID and fully read tables each time: O(N²), **13.14 s** (500 items: 1.40 s). `only_id=0` returned the entire library | Single pass: **0.06 s** | Fixed | `server.py:186,981`, `report.py:27-57` |
| BUG-07 | Minor | `GET /ping` and `GET /` with `Host: evil.example:PORT` | 200: token (cookie) and absolute library path exposed | 403 | Fixed | `server.py:539,603` |
| BUG-08 | Minor | `Content-Length: abc` or `-1` | `abc` → 500 + traceback; `-1` → request hangs while reading | 400; connection closed | Fixed | `server.py:515,526` |
| BUG-09 | Minor | `GET /api/jobs/abc`, `DELETE /api/image/abc`, `?s=abc`, etc. (~20 routes) | 500 / 409 with Python error text | 400 with a clear message | Fixed | `server.py:72` and call sites, 703, 1104 |
| BUG-10 | Minor | `{"workers": Infinity}`, `{"duration_sec": Infinity}`, `{"current_round": [1]}`, `difficulty=1e999` | 500 (`OverflowError`/`TypeError`); entire annotation loop crashed in `normalize()` | 4xx or value ignored | Fixed | `server.py:159,860`, `library_db.py:241`, `taxonomy.py:645`, `practice.py:319` |
| BUG-11 | Minor | `POST /api/jobs` with `params` not an object; `workers=10**9` | 500; worker count was unlimited | 400; `workers` restricted to 1..12 | Fixed | `server.py:259,283` |
| BUG-12 | Minor | Hint or category name such as `-Anatomy` during import | `argparse`: “expected one argument” | Value is accepted as-is | Fixed | `server.py:284-407` |
| BUG-13 | Minor | Bulk edit or “Add to collection” with nonexistent ID | Orphan rows in `user_meta` and `collection_items` | Nonexistent IDs are skipped | Fixed | `library_db.py:295,312,361` |
| BUG-14 | Minor | `POST /api/collections` with `color: {"a":1}` or `name: 5` during update | 500 | Values are converted to strings | Fixed | `library_db.py:337,348` |
| BUG-15 | Minor | Corrupt image file → thumbnail generation | 500; `.tmp` file remains | 404 | Fixed | `server.py:251` |
| BUG-16 | Minor | Import corrupt, empty, non-PDF, or password-protected PDF | Raw `PdfminerException`; password-protected file produced an empty message | Clear error message; database remains untouched | Fixed | `import_book.py:814-820`, `log_i18n.py:28-30` |
| BUG-17 | Minor | PDF is moved and imported again (same sha1) | Book retains old path; translation and further processing cannot find the file | Path is updated if the old file is missing | Fixed | `import_book.py:824-826` |
| BUG-18 | Minor | `--translate-cards-to` with an existing `report.html` | Report remains without translated cards | Report is updated | Fixed | `import_book.py:942` |
| BUG-19 | Minor | Pillow ≥ 14 (`requirements`: `Pillow>=10`) | `Image.getdata()` will be removed → `dhash()` fails during import and duplicate search | Works on versions 10…14 | Fixed | `imagestats.py:59-60` |
| BUG-20 | Minor | Server responds with `"message": null` | `AttributeError`; retry logic does not run | `LMStudioError` | Fixed | `lmstudio_client.py:157-165,248-254` |
| BUG-21 | Minor | Model returns `pages: 5`, `["²"]`, `mistakes: 5`; long chapter title; note record with `body="null"` | Parsing crash; “File name too long”; one record breaks `/api/library` and the report | Robust handling; invalid record is skipped | Fixed | `notes.py:243-254,381-382,395-396,427-428` |
| BUG-22 | Minor | Model response contains `id: "²"` in “Notes from book” | Unhandled `ValueError`; processing stops | ID is ignored | Fixed | `analyzer.py:349` |
| BUG-23 | Minor | Long sentence without punctuation during translation | `split_text` split in the middle of a word at the limit | Split at a space | Fixed | `translate.py:361-368` |
| BUG-24 | Minor | `lm_url = http://user:pass@host/v1` and server unavailable | Username and password exposed in error text, job log, and `/api/lm` | `http://***@host/v1` | Fixed | `lmstudio_client.py:27,75` |
| BUG-25 | Trivial | `langs.resolve("   ")` | `('x', '')` | `('ru', 'Russian')` | Fixed | `langs.py:48` |
| BUG-26 | Trivial | Collapsing a repeated line after a period | “Nose.Pose Pose” (space disappeared) | “Nose. Pose Pose” | Fixed | `translate.py:70` |
| BUG-27 | Trivial | `POST /api/settings {"titles": "false"}` | Becomes `True` | Non-standard values are ignored | Fixed | `server.py:154` |
| BUG-29 | Trivial | Delete or edit more than 5000 selected images | List was silently truncated to 5000; response said `deleted: 5000`; all selected items were deselected | Show a warning; unprocessed items remain selected (owner decision) | Fixed | `server.py:55-70,1018,1063`, `ui/boot.js:23-44`, `ui/app.js:564`, `ui/i18n.js:80,161,242` |
| BUG-32 | Trivial | Delete images included in a scheduled Practice task, then start it | Task retained IDs of deleted images and started with 0 references without warning | Warning in task card and “Rebuild set” button; reject start with no references; rebuild using the same conditions (owner decision) | Fixed | `practice.py:111-113,282-300,411-454`, `server.py:840-848`, `ui/practice.js:301-304,395-409` |
| BUG-33 | Trivial | Click “Stop” during annotation | Model responses already received but not yet saved were lost (only some results were saved) | Save all received results, then stop (owner decision) | Fixed | `util.py:69-105`, `analyzer.py:198,281,339`, `translate.py:272,699` |
| BUG-34 | Minor | Translate a page with a table of “0, 0, 0, 0”, three consecutive “No” entries, or a list of identical items | Consecutive identical lines were collapsed to two; table rows and list items were silently lost | Collapse only actual loops: word-containing lines, from the fifth consecutive repetition (QA recommendation, approved) | Fixed | `translate.py:57,80-91` |
| BUG-35 | Minor | `--book-id N --translate-cards-to en` without `--level` | In addition to translation, further processing of all images silently started at “medium” level (many model calls) | Translation only; further processing requires explicit `--level fast\|medium\|full` (owner decision) | Fixed | `import_book.py:664-668,765-766,850-862` |

### Closed as Won't fix by owner decision

| ID | Sev | Description | Decision | Status |
|---|---|---|---|---|
| BUG-28 | Minor | `dhash` of a flat image = `0000000000000000`: blank and solid-color inserts are treated as duplicates of each other (`imagestats.py:55-64`) | Do not exclude them from duplicate search. The user performs and confirms the merge; it preserves the archive | Won't fix |
| BUG-30 | Trivial | Upload accepts any bytes with a `*.pdf` filename (`server.py`, `_upload`). The error appears during import, now with a clear message (BUG-16) | Leave as is | Won't fix |
| BUG-31 | Minor | `/api/lm?url=` makes a server-side request to an arbitrary http(s) URL (`server.py`, `lm_info`). A token and valid `Host` are required | Leave as is; risk accepted | Won't fix |

Lint (`ruff --isolated --select E9,F`): tests are clean; production code still has 7 F401 findings (unused imports in `analyzer`, `duplicate_search`, `import_book`, `pageimage`, `server`) that existed before this work. They are unrelated to the changes and were not modified (harmless).

---

## 6. Risks and Untested Areas

| Area | Why it was not covered | Risk |
|---|---|---|
| **Windows**: `PrismPractice.bat`, `os.startfile`, `tasklist`, ctypes (active window, idle time), `tkinter` dialog, Edge/Chrome detection | Environment was Linux. Branches were checked only with mocks (`os.name`, `subprocess.run`) | High for the owner's primary platform |
| **New and modified UI in a browser** (duplicate threshold, truncation warnings, Practice task card with “Rebuild set” button, start confirmation, `.toast.warn` and `.practice-task-warn` styles) | No browser available. Actual `practiceTaskCardHtml` and `deleteImages` functions were run in Node with DOM stubs; all JS syntax was checked; appearance and layout were not checked | Medium |
| **Real LM Studio and models**: annotation quality and speed, 500+ pages, model switching language | Fake client used everywhere; real model behavior cannot be reproduced | Medium. Defensive logic (retries, `script_ok`, retry request) is covered |
| `translate.translate_pages`, `render_page`, OCR engines (EasyOCR, RapidOCR, Tesseract), VLM block detection (`translate.py` 58%, `pageimage.py` 71%) | Heavy dependencies and models; remaining logic (text detection, erasing, fitting, PDF) is covered with synthetic data | Medium |
| `import_book`: vector shapes, `--no-vector`, embeddings (77%); `duplicate_jobs` background branches (79%); some `log_i18n` rules (83%) | Not enough scenarios; main flow is covered | Low |
| Python 3.13–3.15 and Pillow 10–12 | Only Python 3.12.3 and Pillow 13.0.0 were available | Low. Latent Pillow incompatibility has been fixed |
| Performance on real libraries (tens of thousands of images) | Measurements used synthetic data: 3000 hashes, 4000 report rows, 1500 bulk-edit rows | Low |
| Multi-user access, network, HTTPS | Application is local (`127.0.0.1`) | Out of scope |

---

## 7. Owner Decisions and Their Implementation

All 10 questions from the previous report version have been resolved.

| # | Question | Owner decision | Implementation |
|---|---|---|---|
| 1 | Similarity threshold in “Duplicates” (BUG-01) | Confirmed: 0.1–2.0 scale | No code changes; the scale had already been restored |
| 2 | Solid-color images (BUG-28) | Do not exclude | Won't fix; behavior documented |
| 3 | 5000-ID limit (BUG-29) | Show a warning | Server reports `truncated`, `requested`, `limit`. UI warns in the delete confirmation and with a notification after the action; unprocessed images remain selected. Tests: API, ru/en/zh strings, execution of `deleteImages` in Node |
| 4 | Check `%PDF-` on upload (BUG-30) | Leave as is | Won't fix |
| 5 | Restrict `/api/lm?url=` (BUG-31) | Leave as is | Won't fix |
| 6 | Collapse identical lines (BUG-34) | QA recommendation requested | **QA recommendation applied.** The previous rule (>2 identical consecutive lines) silently lost content: table “0, 0, 0, 0” → 2 rows, three “No” entries → 2, list of 3 identical items → 2. Actual model loops are longer (dozens of lines: 30 → 2). Now only lines containing words are collapsed, and only from the fifth consecutive repetition (`MAX_SAME_LINES = 4` in `translate.py`). Effect: tables, lists, and separators are translated without data loss; loops are still removed; a sequence of 3–4 identical word-containing lines (a rare mild loop case) is now left as is. To restore the previous threshold, change the constant |
| 7 | `--translate-cards-to` and further-processing level (BUG-35) | Level selection required | For a library book without explicit `--level`, only card translation runs (log: “Annotation level not selected…”). With `--level fast\|medium\|full`, images are processed to the selected level, then cards are translated. For PDF import without `--level`, “medium” remains the default. The UI already has level selection in import and annotation dialogs; they pass `--level` explicitly |
| 8 | Practice tasks with deleted references (BUG-32) | Warn and allow rebuilding | Task card shows “References removed: N” and a “Rebuild set” button. Rebuild keeps remaining references and replaces deleted ones using the same conditions (book, subject, topic, tag), for scheduled tasks only. Starting with some references remaining is allowed after confirmation; starting with none is rejected |
| 9 | Python 3.15 and Pillow upper bound | Leave as is | No changes |
| 10 | Cancel annotation (BUG-33) | Save received results | On cancellation, `iter_done` first yields completed results and then stops; annotation, completion, and translation loops save them without interruption. The test fails without this change (verified) |

There are no new questions for the owner.

---