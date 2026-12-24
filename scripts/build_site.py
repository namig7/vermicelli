"""Build the public website (landing page, install guide, documentation, changelog) into a folder.

Usage:
    python3 scripts/build_site.py [output-dir]      # default: _site

The pages in site/ are Jinja templates. The documentation is rendered from the same
templates/docs/<language>.html the app shows, the changelog from CHANGELOG.md, the version from
APP_VERSION in core.py, and the screenshots and design tokens are copied from static/. So the
site never needs editing by hand for a release: rebuild it. GitHub Pages publishes it with
.github/workflows/pages.yml. Only Jinja is needed (it comes with Flask).
"""
import html
import re
import shutil
import sys
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / 'site'
STATIC = ROOT / 'static'
REPO = 'https://github.com/namig7/vermicelli'
DOCKER_HUB = 'https://hub.docker.com/r/namigg/vermicelli'
EXAMPLE_URL = 'https://vermicelli.example.com'

# The documentation pages: language, its own name, output file.
LANGUAGES = [('en', 'English', 'docs.html'), ('es', 'Español', 'docs-es.html'), ('ru', 'Русский', 'docs-ru.html')]
DOC_TEXT = {
    'en': {'title': 'Documentation', 'sub': 'Everything Vermicelli does, page by page, with screenshots.',
           'on_page': 'On this page', 'language': 'Language'},
    'es': {'title': 'Documentación', 'sub': 'Todo lo que hace Vermicelli, página a página, con capturas.',
           'on_page': 'En esta página', 'language': 'Idioma'},
    'ru': {'title': 'Документация', 'sub': 'Всё, что умеет Vermicelli, страница за страницей, со скриншотами.',
           'on_page': 'На этой странице', 'language': 'Язык'},
}


def app_version():
    match = re.search(r"^APP_VERSION\s*=\s*'([^']+)'", (ROOT / 'core.py').read_text(encoding='utf-8'), re.M)
    if not match:
        raise SystemExit('APP_VERSION not found in core.py')
    return match.group(1)


def icon(name):
    svg = (STATIC / 'icons' / 'hairline' / f'{name}.svg').read_text(encoding='utf-8').strip()
    return Markup(svg.replace('<svg ', '<svg aria-hidden="true" focusable="false" ', 1))


def shot(name, caption, eager=False):
    """One screenshot in both themes; the page shows the one that matches the theme."""
    alt = html.escape(re.sub(r'<[^>]+>', '', caption), quote=True)
    loading = '' if eager else ' loading="lazy"'
    imgs = ''.join(
        f'<img class="vm-shot-{theme}" src="assets/guide/{theme}/{name}.webp" width="1360" height="764" alt="{alt}"{loading}>'
        for theme in ('light', 'dark'))
    return Markup(f'<figure class="shot">{imgs}<figcaption>{caption}</figcaption></figure>')


def url_for(endpoint, filename=''):
    """Stand-in for Flask's url_for in the documentation templates: static files live under assets/."""
    if endpoint != 'static':
        raise ValueError(f'url_for({endpoint!r}) is not available on the website')
    return 'assets/' + filename


def inline_markdown(text):
    text = html.escape(text, quote=False)
    text = re.sub(r'`([^`]+)`', r'<code>\1</code>', text)
    text = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', text)
    text = re.sub(r'(?<![\w*])\*([^*]+)\*(?![\w*])', r'<em>\1</em>', text)
    return re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'<a href="\2">\1</a>', text)


def changelog_html():
    """CHANGELOG.md from the first version heading on: headings, paragraphs and lists."""
    lines = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8').splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith('## '))
    out, paragraph, in_list, in_version = [], [], False, False

    def flush():
        nonlocal paragraph, in_list
        if paragraph:
            out.append('<p>' + inline_markdown(' '.join(paragraph)) + '</p>')
            paragraph = []
        if in_list:
            out.append('</ul>')
            in_list = False

    for line in lines[start:]:
        if line.startswith('## '):
            flush()
            if in_version:
                out.append('</article>')
            version = line[3:].strip()
            out.append(f'<article class="release" id="v{html.escape(version)}"><h2>{inline_markdown(version)}</h2>')
            in_version = True
        elif line.startswith('### '):
            flush()
            out.append(f'<h3>{inline_markdown(line[4:].strip())}</h3>')
        elif line.startswith('- '):
            if paragraph:
                flush()
            if not in_list:
                out.append('<ul>')
                in_list = True
            out.append('<li>' + inline_markdown(line[2:].strip()) + '</li>')
        elif not line.strip():
            flush()
        else:
            paragraph.append(line.strip())
    flush()
    if in_version:
        out.append('</article>')
    return Markup('\n'.join(out))


