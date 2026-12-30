"""Build the project cards and link buttons in assets/projects, and their README block.

Each one uses the project's own icon from assets/projects/icons and comes in a dark and a light
version. The links are written between the projects markers in README.md.

    python scripts/build-project-cards.py
"""
import base64
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / 'assets' / 'projects'
START, END = '<!-- projects:start -->', '<!-- projects:end -->'
WIDTH, HEIGHT = 400, 164
TILE = '#efe7d8'
SANS = "'Segoe UI',-apple-system,BlinkMacSystemFont,'Noto Sans',Helvetica,Arial,sans-serif"

# Same colors as scripts/update-signal.py.
THEMES = {
    '': dict(card='#1b2133', border='#45455f', ink='#f1e9dc', text='#d3cde6', accent='#a79bd6', shadow='#a79bd6', posters='#111723'),
    '-light': dict(card='#faf8fe', border='#cbc3e0', ink='#211c36', text='#4a4560', accent='#6a59a8', shadow='#b9addf', posters='#ffffff'),
}

# id, icon file, tile color ('' for none), icon size, name, role, link, description lines
CARDS = [
    ('codefair', 'codefair.png', '', 48, 'Codefair', 'Project lead', 'https://codefair.io',
     ['GitHub App and web platform that helps', 'maintainers improve metadata, automate FAIR', 'checks and archive releases.']),
    ('posters-science', 'posters-science.svg', 'posters', 38, 'Posters.science', 'FAIR Data Innovations Hub', 'https://posters.science',
     ['Open platform for publishing, finding and', 'citing scientific posters.']),
    ('poster2json', 'poster2json.svg', TILE, 38, 'poster2json', 'FAIR Data Innovations Hub', 'https://github.com/fairdataihub/poster2json',
     ['Python pipeline that turns scientific posters', 'into structured, validated metadata.']),
    ('soda-for-sparc', 'soda-for-sparc.png', TILE, 40, 'SODA for SPARC', 'Contributor, JOSS co-author', 'https://github.com/fairdataihub/SODA-for-SPARC',
     ['Desktop app that helps researchers organize,', 'curate and share biomedical datasets.']),
    ('whispercpp-extras', 'whispercpp-extras.png', '', 48, 'whispercpp-extras', 'Personal project', 'https://github.com/slugb0t/whispercpp-extras',
     ['Local dictation and transcription built around', 'whisper.cpp, with live word correction and a', 'desktop overlay.']),
    ('stream-clips', 'stream-clips.svg', '', 48, 'stream-clips', 'Personal project', 'https://github.com/slugb0t/stream-clips',
     ['Self-hosted pipeline that turns Twitch chat', 'reactions into captioned vertical clips, using', 'local models.']),
]

# id, icon file, tile color, label, width, link
BUTTONS = [
    ('envision-portal', 'envision-portal.svg', '', 'Envision Portal', 140, 'https://envisionportal.org'),
    ('eyeact', 'eyeact.png', '', 'EyeACT', 98, 'https://eyeactstudy.org'),
    ('fairdataihub', 'fairdataihub.svg', '', 'FAIR Data Innovations Hub site', 228, 'https://fairdataihub.org'),
    ('blog', 'blog.png', '', 'My blog', 98, 'https://dorianportillo.dev/blog'),
    ('soda-paper', 'soda-for-sparc.png', TILE, 'SODA paper', 122, 'https://doi.org/10.21105/joss.06140'),
]


def icon_data(icon):
    path = FOLDER / 'icons' / icon
    mime = 'image/svg+xml' if path.suffix == '.svg' else 'image/png'
    return f'data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}'


def card(c, index, icon, tile, size, name, role, lines):
    offset = 20 + (48 - size) / 2
    w, h = WIDTH - 7, HEIGHT - 7
    tile_svg = f'<rect x="20" y="20" width="48" height="48" rx="10" fill="{c.get(tile, tile)}" stroke="{c["border"]}"/>' if tile else ''
    text = ''.join(f'<text x="20" y="{98 + i * 21}" fill="{c["text"]}" font-size="15">{escape(line)}</text>' for i, line in enumerate(lines))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="{escape(name)}" font-family="{SANS}">
