"""畫派對房的向量美術：12 個頭像貼紙、4 張道具卡面，輸出成 SVG。

用法（在專案根目錄）：python tools/draw_art.py static/img
統一畫風：深咖啡粗描邊 #3A2A1A、白色貼紙邊、柔和陰影、大眼睛加腮紅。
要改顏色或造型，改這個檔案再重跑一次即可；頭像 key 要和 engine/avatars.py 一致。"""
import sys
from pathlib import Path

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "static/img")
INK = "#3A2A1A"
RED, GREEN, GOLD, CREAM, PINK = "#D7263D", "#2E9E5B", "#F2C14E", "#FFF8E7", "#FF8FAB"
SW = 5  # 描邊粗細


def face(cx, cy, gap=13, smile=True, cheek_dx=24, cheek_dy=12, light_eyes=False):
    eye = CREAM if light_eyes else INK
    hi = INK if light_eyes else "#fff"
    s = ""
    for dx in (-gap, gap):
        s += f'<ellipse cx="{cx+dx}" cy="{cy}" rx="6" ry="8" fill="{eye}"/><circle cx="{cx+dx+2}" cy="{cy-3}" r="2.2" fill="{hi}"/>'
    s += f'<ellipse cx="{cx-cheek_dx}" cy="{cy+cheek_dy}" rx="7" ry="4" fill="{PINK}" opacity="0.9"/>'
    s += f'<ellipse cx="{cx+cheek_dx}" cy="{cy+cheek_dy}" rx="7" ry="4" fill="{PINK}" opacity="0.9"/>'
    if smile:
        s += f'<path d="M{cx-8} {cy+12} Q{cx} {cy+20} {cx+8} {cy+12}" fill="none" stroke="{eye}" stroke-width="4" stroke-linecap="round"/>'
    return s


def avatar(backing, body, title):
    """backing：用來畫白色貼紙邊的形狀（會加粗白邊與陰影）；body：角色本體。"""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200" role="img" aria-label="{title}">
<title>{title}</title>
<defs><filter id="s" filterUnits="userSpaceOnUse" x="0" y="0" width="200" height="200"><feDropShadow dx="0" dy="6" stdDeviation="5" flood-color="#000" flood-opacity="0.35"/></filter></defs>
<g filter="url(#s)" fill="#fff" stroke="#fff" stroke-width="22" stroke-linejoin="round" stroke-linecap="round">{backing}</g>
{body}
</svg>
'''


A = {}

TREE = "M100 20 L152 88 L134 88 L170 142 L30 142 L66 88 L48 88 Z"
A["tree"] = avatar(
    f'<path d="{TREE} M86 142 h28 v24 h-28 Z"/>',
    f'''<rect x="86" y="138" width="28" height="26" rx="4" fill="#8A5A2B" stroke="{INK}" stroke-width="{SW}"/>
<path d="{TREE}" fill="{GREEN}" stroke="{INK}" stroke-width="{SW}" stroke-linejoin="round"/>
<path d="M62 112 Q100 128 140 108" fill="none" stroke="{GOLD}" stroke-width="5" stroke-linecap="round"/>
<polygon points="100,4 106,18 121,18 109,27 113,41 100,33 87,41 91,27 79,18 94,18" fill="{GOLD}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>
{face(100, 84)}
<circle cx="60" cy="128" r="7" fill="{RED}" stroke="{INK}" stroke-width="3"/><circle cx="118" cy="128" r="7" fill="{GOLD}" stroke="{INK}" stroke-width="3"/>
<circle cx="146" cy="132" r="6" fill="{PINK}" stroke="{INK}" stroke-width="3"/><circle cx="80" cy="64" r="5" fill="{RED}" stroke="{INK}" stroke-width="3"/>''',
    "聖誕樹")


def star_points(cx, cy, ro, ri, n=5):
    import math
    pts = []
    for i in range(n * 2):
        r = ro if i % 2 == 0 else ri
        a = -math.pi / 2 + i * math.pi / n
        pts.append(f"{cx + r * math.cos(a):.1f},{cy + r * math.sin(a):.1f}")
    return " ".join(pts)


STAR = star_points(100, 108, 84, 42)
A["star"] = avatar(
    f'<polygon points="{STAR}"/>',
    f'''<polygon points="{STAR}" fill="{GOLD}" stroke="{INK}" stroke-width="{SW}" stroke-linejoin="round"/>
