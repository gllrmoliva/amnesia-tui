# Amnesia CLI

Amnesia takes an audio file from any GIIA meeting and generates a ready-to-share PDF - with attendees, discussed topics, tasks, and agreements - already formatted with your cell's branding.

## What it does

- **Transcribe** - converts audio (mp3, wav, m4a, and more) into text automatically.
- **Organize** - understands the conversation and structures it into topics, tasks, and agreements.
- **Generate PDF** - creates a branded acta with the correct logos, layout, and page size for your cell.
- **Keep history** - every run is saved so you can review, edit, and re-generate past actas.

## Getting Started

### 1. Requirements

- [uv package manager](https://docs.astral.sh/uv/)
- `ffmpeg` installed on your system.
- On Linux for PDF generation: `libpango-1.0-0 libpangoft2-1.0-0 libcairo2 libgdk-pixbuf2.0-0 shared-mime-info fonts-noto-core fonts-dejavu-core`

### 2. Install

```bash
uv sync
```

The first run downloads the transcription model (~500 MB) to `~/.cache/huggingface`.

### 3. Configure

Copy the example config and add your OpenRouter API key:

```bash
cp amnesia.toml.example amnesia.toml
```

Edit `amnesia.toml`:

```toml
openrouter_api_key = "sk-or-..."
organization = "Grupo de Interés en Inteligencia Artificial"
department = "Célula de Capacitación"
```

You can also edit all settings directly from the app via the **Config** button, no need to edit the file manually.

## How to Use

### App (recommended)

Interactive form with file picker, live progress, and history.

```bash
uv run amnesia-tui
```

Fill in the department, audio file, date and attendees, then press **Run pipeline**. Use **History** to view and edit previous actas (including the full transcript, topics, tasks, and agreements) and **Config** to change defaults.

### Command Line

```bash
# Generate an minute from audio
uv run amnesia run audio.mp3 --dept "Célula de Capacitación" -o ./output/

# Re-generate from an edited transcript
uv run amnesia run --edit-transcript -o ./output/

# Re-render the PDF from saved data
uv run amnesia run --review -o ./output/
```

Each run creates in your output folder: `acta-YYYY-MM-DD-<id>.pdf` + `transcript.txt` + `acta.json`.

Run `uv run amnesia --help` or `uv run amnesia run --help` for all options.

## Acknowledgements

This project was made with the help of AI - code, design, and documentation were developed in collaboration with AI tools and curated by the project author.
