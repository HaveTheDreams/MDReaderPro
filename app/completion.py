"""Completion candidates and snippets for BibTeX citations and pandoc-crossref.

Behaviour follows the VS Code "Pandoc Citer" extension (notZaki/PandocCiter):
the query typed after `@` is matched case-insensitively as a substring of the
cite key and the configured bibliographic fields (author, title, journal,
container-title, publisher, booktitle, year), cross-references show their real
caption/title as the hint, and hovering a citation shows its documentation.
"""
import json
import os
import re

from . import renderer, settings as app_settings

CROSSREF_KINDS = ("fig", "tbl", "eq", "lst", "sec")
# Default PandocCiter.CitationFormat: shown as hints, hover docs and searched.
DEFAULT_CITATION_FIELDS = (
    "author", "title", "journal", "container-title",
    "publisher", "booktitle", "year",
)
_LABEL_RE = re.compile(
    r"\{#((?:fig|tbl|eq|lst|sec):[A-Za-z0-9_.:-]+)[^}]*\}"
)
_KIND_NAMES = {"fig": "图", "tbl": "表", "eq": "公式", "lst": "代码", "sec": "章节"}

# Cache parsed bibliography entries by (absolute path, mtime_ns, size).
_BIB_CACHE = {}


def citation_fields(settings=None):
    """Fields used for completion filtering / hints / hover (CitationFormat)."""
    raw = (settings or {}).get("citation_format", "")
    fields = []
    for part in re.split(r"[,;]", raw or ""):
        name = part.strip().lower()
        if name and name not in fields:
            fields.append(name)
    return tuple(fields) or DEFAULT_CITATION_FIELDS


def _split_bib_field(value):
    value = str(value or "").strip().strip("[]")
    parts = re.split(r"[,]\s*", value)
    return [p.strip().strip("\"'") for p in parts if p.strip().strip("\"'")]


def _clean_bib_value(value):
    """Strip protective braces and collapse whitespace (PandocCiter style)."""
    value = re.sub(r"\{+([^\\{}]+)\}+", r"\1", value or "")
    value = value.replace("\\{", "{").replace("\\}", "}")
    return " ".join(value.split())


def _normalize_fields(fields):
    """Add BibTeX/CSL aliases (date -> year, journaltitle -> journal)."""
    if not fields.get("year") and fields.get("date"):
        match = re.search(r"\d{4}", fields["date"])
        if match:
            fields["year"] = match.group(0)
    if not fields.get("journal"):
        journal = fields.get("journaltitle") or fields.get("shortjournal")
        if journal:
            fields["journal"] = journal
    if not fields.get("container-title"):
        container = fields.get("journaltitle") or fields.get("journal")
        if container:
            fields["container-title"] = container
    return fields


def _parse_bib_fields(body):
    """Parse `name = value` pairs from a BibTeX entry body."""
    fields = {}
    index = 0
    length = len(body)
    name_re = re.compile(r"\s*([A-Za-z][\w:-]*)\s*=\s*")
    while index < length:
        while index < length and body[index] in " \t\r\n,":
            index += 1
        if index >= length:
            break
        match = name_re.match(body, index)
        if not match:
            break
        name = match.group(1).lower()
        index = match.end()
        parts = []
        while True:
            while index < length and body[index].isspace():
                index += 1
            if index >= length:
                break
            char = body[index]
            if char == "{":
                depth = 1
                start = index + 1
                index += 1
                while index < length and depth:
                    current = body[index]
                    if current == "\\":
                        index += 2
                        continue
                    if current == "{":
                        depth += 1
                    elif current == "}":
                        depth -= 1
                    index += 1
                parts.append(body[start:index - 1] if depth == 0 else body[start:])
            elif char == '"':
                start = index + 1
                index += 1
                braces = 0
                while index < length:
                    current = body[index]
                    if current == "\\":
                        index += 2
                        continue
                    if current == "{":
                        braces += 1
                    elif current == "}":
                        braces = max(0, braces - 1)
                    elif current == '"' and braces == 0:
                        break
                    index += 1
                parts.append(body[start:index])
                index += 1
            else:
                start = index
                while index < length and body[index] not in ",\r\n":
                    index += 1
                parts.append(body[start:index].strip())
            while index < length and body[index].isspace():
                index += 1
            if index < length and body[index] == "#":
                index += 1
                continue
            break
        value = _clean_bib_value("".join(parts))
        if name not in fields and value:
            fields[name] = value
        while index < length and body[index] != ",":
            index += 1
        if index < length:
            index += 1
    return _normalize_fields(fields)


