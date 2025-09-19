import numpy as np
from PIL import Image
from wordcloud import WordCloud, STOPWORDS as WC_STOPWORDS
import os, random, math, json
from texts import PALETTES
from utils import pick_font_path
import asyncio
import colorsys

class GroupedColorFunc(object):
    def __init__(self, color_to_words, default_color):
        self.word_to_color = {}
        for (color, words) in color_to_words.items():
            for w in words:
                self.word_to_color[w] = color
        self.default_color = default_color
    def __call__(self, word, **kwargs):
        return self.word_to_color.get(word, self.default_color)

def load_mask(shape_name:str):
    path = os.path.join("assets","shapes","png", f"{shape_name}.png")
    if not os.path.exists(path):
        raise FileNotFoundError(f"Не найдена маска {path}. Поместите {shape_name}.png в assets/shapes/png")
    im = Image.open(path).convert("L")
    arr = np.array(im)
    if arr.mean() < 128:
        arr = 255 - arr
    return arr

def weight_words(by_author:dict[str,list[str]], top_boost:int=5):
    freq = {}
    author_words_map = {}
    for i,(author, words) in enumerate(by_author.items()):
        local = {}
        for w in words:
            local[w] = local.get(w,0)+1
        top = sorted(local.items(), key=lambda kv: kv[1], reverse=True)[:top_boost]
        for w,c in local.items():
            base = c
            if any(w==tw for tw,_ in top):
                base *= 3
            freq[w] = freq.get(w,0) + base
            if w not in author_words_map or local[w] > author_words_map[w][1]:
                author_words_map[w] = (author, local[w])
    return freq, {w:a for w,(a,_) in author_words_map.items()}

def generate_color_variations(base_hex, count=5, variation_type="mono"):
    base_hex = base_hex.lstrip('#')
    r = int(base_hex[0:2], 16)
    g = int(base_hex[2:4], 16)
    b = int(base_hex[4:6], 16)
    h, s, v = colorsys.rgb_to_hsv(r/255, g/255, b/255)
    variations = []
    for i in range(count):
        if variation_type == "mono":
            # Генерация однотонных оттенков
            new_h = h  # тот же оттенок
            new_s = max(0, min(1, s + 0.08 * (i - count//2)))
            new_v = max(0, min(1, v + 0.06 * (i - count//2)))
        else:
            # Генерация контрастных цветов
            new_h = (h + 0.06 * (i - count//2)) % 1.0
            new_s = max(0, min(1, s + 0.08 * (i - count//2)))
            new_v = max(0, min(1, v + 0.06 * (i - count//2)))
        new_r, new_g, new_b = colorsys.hsv_to_rgb(new_h, new_s, new_v)
        variations.append((int(new_r*255), int(new_g*255), int(new_b*255)))
    return variations

def generate_cloud(by_author:dict, shape_name:str, palette_name:str, width:int=4000, height:int=4000,
                   rotate:bool=True, background=None, font_path:str|None=None, font_id:str|None=None,
                   colors_list:list|None=None):  # Добавляем параметр colors_list
    # Validate inputs
    if not isinstance(palette_name, str) or not palette_name:
        palette_name = "розовый"
    if isinstance(palette_name, str):
        palette_key = palette_name.lower()
    else:
        palette_key = str(palette_name)

    mask = load_mask(shape_name)

    # Используем переданный список цветов если он есть
    if colors_list is not None:
        colors = colors_list
    else:
        # custom palette support: we expect palette_name like "custom_<id>"
        colors = None
        try:
            if palette_key.startswith("custom_"):
                palette_id = int(palette_key.split("_",1)[1])
                # Используем синхронную функцию для получения палитры
                palette_data = get_custom_palette_sync(palette_id)
                if palette_data:
                    colors_data = palette_data['colors']  # Теперь это уже список, а не JSON строка
                    colors = [f"#{r:02x}{g:02x}{b:02x}" for name, r, g, b in colors_data]
                else:
                    colors = None
            else:
                # try direct lookup with lower-case key, fallback to given key
                colors = PALETTES.get(palette_key) or PALETTES.get(palette_name) or None
        except Exception as e:
            print(f"Error loading palette: {e}")
            colors = None

    if not colors:
        # fallback to first palette available
        if isinstance(PALETTES, dict) and len(PALETTES)>0:
            colors = list(PALETTES.values())[0]
        else:
            raise ValueError("Неизвестная палитра и нет запасной палитры")

    # prepare mapping words->authors and frequencies
    authors = list(by_author.keys())
    color_to_words = {}
    freq, word_owner = weight_words(by_author)

    # font selection
    if not font_path and font_id:
        font_path = pick_font_path(font_id)
    if not font_path:
        font_path = pick_font_path()

    # if font_path provided but not exists, ignore
    if font_path and not os.path.exists(font_path):
        font_path = None

    # map authors to colors
    for idx,author in enumerate(authors):
        color = colors[idx % len(colors)]
        words = [w for w,owner in word_owner.items() if owner==author]
        if words:
            color_to_words[color] = words

    default_color = colors[0]
    color_func = GroupedColorFunc(color_to_words, default_color)

    wc = WordCloud(
        width=width, height=height,
        background_color=None, mode="RGBA",
        mask=mask, prefer_horizontal=0.85,
        contour_width=0, max_words=8000,
        min_font_size=6, max_font_size=350,
        relative_scaling=0.5, collocations=False,
        font_path=font_path
    )
    wc.generate_from_frequencies(freq)
    wc.recolor(color_func=color_func)
    img = wc.to_image()
    try:
        svg = wc.to_svg(embed_font=True)
    except Exception:
        svg = ""  # in worst case, return empty svg
    return img, svg, sum(freq.values())