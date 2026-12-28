"""Rebuild the road profile. Offline verification never writes files."""
from __future__ import annotations
import argparse
from pathlib import Path
from html import escape
from xml.etree import ElementTree as ET
from tempfile import NamedTemporaryFile
import hashlib
import json
import os
import re
import subprocess

import facts
import community_rank
import visual as v
import panels

GITHUB='https://github.com/'+facts.OWNER
ROOT=Path(__file__).resolve().parents[1]
# These are the only auto-generated file families. The animated artwork is never rewritten by CI.
FAMILIES={'title','visitor','stats-solo'}
MODES=[(True,True,'night-sm'),(False,True,'day-sm'),(True,False,'night'),(False,False,'day')]


def validate(data):
    if set(data)!={'months','year','activity','lines','forks','owner','stars','languages',*facts.METRICS,*community_rank.KEYS,'contributed_repos','repo_visitors_14d'} or data['owner']!=facts.OWNER:
        raise ValueError('Unexpected account or public data fields')
    for key in ['stars',*facts.METRICS,'contributed_repos']:
        facts.number(data[key])
    if len(data['months']) != 12 or sum(map(facts.number,data['months'])) > facts.number(data['activity']):
        raise ValueError('Invalid monthly calendar')
    for key in ('year','lines','forks'):facts.number(data[key])
    community_rank.calculate(data)
    if data['rank_stars'] < data['stars']:raise ValueError('Inconsistent star counts')
    records=sum(data[key] for key in facts.METRICS)
    if data['contributed_repos']>records or bool(records)!=bool(data['contributed_repos']):
        raise ValueError('Inconsistent public repository count')
    if data['repo_visitors_14d'] is not None:facts.number(data['repo_visitors_14d'])
    for name,value in data['languages'].items():
        if not name or len(name)>100 or any(ord(ch)<32 for ch in name):raise ValueError('Invalid language name')
        facts.number(value)


def mobile_pair(day,night):
    # GitHub may replace a compound source media query with a theme-only query.
    # Keep the width test independent and inherit the embedding page's color scheme.
    if 'id="monthly-panels"' in day:return day
    prefix,day_art=day.split('</style>',1)
    night_art=night.split('</style>',1)[1].split('</svg>')[0]
    night_art=night_art.replace('id="silver"','id="n-silver"').replace('id="halo"','id="n-halo"')
    night_art=night_art.replace('url(#silver)','url(#n-silver)').replace('url(#halo)','url(#n-halo)')
    return (prefix+'.moon{display:none}@media(prefers-color-scheme:dark){.road{display:none}.moon{display:inline}}</style>'
            +'<g class="road">'+day_art.split('</svg>')[0]+'</g><g class="moon">'+night_art+'</g></svg>\n')


