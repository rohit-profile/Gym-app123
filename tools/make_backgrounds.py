"""Re-creates static/images/bg/*.jpg (vector gym scenes). Needs: pip install pillow playwright. Run: python tools/make_backgrounds.py static/images/bg"""
import random, sys, io, pathlib
from PIL import Image

W, H = 1920, 1080
GOLD, NEON, SILVER = "#e0ba62", "#3dfc92", "#c8cdd6"

DEFS = f'''
<defs>
 <linearGradient id="iron" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4a4e59"/><stop offset=".45" stop-color="#1e2026"/><stop offset="1" stop-color="#0d0e12"/></linearGradient>
 <linearGradient id="ironv" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#0f1014"/><stop offset=".35" stop-color="#3b3f49"/><stop offset=".6" stop-color="#1b1d23"/><stop offset="1" stop-color="#08090b"/></linearGradient>
 <linearGradient id="chrome" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f4f6fa"/><stop offset=".3" stop-color="#9aa0ab"/><stop offset=".55" stop-color="#e3e6ec"/><stop offset="1" stop-color="#4b4f58"/></linearGradient>
 <linearGradient id="goldg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe9a8"/><stop offset=".5" stop-color="{GOLD}"/><stop offset="1" stop-color="#7a5c1c"/></linearGradient>
 <radialGradient id="kb" cx=".35" cy=".3" r=".85"><stop offset="0" stop-color="#5a5f6b"/><stop offset=".5" stop-color="#1c1e24"/><stop offset="1" stop-color="#07080a"/></radialGradient>
 <radialGradient id="plate" cx=".4" cy=".35" r=".9"><stop offset="0" stop-color="#3c3f48"/><stop offset=".6" stop-color="#16171c"/><stop offset="1" stop-color="#050506"/></radialGradient>
 <linearGradient id="beam" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff2cf" stop-opacity=".34"/><stop offset="1" stop-color="#fff2cf" stop-opacity="0"/></linearGradient>
 <linearGradient id="beamn" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{NEON}" stop-opacity=".22"/><stop offset="1" stop-color="{NEON}" stop-opacity="0"/></linearGradient>
 <linearGradient id="floor" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#15171d"/><stop offset="1" stop-color="#050506"/></linearGradient>
 <linearGradient id="wall" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0a0b0f"/><stop offset="1" stop-color="#171920"/></linearGradient>
 <linearGradient id="skin" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#2a1d14"/><stop offset=".4" stop-color="#7a4a2a"/><stop offset="1" stop-color="#1a110b"/></linearGradient>
 <radialGradient id="vig" cx=".5" cy=".5" r=".75"><stop offset=".55" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".78"/></radialGradient>
 <filter id="b4"><feGaussianBlur stdDeviation="4"/></filter>
 <filter id="b10"><feGaussianBlur stdDeviation="10"/></filter>
 <filter id="b30"><feGaussianBlur stdDeviation="30"/></filter>
 <filter id="grain"><feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2" seed="4"/><feColorMatrix values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 .05 0"/></filter>
</defs>'''

def room(horizon=700, tint=GOLD, seed=1, windows=True):
    r = random.Random(seed)
    s = f'<rect width="{W}" height="{H}" fill="url(#wall)"/>'
    # wall panels / mirror strips
    if windows:
        for i in range(7):
            x = 40 + i * 280
            s += f'<rect x="{x}" y="90" width="210" height="{horizon-170}" rx="6" fill="#ffffff" opacity=".022"/>'
            s += f'<rect x="{x}" y="90" width="210" height="{horizon-170}" rx="6" fill="none" stroke="#fff" stroke-opacity=".05"/>'
    s += f'<rect y="{horizon}" width="{W}" height="{H-horizon}" fill="url(#floor)"/>'
    # floor boards in perspective
    for i in range(-12, 28):
        x2 = W/2 + (i - 8) * 260
        s += f'<line x1="{W/2 + (i-8)*70}" y1="{horizon}" x2="{x2}" y2="{H}" stroke="#fff" stroke-opacity=".035"/>'
    # ceiling beams of light
    for x in (330, 960, 1590):
        s += f'<polygon points="{x-40},0 {x+40},0 {x+360},{horizon+60} {x-360},{horizon+60}" fill="url(#beam)" opacity=".55"/>'
        s += f'<ellipse cx="{x}" cy="{horizon+85}" rx="330" ry="34" fill="{tint}" opacity=".10" filter="url(#b10)"/>'
    # bokeh
    for _ in range(26):
        x, y, rr = r.randint(0, W), r.randint(40, horizon), r.randint(8, 34)
        c = r.choice([tint, NEON, "#ffffff", SILVER])
        s += f'<circle cx="{x}" cy="{y}" r="{rr}" fill="{c}" opacity="{r.uniform(.04,.13):.3f}" filter="url(#b4)"/>'
    return s

