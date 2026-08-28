# Plan: Compile Amnesia CLI as Windows App

Yes — possible. Project is pure Python + native extensions, with two entry points `src/amnesia_cli/main.py:17` (`amnesia`) and `src/amnesia_tui/main.py:8` (`amnesia-tui` / `src/amnesia_tui/app.py:38`). No compile to true native .exe, but can freeze to standalone .exe via `PyInstaller`/`Nuitka`/`Briefcase`. Recommended: `PyInstaller onedir + Inno Setup` built on Windows (GitHub Actions).

## 1. Current State & Constraints

* `pyproject.toml:6` requires `>=3.12`, `pyproject.toml:7-19` heavy deps: `faster-whisper` -> `ctranslate2`+`av` (native `.pyd`/OpenMP, ~300MB), `weasyprint>=63.0` -> `Pango/Cairo/GDK-Pixbuf` GTK stack, `scipy/numpy/noisereduce`, `textual` TUI (needs Windows Terminal, not legacy `cmd`), `openai`.
* External runtime dep: `ffmpeg` invoked via `subprocess` in `src/amnesia/core/audio_cleaner.py:49-76` (`-threads` from `src/amnesia/core/config.py:76`). Must be in `PATH` or bundled.
* Model: `~500MB` downloaded on first run to `~/.cache/huggingface` (`README.md:26`). Controlled by `src/amnesia/core/config.py:40-41` + `src/amnesia/core/transcription/faster_whisper_engine.py:37-43`. Freezing doesn't bundle it by default.
* Assets: `assets/logos/<dept>/izquierdo.png|derecho.png` (8 logos) resolved in `src/amnesia/core/pdf_renderer.py:47-67` via `Path(__file__).parents[3]` (repo root). Templates: `src/amnesia/templates/acta.html.j2` via `src/amnesia/core/pdf_renderer.py:19`. Config: `amnesia.toml` loaded in `src/amnesia/core/config.py:12,100-121` from repo root + `CWD`. All paths break under `sys._MEIPASS` frozen layout — need patch.
* `textual` TUI `src/amnesia_tui/app.py` uses threads/workers — compatible with PyInstaller `--console` (needs console, not `--windowed`). `weasyprint` + `scipy` increase bundle to ~0.8-1.5GB uncompressed.
* No existing `*.spec`, `Dockerfile`, or `.github/workflows` for Windows — greenfield.

## 2. Recommended Approach: PyInstaller `onedir` (A) vs Alternatives

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **A. PyInstaller `onedir`** | Mature, handles `scipy/ctranslate2/weasyprint` hooks, `amnesia` + `amnesia-tui` in one bundle, single `pip install pyinstaller` | Large, AV false positives on `onefile`, needs Windows runner to build | **Recommended** |
| B. PyInstaller `onefile` | Single .exe distribution | Slow startup (unpack to temp), AV flags, 1GB+ onefile fragile | Offer as secondary |
| C. Nuitka | True compile, smaller/faster, less flagging | Harder WeasyPrint/ct2 compat, longer builds, needs MSVC | Evaluate if AV is blocker |
| D. Briefcase/BeeWare | Produces `.msi` installer, idiomatic Windows | More config, still uses PyInstaller under hood, `textual` not GUI-native | Good if want signed installer later |
| E. Portable `uv`+zipapp/`shiv` | No freeze, tiny | Requires Python pre-installed, not a true app | Fallback doc option |

## 3. Detailed Plan — Phases

### Phase 0: Clarify Requirements (Question for you)
1.  Distribution: single portable `.exe` (copy & run) vs `.msi` installer with Start Menu shortcut?
2.  Bundle `ffmpeg.exe` (~100MB) or require users install `ffmpeg` and add to PATH?
3.  Bundle `whisper_model=tiny` (from `amnesia.toml:4`) inside installer for offline, or keep on-demand download (needs internet first run)?
4.  Target: `amnesia-tui` only, or both `amnesia.exe` (CLI) + `amnesia-tui.exe`? TUI is `textual` — OK on Windows Terminal but not ideal as double-click GUI without console. Do you want `Textual` or migrate to a true GUI (`tkinter`/`PyQt`) later?
5.  Signing: Unsigned is fine for internal GIIA, or need code signing cert (~$200/yr) to avoid SmartScreen?

