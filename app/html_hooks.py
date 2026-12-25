"""Post-process rendered HTML: inline CSS, absolute image URLs, citation jump and polish."""
import os
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import paths, settings as app_settings

INLINE_CSS_ID = "mdreader-inline-css"
STYLE_ID = "mdreader-hooks-style"
SCRIPT_ID = "mdreader-hooks-script"

CITATION_CSS = """
<style id="mdreader-hooks-style">
span.citation[data-cites]{cursor:pointer;color:var(--md-accent,#0969da);
 text-decoration:underline dotted rgba(9,105,218,.45)}
span.citation[data-cites]:hover{text-decoration:underline}
.mdreader-ref-focus{background:var(--md-highlight,#fff8c5) !important;
 box-shadow:0 0 0 3px rgba(255,212,0,.35)}
.mdreader-focus{background:var(--md-focus,#ddf4ff) !important;
 outline:2px solid var(--md-accent,#0969da)}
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

_IMG_SRC_RE = re.compile(r'(<img\b[^>]*\bsrc=["\'])([^"\']+)(["\'])', re.I)
_INLINE_CSS_RE = re.compile(r'<style id="' + INLINE_CSS_ID + r'">.*?</style>\s*', re.S)
_STYLE_RE = re.compile(r'<style id="' + STYLE_ID + r'">.*?</style>\s*', re.S)
_SCRIPT_RE = re.compile(r'<script id="' + SCRIPT_ID + r'">.*?</script>\s*', re.S)
_HTML_TAG_RE = re.compile(r'<html\b([^>]*)>', re.I)


def _resolve_image_src(src, md_dir):
    """Turn a relative image path into an absolute file:// URL."""
    if not src or not md_dir:
        return src
    if src.startswith(("data:", "http:", "https:", "file:", "//")):
        return src
    rel = unquote(urlsplit(src).path)
    full = os.path.abspath(os.path.join(md_dir, rel))
    if not os.path.isfile(full):
        return src
    return Path(full).as_uri()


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
    html = _rewrite_images(html, md_dir)

    def _set_theme(match):
        attrs = re.sub(r'\s*data-mdreader-theme="[^"]*"', "", match.group(1))
        return '<html%s data-mdreader-theme="%s">' % (attrs, theme)
    html = _HTML_TAG_RE.sub(_set_theme, html, count=1)

    inject = _inline_css(theme) + (CITATION_CSS + HOOKS_JS if enabled else "")
    if "</head>" in html:
        html = html.replace("</head>", inject + "</head>", 1)
    else:
        html = html + inject
    with open(html_path, "w", encoding="utf-8", errors="replace") as f:
        f.write(html)
