"""One-off migration: turn hard-coded CSS/SVG colours into light/dark theme tokens.

Every 3/6-digit hex colour in src/styles.css becomes var(--c-<hex>). The light
value is the original colour; the dark value is derived in OKLCH:
  * light surfaces/borders become navy-tinted dark surfaces (order preserved),
  * dark/mid neutral text becomes light text,
  * saturated accent colours keep their hue and get slightly brighter.
Rules for the always-dark sidebar and chart tooltip keep their literal colours.
SVG presentation attributes in src/*.tsx (fill="#..."/stroke="#...") are themed
with attribute selectors, so chart code does not need to change.

Usage (from frontend/): python scripts/tokenize-theme.py
Re-running is safe: already tokenised values are left alone.
"""
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = ROOT / "src" / "styles.css"
START, END = "/* @theme-tokens:start */", "/* @theme-tokens:end */"
KEEP_LITERAL = (".sidebar", ".brand", ".nav-active", ".nav-planned", ".signal-dot", ".chart-tip")
HEX = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b(?![0-9a-fA-F])")


def expand(h):
    h = h.lower()
    return "".join(c * 2 for c in h) if len(h) == 3 else h


# --- sRGB <-> OKLCH -----------------------------------------------------------
def _lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gam(c):
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def to_oklch(h):
    r, g, b = (_lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4))
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l, m, s = (math.copysign(abs(v) ** (1 / 3), v) for v in (l, m, s))
    L = 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s
    A = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s
    B = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
    return L, math.hypot(A, B), math.degrees(math.atan2(B, A)) % 360


def from_oklch(L, C, H):
    A, B = C * math.cos(math.radians(H)), C * math.sin(math.radians(H))
    l = (L + 0.3963377774 * A + 0.2158037573 * B) ** 3
    m = (L - 0.1055613458 * A - 0.0638541728 * B) ** 3
    s = (L - 0.0894841775 * A - 1.2914855480 * B) ** 3
    r = 4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    b = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return "#" + "".join(f"{round(_gam(v) * 255):02x}" for v in (r, g, b))


def dark(h):
    L, C, H = to_oklch(h)
    if C > 0.07 and 0.38 < L < 0.82:          # accent: keep hue, lift a little
        return from_oklch(min(0.86, L + 0.08), C, H)
    if C < 0.02:                               # neutrals get a navy tint
        H = 250
    if L >= 0.8:                               # light surface/border -> dark surface
        return from_oklch(0.235 + (1 - L) * 0.9, min(C * 0.8, 0.045) if C >= 0.02 else 0.022, H)
    return from_oklch(min(0.95, 0.99 - L * 0.5), min(C, 0.06) if C >= 0.02 else 0.012, H)  # text


def tokenize(css, used):
    out, i, depth_sel = [], 0, []
    buf = ""
    for ch in css:
        if ch == "{":
            depth_sel.append(buf.strip())
            out.append(buf + ch)
            buf = ""
        elif ch == "}":
            selector = depth_sel.pop() if depth_sel else ""
            out.append(themed(buf, selector, used) + ch)
            buf = ""
        else:
            buf += ch
    out.append(buf)
    return "".join(out)


def themed(block, selector, used):
    if not block.strip() or selector.startswith("@") or any(k in selector for k in KEEP_LITERAL):
        return block
    def repl(m):
        h = expand(m.group(1))
        used.add(h)
        return f"var(--c-{h})"
    block = HEX.sub(repl, block)
    # White backgrounds/borders written as keywords are surfaces too.
    def white(m):
        used.add("ffffff")
        return m.group(1) + "var(--c-ffffff)"
    return re.sub(r"((?:background|border[a-z-]*)\s*:[^;{}]*?)\bwhite\b", white, block)


def main():
    css = CSS.read_text(encoding="utf-8")
    if START in css:
        css = css[:css.index(START)] + css[css.index(END) + len(END):].lstrip("\n")
    used = set()
    css = tokenize(css, used)
    svg = set()
    for f in (ROOT / "src").glob("*.tsx"):
        text = f.read_text(encoding="utf-8")
        svg |= {(a, expand(h)) for a, h in re.findall(r'\b(fill|stroke)=["\']#([0-9a-fA-F]{3,6})["\']', text)}
        svg |= {("any", expand(h)) for h in re.findall(r"'#([0-9a-fA-F]{6})'", text)}
    for _, h in svg:
        used.add(h)
    light = "".join(f"--c-{h}:#{h};" for h in sorted(used))
    dk = "".join(f"--c-{h}:{dark(h)};" for h in sorted(used))
    attrs = []
    for kind, h in sorted(svg):
        for a in (("fill", "stroke") if kind == "any" else (kind,)):
            attrs.append(f'svg [{a}="#{h}"]{{{a}:var(--c-{h})}}')
    block = (f"{START}\n/* Generated by scripts/tokenize-theme.py. Edit colours in the source rules, then re-run. */\n"
             f":root{{{light}}}\n[data-theme=dark]{{{dk}}}\n{''.join(attrs)}\n{END}\n")
    CSS.write_text(block + css, encoding="utf-8")
    print(f"{len(used)} colour tokens, {len(attrs)} SVG attribute rules")


if __name__ == "__main__":
    main()
