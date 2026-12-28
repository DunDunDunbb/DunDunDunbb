"""Rebuild the single To the Moon profile. No credentials, private APIs or writes during --check."""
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
import visual as v

GITHUB='https://github.com/'+facts.OWNER
# These are the only auto-generated file families. The animated artwork is never rewritten by CI.
FAMILIES={'title','visitor','stats'}
MODES=[(True,True,'night-sm'),(False,True,'day-sm'),(True,False,'night'),(False,False,'day')]


def validate(data):
    if set(data)!={'owner','stars','languages',*facts.METRICS,'contributed_repos','repo_visitors_14d'} or data['owner']!=facts.OWNER:
        raise ValueError('Unexpected account or public data fields')
    for key in ['stars',*facts.METRICS,'contributed_repos']:
        facts.number(data[key])
    records=sum(data[key] for key in facts.METRICS)
    if data['contributed_repos']>records or bool(records)!=bool(data['contributed_repos']):
        raise ValueError('Inconsistent public repository count')
    if data['repo_visitors_14d'] is not None:facts.number(data['repo_visitors_14d'])
    for name,value in data['languages'].items():
        if not name or len(name)>100 or any(ord(ch)<32 for ch in name):raise ValueError('Invalid language name')
        facts.number(value)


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
            ET.fromstring(svg)
            files[f'assets/{key}-{mode}.svg']=svg
        picture=f'''<picture>
  <source media="(max-width: 840px) and (prefers-color-scheme: dark)" srcset="./assets/{key}-night-sm.svg">
  <source media="(max-width: 840px)" srcset="./assets/{key}-day-sm.svg">
  <source media="(prefers-color-scheme: dark)" srcset="./assets/{key}-night.svg">
  <img src="./assets/{key}-day.svg" width="100%" align="middle" alt="{escape(alt,quote=True)}">
</picture>'''
        image(picture,link,join_previous)

    card('title',v.SIGNATURE,v.wordmark)
    image('''<picture>
  <source media="(prefers-color-scheme: light) and (prefers-reduced-motion: reduce)" srcset="./assets/drive.png">
  <source media="(prefers-color-scheme: light)" srcset="./assets/drive.gif">
  <source media="(prefers-reduced-motion: reduce)" srcset="./assets/cover.png">
  <img src="./assets/cover.svg" width="100%" align="middle" alt="David and Lucy on a desert drive in light mode or on the Moon in dark mode">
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