# Retain standalone artwork alongside the responsive sheets. Icons from Simple Icons,
# except PowerShell (PowerShell/PowerShell, assets/ps_black_64.svg).
# Label, slug, palette, horizontal inset in the source icon, Arial advances at 10/11/14px.
STACK = (
    ('JavaScript', 'javascript', 'amber', 0.0, (47, 51, 65)),
    ('Python', 'python', 'ocean', 0.131, (31, 34, 44)),
    ('Go', 'go', 'cyan', -0.0, (13, 15, 19)),
    ('Luau', 'luau', 'indigo', 0.0, (22, 24, 31)),
    ('Bash', 'gnubash', 'jade', 1.5, (23, 25, 32)),
    ('PowerShell', 'powershell', 'azure', 0.0, (51, 56, 71)),
    ('Markdown', 'markdown', 'slate', 0.0, (46, 51, 65)),
    ('Node.js', 'nodedotjs', 'green', 1.358, (34, 37, 47)),
    ('HTML5', 'html5', 'ember', 1.5, (33, 36, 46)),
    ('CSS', 'css', 'violet', 0.0, (21, 23, 29)),
    ('SQLite', 'sqlite', 'teal', 1.27, (31, 34, 43)),
    ('PostgreSQL', 'postgresql', 'ocean', 0.415, (54, 60, 76)),
    ('GitHub Actions', 'githubactions', 'azure', 0.0, (67, 73, 93)),
    ('Git', 'git', 'coral', -0.001, (13, 14, 18)),
    ('Linux', 'linux', 'amber', 2.114, (24, 26, 33)),
    ('Docker', 'docker', 'azure', 0.0, (32, 35, 44)),
    ('Caddy', 'caddy', 'cyan', 0.0, (29, 32, 40)),
    ('Blender', 'blender', 'orange', 0.0, (34, 38, 48)),
)
# Muted brand backgrounds and lighter marks for dark and light GitHub surfaces.
BADGE_PALETTE = {
    'amber':  (('594627','FFDC82'), ('544122','FFE09A')),
    'ocean':  (('264865','A4D8FF'), ('26425E','ADD9FF')),
    'cyan':   (('194C59','89E1EA'), ('1D4552','97E4EB')),
    'indigo': (('35446A','B1C8FF'), ('303D60','BDCDFF')),
    'jade':   (('254A41','92DFBC'), ('21443D','A1E7C8')),
    'azure':  (('24446E','97CAFF'), ('213E63','A5D2FF')),
    'slate':  (('384353','CFDAEA'), ('344052','D7E1EF')),
    'green':  (('314C37','AFE2A2'), ('2A4434','B9E7AF')),
    'ember':  (('633D32','FFB18D'), ('5C382E','FFB999')),
    'violet': (('473968','D1B8FF'), ('41355E','D8C3FF')),
    'teal':   (('234B59','9FD9EB'), ('204452','ADDEEE')),
    'coral':  (('65393F','FFADA7'), ('5B333A','FFB6B1')),
    'orange': (('62402B','FFC08B'), ('593A29','FFCA99')),
}


def stack_badges(files):
    icons=json.loads(Path(__file__).with_name('stack-icons.json').read_text(encoding='utf8'))
    groups={'xs':[], 'sm':[], 'lg':[]}
    sizes=[('xs',10,11,3,2,22,0), ('lg',14,18,8,5,26,2), ('sm',11,13,4,3,23,1)]
    for label,slug,tone,inset,advances in STACK:
        dark,light=BADGE_PALETTE[tone]
        for mode,font,icon,pad,gap,height,index in sizes:
            ps=slug=='powershell'
            scale=icon/(60 if ps else 24)
            mark_width=round(icon-2*max(0,inset)*scale)
            left=pad+mark_width+gap
            width=left+advances[index]+pad
            x=pad+(mark_width-icon)/2
            y=(height-icon*(.75 if ps else 1))/2
            # GitHub adds line-box space around middle-aligned images.
            outer_w,outer_h=width+5,(22,24,30)[index]
            svg=(f'<svg xmlns="http://www.w3.org/2000/svg" width="{outer_w}" height="{outer_h}" '
                 f'viewBox="0 0 {outer_w} {outer_h}" role="img"><title>{escape(label)}</title>'
                 f'<style>@media(prefers-color-scheme:dark){{rect{{fill:#{dark[0]}}}path{{fill:#{dark[1]}}}text{{fill:#F5F8FC}}}}</style>'
                 f'<g transform="translate(2 {(outer_h-height)//2})"><rect width="{width}" height="{height}" fill="#{light[0]}"/>'
                 f'<path fill="#{light[1]}" transform="translate({x:g} {y:g}) scale({scale:.7f})" '
                 f'fill-rule="evenodd" d="{icons[slug]}"/>'
                 f'<text font-family="Arial,Helvetica,sans-serif" font-size="{font}" fill="#FAFBFF" '
                 f'x="{left}" y="{height/2+font*.35:g}">{escape(label)}</text></g></svg>\n')
            ET.fromstring(svg)
            name=f'assets/badge-{slug}'+(f'-{mode}' if mode!='lg' else '')+'.svg'
            files[name]=svg
            # Only inline the artwork, never the standalone SVG's global styles.
            group = svg[svg.index('<g '):svg.index('</svg>')]
            groups[mode].append((outer_w, outer_h, height, tone, group))

    alt = escape(', '.join(row[0] for row in STACK), quote=True)
    parts = ['<picture>']
    # First match wins. The sidebar reduces available space at 768 and 1012.
    variants = (
        ('lg', (9,9), '(min-width: 1248px)'),
        ('lg', (6,6,6), '(min-width: 1120px)'),
        ('sm', (9,9), '(min-width: 1027px), (min-width: 963px) and (max-width: 1011px), (min-width: 675px) and (max-width: 767px)'),
        ('sm', (6,6,6), '(min-width: 781px), (min-width: 493px) and (max-width: 767px)'),
        ('sm', (5,5,4,4), '(min-width: 427px)'),
        ('sm', (5,4,4,5), '(min-width: 388px)'),
        ('xs', (5,4,4,5), '(min-width: 355px)'),
        ('xs', (3,3,3,3,3,3), '(max-width: 294px)'),
        ('xs', (4,3,4,3,4), None),  # compact fallback without picture support
    )
    for mode, layout, media in variants:
        svg = badge_sheet(groups[mode], layout, alt)
        digest = hashlib.sha256(svg.encode('utf8')).hexdigest()[:20]
        path = f'assets/stack-{mode}-{digest}.svg'
        files[path] = svg
        url = f'./{path}'
        if media:
            parts.append(f'  <source media="{media}" srcset="{url}">')
        else:
            parts.append(f'  <img src="{url}" align="middle" alt="{alt}">')
    return '\n'.join(parts + ['</picture>'])


