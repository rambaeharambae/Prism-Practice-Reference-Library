# Contributing to Prism Practice

Thanks for your interest in contributing! Prism Practice is an open-source tool for collecting visual references, working with PDF books, and building a regular drawing-practice routine. Contributions of all kinds are welcome: bug reports, feature ideas, documentation, translations, tests, and code.

## Before you start

- Check the [existing Issues](https://github.com/rambaeharambae/Prism-Practice-Reference-Library/issues) to see whether the problem or idea has already been reported.
- For a larger change, open an issue first so the approach can be discussed before implementation.
- For small fixes (typos, documentation corrections, obvious bugs), you can usually open a pull request directly.

Please keep discussions respectful and constructive.

## Reporting bugs and requesting features

Use the GitHub issue templates:

- **Bug report** for crashes, incorrect results, broken UI, or import, translation, OCR, and practice-mode problems.
- **Feature request** for new functionality or changes to existing behavior.
- **Question / support** for installation and usage questions.

Include reproducible steps and relevant logs. Remove private information before posting: usernames, personal file paths, email addresses, API keys, private server addresses, and private PDF or image contents.

## Development setup

Prism Practice is primarily developed and tested on Windows. Python 3.12 is recommended.

1. Install Python 3.12 (64-bit on Windows).
2. Clone the repository:

   ```bash
   git clone https://github.com/rambaeharambae/Prism-Practice-Reference-Library.git
   cd Prism-Practice-Reference-Library
   ```

3. Create a virtual environment and install dependencies.

   **Windows (CMD):**

   ```bat
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install --upgrade pip
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

   **Linux / macOS:**

   ```bash
   python3 -m venv .venv
   .venv/bin/python -m pip install --upgrade pip
   .venv/bin/python -m pip install -r requirements.txt
   ```

4. Start the application with `PrismPractice.bat` on Windows, or use the documented application entry point for your platform.

Some optional features need extra software:

- **AI analysis and translation:** LM Studio with a compatible vision model and its local API server.
- **OCR:** optional OCR engines installed separately. Tesseract also requires the Tesseract application; installing `pytesseract` alone is not enough.

Keep optional dependencies optional unless the change specifically requires them.

## Making changes

- Keep pull requests focused. One pull request should ideally address one issue or one closely related group of changes.
- Follow the existing project structure and coding style.
- Prefer clear names and straightforward logic.
- Handle errors explicitly and provide actionable messages.
- Do not silently discard user data or overwrite a user's library.
- Preserve compatibility with existing libraries and settings where reasonably possible.
- If a database migration is needed, include a safe migration path and tests.
- Discuss new network calls or external services before adding them, including their privacy and offline implications.
- Never commit generated files, personal libraries, imported PDFs, reference images, databases, virtual environments, model weights, credentials, or secrets.

## UI and localization

User-facing text should be localized consistently in Russian, English, and Simplified Chinese.

- Add or update all corresponding translation entries when adding UI text.
- Localize task logs using the existing log-localization approach.
- Keep technical identifiers, file paths, model names, and useful exception details intact.
- Check that longer translations do not break the UI.

## Drawing-practice features

Changes to practice sessions should consider:

- accurate timer behavior and safe session completion;
- correct handling of scheduled dates and time zones;
- reference filtering by topic, tag, and source book;
- the user's ability to stop or skip a session;
- honest activity-monitoring behavior (activity monitoring is an estimate, not proof that someone is drawing).

## Tests

Run the test suite before opening a pull request.

**Windows:**

```bat
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

**Linux / macOS:**

```bash
.venv/bin/python -m unittest discover -s tests -v
```

If you change frontend JavaScript, check its syntax and test the affected UI flow. If you cannot run a test, say so in the pull request and explain why.

For bug fixes, add a regression test when practical. For database changes, test both a fresh database and migration from an existing database.

## Opening a pull request

1. Create a branch from the current `main` branch.
2. Make your changes and add or update tests and documentation.
3. Run the relevant tests.
4. Review `git diff` and `git status`. Make sure no private library data or local configuration is included.
5. Push your branch and open a pull request.

In the PR description, explain what changed and why, link the related issue (for example, `Fixes #123`), describe how it was tested, and mention any database migrations, new dependencies, or configuration changes. Screenshots are helpful for UI changes.

A maintainer may ask for changes before merging. Thanks for being patient and collaborative.

## Dependencies and licensing

Keep dependencies to a minimum. Explain why a new dependency is needed and whether it is required or optional. Check that its license is compatible with the project.

By submitting a contribution, you agree that it may be distributed under the project's MIT License. You retain copyright in your contribution; the project receives permission to use, modify, and redistribute it under that license.

Co-Authored-By: Claude <noreply@anthropic.com>
