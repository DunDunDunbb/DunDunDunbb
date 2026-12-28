"""Profile lettering, signature, community rank and language shares."""
from __future__ import annotations

import json
from html import escape
from pathlib import Path
from facts import OWNER
import community_rank

SIGNATURE='i_am_DunDunDun'
INTRO='Somewhere between code and the stars ✨'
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
    c.add('<g id="letters">')
    duration=2.16;stops=['0%{transform:translateX(0)}']
    for i,char in enumerate(SIGNATURE):
        path=TYPE['paths'][char]
        delay=.33+.126*i+(.09 if i>=5 else 0)
        c.add(f'<path d="{path}" transform="translate({positions[i]} 0)" style="animation:show .02s linear calc(var(--phase) + {delay:.3f}s) backwards"/>')
        stops.append(f'{100*(delay+.01)/duration:.6f}%{{transform:translateX({positions[i+1]*scale:.4f}px)}}')
    stops.append(f'100%{{transform:translateX({distance:.4f}px)}}')
    c.add('</g>')
    c.css.append('@keyframes type{'+''.join(stops)+'}')
    c.add(f'</g></g><g transform="translate({start:.4f} {baseline:.4f})">')
    c.add(f'<g style="animation:type {duration}s steps(1,end) var(--phase) both" transform="translate({distance:.4f} 0)">')
    c.rect(1,-.73*em,1.45 if c.mobile else 1.8,.83*em,0,c.ice,
           f'style="animation:show .02s linear calc(var(--phase) + .23s) backwards,blink 1.12s steps(1,end) calc(var(--phase) + {duration}s) infinite"')
    c.add('</g></g>')
    shine='#ffffff' if c.dark else '#1595b6'
    c.css.append(f'@keyframes gleam{{from{{transform:translateX({start-100}px)}}to{{transform:translateX({start+distance+10}px)}}}}'
                 '.glint{opacity:0;animation:gleam .95s ease-in-out 2.32s,flash .95s linear 2.32s}'
                 '@keyframes flash{0%,100%{opacity:0}20%,80%{opacity:1}}')
    c.add(f'<defs><linearGradient id="gleam"><stop stop-color="{shine}" stop-opacity="0"/>'
          f'<stop offset=".5" stop-color="{shine}"/><stop offset="1" stop-color="{shine}" stop-opacity="0"/></linearGradient>'
          f'<mask id="cut" maskUnits="userSpaceOnUse" x="0" y="0" width="{c.w}" height="{h}">'
          f'<use href="#letters" fill="white" transform="translate({start:.4f} {baseline:.4f}) scale({scale:g} {-scale:g}) skewX(3.4)"/></mask></defs>'
          f'<g mask="url(#cut)"><rect class="glint" width="90" height="{h}" fill="url(#gleam)"/></g>')
    return c.finish(h,SIGNATURE)


def intro_label(data):
    text=INTRO+' · @'+OWNER
    count=data['repo_visitors_14d']
    if count is not None:
        text+=f' · Unique repository visitors over 14 days · {count:,}'
    return text


def visitor(c,data):
    """Center a single-line tagline above the byline at both widths."""
    m,mid=c.mobile,c.w/2
    count=data['repo_visitors_14d']
    tint='#b9d0df' if c.dark else '#3e596f'
    y=49 if m else 55
    height=y+(10 if m else 13)
    c.css.append('@keyframes appear{from{opacity:0;transform:translateY(3px)}to{opacity:1;transform:translateY(0)}}'
                 '.intro{animation:appear .95s ease-out both}'
                 '@keyframes shimmer{0%,100%{text-shadow:0 0 0 transparent}50%{text-shadow:0 0 7px #66bcffcc}}'
                 '.stars{animation:shimmer 4.2s ease-in-out infinite}')
    c.add('<g class="intro">')
    c.txt(mid,21 if m else 25,INTRO,17.4 if m else 18.8,tint,300,'middle',.45 if m else 1.02)
    accent='#d1efff' if c.dark else '#006f86'
    c.svg[-1]=c.svg[-1].replace('stars ✨</text>',f'<tspan class="stars" fill="{accent}" font-weight="500">stars</tspan> <tspan font-family="Apple Color Emoji,Segoe UI Emoji,Noto Color Emoji,sans-serif" fill="#ffbf26" font-weight="400">✨</tspan></text>')
    c.add('</g>')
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


MEASURES = (('Stars earned','stars'), ('Public commits','commits'), ('Pull requests','pr'),
            ('Issues opened','issue'), ('Contributed to','contributed_repos'))
ICON_KEYS = ('commits','pr','issue')
ICONS = {
    'stars':'<path d="M12 2.7l2.86 5.97 6.54.9-4.77 4.57 1.19 6.49L12 17.5l-5.82 3.13 1.19-6.49L2.6 9.57l6.54-.9Z"/>',
    'commits':'<path d="M2 12h5m10 0h5"/><circle cx="12" cy="12" r="5"/>',
    'pr':'<path d="M5.5 8v8m6.5-10h3.5q3 0 3 3v7M15 3l-3 3 3 3"/><circle cx="5.5" cy="5.5" r="2.4"/><circle cx="5.5" cy="18.5" r="2.4"/><circle cx="18.5" cy="18.5" r="2.4"/>',
    'issue':'<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.1" fill="currentColor" stroke="none"/>',
    'contributed_repos':'<path d="M4 18V5.5A2.5 2.5 0 0 1 6.5 3H20v17h-3M4 18a2.5 2.5 0 0 1 2.5-2.5H20M4 18q0 2 2.5 2M9 16v6l2.5-1.8L14 22v-6M8 7h6"/>'
}


