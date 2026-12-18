<div align="center">

# Prism Practice

### A visual reference library and a focused space for drawing practice

Collect material from PDF books, organize visual references, explore them with a local AI model, and turn drawing practice into a structured routine.

![Python](https://img.shields.io/badge/Python-3.12%E2%80%933.14-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows--first-0078D6?logo=windows&logoColor=white)
![Interface](https://img.shields.io/badge/Interface-RU%20%7C%20EN%20%7C%20中文-7952B3)
![Storage](https://img.shields.io/badge/Storage-Local%20%7C%20SQLite-2E8B57)
![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

[Features](#features) · [Installation](#installation) · [AI-and-ocr-setup](#ai-and-ocr-setup) · [Drawing-practice](#%EF%B8%8F-drawing-practice) · [FAQ](#faq)

**Language:** [Русский](README.ru.md) ·
English ·
[简体中文](README.zh-CN.md)

</div>

---

## What is Prism Practice?

**Prism Practice** is a desktop application for artists, illustrators, and anyone learning visual art. It brings two workflows together:

1. **Reference and learning-material management.** Import PDF books and extract illustrations, captions, text, and chapter structure. Classify material by topic and subject, add tags and notes, translate content, and create collections. With a local vision model connected through LM Studio, Prism Practice can analyze images: detect the subject, topics, technique, difficulty, and suitability as a reference; identify additional objects, emotions, keywords, and notes on what to pay attention to when drawing; analyze palette, color temperature, lightness, and chroma; and find similar or duplicate images. You can also correct automatic tagging manually.
2. **Structured drawing practice.** Create exercises from selected topics or random references, draw in timed sessions, plan future exercises, organize practice with a timer and calendar, choose references, and track your history.

Your library is stored locally. For AI-powered analysis and translation, Prism Practice can connect to a vision model through [LM Studio](https://lmstudio.ai/). No cloud AI API is required by default. Importing and manually organizing references also works without a connected model.

## Features

### 📚 Reference library

- Import PDF books and standalone images.
- Extract illustrations from PDF pages into a local library.
- AI-assisted image tagging: subjects, topics, attributes, and descriptions, depending on the selected analysis mode and model capabilities.
- Search, filtering, sorting, collections, favorites, and custom tags.
- Manually edit categories and descriptions.
- Keep source context such as book and page information alongside references.
- Similar images detection & smart merge.

<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/f4ecfc06-6374-4889-b5c8-da73ca95b034" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/2c8d272d-32e5-4806-aa4f-0093baf0091c" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/47c2b24e-66a0-4a7d-9910-25fde91b8e21" />

### 🧠 Analysis and learning

- Analyze images with a local vision model through LM Studio.
- Multiple analysis levels, from quick categorization to more detailed descriptions.
- Generate chapter- and topic-based notes with key ideas, common mistakes, and self-check questions.
- Background task queue with progress, logs, cancellation, and resumable processing.
- UI and task-log localization in **Russian, English, and Chinese**.

<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/d76c827e-6372-43d4-9208-fd1c20ebd41d" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/7d213a34-c90d-43be-b9a3-772caad2b356" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/b077dda2-cbd0-4b4b-b11b-2fbdc383685f" />

### 🌐 Page and card translation

- Translate reference-card descriptions and notes.
- Translate PDF pages, including scans and image-based text.
- Extract selectable PDF text when available; use optional OCR engines for scanned pages.
- Create translated pages with text placed over the original image, and export results to PDF for in-app reading.
- Compare original and translated pages side by side.

<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/04438664-6239-4f79-a5ff-72c184817389" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/d2a83154-76d6-408d-9fd4-3c044689d970" />


> Recognition and translation quality depend on the selected model, OCR engine, language, and source-page quality. Complex backgrounds, vertical text, and unusual callouts may not be handled perfectly.

### ✏️ Drawing practice

- Exercises for a selected topic, a random available topic, or random references.
- Filter references by **book** and **tag**.
- Configure round duration and number of rounds.
- Minimal full-screen practice view with a timer, skip and stop controls, and light/dark themes.
- Flip and rotate references; use **1:1** to view the original pixel dimensions.
- Calendar, completed-session history, and future scheduling.
- Generate a seven-day practice plan.
- Monitor activity in a selected drawing application on Windows.

<img width="729" height="997" alt="image" src="https://github.com/user-attachments/assets/8efe452d-84d8-48b3-a21f-acb206e2b29d" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/523a80bd-553f-4203-b90e-2a1b3a02a985" />

**About activity monitoring:** Prism Practice checks whether the selected editor process is running, whether its window is in the foreground, and whether there has been recent system input. This is an approximate activity indicator, not brush-stroke detection. The app does not capture the screen, inspect the canvas or files, or record keystrokes.

### 🗂️ Local data and reports

- SQLite database for the library and practice history.
- Images, translations, PDFs, and notes stored in `library/`.
- Generate an HTML report of the reference library.

## Installation

### Requirements

| Component | Requirement |
|---|---|
| OS | Windows 10/11 — recommended platform |
| Python | Python 3.12 recommended; the launcher also checks for 3.13 and 3.14 |
| Architecture | Windows x64 recommended, especially for OCR |
| Browser | Microsoft Edge or Google Chrome; otherwise the app opens in a regular browser tab |

### Windows — quick start

1. Install **Python 3.12 x64** from [python.org](https://www.python.org/downloads/). Enable the option to add Python to `PATH`.
2. Download the project ZIP or clone the repository and extract it to a writable folder.
3. Double-click **`PrismPractice.bat`**.
4. On first launch, the batch file creates a local `.venv` environment and installs the base dependencies from `requirements.txt`.
5. The app opens in an Edge/Chrome app window or a regular browser tab.

Use `PrismPractice.bat` for subsequent launches. The app and OCR checks use the Python interpreter inside the project's `.venv`.

### Manual Windows installation

Run these commands from the project root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

### Linux / macOS

The app can be launched manually from source. The practice timer is available, but Windows drawing-app monitoring is not supported.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

## AI and OCR setup

### LM Studio — analysis, notes, and translation

1. Install [LM Studio](https://lmstudio.ai/).
2. Download a compatible **vision model** that can analyze images.
3. Open the **Developer** tab and click **Start Server**.
4. In Prism Practice, open **Settings → LM Studio**. The default endpoint is `http://localhost:1234/v1`.
5. Click **Test** and select the loaded model.

An embedding model can also be configured for semantic search. LM Studio is not required for basic import or manual library management.

### OCR — text recognition on scanned pages

OCR engines are optional and installed separately. First run `PrismPractice.bat` once to create `.venv`. Then open CMD in the project root and run:

```bat
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install easyocr rapidocr onnxruntime pytesseract
```

Restart Prism Practice and open **Settings → OCR & Fonts → Recheck OCR now**.

**Tesseract requires a separate installation.** `pytesseract` is a Python wrapper, not the OCR engine itself. Install Tesseract-OCR for Windows and select the language data you need. A portable installation can also be placed in `tools/Tesseract-OCR/` next to the project.

> Python 3.12 is recommended for EasyOCR. If OCR packages fail to install, check your Python version and make sure you are using the project's `.venv`, not the system-wide `pip`.

## Data, backups, and privacy

All user data is stored in `library/`:

```text
library/
├── library.db       # SQLite: books, cards, tags, tasks, history
├── images/          # extracted images
├── translated/      # translated pages and related assets
├── translations/    # translations and reading materials
├── notes/           # Markdown notes
├── pdfs/            # files copied into the library during import
└── settings.json    # application settings
```

**Back up `library/` before updating or moving the project.** To move to another computer, close the app, copy the library folder, and point the app to it on the new machine.

AI requests are sent to the LM Studio endpoint configured in settings. When using a remote server, remember that images and text sent to the model leave your computer and are processed by that server.

## Project structure

```text
Prism Practice/
├── app.py                 # application launcher and local server
├── server.py              # HTTP API and UI-to-Python bridge
├── import_book.py         # PDF import and processing
├── library_db.py          # SQLite and library operations
├── analyzer.py             # AI image analysis
├── translate.py            # page and card translation
├── notes.py                # note generation and management
├── practice.py             # exercises, calendar, and activity tracker
├── lmstudio_client.py      # LM Studio-compatible API client
├── log_i18n.py             # task-log localization
├── ui/                     # HTML, CSS, and JavaScript frontend
├── tests/                  # regression tests
├── requirements.txt        # required Python packages
├── PrismPractice.bat       # Windows launcher
└── about.py                # developer and project information
```

## Development and tests

Base dependencies:

- `pdfplumber` — PDF text and structure extraction.
- `pypdfium2` — PDF page rendering.
- `Pillow` — image processing.
- `requests` — HTTP requests to LM Studio.
- `numpy` — array operations and image processing.

The frontend uses plain HTML/CSS/JavaScript and does not require a separate build step. Node.js is not needed to run the application.

Run the tests:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

On Windows:

```bat
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## FAQ

<details>
<summary><strong>Can I use Prism Practice without LM Studio?</strong></summary>

Yes. You can import materials, browse the library, manage tags, and organize references manually. AI tagging, note generation, and AI translation require a connected model.
</details>

<details>
<summary><strong>Why can't the app find my installed OCR engine?</strong></summary>

Prism Practice uses its own `.venv`. Install OCR packages with `\.venv\Scripts\python.exe -m pip install ...` from the project root, then use the OCR check in Settings. Tesseract also requires the `tesseract.exe` executable.
</details>

<details>
<summary><strong>Where are my books and notes stored?</strong></summary>

In the `library/` folder next to the application. PDFs selected through the file picker may remain in their original location; the app stores their paths.
</details>

<details>
<summary><strong>Does Prism Practice record my screen while I draw?</strong></summary>

No. On Windows, the tracker checks the selected process, foreground-window status, and system idle time. It does not take screenshots, read the canvas, or record keystrokes.
</details>

## Limitations

- AI analysis and translation depend on model quality and available RAM/VRAM.
- OCR requires a separate engine installation and language data.
- Text replacement on complex image textures may be visible.
- Drawing-app activity monitoring is implemented for Windows; other operating systems provide the timer only.
- PDF books, user references, OCR models, and AI model weights are not included in this repository.

## Credits

- **Logic development and testing:** Hara
- **Development and code:** ChatGPT and Claude Code

##  Contributing

Contributions are welcome! Whether you want to report a bug, suggest a new feature, improve documentation, or contribute code — every bit of help is appreciated.

There are several ways to contribute:

- **Report a bug** — Found something broken? [Open a Bug Report](https://github.com/rambaeharambae/Prism-Practice-Reference-Library/issues/new?template=bug_report.md).
- **Suggest a feature** — Have an idea that could make Prism Practice better? [Submit a Feature Request](https://github.com/rambaeharambae/Prism-Practice-Reference-Library/issues/new?template=feature_request.md).
- **Ask a question** — Need help with installation or something else? [Open a Question](https://github.com/rambaeharambae/Prism-Practice-Reference-Library/issues/new?template=question.md).
- **Contribute code** — Want to improve the project? Check out the [Contributing Guide](CONTRIBUTING.md) and submit a Pull Request.

Before opening a new issue, please check the existing ones to avoid duplicates.
Please remove personal information, private file paths, API keys, and private document contents from logs and screenshots before sharing them.
By contributing, you agree that your contributions may be distributed under the project's [MIT License](LICENSE).

Thanks in advance, I'll try to keep up with the project on my own (exploiting free usage of Claude Code and ChatGPT) and provide new functionality over a time.

## License

Prism Practice is distributed under the **MIT License**. See [`LICENSE`](LICENSE) for the full license text.

The MIT License permits use, copying, modification, merging, publication, distribution, sublicensing, and sale of copies, provided that the copyright and permission notice are included. The software is provided "as is", without warranty of any kind. Third-party libraries and models remain subject to their own licenses.

---

<div align="center">

**Prism Practice** · I've vibecoded; now it's up to you to test it.

</div>