def plate(cx, cy, rad, rim=GOLD, face=True):
    s = f'<circle cx="{cx}" cy="{cy}" r="{rad}" fill="url(#plate)" stroke="#000" stroke-width="2"/>'
    s += f'<circle cx="{cx}" cy="{cy}" r="{rad*.9}" fill="none" stroke="{rim}" stroke-opacity=".75" stroke-width="{max(2,rad*.035)}"/>'
    s += f'<circle cx="{cx}" cy="{cy}" r="{rad*.62}" fill="none" stroke="#fff" stroke-opacity=".06" stroke-width="{rad*.02}"/>'
    s += f'<circle cx="{cx}" cy="{cy}" r="{rad*.17}" fill="#050506" stroke="url(#chrome)" stroke-width="{rad*.04}"/>'
    s += f'<path d="M{cx-rad*.75},{cy-rad*.45} A{rad*.9},{rad*.9} 0 0 1 {cx+rad*.2},{cy-rad*.88}" stroke="#fff" stroke-opacity=".16" stroke-width="{rad*.05}" fill="none" stroke-linecap="round"/>'
    return s

def dumbbell(x, y, sc=1, rim=GOLD, glow=False):
    """Centered at x,y. Horizontal dumbbell, 360*sc wide."""
    w = 360 * sc
    s = f'<g transform="translate({x-w/2},{y-60*sc}) scale({sc})">'
    if glow:
        s += f'<ellipse cx="180" cy="130" rx="180" ry="14" fill="{rim}" opacity=".25" filter="url(#b10)"/>'
    s += '<rect x="90" y="52" width="180" height="16" rx="6" fill="url(#chrome)"/>'
    for ox in (0, 270):
        s += f'<rect x="{ox+10}" y="6" width="68" height="108" rx="14" fill="url(#iron)" stroke="#000" stroke-width="2"/>'
        s += f'<rect x="{ox+2}" y="22" width="84" height="76" rx="12" fill="url(#iron)" stroke="#000" stroke-width="2"/>'
        s += f'<rect x="{ox+14}" y="10" width="8" height="100" rx="4" fill="#fff" opacity=".13"/>'
        s += f'<rect x="{ox+6}" y="56" width="76" height="3" fill="{rim}" opacity=".7"/>'
    s += '</g>'
    return s

def rack(x, y, sc=1, tiers=3, count=6, seed=2):
    """Dumbbell rack: x,y = bottom center."""
    r = random.Random(seed)
    w = 1100 * sc
    s = f'<g>'
    h = tiers * 175 * sc
    for dx in (-w/2, w/2):
        s += f'<rect x="{x+dx-14*sc}" y="{y-h-30*sc}" width="{28*sc}" height="{h+30*sc}" fill="url(#ironv)" stroke="#000"/>'
    for t in range(tiers):
        ty = y - (t * 175 + 12) * sc
        s += f'<rect x="{x-w/2}" y="{ty}" width="{w}" height="{16*sc}" fill="url(#iron)" stroke="#000"/>'
        s += f'<rect x="{x-w/2}" y="{ty}" width="{w}" height="3" fill="#fff" opacity=".14"/>'
        step = w / (count + .4)
        for i in range(count):
            dxp = x - w/2 + step * (i + .7)
            scale = (.28 + .06 * ((i + t) % 3)) * sc * 1.15
            s += dumbbell(dxp, ty - 52 * scale * 1.1, scale, rim=r.choice([GOLD, GOLD, SILVER, NEON]))
    s += '</g>'
    return s