def _iter_bib_blocks(text):
    """Yield (key, body, line) for each BibTeX entry, skipping @comment/@string."""
    position = 0
    length = len(text)
    while position < length:
        match = re.search(r"@(\w+)\s*([{(])", text[position:])
        if not match:
            break
        entry_type = match.group(1).lower()
        opener = match.group(2)
        closer = "}" if opener == "{" else ")"
        entry_start = position + match.start()
        start = position + match.end()
        depth = 1
        index = start
        while index < length and depth:
            current = text[index]
            if current == "\\":
                index += 2
                continue
            if current == opener:
                depth += 1
            elif current == closer:
                depth -= 1
            index += 1
        body = text[start:index - 1] if depth == 0 else text[start:]
        position = index
        if entry_type in ("comment", "preamble", "string"):
            continue
        key, comma, rest = body.partition(",")
        key = key.strip()
        if key and comma:
            line = text.count("\n", 0, entry_start) + 1
            yield key, rest, line


def _parse_bibtex(text):
    entries = []
    seen = set()
    for key, body, line in _iter_bib_blocks(text):
        if key in seen:
            continue
        seen.add(key)
        entries.append({"key": key, "fields": _parse_bib_fields(body), "line": line})
    return entries


def _parse_csl_json(text):
    try:
        data = json.loads(text)
    except ValueError:
        return []
    if isinstance(data, dict):
        data = data.get("items") if isinstance(data.get("items"), list) else [data]
    if not isinstance(data, list):
        return []
    entries = []
    seen = set()

    def join_names(value):
        names = []
        for person in value or []:
            if isinstance(person, dict):
                name = " ".join(x for x in (person.get("family"), person.get("given")) if x)
                name = name or person.get("literal", "")
            else:
                name = str(person)
            if name.strip():
                names.append(name.strip())
        return " and ".join(names)

    for item in data:
        if not isinstance(item, dict):
            continue
        key = str(item.get("id") or item.get("key") or "").strip()
        if not key or key in seen:
            continue
        seen.add(key)
        raw = {}
        author = join_names(item.get("author") or item.get("editor") or item.get("contributor"))
        if author:
            raw["author"] = author
        for field in ("title", "container-title", "publisher", "booktitle"):
            value = item.get(field)
            if isinstance(value, str) and value.strip():
                raw[field] = " ".join(value.split())
        if isinstance(item.get("journal"), str):
            raw["journal"] = " ".join(item["journal"].split())
        issued = item.get("issued")
        year = item.get("year")
        if not year and isinstance(issued, dict):
            date_parts = issued.get("date-parts")
            if isinstance(date_parts, list) and date_parts and date_parts[0]:
                year = date_parts[0][0]
            elif issued.get("raw"):
                year = str(issued["raw"])[:4]
        if year:
            raw["year"] = str(year)
        line_match = re.search(
            r'"id"\s*:\s*"' + re.escape(key) + r'"', text
        )
        line = text.count("\n", 0, line_match.start()) + 1 if line_match else 1
        entries.append({"key": key, "fields": _normalize_fields(raw), "line": line})
    return entries


