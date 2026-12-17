# PegaStack

A fast, lightweight desktop file explorer and smart organizer built with **Python (`pywebview`)** and a **zero-build HTML/CSS/JS** frontend. Designed to tame cluttered folders like `Downloads` and `Desktop` with automatic version stacking, CPU-first local semantic search, duplicate detection, and rule-based tidying — all without touching GPU VRAM.

> **UI Language:** Turkish (with Turkish suffix-aware search and natural-language filters).

---

## Features

### Explorer & Productivity
- **Tabbed Navigation:** Multi-tab browsing, back/forward/parent history, clickable breadcrumbs, editable path bar (`Ctrl+L`), pinned **Anchors**, and local drive shortcuts.
- **Smart Version Stacking:** Automatically groups iterative files (`v1.0`, `v2.1-beta`, `final`, `(1)`, `- Copy`) into collapsible stacks while protecting media timestamps (`Images`/`Videos`) and numbered sections (`bolum1.1`, `ders2.1`). Prioritizes `final > rc > beta > alpha > dev` and clean filenames over copy suffixes.
- **5 View Modes & Custom SVG Icons:** Switch between *Details*, *Compact*, *Tiles*, *Medium Icons*, and *Large Icons* (`Ctrl+1`–`5`) with an embedded duotone SVG icon set.
- **8 Built-In Themes:** Light and Dark variants for *Seafoam*, *Pastel Pink*, *Golden Matcha*, and *Deep Azure* (soft matte palettes for light modes).
- **Multi-Select & Drag-and-Drop:** `Ctrl+Click`, `Shift+Click`, `Ctrl+A`, or right-click multi-select mode with circular checkboxes; drag files/folders directly onto subfolders, sidebar anchors, drives, or other tabs.
- **Rich Details Pane & Live Watcher:** Image lightbox preview, code/text snippet viewer, inline audio/video playback, PDF page count & first-page extract, plus automatic folder refresh on external changes.

### Smart Tools Suite
- **Dupe Radar:** Exact duplicate detection (size → quick 64 KB head+tail BLAKE2b → full BLAKE2b) and visual similarity clustering (alpha-composited grayscale dHash + aspect-ratio guard + complete-linkage clustering).
- **Stack Prune:** Clean up older versions inside version stacks with a single click while keeping the latest clean release.
- **Disk X-Ray:** Recursive subfolder and file size breakdown with percentage bars and quick navigation/cleanup actions.
- **Smart Tidy Rules:** JSON-driven rule engine (`~/.pegastack_cache/tidy_rules.json`) with Dry-Run preview, conflict-safe moves, and one-click **Undo**.

### Local Context Search (CPU-First AI)
- **Hybrid Lexical + ONNX Search:** Combines exact/suffix-aware filename & content matching with `fastembed` ONNX embeddings cached in SQLite (`~/.pegastack_cache/embeddings.sqlite3`).
- **Content Extraction:** Indexes folder peeks, source code, Markdown/text, `.pdf`, `.docx`, and `.pptx` files across the active folder or all pinned Anchors.
- **Natural Filters & Concept Aliases:** Supports size (`< 10mb`, `50mb üstü`), date (`bugün`, `dün`, `son 7 gün`), versioned-only queries, automatic acronym/CamelCase matching, and extensible aliases (`~/.pegastack_cache/search_aliases.json`).
- **Optional Local LLM Bridge:** Toggleable OpenAI-compatible endpoint for LM Studio, Ollama, or vLLM.

### Safety First
- Every delete and prune action uses **`send2trash`** (Recycle Bin / Trash) — files are never hard-deleted.
- Move, copy, paste, and tidy operations resolve name collisions safely without overwriting existing files.

---

## Installation & Run

Requires **Python 3.10+**.

```bash
git clone [https://github.com/YigitMTH/PegaStack.git](https://github.com/YigitMTH/PegaStack.git)
cd PegaStack

python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
python main.py
```

On first launch, `fastembed` downloads the lightweight multilingual ONNX embedding model into `~/.pegastack_cache/models` in the background while full-text and filename search remain immediately usable.

---

## Keyboard Shortcuts

| Shortcut | Action |
| :--- | :--- |
| `Ctrl + T` / `Ctrl + W` | Open new tab / Close active tab |
| `Alt + ←` / `→` / `↑` | Back / Forward / Parent directory |
| `Ctrl + L` | Edit address bar path |
| `Ctrl + K` | Focus quick folder filter |
| `Ctrl + /` or `Ctrl + .` | Toggle Context Search drawer |
| `Ctrl + 1` … `Ctrl + 5` | Switch view modes |
| `Ctrl + Shift + N` | Create new folder |
| `F2` | Rename selected item |
| `Ctrl + A` / `C` / `X` / `V` | Select all / Copy / Cut / Paste |
| `Delete` | Move selected items to Recycle Bin |
| `F5` | Force refresh active folder |
| `Esc` | Close active modal/drawer or exit multi-select |

---

## Note on AI-Assisted Development

We are building this project with Python (`pywebview`), local ONNX search, and a vanilla HTML/CSS/JS frontend, with heavy pair-programming and scaffolding assistance from Gemini. I handle the project direction, feature design, UI/theme choices, and hands-on testing, while [@sevvalpkaragoz](https://github.com/sevvalpkaragoz) helps out with code reviews and collaboration—just keeping it transparent about how the code is written.

---

## Contributors & Credits

- **[@YigitMTH](https://github.com/YigitMTH)** — Creator, product direction, architecture, UI/UX & testing
- **[@sevvalpkaragoz](https://github.com/sevvalpkaragoz)** — Collaborator & code reviewer