from __future__ import annotations

from pathlib import Path

_CANONICAL = [
    "Célula de Capacitación",
    "Célula de Infraestructura",
    "Célula de Proyecto",
    "Célula de Difusión",
]
_LEGACY_MAP = {
    "dept1": "Célula de Capacitación",
    "dept2": "Célula de Infraestructura",
    "dept3": "Célula de Proyecto",
    "dept4": "Célula de Difusión",
}


def get_department_choices() -> list[tuple[str, str]]:
    """Return list of (label, value) for departments."""
    repo_root = Path(__file__).resolve().parents[3]
    candidates = [
        repo_root / "assets" / "logos",
    ]
    depts: set[str] = set()
    for base in candidates:
        if base.exists():
            for p in base.iterdir():
                if p.is_dir():
                    name = _LEGACY_MAP.get(p.name, p.name)
                    depts.add(name)
    if not depts:
        depts = set(_CANONICAL)
    return sorted((d, d) for d in depts)
