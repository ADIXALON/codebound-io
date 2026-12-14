"""Элементы интерфейса: панели, кнопки, слайдеры, тосты, перенос текста."""
import math

import pygame

from . import art
from .config import PAL


_TEXT_CACHE = {}


def render_cached(s, size, color, kind="ui"):
    key = (s, size, color, kind)
    img = _TEXT_CACHE.get(key)
    if img is None:
        if len(_TEXT_CACHE) > 3000:
            _TEXT_CACHE.clear()
        img = art.font(kind, size).render(s, True, color)
        _TEXT_CACHE[key] = img
    return img


def text(surf, s, pos, size=16, color=None, kind="ui", center=False, shadow=True, alpha=255):
    s = str(s)
    color = tuple(color or PAL["text"])
    img = render_cached(s, size, color, kind)
    x, y = pos
    if center:
        x -= img.get_width() // 2
        y -= img.get_height() // 2
    if shadow:
        sh = render_cached(s, size, (0, 0, 0), kind)
        sh.set_alpha(min(alpha, 160))
        surf.blit(sh, (x + 2, y + 2))
    if alpha < 255:
        img.set_alpha(alpha)
        surf.blit(img, (x, y))
        img.set_alpha(None)
    else:
        surf.blit(img, (x, y))
    return img.get_rect(topleft=(x, y))


def wrap(s, size, max_w, kind="ui"):
    f = art.font(kind, size)
    lines = []
    for para in str(s).split("\n"):
        words = para.split(" ")
        cur = ""
        for w in words:
            test = (cur + " " + w).strip()
            if f.size(test)[0] <= max_w:
                cur = test
            else:
                if cur:
                    lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


_PANEL_CACHE = {}


def _panel_surf(w, h, c, alpha, radius, shadow):
    key = (w, h, tuple(c[:3]), alpha, radius, shadow)
    s = _PANEL_CACHE.get(key)
    if s is None:
        if len(_PANEL_CACHE) > 200:
            _PANEL_CACHE.clear()
        s = pygame.Surface((w + 12, h + 12), pygame.SRCALPHA)
        if shadow:
            pygame.draw.rect(s, (0, 0, 0, 90), (6, 10, w, h), border_radius=radius + 2)
        body = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(body, (*c[:3], alpha), body.get_rect(), border_radius=radius)
        s.blit(body, (6, 6))
        s = art.fast(s)
        _PANEL_CACHE[key] = s
    return s


def panel(surf, rect, color=None, border=None, radius=10, alpha=235, shadow=True):
    rect = pygame.Rect(rect)
    c = color or PAL["ui_panel"]
    surf.blit(_panel_surf(rect.w, rect.h, c, alpha, radius, shadow), (rect.x - 6, rect.y - 6))
    if border:
        pygame.draw.rect(surf, border, rect, 2, border_radius=radius)


class Button:
    def __init__(self, rect, label, color=None, size=16, kind="ui", icon=None, tooltip=""):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.color = color or PAL["neon_blue"]
        self.size = size
        self.kind = kind
        self.hover = False
        self.hover_t = 0.0
        self.enabled = True
        self.visible = True
        self.tooltip = tooltip
        self.pressed_t = 0.0

    def update(self, dt, mouse):
        self.hover = self.visible and self.enabled and self.rect.collidepoint(mouse)
        target = 1.0 if self.hover else 0.0
        self.hover_t += (target - self.hover_t) * min(1.0, dt * 12)
        self.pressed_t = max(0.0, self.pressed_t - dt)

    def clicked(self, event):
        if not self.visible or not self.enabled:
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.rect.collidepoint(event.pos):
            self.pressed_t = 0.12
            return True
        return False

    def draw(self, surf):
        if not self.visible:
            return
        r = self.rect.copy()
        if self.pressed_t > 0:
            r.y += 2
        k = self.hover_t
        base = PAL["ui_panel2"]
        col = art.mixc(base, art.shade(self.color, 0.55), 0.35 + 0.45 * k)
        if not self.enabled:
            col = (30, 30, 46)
        pygame.draw.rect(surf, (0, 0, 0), r.move(0, 3), border_radius=8)
        pygame.draw.rect(surf, col, r, border_radius=8)
        pygame.draw.rect(surf, art.mixc(self.color, (255, 255, 255), 0.2 * k) if self.enabled else (60, 60, 80),
                         r, 2, border_radius=8)
        if k > 0.05:
            g = art.glow_rect(r.w, r.h, self.color, 12, 0.6 * k)
            surf.blit(g, (r.x - 12, r.y - 12), special_flags=pygame.BLEND_ADD)
        text(surf, self.label, r.center, self.size, PAL["text"] if self.enabled else PAL["text_dim"],
             kind=self.kind, center=True)


