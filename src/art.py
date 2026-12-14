"""Процедурная пиксельная графика: тайлы, Марвин, декор, фоны, свечение.

Весь арт рисуется кодом в низком разрешении (16 px на тайл) и масштабируется x2,
поэтому игра выглядит как пиксель-арт и не требует внешних картинок.
"""
import math
import os
import random

import pygame

from . import config
from .config import PAL, PIXEL, TILE

_cache = {}


def _px(surf, x, y, c):
    surf.fill(c, (x, y, 1, 1))


def _rect(surf, x, y, w, h, c):
    surf.fill(c, (x, y, w, h))


def fast(surf, alpha=True):
    """Переводит поверхность в формат экрана — блиттинг становится в разы быстрее."""
    try:
        if pygame.display.get_surface() is not None:
            return surf.convert_alpha() if alpha else surf.convert()
    except pygame.error:
        pass
    return surf


def scale(surf, k=PIXEL):
    return pygame.transform.scale(surf, (surf.get_width() * k, surf.get_height() * k))


def shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c[:3])


def mixc(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ==========================================================================
# Шрифты
# ==========================================================================
_FONT_FILES = {
    "title": "PressStart2P-Regular.ttf",
    "ui": "JetBrainsMono.ttf",
    "text": "Exo2.ttf",
}


def font(kind, size):
    key = ("font", kind, size)
    if key in _cache:
        return _cache[key]
    path = os.path.join(config.FONTS_DIR, _FONT_FILES.get(kind, ""))
    try:
        f = pygame.font.Font(path, size)
    except (OSError, FileNotFoundError, pygame.error):
        f = pygame.font.Font(None, int(size * 1.3))
    if kind == "ui":
        try:
            f.set_bold(False)
        except Exception:
            pass
    _cache[key] = f
    return f


# ==========================================================================
# Свечение
# ==========================================================================

def glow(radius, color, intensity=1.0):
    """Радиальный градиент для аддитивного смешивания (BLEND_ADD)."""
    radius = max(2, int(radius))
    key = ("glow", radius, tuple(color), round(intensity, 2))
    if key in _cache:
        return _cache[key]
    small = max(8, radius // 3)
    s = pygame.Surface((small * 2, small * 2))
    s.fill((0, 0, 0))
    for r in range(small, 0, -1):
        t = 1 - r / small
        k = (t ** 1.8) * intensity * 0.9
        c = tuple(min(255, int(ch * k)) for ch in color)
        pygame.draw.circle(s, c, (small, small), r)
    s = fast(pygame.transform.smoothscale(s, (radius * 2, radius * 2)), False)
    _cache[key] = s
    return s


def glow_rect(w, h, color, spread=10, intensity=1.0):
    key = ("glowr", w, h, tuple(color), spread, round(intensity, 2))
    if key in _cache:
        return _cache[key]
    W, H = w + spread * 2, h + spread * 2
    s = pygame.Surface((max(1, W // 2), max(1, H // 2)))
    s.fill((0, 0, 0))
    steps = max(1, spread // 2)
    for i in range(steps, 0, -1):
        t = 1 - i / (steps + 1)
        k = (t ** 2) * intensity * 0.8
        c = tuple(min(255, int(ch * k)) for ch in color)
        pygame.draw.rect(s, c, (steps - i, steps - i, w // 2 + i * 2, h // 2 + i * 2),
                         border_radius=i)
    s = fast(pygame.transform.smoothscale(s, (W, H)), False)
    _cache[key] = s
    return s


# ==========================================================================
# Тайлы
# ==========================================================================

def solid_tile(variant):
    key = ("solid", variant)
    if key in _cache:
        return _cache[key]
    rnd = random.Random(variant * 977 + 13)
    s = pygame.Surface((16, 16))
    base = PAL["wall"]
    s.fill(base)
    # панели
    _rect(s, 0, 0, 16, 1, PAL["wall_light"])
    _rect(s, 0, 0, 1, 16, PAL["wall_light"])
    _rect(s, 0, 15, 16, 1, PAL["wall_dark"])
    _rect(s, 15, 0, 1, 16, PAL["wall_dark"])
    if variant % 4 == 0:
        _rect(s, 2, 2, 12, 12, shade(base, 0.85))
        _rect(s, 2, 2, 12, 1, shade(base, 1.2))
        for x, y in ((2, 2), (13, 2), (2, 13), (13, 13)):
            _px(s, x, y, PAL["metal"])
    elif variant % 4 == 1:
        for y in range(3, 14, 3):
            _rect(s, 2, y, 12, 1, PAL["wall_dark"])
            _rect(s, 2, y + 1, 12, 1, shade(base, 1.15))
    elif variant % 4 == 2:
        _rect(s, 7, 1, 1, 14, PAL["wall_dark"])
        _rect(s, 8, 1, 1, 14, shade(base, 1.15))
        _px(s, 3, 3, PAL["metal"])
        _px(s, 12, 12, PAL["metal"])
    else:
        _rect(s, 3, 5, 10, 6, PAL["wall_dark"])
        for x in range(4, 12, 2):
            _rect(s, x, 6, 1, 4, shade(PAL["metal"], 0.7))
    # ржавчина / грязь
    for _ in range(rnd.randint(1, 4)):
        _px(s, rnd.randint(1, 14), rnd.randint(1, 14), shade(PAL["rust"], rnd.uniform(0.6, 0.9)))
    surf = scale(s)
    _cache[key] = surf
    return surf


def solid_tile_shaded(variant, depth):
    """Тайлы в глубине массива темнее — так массивы читаются как фон, а края — как пол и стены."""
    if depth <= 1:
        return solid_tile(variant)
    key = ("solid_d", variant % 7, min(depth, 3))
    if key in _cache:
        return _cache[key]
    surf = solid_tile(variant % 7).copy()
    k = {2: 175, 3: 120}[min(depth, 3)]
    surf.fill((k, k, min(255, k + 25)), special_flags=pygame.BLEND_MULT)
    _cache[key] = surf
    return surf


def top_edge():
    key = ("topedge",)
    if key in _cache:
        return _cache[key]
    s = pygame.Surface((16, 4), pygame.SRCALPHA)
    _rect(s, 0, 0, 16, 1, PAL["metal_light"])
    _rect(s, 0, 1, 16, 1, PAL["metal"])
    _rect(s, 0, 2, 16, 1, shade(PAL["metal"], 0.7))
    for x in range(1, 16, 4):
        _px(s, x, 1, PAL["wall_edge"])
    _rect(s, 0, 3, 16, 1, (0, 0, 0, 90))
    surf = scale(s)
    _cache[key] = surf
    return surf


def side_edge():
    key = ("sideedge",)
    if key in _cache:
        return _cache[key]
    s = pygame.Surface((2, 16), pygame.SRCALPHA)
    _rect(s, 0, 0, 1, 16, PAL["wall_edge"])
    _rect(s, 1, 0, 1, 16, (0, 0, 0, 60))
    surf = scale(s)
    _cache[key] = surf
    return surf


def back_tile(variant):
    key = ("back", variant)
    if key in _cache:
        return _cache[key]
    rnd = random.Random(variant * 31 + 7)
    s = pygame.Surface((16, 16))
    base = PAL["mid"]
    s.fill(base)
    _rect(s, 0, 0, 16, 1, shade(base, 1.25))
    _rect(s, 0, 0, 1, 16, shade(base, 1.15))
    _rect(s, 15, 0, 1, 16, shade(base, 0.7))
    v = variant % 6
    if v == 0:
        _rect(s, 3, 3, 10, 10, shade(base, 0.8))
    elif v == 1:
        for y in range(2, 15, 2):
            _rect(s, 2, y, 12, 1, shade(base, 0.75))
    elif v == 2:
        _rect(s, 5, 0, 2, 16, shade(base, 0.8))
        _rect(s, 9, 0, 1, 16, shade(base, 1.2))
    elif v == 3:
        _px(s, 3, 3, shade(base, 1.5))
        _px(s, 12, 12, shade(base, 1.5))
    for _ in range(rnd.randint(0, 3)):
        _px(s, rnd.randint(1, 14), rnd.randint(1, 14), shade(base, rnd.uniform(0.7, 1.3)))
    surf = scale(s)
    _cache[key] = surf
    return surf


def hazard_tile(frame):
    """Светящийся охлаждающий раствор на дне пропасти."""
    key = ("hazard", frame)
    if key in _cache:
        return _cache[key]
    s = pygame.Surface((16, 16), pygame.SRCALPHA)
    for x in range(16):
        h = 3 + int(1.5 * math.sin((x + frame) * 0.8))
        _rect(s, x, h, 1, 16 - h, (30, 120, 150))
        _px(s, x, h, (120, 250, 255))
        if (x + frame) % 5 == 0:
            _px(s, x, h + 3, (80, 200, 230))
    surf = scale(s)
    _cache[key] = surf
    return surf


# ==========================================================================
# Марвин
# ==========================================================================
M_OUT = (14, 16, 30)
M_BODY = (112, 124, 168)
M_BODY_L = (160, 172, 214)
M_BODY_D = (72, 80, 120)
M_SCREEN = (8, 16, 30)
M_EYE = (90, 240, 255)
M_CORE = (60, 200, 255)


def _draw_marvin(bob=0, leg_l=0, leg_r=0, arm_l=0, arm_r=0, eyes="open", antenna=True,
                 arm_up=False, squash=0):
    s = pygame.Surface((18, 21), pygame.SRCALPHA)
    oy = 1 + bob
    # антенна
    _rect(s, 8, oy - 1 + squash, 1, 2, M_OUT)
    _px(s, 8, oy - 1 + squash, M_EYE if antenna else (60, 80, 110))
    # голова
    hx, hy = 3, oy + 1 + squash
    _rect(s, hx, hy, 12, 8, M_OUT)
    _rect(s, hx + 1, hy + 1, 10, 6, M_BODY)
    _rect(s, hx + 1, hy + 1, 10, 1, M_BODY_L)
    _rect(s, hx + 1, hy + 6, 10, 1, M_BODY_D)
    # экран
    _rect(s, hx + 3, hy + 2, 8, 4, M_SCREEN)
    if eyes == "open":
        _rect(s, hx + 5, hy + 3, 1, 2, M_EYE)
        _rect(s, hx + 8, hy + 3, 1, 2, M_EYE)
    elif eyes == "blink":
        _rect(s, hx + 5, hy + 4, 1, 1, M_EYE)
        _rect(s, hx + 8, hy + 4, 1, 1, M_EYE)
    elif eyes == "happy":
        _px(s, hx + 4, hy + 4, M_EYE); _px(s, hx + 5, hy + 3, M_EYE); _px(s, hx + 6, hy + 4, M_EYE)
        _px(s, hx + 7, hy + 4, M_EYE); _px(s, hx + 8, hy + 3, M_EYE); _px(s, hx + 9, hy + 4, M_EYE)
    elif eyes == "focus":
        _rect(s, hx + 5, hy + 3, 2, 1, M_EYE)
        _rect(s, hx + 8, hy + 3, 2, 1, M_EYE)
    elif eyes == "worried":
        _rect(s, hx + 5, hy + 4, 1, 1, M_EYE); _px(s, hx + 4, hy + 3, M_EYE)
        _rect(s, hx + 8, hy + 4, 1, 1, M_EYE); _px(s, hx + 9, hy + 3, M_EYE)
    # ухо/датчик
    _rect(s, hx - 1, hy + 3, 1, 3, M_OUT)
    _px(s, hx - 1, hy + 4, M_CORE)
    # шея
    by = hy + 8
    _rect(s, 8, by, 2, 1, M_OUT)
    # корпус
    _rect(s, 4, by + 1, 10, 6, M_OUT)
    _rect(s, 5, by + 2, 8, 4, M_BODY_D)
    _rect(s, 5, by + 2, 8, 1, M_BODY)
    _rect(s, 8, by + 3, 2, 2, M_CORE)
    _px(s, 6, by + 4, (255, 180, 80))
    # руки
    if arm_up:
        _rect(s, 2, by - 2, 2, 4, M_OUT); _px(s, 2, by - 3, M_BODY_L)
        _rect(s, 14, by - 2, 2, 4, M_OUT); _px(s, 15, by - 3, M_BODY_L)
    else:
        _rect(s, 2, by + 2 + arm_l, 2, 4, M_OUT); _px(s, 2, by + 5 + arm_l, M_BODY)
        _rect(s, 14, by + 2 + arm_r, 2, 4, M_OUT); _px(s, 15, by + 5 + arm_r, M_BODY)
    # ноги (leg_* — насколько поднята нога)
    ly = by + 7
    for lx, lift in ((6, leg_l), (10, leg_r)):
        lift = max(0, min(2, lift))
        _rect(s, lx, ly, 2, 3 - lift, M_OUT)
        _rect(s, lx - (1 if lx == 6 else 0), ly + 2 - lift, 3, 1, M_BODY_D)
    return s


def marvin_frames():
    """Словарь: состояние -> список кадров (смотрит вправо)."""
    if "marvin" in _cache:
        return _cache["marvin"]
    f = {}
    f["idle"] = [scale(_draw_marvin(bob=b, eyes=e)) for b, e in
                 ((0, "open"), (0, "open"), (1, "open"), (1, "open"), (0, "open"), (0, "blink"))]
    f["walk"] = [scale(_draw_marvin(bob=b, leg_l=ll, leg_r=lr, arm_l=al, arm_r=ar)) for b, ll, lr, al, ar in
                 ((0, 0, 1, 1, 0), (1, 0, 2, 1, -1), (0, 1, 0, 0, 1), (0, 1, 0, 0, 1),
                  (1, 2, 0, -1, 1), (0, 0, 1, 1, 0))]
    f["jump"] = [scale(_draw_marvin(bob=-1, leg_l=1, leg_r=1, arm_l=-1, arm_r=-1, eyes="focus"))]
    f["fall"] = [scale(_draw_marvin(bob=0, leg_l=0, leg_r=0, arm_up=True, eyes="worried")),
                 scale(_draw_marvin(bob=0, leg_l=0, leg_r=1, arm_up=True, eyes="worried"))]
    f["interact"] = [scale(_draw_marvin(eyes="focus", arm_r=-2)),
                     scale(_draw_marvin(eyes="focus", arm_r=-1)),
                     scale(_draw_marvin(eyes="open", arm_r=-2))]
    f["celebrate"] = [scale(_draw_marvin(bob=b, arm_up=up, eyes="happy", leg_l=ll, leg_r=ll))
                      for b, up, ll in ((0, True, 0), (-2, True, 1), (-3, True, 1), (-2, True, 1),
                                        (0, False, 0), (0, True, 0))]
    f["hurt"] = [scale(_draw_marvin(eyes="worried", antenna=False))]
    _cache["marvin"] = f
    return f


def marvin_portrait(talk_frame=0, blink=False, mood="open"):
    """Крупный портрет для диалогов (рисуется отдельно, 32x32 -> x3)."""
    key = ("portrait", talk_frame, blink, mood)
    if key in _cache:
        return _cache[key]
    s = pygame.Surface((32, 32), pygame.SRCALPHA)
    # фон-рамка с неоном
    _rect(s, 0, 0, 32, 32, (10, 12, 26))
    _rect(s, 0, 0, 32, 1, PAL["neon_blue"])
    _rect(s, 0, 31, 32, 1, PAL["neon_violet"])
    for y in range(2, 30, 3):
        _rect(s, 1, y, 30, 1, (14, 16, 34))
    # антенна
    _rect(s, 15, 2, 2, 4, M_OUT)
    _rect(s, 14, 1, 4, 2, M_EYE)
    # голова
    _rect(s, 4, 6, 24, 20, M_OUT)
    _rect(s, 5, 7, 22, 18, M_BODY)
    _rect(s, 5, 7, 22, 2, M_BODY_L)
    _rect(s, 5, 23, 22, 2, M_BODY_D)
    _rect(s, 2, 12, 3, 8, M_OUT)
    _rect(s, 2, 14, 2, 4, M_CORE)
    _rect(s, 27, 12, 3, 8, M_OUT)
    _rect(s, 28, 14, 2, 4, M_CORE)
    # экран
    _rect(s, 8, 10, 16, 11, M_SCREEN)
    _rect(s, 8, 10, 16, 1, (20, 40, 70))
    if blink:
        _rect(s, 11, 14, 3, 1, M_EYE)
        _rect(s, 18, 14, 3, 1, M_EYE)
    elif mood == "happy":
        for dx in (11, 18):
            _px(s, dx, 14, M_EYE); _px(s, dx + 1, 13, M_EYE); _px(s, dx + 2, 14, M_EYE)
    else:
        _rect(s, 11, 12, 3, 4, M_EYE)
        _rect(s, 18, 12, 3, 4, M_EYE)
        _px(s, 12, 12, (220, 255, 255))
        _px(s, 19, 12, (220, 255, 255))
    # рот-эквалайзер
    heights = [(1, 1, 1, 1, 1), (1, 2, 3, 2, 1), (2, 3, 1, 3, 2), (1, 3, 2, 1, 2)][talk_frame % 4]
    for i, h in enumerate(heights):
        _rect(s, 12 + i * 2, 19 - h, 1, h, M_EYE)
    surf = pygame.transform.scale(s, (96, 96))
    _cache[key] = surf
    return surf


# ==========================================================================
# Декор и объекты
# ==========================================================================

def server_rack(seed):
    key = ("rack", seed)
    if key in _cache:
        return _cache[key]
    rnd = random.Random(seed)
    s = pygame.Surface((16, 32), pygame.SRCALPHA)
    _rect(s, 0, 0, 16, 32, M_OUT)
    _rect(s, 1, 1, 14, 30, (30, 32, 58))
    for y in range(3, 30, 4):
        _rect(s, 2, y, 12, 3, (20, 22, 40))
        _rect(s, 2, y, 12, 1, (48, 50, 84))
        _rect(s, 3, y + 1, rnd.randint(3, 6), 1, (36, 40, 70))
    surf = scale(s)
    _cache[key] = surf
    return surf


def rack_lights(seed):
    """Позиции мигающих индикаторов стойки (в экранных пикселях относительно стойки)."""
    rnd = random.Random(seed + 5)
    pts = []
    for y in range(3, 30, 4):
        for _ in range(rnd.randint(1, 3)):
            pts.append(((rnd.randint(9, 13)) * PIXEL, (y + 1) * PIXEL,
                        rnd.choice([PAL["neon_cyan"], PAL["neon_green"], PAL["neon_blue"], PAL["neon_amber"]]),
                        rnd.uniform(0.5, 3.0), rnd.uniform(0, 6)))
    return pts


def pipe_h(length_tiles, color=None):
    key = ("pipeh", length_tiles, color)
    if key in _cache:
        return _cache[key]
    color = color or (58, 62, 96)
    w = length_tiles * 16
    s = pygame.Surface((w, 6), pygame.SRCALPHA)
    _rect(s, 0, 0, w, 6, M_OUT)
    _rect(s, 0, 1, w, 4, color)
    _rect(s, 0, 1, w, 1, shade(color, 1.5))
    _rect(s, 0, 4, w, 1, shade(color, 0.6))
    for x in range(6, w, 24):
        _rect(s, x, 0, 3, 6, shade(color, 1.3))
        _rect(s, x, 0, 3, 1, shade(color, 1.8))
    surf = scale(s)
    _cache[key] = surf
    return surf


def pipe_v(length_tiles, color=None):
    key = ("pipev", length_tiles, color)
    if key in _cache:
        return _cache[key]
    h = pipe_h(length_tiles, color)
    surf = pygame.transform.rotate(h, 90)
    _cache[key] = surf
    return surf


def cable(length_px, sag, seed):
    """Свисающий кабель между двумя точками."""
    key = ("cable", length_px, sag, seed)
    if key in _cache:
        return _cache[key]
    s = pygame.Surface((length_px, sag + 8), pygame.SRCALPHA)
    rnd = random.Random(seed)
    col = rnd.choice([(20, 20, 34), (34, 26, 48), (26, 34, 50)])
    pts = []
    for i in range(length_px + 1):
        t = i / max(1, length_px)
        y = 2 + sag * 4 * t * (1 - t)
        pts.append((i, y))
    pygame.draw.lines(s, col, False, pts, 3)
    pygame.draw.lines(s, shade(col, 1.8), False, [(x, y - 1) for x, y in pts], 1)
    _cache[key] = s
    return s


def monitor(seed):
    key = ("monitor", seed)
    if key in _cache:
        return _cache[key]
    s = pygame.Surface((16, 14), pygame.SRCALPHA)
    _rect(s, 0, 0, 16, 11, M_OUT)
    _rect(s, 1, 1, 14, 9, (16, 22, 40))
    _rect(s, 7, 11, 2, 2, M_OUT)
    _rect(s, 4, 13, 8, 1, M_OUT)
    surf = scale(s)
    _cache[key] = surf
    return surf


def crate(seed):
    key = ("crate", seed)
    if key in _cache:
        return _cache[key]
    s = pygame.Surface((16, 16), pygame.SRCALPHA)
    _rect(s, 0, 0, 16, 16, M_OUT)
    _rect(s, 1, 1, 14, 14, (48, 44, 70))
    _rect(s, 1, 1, 14, 1, (70, 66, 100))
    pygame.draw.line(s, (36, 32, 56), (2, 2), (13, 13))
    pygame.draw.line(s, (36, 32, 56), (13, 2), (2, 13))
    _rect(s, 5, 6, 6, 3, (200, 150, 60))
    surf = scale(s)
    _cache[key] = surf
    return surf


def fan(frame):
    key = ("fan", frame % 4)
    if key in _cache:
        return _cache[key]
    s = pygame.Surface((16, 16), pygame.SRCALPHA)
    _rect(s, 0, 0, 16, 16, M_OUT)
    _rect(s, 1, 1, 14, 14, (24, 26, 46))
    pygame.draw.circle(s, (14, 14, 26), (8, 8), 6)
    a = frame % 4 * (math.pi / 8)
    for k in range(4):
        ang = a + k * math.pi / 2
        pygame.draw.line(s, (80, 86, 130), (8, 8), (8 + 5 * math.cos(ang), 8 + 5 * math.sin(ang)), 2)
    _px(s, 8, 8, (140, 150, 200))
    surf = scale(s)
    _cache[key] = surf
    return surf


def terminal_sprite(active):
    key = ("terminal", active)
    if key in _cache:
        return _cache[key]
    s = pygame.Surface((16, 22), pygame.SRCALPHA)
    _rect(s, 2, 6, 12, 16, M_OUT)
    _rect(s, 3, 7, 10, 14, (40, 42, 72))
    _rect(s, 3, 7, 10, 1, (70, 74, 112))
    _rect(s, 0, 0, 16, 9, M_OUT)
    _rect(s, 1, 1, 14, 7, (10, 18, 30))
    scr = PAL["neon_cyan"] if active else (60, 90, 120)
    for y in range(2, 7, 2):
        _rect(s, 2, y, 6 + (y * 3) % 6, 1, scr)
    _rect(s, 5, 12, 6, 3, (22, 24, 44))
    for x in range(5, 11, 2):
        _px(s, x, 13, (120, 130, 170))
    _rect(s, 4, 17, 8, 1, (26, 28, 50))
    surf = scale(s)
    _cache[key] = surf
    return surf


def generator_sprite(on, frame):
    key = ("gen", on, frame % 4)
    if key in _cache:
        return _cache[key]
    s = pygame.Surface((40, 40), pygame.SRCALPHA)
    _rect(s, 2, 6, 36, 34, M_OUT)
    _rect(s, 3, 7, 34, 32, (44, 46, 78))
    _rect(s, 3, 7, 34, 2, (70, 74, 112))
    # катушка
    coil = PAL["neon_amber"] if on else (80, 70, 60)
    _rect(s, 10, 12, 20, 20, (20, 20, 36))
    for y in range(13, 31, 3):
        _rect(s, 11, y, 18, 2, shade(coil, 0.5 + 0.5 * ((y // 3 + frame) % 2)) if on else shade(coil, 0.7))
    # трубы
    _rect(s, 0, 30, 4, 4, (60, 64, 98))
    _rect(s, 36, 30, 4, 4, (60, 64, 98))
    _rect(s, 14, 0, 12, 7, M_OUT)
    _rect(s, 15, 1, 10, 5, (50, 54, 88))
    led = PAL["neon_green"] if on else PAL["neon_red"]
    _rect(s, 6, 34, 3, 2, led)
    surf = scale(s)
    _cache[key] = surf
    return surf


def door_sprite(h_tiles, kind="sealed"):
    key = ("door", h_tiles, kind)
    if key in _cache:
        return _cache[key]
    h = h_tiles * 16
    s = pygame.Surface((16, h), pygame.SRCALPHA)
    _rect(s, 0, 0, 16, h, M_OUT)
    _rect(s, 1, 0, 14, h, (52, 54, 90))
    for y in range(0, h, 8):
        _rect(s, 1, y, 14, 1, (36, 38, 66))
        _rect(s, 1, y + 1, 14, 1, (70, 74, 112))
    # предупреждающие полосы
    stripe = (200, 150, 50) if kind == "sealed" else (90, 100, 150)
    for y in range(h - 10, h - 2):
        for x in range(1, 15):
            if (x + y) % 6 < 3:
                _px(s, x, y, stripe)
    _rect(s, 6, 4, 4, h - 18, (30, 32, 56))
    surf = scale(s)
    _cache[key] = surf
    return surf


def platform_sprite(w_tiles, kind="platform"):
    key = ("plat", w_tiles, kind)
    if key in _cache:
        return _cache[key]
    w = w_tiles * 16
    s = pygame.Surface((w, 8), pygame.SRCALPHA)
    _rect(s, 0, 0, w, 8, M_OUT)
    _rect(s, 1, 1, w - 2, 5, (62, 66, 104))
    _rect(s, 1, 1, w - 2, 1, PAL["metal_light"])
    if kind == "bridge":
        for x in range(2, w - 2, 4):
            _rect(s, x, 3, 2, 2, (40, 44, 74))
    else:
        for x in range(3, w - 3, 6):
            _rect(s, x, 3, 3, 2, PAL["neon_blue"])
    _rect(s, 0, 6, w, 2, (30, 30, 52))
    surf = scale(s)
    _cache[key] = surf
    return surf


def core_sprite(state, frame):
    key = ("core", state, frame % 8)
    if key in _cache:
        return _cache[key]
    s = pygame.Surface((64, 80), pygame.SRCALPHA)
    _rect(s, 8, 70, 48, 10, M_OUT)
    _rect(s, 9, 71, 46, 8, (40, 42, 72))
    _rect(s, 4, 0, 56, 8, M_OUT)
    _rect(s, 5, 1, 54, 6, (40, 42, 72))
    for x in (10, 50):
        _rect(s, x, 8, 4, 62, M_OUT)
        _rect(s, x + 1, 8, 2, 62, (70, 74, 112))
    col = {"off": (60, 40, 80), "sync": PAL["neon_violet"], "on": PAL["neon_cyan"]}[state]
    pygame.draw.ellipse(s, M_OUT, (18, 20, 28, 40))
    pygame.draw.ellipse(s, shade(col, 0.5), (20, 22, 24, 36))
    if state != "off":
        r = 6 + (frame % 8 if state == "on" else frame % 4)
        pygame.draw.ellipse(s, col, (32 - r, 40 - r * 1.4, r * 2, r * 2.8))
        pygame.draw.ellipse(s, (230, 255, 255), (29, 34, 6, 12))
    surf = scale(s)
    _cache[key] = surf
    return surf


def battery_sprite(level):
    lv = max(0, min(10, int(level / 10)))
    key = ("battery", lv)
    if key in _cache:
        return _cache[key]
    s = pygame.Surface((14, 28), pygame.SRCALPHA)
    _rect(s, 4, 0, 6, 2, M_OUT)
    _rect(s, 0, 2, 14, 26, M_OUT)
    _rect(s, 1, 3, 12, 24, (20, 22, 40))
    for i in range(lv):
        y = 25 - i * 2 - 1
        c = mixc(PAL["neon_red"], PAL["neon_green"], i / 9)
        _rect(s, 2, y, 10, 1, c)
    surf = scale(s)
    _cache[key] = surf
    return surf


def sensor_sprite(active):
    key = ("sensor", active)
    if key in _cache:
        return _cache[key]
    s = pygame.Surface((12, 8), pygame.SRCALPHA)
    _rect(s, 0, 0, 12, 3, M_OUT)
    _rect(s, 2, 3, 8, 4, M_OUT)
    _rect(s, 3, 3, 6, 3, (50, 54, 90))
    _rect(s, 5, 5, 2, 2, PAL["neon_red"] if active else (100, 40, 50))
    surf = scale(s)
    _cache[key] = surf
    return surf


def laser_emitter():
    key = ("emitter",)
    if key in _cache:
        return _cache[key]
    s = pygame.Surface((10, 6), pygame.SRCALPHA)
    _rect(s, 0, 0, 10, 6, M_OUT)
    _rect(s, 1, 1, 8, 3, (60, 64, 100))
    _rect(s, 4, 4, 2, 2, (200, 60, 80))
    surf = scale(s)
    _cache[key] = surf
    return surf


def lever_sprite(on):
    key = ("lever", on)
    if key in _cache:
        return _cache[key]
    s = pygame.Surface((10, 12), pygame.SRCALPHA)
    _rect(s, 0, 8, 10, 4, M_OUT)
    _rect(s, 1, 9, 8, 2, (60, 64, 100))
    if on:
        pygame.draw.line(s, (150, 150, 190), (5, 9), (8, 2), 2)
        _rect(s, 7, 1, 3, 3, PAL["neon_green"])
    else:
        pygame.draw.line(s, (150, 150, 190), (5, 9), (2, 2), 2)
        _rect(s, 0, 1, 3, 3, PAL["neon_red"])
    surf = scale(s)
    _cache[key] = surf
    return surf


# ==========================================================================
# Фоны (параллакс)
# ==========================================================================

def sky_gradient(w, h):
    key = ("sky", w, h)
    if key in _cache:
        return _cache[key]
    s = pygame.Surface((w, h))
    for y in range(h):
        t = y / h
        s.fill(mixc(PAL["sky_top"], PAL["sky_bot"], t ** 1.4), (0, y, w, 1))
    s = fast(s, False)
    _cache[key] = s
    return s


def skyline(layer, width, height, seed):
    """Силуэты города: layer 0 — дальний, 1 — средний."""
    key = ("skyline", layer, width, height, seed)
    if key in _cache:
        return _cache[key]
    rnd = random.Random(seed)
    s = pygame.Surface((width, height), pygame.SRCALPHA)
    base = PAL["far"] if layer == 0 else PAL["mid"]
    x = 0
    while x < width:
        bw = rnd.randint(30, 80) if layer == 0 else rnd.randint(50, 130)
        bh = rnd.randint(int(height * 0.3), int(height * (0.85 if layer == 0 else 0.7)))
        top = height - bh
        col = shade(base, rnd.uniform(0.85, 1.15))
        s.fill(col, (x, top, bw, bh))
        # антенны, шпили
        if rnd.random() < 0.4:
            ax = x + rnd.randint(4, bw - 4)
            s.fill(col, (ax, top - rnd.randint(10, 40), 2, 40))
        # окна
        win_c = [PAL["neon_blue"], PAL["neon_violet"], PAL["neon_cyan"], (120, 110, 200)]
        step = 6 if layer == 0 else 9
        for wy in range(top + 6, height - 4, step):
            for wx in range(x + 4, x + bw - 4, step):
                if rnd.random() < (0.1 if layer == 0 else 0.14):
                    c = shade(rnd.choice(win_c), 0.6 if layer == 0 else 0.9)
                    s.fill(c, (wx, wy, 2 if layer == 0 else 3, 2 if layer == 0 else 3))
        # неоновые вывески на среднем слое
        if layer == 1 and rnd.random() < 0.25:
            c = rnd.choice([PAL["neon_pink"], PAL["neon_violet"], PAL["neon_cyan"]])
            sx = x + rnd.randint(4, max(5, bw - 20))
            sy = top + rnd.randint(10, max(11, bh // 3))
            s.fill(shade(c, 0.8), (sx, sy, 3, rnd.randint(16, 34)))
        x += bw + rnd.randint(0, 16)
    s = fast(s)
    _cache[key] = s
    return s


def fog_texture(w, h, seed=3):
    key = ("fog", w, h, seed)
    if key in _cache:
        return _cache[key]
    rnd = random.Random(seed)
    sw, sh = 32, 18
    small = pygame.Surface((sw, sh), pygame.SRCALPHA)
    for y in range(sh):
        for x in range(sw):
            v = rnd.random()
            a = int(max(0, v - 0.45) * 70)
            small.fill((110, 100, 170, a), (x, y, 1, 1))
    s = pygame.transform.smoothscale(small, (w, h))
    s = pygame.transform.smoothscale(pygame.transform.smoothscale(s, (w // 8, h // 8)), (w, h))
    s = fast(s)
    _cache[key] = s
    return s


def vignette(w, h):
    key = ("vignette", w, h)
    if key in _cache:
        return _cache[key]
    sw, sh = 64, 36
    small = pygame.Surface((sw, sh), pygame.SRCALPHA)
    for y in range(sh):
        for x in range(sw):
            dx = (x - sw / 2) / (sw / 2)
            dy = (y - sh / 2) / (sh / 2)
            d = math.sqrt(dx * dx + dy * dy)
            a = int(max(0.0, d - 0.55) ** 1.5 * 230)
            small.fill((0, 0, 8, min(220, a)), (x, y, 1, 1))
    s = pygame.transform.smoothscale(small, (w, h))
    _cache[key] = s
    return s


def screen_overlay(w, h):
    """Виньетка и сканлайны одной поверхностью."""
    key = ("overlay", w, h)
    if key in _cache:
        return _cache[key]
    s = vignette(w, h).copy()
    s.blit(scanlines(w, h), (0, 0))
    s = fast(s)
    _cache[key] = s
    return s


def scanlines(w, h):
    key = ("scan", w, h)
    if key in _cache:
        return _cache[key]
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(0, h, 3):
        s.fill((0, 0, 0, 22), (0, y, w, 1))
    _cache[key] = s
    return s


def neon_text(text, size, color, kind="title"):
    key = ("neon", text, size, tuple(color), kind)
    if key in _cache:
        return _cache[key]
    f = font(kind, size)
    core = f.render(text, False, (240, 245, 255))
    col = f.render(text, False, color)
    pad = 14
    w, h = core.get_width() + pad * 2, core.get_height() + pad * 2
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    # мягкое свечение через уменьшение/увеличение
    g = pygame.Surface((w, h), pygame.SRCALPHA)
    g.blit(col, (pad, pad))
    g = pygame.transform.smoothscale(pygame.transform.smoothscale(g, (max(1, w // 6), max(1, h // 6))), (w, h))
    s.blit(g, (0, 0))
    s.blit(g, (0, 0))
    s.blit(col, (pad - 1, pad))
    s.blit(col, (pad + 1, pad))
    s.blit(core, (pad, pad))
    _cache[key] = s
    return s