<polygon points="{star_points(100, 108, 60, 30)}" fill="#FFD77A" opacity="0.7"/>
{face(100, 104, cheek_dx=22)}
<path d="M40 40 l6 -10 l6 10 l-6 10 Z" fill="#fff" opacity="0.9"/><path d="M156 156 l4 -7 l4 7 l-4 7 Z" fill="#fff" opacity="0.9"/>''',
    "星星")

BELL = "M100 34 C64 34 58 72 58 100 C58 126 46 140 36 152 L164 152 C154 140 142 126 142 100 C142 72 136 34 100 34 Z"
A["bell"] = avatar(
    f'<path d="{BELL}"/><circle cx="100" cy="164" r="14"/><circle cx="100" cy="28" r="18"/>',
    f'''<circle cx="100" cy="162" r="13" fill="{RED}" stroke="{INK}" stroke-width="{SW}"/>
<path d="{BELL}" fill="{GOLD}" stroke="{INK}" stroke-width="{SW}" stroke-linejoin="round"/>
<path d="M44 140 L156 140" stroke="#D9A633" stroke-width="7"/>
<path d="M100 32 C80 10 62 24 78 38 Z M100 32 C120 10 138 24 122 38 Z" fill="{RED}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>
<circle cx="100" cy="33" r="7" fill="{RED}" stroke="{INK}" stroke-width="4"/>
<path d="M76 64 Q80 50 92 46" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round" opacity="0.7"/>
{face(100, 98, cheek_dx=23)}''',
    "鈴鐺")

A["gift"] = avatar(
    '<rect x="38" y="78" width="124" height="98" rx="8"/><rect x="30" y="58" width="140" height="32" rx="8"/><path d="M100 60 C72 18 46 40 74 58 Z M100 60 C128 18 154 40 126 58 Z"/>',
    f'''<rect x="38" y="80" width="124" height="96" rx="8" fill="{RED}" stroke="{INK}" stroke-width="{SW}"/>
<rect x="30" y="60" width="140" height="30" rx="8" fill="#FF5C6E" stroke="{INK}" stroke-width="{SW}"/>
<rect x="89" y="60" width="22" height="116" fill="{GOLD}" stroke="{INK}" stroke-width="4"/>
<path d="M100 60 C72 18 46 40 74 58 Z M100 60 C128 18 154 40 126 58 Z" fill="{GOLD}" stroke="{INK}" stroke-width="{SW}" stroke-linejoin="round"/>
{face(100, 122, gap=30, cheek_dx=44, smile=False)}
<path d="M91 140 Q100 147 109 140" fill="none" stroke="{INK}" stroke-width="4" stroke-linecap="round"/>''',
    "禮物")

A["snowman"] = avatar(
    '<circle cx="100" cy="138" r="46"/><circle cx="100" cy="78" r="34"/><rect x="72" y="18" width="56" height="34"/>',
    f'''<circle cx="100" cy="138" r="46" fill="{CREAM}" stroke="{INK}" stroke-width="{SW}"/>
