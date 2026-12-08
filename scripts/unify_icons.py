"""Keep every icon in the app on one set: Hairline Icons (MIT, hairlineui.com/icons), 16px outline.

Usage: python3 scripts/unify_icons.py <path-to-hairline-icons/svg/16>

* Every inline <svg data-icon="name"> in templates/ and static/js/ gets the set's own drawing and
  the set's stroke attributes, so the same icon looks the same on every page.
* A few hand-drawn icons without data-icon are recognised by their first path and swapped too.
* The icons in use are vendored into static/icons/hairline/ and static/js/vm-icons.js is rebuilt
  (VM.icon, VM.iconHtml and VM.toggleIconHtml for buttons whose icon changes on hover).
"""
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = Path(sys.argv[1])

# Hand-drawn icons, recognised by the start of their first drawing -> set icon.
SIGNATURES = [
    ('M9.75 2.25 L13.75 2.25 L13.75 6.25', 'expand'),
    ('<rect x="1.75" y="1.75" width="5" height="5"', 'layout-dashboard'),
    ('M10.5 2.5 L13.5 5.5 L6 13 L2.5 13.5', 'pencil'),
    ('<circle cx="8" cy="8" r="6.25"/><path d="M8 7.25v4', 'info'),
    ('<circle cx="4" cy="4.25" r="1.75"/>', 'sliders'),
]
# Always available to scripts, even when no template uses them yet.
EXTRA = ['pencil-off', 'star', 'star-off', 'pin', 'pin-off', 'bell', 'bell-off', 'eye', 'eye-off', 'tag', 'rocket', 'warning',
         'circle-check', 'pencil', 'activity', 'heart-crack', 'chevron-left', 'chevron-right', 'chevron-down',
         'chevron-up', 'chevrons-up-down', 'x', 'check', 'info', 'help', 'alert', 'expand', 'layout-dashboard',
         'sliders', 'trash', 'plus', 'copy', 'refresh', 'search', 'link', 'external-link', 'lock', 'user', 'users']
SET_ATTRS = 'xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"'
DROP = {'xmlns', 'viewBox', 'viewbox', 'fill', 'stroke', 'stroke-width', 'stroke-linecap', 'stroke-linejoin', 'data-icon', 'width', 'height'}


def drawing(name):
    path = SOURCE / f'{name}.svg'
    if not path.exists():
        raise SystemExit(f'Missing Hairline icon: {name}')
    inner = re.search(r'<svg[^>]*>(.*)</svg>', path.read_text(), re.S).group(1).strip()
    # Masks (the slash of "-off" icons) need ids that do not clash with other icons on the page.
    return re.sub(r'\b(m\d+)\b', lambda m: f'vmi-{name}-{m.group(1)}', inner) if 'mask' in inner else inner


def attrs_of(open_tag):
    return re.findall(r'([:\w-]+)\s*=\s*("[^"]*"|\'[^\']*\')', open_tag)


def rewrite(text, used, unknown, label):
    def repl(match):
        svg = match.group(0)
        open_tag = re.match(r'<svg\b[^>]*>', svg, re.S).group(0)
        inner = svg[len(open_tag):-len('</svg>')]
        if '${' in open_tag + inner or "' +" in svg or '" +' in svg or '{{' in inner or '{%' in inner:
            return svg  # built from data at runtime
        named = re.search(r'data-icon="([\w-]+)"', open_tag)
        name = named.group(1) if named else None
        if not name:
            flat = ' '.join(inner.split())
            for signature, candidate in SIGNATURES:
                if signature in flat:
                    name = candidate
                    break
        if not name:
            if 'viewBox="0 0 16 16"' in open_tag and inner.count('<') <= 4:
                unknown.append((label, flat[:90]))
            return svg
        used.add(name)
        kept = [f'{k}={v}' for k, v in attrs_of(open_tag) if k not in DROP]
        if not any(k.startswith('aria-') or k == 'role' for k, _ in attrs_of(open_tag)):
            kept.append('aria-hidden="true"')
        return f'<svg {SET_ATTRS} data-icon="{name}" {" ".join(kept)}>{drawing(name)}</svg>'
    return re.sub(r'<svg\b(?:(?!<svg\b).)*?</svg>', repl, text, flags=re.S)


def main():
    used, unknown = set(EXTRA), []
    files = sorted((ROOT / 'templates').glob('*.html')) + sorted((ROOT / 'static' / 'js').rglob('*.js'))
    for path in files:
        if path.name == 'vm-icons.js':
            continue
        before = path.read_text()
        after = rewrite(before, used, unknown, path.relative_to(ROOT))
        used.update(re.findall(r"VM\.(?:icon|iconHtml)\('([\w-]+)'", after))
        used.update(re.findall(r"toggleIconHtml\('([\w-]+)', '([\w-]+)'", after) and
                    [n for pair in re.findall(r"toggleIconHtml\('([\w-]+)', '([\w-]+)'", after) for n in pair])
        for table in re.findall(r"(?:ICONS|ACT_ICONS|FEED_ICONS|PULSE_ICON)\s*=\s*\{([^}]*)\}", after):
            used.update(re.findall(r":\s*'([\w-]+)'", table))
        if after != before:
            path.write_text(after)
    used = {name for name in used if (SOURCE / f'{name}.svg').exists()}
    target = ROOT / 'static' / 'icons' / 'hairline'
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    for name in sorted(used):
        shutil.copy(SOURCE / f'{name}.svg', target / f'{name}.svg')
    licence = SOURCE.parent.parent / 'LICENSE'
    if licence.exists():
        shutil.copy(licence, target / 'LICENSE')
    icons = {name: drawing(name) for name in sorted(used)}
    (ROOT / 'static' / 'js' / 'vm-icons.js').write_text(
        '/* Hairline Icons (MIT, https://hairlineui.com/icons), 16px outline set: the only icon set in the app.\n'
        ' * Generated by scripts/unify_icons.py; do not edit by hand.\n'
        ' * VM.icon(name, className) returns an <svg> element, VM.iconHtml its markup, and\n'
        ' * VM.toggleIconHtml(on, off) both icons of a toggle: hovering a pressed toggle shows "off". */\n'
        '(function (window, document) {\n'
        "    'use strict';\n"
        f'    const ICONS = {json.dumps(icons, indent=8)};\n'
        f"    const ATTRS = '{SET_ATTRS}';\n"
        '    function iconHtml(name, className) {\n'
        "        const known = Object.prototype.hasOwnProperty.call(ICONS, name) ? name : 'info';\n"
        "        return '<svg ' + ATTRS + ' data-icon=\"' + known + '\"' + (className ? ' class=\"' + className + '\"' : '') + ' aria-hidden=\"true\" focusable=\"false\">' + ICONS[known] + '</svg>';\n"
        '    }\n'
        '    function icon(name, className) {\n'
        "        const holder = document.createElement('span');\n"
        '        holder.innerHTML = iconHtml(name, className);\n'
        '        return holder.firstChild;\n'
        '    }\n'
        '    function toggleIconHtml(on, off) {\n'
        "        return iconHtml(on, 'vm-ico-on') + iconHtml(off, 'vm-ico-off');\n"
        '    }\n'
        '    window.VM = Object.assign(window.VM || {}, { icon: icon, iconHtml: iconHtml, toggleIconHtml: toggleIconHtml, ICONS: ICONS });\n'
        '}(window, document));\n')
    print(f'{len(used)} icons in the set')
    for item in unknown:
        print('NOT AN ICON FROM THE SET', *item)


if __name__ == '__main__':
    main()
