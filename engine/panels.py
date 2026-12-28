"""Responsive, self-contained overview and monthly calendar."""
import visual as v

icons=v.ICONS.copy()
icons.update(forks='<circle cx="6" cy="5" r="2.5"/><circle cx="18" cy="5" r="2.5"/><circle cx="12" cy="19" r="2.5"/><path d="M6 8v1q0 3 3 3h6q3 0 3-3V8m-6 4v4"/>',lines='<path d="M7 7l-5 5 5 5m10-10 5 5-5 5M14 4l-4 16"/>',activity='<path d="M2 12h5l3-9 4 18 3-9h5"/>')
rows=[('Stars earned','stars'),('Forks','forks'),('Contributions · 12mo','activity'),('Public commits','commits'),('Lines changed','lines'),('Pull requests','pr'),('Issues opened','issue'),('Repositories','contributed_repos')]


def label(data):
    return 'GitHub Overview · ' + ', '.join(f'{name}: {data[key]}' for name,key in rows) + f". Monthly Contributions {data['year']}."


def draw(c,data,*,animated=True,medium=False):
    stacked = c.mobile and not medium
    width,height = (394,572) if stacked else (846,278)
    left,right = (0,'0 294') if stacked else (21,'431 0')
    day = '--line:#d4dfeb;--title:#145786;--text:#364b61;--ice:#1778af;--purple:#7654bf;--num:#132f47'
    night = '--line:#293849;--title:#b5ddff;--text:#c2d0e0;--ice:#82cdff;--purple:#beafff;--num:#edf6ff'
    theme = f'svg{{{night if c.dark else day}}}'
    if not c.dark:
        theme += '@media(prefers-color-scheme:dark){svg{'+night+'}}'
    motion = """
@media(prefers-reduced-motion:no-preference){
.row{animation:slide 2s ease-in-out backwards}
.bar{transform-origin:0 230px;animation:grow .92s cubic-bezier(.23,.68,.26,1) backwards}
.value{animation:appear .36s ease-out backwards}}
@keyframes slide{from{transform:translateX(-788px)}to{transform:translateX(0)}}
@keyframes grow{from{transform:scaleY(0)}to{transform:scaleY(1)}}
@keyframes appear{from{opacity:0}to{opacity:1}}""" if animated else ''
    frame = '<rect x=".5" y=".5" width="393" height="277" rx="14" fill="none" stroke="var(--line)"/>'
    art=[f'''<svg xmlns="http://www.w3.org/2000/svg" id="monthly-panels" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img">
<title>{label(data)}</title>
<style>{theme}
text{{font-family:Inter,-apple-system,"Segoe UI",Arial,sans-serif;fill:var(--text);font-variant-numeric:tabular-nums}}
.heading{{font-size:18px;font-weight:600;letter-spacing:-.45px;fill:var(--title)}}
.num{{font-weight:500;fill:var(--num);text-anchor:end}}{motion}</style>
<defs><clipPath id="inside"><rect x="1" y="1" width="392" height="276" rx="13"/></clipPath>
<linearGradient id="gradient" x2="0" y2="1"><stop stop-color="var(--ice)"/><stop offset="1" stop-color="var(--purple)"/></linearGradient></defs>
<g transform="translate({left} 0)">{frame}<text class="heading" x="25" y="39">GitHub Overview</text>
<g clip-path="url(#inside)" font-size="{15 if stacked else 14}">''']
    for i,(name,key) in enumerate(rows):
        y=68+i*25
        color='purple' if i%2 else 'ice'
        art.append(f'''<g class="row" style="animation-delay:{150*(i+1)}ms">
<g transform="translate(25 {y-8}) scale(.66667)" color="var(--{color})" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" fill="none">{icons[key]}</g>
<text x="51" y="{y+5}">{name}</text><text class="num" x="369" y="{y+5}">{data[key]:,}</text></g>''')
    art.append(f'''</g></g><g transform="translate({right})">{frame}
<text class="heading" x="25" y="39">Monthly Contributions</text>
<text x="25" y="69" font-size="13">{data['year']}  ·  Jan – Dec</text>
<path stroke="var(--line)" d="M25 77.5H369M25 115.5H369M25 153.5H369M25 191.5H369M25 229.5H369"/>
<g text-anchor="middle" font-weight="500">''')
    peak=max(1,max(data['months']))
    for i,n in enumerate(data['months']):
        x=33+328*i/11
        art.append(f'<text x="{x:.2f}" y="254" font-size="{13 if stacked else 11}">{i+1:02}</text>')
        if n:
            h=125*n/peak
            art.append(f'''<rect class="bar" x="{x-8:.2f}" y="{230-h:.3f}" width="16" height="{h:.3f}" rx="2" fill="url(#gradient)" style="animation-delay:{90*i}ms"/>
<text class="value" x="{x:.2f}" y="{221-h:.3f}" font-size="13" style="animation-delay:{90*i+680}ms">{n}</text>''')
    return '\n'.join(art+['</g></g></svg>',''])