def overview_label(data):
    parts = [f"{data[key]} {label}" + ('' if data[key]==1 else 's') for key,label in
             [('stars','star'),('commits','public commit'),('pr','pull request'),('issue','issue')]]
    repos = data['contributed_repos']
    parts.append(f"contributed to {repos} public " + ('repository' if repos==1 else 'repositories'))
    langs = ', '.join(f'{name} {share:.2f}%' for name,share in percentages(data['languages']))
    level, percentile=community_rank.calculate(data)
    return ('GitHub Stats · '+', '.join(parts)+f'. Community Rank {level}, ring progress {100-percentile:.2f}%. '
            +'Estimate by GitHub Readme Stats, not an official GitHub rating. '
            +'Most Used Languages · '+(langs or 'No public data'))


def overview(c, data, *, animated=True):
    """Paired cards with GitHub Readme Stats rank and public language shares."""
    m=c.mobile
    w=c.w
    left=w if m else 490
    gap=14 if m else 16
    h=242 if m else 250
    rx,ry=(0,h+gap) if m else (left+gap,0)
    pad=20 if m else 24
    if c.dark:
        bg,edge,track='#111c29','#2c3c4e','#26384a'
        heading,ink,sub,number='#b8dfff','#dce6f0','#a6b9c9','#f1f7ff'
        blue,lilac,mint,amber='#7dceff','#baa6ff','#76e2cc','#ffcca2'
        bars=(blue,lilac,mint,'#f1b2d6')
    else:
        bg,edge,track='#fff9ec','#e7d9bd','#ece4d1'
        heading,ink,sub,number='#075e76','#273f56','#53677a','#0b304c'
        blue,lilac,mint,amber='#078ba5','#eeac27','#4876bc','#c7880f'
        bars=(blue,lilac,mint,'#e27455')
    hues=dict(zip(ICON_KEYS,(blue,lilac,mint)))
    motion_css=(
        '@keyframes fillBar{from{transform:scaleX(0)}to{transform:scaleX(1)}}'
        '@keyframes reveal{from{opacity:0}to{opacity:1}}'
        '@keyframes sweep{from{stroke-dashoffset:100}}'
        '.fill,.share,.sweep{animation-duration:1.06s;animation-fill-mode:both;'
        'animation-timing-function:cubic-bezier(.32,.06,.22,1)}'
        '.fill{transform-origin:0 0;animation-name:fillBar}.share{animation-name:reveal}'
        '.sweep{animation-name:sweep}'
        '@media print{.fill,.share,.sweep{animation:none!important}}')
    if animated:c.css.append(motion_css)
    body=16 if m else 16.5
    for x,y,width,name in [(0,0,left,'GitHub Stats'),(rx,ry,w-rx,'Most Used Languages')]:
        c.rect(x+.5,y+.5,width-1,h-1,6,bg,f'stroke="{edge}" stroke-width="1"')
        c.txt(x+pad,y+33,name,20 if m else 21,heading,600,space=-.35,mono=True)
        c.line(x+pad,y+48.5,x+width-pad,y+48.5,edge)
    column=203 if m else 249
    mid=143 if m else 147
    cy=125 if m else 128
    cx=294 if m else 370
    for i,(label,key) in enumerate(MEASURES):
        y=mid+(i-2)*(33 if m else 34)
        tone=hues.get(key,amber if key=='stars' else sub)
        c.add(f'<g transform="translate({pad} {y-10}) scale(.83333)" fill="none" color="{tone}" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round">{ICONS[key]}</g>')
        if m and key=='contributed_repos':label='Repositories'
        c.txt(pad+30,y+5.5,label,body,ink,450)
        count=data[key]
        value=f'{count:,}'
        if key=='contributed_repos' and not m:value+=' repo' if count==1 else ' repos'
        c.txt(column,y+5.5,value,min(body+1,(64 if m else 132)/max(1,len(value))),number,600,'end',mono=True)
    level, percentile=community_rank.calculate(data)
    radius=46 if m else 53
    sw=8 if m else 9
    circle=f'cx="{cx}" cy="{cy}" r="{radius}" stroke-width="{sw}" fill="none"'
    c.add(f'<circle {circle} stroke="{track}"/>')
    # With pathLength=100 the actual offset equals upstream percentile.
    # Omit zero-progress strokes entirely, including their rounded end caps.
    if percentile < 100:
        c.add(f'<circle {circle} class="sweep" pathLength="100" transform="rotate(-90 {cx} {cy})" '
              f'stroke="{blue}" stroke-linecap="round" stroke-dasharray="100 100" '
              f'stroke-dashoffset="{percentile:.12f}"/>')
    c.txt(cx,cy+(12 if m else 14),level.replace('-', '−'),38 if m else 44,number,600,'middle',-.8,mono=True)
    c.txt(cx,mid+(66 if m else 68)+5.5,'Community Rank',13.5 if m else 14.5,sub,500,'middle',-.16)
    rows=percentages(data['languages'])
    x,end=rx+pad,w-pad
    length=end-x
    for i,(name,share) in enumerate(rows):
        y=ry+76+i*(44 if m else 45)
        label=name if len(name)<=23 else name[:22]+'…'
        c.txt(x,y,label,body,ink,450)
        c.add('<g class="share">')
        c.txt(end,y,f'{share:.2f}%',body+1,number,600,'end',mono=True)
        c.add('</g>')
        c.rect(x,y+10,length,8,4,track)
        if share>0:
            c.add(f'<g transform="translate({x} {y+10})"><g class="fill">')
            c.rect(0,0,length*share/100,8,4,bars[i])
            c.add('</g></g>')
    if not rows:c.txt(x,ry+84,'No public data',16,sub)
    return c.finish(2*h+gap if m else h,overview_label(data))
