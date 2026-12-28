"""Rebuild the road and moon profile. Offline verification never writes files."""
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
FAMILIES={'title','visitor','stats'}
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
    for name in ('cut','letters','gleam'):
        night_art=night_art.replace(f'id="{name}"',f'id="n-{name}"').replace(f'#{name}',f'#n-{name}')
    return (prefix+'.moon{display:none}@media(prefers-color-scheme:dark){.road{display:none}.moon{display:inline}}</style>'
            +'<g class="road">'+day_art.split('</svg>')[0]+'</g><g class="moon">'+night_art+'</g></svg>\n')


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
            if key=='stats' and mode=='day-sm':
                svg=mobile_pair(svg,files['assets/stats-night-sm.svg'])
            ET.fromstring(svg)
            files[f'assets/{key}-{mode}.svg']=svg
        stills=''
        if key in ('title','visitor'):
            for sm,suffix in [(False,''),(True,'-sm')]:
                pair=mobile_pair(*(draw(v.Canvas(dark,sm),*args) for dark in (False,True)))
                pair=pair.replace('</style>', '*{animation:none!important}</style>')
                ET.fromstring(pair)
                files[f'assets/{key}-still{suffix}.svg']=pair
            stills=f"""
  <source media="(max-width: 840px) and (prefers-reduced-motion: reduce)" srcset="./assets/{key}-still-sm.svg">
  <source media="(prefers-reduced-motion: reduce)" srcset="./assets/{key}-still.svg">"""
        if key=='stats':
            for sm,suffix in [(False,''),(True,'-sm')]:
                pair=mobile_pair(*(draw(v.Canvas(dark,sm),*args,animated=False) for dark in (False,True)))
                ET.fromstring(pair)
                files[f'assets/stats-still{suffix}.svg']=pair
            stills="""
  <source media="(max-width: 840px) and (prefers-reduced-motion: reduce)" srcset="./assets/stats-still-sm.svg">
  <source media="(prefers-reduced-motion: reduce)" srcset="./assets/stats-still.svg">"""
        picture=f'''<picture>{stills}
  <source media="(max-width: 840px) and (prefers-color-scheme: dark)" srcset="./assets/{key}-night-sm.svg">
  <source media="(max-width: 840px)" srcset="./assets/{key}-day-sm.svg">
  <source media="(prefers-color-scheme: dark)" srcset="./assets/{key}-night.svg">
  <img src="./assets/{key}-day.svg" width="100%" align="middle" alt="{escape(alt,quote=True)}">
</picture>'''
        if key in ('visitor','stats'):
            # Keep the version on raw requests instead of losing it in a GitHub redirect.
            base=f'https://raw.githubusercontent.com/{facts.OWNER}/{facts.OWNER}/refs/heads/main/assets/'
            version='sparkle1' if key=='visitor' else 'compact1'
            picture=picture.replace('./assets/',base).replace('.svg"', f'.svg?v={version}"')
        else:
            picture=picture.replace('.svg"', '.svg?v=sky1"')
        image(picture,link,join_previous)

    card('title',v.SIGNATURE,v.wordmark)
    image('''<picture>
  <source media="(prefers-color-scheme: light) and (prefers-reduced-motion: reduce)" srcset="./assets/drive.png">
  <source media="(prefers-color-scheme: light)" srcset="./assets/drive.gif">
  <source media="(prefers-reduced-motion: reduce)" srcset="./assets/cover.png">
  <img src="./assets/cover.svg?v=sky1" width="100%" align="middle" alt="David and Lucy on a desert drive in light mode or on the Moon in dark mode">
</picture>''',join_previous=True)
    card('visitor',v.intro_label(data),v.visitor,data,link=GITHUB,join_previous=True)
    card('stats',v.overview_label(data),v.overview,data)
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
