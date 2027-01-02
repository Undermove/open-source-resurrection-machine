"""Подложка портретов в цвет семьи (без генерации и без вырезания фона нейросетью).

Берёт исходный портрет с однотонным светлым фоном, находит фон по цвету (похож на медиану краёв,
связан с верхом и боками, лежит вне овала головы) и перекрашивает его в приглушённый цвет семьи;
у каждого героя свой оттенок. Цвета семей совпадают с FAMILIES в war-and-peace.html.

Исходники без подложки лежат в истории git (коммит 527e485, wp-portraits/<id>.webp).
  git show 527e485:wp-portraits/natasha.webp > /tmp/src/natasha.webp
  python3 scripts/wp-recolor.py /tmp/src            # пишет wp-portraits/<id>.webp
  python3 scripts/wp-portraits.py optimize          # пересобирает .avif и -s.*
Вторые портреты (<id>_end.webp) перекрашиваются так же: положите исходник как <id>_end.webp в ту же папку.
Нужны pillow, numpy, scipy.
"""
import numpy as np, json, sys, os, math
from PIL import Image
from scipy import ndimage as ndi
FAM = {
 "bolk": ("Болконские", 245, 0.07, ["old_bolk","andrei","liza","marya","nikolenka","bourienne"]),
 "rost": ("Ростовы", 135, 0.07, ["ilya","natalia_r","vera","nikolai","natasha","petya","sonya","dyadyushka","berg"]),
 "bez":  ("Безуховы", 72, 0.1, ["pierre","old_bezukhov","katish","bazdeev"]),
 "kur":  ("Курагины", 310, 0.07, ["vasily","helen","anatole","ippolit"]),
 "drub": ("Друбецкие", 190, 0.065, ["anna_m","boris"]),
 "svet": ("Свет", 355, 0.07, ["sherer","julie","ahrosimova"]),
 "hist": ("Исторические лица", 35, 0.08, ["napoleon","kutuzov","speransky","rastopchin"]),
 "army": ("Армия и народ", 250, 0.018, ["denisov","dolokhov","tushin","tikhon","rambal","karataev"]),
}
def oklch_to_srgb(L, C, h):
    a, b = C*math.cos(math.radians(h)), C*math.sin(math.radians(h))
    l_ = L + 0.3963377774*a + 0.2158037573*b; m_ = L - 0.1055613458*a - 0.0638541728*b; s_ = L - 0.0894841775*a - 1.2914855480*b
    l, m, s = l_**3, m_**3, s_**3
    rgb = [4.0767416621*l - 3.3077115913*m + 0.2309699292*s, -1.2684380046*l + 2.6097574011*m - 0.3413193965*s, -0.0041960863*l - 0.7034186147*m + 1.7076147010*s]
    f = lambda x: 12.92*x if x <= 0.0031308 else 1.055*x**(1/2.4) - 0.055
    return [max(0, min(1, f(max(0, c)))) for c in rgb]
colors = {}
for fk, (label, hue, C, ids) in FAM.items():
    n = len(ids)
    for i, cid in enumerate(ids):
        t = i/(n-1) if n > 1 else 0.5
        L = 0.87 - 0.13*t
        h = hue + (t-0.5)*22
        colors[cid] = {"fam": fk, "rgb": oklch_to_srgb(L, C, h)}
def recolor(src, dst, target):
    im = np.asarray(Image.open(src).convert("RGB")).astype(np.float32)/255
    H, W, _ = im.shape
    lum = im @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    border = np.concatenate([im[:10].reshape(-1,3), im[:int(H*.55), :10].reshape(-1,3), im[:int(H*.55), -10:].reshape(-1,3)])
    bg = np.median(border, 0); lb = float(bg @ np.array([0.2126, 0.7152, 0.0722]))
    chroma = im/np.maximum(im.sum(2, keepdims=True), 1e-4); bch = bg/bg.sum()
    cd = np.linalg.norm(chroma - bch, axis=2)
    sim = (cd < 0.04) & (lum > lb*0.6) & (lum < lb*1.35)
    sim = ndi.binary_opening(sim, iterations=1)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    # зона фона: вне эллипса вокруг головы и плеч, без нижней трети (там одежда)
    e = np.sqrt(((xx/W - 0.5)/0.27)**2 + ((yy/H - 0.40)/0.37)**2)
    w = np.clip((e - 1.0)/0.25, 0, 1) * np.clip((0.80 - yy/H)/0.2, 0, 1)
    w = np.maximum(w, np.clip((0.10 - yy/H)/0.1, 0, 1) * np.clip((np.abs(xx/W-0.5) - 0.12)/0.1, 0, 1))
    lab, _ = ndi.label(sim)
    seeds = np.zeros_like(sim); seeds[:3] = 1; seeds[:int(H*.55), :3] = 1; seeds[:int(H*.55), -3:] = 1
    keep = np.unique(lab[seeds.astype(bool) & sim]); keep = keep[keep > 0]
    conn = ndi.binary_closing(np.isin(lab, keep), iterations=2)
    a = ndi.gaussian_filter((conn * sim).astype(np.float32), 1.2) * ndi.gaussian_filter(w, 6)
    a = np.clip(a * 1.1, 0, 1)[..., None]
    ratio = (lum/lb)[..., None]
    new = np.clip(np.array(target, np.float32)*ratio, 0, 1)
    out = im*(1-a) + new*a
    Image.fromarray((out*255+0.5).astype(np.uint8)).save(dst, quality=84, method=6)
    return float(a.mean())
if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else sys.exit(__doc__)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "wp-portraits")
    for f in sorted(os.listdir(src)):
        if not f.endswith(".webp"): continue
        cid = f[:-5].removesuffix("_end")
        if cid not in colors: continue
        cov = recolor(os.path.join(src, f), os.path.join(out, f), colors[cid]["rgb"])
        print(f, colors[cid]["fam"], f"фон {cov:.0%}")