def _read_bib_entries(path):
    """Return [{'key', 'fields', 'file', 'line'}] for .bib/.json, cached by mtime."""
    try:
        stat = os.stat(path)
        cache_key = (path, stat.st_mtime_ns, stat.st_size)
        if cache_key in _BIB_CACHE:
            return _BIB_CACHE[cache_key]
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
        if path.lower().endswith(".json"):
            entries = _parse_csl_json(text)
        else:
            entries = _parse_bibtex(text)
        for entry in entries:
            entry["file"] = path
        if len(_BIB_CACHE) > 64:
            _BIB_CACHE.clear()
        _BIB_CACHE[cache_key] = entries
        return entries
    except OSError:
        return []


def _read_bib_keys(path):
    return [entry["key"] for entry in _read_bib_entries(path)]


def _existing_bib_path(path):
    """PandocCiter behaviour: accept `refs` as `refs.json` or `refs.bib` too."""
    for candidate in (path, path + ".json", path + ".bib"):
        if os.path.isfile(candidate):
            return os.path.abspath(candidate)
    return ""


def _declared_bib_paths(front, base_dir):
    """Resolve YAML `bibliography` entries against one or more base folders."""
    bases = [base_dir] if isinstance(base_dir, str) else list(base_dir)
    declared = []
    lines = front.splitlines()
    index = 0
    while index < len(lines):
        match = re.match(r"^\s*bibliography\s*:\s*(.*)$", lines[index])
        if not match:
            index += 1
            continue
        value = match.group(1).strip()
        # Multi-line inline list: bibliography: [a.bib,\n  b.bib]
        while value.startswith("[") and "]" not in value and index + 1 < len(lines):
            index += 1
            value += " " + lines[index].strip()
        if value:
            declared.extend(_split_bib_field(value))
        else:
            # YAML block list:
            # bibliography:
            #   - a.bib
            #   - b.bib
            index += 1
            while index < len(lines) and re.match(r"^\s*-\s+", lines[index]):
                block = re.sub(r"^\s*-\s+", "", lines[index]).strip()
                declared.extend(_split_bib_field(block))
                index += 1
            continue
        index += 1
    paths = []
    for rel in declared:
        if os.path.isabs(rel):
            candidates = [rel]
        else:
            candidates = [os.path.join(base, rel) for base in bases if base]
        for path in candidates:
            found = _existing_bib_path(path)
            if found:
                if found not in paths:
                    paths.append(found)
                break
    return paths


def _bib_files(md_text, source_path, settings=None):
    front = renderer._front_matter_text(md_text)
    settings = settings or {}
    md_dir = os.path.dirname(os.path.abspath(source_path)) if source_path else ""
    paths = _declared_bib_paths(front, renderer._resource_dirs(md_dir, settings))

    # PandocCiter.RootFile: a master document whose YAML bibliography is shared
    # by chapter files that have no bibliography entry of their own.
    root_file = settings.get("root_file", "")
    if root_file and os.path.isfile(root_file):
        try:
            with open(root_file, "r", encoding="utf-8", errors="replace") as f:
                root_front = renderer._front_matter_text(f.read())
            root_dirs = renderer._resource_dirs(os.path.dirname(os.path.abspath(root_file)), settings)
            for path in _declared_bib_paths(root_front, root_dirs):
                if path not in paths:
                    paths.append(path)
        except OSError:
            pass

    # PandocCiter.DefaultBib(s) equivalent: the user's default bibliography list.
    for raw in app_settings.split_paths(settings.get("bib_paths", "")):
        found = _existing_bib_path(os.path.abspath(os.path.expanduser(raw)))
        if found and found not in paths:
            paths.append(found)
    return paths, front


def _bib_entries(md_text, source_path, settings=None):
    paths, _ = _bib_files(md_text, source_path, settings)
    entries = []
    seen = set()
    for path in paths:
        for entry in _read_bib_entries(path):
            if entry["key"] in seen:
                continue
            seen.add(entry["key"])
            entries.append(entry)
    return entries