<circle cx="100" cy="78" r="34" fill="{CREAM}" stroke="{INK}" stroke-width="{SW}"/>
<path d="M70 100 Q100 116 130 100 L132 112 Q100 128 68 112 Z" fill="{RED}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>
<path d="M116 110 L128 142 L114 144 L108 114 Z" fill="{RED}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>
<rect x="64" y="46" width="72" height="10" rx="4" fill="#2B2B2B" stroke="{INK}" stroke-width="4"/>
<rect x="76" y="18" width="48" height="32" rx="4" fill="#2B2B2B" stroke="{INK}" stroke-width="4"/>
<rect x="76" y="38" width="48" height="7" fill="{RED}"/>
{face(100, 74, gap=12, smile=False, cheek_dx=22, cheek_dy=14)}
<path d="M100 82 L124 88 L100 92 Z" fill="#F08A24" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>
<circle cx="100" cy="132" r="5" fill="{INK}"/><circle cx="100" cy="152" r="5" fill="{INK}"/>''',
    "雪人")

ANT = "M66 80 Q54 50 44 28 M52 54 Q38 50 26 42 M134 80 Q146 50 156 28 M148 54 Q162 50 174 42"
A["reindeer"] = avatar(
    f'<ellipse cx="100" cy="118" rx="52" ry="50"/><path d="{ANT}" fill="none"/>',
    f'''<path d="{ANT}" fill="none" stroke="{INK}" stroke-width="12" stroke-linecap="round"/>
<path d="{ANT}" fill="none" stroke="#C98A4B" stroke-width="5" stroke-linecap="round"/>
<ellipse cx="52" cy="98" rx="16" ry="9" transform="rotate(-25 52 98)" fill="#A0673A" stroke="{INK}" stroke-width="4"/>
<ellipse cx="148" cy="98" rx="16" ry="9" transform="rotate(25 148 98)" fill="#A0673A" stroke="{INK}" stroke-width="4"/>
<ellipse cx="100" cy="118" rx="50" ry="48" fill="#A0673A" stroke="{INK}" stroke-width="{SW}"/>
<ellipse cx="100" cy="140" rx="30" ry="22" fill="#E8C49A" stroke="{INK}" stroke-width="4"/>
{face(100, 104, gap=18, smile=False, cheek_dx=30, cheek_dy=18)}
<circle cx="100" cy="128" r="11" fill="{RED}" stroke="{INK}" stroke-width="4"/><circle cx="96" cy="124" r="3" fill="#fff" opacity="0.8"/>
<path d="M92 148 Q100 155 108 148" fill="none" stroke="{INK}" stroke-width="4" stroke-linecap="round"/>''',
    "麋鹿")

SOCK = "M72 48 L134 48 L134 112 C134 150 108 172 76 172 C48 172 32 152 40 134 C46 120 62 116 72 112 Z"
A["stocking"] = avatar(
    f'<path d="{SOCK}"/><rect x="62" y="22" width="82" height="34" rx="12"/>',
    f'''<path d="{SOCK}" fill="{RED}" stroke="{INK}" stroke-width="{SW}" stroke-linejoin="round"/>
<path d="M40 134 C46 120 62 116 72 112 L80 150 C70 160 52 160 40 134 Z" fill="{GREEN}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>
<path d="M134 112 C134 132 126 146 116 156 L104 130 Z" fill="{GREEN}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>
<rect x="62" y="24" width="82" height="32" rx="12" fill="#fff" stroke="{INK}" stroke-width="{SW}"/>
<circle cx="80" cy="36" r="3" fill="#E6DCC8"/><circle cx="104" cy="44" r="3" fill="#E6DCC8"/><circle cx="126" cy="34" r="3" fill="#E6DCC8"/>
{face(103, 82, gap=13, cheek_dx=22)}''',
    "聖誕襪")

CANE = "M74 172 L74 84 A32 32 0 0 1 138 84 L138 102"
A["candy"] = avatar(
    f'<path d="{CANE}" fill="none" stroke-width="56"/>',
    f'''<path d="{CANE}" fill="none" stroke="{INK}" stroke-width="40" stroke-linecap="round"/>
