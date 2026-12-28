"""A restrained, two-column profile. Only the scene and type have motion."""
from __future__ import annotations

import json
from html import escape
from pathlib import Path
from facts import OWNER

SIGNATURE='i_am_DunDunDun'
INTRO=('between code and imagination,','i create a world of my own')
TYPE=json.loads(Path(__file__).with_name('signature.json').read_text(encoding='utf8'))
SANS="-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
MONO="'SFMono-Regular',Consolas,'Liberation Mono',monospace"


def percentages(languages):
    """Round by largest remainder. The four displayed shares must sum to 100%."""
    items=sorted(languages.items(),key=lambda kv:(-kv[1],kv[0]))
    if len(items)>4:
        items=items[:3]+[('Other',sum(n for _,n in items[3:]))]
    total=sum(n for _,n in items)
    if total==0:return []
    parts=[n*10000//total for _,n in items]
    for i in sorted(range(len(items)), key=lambda i:-(items[i][1]*10000%total))[:10000-sum(parts)]:
        parts[i]+=1
    return [(name,part/100) for (name,_),part in zip(items,parts)]


class Canvas:
    def __init__(self,dark,mobile):
        self.dark,self.mobile=dark,mobile
        self.w=384 if mobile else 896
        self.pad=5 if mobile else 14
        self.ink='#e6edf5' if dark else '#192d44'
        self.second='#b0c2d3' if dark else '#405975'
        self.muted='#96aabc' if dark else '#53697f'
        self.ice='#a8d8f2' if dark else '#226288'
        self.line_color='#243241' if dark else '#dae4ec'
        self.svg=[];self.css=[];self.add=self.svg.append

    def txt(self,x,y,text,size=16,col=None,weight=400,anchor='start',space=0,mono=False):
        props=' class="mono"' if mono else ''
        self.add(f'<text x="{x:g}" y="{y:g}" fill="{col or self.ink}" font-size="{size:g}" font-weight="{weight}" text-anchor="{anchor}" letter-spacing="{space:g}"{props}>{escape(str(text))}</text>')

    def line(self,x1,y1,x2,y2,color=None,sw=1):
        self.add(f'<path d="M{x1:g} {y1:g}L{x2:g} {y2:g}" fill="none" stroke="{color or self.line_color}" stroke-width="{sw:g}"/>')

    def rect(self,x,y,w,h,r,color,attr=''):
        self.add(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{r:g}" fill="{color}" {attr}/>')

    def heading(self,x,y,label):
        self.txt(x,y,label,17.8 if self.mobile else 20,self.ink,550,space=-.26)

    def finish(self,h,title,top_space=0):
        css='' if title==SIGNATURE else f'text{{font-family:{SANS};font-variant-numeric:tabular-nums}}.mono{{font-family:{MONO}}}'
        if self.css:
            css+=''.join(self.css)+'@media (prefers-reduced-motion: reduce){*{animation:none!important}}'
        h+=top_space
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{h}" viewBox="0 {-top_space} {self.w} {h}" role="img">\n'
                f'<title>{escape(title)}</title>\n<style>{css}</style>\n'+''.join(self.svg)+'</svg>\n')


def wordmark(c):
    """Outlined lettering, an unchanging soft halo, and a proportional typing cursor."""
    if TYPE['text']!=SIGNATURE or set(TYPE['paths'])!=set(SIGNATURE):raise ValueError('Typeset the signature first')
    h=48 if c.mobile else 63
    em=28.2 if c.mobile else 40
    scale=em/TYPE['em']
    positions=[0]
    for i,char in enumerate(SIGNATURE):
        tracking=TYPE['tracking'] if i<len(SIGNATURE)-1 else 0
        positions.append(positions[-1]+TYPE['advance'][char]+tracking)
    distance=positions[-1]*scale
    start=(c.w-distance)/2;baseline=h/2+.277*em
    colors=('#f5f9fd','#d5eaf6','#9edbfd') if c.dark else ('#0b1726','#142b42','#254765')
    halo='#94d9ff' if c.dark else '#7897b0'
    blur=1.45 if c.mobile else 2.1
    c.css.append(':root{--phase:0s}@keyframes show{0%,49%{opacity:0}50%,100%{opacity:1}}@keyframes blink{0%,54%{opacity:1}55%,100%{opacity:0}}')
    c.add(f'''<defs>
<linearGradient id="silver" gradientUnits="userSpaceOnUse" x1="0" y1="720" x2="0" y2="-165">
<stop stop-color="{colors[0]}"/><stop offset=".56" stop-color="{colors[1]}"/><stop offset="1" stop-color="{colors[2]}"/>
</linearGradient>
<filter id="halo" x="0" y="0" width="{c.w}" height="{h}" filterUnits="userSpaceOnUse" color-interpolation-filters="sRGB">
<feGaussianBlur in="SourceAlpha" stdDeviation="{blur}" result="mist"/>
<feFlood flood-color="{halo}" flood-opacity="{.26 if c.dark else .10}" result="light"/>
<feComposite in="light" in2="mist" operator="in" result="edge"/>
<feMerge><feMergeNode in="edge"/><feMergeNode in="SourceGraphic"/></feMerge>
</filter></defs>
<g filter="url(#halo)"><g fill="url(#silver)" transform="translate({start:.4f} {baseline:.4f}) scale({scale:g} {-scale:g}) skewX(3.4)">''')
    duration=2.16;stops=['0%{transform:translateX(0)}']
    for i,char in enumerate(SIGNATURE):
        path=TYPE['paths'][char]
        delay=.33+.126*i+(.09 if i>=5 else 0)
        c.add(f'<path d="{path}" transform="translate({positions[i]} 0)" style="animation:show .02s linear calc(var(--phase) + {delay:.3f}s) backwards"/>')
        stops.append(f'{100*(delay+.01)/duration:.6f}%{{transform:translateX({positions[i+1]*scale:.4f}px)}}')
    stops.append(f'100%{{transform:translateX({distance:.4f}px)}}')
    c.css.append('@keyframes type{'+''.join(stops)+'}')
    c.add(f'</g></g><g transform="translate({start:.4f} {baseline:.4f})">')
    c.add(f'<g style="animation:type {duration}s steps(1,end) var(--phase) both" transform="translate({distance:.4f} 0)">')
    c.rect(1,-.73*em,1.45 if c.mobile else 1.8,.83*em,0,c.ice,
           f'style="animation:show .02s linear calc(var(--phase) + .23s) backwards,blink 1.12s steps(1,end) calc(var(--phase) + {duration}s) infinite"')
    c.add('</g></g>')
    return c.finish(h,SIGNATURE)


def intro_label(data):
    text=' '.join(INTRO)+' · @'+OWNER
    count=data['repo_visitors_14d']
    if count is not None:
        text+=f' · Unique repository visitors over 14 days · {count:,}'
    return text


def visitor(c,data):
    """Two fixed subtitle lines and one centered byline, with optional measured traffic."""
    m,mid=c.mobile,c.w/2
    count=data['repo_visitors_14d']
    tint='#b9d0df' if c.dark else '#3e596f'
    y=73 if m else 82
    height=y+(10 if m else 13)
    for i,line in enumerate(INTRO):
        c.txt(mid, (21 if m else 25)+i*(24 if m else 27), line,
              16.8 if m else 18.8, tint, 300, 'middle', .69 if m else 1.02)
    size=13.3 if m else 14
    if count is None:
        c.txt(mid,y,'@'+OWNER,size,c.muted,400,'middle',.34)
    else:
        number=f'{count:,}'
        if m and len(number)>5:size=12
        gap=11 if m else 15
        c.add(f'<text x="{mid:g}" y="{y}" text-anchor="middle" font-size="{size:g}" fill="{c.muted}">'
              f'<tspan fill="{c.second}">@{OWNER}</tspan>'
              f'<tspan dx="{gap}">·</tspan><tspan dx="{gap}">Repo visitors (14d)</tspan>'
              f'<tspan fill="{c.ice}" dx="8">{number}</tspan></text>')
    # Keep the same breathing room on both native GitHub backgrounds.
    return c.finish(height,intro_label(data),top_space=16)


MEASURES = (('Stars','stars'), ('Commits','commits'), ('PRs','pr'), ('Issues','issue'),
            ('Contributed to','contributed_repos'))


def overview_label(data):
    parts = [f"{data[key]} {label}" + ('' if data[key]==1 else 's') for key,label in
             [('stars','star'),('commits','public commit'),('pr','pull request'),('issue','issue')]]
    repos = data['contributed_repos']
    parts.append(f"contributed to {repos} public " + ('repository' if repos==1 else 'repositories'))
    langs = ', '.join(f'{name} {share:.2f}%' for name,share in percentages(data['languages']))
    return 'GitHub Stats · ' + ', '.join(parts) + '. Most Used Languages · ' + (langs or 'No public data')


def overview(c, data):
    """One transparent SVG. Two 65/35 columns on desktop, stacked on a phone."""
    m, w, pad = c.mobile, c.w, c.pad
    end = w-pad
    split = pad + (w-2*pad)*.65
    top = 31 if m else 36
    c.line(pad, .5, end, .5)
    c.heading(pad, top, 'GitHub Stats')
    if not m:
        c.line(split, 20, split, 181)
    first,last = (pad+25,end-32) if m else (pad+27,split-85)
    baseline = 76 if m else 117
    for index, (label, key) in enumerate(MEASURES):
        x = first + (last-first)*index/(len(MEASURES)-1)
        if m and key=='contributed_repos':
            label = 'Projects'
        value = f'{data[key]:,}'
        size = min(26 if m else 34, (100 if m else 147)/len(value))
        c.txt(x, baseline, value, size, c.ice, 450, 'middle')
        c.txt(x, baseline+(25 if m else 30), label, 14.6 if m else 15.5, c.second, 400, 'middle')

    left = pad if m else split+29
    heading = 150 if m else top
    c.heading(left, heading, 'Most Used Languages')
    rows = percentages(data['languages'])
    palette = ((c.ice,'#c1c6ec','#94bfdc','#d9e6ee') if c.dark else
               (c.ice,'#71669c','#447798','#546e85'))
    for index, (name, share) in enumerate(rows):
        y = heading + 32 + index * (34 if m else 35)
        label = name if len(name)<=21 else name[:20]+'…'
        c.txt(left, y, label, 15 if m else 15.5, c.second)
        c.txt(end, y, f'{share:.2f}%', 14.8 if m else 15.5, c.ink, 400, 'end')
        # The fill has square ends and no minimum width, even for a share below 1%.
        c.line(left, y+8, end, y+8, c.line_color, 2)
        c.line(left, y+8, left+(end-left)*share/100, y+8, palette[index], 2)
    if not rows:
        c.txt(left, heading+34, 'No public data', 15, c.second)
    height = heading+52+(max(1,len(rows))-1)*34 if m else 193
    return c.finish(height, overview_label(data))