class Slider:
    def __init__(self, rect, label, value=0.5):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.value = value
        self.drag = False

    def handle(self, event):
        changed = False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.inflate(0, 20).collidepoint(event.pos):
                self.drag = True
                changed = self._set(event.pos[0])
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.drag = False
        elif event.type == pygame.MOUSEMOTION and self.drag:
            changed = self._set(event.pos[0])
        return changed

    def _set(self, mx):
        v = max(0.0, min(1.0, (mx - self.rect.x) / self.rect.w))
        if abs(v - self.value) > 1e-4:
            self.value = v
            return True
        return False

    def draw(self, surf):
        text(surf, self.label, (self.rect.x, self.rect.y - 30), 18)
        text(surf, f"{int(self.value * 100)}%", (self.rect.right + 20, self.rect.y - 8), 18, PAL["neon_cyan"])
        pygame.draw.rect(surf, (20, 20, 36), self.rect, border_radius=6)
        fill = self.rect.copy()
        fill.w = int(self.rect.w * self.value)
        pygame.draw.rect(surf, PAL["neon_blue"], fill, border_radius=6)
        pygame.draw.rect(surf, PAL["ui_line"], self.rect, 2, border_radius=6)
        kx = self.rect.x + fill.w
        pygame.draw.circle(surf, (230, 240, 255), (kx, self.rect.centery), 11)
        pygame.draw.circle(surf, PAL["neon_cyan"], (kx, self.rect.centery), 11, 3)


class Toggle:
    def __init__(self, rect, label, value=False):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.value = value

    def handle(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            hit = pygame.Rect(self.rect.x, self.rect.y, self.rect.w + 420, self.rect.h)
            if hit.collidepoint(event.pos):
                self.value = not self.value
                return True
        return False

    def draw(self, surf):
        r = self.rect
        pygame.draw.rect(surf, (20, 20, 36), r, border_radius=r.h // 2)
        col = PAL["neon_green"] if self.value else (70, 70, 100)
        pygame.draw.rect(surf, col, r, 2, border_radius=r.h // 2)
        kx = r.right - r.h // 2 if self.value else r.x + r.h // 2
        pygame.draw.circle(surf, col, (kx, r.centery), r.h // 2 - 4)
        text(surf, self.label, (r.right + 16, r.centery - 11), 18)


class Toasts:
    """Короткие всплывающие сообщения в верхней части экрана."""

    def __init__(self):
        self.items = []

    def add(self, msg, color=None, t=3.5):
        for it in self.items:
            if it[0] == msg:
                it[2] = t
                return
        self.items.append([msg, color or PAL["neon_cyan"], t, t])
        self.items = self.items[-4:]

    def update(self, dt):
        for it in self.items:
            it[2] -= dt
        self.items = [it for it in self.items if it[2] > 0]

    def draw(self, surf, y=70):
        for msg, col, t, mx in self.items:
            a = min(1.0, t / 0.4, (mx - t) / 0.2 + 0.2)
            lines = wrap(msg, 16, 620)
            h = 16 + 22 * len(lines)
            w = max(art.font("ui", 16).size(l)[0] for l in lines) + 40
            r = pygame.Rect(surf.get_width() // 2 - w // 2, y, w, h)
            s = pygame.Surface(r.size, pygame.SRCALPHA)
            pygame.draw.rect(s, (12, 12, 26, int(220 * a)), s.get_rect(), border_radius=8)
            pygame.draw.rect(s, (*col, int(255 * a)), s.get_rect(), 2, border_radius=8)
            surf.blit(s, r.topleft)
            for i, l in enumerate(lines):
                text(surf, l, (r.x + 20, r.y + 8 + i * 22), 16, col, alpha=int(255 * a))
            y += h + 8


def key_hint(surf, key, label, pos, size=14):
    f = art.font("ui", size)
    kimg = f.render(key, True, (20, 20, 30))
    kw = max(kimg.get_width() + 12, 24)
    r = pygame.Rect(pos[0], pos[1], kw, kimg.get_height() + 6)
    pygame.draw.rect(surf, (210, 220, 255), r, border_radius=5)
    pygame.draw.rect(surf, (120, 130, 180), r.move(0, 2), 0, border_radius=5)
    pygame.draw.rect(surf, (220, 228, 255), r, border_radius=5)
    surf.blit(kimg, (r.centerx - kimg.get_width() // 2, r.y + 3))
    lab = text(surf, label, (r.right + 8, r.y + 2), size, PAL["text"])
    return lab.right + 18


def pulse(t, speed=3.0):
    return 0.5 + 0.5 * math.sin(t * speed)
