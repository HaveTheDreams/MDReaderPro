"""Completion candidates and snippets for BibTeX citations and pandoc-crossref."""
import os
import re

from . import renderer, settings as app_settings

CROSSREF_KINDS = ("fig", "tbl", "eq", "lst", "sec")
_LABEL_RE = re.compile(r"\{#((?:fig|tbl|eq|lst|sec):[A-Za-z0-9_.:-]+)\}")
_BIB_ENTRY_RE = re.compile(r"^@\w+\s*\{\s*([^,\s}]+)", re.M)
_BIB_BLOCK_RE = re.compile(r"@\w+\s*\{\s*([^,\s}]+)([\s\S]*?)(?=\n@|\Z)")
_BIB_TITLE_RE = re.compile(r"\btitle\s*=\s*[{]?\s*[\"']?([^\n\"'}]+)", re.I)
_PREFIX_RE = re.compile(r"^(fig|tbl|eq|lst|sec):", re.I)
_KIND_NAMES = {"fig": "图", "tbl": "表", "eq": "公式", "lst": "代码", "sec": "章节"}

# Cache parsed .bib files by (absolute path, mtime_ns, size) to keep '@' snappy.
_BIB_CACHE = {}


def _split_bib_field(value):
    value = value.strip().strip("[]")
    parts = re.split(r"[,]\s*", value)
    return [p.strip().strip("\"'") for p in parts if p.strip().strip("\"'")]


def _read_bib_entries(path):
    """Return [(key, title)] for a BibTeX file, cached by mtime/size."""
    try:
        stat = os.stat(path)
        cache_key = (path, stat.st_mtime_ns, stat.st_size)
        if cache_key in _BIB_CACHE:
            return _BIB_CACHE[cache_key]
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
        entries = []
        seen = set()
        for key, body in _BIB_BLOCK_RE.findall(text):
            if key in seen:
                continue
            seen.add(key)
            m = _BIB_TITLE_RE.search(body)
            title = " ".join(m.group(1).split()) if m else ""
            if title.endswith(","):
                title = title[:-1].strip()
            entries.append((key, title))
        if len(_BIB_CACHE) > 64:
            _BIB_CACHE.clear()
        _BIB_CACHE[cache_key] = entries
        return entries
    except OSError:
        return []


def _read_bib_keys(path):
    return [key for key, _ in _read_bib_entries(path)]


def _bib_files(md_text, source_path, settings=None):
    front = renderer._front_matter_text(md_text)
    md_dir = os.path.dirname(os.path.abspath(source_path)) if source_path else ""
    paths = []
    for line in front.splitlines():
        m = re.match(r"^\s*bibliography\s*:\s*(.+)$", line)
        if m:
            for rel in _split_bib_field(m.group(1)):
                path = rel if os.path.isabs(rel) else os.path.join(md_dir, rel)
                path = os.path.abspath(path)
                if os.path.isfile(path) and path not in paths:
                    paths.append(path)
    for path in app_settings.resolve_bib_paths(settings):
        if path not in paths:
            paths.append(path)
    return paths, front


def bib_keys(md_text, source_path, settings=None):
    """Collect citation keys from YAML-declared .bib files, settings and inline references."""
    paths, front = _bib_files(md_text, source_path, settings)
    keys = []
    for path in paths:
        for key in _read_bib_keys(path):
            if key not in keys:
                keys.append(key)

    # Inline CSL YAML references: "- id: key" inside the front matter
    in_refs = False
    for line in front.splitlines():
        if re.match(r"^references\s*:", line):
            in_refs = True
            continue
        if in_refs and re.match(r"^\S", line):
            in_refs = False
        if in_refs:
            m = re.search(r"^\s*(?:-\s*)?id\s*:\s*['\"]?([A-Za-z0-9_:.-]+)", line)
            if m and m.group(1) not in keys:
                keys.append(m.group(1))
    return keys


def crossref_labels(md_text):
    """Collect defined pandoc-crossref labels (fig/tbl/eq/lst/sec)."""
    labels = []
    for label in _LABEL_RE.findall(md_text):
        if label not in labels:
            labels.append(label)
    return labels


def candidates(md_text, source_path, prefix="", settings=None):
    """Return sorted candidate names (without the leading '@') for a prefix."""
    prefix_lower = prefix.lower()
    typed = _PREFIX_RE.match(prefix_lower)
    if typed:
        kind = typed.group(1)
        pool = [x for x in crossref_labels(md_text) if x.lower().startswith(kind + ":")]
    else:
        pool = bib_keys(md_text, source_path, settings) + crossref_labels(md_text)
    return [x for x in pool if x.lower().startswith(prefix_lower)][:120]


def details(md_text, source_path, settings=None):
    """Human-readable hints shown on the right side of each completion row."""
    result = {}
    paths, front = _bib_files(md_text, source_path, settings)
    for path in paths:
        for key, title in _read_bib_entries(path):
            if len(title) > 46:
                title = title[:45] + "…"
            result.setdefault(key, title or "文献")
    # Inline CSL YAML references: "- id: key" inside the front matter
    in_refs = False
    for line in front.splitlines():
        if re.match(r"^references\s*:", line):
            in_refs = True
            continue
        if in_refs and re.match(r"^\S", line):
            in_refs = False
        if in_refs:
            m = re.search(r"^\s*(?:-\s*)?id\s*:\s*['\"]?([A-Za-z0-9_:.-]+)", line)
            if m:
                result.setdefault(m.group(1), "内联文献")
    for label in crossref_labels(md_text):
        kind = label.split(":", 1)[0].lower()
        result.setdefault(label, "交叉引用 · " + _KIND_NAMES.get(kind, kind))
    return result


def next_label(kind, md_text):
    """Generate an unused crossref label such as 'fig:new-1'."""
    used = set(x.lower() for x in crossref_labels(md_text))
    n = 1
    while True:
        label = "%s:new-%d" % (kind, n)
        if label not in used:
            return label
        n += 1


def snippet(kind, md_text):
    """Return a pandoc-crossref template using official syntax."""
    if kind == "fig":
        label = next_label("fig", md_text)
        return "![图标题](./assets/figure.png){#%s}\n" % label
    if kind == "tbl":
        label = next_label("tbl", md_text)
        return (
            "\n| 列 1 | 列 2 |\n| --- | --- |\n| 数据 | 数据 |\n"
            ": 表标题 {#%s}\n" % label
        )
    if kind == "eq":
        label = next_label("eq", md_text)
        return "\n$$\nE = mc^2\n$$ {#%s}\n" % label
    if kind == "lst":
        label = next_label("lst", md_text)
        return '\n```{#%s caption="代码标题"}\n# code\n```\n' % label
    if kind == "cite":
        return "@"
    return ""