def kettle(x, y, rad, rim=GOLD):
    s = f'<ellipse cx="{x}" cy="{y+rad*.98}" rx="{rad*1.1}" ry="{rad*.14}" fill="#000" opacity=".55" filter="url(#b4)"/>'
    s += f'<path d="M{x-rad*.58},{y-rad*.5} C{x-rad*.7},{y-rad*1.75} {x+rad*.7},{y-rad*1.75} {x+rad*.58},{y-rad*.5}" fill="none" stroke="#050506" stroke-width="{rad*.3}" stroke-linecap="round"/>'
    s += f'<path d="M{x-rad*.58},{y-rad*.5} C{x-rad*.7},{y-rad*1.75} {x+rad*.7},{y-rad*1.75} {x+rad*.58},{y-rad*.5}" fill="none" stroke="#3a3d46" stroke-width="{rad*.07}" stroke-linecap="round" transform="translate(-{rad*.04},-{rad*.04})"/>'
    s += f'<circle cx="{x}" cy="{y}" r="{rad}" fill="url(#kb)" stroke="#000" stroke-width="2"/>'
    s += f'<ellipse cx="{x-rad*.35}" cy="{y-rad*.38}" rx="{rad*.18}" ry="{rad*.3}" fill="#fff" opacity=".13" transform="rotate(35 {x-rad*.35} {y-rad*.38})"/>'
    s += f'<circle cx="{x}" cy="{y+rad*.1}" r="{rad*.34}" fill="none" stroke="{rim}" stroke-opacity=".7" stroke-width="{rad*.035}"/>'
    return s

def barbell(x, y, length=1500, plates=((150,1),(120,1),(90,1)), rim=GOLD, sc=1):
    s = f'<rect x="{x-length/2}" y="{y-9*sc}" width="{length}" height="{18*sc}" rx="6" fill="url(#chrome)"/>'
    s += f'<rect x="{x-length/2}" y="{y-9*sc}" width="{length}" height="3" fill="#fff" opacity=".6"/>'
    for side in (-1, 1):
        px = x + side * (length / 2 - 90 * sc)
        off = 0
        for rad, _ in plates:
            w = 34 * sc
            px2 = px - side * off
            s += f'<rect x="{px2-w/2}" y="{y-rad*sc}" width="{w}" height="{rad*2*sc}" rx="{10*sc}" fill="url(#ironv)" stroke="#000" stroke-width="2"/>'
            s += f'<rect x="{px2-w/2+4}" y="{y-rad*sc+6}" width="5" height="{rad*2*sc-12}" fill="#fff" opacity=".13"/>'
            s += f'<rect x="{px2-w/2}" y="{y-3}" width="{w}" height="6" fill="{rim}" opacity=".5"/>'
            off += w + 4 * sc
    return s

def treadmill(x, y, sc=1, screen=NEON):
    s = f'<g transform="translate({x},{y}) scale({sc})">'
    s += f'<ellipse cx="0" cy="12" rx="260" ry="22" fill="#000" opacity=".6" filter="url(#b10)"/>'
    s += '<polygon points="-230,0 230,0 190,-52 -190,-52" fill="url(#iron)" stroke="#000" stroke-width="3"/>'
    s += '<polygon points="-190,-52 190,-52 170,-62 -170,-62" fill="#0c0d10" stroke="#000" stroke-width="2"/>'
    for i in range(-6, 7):
        s += f'<line x1="{i*26}" y1="-52" x2="{i*30}" y2="-1" stroke="#fff" stroke-opacity=".05"/>'
    for sx in (-1, 1):
        s += f'<polygon points="{sx*200},-52 {sx*214},-52 {sx*238},-330 {sx*224},-330" fill="url(#ironv)" stroke="#000" stroke-width="2"/>'
        s += f'<path d="M{sx*226},-330 C{sx*180},-345 {sx*100},-345 {sx*60},-318" fill="none" stroke="#2a2d35" stroke-width="16" stroke-linecap="round"/>'
    s += '<rect x="-92" y="-420" width="184" height="110" rx="18" fill="url(#iron)" stroke="#000" stroke-width="3"/>'
    s += f'<rect x="-76" y="-406" width="152" height="62" rx="9" fill="#04110b" stroke="{screen}" stroke-opacity=".8"/>'
    s += f'<rect x="-76" y="-406" width="152" height="62" rx="9" fill="{screen}" opacity=".16" filter="url(#b4)"/>'
    s += f'<polyline points="-62,-364 -38,-380 -16,-366 6,-392 30,-372 54,-384" fill="none" stroke="{screen}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>'
    for i in range(5):
        s += f'<circle cx="{-56+i*28}" cy="-326" r="7" fill="{GOLD if i==2 else "#3a3d46"}"/>'
    s += f'<line x1="-60" y1="-310" x2="-100" y2="-90" stroke="#1a1c21" stroke-width="12"/><line x1="60" y1="-310" x2="100" y2="-90" stroke="#1a1c21" stroke-width="12"/>'
    s += '</g>'
    return s

