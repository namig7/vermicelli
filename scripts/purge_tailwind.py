"""Build static/css/tailwind.css: the Tailwind 2.2.19 rules Vermicelli actually uses.

Usage:
    python3 scripts/purge_tailwind.py path/to/tailwind.min.css

Get the full stylesheet from the tailwindcss@2.2.19 npm package (dist/tailwind.min.css).
The script keeps every rule whose classes appear in templates/, static/js/ or the Python
routes, so run it again after adding new utility classes to markup.
"""
import re
import sys
import glob
from pathlib import Path

if len(sys.argv) != 2:
    sys.exit(__doc__)
root = Path(__file__).resolve().parent.parent
src, dst = Path(sys.argv[1]), root / 'static' / 'css' / 'tailwind.css'
files = [*glob.glob(f'{root}/templates/**/*.html', recursive=True), *glob.glob(f'{root}/static/js/**/*.js', recursive=True),
         f'{root}/core.py', *glob.glob(f'{root}/blueprints/*.py')]
tokens = set()
for f in files:
    tokens |= set(re.findall(r'[A-Za-z0-9_:/.\-\[\]%]+', Path(f).read_text(errors='ignore')))
css = src.read_text()
css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)

def parse(s, i=0):
    """Return list of (prelude, body|children) until matching '}' and index."""
    out = []
    while i < len(s):
        if s[i] == '}': return out, i + 1
        j = s.index('{', i)
        prelude = s[i:j].strip()
        if prelude.startswith('@media') or prelude.startswith('@supports'):
            kids, i = parse(s, j + 1); out.append((prelude, kids))
        else:
            depth, k = 1, j + 1
            while depth:
                depth += {'{': 1, '}': -1}.get(s[k], 0); k += 1
            out.append((prelude, s[j + 1:k - 1])); i = k
        while i < len(s) and s[i] in ' \n\t': i += 1
    return out, i

def classes(selector):
    return [c.replace('\\', '') for c in re.findall(r'\.((?:\\.|[A-Za-z0-9_-])+)', selector)]

def keep_selector(sel):
    cls = classes(sel)
    if not cls: return True                      # element / base rule
    if sel.strip().startswith(('.group:hover', '.group:focus')):
        cls = cls[1:]
    return all(c in tokens or c == 'group' for c in cls) and bool(cls or True)

kept = removed = 0
def emit(nodes):
    global kept, removed
    out = []
    for prelude, body in nodes:
        if isinstance(body, list):
            inner = emit(body)
            if inner: out.append(f'{prelude}{{{inner}}}')
        elif prelude.startswith('@keyframes') or prelude.startswith('@font-face') or prelude.startswith('@'):
            out.append(f'{prelude}{{{body}}}')
        else:
            sels = [x for x in prelude.split(',') if keep_selector(x)]
            if sels: out.append(f"{','.join(sels)}{{{body}}}"); kept += 1
            else: removed += 1
    return ''.join(out)

tree, _ = parse(css)
result = emit(tree)
dst.write_text('/*! Tailwind CSS v2.2.19 | MIT License | https://tailwindcss.com — purged to the classes Vermicelli uses.\n'
               '    Regenerate after adding utility classes: python3 scripts/purge_tailwind.py <tailwind.min.css> */\n' + result + '\n')
print('kept', kept, 'removed', removed, 'bytes', len(result))