<style>
.run {{ stroke-dashoffset: 16; }}
@media (prefers-reduced-motion: no-preference) {{
.run {{ animation: run 10s ease-in-out {1500 + index * 500}ms infinite backwards; }}
@keyframes run {{ from {{ stroke-dashoffset: 16; }} 30%, to {{ stroke-dashoffset: -100; }} }}
}}
</style>
<defs><clipPath id="tile"><rect x="20" y="20" width="48" height="48" rx="10"/></clipPath></defs>
<rect x="6.5" y="6.5" width="{w}" height="{h}" rx="6" fill="{c['shadow']}"/>
<rect x=".75" y=".75" width="{w}" height="{h}" rx="6" fill="{c['card']}" stroke="{c['border']}"/>
<rect x=".75" y=".75" width="{w}" height="{h}" rx="6" fill="none" stroke="{c['accent']}" stroke-width="1.5" pathLength="100" stroke-dasharray="14 102" class="run"/>
{tile_svg}
<g clip-path="url(#tile)"><image x="{offset:g}" y="{offset:g}" width="{size}" height="{size}" href="{icon_data(icon)}"/></g>
<text x="82" y="41" fill="{c['ink']}" font-size="20" font-weight="600">{escape(name)}</text>
<text x="82" y="61" fill="{c['accent']}" font-size="13">{escape(role)}</text>
<path d="M364 26h10v10M374 26l-12 12" fill="none" stroke="{c['accent']}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
{text}
</svg>
'''


def button(c, icon, tile, label, width):
    tile_svg = f'<rect x="10" y="8" width="20" height="20" rx="4" fill="{tile}"/>' if tile else ''
    inset = 2 if tile else 0
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="36" viewBox="0 0 {width} 36" role="img" aria-label="{escape(label)}">
<title>{escape(label)}</title>
<defs><clipPath id="tile"><rect x="10" y="8" width="20" height="20" rx="4"/></clipPath></defs>
<rect x=".5" y=".5" width="{width - 1}" height="35" rx="6" fill="{c['card']}" stroke="{c['border']}"/>
{tile_svg}
<g clip-path="url(#tile)"><image x="{10 + inset}" y="{8 + inset}" width="{20 - 2 * inset}" height="{20 - 2 * inset}" href="{icon_data(icon)}"/></g>
<text x="38" y="23" fill="{c['ink']}" font-family="{SANS}" font-size="13">{escape(label)}</text>
</svg>
'''


def link(url, path, alt, size):
    return (f'  <a href="{url}"><picture><source media="(prefers-color-scheme: light)" srcset="{path}-light.svg">'
            f'<img src="{path}.svg" alt="{escape(alt)}" {size}></picture></a>')


def main():
    (FOLDER / 'links').mkdir(exist_ok=True)
    block = [START, '', '<p>']
    for index, (key, icon, tile, size, name, role, url, lines) in enumerate(CARDS):
        for end, colors in THEMES.items():
            (FOLDER / f'{key}{end}.svg').write_text(card(colors, index, icon, tile, size, name, role, lines), encoding='utf-8', newline='\n')
        block.append(link(url, f'./assets/projects/{key}', f'{name} ({role}): {" ".join(lines)}', 'width="386"'))
    block += ['</p>', '', '**Also worth a look**', '', '<p>']
    for key, icon, tile, label, width, url in BUTTONS:
        for end, colors in THEMES.items():
            (FOLDER / 'links' / f'{key}{end}.svg').write_text(button(colors, icon, tile, label, width), encoding='utf-8', newline='\n')
        block.append(link(url, f'./assets/projects/links/{key}', label, 'height="36"'))
    block += ['</p>', '', END]
    readme = ROOT / 'README.md'
    before, _, rest = readme.read_text('utf-8').partition(START)
    _, found, after = rest.partition(END)
    if not found:
        raise SystemExit(f'README.md needs {START} and {END}')
    readme.write_text(before + '\n'.join(block) + after, encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()