def bib_keys(md_text, source_path, settings=None):
    """Collect citation keys from YAML-declared .bib files and settings."""
    keys = [entry["key"] for entry in _bib_entries(md_text, source_path, settings)]

    # Inline CSL YAML references: "- id: key" inside the front matter
    _, front = _bib_files(md_text, source_path, settings)
    for key in _inline_references(front):
        if key not in keys:
            keys.append(key)
    return keys


def _inline_references(front):
    """Inline CSL YAML references: "- id: key" inside the front matter."""
    refs = []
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
                refs.append(m.group(1))
    return refs


def _crossref_detail(md_text, match, label):
    """Extract the caption/title of a cross-reference definition."""
    kind = label.split(":", 1)[0].lower()
    line_start = md_text.rfind("\n", 0, match.start()) + 1
    line_end = md_text.find("\n", match.end())
    line = md_text[line_start:len(md_text) if line_end < 0 else line_end]
    before = line[:max(0, match.start() - line_start)]
    if kind == "fig":
        # Use the image immediately before this attribute (several images may
        # share one line, e.g. subfigures). Alt text itself may contain
        # brackets like [@citation], so scan from the last `![` to the last
        # `](` instead of using a strict [^\]]* pattern.
        starts = [m.end() for m in re.finditer(r"!\[", before)]
        if starts:
            end = before.rfind("](")
            if end > starts[-1]:
                alt = before[starts[-1]:end].strip()
                if alt:
                    return alt
        # Sub-figure group: ::: {#fig:group} ... caption paragraph ... :::
        if before.strip().startswith(":::"):
            block = md_text[line_end + 1 if line_end >= 0 else len(md_text):].splitlines()
            candidates = []
            for row in block[:30]:
                stripped = row.strip()
                if stripped.startswith(":::"):
                    break
                if not stripped or stripped.startswith("!["):
                    continue
                candidates.append(stripped)
            if candidates:
                return _clean_bib_value(candidates[-1])
        return ""
    elif kind == "tbl":
        caption = re.match(r"^\s*:\s*(.+?)\s*\{", line)
        if caption and caption.group(1).strip():
            return caption.group(1).strip()
    elif kind == "sec":
        heading = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*\{", line)
        if heading and heading.group(1).strip():
            return re.sub(r"[*_`~]", "", heading.group(1)).strip()
    elif kind == "lst":
        caption = re.search(r"caption\s*=\s*[\"']([^\"']+)[\"']", line)
        if caption:
            return caption.group(1).strip()
        caption = re.match(r"^\s*:\s*(.+?)\s*\{", line)
        if caption and caption.group(1).strip():
            return caption.group(1).strip()
        return ""
    elif kind == "eq":
        prefix = md_text[:match.start()]
        close = prefix.rfind("$$")
        if close >= 0:
            opening = prefix.rfind("$$", 0, close)
            if opening >= 0:
                formula = " ".join(prefix[opening + 2:close].split())
                formula = formula.replace("$$", " ").strip()
                if formula:
                    return formula
        return ""
    return ""


def crossref_entries(md_text, mode="full"):
    """Return [(label, detail)] for each defined crossref label, in doc order."""
    if mode == "none":
        return []
    seen = set()
    result = []
    for match in _LABEL_RE.finditer(md_text or ""):
        label = match.group(1)
        if label in seen:
            continue
        seen.add(label)
        detail = ""
        if mode != "minimal":
            detail = _crossref_detail(md_text, match, label)
            if not detail:
                kind = label.split(":", 1)[0].lower()
                detail = "交叉引用 · " + _KIND_NAMES.get(kind, kind)
        result.append((label, detail))
    return result


def crossref_labels(md_text):
    """Collect defined pandoc-crossref labels (fig/tbl/eq/lst/sec)."""
    return [label for label, _ in crossref_entries(md_text)]


def _search_text(text):
    return " ".join(text.split()).lower()


def _crossref_mode(settings):
    mode = str((settings or {}).get("crossref_mode", "full") or "full").lower()
    return mode if mode in ("full", "minimal", "none") else "full"


def candidates(md_text, source_path, prefix="", settings=None):
    """Return keys matching `prefix` (substring of key or any indexed field).

    Mirrors PandocCiter: after `@` the typed query is matched as a
    case-insensitive substring against the cite key plus the configured
    CitationFormat fields (author, title, journal, container-title, publisher,
    booktitle, year), and against the cross-reference label + caption.
    """
    query = prefix.lower()
    fields_cfg = citation_fields(settings)
    result = []
    seen = set()
    for entry in _bib_entries(md_text, source_path, settings):
        fields = entry["fields"]
        haystack = " ".join(
            [entry["key"]] + [fields.get(name, "") for name in fields_cfg]
        ).lower()
        if query and query not in haystack:
            continue
        if entry["key"] in seen:
            continue
        seen.add(entry["key"])
        result.append(entry["key"])

    # Inline CSL YAML references only expose their id in the front matter.
    _, front = _bib_files(md_text, source_path, settings)
    for key in _inline_references(front):
        if key in seen:
            continue
        if query and query not in key.lower():
            continue
        seen.add(key)
        result.append(key)

    for label, detail in crossref_entries(md_text, _crossref_mode(settings)):
        if label in seen:
            continue
        if query and query not in _search_text(label + " " + detail):
            continue
        seen.add(label)
        result.append(label)
    return result


def _truncate(text, limit=46):
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _bib_hint(fields, settings=None):
    for name in ("title", "author", "journal"):
        if fields.get(name):
            return fields[name]
    for name in citation_fields(settings):
        if fields.get(name):
            return fields[name]
    return ""


def details(md_text, source_path, settings=None):
    """Human-readable hints shown on the right side of each completion row."""
    result = {}
    for entry in _bib_entries(md_text, source_path, settings):
        hint = _bib_hint(entry["fields"], settings) or "文献"
        result.setdefault(entry["key"], _truncate(hint))
    _, front = _bib_files(md_text, source_path, settings)
    for key in _inline_references(front):
        result.setdefault(key, "内联文献")
    for label, detail in crossref_entries(md_text, _crossref_mode(settings)):
        result.setdefault(label, _truncate(detail or label, 60))
    return result


def entry_info(md_text, source_path, key, settings=None):
    """Look up one citation / label for hover documentation and go-to-definition."""
    if not key:
        return None
    for entry in _bib_entries(md_text, source_path, settings):
        if entry["key"] == key:
            return {
                "kind": "bib",
                "key": key,
                "fields": entry["fields"],
                "file": entry.get("file", ""),
                "line": entry.get("line", 1),
            }
    _, front = _bib_files(md_text, source_path, settings)
    if key in _inline_references(front):
        return {"kind": "inline", "key": key, "fields": {}, "file": "", "line": 1}
    for label, detail in crossref_entries(md_text, "full"):
        if label == key:
            return {"kind": "crossref", "key": label, "fields": {}, "detail": detail}
    return None


def documentation(md_text, source_path, key, settings=None):
    """Multi-line documentation shown when hovering a citation (PandocCiter hover)."""
    info = entry_info(md_text, source_path, key, settings)
    if not info:
        return ""
    if info["kind"] == "bib":
        lines = []
        for name in citation_fields(settings):
            value = info["fields"].get(name)
            if value:
                label = name[:1].upper() + name[1:]
                lines.append("%s: %s" % (label, value))
        if not lines:
            lines.append("文献: " + key)
        return "\n".join(lines)
    if info["kind"] == "inline":
        return "内联文献：" + key
    detail = info.get("detail") or ""
    kind = key.split(":", 1)[0].lower()
    label = _KIND_NAMES.get(kind, kind)
    return ("%s：%s" % (label, detail)) if detail else label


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