def badge_sheet(groups, layout, alt):
    """Center rows at native dimensions. Only translate the original groups."""
    if sum(layout) != len(groups) or min(layout) < 1:
        raise ValueError('Incomplete badge layout')
    rows = []
    start = 0
    for count in layout:
        row = groups[start:start+count]
        rows.append((sum(item[0] for item in row), row))
        start += count
    width = max(w for w, _ in rows)
    _, outer_h, face_h, _, _ = groups[0]
    step = face_h + 5
    height = outer_h + (len(rows)-1)*step
    art = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
           f'viewBox="0 0 {width} {height}" role="img"><title>{alt}</title>',
           '<style>@media(prefers-color-scheme:dark){']
    for tone, ((bg, icon), _) in BADGE_PALETTE.items():
        art.append(f'.{tone} rect{{fill:#{bg}}}.{tone} path{{fill:#{icon}}}')
    art.append('text{fill:#F5F8FC}}</style>')
    for n, (row_width, row) in enumerate(rows):
        x = (width-row_width)//2
        for advance, _, _, tone, group in row:
            art.append(f'<g class="{tone}" transform="translate({x} {n*step})">{group}</g>')
            x += advance
    svg = '\n'.join(art+['</svg>', ''])
    ET.fromstring(svg)
    return svg


