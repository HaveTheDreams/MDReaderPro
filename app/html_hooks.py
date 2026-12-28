"""Post-process rendered HTML: inline CSS, absolute image URLs, citation jump and polish."""
import os
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import paths, settings as app_settings

INLINE_CSS_ID = "mdreader-inline-css"
STYLE_ID = "mdreader-hooks-style"
SCRIPT_ID = "mdreader-hooks-script"
SCROLL_SCRIPT_ID = "mdreader-scroll-script"
FIGURE_SCRIPT_ID = "mdreader-figure-script"

CITATION_CSS = """
<style id="mdreader-hooks-style">
span.citation[data-cites]{cursor:pointer;color:var(--md-accent,#0969da);
 text-decoration:underline dotted rgba(9,105,218,.45)}
span.citation[data-cites]:hover{text-decoration:underline}
.mdreader-ref-focus{background:var(--md-highlight,#fff8c5) !important;
 box-shadow:0 0 0 3px rgba(255,212,0,.35)}
.mdreader-focus{background:var(--md-focus,#ddf4ff) !important;
 outline:2px solid var(--md-accent,#0969da)}
.mdreader-cite-tip{position:absolute;z-index:2147483000;max-width:460px;
 background:var(--md-surface,#fff);color:var(--md-text,#1f2328);
 border:1px solid var(--md-border,#d8dee4);border-radius:8px;
 padding:8px 12px;font-size:12px;line-height:1.7;
 box-shadow:var(--md-shadow,0 8px 24px rgba(0,0,0,.14))}
.mdreader-cite-tip-item+.mdreader-cite-tip-item{margin-top:8px;
 padding-top:8px;border-top:1px dashed var(--md-border,#d8dee4)}
</style>
"""

HOOKS_JS = """
<script id="mdreader-hooks-script">
(function(){
  function focusRef(span){
    var raw = span.getAttribute('data-cites') || '';
    var keys = raw.trim().split(/\\s+/).filter(Boolean);
    for (var i = 0; i < keys.length; i++) {
      var el = document.getElementById('ref-' + keys[i]);
      if (el) {
        el.scrollIntoView({behavior:'smooth', block:'center'});
        el.classList.remove('mdreader-ref-focus');
        void el.offsetWidth;
        el.classList.add('mdreader-ref-focus');
        setTimeout(function(){ el.classList.remove('mdreader-ref-focus'); }, 1800);
        return true;
      }
    }
    return false;
  }
  document.addEventListener('click', function(e){
    var t = e.target;
    var span = t && t.closest ? t.closest('span.citation[data-cites]') : null;
    if (span && focusRef(span)) { e.preventDefault(); }
  }, true);

  // Hover tooltip: show the cited bibliography entry below the citation number.
  var tipEl = null, tipSpan = null;
  function hideTip(){
    if (tipEl && tipEl.parentNode) { tipEl.parentNode.removeChild(tipEl); }
    tipEl = null;
    tipSpan = null;
  }
  function showTip(span){
    hideTip();
    var keys = (span.getAttribute('data-cites') || '').trim().split(/\\s+/).filter(Boolean);
    var entries = [];
    for (var i = 0; i < keys.length; i++) {
      var el = document.getElementById('ref-' + keys[i]);
      if (!el) { continue; }
      var text = (el.textContent || '').replace(/\\s+/g, ' ').trim();
      if (text) { entries.push(text); }
    }
    if (!entries.length) { return; }
    tipEl = document.createElement('div');
    tipEl.className = 'mdreader-cite-tip';
    for (var j = 0; j < entries.length; j++) {
      var row = document.createElement('div');
      row.className = 'mdreader-cite-tip-item';
      row.textContent = entries[j];
      tipEl.appendChild(row);
    }
    document.body.appendChild(tipEl);
    var rect = span.getBoundingClientRect();
    var left = rect.left + window.scrollX;
    var maxLeft = window.scrollX + document.documentElement.clientWidth - tipEl.offsetWidth - 12;
    if (left > maxLeft) { left = Math.max(12 + window.scrollX, maxLeft); }
    tipEl.style.left = left + 'px';
    tipEl.style.top = (rect.bottom + window.scrollY + 6) + 'px';
    tipSpan = span;
  }
  document.addEventListener('mouseover', function(e){
    var t = e.target;
    var span = t && t.closest ? t.closest('span.citation[data-cites]') : null;
    if (span && span !== tipSpan) { showTip(span); }
  }, true);
  document.addEventListener('mouseout', function(e){
    var t = e.target;
    var span = t && t.closest ? t.closest('span.citation[data-cites]') : null;
    if (span) { hideTip(); }
  }, true);
  window.addEventListener('scroll', hideTip, {passive:true});

  function polish(){
    var tables = document.querySelectorAll('table');
    for (var i = 0; i < tables.length; i++) {
      var t = tables[i], cells = t.querySelectorAll('tr:first-child td');
      if (cells.length === 2 && cells[1].getAttribute('style') &&
          cells[1].getAttribute('style').indexOf('right') >= 0 &&
          (cells[0].querySelector('math, .math') || cells[1].querySelector('math, .math'))) {
        t.classList.add('mdreader-eqn-table');
      }
    }
    var pres = document.querySelectorAll('pre');
    for (var j = 0; j < pres.length; j++) {
      if (pres[j].querySelector('.mdreader-copy-code')) continue;
      var btn = document.createElement('button');
      btn.className = 'mdreader-copy-code';
      btn.type = 'button';
      btn.textContent = '复制';
      btn.addEventListener('click', function(){
        var pre = this.parentNode;
        var code = pre.querySelector('code');
        var text = code ? code.innerText : pre.innerText;
        var ta = document.createElement('textarea');
        ta.value = text;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        try { document.execCommand('copy'); this.textContent = '已复制'; }
        catch (err) { this.textContent = '复制失败'; }
        document.body.removeChild(ta);
        var self = this;
        setTimeout(function(){ self.textContent = '复制'; }, 1500);
      });
      pres[j].appendChild(btn);
    }
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', polish);
  } else { polish(); }
})();
</script>
"""