### Phase 1: Make Code Freeze-Friendly (Minimal patches)
*   `src/amnesia/core/config.py:12,_load_toml_dict,100-121`: Add frozen detection: if `getattr(sys,'frozen',False)`: `repo_root = Path(sys.executable).parent` not `parents[3]`; include `Path(sys.executable).parent / "amnesia.toml"` + `%APPDATA%/amnesia/amnesia.toml` + `effective_history_dir` via `platformdirs` (Windows `%APPDATA%`). Same for `save_settings` default path.
*   `src/amnesia/core/pdf_renderer.py:19,52-56`: Use `sys._MEIPASS` when frozen for `templates` and `assets/logos`. Add `import sys; base = Path(getattr(sys,'_MEIPASS', Path(__file__).parents[1]))`.
*   `src/amnesia/core/audio_cleaner.py:49`: Resolve `ffmpeg` as `Path(sys.executable).parent / "ffmpeg.exe"` first, fallback to `PATH` with clear error message box for TUI.
*   `src/amnesia/core/history.py` (inspect `effective_history_dir`): On Windows map `XDG_DATA_HOME` fallback to `%APPDATA%/amnesia/runs` instead of `~/.local/share/amnesia/runs` `src/amnesia/core/config.py:81-91`.
*   Add `src/amnesia/__init__.py` `__version__` exposure for `--version` in frozen exe.

### Phase 2: PyInstaller Spec
Create `amnesia.spec` (or `build/windows/amnesia.spec`):
```python
# datas: assets/logos/**/*, src/amnesia/templates/acta.html.j2, amnesia.toml.example
# hiddenimports: textual, weasyprint.text.fonts, ctranslate2, av, scipy.special, jinja2, openai
# binaries: ffmpeg.exe if bundling
# excludes: tests, pytest, ruff
# console=True for both exes (textual needs console)
a_tui = Analysis(['src/amnesia_tui/main.py'], datas=[('assets','assets'),('src/amnesia/templates','amnesia/templates')], ...)
a_cli = Analysis(['src/amnesia_cli/main.py'], ...)
COLLECT(onedir) not single EXE for AV/size
```
Add `hooks/hook-ctranslate2.py`, `hook-weasyprint.py` if PyInstaller warning misses DLLs. Test with `pyinstaller --collect-all weasyprint --collect-all ctranslate2 --collect-data textual`.

*   UPX compress if available.
*   Version info: `version='0.1.0'` from `pyproject.toml:3`.

### Phase 3: Local Build Script
`scripts/build-windows.ps1` / `Makefile` target:
```powershell
uv sync
uv pip install pyinstaller
uv run pyinstaller amnesia.spec --noconfirm --clean
# bundle ffmpeg: download ffmpeg-essentials 7z, place ffmpeg.exe next to amnesia.exe
# test: ./dist/amnesia/amnesia.exe --help ; ./dist/amnesia/amnesia-tui.exe
```

### Phase 4: CI — GitHub Actions Windows Runner (Cross-compile not viable)
New `.github/workflows/build-windows.yml`: `runs-on: windows-latest`, `python 3.12`, `uv`, `ffmpeg` via `choco install ffmpeg`, `pyinstaller`, artifact `amnesia-windows-x64.zip`, optional `Inno Setup` `iscc installer.iss` to produce `Amnesia-Setup-0.1.0.exe`. This solves "build Windows app from Linux workspace" — PyInstaller must run on Windows.

