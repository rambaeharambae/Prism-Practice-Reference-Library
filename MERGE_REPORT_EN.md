# Prism Practice Merge Report

## 1. Summary

| | |
|---|---|
| Previous version (base) | `prism_qa130.zip`: VERSION 1.2.3 and 32 QA fixes |
| New version (feature source) | `Prism-Release-1_4_3.zip`: VERSION 1.4.3 |
| Result | `Prism-merged-1.4.3.zip` |
| Stack | Python standard library `http.server`, SQLite (WAL), vanilla JS with no build step; external services: LM Studio and (new) GitHub |
| Environment (same for both versions; `requirements.txt` files are identical) | Linux, Python 3.12.3, Pillow 13.0.0, numpy 2.5.5, requests 2.34.2, pdfplumber 0.11.11, pypdfium2 5.15.2, pytest 9.2.0, playwright 1.63.0, Node 22.24.0, ruff 0.17.8 |
| Date | 2026-12-21, updated 2026-12-22 based on the owner's responses |
| **Result** | **PASS**: 127/127 tests for the new features; smoke tests passed. Windows was not tested |
| Merged | Reference Board and update checker on top of the QA version; QA fixes preserved |

**Key point:** version 1.4.3 does not include the QA fixes from the previous version. Simply copying the new version over the old one would have reverted those fixes.

## 2. Reconnaissance

### Module map (shared by both versions)

- Entry points: `app.py` (window and server), `import_book.py` (tasks and CLI), `PrismPractice.bat`.
- HTTP API (`server.py`): `/api/` bootstrap, library, image(s), book, note, collections, pages, jobs, duplicates, practice, settings, lm, system, about, and others.
- Data: `library.db`, `settings.json`, image, page, translation, notes, and thumbnail directories.
- Network: LM Studio; GitHub was added in 1.4.3.
- UI: `ui/index.html` and classic scripts using shared global names.

### What changed

- **Added:** `reference_board.py`, `update_checker.py`, `ui/reference_board.js`, 5 test files; `reference_boards` and `reference_board_items` tables; `/api/boards…` routes and `POST /api/updates`; `skip_update_check` and `update_last_check` settings.
- **Changed for the new features:** `server.py`, `ui/{app,boot,dialogs,i18n,icons}.js`, `ui/index.html`, `ui/style.css`.
- **Changed for reasons unrelated to the features:** tab scrolling (CSS), spacing in the System panel, About-page formatting, a different zh tooltip wording for the duplicate threshold, and tooltip colors in Duplicates (defect NB-10).
- **Missing from the new version:** QA fixes in 16 modules without new features and in mixed files; `conftest.py`, `test_qa_*`, `pytest.ini`, `.coveragerc`, `requirements-dev.txt`, `QA_REPORT.md`.
- **No renames or file moves** were found.

| New feature | Status after merge |
|---|---|
| NF-1. Reference Board | Working, PASS |
| NF-2. Update checker (and VERSION 1.4.3) | Working, PASS |

## 3. QA of the New Features

