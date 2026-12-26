<div align="center">

# Prism Practice

### A visual reference library and a focused space for drawing practice

Turn PDF drawing books into a searchable reference library, study it with a local AI model, and make drawing practice a structured routine.

![Python](https://img.shields.io/badge/Python-3.12%E2%80%933.14-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows--first-0078D6?logo=windows&logoColor=white)
![Interface](https://img.shields.io/badge/Interface-RU%20%7C%20EN%20%7C%20中文-7952B3)
![Storage](https://img.shields.io/badge/Storage-Local%20%7C%20SQLite-2E8B57)
![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

[Features](#features) · [Quick start](#quick-start) · [AI and OCR setup](#ai-and-ocr-setup) · [Data and privacy](#data-backups-and-privacy) · [Third-party components](#third-party-components) · [FAQ](#faq)

**Language:** [Русский](README.ru.md) · English · [简体中文](README.zh-CN.md)

</div>

---

## What is Prism Practice?

**Prism Practice** is a desktop application for artists, illustrators and anyone learning visual art. It brings three things together:

1. **A library of references and study material.** Import PDF books and get their illustrations with captions, surrounding text and chapters. Filter, tag, rate, translate and collect them.
2. **A workspace for studying.** A local vision model in [LM Studio](https://lmstudio.ai/) can describe and classify images, write chapter notes and translate pages. A reference board lets you lay images out side by side.
3. **A practice room.** Timed drawing sessions with references from your own library, a calendar, a weekly plan and history.

Your library stays on your computer. No cloud AI API is needed, and you can import and organize references without any model.

## Features

### 📚 Reference library

- **PDF import** by drag and drop or a file picker. Extracts raster and vector illustrations, captions, nearby text and the book's chapter structure.
- **Three import modes:** automatic (illustrations; scans as whole pages), illustrations only, or every page as a whole. An interrupted import can be resumed.
- **Filters:** book, domain and subject, topic, type, medium, difficulty, color, facial expression, tags, collections and favorites, plus text search across captions, descriptions and tags.
- **Sorting:** book order, newest, rating, favorites first, low confidence first, title.
- **Organizing:** collections, favorites, star ratings, your own tags and notes, "usable as reference" marks, multi-selection with Ctrl/Shift and bulk editing.
- **Inspector:** edit categories and descriptions by hand, see the palette and which book and page the picture came from. Your manual corrections are never overwritten by the model.
- **View:** masonry or grid layout, adjustable thumbnail size, light and dark themes.

<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/f4ecfc06-6374-4889-b5c8-da73ca95b034" />

### 🧲 Reference board

- Several named boards. Add images from the library, from the context menu or by drag and drop. Boards link to library images; files are not copied.
- Move, resize, bring to front or send to back, mirror, switch to black and white, show at original resolution.
- Text notes, auto-arrange, fit all, zoom and pan, a minimal mode without the toolbar, undo for removed items.

| Shortcut | Action |
|---|---|
| Mouse wheel, `+` / `−` | Zoom |
| Middle mouse button or `Space` + drag | Pan |
| `Ctrl+A` | Select all |
| `Ctrl+0` | Fit everything |
| `[` / `]` | Make selected images smaller / larger |
| `Delete` | Remove from the board |
| `Ctrl+Z` | Undo removal |

<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/4c33dcfa-6ee8-4baf-8683-6dcf5deed45d" />

### 🔁 Similar images and smart merge

- Background search for near-identical images using 64-bit visual fingerprints, with an adjustable threshold.
- The suggested original is picked automatically, and you review a preview before merging.
- Tags, collections, notes, translations, board placements and missing fields move to the image you keep.
- Files and full records of the merged duplicates are saved in `library/duplicate_archive/` for manual recovery.
- Merging works within one book; matches across books are shown for preview only.

<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/47c2b24e-66a0-4a7d-9910-25fde91b8e21" />

### 🧠 AI analysis and study notes

- A local vision model determines subject, topics, type, medium, difficulty, facial expressions, keywords and whether an image works as a reference.
- **Levels:** none (extract only), fast (categories), medium (adds a short description and a note from the book), full (detailed description and what to look at).
- Re-run only new images, only uncertain ones, only one domain, or everything.
- Palette, color or black-and-white, color temperature and lightness are calculated locally, without a model.
- **Study notes** by chapter, subject or topic: key points, common mistakes and self-check questions linked to pages and illustrations.
- Background task queue with progress, log and stop button.

<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/d76c827e-6372-43d4-9208-fd1c20ebd41d" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/7d213a34-c90d-43be-b9a3-772caad2b356" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/b077dda2-cbd0-4b4b-b11b-2fbdc383685f" />

### 🌐 Translation

- Translate PDF pages, card descriptions and notes into the language you type or pick.
- Pages with a text layer are translated as text. On scans and comics, text can be erased and the translation placed on the image.
- Text detection with EasyOCR, Tesseract or RapidOCR; without them, built-in block detection plus the vision model.
- Export a translated PDF or an HTML reader, and compare the original with the translation side by side.

<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/04438664-6239-4f79-a5ff-72c184817389" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/d2a83154-76d6-408d-9fd4-3c044689d970" />

> Recognition and translation quality depend on the model, OCR engine, language and source page. Complex backgrounds, vertical text and unusual speech bubbles may not be handled well.

### ✏️ Drawing practice

- Exercises for a chosen topic, a random topic or random references, with filters by **book** and **tag**.
- 30 seconds to 10 minutes per reference, 5 to 40 rounds.
- A minimal focus view with a timer: skip, stop, mirror, rotate by 90°, original size, light or dark theme.
- Calendar, history, scheduling for future dates and a one-click plan for the next 7 days.
- If references were deleted from the library, a planned exercise can be rebuilt.
- Activity monitor on Windows for Krita, Clip Studio Paint, Photoshop, PaintTool SAI, Blender, MediBang Paint, FireAlpaca or any other `.exe`.

<img width="729" height="997" alt="image" src="https://github.com/user-attachments/assets/8efe452d-84d8-48b3-a21f-acb206e2b29d" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/523a80bd-553f-4203-b90e-2a1b3a02a985" />

**About activity monitoring:** Prism Practice checks whether the selected editor is running, whether its window is in the foreground and whether there was recent system input. It is an estimate, not brush-stroke detection. The app does not capture the screen, read your canvas or files, or record keystrokes.

### 🖥️ Startup window, reports and updates

- **`PrismPractice.exe`** checks Python, creates the local environment, installs dependencies and opens the library in the same window. It shows progress and console output, lets you copy the log, retry or start without updating, and asks before recreating a damaged `.venv` (the old folder is renamed, not deleted).
- The `.exe` window asks before closing while an import, translation or practice session is running. Closing the window stops the local server.
- **HTML report:** `library/report.html`, a page with filters and a language switcher that opens in any browser. It shows the pictures from the library folder, so keep it there: the file alone does not include them. Fixes made in the report can be downloaded as `corrections.json` and applied with `import_book.py --apply-corrections`.
- **Update check:** looks for a new release on GitHub at most once a day and links to the download page. It never installs anything by itself and can be turned off.
- Interface in **English, Russian and Simplified Chinese**.

## Quick start

### Requirements

| Component | Requirement |
|---|---|
| OS | Windows 10/11 (main platform) |
| Python | 3.12 recommended; 3.12–3.14 supported |
| Architecture | x64 recommended, especially for OCR |
| For the `.exe` | Microsoft Edge WebView2 Runtime |
| For the `.bat` | Microsoft Edge or Google Chrome; otherwise a regular browser tab opens |

### Windows: `PrismPractice.exe`

1. Install **Python 3.12 x64** from [python.org](https://www.python.org/downloads/) and enable "Add Python to PATH".
2. Download the project ZIP (or clone the repository) into a folder you can write to.
3. Run **`build.bat`** once. It builds `PrismPractice.exe` in the same folder. Building needs Python 3.12 or 3.13 and an internet connection.
4. Run **`PrismPractice.exe`**. On first launch it creates `.venv` and installs the dependencies.

Keep the `.exe` inside the project folder. After updating the project, close the app and run `build.bat` again.

### Windows: without building the `.exe`

Run **`PrismPractice_old.bat`**. It uses the same `.venv` and opens the app in an Edge or Chrome app window.

### Manual launch, Linux and macOS

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Linux / macOS:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

On Linux and macOS the practice timer works, but drawing-app monitoring does not.

| `app.py` option | Meaning |
|---|---|
| `--library PATH` | Use another library folder |
| `--port N` | Server port (default 8765; another is chosen if busy) |
| `--browser-tab` | Open a regular browser tab |
| `--no-window` | Start the server only |

### Command line (optional)

Import and reports also work without the interface. Run from the project folder:

```bat
.\.venv\Scripts\python.exe import_book.py "book.pdf" --no-llm
.\.venv\Scripts\python.exe import_book.py "book.pdf" --pages 1-20 --text-lang en
.\.venv\Scripts\python.exe import_book.py --report --report-lang en
.\.venv\Scripts\python.exe import_book.py --apply-corrections corrections.json
```

See `import_book.py --help` for all options.

## AI and OCR setup

### LM Studio: analysis, notes and translation

1. Install [LM Studio](https://lmstudio.ai/).
2. Download a **vision model** (one that understands images).
3. Open the **Developer** tab and click **Start Server**.
4. In Prism Practice open **Settings → LM Studio**. The default address is `http://localhost:1234/v1`.
5. Click **Test** and select the loaded model.

For speed, enable parallel requests for the model in LM Studio and set the context length to 8192 or more. LM Studio is not needed for import without analysis or for manual library work.

### OCR: text on scanned pages (optional)

Start Prism Practice once so that `.venv` exists, then open CMD in the project folder:

```bat
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install easyocr rapidocr onnxruntime pytesseract
```

Restart the app and open **Settings → OCR & fonts → Recheck OCR now**. OCR engines may download their models on first use.

**Tesseract is installed separately.** `pytesseract` is only a Python wrapper. Install Tesseract-OCR for Windows (UB Mannheim build) with the languages you need, or unpack a portable copy into `tools/Tesseract-OCR/` inside the project.

> Python 3.12 is recommended for EasyOCR. If installation fails, check the Python version and make sure you use the project's `.venv`, not the system `pip`.

## Data, backups and privacy

Your library is stored in `library/`:

```text
library/
├── library.db          # SQLite: books, cards, tags, boards, tasks, practice history
├── images/             # extracted illustrations
├── thumbs/             # thumbnails
├── pages/              # rendered pages
├── translated/         # pages with translated text
├── translations/       # translated reading materials
├── notes/              # Markdown notes
├── pdfs/               # PDFs added by drag and drop
├── duplicate_archive/  # merged duplicates
├── report.html         # exported report
└── settings.json
```

Folders appear as you use the features. Window data is kept in `library/.webview/` (`.exe`) and `library/.browser/` (app window), and `launcher.log` / `server.log` are written to the program folder.

**Back up `library/` before updating or moving the project.** A PDF selected with the file picker stays in its original place and only its path is saved, so keep those files too.

What leaves your computer:

- The app's server listens on `127.0.0.1` only.
- Images and text for AI tasks go to the LM Studio address from the settings. If that is a remote server, they are processed there.
- The update check contacts GitHub. You can turn it off in **Settings → System**.
- Installing dependencies and OCR models downloads files from the internet.

## Project structure

```text
Prism Practice/
├── build.bat               # builds PrismPractice.exe
├── PrismPractice_old.bat   # launch without the .exe
├── launcher.py             # startup window
├── launcher_core.py        # Python, .venv, dependencies, server start
├── app.py                  # application entry point
├── server.py               # local HTTP API
├── import_book.py          # PDF import and command line
├── analyzer.py, prompts.py, taxonomy.py   # AI analysis
├── lmstudio_client.py      # LM Studio API client
├── translate.py, pageimage.py, langs.py   # translation and OCR
├── notes.py                # study notes
├── practice.py             # exercises, calendar, activity monitor
├── reference_board.py      # reference boards
├── duplicate_search.py, duplicate_jobs.py # similar images
├── library_db.py           # SQLite
├── report.py               # HTML report
├── update_checker.py       # GitHub release check
├── ui/                     # HTML, CSS, JavaScript
├── tests/                  # tests
└── about.py                # project information
```

## Development and tests

The interface is plain HTML, CSS and JavaScript with no build step; Node.js is not needed.

```bat
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -m pytest
```

On Linux / macOS use `.venv/bin/python`.

## Third-party components

Prism Practice is built with these open-source projects. Each keeps its own license.

| Project | Used for | License |
|---|---|---|
| [pdfplumber](https://github.com/jsvine/pdfplumber) | PDF text and layout | MIT |
| [pdfminer.six](https://github.com/pdfminer/pdfminer.six) | PDF parsing (used by pdfplumber) | MIT |
| [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) (includes PDFium) | Page rendering | BSD-3-Clause / Apache-2.0 and others |
| [Pillow](https://github.com/python-pillow/Pillow) | Image processing | MIT-CMU |
| [Requests](https://github.com/psf/requests) | Requests to LM Studio | Apache-2.0 |
| [NumPy](https://github.com/numpy/numpy) | Arrays, text block detection | BSD-3-Clause and others |
| [Lucide](https://github.com/lucide-icons/lucide) | Interface icons in `ui/icons.js` (in whole or in part) | ISC; some icons MIT (Feather). See [notices](THIRD_PARTY_NOTICES.md) |
| [pywebview](https://github.com/r0x0r/pywebview) | Window of the `.exe` | BSD-3-Clause |
| [PyInstaller](https://github.com/pyinstaller/pyinstaller) | Building the `.exe` | GPL-2.0 with bootloader exception |

Optional, installed by you: [EasyOCR](https://github.com/JaidedAI/EasyOCR) (Apache-2.0), [RapidOCR](https://github.com/RapidAI/RapidOCR) (Apache-2.0), [ONNX Runtime](https://github.com/microsoft/onnxruntime) (MIT), [pytesseract](https://github.com/madmaze/pytesseract) (Apache-2.0), [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) (Apache-2.0).

For development only: pytest, pytest-cov, ReportLab, html5lib, Playwright.

LM Studio, AI models and the WebView2 Runtime are separate products and are not part of this repository.

## FAQ

<details>
<summary><strong>Which file do I run?</strong></summary>

`PrismPractice.exe` (build it once with `build.bat`). `PrismPractice_old.bat` is the alternative if you don't want the `.exe`.
</details>

<details>
<summary><strong>Can I use Prism Practice without LM Studio?</strong></summary>

Yes. Import, browsing, tags, boards, similar-image search and practice work without it. AI tagging, notes and AI translation need a model.
</details>

<details>
<summary><strong>Can I import separate pictures?</strong></summary>

Not at the moment. Books are imported from PDF files.
</details>

<details>
<summary><strong>Why can't the app find my OCR engine?</strong></summary>

It uses its own `.venv`. Install OCR packages with `.\.venv\Scripts\python.exe -m pip install ...` from the project folder, then recheck in Settings. Tesseract also needs `tesseract.exe`.
</details>

<details>
<summary><strong>Where are my books and notes?</strong></summary>

In `library/` next to the application. PDFs chosen with the file picker stay where they were.
</details>

<details>
<summary><strong>Does it record my screen while I draw?</strong></summary>

No. The tracker only checks the selected process, the foreground window and system idle time.
</details>

## Limitations

- Only PDF files can be imported.
- AI results depend on the model and the available RAM/VRAM.
- OCR needs separately installed engines and language data.
- Replaced text can be visible on complex backgrounds.
- Drawing-app monitoring works on Windows only.
- The project is developed and tested mainly on Windows.
- Books, references, OCR models and AI model weights are not included.

## Credits

- **Logic development and testing:** Hara
- **Development and code:** ChatGPT and Claude Code

## Contributing

Bug reports, ideas, documentation and code are all welcome.

- [Report a bug](https://github.com/rambaeharambae/Prism-Practice-Reference-Library/issues/new?template=bug_report.md)
- [Suggest a feature](https://github.com/rambaeharambae/Prism-Practice-Reference-Library/issues/new?template=feature_request.md)
- [Ask a question](https://github.com/rambaeharambae/Prism-Practice-Reference-Library/issues/new?template=question.md)
- To contribute code, read the [Contributing Guide](CONTRIBUTING.md) and open a Pull Request.

Please check existing issues first, and remove personal information, private file paths, API keys and document contents from logs and screenshots. By contributing, you agree that your contributions may be distributed under the project's [MIT License](LICENSE).

## License

Prism Practice is distributed under the **MIT License**, see [`LICENSE`](LICENSE). The software is provided "as is", without warranty of any kind. Third-party libraries and models remain subject to their own licenses.

---

<div align="center">

**Prism Practice** · I've vibecoded; now it's up to you to test it.

</div>