<path d="{CANE}" fill="none" stroke="#fff" stroke-width="30" stroke-linecap="round"/>
<path d="{CANE}" fill="none" stroke="{RED}" stroke-width="30" stroke-dasharray="14 14"/>
<circle cx="74" cy="132" r="26" fill="#fff" stroke="{INK}" stroke-width="4"/>
{face(74, 128, gap=9, cheek_dx=16, cheek_dy=10)}''',
    "拐杖糖")


def flake_arms():
    import math
    s = ""
    for i in range(6):
        a = math.radians(i * 60 - 90)
        x2, y2 = 100 + 76 * math.cos(a), 104 + 76 * math.sin(a)
        s += f"M100 104 L{x2:.1f} {y2:.1f} "
        for d, ln in ((46, 16), (62, 11)):
            bx, by = 100 + d * math.cos(a), 104 + d * math.sin(a)
            for off in (-0.7, 0.7):
                s += f"M{bx:.1f} {by:.1f} L{bx + ln * math.cos(a + off):.1f} {by + ln * math.sin(a + off):.1f} "
    return s


FL = flake_arms()
A["snowflake"] = avatar(
    f'<path d="{FL}" fill="none" stroke-width="34"/><circle cx="100" cy="104" r="40"/>',
    f'''<path d="{FL}" fill="none" stroke="{INK}" stroke-width="14" stroke-linecap="round"/>
<path d="{FL}" fill="none" stroke="#BFE6FF" stroke-width="7" stroke-linecap="round"/>
<circle cx="100" cy="104" r="34" fill="#EAF6FF" stroke="{INK}" stroke-width="{SW}"/>
{face(100, 100, gap=11, cheek_dx=20, cheek_dy=12)}''',
    "雪花")

MIT = "M62 150 L62 72 C62 42 96 34 114 44 C128 52 132 64 132 78 L132 84 C142 72 162 76 162 94 C162 110 148 122 134 132 L134 150 Z"
A["mitten"] = avatar(
    f'<path d="{MIT}"/><rect x="54" y="140" width="88" height="34" rx="10"/>',
    f'''<path d="{MIT}" fill="{RED}" stroke="{INK}" stroke-width="{SW}" stroke-linejoin="round"/>
<path d="M76 62 l6 6 l-6 6 l-6 -6 Z M112 66 l5 5 l-5 5 l-5 -5 Z" fill="#fff" opacity="0.85"/>
<rect x="54" y="140" width="88" height="32" rx="10" fill="#fff" stroke="{INK}" stroke-width="{SW}"/>
<path d="M62 156 h72" stroke="{GREEN}" stroke-width="5" stroke-dasharray="8 6"/>
{face(97, 100, gap=13, cheek_dx=22)}''',
    "手套")

A["cocoa"] = avatar(
    '<rect x="40" y="66" width="104" height="104" rx="18"/><circle cx="152" cy="112" r="28"/><path d="M70 50 Q60 34 72 22 M100 50 Q90 34 102 22" fill="none"/>',
    f'''<path d="M72 54 Q62 40 74 26 M102 54 Q92 40 104 26" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" opacity="0.85"/>
<path d="M140 92 C170 88 172 136 140 134" fill="none" stroke="{INK}" stroke-width="16" stroke-linecap="round"/>
<path d="M140 92 C170 88 172 136 140 134" fill="none" stroke="{RED}" stroke-width="8" stroke-linecap="round"/>
<rect x="40" y="66" width="104" height="104" rx="18" fill="{RED}" stroke="{INK}" stroke-width="{SW}"/>
<ellipse cx="92" cy="70" rx="48" ry="10" fill="#7A4A2A" stroke="{INK}" stroke-width="4"/>
<rect x="62" y="56" width="20" height="18" rx="5" fill="#fff" stroke="{INK}" stroke-width="3" transform="rotate(-12 72 65)"/>
<rect x="96" y="54" width="20" height="18" rx="5" fill="#FFE3EC" stroke="{INK}" stroke-width="3" transform="rotate(10 106 63)"/>
<path d="M40 150 h104" stroke="#fff" stroke-width="5" stroke-dasharray="10 8" opacity="0.7"/>
{face(92, 112, gap=14, cheek_dx=26)}''',
    "熱可可")

COOKIE = ("M100 22 C122 22 134 38 132 56 C130 64 126 70 120 74 L152 82 C166 86 166 106 150 108 L124 104 "
          "L130 150 L146 168 C154 180 138 190 128 180 L100 152 L72 180 C62 190 46 180 54 168 L70 150 "
          "L76 104 L50 108 C34 106 34 86 48 82 L80 74 C74 70 70 64 68 56 C66 38 78 22 100 22 Z")
A["cookie"] = avatar(
    f'<path d="{COOKIE}"/>',
    f'''<path d="{COOKIE}" fill="#C98A4B" stroke="{INK}" stroke-width="{SW}" stroke-linejoin="round"/>
