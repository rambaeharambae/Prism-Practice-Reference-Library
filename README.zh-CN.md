<div align="center">
  
# Prism Practice

### 一个整理绘画参考图、也能安排日常练习的小工具

把 PDF 教材里的图片整理到自己的参考图库里，用本地 AI 帮忙分析、分类和翻译；想练习的时候，还可以直接生成绘画任务、开计时器，慢慢养成稳定练习的习惯。

![Python](https://img.shields.io/badge/Python-3.12%E2%80%933.14-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows--first-0078D6?logo=windows&logoColor=white)
![Interface](https://img.shields.io/badge/Interface-RU%20%7C%20EN%20%7C%20中文-7952B3)
![Storage](https://img.shields.io/badge/Storage-Local%20%7C%20SQLite-2E8B57)
![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

[功能介绍](#功能一览) · [安装方法](#安装方法) · [AI-和-OCR-设置](#AI-和-OCR-设置) · [绘画练习](#%EF%B8%8F-绘画练习) · [常见问题](#常见问题)

**语言：** [Русский](README.ru.md) · [English](README.md) · 简体中文

</div>

---

## Prism Practice 是什么？

Prism Practice 是一个给画画的人用的桌面工具，适合插画师、概念设计师，也适合正在学习绘画的朋友。

它主要把两件事放在一起：

1. **整理参考资料：** 导入PDF电子书，并提取插图、图注、文本和章节结构。按主题和学科对内容进行分类，添加标签和注释，翻译内容，并创建收藏集。通过 LM Studio 连接的本地视觉模型，Prism Practice 可对图像进行分析：识别主体、主题、技法、难度及作为参考的适用性；识别其他物体、情感、关键词以及绘画时需注意的要点；分析调色板、色温、明度和色度；并查找相似或重复的图像。您还可以手动修正自动标记的结果。
2. **安排绘画练习：** 您可以根据选定的主题或随机参考素材创建练习，进行限时绘画，规划未来的练习，利用计时器和日历安排练习，选择参考素材，并追踪您的练习历史。

资料默认保存在本地。需要 AI 分析或翻译时，可以连接 [LM Studio](https://lmstudio.ai/) 运行本地视觉模型。默认不需要使用云端 AI API。即使没有连接 AI，也可以正常导入资料、浏览图片和手动整理图库。

## 功能一览

### 📚 参考图库

- 导入 PDF 教材和普通图片。
- 从 PDF 页面中提取插图，保存到本地图库。
- 使用 AI 帮忙分析图片：识别主题、物体、特征并生成描述。具体效果取决于所选模型和分析模式。
- 搜索、筛选、排序，管理收藏和自定义标签。
- 手动修改分类、标签和图片描述。
- 保留参考图的来源信息，例如书名和页码，方便之后找回原文。
- 相似图片与智能合并。

<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/f4ecfc06-6374-4889-b5c8-da73ca95b034" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/2c8d272d-32e5-4806-aa4f-0093baf0091c" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/47c2b24e-66a0-4a7d-9910-25fde91b8e21" />

### 🧠 AI 分析和学习笔记

- 通过 LM Studio 和本地视觉模型分析图片。
- 支持不同深度的分析：可以快速分类，也可以生成更详细的描述。
- 按章节或主题生成学习笔记，包括重点、常见错误和自测问题。
- 后台任务队列：查看进度和日志，也可以停止任务或继续未完成的处理。
- 界面和任务日志支持中文、英文和俄文。
  
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/d76c827e-6372-43d4-9208-fd1c20ebd41d" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/7d213a34-c90d-43be-b9a3-772caad2b356" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/b077dda2-cbd0-4b4b-b11b-2fbdc383685f" />

### 🌐 页面和卡片翻译

- 翻译参考图卡片里的描述和笔记。
- 翻译 PDF 页面，包括扫描版和图片版页面。
- PDF 有可选中文本时，优先提取原文；扫描页面可以使用额外安装的 OCR 引擎识别文字。
- 将译文放回原页面对应位置，并导出为 PDF，方便在程序里阅读。
- 支持并排查看原文和译文。

<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/04438664-6239-4f79-a5ff-72c184817389" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/d2a83154-76d6-408d-9fd4-3c044689d970" />

> 识别和翻译效果会受到模型、OCR 引擎、语言和原始页面清晰度影响。复杂背景、竖排文字或装饰性标注不一定能识别得很准确。

### ✏️ 绘画练习

- 按指定主题、随机主题或随机参考图生成练习。
- 可以限定参考图来自哪本书，也可以按标签筛选。
- 自己设置每轮时长和练习轮数。
- 简洁的全屏练习界面：计时器、跳过和结束按钮，以及深色/浅色主题。
- 支持水平翻转和旋转参考图；点击 `1:1` 可以按原始像素尺寸查看。
- 日历、已完成练习记录和未来练习安排。
- 可以一键生成未来 7 天的练习计划。
- 在 Windows 上可以监测指定绘画软件的活动情况。

<img width="729" height="997" alt="image" src="https://github.com/user-attachments/assets/8efe452d-84d8-48b3-a21f-acb206e2b29d" />
<img width="1552" height="1330" alt="image" src="https://github.com/user-attachments/assets/523a80bd-553f-4203-b90e-2a1b3a02a985" />

**关于绘画活动监测：** Prism Practice 会检查指定绘画软件是否正在运行、它的窗口是否位于最前面，以及最近是否有键盘或鼠标输入。这只是一个大致的活动指标，并不能识别你有没有真正画出笔触。程序不会截图、读取画布或文件内容，也不会记录键盘输入。

### 🗂️ 本地数据和报告

- 使用 SQLite 保存图库和练习记录。
- 图片、翻译、PDF 和笔记都保存在 `library/` 文件夹。
- 可以生成 HTML 格式的参考图库报告。

## 安装方法

### 系统要求

| 项目 | 要求 |
| --- | --- |
| 操作系统 | Windows 10/11（推荐） |
| Python | 推荐 Python 3.12；启动脚本也会检查 3.13 和 3.14 |
| 系统架构 | 推荐 Windows x64，尤其是需要使用 OCR 时 |
| 浏览器 | Microsoft Edge 或 Google Chrome；没有的话也可以在普通浏览器标签页中打开 |

### Windows：快速安装

1. 从 [Python 官网](https://www.python.org/) 安装 Python 3.12 x64。安装时记得勾选将 Python 添加到 `PATH`。
2. 下载项目 ZIP，或者用 Git 克隆仓库，然后解压到一个有写入权限的文件夹。
3. 双击运行 `PrismPractice.bat`。
4. 第一次启动时，脚本会自动创建项目自己的 `.venv` 虚拟环境，并从 `requirements.txt` 安装基础依赖。
5. 程序会在 Edge/Chrome 的应用窗口中打开；如果条件不满足，也会在普通浏览器标签页中打开。

以后每次启动都使用 `PrismPractice.bat`。程序本身和 OCR 检查都会使用项目 `.venv` 里的 Python。

### Windows：手动安装

在项目根目录打开 CMD，依次执行：

```bat
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

### Linux / macOS

也可以从源码手动启动。绘画练习计时器可以使用，但目前不支持 Windows 绘画软件活动监测。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

## AI 和 OCR 设置

### LM Studio：图片分析、笔记和翻译

1. 安装 [LM Studio](https://lmstudio.ai/)。
2. 下载一个支持图片理解的视觉模型。
3. 打开 Developer 页面，点击 **Start Server**。
4. 在 Prism Practice 中打开 **Settings → LM Studio**。默认 API 地址是 `http://localhost:1234/v1`。
5. 点击 **Test**，然后选择已经加载的模型。

如果想使用语义搜索，也可以另外设置 Embedding 模型。基础导入和手动整理图库不需要 LM Studio。

### OCR：识别扫描页面里的文字

OCR 引擎是可选组件，需要单独安装。先运行一次 `PrismPractice.bat`，让程序创建 `.venv`。然后在项目根目录打开 CMD，执行：

```bat
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install easyocr rapidocr onnxruntime pytesseract
```

安装完成后重启 Prism Practice，打开 **Settings → OCR & Fonts → Recheck OCR now** 检查引擎。

**Tesseract 需要另外安装。** `pytesseract` 只是 Python 接口，并不包含真正的 OCR 程序。请另外安装 Windows 版 Tesseract-OCR，并选择需要的语言数据。也可以使用便携版，放在项目旁边的 `tools/Tesseract-OCR/` 文件夹中。

> EasyOCR 推荐使用 Python 3.12。如果 OCR 安装失败，请先检查 Python 版本，并确认你使用的是项目自己的 `.venv`，而不是系统全局的 `pip`。

## 数据、备份和隐私

所有用户数据默认保存在 `library/` 文件夹中：

```text
library/
├── library.db       # SQLite 数据库：书籍、卡片、标签、任务和历史记录
├── images/          # 提取出来的图片
├── translated/      # 翻译后的页面和相关文件
├── translations/    # 翻译文本和阅读资料
├── notes/           # Markdown 笔记
├── pdfs/            # 导入时复制到图库中的 PDF
└── settings.json    # 程序设置
```

更新程序或换电脑之前，建议先备份整个 `library/` 文件夹。迁移到另一台电脑时，先关闭程序，再复制这个文件夹，并在新电脑上让程序使用这份资料库。

AI 请求会发送到设置中填写的 LM Studio 地址。如果你连接的是远程服务器，发送给模型的图片和文字就会离开本机，并由那台服务器处理。

## 项目结构

```text
Prism Practice/
├── app.py                 # 程序入口和本地服务器
├── server.py              # HTTP API，以及界面和 Python 之间的通信
├── import_book.py         # PDF 导入和处理
├── library_db.py          # SQLite 数据库和图库操作
├── analyzer.py            # AI 图片分析
├── translate.py           # 页面和卡片翻译
├── notes.py               # 学习笔记生成和管理
├── practice.py            # 绘画任务、日历和活动监测
├── lmstudio_client.py     # 兼容 LM Studio API 的客户端
├── log_i18n.py            # 任务日志多语言支持
├── ui/                    # HTML、CSS 和 JavaScript 前端
├── tests/                 # 回归测试
├── requirements.txt       # Python 依赖
├── PrismPractice.bat      # Windows 启动脚本
└── about.py               # 开发者和项目信息
```

## 开发和测试

基础依赖包括：

- `pdfplumber` — 提取 PDF 文本和结构。
- `pypdfium2` — 渲染 PDF 页面。
- `Pillow` — 图片处理。
- `requests` — 向 LM Studio 发送 HTTP 请求。
- `numpy` — 数组运算和图像处理。

前端使用原生 HTML/CSS/JavaScript，不需要单独构建。运行程序也不需要安装 Node.js。

运行测试：

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Windows 下：

```bat
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## 常见问题

**不安装 LM Studio 也能用吗？**

可以。导入资料、浏览图库、管理标签和手动整理参考图都不需要 LM Studio。不过，AI 图片分析、笔记生成和 AI 翻译需要连接模型。

**为什么程序找不到我已经安装的 OCR？**

Prism Practice 使用自己的 `.venv`。请在项目根目录用 `\.venv\Scripts\python.exe -m pip install ...` 安装 OCR 包，然后在设置里重新检查。Tesseract 还需要单独安装 `tesseract.exe`。

**书籍和笔记保存在哪里？**

都在程序旁边的 `library/` 文件夹里。通过文件选择器导入的 PDF 可能仍保留在原来的位置，程序会保存它们的路径。

**程序会在我画画时录屏吗？**

不会。Windows 活动监测只检查指定软件进程、窗口是否在最前面，以及系统空闲时间。它不会截图、读取画布，也不会记录键盘输入。

## 目前的限制

- AI 分析和翻译效果取决于模型质量，以及电脑可用的 RAM/VRAM。
- OCR 需要单独安装识别引擎和对应语言数据。
- 如果原图背景纹理很复杂，翻译文字覆盖原文的位置可能会比较明显。
- 绘画软件活动监测目前只支持 Windows；其他系统可以使用计时器。
- 仓库不包含 PDF 教材、用户参考图、OCR 模型和 AI 模型权重。

## 致谢

- 逻辑开发与测试：Hara
- 开发与代码：ChatGPT 和 Claude Code

## 许可证

Prism Practice 使用 **MIT License** 发布。完整内容请查看 [`LICENSE`](LICENSE)。

MIT License 允许使用、复制、修改、合并、发布、分发、再授权和销售软件副本，但需要保留版权声明和许可声明。软件按“原样”提供，不附带任何形式的担保。第三方库和模型仍然遵循它们各自的许可证。

---

**Prism Practice · 我先 vibe code 出来了，接下来就交给大家试试看啦。**
