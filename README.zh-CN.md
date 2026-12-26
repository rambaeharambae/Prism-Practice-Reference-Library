<div align="center">

# Prism Practice

### 一个整理绘画参考图、也能安排日常练习的小工具

把 PDF 绘画教材变成可以搜索的参考图库，用本地 AI 帮忙分析和翻译，再按计划稳定地练起来。

![Python](https://img.shields.io/badge/Python-3.12%E2%80%933.14-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows--first-0078D6?logo=windows&logoColor=white)
![Interface](https://img.shields.io/badge/Interface-RU%20%7C%20EN%20%7C%20中文-7952B3)
![Storage](https://img.shields.io/badge/Storage-Local%20%7C%20SQLite-2E8B57)
![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

[功能一览](#功能一览) · [快速开始](#快速开始) · [AI 和 OCR 设置](#ai-和-ocr-设置) · [数据和隐私](#数据备份和隐私) · [使用的第三方项目](#使用的第三方项目) · [常见问题](#常见问题)

**语言：** [Русский](README.ru.md) · [English](README.md) · 简体中文

</div>

---

## Prism Practice 是什么？

Prism Practice 是一个给画画的人用的桌面工具，适合插画师、概念设计师，也适合正在学习绘画的朋友。它把三件事放在一起：

1. **参考图和学习资料库：** 导入 PDF 书籍，得到带图注、上下文文字和章节信息的插图。可以筛选、打标签、评分、翻译、建收藏集。
2. **学习用的工作区：** [LM Studio](https://lmstudio.ai/) 里的本地视觉模型可以描述和分类图片、按章节写笔记、翻译页面；参考图板可以把图片摆在一起对照着看。
3. **练习室：** 用自己图库里的参考图做限时练习，还有日历、周计划和练习记录。

资料都保存在你自己的电脑上。不需要云端 AI API，不连接模型也可以导入和整理参考图。

## 功能一览

### 📚 参考图库

- **导入 PDF：** 拖放或用文件选择器。会提取位图和矢量插图、图注、附近的文字以及章节结构。
- **三种导入模式：** 自动（插图，扫描件按页）、仅插图、每页整页。中断的导入可以继续。
- **筛选：** 书籍、领域和主体、主题、类型、表现媒介、难度、颜色、面部表情、标签、收藏集和收藏；还能搜索图注、描述和标签。
- **排序：** 按书中顺序、最新、评分、收藏优先、低置信度优先、标题。
- **整理：** 收藏集、收藏、星级评分、自定义标签和笔记、“可作参考”标记，按住 Ctrl/Shift 多选后批量修改。
- **属性面板：** 手动修改分类和描述、查看配色、查看原书和页码。你手动改过的内容不会被模型覆盖。
- **显示：** 瀑布流或网格布局、缩略图大小可调、深色/浅色主题。

<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/f4ecfc06-6374-4889-b5c8-da73ca95b034" />

### 🧲 参考图板

- 可以建多个图板。从图库、右键菜单或直接拖放添加图片。图板只引用图库里的图片，不复制文件。
- 移动、缩放、置顶/置底、水平翻转、黑白显示、按原始分辨率显示。
- 文字便签、自动排列、适应全部、缩放和平移画布、隐藏工具栏的极简模式、撤销删除。

| 快捷键 | 作用 |
|---|---|
| 鼠标滚轮、`+` / `−` | 缩放 |
| 鼠标中键或 `空格` + 拖动 | 平移画布 |
| `Ctrl+A` | 全选 |
| `Ctrl+0` | 适应全部 |
| `[` / `]` | 缩小 / 放大选中的图片 |
| `Delete` | 从图板移除 |
| `Ctrl+Z` | 撤销删除 |

<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/4c33dcfa-6ee8-4baf-8683-6dcf5deed45d" />

### 🔁 相似图片和智能合并

- 用 64 位图像指纹在后台查找几乎一样的图片，阈值可以调节。
- 自动推荐要保留的原图，合并前可以先预览。
- 标签、收藏集、笔记、译文、图板上的位置和原图缺少的字段会转到保留的图片上。
- 被合并的重复图片文件和完整记录保存在 `library/duplicate_archive/`，需要时可以手动找回。
- 只能在同一本书内合并；不同书之间的相似结果仅供查看。

<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/47c2b24e-66a0-4a7d-9910-25fde91b8e21" />

### 🧠 AI 分析和学习笔记

- 本地视觉模型识别主体、主题、类型、表现媒介、难度、面部表情、关键词，以及图片适不适合当参考。
- **分析级别：** 不分析（只提取）、快速（仅分类）、中等（加上简短描述和书中要点）、完整（详细描述和观察重点）。
- 可以只分析新图片、只重做置信度低的、只处理某个领域，或者全部重做。
- 配色、彩色/黑白、色温和明度在本地直接计算，不需要模型。
- 按章节、主体或主题生成 **学习笔记**：重点、常见错误和自查问题，并链接到页码和插图。
- 后台任务队列：有进度、日志和停止按钮。

<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/d76c827e-6372-43d4-9208-fd1c20ebd41d" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/7d213a34-c90d-43be-b9a3-772caad2b356" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/b077dda2-cbd0-4b4b-b11b-2fbdc383685f" />

### 🌐 翻译

- 把 PDF 页面、卡片描述和笔记翻译成你选择或输入的语言。
- 有文本层的页面按文本翻译；扫描件和漫画可以擦掉原文，把译文写回图片上。
- 用 EasyOCR、Tesseract 或 RapidOCR 识别文字；没装的话，使用内置的文字块检测加视觉模型。
- 导出翻译后的 PDF 或 HTML 阅读版，支持原文和译文并排对照。

<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/04438664-6239-4f79-a5ff-72c184817389" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/d2a83154-76d6-408d-9fd4-3c044689d970" />

> 识别和翻译效果会受到模型、OCR 引擎、语言和原始页面清晰度影响。复杂背景、竖排文字或装饰性标注不一定能处理得很准确。

### ✏️ 绘画练习

- 按指定主题、随机主题或随机参考图生成练习，可以按 **书籍** 和 **标签** 筛选。
- 每张参考 30 秒到 10 分钟，5 到 40 轮。
- 专注模式只留必要内容和计时器：跳过、结束、水平翻转、旋转 90°、原始尺寸、深色/浅色主题。
- 日历、练习记录、安排到以后的日期，一键生成未来 7 天的计划。
- 如果参考图从图库里删掉了，计划中的练习可以重新生成参考图组。
- Windows 上可以监测 Krita、Clip Studio Paint、Photoshop、PaintTool SAI、Blender、MediBang Paint、FireAlpaca 或其他任意 `.exe` 的活动。

<img width="729" height="997" alt="image" src="https://github.com/user-attachments/assets/8efe452d-84d8-48b3-a21f-acb206e2b29d" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/523a80bd-553f-4203-b90e-2a1b3a02a985" />

**关于绘画活动监测：** Prism Practice 会检查指定绘画软件是否在运行、它的窗口是否在最前面，以及系统最近是否有输入。这只是一个大致的指标，并不能识别你有没有真正画出笔触。程序不会截图、读取画布或文件内容，也不会记录键盘输入。

### 🖥️ 启动窗口、报告和更新

- **`PrismPractice.exe`** 会检查 Python、创建本地环境、安装依赖，然后在同一个窗口里打开图库。启动时显示进度和控制台输出，可以复制日志、重试或跳过更新直接启动；如果 `.venv` 损坏，会先征求同意再重建（旧文件夹只改名，不删除）。
- 导入、翻译或练习进行中时，`.exe` 窗口在关闭前会先询问。关闭窗口后本地服务器也会停止。
- **HTML 报告：** `library/report.html` 是一个带筛选和语言切换的页面，任何浏览器都能打开。页面里的图片从图库文件夹读取，所以请把它留在原处：单独发送这个文件不会带上图片。在报告里做的修正可以下载为 `corrections.json`，再用 `import_book.py --apply-corrections` 应用。
- **检查更新：** 每天最多一次到 GitHub 查看有没有新版本，并给出下载页面链接。不会自动安装，可以关闭。
- 界面支持 **中文、英文和俄文**。

## 快速开始

### 系统要求

| 项目 | 要求 |
| --- | --- |
| 操作系统 | Windows 10/11（主要平台） |
| Python | 推荐 3.12；支持 3.12–3.14 |
| 系统架构 | 推荐 x64，尤其是需要 OCR 时 |
| 使用 `.exe` | 需要 Microsoft Edge WebView2 Runtime |
| 使用 `.bat` | Microsoft Edge 或 Google Chrome；没有的话会在普通浏览器标签页中打开 |

### Windows：使用 `PrismPractice.exe`

1. 从 [Python 官网](https://www.python.org/downloads/) 安装 **Python 3.12 x64**，安装时勾选“Add Python to PATH”。
2. 下载项目 ZIP（或用 Git 克隆），放到一个有写入权限的文件夹。
3. 运行一次 **`build.bat`**，它会在同一文件夹里生成 `PrismPractice.exe`。生成时需要 Python 3.12 或 3.13 以及网络连接。
4. 运行 **`PrismPractice.exe`**。第一次启动会创建 `.venv` 并安装依赖。

请把 `.exe` 留在项目文件夹里。更新项目后，先关闭程序，再运行一次 `build.bat`。

### Windows：不生成 `.exe`

运行 **`PrismPractice_old.bat`**。它使用同一个 `.venv`，并在 Edge 或 Chrome 的应用窗口中打开程序。

### 手动启动、Linux 和 macOS

Windows（PowerShell）：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Linux / macOS：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

在 Linux 和 macOS 上可以使用练习计时器，但不支持绘画软件活动监测。

| `app.py` 参数 | 说明 |
|---|---|
| `--library 路径` | 使用其他图库文件夹 |
| `--port N` | 服务器端口（默认 8765，被占用时自动换一个） |
| `--browser-tab` | 在普通浏览器标签页中打开 |
| `--no-window` | 只启动服务器 |

### 命令行（可选）

不打开界面也能导入和生成报告。请在项目文件夹中运行：

```bat
.\.venv\Scripts\python.exe import_book.py "book.pdf" --no-llm
.\.venv\Scripts\python.exe import_book.py "book.pdf" --pages 1-20 --text-lang zh
.\.venv\Scripts\python.exe import_book.py --report --report-lang zh
.\.venv\Scripts\python.exe import_book.py --apply-corrections corrections.json
```

全部参数见 `import_book.py --help`。

## AI 和 OCR 设置

### LM Studio：图片分析、笔记和翻译

1. 安装 [LM Studio](https://lmstudio.ai/)。
2. 下载一个支持图片理解的 **视觉模型**。
3. 打开 Developer 页面，点击 **Start Server**。
4. 在 Prism Practice 中打开 **设置 → LM Studio**。默认地址是 `http://localhost:1234/v1`。
5. 点击 **测试连接**，然后选择已经加载的模型。

想快一点的话，可以在 LM Studio 里为模型开启并行请求，并把 Context Length 设为 8192 或更大。只导入不分析、手动整理图库时不需要 LM Studio。

### OCR：识别扫描页面里的文字（可选）

先启动一次 Prism Practice，让它创建 `.venv`，然后在项目文件夹里打开 CMD：

```bat
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install easyocr rapidocr onnxruntime pytesseract
```

重启程序后打开 **设置 → OCR 与字体 → 立即重新检测 OCR**。OCR 引擎第一次使用时可能会下载模型。

**Tesseract 需要另外安装。** `pytesseract` 只是 Python 接口。请安装 Windows 版 Tesseract-OCR（UB Mannheim 版本）并选好语言数据，或者把便携版解压到项目里的 `tools/Tesseract-OCR/`。

> EasyOCR 推荐使用 Python 3.12。如果安装失败，请检查 Python 版本，并确认使用的是项目自己的 `.venv`，而不是系统全局的 `pip`。

## 数据、备份和隐私

图库保存在 `library/` 文件夹中：

```text
library/
├── library.db          # SQLite：书籍、卡片、标签、图板、任务、练习记录
├── images/             # 提取出来的插图
├── thumbs/             # 缩略图
├── pages/              # 渲染出的页面
├── translated/         # 写入译文的页面
├── translations/       # 翻译后的阅读资料
├── notes/              # Markdown 笔记
├── pdfs/               # 拖放添加的 PDF
├── duplicate_archive/  # 合并掉的重复图片
├── report.html         # 导出的报告
└── settings.json
```

这些文件夹会在用到对应功能时出现。窗口数据放在 `library/.webview/`（`.exe`）和 `library/.browser/`（应用窗口）中，`launcher.log` 和 `server.log` 写在程序文件夹中。

**更新程序或换电脑之前，请先备份 `library/`。** 用文件选择器选的 PDF 会留在原来的位置，程序只记录路径，这些文件也请一起保存好。

哪些内容会离开你的电脑：

- 程序的服务器只监听 `127.0.0.1`。
- AI 任务用到的图片和文字会发送到设置中填写的 LM Studio 地址；如果是远程服务器，就在那台服务器上处理。
- 检查更新时会访问 GitHub，可以在 **设置 → 系统** 中关闭。
- 安装依赖和 OCR 模型时需要从网上下载文件。

## 项目结构

```text
Prism Practice/
├── build.bat               # 生成 PrismPractice.exe
├── PrismPractice_old.bat   # 不用 .exe 的启动方式
├── launcher.py             # 启动窗口
├── launcher_core.py        # Python、.venv、依赖、启动服务器
├── app.py                  # 程序入口
├── server.py               # 本地 HTTP API
├── import_book.py          # PDF 导入和命令行
├── analyzer.py, prompts.py, taxonomy.py   # AI 分析
├── lmstudio_client.py      # LM Studio API 客户端
├── translate.py, pageimage.py, langs.py   # 翻译和 OCR
├── notes.py                # 学习笔记
├── practice.py             # 练习、日历、活动监测
├── reference_board.py      # 参考图板
├── duplicate_search.py, duplicate_jobs.py # 相似图片
├── library_db.py           # SQLite
├── report.py               # HTML 报告
├── update_checker.py       # 检查 GitHub 新版本
├── ui/                     # HTML、CSS、JavaScript
├── tests/                  # 测试
└── about.py                # 项目信息
```

## 开发和测试

界面用原生 HTML、CSS 和 JavaScript 编写，不需要构建，也不需要 Node.js。

```bat
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -m pytest
```

Linux / macOS 请使用 `.venv/bin/python`。

## 使用的第三方项目

Prism Practice 用到了下面这些开源项目，它们各自遵循自己的许可证。

| 项目 | 用途 | 许可证 |
|---|---|---|
| [pdfplumber](https://github.com/jsvine/pdfplumber) | 提取 PDF 文本和版面 | MIT |
| [pdfminer.six](https://github.com/pdfminer/pdfminer.six) | 解析 PDF（由 pdfplumber 使用） | MIT |
| [pypdfium2](https://github.com/pypdfium2-team/pypdfium2)（包含 PDFium） | 渲染页面 | BSD-3-Clause / Apache-2.0 等 |
| [Pillow](https://github.com/python-pillow/Pillow) | 图片处理 | MIT-CMU |
| [Requests](https://github.com/psf/requests) | 向 LM Studio 发送请求 | Apache-2.0 |
| [NumPy](https://github.com/numpy/numpy) | 数组运算、文字块检测 | BSD-3-Clause 等 |
| [Lucide](https://github.com/lucide-icons/lucide) | `ui/icons.js` 中的界面图标（全部或部分） | ISC；部分图标为 MIT（Feather）。见[声明文件](THIRD_PARTY_NOTICES.md) |
| [pywebview](https://github.com/r0x0r/pywebview) | `.exe` 的窗口 | BSD-3-Clause |
| [PyInstaller](https://github.com/pyinstaller/pyinstaller) | 生成 `.exe` | GPL-2.0（附带引导程序例外条款） |

可选组件（需自行安装）：[EasyOCR](https://github.com/JaidedAI/EasyOCR)（Apache-2.0）、[RapidOCR](https://github.com/RapidAI/RapidOCR)（Apache-2.0）、[ONNX Runtime](https://github.com/microsoft/onnxruntime)（MIT）、[pytesseract](https://github.com/madmaze/pytesseract)（Apache-2.0）、[Tesseract OCR](https://github.com/tesseract-ocr/tesseract)（Apache-2.0）。

仅开发时使用：pytest、pytest-cov、ReportLab、html5lib、Playwright。

LM Studio、AI 模型和 WebView2 Runtime 是独立的产品，不包含在本仓库中。

## 常见问题

<details>
<summary><strong>应该运行哪个文件？</strong></summary>

运行 `PrismPractice.exe`（先用 `build.bat` 生成一次）。不想用 `.exe` 的话，可以运行 `PrismPractice_old.bat`。
</details>

<details>
<summary><strong>不安装 LM Studio 也能用吗？</strong></summary>

可以。导入、浏览、标签、参考图板、查找相似图片和练习都不需要它。AI 分析、笔记生成和 AI 翻译需要连接模型。
</details>

<details>
<summary><strong>可以单独导入图片吗？</strong></summary>

目前还不行，只能从 PDF 文件导入书籍。
</details>

<details>
<summary><strong>为什么程序找不到我已经安装的 OCR？</strong></summary>

程序使用自己的 `.venv`。请在项目文件夹里用 `.\.venv\Scripts\python.exe -m pip install ...` 安装 OCR 包，然后在设置里重新检测。Tesseract 还需要 `tesseract.exe`。
</details>

<details>
<summary><strong>书籍和笔记保存在哪里？</strong></summary>

在程序旁边的 `library/` 文件夹里。用文件选择器选的 PDF 仍保留在原来的位置。
</details>

<details>
<summary><strong>程序会在我画画时录屏吗？</strong></summary>

不会。监测功能只检查指定软件的进程、最前面的窗口和系统空闲时间。
</details>

## 目前的限制

- 只能导入 PDF 文件。
- AI 效果取决于模型和可用的 RAM/VRAM。
- OCR 需要另外安装引擎和语言数据。
- 背景复杂时，替换文字的痕迹可能比较明显。
- 绘画软件活动监测只支持 Windows。
- 项目主要在 Windows 上开发和测试。
- 仓库不包含教材、参考图、OCR 模型和 AI 模型权重。

## 致谢

- **逻辑开发与测试：** Hara
- **开发与代码：** ChatGPT 和 Claude Code

## 参与贡献

欢迎报告问题、提建议、完善文档或贡献代码。

- [报告问题](https://github.com/rambaeharambae/Prism-Practice-Reference-Library/issues/new?template=bug_report.md)
- [功能建议](https://github.com/rambaeharambae/Prism-Practice-Reference-Library/issues/new?template=feature_request.md)
- [提问](https://github.com/rambaeharambae/Prism-Practice-Reference-Library/issues/new?template=question.md)
- 想贡献代码，请先阅读[贡献指南](CONTRIBUTING.md)，再提交 Pull Request。

提交前请先看看有没有相同的问题，并从日志和截图中去掉个人信息、文件路径、API 密钥和文档内容。参与贡献即表示你同意你的贡献按项目的 [MIT 许可证](LICENSE)发布。

## 许可证

Prism Practice 使用 **MIT License** 发布，见 [`LICENSE`](LICENSE)。软件按“原样”提供，不附带任何形式的担保。第三方库和模型遵循它们各自的许可证。

---

<div align="center">

**Prism Practice · 我先 vibe code 出来了，接下来就交给大家试试看啦。**

</div>