<path d="M44 92 l6 -6 l6 6 l6 -6 l6 6 M132 92 l6 -6 l6 6 l6 -6 l6 6 M60 170 l6 -6 l6 6 M128 170 l6 -6 l6 6" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
<circle cx="100" cy="100" r="6" fill="{RED}" stroke="{INK}" stroke-width="3"/><circle cx="100" cy="122" r="6" fill="{GREEN}" stroke="{INK}" stroke-width="3"/>
{face(100, 48, gap=11, cheek_dx=20, cheek_dy=12)}''',
    "薑餅人")

# ---------- 道具卡面 300x420 ----------


def card(bg, accent, art, name, help_text, text_color=CREAM):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 420" role="img" aria-label="{name}">
<title>{name}</title>
<defs><filter id="s" x="-10%" y="-10%" width="120%" height="120%"><feDropShadow dx="0" dy="10" stdDeviation="9" flood-color="#000" flood-opacity="0.45"/></filter></defs>
<rect x="6" y="6" width="288" height="408" rx="24" fill="{CREAM}" filter="url(#s)"/>
<rect x="20" y="20" width="260" height="380" rx="16" fill="{bg}"/>
<rect x="32" y="32" width="236" height="356" rx="12" fill="none" stroke="{accent}" stroke-width="3" stroke-dasharray="10 8" opacity="0.75"/>
<circle cx="60" cy="70" r="5" fill="{GOLD}"/><circle cx="244" cy="96" r="4" fill="{CREAM}"/><circle cx="226" cy="58" r="6" fill="{GOLD}"/><circle cx="74" cy="250" r="4" fill="{CREAM}"/>
<g transform="translate(150 178)">{art}</g>
<text x="150" y="324" text-anchor="middle" font-family="Huninn, 'jf open 粉圓', 'Noto Sans TC', sans-serif" font-size="46" fill="{text_color}">{name}</text>
<text x="150" y="362" text-anchor="middle" font-family="'Noto Sans TC', sans-serif" font-size="17" fill="{text_color}" opacity="0.9">{help_text}</text>
</svg>
'''


def box(x, y, s, body=GOLD, lid="#FFD77A", ribbon=GREEN):
    return f'''<g transform="translate({x} {y}) scale({s})">
<rect x="-60" y="-34" width="120" height="96" rx="10" fill="{body}" stroke="{INK}" stroke-width="6"/>
<rect x="-68" y="-52" width="136" height="30" rx="8" fill="{lid}" stroke="{INK}" stroke-width="6"/>
<rect x="-11" y="-52" width="22" height="114" fill="{ribbon}" stroke="{INK}" stroke-width="5"/>
<path d="M0 -52 C -30 -96 -64 -70 -36 -54 Z M0 -52 C 30 -96 64 -70 36 -54 Z" fill="{ribbon}" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>
</g>'''


HAND = f'''<rect x="-26" y="-6" width="52" height="64" rx="24" fill="{CREAM}" stroke="{INK}" stroke-width="6"/>
<rect x="-24" y="-40" width="13" height="42" rx="6.5" fill="{CREAM}" stroke="{INK}" stroke-width="5"/>
<rect x="-10" y="-48" width="13" height="50" rx="6.5" fill="{CREAM}" stroke="{INK}" stroke-width="5"/>
<rect x="4" y="-44" width="13" height="46" rx="6.5" fill="{CREAM}" stroke="{INK}" stroke-width="5"/>
<rect x="18" y="-34" width="12" height="38" rx="6" fill="{CREAM}" stroke="{INK}" stroke-width="5"/>'''