FIGURE_JS = """
<script id="mdreader-figure-script">
(function(){
  // Figures that end up next to each other (each with its own number and
  // caption) are laid out side by side, like the two-up figures in thesis
  // templates. The same applies to an explicit ::: {.fig-row} container.
  function isPlainFigure(el){
    return el && el.tagName === 'FIGURE' && !el.classList.contains('subfigures');
  }
  function normalizeRow(row){
    row.classList.add('mdreader-fig-row');
    for (var i = 0; i < row.children.length; i++) {
      var fig = row.children[i];
      if (!isPlainFigure(fig)) { continue; }
      var img = fig.querySelector('img');
      var width = img ? (img.style.width || '') : '';
      if (width && width.charAt(width.length - 1) === '%') {
        fig.style.flex = '0 1 ' + width;
        img.style.width = '100%';
      }
    }
  }
  function layout(){
    var rows = document.querySelectorAll('div.fig-row');
    for (var r = 0; r < rows.length; r++) { normalizeRow(rows[r]); }
    var nodes = Array.prototype.slice.call(document.body.children);
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (!isPlainFigure(el)) { continue; }
      var group = [el];
      var j = i + 1;
      while (j < nodes.length && isPlainFigure(nodes[j])) { group.push(nodes[j]); j++; }
      if (group.length > 1) {
        var row = document.createElement('div');
        row.className = 'mdreader-fig-row';
        el.parentNode.insertBefore(row, el);
        for (var k = 0; k < group.length; k++) { row.appendChild(group[k]); }
        normalizeRow(row);
      }
      i = j - 1;
    }
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', layout);
  } else { layout(); }
})();
</script>
"""

SCROLL_JS = """
<script id="mdreader-scroll-script">
(function(){
  // Preview side of the editor <-> preview scroll sync. Python supplies a
  // source-line -> element-id map; this script converts it into pixel anchors
  // and interpolates between them (same idea as Markdown Preview Enhanced).
  var pendingMap = null;
  var tops = window.__mdreaderAnchors = [];
  var totalLines = 1;

  function maxScroll(){
    var d = document.documentElement || document.body;
    return Math.max(0, (d.scrollHeight || 0) - (window.innerHeight || 0));
  }
  function rebuild(){
    if (!pendingMap) { return; }
    var out = [];
    for (var i = 0; i < pendingMap.length; i++) {
      var el = document.getElementById(pendingMap[i].id);
      if (!el) { continue; }
      var r = el.getBoundingClientRect();
      out.push({line: pendingMap[i].line, top: r.top + window.scrollY});
    }
    out.sort(function(a, b){ return a.line - b.line; });
    tops = window.__mdreaderAnchors = out;
  }
  function lineToY(line){
    var max = maxScroll();
    if (!tops.length) {
      return Math.max(0, Math.min(max, (line / Math.max(1, totalLines)) * max));
    }
    if (line <= tops[0].line) {
      var head = tops[0].line > 0 ? (line / tops[0].line) : 0;
      return Math.max(0, Math.min(max, tops[0].top * head));
    }
    for (var i = 0; i < tops.length - 1; i++) {
      if (line >= tops[i].line && line <= tops[i + 1].line) {
        var span = tops[i + 1].line - tops[i].line;
        var t = span > 0 ? (line - tops[i].line) / span : 0;
        return tops[i].top + (tops[i + 1].top - tops[i].top) * t;
      }
    }
    var last = tops[tops.length - 1];
    var dLines = Math.max(1, totalLines - last.line);
    var dTop = Math.max(1, max - last.top);
    return Math.min(max, last.top + dTop * Math.min(1, (line - last.line) / dLines));
  }
  function yToLine(y){
    var max = maxScroll();
    if (!tops.length) {
      return totalLines * (max > 0 ? y / max : 0);
    }
    if (y <= tops[0].top) {
      return tops[0].top > 0 ? tops[0].line * (y / tops[0].top) : 0;
    }
    for (var i = 0; i < tops.length - 1; i++) {
      if (y >= tops[i].top && y <= tops[i + 1].top) {
        var span = tops[i + 1].top - tops[i].top;
        var t = span > 0 ? (y - tops[i].top) / span : 0;
        return tops[i].line + (tops[i + 1].line - tops[i].line) * t;
      }
    }
    var last = tops[tops.length - 1];
    var dTop = Math.max(1, max - last.top);
    var dLines = Math.max(1, totalLines - last.line);
    return last.line + dLines * Math.min(1, (y - last.top) / dTop);
  }
  window.__mdreaderSetMap = function(map){
    pendingMap = (map && map.anchors) || [];
    totalLines = Math.max(1, (map && map.lines) || 1);
    rebuild();
  };
  window.__mdreaderScrollToLine = function(line){
    var y = lineToY(Number(line) || 0);
    window.scrollTo({top: y, left: 0, behavior: 'instant'});
  };
  // Polled by Python (no scroll listener: QtWebEngine does not reliably emit
  // scroll events while the page is being laid out programmatically).
  window.__mdreaderTopLine = function(){
    return yToLine(window.scrollY);
  };
  var resizeTimer = null;
  window.addEventListener('resize', function(){
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(rebuild, 120);
  });
})();
</script>
"""

