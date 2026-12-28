"""Profile lettering, signature, community rank and activity."""
from __future__ import annotations

import json
from html import escape
from pathlib import Path
from facts import OWNER
import community_rank

SIGNATURE='Hello, i_am_DunDunDun'
INTRO='Somewhere between code and the stars ✨'
TYPE=json.loads(Path(__file__).with_name('signature.json').read_text(encoding='utf8'))
SANS="-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
MONO="'SFMono-Regular',Consolas,'Liberation Mono',monospace"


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


def wordmark(c,*,animated=True):
    """Outlined lettering, an unchanging soft halo, and a proportional typing cursor."""
    if TYPE['text']!=SIGNATURE or set(TYPE['paths'])!=set(SIGNATURE):raise ValueError('Typeset the signature first')
    h=52 if c.mobile else 76
    positions=[0]
    for i,char in enumerate(SIGNATURE):
        tracking=TYPE['tracking'] if i<len(SIGNATURE)-1 else 0
        positions.append(positions[-1]+TYPE['advance'][char]+tracking)
    # Reserve space for the slant and caret even with a longer greeting.
    em=min(30 if c.mobile else 36,(c.w-32)*TYPE['em']/positions[-1])
    if c.mobile:
        em *= .90  # Keep the full greeting and caret inside wider side margins.
    scale=em/TYPE['em']
    distance=positions[-1]*scale
    start=(c.w-distance)/2;baseline=h/2+.277*em-(2 if c.mobile else 4)
    colors=('#f5f9fd','#d5eaf6','#9edbfd') if c.dark else ('#0b1726','#142b42','#254765')
    halo='#94d9ff' if c.dark else '#7897b0'
    blur=1.45 if c.mobile else 2.1
    if animated:
        c.css.append(':root{--phase:0s}@keyframes show{0%,49%{opacity:0}50%,100%{opacity:1}}@keyframes blink{0%,54%{opacity:1}55%,100%{opacity:0}}')
    c.add(f'''<defs>
<linearGradient id="silver" gradientUnits="userSpaceOnUse" x1="0" y1="720" x2="0" y2="-165">
<stop stop-color="{colors[0]}"/><stop offset=".56" stop-color="{colors[1]}"/><stop offset="1" stop-color="{colors[2]}"/>
</linearGradient>
<filter id="halo" x="0" y="0" width="{c.w}" height="{h}" filterUnits="userSpaceOnUse" color-interpolation-filters="sRGB">
<feGaussianBlur in="SourceAlpha" stdDeviation="{blur}" result="mist"/>
<feFlood flood-color="{halo}" flood-opacity="{.19 if c.dark else .08}" result="light"/>
<feComposite in="light" in2="mist" operator="in" result="edge"/>
<feMerge><feMergeNode in="edge"/><feMergeNode in="SourceGraphic"/></feMerge>
</filter></defs>
<g filter="url(#halo)"><g fill="url(#silver)" transform="translate({start:.4f} {baseline:.4f}) scale({scale:.9f} {-scale:.9f}) skewX(3.4)">''')
    times=[.26+.106*i+(.16 if i>5 else 0) for i in range(len(SIGNATURE))]
    duration=round(times[-1]+.12,3)
    stops=['0%{transform:translateX(0)}']
    for i,(char,delay) in enumerate(zip(SIGNATURE,times)):
        path=TYPE['paths'][char]
        style=f' style="animation:show .02s linear calc(var(--phase) + {delay:.3f}s) backwards"' if animated else ''
        if path:
            c.add(f'<path d="{path}" transform="translate({positions[i]} 0)"{style}/>')
        stops.append(f'{100*(delay+.01)/duration:.6f}%{{transform:translateX({positions[i+1]*scale:.4f}px)}}')
    stops.append(f'100%{{transform:translateX({distance:.4f}px)}}')
    c.add('</g></g>')
    if not animated:
        return c.finish(h,SIGNATURE)
    c.css.append('@keyframes type{'+''.join(stops)+'}')
    c.add(f'<g transform="translate({start:.4f} {baseline:.4f})">')
    c.add(f'<g style="animation:type {duration}s steps(1,end) var(--phase) both" transform="translate({distance:.4f} 0)">')
    c.rect(1,-.73*em,1.45 if c.mobile else 1.8,.83*em,0,c.ice,
           f'style="animation:show .02s linear calc(var(--phase) + .23s) backwards,blink 1.12s steps(1,end) calc(var(--phase) + {duration}s) infinite"')
    c.add('</g></g>')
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
    level, percentile=community_rank.calculate(data)
    return ('GitHub Stats · '+', '.join(parts)+f'. Community Rank {level}, ring progress {100-percentile:.2f}%. '
            +'Estimate by GitHub Readme Stats, not an official GitHub rating.')


