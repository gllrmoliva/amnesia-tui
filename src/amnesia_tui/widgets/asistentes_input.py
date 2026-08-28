from __future__ import annotations

import json


def parse_asistentes_input(raw: str) -> list[str]:
    if not raw or not raw.strip():
        return []
    raw = raw.strip()
    if raw.startswith("["):
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                return [str(s).strip() for s in data if str(s).strip()]
        except Exception:
            pass
    return [s.strip() for s in raw.split(",") if s.strip()]


def format_asistentes(asistentes: list[str]) -> str:
    return ", ".join(asistentes)