_IMG_SRC_RE = re.compile(r'(<img\b[^>]*\bsrc=["\'])([^"\']+)(["\'])', re.I)
_INLINE_CSS_RE = re.compile(r'<style id="' + INLINE_CSS_ID + r'">.*?</style>\s*', re.S)
_STYLE_RE = re.compile(r'<style id="' + STYLE_ID + r'">.*?</style>\s*', re.S)
_SCRIPT_RE = re.compile(r'<script id="' + SCRIPT_ID + r'">.*?</script>\s*', re.S)
_SCROLL_SCRIPT_RE = re.compile(r'<script id="' + SCROLL_SCRIPT_ID + r'">.*?</script>\s*', re.S)
_FIGURE_SCRIPT_RE = re.compile(r'<script id="' + FIGURE_SCRIPT_ID + r'">.*?</script>\s*', re.S)
_HTML_TAG_RE = re.compile(r'<html\b([^>]*)>', re.I)


def _resolve_image_src(src, md_dir):
    """Turn a relative image path into an absolute file:// URL.

    md_dir may be one directory or an ordered list of search directories
    (configured resource root first, then the Markdown file's own folder).
    """
    if not src or not md_dir:
        return src
    if src.startswith(("data:", "http:", "https:", "file:", "//")):
        return src
    rel = unquote(urlsplit(src).path)
    dirs = [md_dir] if isinstance(md_dir, str) else list(md_dir)
    for base in dirs:
        if not base:
            continue
        full = os.path.abspath(os.path.join(base, rel))
        if os.path.isfile(full):
            return Path(full).as_uri()
    return src


def _rewrite_images(html, md_dir):
    if not md_dir:
        return html
    return _IMG_SRC_RE.sub(
        lambda m: m.group(1) + _resolve_image_src(m.group(2), md_dir) + m.group(3),
        html,
    )


def _inline_css(theme):
    try:
        with open(paths.preview_css(), "r", encoding="utf-8") as f:
            css = f.read()
    except OSError:
        css = ""
    return '<style id="%s">\n%s\n</style>\n' % (INLINE_CSS_ID, css)


def apply(html_path, settings=None, md_dir=None):
    """Apply (or remove) interactive hooks and inline CSS on a rendered HTML file.

    Idempotent: repeated calls replace previously injected blocks so toggling
    the setting always takes effect even on a cached HTML path.
    """
    if not html_path or not os.path.isfile(html_path):
        return
    settings = settings or {}
    enabled = settings.get("citation_jump_enabled", True)
    theme = settings.get("theme", app_settings.THEME_LIGHT)
    if theme not in (app_settings.THEME_LIGHT, app_settings.THEME_DARK, app_settings.THEME_SYSTEM):
        theme = app_settings.THEME_LIGHT
    with open(html_path, "r", encoding="utf-8", errors="replace") as f:
        html = f.read()

    html = _INLINE_CSS_RE.sub("", html)
    html = _STYLE_RE.sub("", html)
    html = _SCRIPT_RE.sub("", html)
    html = _SCROLL_SCRIPT_RE.sub("", html)
    html = _FIGURE_SCRIPT_RE.sub("", html)
    html = _rewrite_images(html, md_dir)

    def _set_theme(match):
        attrs = re.sub(r'\s*data-mdreader-theme="[^"]*"', "", match.group(1))
        return '<html%s data-mdreader-theme="%s">' % (attrs, theme)
    html = _HTML_TAG_RE.sub(_set_theme, html, count=1)

    # Scroll sync must work even when citation jumping is disabled in settings,
    # so its script is injected independently of the citation hooks.
    inject = _inline_css(theme) + SCROLL_JS + FIGURE_JS + (CITATION_CSS + HOOKS_JS if enabled else "")
    if "</head>" in html:
        html = html.replace("</head>", inject + "</head>", 1)
    else:
        html = html + inject
    with open(html_path, "w", encoding="utf-8", errors="replace") as f:
        f.write(html)
