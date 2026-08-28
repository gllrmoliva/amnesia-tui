# Amnesia CLI — GIIA audio → acta PDF

Standalone pipeline (TUI + CLI, no backend).

## Pipeline

`ffmpeg -ar 16000 -ac 1 pcm_s16le` → `noisereduce prop_decrease=0.8` → `normalize_peak -3dB` → `faster-whisper beam_size=5 vad_filter=True` → `OpenRouter (openai.OpenAI base_url=https://openrouter.ai/api/v1)` → `Jinja2 acta.html.j2 + WeasyPrint`

## Install

```bash
uv sync
uv run amnesia --help
```

System deps: `ffmpeg` + `libpango-1.0-0 libpangoft2-1.0-0 libcairo2 libgdk-pixbuf shared-mime-info fonts-noto-core fonts-dejavu-core`. First run downloads `base` model to `HF_HOME=~/.cache/huggingface` (~500MB).

## Config

Local `amnesia.toml` at repo root (copy `amnesia.toml.example`):

```toml
openrouter_api_key = "sk-or-..."
openrouter_model = "meta-llama/llama-3.1-8b-instruct:free"
whisper_model = "base"
whisper_language = "es"
whisper_device = "auto"
whisper_compute_type = "int8"
organization = "GIIA"
department = "Célula de Capacitación"
# Alternatives: "Célula de Infraestructura" | "Célula de Proyecto" | "Célula de Difusión"
page_size = "letter"
```

TOML via `pydantic-settings`. `uv run amnesia run --help` for overrides.

## Usage (CLI)

```bash
uv run amnesia run audio.mp3 --dept "Célula de Capacitación" -o ./output/
uv run amnesia run audio.mp3 --dept "Célula de Infraestructura" -o ./output/
uv run amnesia run --edit-transcript -o ./output/   # re-extract from transcript.txt
uv run amnesia run --review -o ./output/             # re-render from acta.json
```

Outputs to `--out`: `acta-<fecha>-<id>.pdf` + `transcript.txt` + `acta.json`. Flags `--titulo --fecha --asistentes`.

## TUI

```bash
uv sync
uv run amnesia-tui            # interactive form
uv run amnesia-tui --help
```

Form fields (all thin wrapper over `src/amnesia/core`):

* **Template (department)** — `Select` of `assets/logos/<dept>/` (`Célula de Capacitación`, `Célula de Infraestructura`, `Célula de Proyecto`, `Célula de Difusión`, auto-discovered) → `department` → logo `data:image/png;base64` at render
* **Audio** — `Input` + Browse (path to mp3/wav/m4a, validated `ffmpeg` exists)
* **Asistentes** — `Input` comma-separated (`Alice, Bob`) → `ActaConfig.asistentes`
* **AI model** — `Input` `openrouter_model` (default `meta-llama/llama-3.1-8b-instruct:free`, openrouter only `OPENROUTER_BASE_URL=https://openrouter.ai/api/v1`)
* Advanced: `whisper_model/base+es`, `page_size`, `titulo/fecha/outdir`

Pipeline runs in background worker with `RichLog`; supports `Save config` → local `amnesia.toml`, `Edit transcript`/`Review` (like CLI flags). No pipeline duplication — TUI delegates to `amnesia.core.pipeline:run_pipeline`.

Logos: `assets/logos/<dept>/izquierdo.png + derecho.png` → `data:image/png;base64` at render; missing → hidden.

## Verify

```bash
uv sync && uv run pytest -q && uv run ruff check . && uv run ruff format --check .
```