| ID | What was tested / expected behavior | P | Status |
|---|---|---|---|
| RB-01 | Create a board, add images, read board contents | P0 | PASS |
| RB-02 | Board stores references: files are not copied; removing an image from the board does not affect the library | P0 | PASS |
| RB-03 | Position, size, z-order, flip, grayscale, and notes are persisted | P0 | PASS |
| RB-04 | Boundaries: name, width, note length, Unicode; 500 and 501 images, warning, retry adds the remaining images | P1 | PASS |
| RB-05 | Invalid types and very large numbers return 4xx without making changes | P1 | PASS (NB-02, 03) |
| RB-06 | Missing object: 404; foreign Host/Origin/cookie: 403; malformed JSON: 400 | P1 | PASS |
| RB-07 | Repeated add, delete, and restore operations | P1 | PASS |
| RB-08 | Image and book deletion, duplicate merging, rollback | P0 | PASS (NB-01) |
| RB-09 | Library without board tables and with old columns: migration without data loss | P1 | PASS |
| RB-10 | UI: tab, context menu, drag & drop without triggering PDF import; drop is accepted even if a new element is rendered under the cursor | P0 | PASS (NB-11) |
| RB-11 | Note is saved and survives a background refresh | P1 | PASS (NB-04) |
| RB-12 | Delete and Ctrl+Z; dialogs protect the board | P1 | PASS (NB-05) |
| RB-13 | Keyboard resizing, menu items | P1 | PASS (NB-06) |
| RB-14 | Zoom after switching boards, insertion point, Space key | P2 | PASS (NB-07…09) |
| RB-15 | ru/en/zh; HTML in names and captions is rendered as text | P2 | PASS |
| RB-16 | Windows and the Edge/Chrome application window | P1 | SKIPPED: Windows unavailable |
| UP-01 | Version comparison and tag parsing | P0 | PASS |
| UP-02 | API, then release HTML page, then repository VERSION | P0 | PASS (mocked) |
| UP-03 | Offline mode, timeout, malformed data, prerelease, external links; rate limit is not consumed | P1 | PASS |
| UP-04 | Once per day, disable setting, manual check, concurrent requests | P1 | PASS |
| UP-05 | 403 without cookie; settings persist after restart | P1 | PASS |
| UP-06 | Dialog after UI load, button, toggle, release notes escaping | P0 | PASS |
| UP-07 | ru/en/zh key parity (477 each), no overwrites | P2 | PASS |
| UP-08 | Live GitHub API in automated tests | P2 | SKIPPED: tests run without network access. A one-off request found release 1.4.3; `published_at` was empty, so the HTML fallback path apparently worked |

### Command and actual output (merged project)

Working directory: the root of the merged project.

```bash
pip install -r requirements-dev.txt && playwright install chromium
python -m pytest tests/test_reference_board.py tests/test_reference_board_qa_ext.py tests/test_reference_board_browser.py tests/test_update_checker.py tests/test_update_checker_fallback.py tests/test_update_checker_qa_ext.py tests/test_update_startup_qa.py tests/test_update_ui_fixes.py
```

```text
collected 127 items
tests/test_reference_board.py ..................................         [ 26%]
tests/test_reference_board_qa_ext.py ..........................          [ 47%]
tests/test_reference_board_browser.py ......................             [ 64%]
tests/test_update_checker.py ............                                [ 74%]
tests/test_update_checker_fallback.py .......                            [ 79%]
tests/test_update_checker_qa_ext.py ..........                           [ 87%]
tests/test_update_startup_qa.py ...........                              [ 96%]
tests/test_update_ui_fixes.py .....                                      [100%]
============================= 127 passed in 55.65s =============================
```

The same test set on `Prism-Release-1.4.3-fixed.zip` (without CH-01): 124 passed. Three consecutive full runs on the merged project: 127 passed each time.

Framework: the tests in the new version were written using `unittest`, as were the additional tests; they are run through pytest, which is already part of the project. Playwright was added because the original UI tests only search source files for strings. Without the package, browser tests are marked SKIPPED; there were no skips in this run.

## 4. Fixes Made Before the Merge

The baseline run of the original tests for the new features on an untouched 1.4.3: **67 passed, 2 failed**.

### Product defects (11 fixed, 0 open)

| ID | Sev | Defect | File and change | Test ID |
|---|---|---|---|---|
| NB-01 | Major | Merging duplicates silently removed an image from boards | `reference_board.transfer_image`; called from `duplicate_search.merge_images`; previous board items are archived | RB-08 |
| NB-02 | Minor | API request with `image_ids: "12"` added images 1 and 2; other non-list values caused 500 or 404 | `add_items` now requires a list | RB-05 |
| NB-03 | Minor | `Infinity`, huge numbers, and IDs, or a non-object in restore, caused 500 | Validation in `reference_board.py`; ID range validation in `server.py` | RB-05 |
| NB-04 | Major | Background library refresh re-rendered the board and interrupted note editing | `rbLoadBoard` no longer re-renders the note being edited | RB-11 |
| NB-05 | Minor | Delete affected the board while a dialog was open | `modalOpen()` check added for keyboard shortcuts (test covers Delete) | RB-12 |
| NB-06 | Minor | Selection was lost after resizing | Selection is preserved when reloading | RB-13 |
| NB-07 | Minor | After creating or deleting a board while zoomed, canvas and coordinates became misaligned | View is reset before rendering | RB-14 |
| NB-08 | Minor | “+ Note” placed the note at the previous right-click location | Insertion point is reset when the menu closes | RB-14 |
| NB-09 | Trivial | Space key could remain stuck after leaving the window | `blur` is handled on `window` | RB-14 |
| NB-10 | Minor | Duplicates tooltip became transparent (board variables were unavailable outside the board) | `--line`, `--panel`, and `--text` restored in `style.css` | Existing UI |
| NB-11 | Minor | Dragging an image to the board occasionally did nothing: if a new element (inspector) was rendered under the cursor before mouse release, the browser rejected the drop because the board canceled `dragover` but not `dragenter` | `ui/reference_board.js`: shared `rbAcceptDrag` handler on both `dragenter` and `dragover` | RB-10 |

