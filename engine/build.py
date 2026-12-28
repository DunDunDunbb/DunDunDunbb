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
import panels

GITHUB='https://github.com/'+facts.OWNER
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


# Each badge is an independent image. Spaces supply ordinary line breaks.
# Label widths and marks come from the flat-square Shields.io badges (Simple Icons).
# PowerShell uses the outline and prompt from github.com/PowerShell/PowerShell/blob/master/assets/ps_black_64.svg.
# Label widths measured at 10px Arial, excluding the icon and padding.
STACK = (
    ('JavaScript','javascript','ice',48), ('Python','python','blue',33),
    ('Go','go','blue',14), ('Luau','luau','blue',24), ('CSS','css','purple',21),
    ('Node.js','nodedotjs','ice',35), ('HTML5','html5','purple',33),
    ('SQLite','sqlite','ice',32), ('PostgreSQL','postgresql','ice',57),
    ('Linux','linux','blue',25), ('PowerShell','powershell','blue',52),
    ('Git','git','purple',13), ('GitHub Actions','githubactions','purple',70),
)
BADGE_PALETTE = {
    'ice':    (('164563', 'A3E4FF'), ('D9F2FF', '08618D')),
    'blue':   (('20355B', 'A6CFFF'), ('DFEAFE', '1C518D')),
    'purple': (('40366A', 'D9CCFF'), ('EBE5FF', '5D40A5')),
}


def stack_badges(files):
    icons=json.loads(Path(__file__).with_name('stack-icons.json').read_text(encoding='utf8'))
    badges=[]
    # Native dimensions for each size. The last image also works without picture support.
    sizes=[('xs','max-width: 387px',10,10,2,1,19),
           ('','min-width: 1120px',14,18,8,5,26), ('sm',None,12,13,4,3,22)]
    for label,slug,tone,metric in STACK:
        dark,light=BADGE_PALETTE[tone]
        parts=['<picture>']
        for mode,limit,font,icon,pad,gap,height in sizes:
            left=pad+icon+gap
            width=left+round(metric*font/10)+pad
            ps=slug=='powershell'
            y=(height-icon*(.75 if ps else 1))/2
            scale=icon/(60 if ps else 24)
            svg=(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                 f'viewBox="0 0 {width} {height}" role="img"><title>{escape(label)}</title>'
                 f'<style>@media(prefers-color-scheme:dark){{rect{{fill:#{dark[0]}}}path{{fill:#{dark[1]}}}text{{fill:white}}}}</style>'
                 f'<rect width="{width}" height="{height}" fill="#{light[0]}"/>'
                 f'<path fill="#{light[1]}" transform="translate({pad} {y:g}) scale({scale:.7f})" '
                 f'fill-rule="evenodd" d="{icons[slug]}"/>'
                 f'<text font-family="Arial,Helvetica,sans-serif" font-size="{font}" fill="#263954" '
                 f'x="{left}" y="{height/2+font*.35:g}">{escape(label)}</text></svg>\n')
            ET.fromstring(svg)
            name=f'assets/badge-{slug}'+(f'-{mode}' if mode else '')+'.svg'
            files[name]=svg
            if limit:
                parts.append(f'<source media="({limit})" srcset="./{name}">')
            else:
                parts.append(f'<img src="./{name}" alt="{escape(label)}" align="middle">')
        badges.append(''.join(parts)+'</picture>')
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
        version={'title':'hello2','visitor':'sparkle2','stats-solo':'monthly01'}[key]
        picture=picture.replace('./assets/',base).replace('.svg"', f'.svg?v={version}"')
        image(picture,link,join_previous)

    card('title',v.SIGNATURE,v.wordmark)
    image('''<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="./assets/drive.png">
  <img src="./assets/drive.gif" width="100%" align="middle" alt="David and Lucy on a desert drive">
</picture>''',join_previous=True)
    card('visitor',v.intro_label(data),v.visitor,data,link=GITHUB,join_previous=True)
    bio = ('I love exploring open-source projects.',
           'Always happy to help fix bugs and learn along the way.')
    lines = ''.join(f'<text x="180" y="{y}" textLength="{length}" lengthAdjust="spacing">{escape(line)}</text>'
                    for y,length,line in zip((15,37),(233,340),bio))
    files['assets/open-source.svg'] = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="360" height="44" viewBox="0 0 360 44">'
        '<style>text{fill:#52687b}@media(prefers-color-scheme:dark){text{fill:#9bafc1}}</style>'
        '<g font-family="Arial,Helvetica,sans-serif" font-size="14" text-anchor="middle">'
        + lines + '</g></svg>\n')
    image(f'<img src="./assets/open-source.svg" align="middle" alt="{escape(" ".join(bio))}">', join_previous=True)
    image(stack_badges(files))
    card('stats-solo',panels.label(data),panels.draw,data)
    blocks.append('<p align="center"><img src="./assets/to-the-moon.svg" alt="TO THE MOON" width="200"></p>')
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