def artwork_links(files, root, *, pin=False, check=False):
    """Only change a family's immutable URLs when its rendered bytes change."""
    manifest = root/'cdn.json'
    versions = json.loads(manifest.read_bytes())
    groups = {key: {p: body for p, body in files.items() if p.startswith(f'assets/{key}-')}
              for key in (*sorted(FAMILIES), 'stack')}
    # Git stores SVGs with LF. Binary artwork must match the repository exactly.
    groups['drive'] = {p: (root/p).read_bytes() for p in ('assets/drive.gif', 'assets/drive.png')}
    footer = 'assets/to-the-moon.svg'
    groups['footer'] = {footer: (root/footer).read_bytes().replace(b'\r\n', b'\n')}
    if set(versions) != set(groups):
        raise ValueError('Unexpected CDN artwork families')

    readme = files['README.md'].decode('utf8')
    for key, group in groups.items():
        digest = hashlib.sha256()
        for path, body in sorted(group.items()):
            digest.update(path.encode('utf8') + b'\0' + hashlib.sha256(body).digest())
        version = versions[key]
        revision = version['revision']
        if not re.fullmatch('[0-9a-f]{40}', revision):
            raise ValueError(f'Invalid CDN revision for {key}')
        if digest.hexdigest() != version['sha256']:
            if check:
                raise ValueError(f'Unpinned {key} artwork. Commit the assets and run --pin.')
            if not pin:
                # A local preview can show new artwork before a commit exists.
                # Never let --check accept these relative URLs for publication.
                print(f'{key} changed. Using local preview URLs until --pin.')
                continue
            revision = subprocess.check_output(['git', 'rev-parse', '--verify', 'HEAD'],
                                               cwd=root, text=True).strip()
            for path, body in group.items():
                if subprocess.check_output(['git', 'show', f'{revision}:{path}'], cwd=root) != body:
                    raise ValueError(f'Commit the rendered artwork before pinning {path}')
            versions[key] = {'revision': revision, 'sha256': digest.hexdigest()}
        base = f'https://cdn.jsdelivr.net/gh/{facts.PROFILE}@{revision}/'
        for path in group:
            readme = readme.replace(f'"./{path}"', f'"{base}{path}"')
    if (check or pin) and './assets/' in readme:
        raise ValueError('Unversioned artwork in README')
    files['README.md'] = readme.encode('utf8')
    files['cdn.json'] = (json.dumps(versions, indent=2, sort_keys=True)+'\n').encode('utf8')


def display(data, root=ROOT, *, pin=False, check=False):
    validate(data);files={};blocks=[]
    def image(html,link=None,join_previous=False):
        if link:html=f'<a href="{escape(link,quote=True)}">{html}</a>'
        if join_previous:
            blocks[-1]=blocks[-1].removesuffix('\n</p>')+'<br>\n'+html+'\n</p>'
        else:
            blocks.append('<p align="center">\n'+html+'\n</p>')

    def card(key,alt,draw,*args,link=None,join_previous=False):
        if key not in FAMILIES:raise ValueError('Unregistered asset family')
        for dark,sm,mode in MODES:
            svg=draw(v.Canvas(dark,sm),*args)
            if mode=='day-sm':
                svg=mobile_pair(svg,files[f'assets/{key}-night-sm.svg'])
            ET.fromstring(svg)
            files[f'assets/{key}-{mode}.svg']=svg
        for sm,suffix in [(False,''),(True,'-sm')]:
            options={} if key=='visitor' else {'animated':False}
            pair=mobile_pair(*(draw(v.Canvas(dark,sm),*args,**options) for dark in (False,True)))
            if key=='visitor':
                pair=pair.replace('</style>', '*{animation:none!important}</style>')
            ET.fromstring(pair)
            files[f'assets/{key}-still{suffix}.svg']=pair
        # GitHub can simplify queries containing prefers-color-scheme when a
        # theme is selected manually. Use width/motion here, theme inside SVG.
        sources=[]
        sizes=[(840,'-sm')]
        if key=='stats-solo':
            sizes.append((1119,'-mid'))
            for motion,variant in [(True,'mid'),(False,'still-mid')]:
                pair=mobile_pair(*(draw(v.Canvas(dark,True),*args,animated=motion,medium=True)
                                   for dark in (False,True)))
                ET.fromstring(pair)
                files[f'assets/{key}-{variant}.svg']=pair
        for width,suffix in sizes+[(None,'')]:
            media=f'(max-width: {width}px) and ' if width else ''
            sources.append(f'<source media="{media}(prefers-reduced-motion: reduce)" srcset="./assets/{key}-still{suffix}.svg">')
        for width,suffix in sizes:
            variant='day-sm' if suffix=='-sm' else 'mid'
            sources.append(f'<source media="(max-width: {width}px)" srcset="./assets/{key}-{variant}.svg">')
        responsive='\n  '.join(sources)
        picture=f'''<picture>
  {responsive}
  <source media="(prefers-color-scheme: dark)" srcset="./assets/{key}-night.svg">
  <img src="./assets/{key}-day.svg" width="100%" align="middle" alt="{escape(alt,quote=True)}">
</picture>'''
        image(picture,link,join_previous)

    card('title',v.SIGNATURE,v.wordmark)
    image('''<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="./assets/drive.png">
  <img src="./assets/drive.gif" width="100%" align="middle" alt="David and Lucy on a desert drive">
</picture>''',join_previous=True)
    card('visitor',v.intro_label(data),v.visitor,data,link=GITHUB,join_previous=True)
    blocks.append(
        '<p align="center">\n'
        'I enjoy exploring <strong>open-source projects</strong> and helping others <strong>fix bugs</strong>.<br>\n'
        'Feel free to reach out if you need a hand. Every bug is an opportunity to learn!\n'
        '</p>'
    )
    image(stack_badges(files))
    card('stats-solo',panels.label(data),panels.draw,data)
    blocks.append('<p align="center"><img src="./assets/to-the-moon.svg" alt="TO THE MOON" width="200"></p>')
    files['README.md']='\n\n'.join(blocks)+'\n'
    files['public.json']=json.dumps(data,ensure_ascii=False,indent=2)+'\n'
    result={path:body.encode('utf8') for path,body in files.items()}
    artwork_links(result, root, pin=pin, check=check)
    return result