Each defect was reproduced by a test against the unfixed code. NB-11 initially appeared as an intermittent UI-test failure (one failure in runs of 25–140 iterations). Event tracing identified the cause; the deterministic test fails before the fix and passes afterward. The original test had zero failures in 130 runs after the fix. The merge-rollback test was added after NB-01 had already been fixed.

### Test defects

| Test | Cause | Fix |
|---|---|---|
| Two original `test_undo_*` tests | Expected an appended “Ctrl+Z” suffix, although it was already included in `rb_removed`; appending it would duplicate the text | Check `toast(t('rb_removed'))` and verify Ctrl+Z is present in all 3 languages; browser test verifies exactly one occurrence |
| My `UpdateSettingsTests` | Temporary directory was deleted before `App` was closed | Cleanup order corrected |
| My note tests | Typing started before the editor received focus | Wait for focus |

Assertions were not weakened, and no `skip`/`xfail` markers were added just to get a green run.

### Change made by product-owner decision (after the merge)

| ID | Change | Files (merged project only) |
|---|---|---|
| CH-01 | More than 500 images at once: show the same warning message used for the 5,000-item limit. For “retry action” to work, the limit counts only images not already on the board | `reference_board.py` (`ADD_LIMIT`, `pending_images`), `server.py`, `ui/reference_board.js` |

The new tests failed initially. My previous test, which enforced silent truncation, was replaced with three tests. `Prism-Release-1.4.3-fixed.zip` does not contain this change.

## 5. Merge Log

**Strategy:** there is no common ancestor, so the older version was used as the base. New files were copied; only the new-feature sections were ported into mixed files (file-by-file operations and `difflib`, no git).

| File | Action | Reason | Related |
|---|---|---|---|
| `reference_board.py`, `ui/reference_board.js` | added (with fixes) | new files | NF-1 |
| `update_checker.py` | added | new file | NF-2 |
| 5 original `tests/test_{reference_board,update_*}.py` files | added | feature tests | NF-1, 2 |
| `tests/test_reference_board_qa_ext.py`, `test_reference_board_browser.py`, `test_update_checker_qa_ext.py` | added | additional tests | RB, UP |
| `server.py` | merged: 9 sections from new version, 55 retained from old version | features and QA fixes | NF-1, 2 |
| `ui/app.js` | merged: 3 / 3 | tab and drag & drop | NF-1 |
| `ui/boot.js` | merged: 8 / 4 | tab, menu, start of update check | NF-1, 2 |
| `ui/i18n.js` | merged: 4 / 4 | new strings | NF-1, 2 |
| `ui/style.css` | merged: 3 / 2 | board and tab styles | NF-1 |
| `ui/dialogs.js`, `ui/icons.js`, `ui/index.html` | kept from new | additions and formatting only | NF-1, 2 |
| `duplicate_search.py` | merged (fix) | transfer board references | NB-01 |
| `reference_board.py`, `server.py`, `ui/reference_board.js` | changed after merge | 500-item limit with warning | CH-01 |
| `requirements-dev.txt` | merged | Playwright added; `requirements.txt` unchanged | tests |
| `analyzer, imagestats, import_book, jobs, langs, library_db, lmstudio_client, log_i18n, notes, practice, report, taxonomy, translate, util` (.py), `ui/duplicates.js`, `ui/practice.js` | kept from old | new version has no corresponding features, only lacks the fixes | BUG-* |
| All other files from the old version | kept from old | identical or present only in old version | — |