C = {}
C["steal"] = card(RED, CREAM, box(0, 0, 1) + f'''<g transform="translate(58 -70) rotate(28)">{HAND}
<rect x="-26" y="52" width="52" height="16" rx="4" fill="{RED}" stroke="{INK}" stroke-width="5"/></g>
<path d="M-92 -10 l-18 -6 M-94 14 l-20 2 M-86 36 l-16 10" stroke="{CREAM}" stroke-width="5" stroke-linecap="round"/>''',
                  "搶奪卡", "用你手上的禮物換走它")

C["shield"] = card(GOLD, INK, box(0, 16, 0.62) + f'''
<path d="M0 -96 C 40 -78 72 -80 86 -76 C 86 6 54 52 0 82 C -54 52 -86 6 -86 -76 C -72 -80 -40 -78 0 -96 Z" fill="#BFE6FF" fill-opacity="0.45" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>
<path d="M-56 -60 C -40 -66 -24 -70 -10 -76" fill="none" stroke="#fff" stroke-width="7" stroke-linecap="round" opacity="0.9"/>
<path d="M96 -40 l10 -4 M100 -6 l12 0 M-96 -40 l-10 -4 M-100 -6 l-12 0" stroke="{CREAM}" stroke-width="5" stroke-linecap="round"/>''',
                   "保護卡", "鎖住你手上的禮物", text_color=INK)

C["swap"] = card(PINK, CREAM, box(-52, 24, 0.55, body=RED, lid="#FF5C6E", ribbon=GOLD) + box(52, -28, 0.55) + f'''
<path d="M-60 -40 C -60 -86 20 -96 40 -74" fill="none" stroke="{INK}" stroke-width="12" stroke-linecap="round"/>
<path d="M-60 -40 C -60 -86 20 -96 40 -74" fill="none" stroke="{CREAM}" stroke-width="5" stroke-linecap="round"/>
<path d="M28 -88 L46 -70 L22 -66 Z" fill="{CREAM}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>
<path d="M60 40 C 60 86 -20 96 -40 74" fill="none" stroke="{INK}" stroke-width="12" stroke-linecap="round"/>
<path d="M60 40 C 60 86 -20 96 -40 74" fill="none" stroke="{CREAM}" stroke-width="5" stroke-linecap="round"/>
<path d="M-28 88 L-46 70 L-22 66 Z" fill="{CREAM}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>''',
                 "交換卡", "讓兩個人互換禮物", text_color=INK)

C["push"] = card("#2B2B2B", GOLD, box(30, 10, 0.8, body="#4A4A4A", lid="#6A6A6A", ribbon="#8E1426") + f'''
<g transform="translate(-70 6) rotate(90)">{HAND}<rect x="-26" y="52" width="52" height="16" rx="4" fill="{GREEN}" stroke="{INK}" stroke-width="5"/></g>
<path d="M88 -30 l18 -8 M92 0 l20 0 M88 30 l18 8" stroke="{GOLD}" stroke-width="5" stroke-linecap="round"/>
<text x="30" y="20" text-anchor="middle" font-family="Caveat, cursive" font-size="40" fill="{CREAM}">?!</text>''',
                 "塞給你卡", "把地獄禮物塞給別人")

(OUT / "avatars").mkdir(parents=True, exist_ok=True)
(OUT / "cards").mkdir(parents=True, exist_ok=True)
for k, svg in A.items():
    (OUT / "avatars" / f"{k}.svg").write_text(svg, encoding="utf-8")
for k, svg in C.items():
    (OUT / "cards" / f"{k}.svg").write_text(svg, encoding="utf-8")
print(len(A), "avatars,", len(C), "cards")
