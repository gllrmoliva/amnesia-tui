from __future__ import annotations

import sys

from amnesia_tui.app import AmnesiaTUIApp


def run() -> None:
    if "--help" in sys.argv or "-h" in sys.argv:
        print("Amnesia TUI — GIIA audio → acta PDF")
        print("")
        print("Usage:")
        print("  amnesia-tui              # launch interactive TUI")
        print("  amnesia-tui --help       # show this help")
        print("")
        print("TUI form includes:")
        print(
            "  - Template (department): Célula de Capacitación | Célula de Infraestructura | Célula de Proyecto | Célula de Difusión (assets/logos/<dept>/)"
        )
        print("  - Audio file: path to mp3/wav/m4a/m4b/mp4/aac/ogg/flac/webm/wma/opus")
        print("  - Asistentes: comma-separated list")
        print("  - AI model: openrouter_model (default meta-llama/llama-3.1-8b-instruct:free)")
        print("")
        print("Pipeline: ffmpeg → noisereduce → whisper → OpenRouter → WeasyPrint")
        print("Config: local amnesia.toml (repo root)")
        return
    app = AmnesiaTUIApp()
    app.run()


if __name__ == "__main__":
    run()