Nothing was deleted. The database schema is extended additively at startup.

## 6. Conflicts

| ID | Old version | New version | Resolution |
|---|---|---|---|
| C-1 | QA fixes in mixed files | previous code | Keep old version and insert the new features |
| C-2 | Duplicate threshold 0.1–2.0 (owner decision) | 0–32 scale | Keep old version |
| C-3 | “Rebuild set” and truncation warnings | absent | Keep old version |
| C-4 | zh threshold tooltip | different wording | Keep old version; confirmed by owner |
| C-5 | `--panel` and others in tooltip | `--rb-*` | Keep old version (NB-10) |

## 7. Smoke Test of Existing Functionality

Repeated after CH-01 and NB-11: all checks PASS.

`python3 smoke_merge.py <merged-project-root>`: real `app.py` process, headless Chromium, temporary library.

```text
--- S1: application startup and security
PASS /ping 200
PASS foreign Host → 403 (BUG-07)
PASS /api/library without cookie → 403
PASS /api/library with cookie → 5 images
PASS version 1.4.3
PASS /files/images/../library.db → 404 (BUG-04)
PASS string "false" does not enable the flag (BUG-27)
PASS non-numeric ID → 400 (BUG-09)
--- S2: UI, tabs, bulk operations
PASS all 6 tabs open
PASS bulk “Favorite”
PASS truncation above 5,000 is reported (BUG-29) [5003]
PASS threshold scale 0.1–2.0 (BUG-01)
--- S3: duplicate search and merge (modified duplicate_search.py)
PASS background search returned results [groups: 1]
PASS merge 2 → 1 [{"ok": true, "keeper_id": 1, "merged": [2], "archived": 1}]
PASS 4 images remain after merge
PASS no JavaScript errors
PASS bulk deletion
PASS shutdown via SIGINT, exit code 0
PASS no tracebacks in server output
Result: PASS
```

The project has no build step; `python -m compileall` and `node --check` for all JS files passed. No linter is configured in the project. `ruff --isolated --select E9,F`: no findings in my files; pre-existing F401/F541 findings remain, along with one unused import in `reference_board.py` from 1.4.3 and three duplicate test method names.

## 8. What Was Not Tested

**The existing QA test suite from the QA version was not re-run.** It was neither executed nor modified: all 28 files (`tests/*.py`, `pytest.ini`, `.coveragerc`, `QA_REPORT.md`) are byte-for-byte identical to the originals.

The following were also intentionally not tested: regressions in existing functionality beyond the smoke test, PDF import, real LM Studio, OCR and translation, Windows and `.bat`, other browsers, and load on large boards.

## 9. Risks and Open Questions

Risks identified by code review; not reproduced by tests:

- **Version.** Release 1.4.3 already exists on GitHub. A merged build with the same version number will not be offered as an update to users on that release.
- **Rollback to an older version.** It does not clean up board items when images are deleted, and SQLite may assign the same ID to a new image.
- `settings.json`: background update checks and settings saves write to the same `.tmp` file without locking.
- Three methods are declared twice in the original tests: the equally complete or more complete copy is executed, so coverage is not lost.
- When the network is unavailable, the checker makes up to 4 requests with an 8-second timeout each; the manual-check button remains busy for the entire period.
- Dragging 500 images onto a board took 6.6 seconds (measured here): each image position is saved in a separate request.
- “From Library” places new images in a fixed grid, potentially on top of existing ones.
- `tests/test_qa_report_i18n.py` scans all `ui/*.js`, including the new code. The result is unknown.

Product-owner decisions:

| Question | Decision | Implementation |
|---|---|---|
| Board references when merging duplicates | Transfer them to the retained image | Already implemented (NB-01) |
| Warning at the 500-image limit | Required | CH-01 |
| Update check at startup by default | Keep enabled | No change |
| zh threshold tooltip | Old QA version wording is correct | Already implemented (C-4) |