def table_of_contents(body):
    toc = []
    for match in re.finditer(r'<section id="([^"]+)"(?: data-group="([^"]*)")?[^>]*>\s*<h2[^>]*>(.*?)</h2>', body, re.S):
        title = html.unescape(re.sub(r'<[^>]+>', '', match.group(3))).strip()
        toc.append((html.unescape(match.group(2) or ''), match.group(1), title))
    return toc


def build(out):
    # The output folder is replaced, so never let it be the repository, a parent of it or a source folder.
    if out == ROOT or out in ROOT.parents or out in (SITE, STATIC) or SITE in out.parents or STATIC in out.parents:
        raise SystemExit(f'Refusing to build into {out}: pick an empty or generated folder such as _site')
    if out.exists() and (out / '.git').exists():
        raise SystemExit(f'Refusing to build into {out}: it is a git checkout')
    if out.exists():
        shutil.rmtree(out)
    (out / 'assets' / 'guide').mkdir(parents=True)

    env = Environment(loader=FileSystemLoader([str(SITE), str(ROOT / 'templates')]),
                      autoescape=select_autoescape(['html']), trim_blocks=False, lstrip_blocks=False)
    env.globals.update(version=app_version(), repo=REPO, docker=DOCKER_HUB, root='', icon=icon, shot=shot, url_for=url_for)

    def write(name, template, **context):
        (out / name).write_text(env.get_template(template).render(**context), encoding='utf-8')

    write('index.html', 'index.html')
    write('install.html', 'install.html')
    write('changelog.html', 'changelog.html', changelog=changelog_html())
    for lang, _name, filename in LANGUAGES:
        body = env.get_template(f'docs/{lang}.html').render(
            base_url=EXAMPLE_URL, git_providers=['github', 'gitlab', 'bitbucket'], doc_language=lang)
        # Links to pages of the app point to their counterpart on the website (About holds the install commands).
        body = body.replace('href="/about"', 'href="install.html"')
        if re.search(r'href="/', body):
            raise SystemExit(f'docs/{lang}.html links to an app page the website does not have: map it in build_site.py')
        write(filename, 'docs.html', lang=lang, t=DOC_TEXT[lang], languages=LANGUAGES,
              toc=table_of_contents(body), body=Markup(body))

    for item in ('favicon.ico', '.nojekyll'):
        shutil.copy2(SITE / item, out / item)
    for item in (SITE / 'assets').iterdir():
        shutil.copy2(item, out / 'assets' / item.name)
    shutil.copy2(STATIC / 'css' / 'tokens.css', out / 'assets' / 'tokens.css')
    shutil.copy2(STATIC / 'css' / 'pages' / 'guide.css', out / 'assets' / 'guide.css')
    shutil.copy2(STATIC / 'public' / 'logo-vermicelli-128.png', out / 'assets' / 'logo.png')
    (out / 'assets' / 'js').mkdir()
    shutil.copy2(STATIC / 'js' / 'cicd-animation.js', out / 'assets' / 'js' / 'cicd-animation.js')
    for waves in ('waves-light.svg', 'waves-dark.svg'):
        shutil.copy2(STATIC / 'public' / waves, out / 'assets' / waves)
    for theme in ('light', 'dark'):
        shutil.copytree(STATIC / 'guide' / theme, out / 'assets' / 'guide' / theme)
    print(f'Built {out} (Vermicelli {app_version()})')


if __name__ == '__main__':
    build(Path(sys.argv[1] if len(sys.argv) > 1 else '_site').resolve())
