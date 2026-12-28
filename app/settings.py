"""Persistent application settings (portable JSON next to the executable)."""
import hashlib
import json
import os
import re

from . import paths

FILENAME = "settings.json"

CSL_DOCUMENT = "document"
CSL_BUILTIN = "builtin"
CSL_CUSTOM = "custom"
CSL_MODES = (CSL_DOCUMENT, CSL_BUILTIN, CSL_CUSTOM)

THEME_LIGHT = "light"
THEME_DARK = "dark"
THEME_SYSTEM = "system"

DEFAULTS = {
    "pandoc_exe": "",
    "crossref_enabled": True,
    "crossref_exe": "",
    "crossref_yaml": "",
    "crossref_chapters": True,
    "crossref_chapters_depth": 1,
    "crossref_auto_eqn_labels": True,
    "equation_right_align": True,
    "crossref_subfig_grid": True,
    "bib_paths": "",
    "resource_root": "",
    "citation_format": "author, title, journal, container-title, publisher, booktitle, year",
    "root_file": "",
    "crossref_mode": "full",
    "csl_mode": CSL_DOCUMENT,
    "csl_path": "",
    "citation_jump_enabled": True,
    "docx_reference_doc": "",
    "docx_toc": False,
    "docx_number_sections": False,
    "docx_citation_links": True,
    "theme": THEME_LIGHT,
    "zoom": 100,
    "recent_files": [],
    "window_geometry": "",
}


def portable_path():
    """Preferred settings location: alongside the running exe / main.py."""
    exe_dir = os.path.dirname(os.path.abspath(paths.executable_path()))
    return os.path.join(exe_dir, FILENAME)


def fallback_path():
    """Used when the portable location cannot be written (e.g. Program Files)."""
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "MDReaderPro", FILENAME)


def load():
    """Load settings from disk, tolerating missing/corrupt/partial files."""
    data = dict(DEFAULTS)
    for candidate in (portable_path(), fallback_path()):
        if not os.path.isfile(candidate):
            continue
        try:
            with open(candidate, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                for key in DEFAULTS:
                    if key in loaded:
                        data[key] = _coerce(key, loaded[key])
            break
        except (OSError, ValueError, TypeError):
            continue
    return data


def _coerce(key, value):
    default = DEFAULTS[key]
    if isinstance(default, bool):
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "on")
        return bool(value)
    if isinstance(default, int):
        try:
            return int(value)
        except (TypeError, ValueError):
            return default
    if isinstance(default, list):
        if isinstance(value, list):
            return [str(x).strip() for x in value if str(x).strip()]
        return list(default)
    if isinstance(value, str):
        return value.strip()
    return default


def save(settings):
    """Write settings to the portable path; fall back to APPDATA if read-only.

    Returns the actual path written.
    """
    clean = {key: _coerce(key, settings.get(key, DEFAULTS[key])) for key in DEFAULTS}
    text = json.dumps(clean, ensure_ascii=False, indent=2) + "\n"
    for candidate in (portable_path(), fallback_path()):
        try:
            os.makedirs(os.path.dirname(candidate), exist_ok=True)
            with open(candidate, "w", encoding="utf-8") as f:
                f.write(text)
            return candidate
        except OSError:
            continue
    raise OSError("无法写入设置文件（程序目录与 APPDATA 均不可写）")


def split_paths(value):
    """Split a ';'- or ','-separated path list, ignoring empty entries."""
    if isinstance(value, (list, tuple)):
        parts = [str(x) for x in value]
    else:
        parts = re.split(r"[;,]", str(value or ""))
    return [p.strip().strip('"') for p in parts if p.strip().strip('"')]


def resolve_bib_paths(settings):
    """Return existing absolute .bib paths configured by the user."""
    result = []
    for path in split_paths((settings or {}).get("bib_paths", "")):
        full = os.path.abspath(os.path.expanduser(path))
        if os.path.isfile(full) and full not in result:
            result.append(full)
    return result


# Bump when built-in rendering defaults change (e.g. assets/crossref-zh.yaml)
# so HTML cached by a previous build is not reused.
RENDER_REVISION = 6


def render_fingerprint(settings):
    """Hash keys that influence HTML rendering (for the render cache)."""
    settings = settings or {}
    keys = (
        "pandoc_exe", "crossref_enabled", "crossref_exe", "crossref_yaml",
        "crossref_chapters", "crossref_chapters_depth", "crossref_auto_eqn_labels",
        "equation_right_align", "crossref_subfig_grid", "bib_paths",
        "resource_root", "csl_mode", "csl_path", "citation_jump_enabled", "theme",
    )
    blob = json.dumps(
        {"revision": RENDER_REVISION, **{k: settings.get(k) for k in keys}},
        ensure_ascii=False, sort_keys=True,
    )
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:12]


def resolve_pandoc(settings):
    custom = (settings or {}).get("pandoc_exe", "")
    return custom if custom and os.path.isfile(custom) else paths.pandoc_exe()


def resolve_crossref(settings):
    """Return the pandoc-crossref executable path, or None when disabled."""
    settings = settings or {}
    if not settings.get("crossref_enabled", True):
        return None
    custom = settings.get("crossref_exe", "")
    if custom:
        return custom  # keep invalid path so pandoc reports a clear error
    return paths.crossref_exe()


def resolve_csl(settings, yaml_text=""):
    """Return an explicit CSL path to pass via --csl, or None to follow the document."""
    settings = settings or {}
    mode = settings.get("csl_mode", CSL_DOCUMENT)
    custom = settings.get("csl_path", "")
    builtin = paths.default_csl()

    if mode == CSL_CUSTOM:
        if custom and os.path.isfile(custom):
            return custom
        return builtin if os.path.isfile(builtin) else None
    if mode == CSL_BUILTIN:
        return builtin if os.path.isfile(builtin) else None
    # CSL_DOCUMENT: only supply the bundled default when the document has none
    has_csl = bool(re.search(r"^csl\s*:", yaml_text, re.M))
    if not has_csl and os.path.isfile(builtin):
        return builtin
    return None
