"""Pandoc-based rendering pipeline: Markdown -> HTML / DOCX.

Supports LaTeX math (native MathML for offline display), pandoc-crossref
figure/table/equation references with chapter numbering and right-aligned
equation numbers, subfigure grids, citeproc bibliography (BibTeX + CSL),
and live rendering from in-memory editor text via stdin.
"""
from html.parser import HTMLParser
import os
import re
import subprocess
import tempfile
import zipfile

from . import html_hooks, paths, settings as app_settings


def _run(cmd, cwd, input_text=None):
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    kwargs = {}
    if input_text is not None:
        kwargs["input"] = input_text
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=flags,
        timeout=300,
        **kwargs,
    )


def _front_matter_text(text):
    """Return the YAML front matter block (without delimiters), if any."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return ""
    out = []
    for line in lines[1:]:
        if line.strip() in ("---", "..."):
            break
        out.append(line)
    return "\n".join(out)


def _front_matter(md_path):
    with open(md_path, "r", encoding="utf-8", errors="replace") as f:
        return _front_matter_text(f.read())


def _has_yaml_key(yaml_text, key):
    return bool(re.search(r"^" + re.escape(key) + r"\s*:", yaml_text, re.M))


def _cache_dir():
    d = os.path.join(tempfile.gettempdir(), "MDReaderPro")
    os.makedirs(d, exist_ok=True)
    return d


def _crossref_yaml_arg(settings):
    """Build -M crossrefYaml=<path> from built-in config + settings overrides.

    Returns (arg_list, error_message). An explicit custom YAML in settings
    always takes precedence and is used verbatim.
    """
    custom = settings.get("crossref_yaml", "")
    if custom:
        if not os.path.isfile(custom):
            return None, "找不到交叉引用语言文件: " + custom
        return ["-M", "crossrefYaml=" + custom], None

    builtin = os.path.join(paths.app_dir(), "assets", "crossref-zh.yaml")
    try:
        with open(builtin, "r", encoding="utf-8") as f:
            base = f.read()
    except OSError:
        base = ""

    overrides = {
        "chapters": bool(settings.get("crossref_chapters", True)),
        "chaptersDepth": int(settings.get("crossref_chapters_depth", 1)),
        "autoEqnLabels": bool(settings.get("crossref_auto_eqn_labels", True)),
        "tableEqns": bool(settings.get("equation_right_align", True)),
        "subfigGrid": bool(settings.get("crossref_subfig_grid", True)),
    }
    lines = base.splitlines() if base.strip() else []
    for key, value in overrides.items():
        rendered = "%s: %s" % (key, "true" if value is True else ("false" if value is False else value))
        replaced = False
        for idx, line in enumerate(lines):
            if re.match(r"^" + re.escape(key) + r"\s*:", line):
                lines[idx] = rendered
                replaced = True
                break
        if not replaced:
            lines.append(rendered)
    resolved = os.path.join(_cache_dir(), "crossref-resolved.yaml")
    with open(resolved, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return ["-M", "crossrefYaml=" + resolved], None


def _build_args(md_input, yaml_text, md_dir, settings):
    cmd = [app_settings.resolve_pandoc(settings), md_input]

    crossref = app_settings.resolve_crossref(settings)
    if crossref:
        if crossref == paths.crossref_exe() and not os.path.isfile(crossref):
            return None, "找不到 pandoc-crossref: " + crossref
        cmd += ["--filter", crossref]
        if settings.get("crossref_chapters", True):
            cmd.append("--top-level-division=chapter")

    csl = app_settings.resolve_csl(settings, yaml_text)
    has_bib = _has_yaml_key(yaml_text, "bibliography") or _has_yaml_key(yaml_text, "references")
    configured_bibs = app_settings.resolve_bib_paths(settings)
    if configured_bibs:
        for bib in configured_bibs:
            if bib not in yaml_text:
                cmd += ["--bibliography=" + bib]
        has_bib = True
    if has_bib or csl:
        cmd.append("--citeproc")
        if csl:
            cmd += ["--csl", csl]

    search_dirs = [md_dir]
    assets_dir = os.path.join(paths.app_dir(), "assets")
    if os.path.isdir(assets_dir) and assets_dir not in search_dirs:
        search_dirs.append(assets_dir)
    cmd += ["--resource-path=" + os.pathsep.join(search_dirs)]

    if crossref:
        xref_args, err = _crossref_yaml_arg(settings)
        if err:
            return None, err
        cmd += xref_args
    return cmd, None


def _base_args(md_path, settings=None):
    settings = settings if settings is not None else app_settings.load()
    md_dir = os.path.dirname(os.path.abspath(md_path))
    cmd, err = _build_args(
        os.path.abspath(md_path), _front_matter(md_path), md_dir, settings
    )
    return cmd, md_dir, err


def _html_output_args(out_html):
    # CSS is inlined and relative image URLs are resolved in html_hooks.apply,
    # so --embed-resources is unnecessary (it inflated HTML to several MB).
    # No --toc: the outline dock and the heading anchors already cover navigation.
    return [
        "-o", out_html,
        "--standalone",
        "--math-method=mathml",
    ]


def _postprocess_html(html_path, settings, md_dir):
    html_hooks.apply(html_path, settings, md_dir)


def render_html(md_path, settings=None):
    """Render a Markdown file to a standalone HTML file with cached results.

    Returns (html_path, error_message). Uses native MathML so formulas render
    offline inside QtWebEngine and modern browsers.
    """
    if not os.path.isfile(md_path):
        return None, "文件不存在: " + md_path
    settings = settings if settings is not None else app_settings.load()
    md_path = os.path.abspath(md_path)
    stat = os.stat(md_path)
    fingerprint = app_settings.render_fingerprint(settings)
    key = "%s_%d_%d" % (fingerprint, stat.st_mtime_ns, stat.st_size)
    cache_dir = os.path.join(_cache_dir(), "cache")
    os.makedirs(cache_dir, exist_ok=True)
    out_html = os.path.join(cache_dir, safe_filename(md_path) + "." + key + ".html")
    if os.path.isfile(out_html):
        return out_html, None

    cmd, md_dir, err = _base_args(md_path, settings)
    if err:
        return None, err
    cmd += _html_output_args(out_html)
    result = _run(cmd, md_dir)
    if result.returncode != 0:
        return None, "Pandoc 渲染失败:\n" + (result.stderr.strip() or "未知错误")
    _postprocess_html(out_html, settings, md_dir)
    return out_html, None


def render_text(text, source_path, settings=None):
    """Render in-memory Markdown text using stdin, resolving assets relative to source_path.

    Returns (html_path, error_message). Used by the live editor preview so no
    temporary Markdown file needs to be written into the user's folder.
    """
    settings = settings if settings is not None else app_settings.load()
    source_path = os.path.abspath(source_path)
    md_dir = os.path.dirname(source_path)
    cmd, err = _build_args("-", _front_matter_text(text), md_dir, settings)
    if err:
        return None, err
    out_html = os.path.join(_cache_dir(), "live-preview.html")
    cmd += _html_output_args(out_html)
    result = _run(cmd, md_dir, input_text=text)
    if result.returncode != 0:
        return None, "Pandoc 渲染失败:\n" + (result.stderr.strip() or "未知错误")
    _postprocess_html(out_html, settings, md_dir)
    return out_html, None


_TC_BLOCK_RE = re.compile(r"<w:tc>.*?</w:tc>", re.S)
_TBL_BLOCK_RE = re.compile(r"<w:tbl>.*?</w:tbl>", re.S)
_CELL_TEXT_RE = re.compile(r"<(?:w|m):t(?:\s[^>]*)?>([^<]*)</(?:w|m):t>")
_EQ_NUMBER_RE = re.compile(r"^([（(])\s*(\d+)\s*[-\u2212\u2010\u2013\u2014\uff0d]\s*(\d+)\s*([）)])$")
_PG_SZ_RE = re.compile(r'<w:pgSz[^>]*w:w="(\d+)"')
_PG_MAR_RE = re.compile(r'<w:pgMar[^>]*w:left="(\d+)"[^>]*w:right="(\d+)"')
_MATH_RUN_RE = re.compile(r"<m:r>.*?</m:r>", re.S)
_WORD_RUN_RE = re.compile(r"<w:r\b[^>]*>.*?</w:r>", re.S)
# 12 pt, the body/math size used by the reference theses; explicit on every run
# so all letters of a formula share one size instead of inheriting mixed styles.
_EQ_FONT_SIZE = 24
_MATH_FONTS = ('<w:rFonts w:ascii="Cambria Math" w:eastAsia="宋体" '
               'w:hAnsi="Cambria Math" w:cs="Times New Roman" />')
_NUMBER_FONTS = ('<w:rFonts w:ascii="Times New Roman" w:eastAsia="宋体" '
                 'w:hAnsi="Times New Roman" w:cs="Times New Roman" />')
_CITATION_FONTS = ('<w:rFonts w:ascii="宋体" w:eastAsia="宋体" '
                   'w:hAnsi="宋体" w:cs="宋体" />')
_CITATION_TEXT_RE = re.compile(r"^[\d\s\[\]()（）〔〕、,，\-–—.]+$")
_EQ_NONE_BORDERS = (
    "<w:tblBorders>"
    '<w:top w:val="none" w:sz="0" w:space="0" w:color="auto" />'
    '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto" />'
    '<w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto" />'
    '<w:right w:val="none" w:sz="0" w:space="0" w:color="auto" />'
    '<w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto" />'
    '<w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto" />'
    "</w:tblBorders>"
)


def _cell_text(block):
    return "".join(_CELL_TEXT_RE.findall(block))


def _text_width(xml):
    """Width of the section text column in twips."""
    width, left, right = 11906, 1800, 1800
    section = re.search(r"<w:sectPr.*?</w:sectPr>", xml, re.S)
    if section:
        match = _PG_SZ_RE.search(section.group(0))
        if match:
            width = int(match.group(1))
        match = _PG_MAR_RE.search(section.group(0))
        if match:
            left, right = int(match.group(1)), int(match.group(2))
    return max(4000, width - left - right)


def _uniform_math_runs(math_xml):
    """Give every OMML run the same explicit font and size."""
    def fix(match):
        run = match.group(0)
        size = '<w:sz w:val="%d" /><w:szCs w:val="%d" />' % (_EQ_FONT_SIZE, _EQ_FONT_SIZE)
        if "<w:rPr>" in run:
            inner = run.split("<w:rPr>", 1)[1].split("</w:rPr>", 1)[0]
            if "<w:sz " in inner:
                return run
            fonts = "" if "<w:rFonts" in inner else _MATH_FONTS
            return run.replace("<w:rPr>", "<w:rPr>" + fonts + size, 1)
        if "<m:rPr>" in run:
            position = run.find("</m:rPr>") + len("</m:rPr>")
            return run[:position] + "<w:rPr>" + _MATH_FONTS + size + "</w:rPr>" + run[position:]
        return run.replace("<m:r>", "<m:r><w:rPr>" + _MATH_FONTS + size + "</w:rPr>", 1)

    return _MATH_RUN_RE.sub(fix, math_xml)


def _equation_table(equation_xml, first, second, open_paren, close_paren, xml):
    """Borderless three-column table: empty | centred formula | right-aligned number.

    Mirrors the layout used by the reference thesis templates so the formula is
    centred on the text column while the number stays at the right margin.
    """
    total = _text_width(xml)
    side = max(600, int(total * 0.12))
    middle = total - 2 * side
    size = '<w:sz w:val="%d" /><w:szCs w:val="%d" />' % (_EQ_FONT_SIZE, _EQ_FONT_SIZE)
    run_props = "<w:rPr>%s</w:rPr>" % size
    number_run = (
        '<w:r><w:rPr>%s%s</w:rPr>'
        '<w:t xml:space="preserve">%s%s</w:t><w:noBreakHyphen />'
        '<w:t xml:space="preserve">%s%s</w:t></w:r>'
        % (_NUMBER_FONTS, size, open_paren, first, second, close_paren)
    )
    grid = "".join('<w:gridCol w:w="%d" />' % width for width in (side, middle, side))
    return (
        '<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto" />' + _EQ_NONE_BORDERS +
        '<w:tblLayout w:type="fixed" /></w:tblPr><w:tblGrid>' + grid +
        "</w:tblGrid><w:tr>"
        # 左列留空
        '<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa" /></w:tcPr>'
        "<w:p><w:pPr>%s</w:pPr></w:p></w:tc>"
        # 中列公式居中
        '<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa" /></w:tcPr>'
        '<w:p><w:pPr><w:jc w:val="center" />%s</w:pPr>%s</w:p></w:tc>'
        # 右列编号右对齐
        '<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa" /></w:tcPr>'
        '<w:p><w:pPr><w:jc w:val="right" />%s</w:pPr>%s</w:p></w:tc>'
        "</w:tr></w:tbl>"
    ) % (side, run_props, middle, run_props,
         _uniform_math_runs(equation_xml), side, run_props, number_run)


def _rewrite_equation_tables(xml):
    """Turn crossref tableEqns tables into the three-column thesis layout."""
    replaced = [0]

    def fix_table(match):
        table = match.group(0)
        cells = _TC_BLOCK_RE.findall(table)
        if len(cells) != 2:
            return table
        equation = re.search(r"<m:oMath>.*?</m:oMath>", cells[0], re.S)
        number = _EQ_NUMBER_RE.match(_cell_text(cells[1]).strip())
        if not equation or not number:
            return table
        replaced[0] += 1
        return _equation_table(
            equation.group(0), number.group(2), number.group(3),
            number.group(1), number.group(4), xml,
        )

    return _TBL_BLOCK_RE.sub(fix_table, xml), replaced[0]


def _fontify_citation_superscripts(xml):
    """Render citation superscript numbers in 宋体 (Chinese body font)."""
    changed = [0]

    def fix(match):
        run = match.group(0)
        if "superscript" not in run:
            return run
        text = "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", run))
        if not text.strip() or not _CITATION_TEXT_RE.match(text.strip()):
            return run
        changed[0] += 1
        if "<w:rFonts" in run:
            return re.sub(r"<w:rFonts[^>]*/>", _CITATION_FONTS, run, count=1)
        if "<w:rStyle" in run:
            return re.sub(r"(<w:rStyle[^>]*/>)", r"\1" + _CITATION_FONTS, run, count=1)
        if "<w:rPr>" in run:
            return run.replace("<w:rPr>", "<w:rPr>" + _CITATION_FONTS, 1)
        return re.sub(r"(<w:r\b[^>]*>)", r"\1<w:rPr>" + _CITATION_FONTS + "</w:rPr>",
                      run, count=1)

    return _WORD_RUN_RE.sub(fix, xml), changed[0]


def _fix_docx_layout(docx_path):
    """Post-process a .docx: thesis-style equations and 宋体 citation numbers."""
    try:
        with zipfile.ZipFile(docx_path) as archive:
            names = archive.namelist()
            entries = {name: archive.read(name) for name in names}
        xml = entries["word/document.xml"].decode("utf-8")
    except (OSError, KeyError, zipfile.BadZipFile):
        return False
    fixed, equations = _rewrite_equation_tables(xml)
    fixed, citations = _fontify_citation_superscripts(fixed)
    if not equations and not citations:
        return False
    entries["word/document.xml"] = fixed.encode("utf-8")
    tmp_path = docx_path + ".tmp"
    with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            archive.writestr(name, entries[name])
    os.replace(tmp_path, docx_path)
    return True


def export_docx(md_path, output_path=None, settings=None):
    """Export a Markdown file to Word (.docx) with crossref and citations.

    Returns (docx_path, error_message).
    """
    if not os.path.isfile(md_path):
        return None, "文件不存在: " + md_path
    if not output_path:
        base = os.path.splitext(md_path)[0]
        output_path = base + ".docx"
    output_path = os.path.abspath(output_path)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    settings = settings if settings is not None else app_settings.load()
    cmd, md_dir, err = _base_args(md_path, settings)
    if err:
        return None, err

    ref_doc = settings.get("docx_reference_doc", "")
    if ref_doc:
        if not os.path.isfile(ref_doc):
            return None, "找不到 Word 模板文件: " + ref_doc
        cmd += ["--reference-doc=" + ref_doc]
    if settings.get("docx_toc"):
        cmd += ["--toc", "--toc-depth=3"]
    if settings.get("docx_number_sections"):
        cmd.append("--number-sections")
    if settings.get("docx_citation_links", True):
        # citeproc turns citation numbers into internal links to the matching
        # bibliography entry (Word hyperlinks with bookmarks added by pandoc).
        cmd += ["-M", "link-citations=true"]

    cmd += ["-o", output_path]
    result = _run(cmd, md_dir)
    if result.returncode != 0:
        return None, "Pandoc 导出 Word 失败:\n" + (result.stderr.strip() or "未知错误")
    _fix_docx_layout(output_path)
    return output_path, None


class _HeadingParser(HTMLParser):
    """Collect <h1>..<h6> tags and their pandoc-generated anchor ids."""

    _TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.headings = []
        self._level = None
        self._anchor = ""
        self._parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self._TAGS and self._level is None:
            self._level = int(tag[1])
            self._anchor = dict(attrs).get("id", "")
            self._parts = []

    def handle_endtag(self, tag):
        if self._level is not None and tag == "h" + str(self._level):
            text = " ".join("".join(self._parts).split())
            if text:
                self.headings.append({
                    "level": self._level,
                    "id": self._anchor,
                    "text": text,
                })
            self._level = None
            self._parts = []

    def handle_data(self, data):
        if self._level is not None:
            self._parts.append(data)


def extract_headings(html_path):
    """Return [{'level': int, 'id': str, 'text': str}, ...] from rendered HTML."""
    if not html_path or not os.path.isfile(html_path):
        return []
    parser = _HeadingParser()
    with open(html_path, "r", encoding="utf-8", errors="replace") as f:
        parser.feed(f.read())
    return parser.headings


def safe_filename(md_path):
    return re.sub(r"[^\w\u4e00-\u9fff.-]", "_", os.path.basename(md_path))