def write_changed(path,content):
    if path.is_file() and path.read_bytes()==content:return False
    with NamedTemporaryFile(dir=path.parent,delete=False) as stream:
        stream.write(content)
    tmp=Path(stream.name)
    try:
        if os.name=='posix':tmp.chmod(0o644)
        tmp.replace(path)
    finally:tmp.unlink(missing_ok=True)
    return True


def build(root,refresh=False,check=False,pin=False):
    root=Path(root).resolve();design=json.loads((root/'design.json').read_text(encoding='utf8'))
    if design['scheme']!='orbit':raise ValueError('Wrong design')
    folder=root/'assets'
    if folder.is_symlink() or folder.resolve().parent!=root:raise ValueError('Unexpected assets folder')
    for ext in ('svg','png','drive.gif','drive.png'):
        art=folder/(ext if '.' in ext else f'cover.{ext}')
        if art.is_symlink() or hashlib.sha256(art.read_bytes()).hexdigest()!=design['scene'][ext]:
            raise ValueError('Cover changed. Check the original art and rebuild the local scene manifest.')
    # Complete collection, validation and rendering before touching any files.
    data=facts.collect() if refresh else json.loads((root/'public.json').read_text(encoding='utf8'))
    expected=display(data, root, pin=pin, check=check)
    for path in [root/k for k in expected]:
        if path.is_symlink() or path.resolve().parent not in (root,folder):raise ValueError('Unsafe output path')
    if check:
        bad=[k for k,b in expected.items() if not (root/k).is_file() or (root/k).read_bytes()!=b]
        if bad:raise ValueError('Generated files do not match public data: '+', '.join(bad))
        print(f'Offline verification passed for {len(expected)} outputs and all four cover files.')
    else:
        changed=sum(write_changed(root/k,b) for k,b in expected.items())
        print(f'Updated {changed} files.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=ROOT)
    modes=p.add_mutually_exclusive_group();modes.add_argument('--refresh',action='store_true');modes.add_argument('--check',action='store_true')
    modes.add_argument('--pin',action='store_true',help='Pin changed artwork to the verified local HEAD before publication')
    args=p.parse_args();build(args.root,args.refresh,args.check,args.pin)