def bag(x, top, length=420, rad=70, rim=GOLD):
    s = f'<line x1="{x-40}" y1="{top}" x2="{x}" y2="{top+60}" stroke="#555" stroke-width="5"/><line x1="{x+40}" y1="{top}" x2="{x}" y2="{top+60}" stroke="#555" stroke-width="5"/>'
    y = top + 60
    s += f'<rect x="{x-rad}" y="{y}" width="{rad*2}" height="{length}" rx="{rad*.45}" fill="url(#ironv)" stroke="#000" stroke-width="3"/>'
    s += f'<rect x="{x-rad+12}" y="{y+10}" width="14" height="{length-20}" rx="7" fill="#fff" opacity=".13"/>'
    for f in (.18, .5, .82):
        s += f'<rect x="{x-rad}" y="{y+length*f-8}" width="{rad*2}" height="16" fill="{rim}" opacity=".75"/>'
    s += f'<ellipse cx="{x}" cy="{y+length+30}" rx="{rad*1.3}" ry="14" fill="#000" opacity=".55" filter="url(#b10)"/>'
    return s

def glove(x, y, sc=1, rim=GOLD):
    s = f'<g transform="translate({x},{y}) scale({sc})">'
    s += '<path d="M-70,10 C-86,-70 -40,-120 30,-118 C95,-116 110,-60 92,-10 C84,20 60,40 40,54 L-36,58 C-60,50 -66,34 -70,10Z" fill="url(#kb)" stroke="#000" stroke-width="3"/>'
    s += '<path d="M-36,58 L40,54 L44,100 L-34,104Z" fill="#101114" stroke="#000" stroke-width="3"/>'
    s += f'<rect x="-34" y="70" width="78" height="10" fill="{rim}" opacity=".8"/>'
    s += '<path d="M-40,-62 C-10,-100 50,-100 70,-70" stroke="#fff" stroke-opacity=".16" stroke-width="8" fill="none" stroke-linecap="round"/>'
    s += '</g>'
    return s

def pullup(x, top, width=1200, rim=GOLD):
    s = f'<rect x="{x-width/2}" y="{top}" width="{width}" height="22" rx="11" fill="url(#chrome)"/>'
    for sx in (-1, 1):
        s += f'<rect x="{x+sx*width/2-12}" y="{top-20}" width="24" height="760" fill="url(#ironv)" stroke="#000"/>'
    for dx in (-110, 110):
        s += f'<line x1="{x+dx}" y1="{top+22}" x2="{x+dx}" y2="{top+330}" stroke="#7a5c1c" stroke-width="8"/>'
        s += f'<circle cx="{x+dx}" cy="{top+370}" r="46" fill="none" stroke="url(#goldg)" stroke-width="12"/>'
        s += f'<circle cx="{x+dx}" cy="{top+370}" r="46" fill="none" stroke="#fff" stroke-opacity=".18" stroke-width="2"/>'
    return s

def squat_rack(x, y, sc=1):
    s = f'<g transform="translate({x},{y}) scale({sc})">'
    for sx in (-1, 1):
        s += f'<rect x="{sx*330-22}" y="-760" width="44" height="760" fill="url(#ironv)" stroke="#000" stroke-width="3"/>'
        s += f'<rect x="{sx*330+(-90 if sx<0 else 22)}" y="-40" width="68" height="40" fill="url(#iron)" stroke="#000"/>'
        for k in range(9):
            s += f'<circle cx="{sx*330}" cy="{-90-k*72}" r="5" fill="#000" opacity=".8"/>'
        s += f'<path d="M{sx*330},{-480} h{-sx*70} v-26 h{sx*20}" fill="none" stroke="#9aa0ab" stroke-width="14" stroke-linecap="round"/>'
    s += '<rect x="-352" y="-770" width="704" height="30" rx="4" fill="url(#iron)" stroke="#000" stroke-width="3"/>'
    s += f'<rect x="-352" y="-770" width="704" height="4" fill="{GOLD}" opacity=".7"/>'
    s += '</g>'
    s += barbell(x, y - 520 * sc, length=1100 * sc, plates=((130 * 1, 1), (100, 1)), sc=sc * .9)
    return s

def bench(x, y, sc=1):
    s = f'<g transform="translate({x},{y}) scale({sc})">'
    s += '<ellipse cx="0" cy="6" rx="260" ry="18" fill="#000" opacity=".6" filter="url(#b10)"/>'
    s += '<rect x="-170" y="-130" width="340" height="46" rx="20" fill="url(#kb)" stroke="#000" stroke-width="3"/>'
    s += f'<rect x="-150" y="-126" width="300" height="5" rx="2" fill="{GOLD}" opacity=".6"/>'
    s += '<rect x="-12" y="-84" width="24" height="84" fill="url(#ironv)" stroke="#000"/><rect x="-150" y="-12" width="300" height="14" rx="5" fill="url(#iron)" stroke="#000"/>'
    s += '</g>'
    return s

