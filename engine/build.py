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

import facts
import community_rank
import visual as v

GITHUB='https://github.com/'+facts.OWNER
# These are the only auto-generated file families. The animated artwork is never rewritten by CI.
FAMILIES={'title','visitor','stats-solo'}
MODES=[(True,True,'night-sm'),(False,True,'day-sm'),(True,False,'night'),(False,False,'day')]


def validate(data):
    if set(data)!={'owner','stars','languages',*facts.METRICS,*community_rank.KEYS,'contributed_repos','repo_visitors_14d'} or data['owner']!=facts.OWNER:
        raise ValueError('Unexpected account or public data fields')
    for key in ['stars',*facts.METRICS,'contributed_repos']:
        facts.number(data[key])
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
    prefix,day_art=day.split('</style>',1)
    night_art=night.split('</style>',1)[1].split('</svg>')[0]
    night_art=night_art.replace('id="silver"','id="n-silver"').replace('id="halo"','id="n-halo"')
    night_art=night_art.replace('url(#silver)','url(#n-silver)').replace('url(#halo)','url(#n-halo)')
    return (prefix+'.moon{display:none}@media(prefers-color-scheme:dark){.road{display:none}.moon{display:inline}}</style>'
            +'<g class="road">'+day_art.split('</svg>')[0]+'</g><g class="moon">'+night_art+'</g></svg>\n')


# Individual pictures keep each logo attached to its label and wrap at spaces.
STACK = (
    ('JavaScript', 'javascript', 'ice'),
    ('Node.js', 'nodedotjs', 'ice'),
    ('Python', 'python', 'blue'),
    ('SQLite', 'sqlite', 'blue'),
    ('HTML5', 'html5', 'blue'),
    ('CSS', 'css', 'blue'),
    ('GitHub Actions', 'githubactions', 'purple'),
    ('Git', 'git', 'purple'),
)
BADGE_PALETTE = {
    'ice':    (('164563', 'A3E4FF'), ('D9F2FF', '08618D')),
    'blue':   (('20355B', 'A6CFFF'), ('DFEAFE', '1C518D')),
    'purple': (('40366A', 'D9CCFF'), ('EBE5FF', '5D40A5')),
}


def stack_badges():
    from urllib.parse import quote
    badges = []
    for label, slug, color in STACK:
        urls = [
            f'https://img.shields.io/badge/{quote(label)}-{bg}?style=flat-square'
            f'&amp;logo={slug}&amp;logoColor={fg}'
            for bg, fg in BADGE_PALETTE[color]
        ]
        badges.append(
            f'<picture><source media="(prefers-color-scheme: dark)" srcset="{urls[0]}">'
            f'<img src="{urls[1]}" alt="{escape(label)}" height="20" align="middle"></picture>'
        )
    return '\n'.join(badges)


def display(data):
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
        # Use distinct filenames for the single panel. A CDN can ignore query strings.
        base=f'https://raw.githubusercontent.com/{facts.OWNER}/{facts.OWNER}/main/assets/'
        version={'title':'hello2','visitor':'sparkle2','stats-solo':'single1'}[key]
        picture=picture.replace('./assets/',base).replace('.svg"', f'.svg?v={version}"')
        image(picture,link,join_previous)

    card('title',v.SIGNATURE,v.wordmark)
    image('''<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="./assets/drive.png">
  <img src="./assets/drive.gif" width="100%" align="middle" alt="David and Lucy on a desert drive">
</picture>''',join_previous=True)
    card('visitor',v.intro_label(data),v.visitor,data,link=GITHUB,join_previous=True)
    image(stack_badges())
    card('stats-solo',v.overview_label(data),v.overview,data)
    blocks.append('<p align="center"><sub>To the Moon 🌙</sub></p>')
    files['README.md']='\n\n'.join(blocks)+'\n'
    files['public.json']=json.dumps(data,ensure_ascii=False,indent=2)+'\n'
    return {path:body.encode('utf8') for path,body in files.items()}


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


def build(root,refresh=False,check=False):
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
    expected=display(data)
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
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    modes=p.add_mutually_exclusive_group();modes.add_argument('--refresh',action='store_true');modes.add_argument('--check',action='store_true')
    args=p.parse_args();build(args.root,args.refresh,args.check)
