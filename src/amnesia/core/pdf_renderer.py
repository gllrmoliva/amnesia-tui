from __future__ import annotations

import base64
import logging
import threading
from io import BytesIO
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from weasyprint import HTML

from amnesia.core.config import get_settings
from amnesia.core.exceptions import RenderError

logger = logging.getLogger(__name__)

# Resolve templates dir: src/amnesia/templates
_this = Path(__file__).resolve()
_template_dir = _this.parents[1] / "templates"

ENV = Environment(
    loader=FileSystemLoader(str(_template_dir)),
    autoescape=select_autoescape(["html", "xml"]),
    trim_blocks=True,
    lstrip_blocks=True,
)

_render_lock = threading.Lock()


def _data_url_to_data_uri(data_url: str | None) -> str | None:
    if not data_url:
        return None
    if data_url.startswith("data:"):
        return data_url
    return f"data:image/png;base64,{data_url}"


_LEGACY_DEPT_MAP_PDF = {
    "dept1": "Célula de Capacitación",
    "dept2": "Célula de Infraestructura",
    "dept3": "Célula de Proyecto",
    "dept4": "Célula de Difusión",
}


def _logo_data_url_for_department(department: str, side: str) -> str | None:
    # side: izquierdo / derecho
    # Search: repo assets/logos/<dept>/<side>.png, then src/amnesia templates assets if needed
    # Support legacy dept1..dept4 mapping to new canonical names
    dept = _LEGACY_DEPT_MAP_PDF.get(department, department)
    repo_root = Path(__file__).resolve().parents[3]
    candidates = [
        repo_root / "assets" / "logos" / dept / f"{side}.png",
        repo_root / "assets" / "logos" / department / f"{side}.png",
        Path(__file__).resolve().parents[2] / "assets" / "logos" / dept / f"{side}.png",
        Path(__file__).resolve().parents[2] / "assets" / "logos" / department / f"{side}.png",
    ]
    # Also via settings if needed
    for path in candidates:
        if path.exists() and path.stat().st_size > 0:
            try:
                b64 = base64.b64encode(path.read_bytes()).decode("ascii")
                return f"data:image/png;base64,{b64}"
            except Exception:
                continue
    return None


def _resolve_logo_uris(context: dict) -> tuple[str | None, str | None, bool, bool]:
    # Support both new department-based and legacy LogoConfig objects for compat
    # Prefer explicit department
    department = context.get("department")
    if not department:
        # fallback to settings
        try:
            department = get_settings().department
        except Exception:
            department = "Célula de Capacitación"

    # If context already has logo_izquierdo/logo_derecho as LogoConfig objects, honor them
    li_obj = context.get("logo_izquierdo")
    ld_obj = context.get("logo_derecho")

    li_uri: str | None = None
    ld_uri: str | None = None
    mostrar_izq = False
    mostrar_der = False

    # Legacy path: objects with enabled/data_url
    if li_obj is not None and hasattr(li_obj, "enabled"):
        if getattr(li_obj, "enabled", False) and getattr(li_obj, "data_url", None):
            li_uri = _data_url_to_data_uri(getattr(li_obj, "data_url", None))
            mostrar_izq = bool(li_uri)
    else:
        li_uri = _logo_data_url_for_department(department, "izquierdo")
        mostrar_izq = bool(li_uri)

    if ld_obj is not None and hasattr(ld_obj, "enabled"):
        if getattr(ld_obj, "enabled", False) and getattr(ld_obj, "data_url", None):
            ld_uri = _data_url_to_data_uri(getattr(ld_obj, "data_url", None))
            mostrar_der = bool(ld_uri)
    else:
        ld_uri = _logo_data_url_for_department(department, "derecho")
        mostrar_der = bool(ld_uri)

    # Explicit override if context directly provides data URLs (e.g., tests)
    if context.get("logo_izquierdo_uri"):
        li_uri = context["logo_izquierdo_uri"]
        mostrar_izq = bool(li_uri)
    if context.get("logo_derecho_uri"):
        ld_uri = context["logo_derecho_uri"]
        mostrar_der = bool(ld_uri)

    return li_uri, ld_uri, mostrar_izq, mostrar_der


def render_html(context: dict) -> str:
    template = ENV.get_template("acta.html.j2")
    safe = dict(context)

    li_uri, ld_uri, mostrar_izq, mostrar_der = _resolve_logo_uris(context)

    safe["logo_izquierdo_uri"] = li_uri
    safe["logo_derecho_uri"] = ld_uri
    safe["mostrar_logo_izq"] = mostrar_izq
    safe["mostrar_logo_der"] = mostrar_der
    # Ensure required keys exist for template
    safe.setdefault("titulo", "ACTA DE REUNIÓN")
    safe.setdefault("organizacion", "GIIA")
    safe.setdefault("fecha", None)
    safe.setdefault("asistentes", [])
    safe.setdefault("secretario", "")
    safe.setdefault("moderador", "")
    safe.setdefault("page_size", "letter")
    safe.setdefault("temas_tratados", [])
    safe.setdefault("tareas", [])
    safe.setdefault("acuerdos", [])
    return template.render(**safe)


def render_pdf(context: dict) -> bytes:
    try:
        with _render_lock:
            settings = get_settings()
            html_str = render_html(context)
            doc = HTML(string=html_str, base_url=settings.pdf_base_url)
            buf = BytesIO()
            doc.write_pdf(target=buf)
            return buf.getvalue()
    except Exception as e:
        # Avoid wrapping ConfigurationError separately; treat as RenderError
        raise RenderError(f"PDF rendering failed: {e}") from e


def default_logo_data_url(name: str) -> str | None:
    # For tests compat: assets_dir / name
    try:
        settings = get_settings()
        path = getattr(settings, "assets_dir", None)
        if path is not None:
            p = Path(path) / name
            if p.exists():
                b64 = base64.b64encode(p.read_bytes()).decode("ascii")
                return f"data:image/png;base64,{b64}"
    except Exception:
        pass
    return None