### Phase 5: Installer (Optional but recommended)
`installer/windows/installer.iss` (Inno Setup 6):
*   `Source: dist\amnesia\*` -> `{app}`
*   Create shortcuts to `amnesia-tui.exe` (with icon from `assets/logos/...`) and `amnesia.exe`
*   Add `ffmpeg.exe` to bundle, set `PATH` not needed
*   Default `amnesia.toml` deployed to `{app}` if not exists, writable copy to `%APPDATA%\amnesia\`
*   Associate `.m4a/.mp3`? optional.

### Phase 6: Verification
*   Manual: `dist/amnesia/amnesia-tui.exe` — form renders, Browse works `src/amnesia_tui/screens/file_picker.py`, Run pipeline shows 4 steps `src/amnesia_tui/app.py:355-404`.
*   Pipeline e2e with `meeting-test.m4a` fixture -> PDF generated in `effective_default_output_dir` `src/amnesia/core/config.py:92-97`.
*   No console hidden, logs in `RichLog` `src/amnesia_tui/app.py:195`.
*   AV check via VirusTotal, size check (<1.2GB onedir, <500MB installer with lzma).
*   Test on clean Windows 10/11 VM without Python/ffmpeg/GTK installed.
*   Add `pytest` freeze smoke test: `subprocess.run([exe,"--help"])`.

### Phase 7: Docs
Update `README.md:12-19` with `Windows App` section: download link, `ffmpeg` note, `amnesia.toml` location on Windows (`%APPDATA%/amnesia`), model cache (`%USERPROFILE%/.cache/huggingface`), SmartScreen bypass.

## 4. Risks & Mitigations
*   **WeasyPrint GTK DLLs missing on Windows** — Mitigate: pin `weasyprint>=63` (wheels include DLLs now), test PyInstaller `collect-binaries weasyprint`; fallback: switch PDF renderer to `reportlab` (pure python) if bundling fails.
*   **Bundle size 1GB+ / Onefile slow/flagged** — Mitigate: `onedir` + Inno Setup compress, exclude `scipy` tests, use `whisper_model=tiny` not `base`, UPX.
*   **`ffmpeg` not found** — Mitigate: bundle static `ffmpeg.exe` (e.g., `gyan.dev` build) next to exe; code fallback `src/amnesia/core/audio_cleaner.py:49` path probe.
*   **Path hardcoding breaks frozen** — Mitigate: Phase 1 `sys._MEIPASS` patch + manual test.
*   **Windows Terminal requirement for Textual** — Mitigate: doc says launch from Windows Terminal; `console=True`; consider `--windowed` is wrong for TUI. Long term migrate to `PyQt` if want double-click GUI.
*   **Model download needs internet / ~500MB** — Mitigate: allow offline bundle tiny model in `datas` + set `HF_HOME` to `dist/amnesia/models`, or keep download with progress bar.
*   **Code signing / SmartScreen** — Mitigate: initially distribute as zip with instructions "More info -> Run anyway"; later sign via `signtool` in CI.
*   **Cross-build from Linux fails** — Mitigate: require `windows-latest` runner; doc that local Linux `pyinstaller` can't produce Windows exe.

## 5. Effort Estimate
*   Phase 1 patches: ~2h + tests
*   Phase 2-3 spec+script: ~4h (iterate hooks for `ctranslate2`/`weasyprint`)
*   Phase 4 CI: ~2h
*   Phase 5 installer: ~3h
*   Testing on VM: ~3h

## 6. Next Step If You Approve
Implement Phase 1-3 locally on a Windows VM/GH Actions, produce `dist/amnesia/` prototype, then iterate.

**Questions for you:**
1. One portable folder vs `.msi` installer?
2. Bundle `ffmpeg.exe` and `whisper tiny` or require download?
3. Do you have a Windows VM/runner available, or should CI be the sole Windows builder?

---
## Instructions for Windows Agent

> Run on a Windows 10/11 machine with Python 3.12, `uv`, `ffmpeg` in PATH, and Git.

1. Clone repo and check `plan.md` Phase 0 answers.
2. Apply Phase 1 patches to `src/amnesia/core/config.py`, `src/amnesia/core/pdf_renderer.py`, `src/amnesia/core/audio_cleaner.py`.
3. Create `amnesia.spec` per Phase 2, create `scripts/build-windows.ps1` per Phase 3.
4. Run `uv sync && uv pip install pyinstaller && uv run pyinstaller amnesia.spec --noconfirm --clean` on Windows.
5. Test `dist/amnesia/amnesia.exe --help` and `dist/amnesia/amnesia-tui.exe` (needs Windows Terminal).
6. Iterate hooks if `ModuleNotFoundError` for `ctranslate2`, `av`, `weasyprint`, `scipy`.
7. Optional: build Inno Setup installer per Phase 5 and GitHub Actions workflow per Phase 4.