CARD_RADIUS = 16
REGULAR, EMPHASIS = 400, 600
STATS_MOTION = (
    '@keyframes sweep{from{stroke-dashoffset:100}}'
    '.sweep{animation:sweep 320ms cubic-bezier(0,0,.58,1) backwards}'
    '@media print{.sweep{animation:none!important}}'
)


def panel(c,x,y,width,height,fill):
    """Two mirrored cubic segments per corner, flat curvature at straight joins."""
    r=CARD_RADIUS
    path=[f'M{x+r} {y}']
    for ox,oy,ux,uy in [(x+width-r,y,1,0),(x+width,y+height-r,0,1),
                        (x+r,y+height,-1,0),(x,y+r,0,-1)]:
        def point(a,b):
            return f'{ox+r*(a*ux-b*uy):.2f} {oy+r*(a*uy+b*ux):.2f}'
        path.append(f'L{ox} {oy}C{point(.32,0)} {point(.53,0)} {point(.75,.25)}'
                    f'C{point(1,.47)} {point(1,.68)} {point(1,1)}')
    c.add(f'<path fill="{fill}" d="{"".join(path)}Z"/>')


def overview(c,data,*,animated=True,medium=False):
    m,w=c.mobile,c.w
    if medium:
        c.w=528
    # README scales images to the cover width. Center the visible panel within it.
    width,h,pad=(w,200,16) if m else (624,208,32)
    if c.dark:
        bg,rule,track='#111d2b','#304358','#263b50'
        heading,ink,sub,number='#bce1ff','#d6e3ef','#a7bed1','#edf7ff'
        blue,lilac,mint,amber='#7ecfff','#b9adff','#72dccc','#ffd09b'
    else:
        bg,rule,track='#fff9ed','#e1d5bd','#ece3d2'
        heading,ink,sub,number='#075e76','#293f52','#526779','#10334b'
        blue,lilac,mint,amber='#0789a0','#dda02b','#507bc2','#b8760b'
    if animated:
        c.css.append(STATS_MOTION)
    body=16
    title=18 if m else 19
    c.add(f'<g transform="translate({(c.w-width)//2} 0)">')
    panel(c,0,0,width,h,bg)
    c.txt(pad,28 if m else 31,'GitHub Stats',title,heading,EMPHASIS,space=-.25)
    rule_y=40.5 if m else 44.5
    c.line(pad,rule_y,width-pad,rule_y,rule,.8)

    column=220 if m else 332
    cx=304 if m else 478
    cy=104 if m else 108
    baseline=66 if m else 70
    hues=dict(zip(ICON_KEYS,(blue,lilac,mint)))
    for i,(label,key) in enumerate(MEASURES):
        y=baseline+i*28
        tone=hues.get(key,amber if key=='stars' else sub)
        c.add(f'<g transform="translate({pad} {y-15}) scale(.75)" fill="none" color="{tone}" '
              f'stroke="currentColor" stroke-width="1.85" stroke-linejoin="round" '
              f'stroke-linecap="round">{ICONS[key]}</g>')
        if key=='contributed_repos':
            label='Repositories' if m else 'Repos contributed to'
        c.txt(pad+28,y,label,body,ink,REGULAR)
        value=f'{data[key]:,}'
        c.txt(column,y,value,min(body,(80 if m else 108)/len(value)),number,EMPHASIS,'end',mono=True)

    level,percentile=community_rank.calculate(data)
    radius=36 if m else 44
    circle=f'cx="{cx}" cy="{cy}" r="{radius}" stroke-width="5" fill="none"'
    c.add(f'<circle {circle} stroke="{track}"/>')
    if percentile<100:
        c.add(f'<circle {circle} class="sweep" pathLength="100" transform="rotate(-90 {cx} {cy})" '
              f'stroke="{blue}" stroke-linecap="round" stroke-dasharray="100 100" '
              f'stroke-dashoffset="{percentile:.12f}"/>')
    c.txt(cx,cy+10,level.replace('-', '−'),30 if m else 32,number,EMPHASIS,'middle',mono=True)
    c.txt(cx,cy+radius+24,'Community Rank',12.5 if m else 13,sub,REGULAR,'middle')

    c.add('</g>')
    return c.finish(h,overview_label(data))
