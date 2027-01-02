#!/usr/bin/env python3
"""Портреты для war-and-peace.html.

  python3 scripts/wp-portraits.py optimize            # пересобрать лёгкие версии всех портретов
  python3 scripts/wp-portraits.py end [id ...]        # сгенерировать портреты «в конце книги» (эпилог, 1820)

Из исходника wp-portraits/<id>.webp (384px) делает <id>.avif, <id>-s.avif и <id>-s.webp (160px).
Портрет «в конце» рисует OpenAI Images (edits) по исходному портрету как референсу,
чтобы герой остался узнаваемым. Ключ читается из ~/.config/openai/key и никуда не пишется.
После генерации добавьте id в END_PORTRAITS в war-and-peace.html.
Нужны: pip install pillow requests (Pillow >= 11.3 умеет AVIF).
"""
import base64, concurrent.futures as cf, io, os, sys
from PIL import Image

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(REPO, "wp-portraits")
MODEL = os.environ.get("WP_IMAGE_MODEL", "gpt-image-2.6-sunburst")

P = {
 "natasha": "the SAME girl grown up: now a woman about 28, mother of four children, noticeably fuller and broader figure, same big black eyes and rather large mouth, dark hair now simply combed back smoothly into a plain knot without curls, calm soft serene motherly expression, the former fiery liveliness replaced by quiet contentment, plain loose simple morning dress with a shawl",
 "pierre": "the SAME man fifteen years later: now about 35, still large and stout, same round spectacles and round kind face, a little grey at the temples, calm settled confident happy expression of a family man, dark frock coat with a cravat",
 "nikolai": "the SAME man fifteen years later: now about 35, a country landowner, slightly heavier, same curly dark hair now shorter, thick moustache, weathered ruddy face, firm practical expression, simple country riding coat with a high collar",
 "marya": "the SAME woman years later: now Countess Rostova about 35, wife and mother, same heavy features and the same large luminous radiant deep eyes, fuller face, dark hair in a simple married woman's style with a small lace cap, warm happy tender expression, simple elegant dark dress",
 "sonya": "the SAME girl years later: now a woman about 30, still slender but faded, same long dark braid wound around her head, quiet resigned patient gentle expression, a little sad, modest plain grey dress, knitting needles in her hands",
 "denisov": "the SAME hussar years later: now a retired general about 45, same short build, black curly hair and big moustache now streaked with grey, ruddy face with a few wrinkles, grumpy fiery eyes, general's uniform coat with epaulettes",
 "natalia_r": "the SAME countess years later: now an old widow about 60, white hair under a lace widow's cap, thin frail face, faded vacant gentle eyes, black mourning dress with a shawl",
 "petya": "the SAME boy in autumn 1812, the last time we see him: about 15, round rosy face, eager shining eyes, tousled dark hair, "
          "a too-big officer's uniform and a burka of a young hussar ensign in Denisov's partisan detachment, excited and proud",
 "nikolenka": "the SAME boy years later: now a thin sickly but clever boy about 15, curly light-brown hair, large luminous thoughtful eyes like his father's, pale face, dreamy expression, dark jacket with a white collar",
}

# когда герой на втором портрете: почти все — эпилог, Петя — осень 1812 (в последний раз перед гибелью)
WHEN = {"petya": "Russia, autumn 1812, partisan war, War and Peace"}
STYLE = ("Anime-style character portrait, head and shoulders, facing slightly to the side, "
 "clean expressive anime line art with soft cel shading, muted warm palette. Same art style, same character as the reference image, "
 "keep the face recognizable. Setting: {when}, historically accurate costume. Character: {desc}. "
 "Plain neutral warm off-white paper background with a very subtle soft vignette, no scenery. "
 "No text, no letters, no signature, no watermark, no frame.")


def optimize(base, im=None):
    im = (im or Image.open(os.path.join(DIR, base + ".webp"))).convert("RGB")
    if im.size != (384, 384):
        im = im.resize((384, 384), Image.LANCZOS)
        im.save(os.path.join(DIR, base + ".webp"), quality=80, method=6)
    im.save(os.path.join(DIR, base + ".avif"), quality=42, speed=4)
    s = im.resize((160, 160), Image.LANCZOS)
    s.save(os.path.join(DIR, base + "-s.avif"), quality=55, speed=4)
    s.save(os.path.join(DIR, base + "-s.webp"), quality=78, method=6)

def gen_end(i):
    import requests
    if os.path.exists(os.path.join(DIR, i + "_end.webp")): return i, "уже есть"
    key = open(os.path.expanduser("~/.config/openai/key")).read().strip()
    buf = io.BytesIO()
    Image.open(os.path.join(DIR, i + ".webp")).convert("RGB").resize((1024, 1024), Image.LANCZOS).save(buf, "PNG")
    r = requests.post("https://api.openai.com/v1/images/edits", headers={"Authorization": "Bearer " + key},
        data={"model": MODEL, "prompt": STYLE.format(desc=P[i], when=WHEN.get(i, "Russia 1820, epilogue of War and Peace")), "size": "1024x1024", "quality": "medium", "n": "1"},
        files={"image[]": (i + ".png", buf.getvalue(), "image/png")}, timeout=400)
    if r.status_code != 200: return i, "HTTP %s %s" % (r.status_code, r.text[:200])
    optimize(i + "_end", Image.open(io.BytesIO(base64.b64decode(r.json()["data"][0]["b64_json"]))))
    return i, "ok"

if __name__ == "__main__":
    cmd, ids = (sys.argv[1:2] or ["optimize"])[0], sys.argv[2:]
    if cmd == "optimize":
        for f in sorted(os.listdir(DIR)):
            if f.endswith(".webp") and not f.endswith("-s.webp"): optimize(f[:-5]); print(f[:-5])
    elif cmd == "end":
        with cf.ThreadPoolExecutor(8) as ex:
            for i, s in ex.map(gen_end, ids or list(P)): print(i, s, flush=True)