def wall_plates(x, y, cols=7, rows=2, rad=90):
    s = ""
    for r_ in range(rows):
        for c in range(cols):
            s += plate(x + c * rad * 2.15, y + r_ * rad * 2.15, rad * (1 - .1 * ((r_ + c) % 3 == 0)), rim=[GOLD, SILVER, NEON][(c + r_) % 3])
    return s

def reflect(content, horizon_y):
    """Faint mirrored copy below the floor line."""
    return f'<g opacity=".16" transform="translate(0,{2*horizon_y}) scale(1,-1)" filter="url(#b4)">{content}</g>'

def wrap(body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">{DEFS}{body}<rect width="{W}" height="{H}" fill="url(#vig)"/><rect width="{W}" height="{H}" filter="url(#grain)"/></svg>'

def S_login():
    b = room(720, GOLD, 11)
    plates = (( 150,1),(125,1),(95,1))
    rack_ = f'<rect x="120" y="470" width="1680" height="16" fill="url(#iron)" stroke="#000"/>'
    items = barbell(960, 650, 1500, plates, sc=1.0)
    items += plate(470, 800, 150) + plate(1450, 820, 150, rim=SILVER) + plate(700, 900, 110, rim=NEON)
    items += dumbbell(1180, 905, .9)
    b += items
    return wrap(b)

def S_dashboard():
    b = room(760, GOLD, 5)
    items = rack(960, 930, 1.35, tiers=3, count=7, seed=4)
    b += items
    return wrap(b)

def S_members():
    b = room(740, NEON, 9)
    items = wall_plates(180, 250, cols=8, rows=2, rad=92)
    items += bench(560, 930, 1.3) + bench(1380, 960, 1.55)
    items += dumbbell(960, 960, 1.1, glow=True)
    b += items
    return wrap(b)

def S_plans():
    b = room(740, GOLD, 21)
    items = barbell(960, 560, 1700, ((205,1),(170,1),(140,1),(110,1)), sc=1.3)
    items += plate(420, 900, 160) + plate(1500, 890, 160, rim=SILVER)
    b += items
    return wrap(b)

def S_fees():
    b = room(760, GOLD, 31)
    items = ""
    xs = [260, 520, 800, 1100, 1400, 1680]
    rs = [105, 130, 150, 125, 140, 100]
    for i, (x, r_) in enumerate(zip(xs, rs)):
        items += kettle(x, 880 - (i % 2) * 40, r_, rim=[GOLD, NEON, SILVER][i % 3])
    b += items
    return wrap(b)

def S_cardio():
    b = room(740, NEON, 41)
    items = treadmill(520, 940, 1.15) + treadmill(1060, 900, .98, screen=GOLD) + treadmill(1560, 860, .85)
    b += items
    return wrap(b)

def S_boxing():
    b = room(740, GOLD, 51)
    items = bag(520, -20, 520, 78) + bag(960, -20, 600, 86, rim=NEON) + bag(1400, -20, 520, 78)
    items += glove(300, 930, 1.4) + glove(1640, 940, 1.5, rim=NEON)
    b += items
    return wrap(b)

def S_rings():
    b = room(740, GOLD, 61)
    items = pullup(960, 240, 1300)
    items += plate(300, 900, 130) + kettle(1620, 890, 120, rim=NEON)
    b += items
    return wrap(b)

def S_rack():
    b = room(760, GOLD, 71)
    items = squat_rack(960, 940, 1.15)
    items += plate(330, 920, 120) + plate(1600, 930, 130, rim=SILVER) + dumbbell(520, 970, .7) + dumbbell(1400, 985, .7)
    b += items
    return wrap(b)

SCENES = {"login": S_login, "dashboard": S_dashboard, "members": S_members, "plans": S_plans, "fees": S_fees,
          "cardio": S_cardio, "boxing": S_boxing, "rings": S_rings, "rack": S_rack}

if __name__ == "__main__":
    from playwright.sync_api import sync_playwright
    out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    names = sys.argv[2:] or list(SCENES)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": W, "height": H})
        for name in names:
            page.set_content(f'<body style="margin:0;background:#000">{SCENES[name]()}</body>')
            png = page.screenshot(type="png")
            im = Image.open(io.BytesIO(png)).convert("RGB")
            im.save(out / f"{name}.jpg", "JPEG", quality=72, optimize=True, progressive=True)
            print(name, (out / f"{name}.jpg").stat().st_size // 1024, "KB")
        browser.close()
