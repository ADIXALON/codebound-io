"""Диалоги Марвина: печать текста, анимация букв, роботизированные сигналы."""
import math

import pygame

from . import art, ui
from .config import PAL

CHARS_PER_SEC = 42
_GLYPHS = {}


class Dialogue:
    def __init__(self, audio, voice):
        self.audio = audio
        self.voice = voice
        self.lines = []
        self.idx = 0
        self.shown = 0.0
        self.active = False
        self.on_done = None
        self.appear = 0.0
        self.t = 0.0
        self.blip_acc = 0
        self.char_times = []
        self.closing = 0.0

    def start(self, lines, on_done=None):
        """lines: список строк или кортежей (текст, настроение)."""
        self.lines = [l if isinstance(l, tuple) else (l, "open") for l in lines]
        if not self.lines:
            if on_done:
                on_done()
            return
        self.idx = 0
        self.active = True
        self.on_done = on_done
        self.appear = 0.0
        self.closing = 0.0
        self._begin_line()
        self.audio.play("radio", 0.8)

    def _begin_line(self):
        self.shown = 0.0
        self.blip_acc = 0
        self.char_times = []
        self.voice.say(self.lines[self.idx][0])

    @property
    def text(self):
        if not self.lines:
            return ""
        return self.lines[min(self.idx, len(self.lines) - 1)][0]

    @property
    def typing(self):
        return self.idx < len(self.lines) and self.shown < len(self.text)

    def advance(self):
        if not self.active or self.closing > 0:
            return
        if self.typing:
            self.shown = len(self.text)
            return
        self.idx += 1
        self.audio.play("click", 0.6)
        if self.idx >= len(self.lines):
            self.closing = 0.25
        else:
            self._begin_line()

    def handle(self, event):
        if not self.active:
            return False
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_e):
            self.advance()
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.advance()
            return True
        return False

    def update(self, dt):
        if not self.active:
            return
        self.t += dt
        self.appear = min(1.0, self.appear + dt * 5)
        if self.closing > 0:
            self.closing -= dt
            if self.closing <= 0:
                self.active = False
                cb, self.on_done = self.on_done, None
                if cb:
                    cb()
            return
        if self.typing:
            before = int(self.shown)
            ch = self.text[min(before, len(self.text) - 1)]
            speed = CHARS_PER_SEC * (0.35 if ch in ".!?…" else 1.0)
            self.shown = min(len(self.text), self.shown + dt * speed)
            for i in range(before, int(self.shown)):
                c = self.text[i]
                if c not in " ,.!?…—-":
                    self.blip_acc += 1
                    if self.blip_acc % 3 == 1:
                        self.audio.blip()

    def draw(self, surf):
        if not self.active:
            return
        W, H = surf.get_size()
        k = self.appear if self.closing <= 0 else max(0.0, self.closing / 0.25)
        ease = 1 - (1 - k) ** 3
        bw, bh = 1040, 150
        x = W // 2 - bw // 2
        y = H - bh - 14 + int((1 - ease) * 60)
        box = pygame.Surface((bw, bh), pygame.SRCALPHA)
        pygame.draw.rect(box, (8, 8, 20, int(215 * ease)), box.get_rect(), border_radius=14)
        pygame.draw.rect(box, (*PAL["neon_blue"], int(200 * ease)), box.get_rect(), 2, border_radius=14)
        # сканлайны внутри окна
        for yy in range(4, bh - 4, 4):
            box.fill((40, 60, 120, int(14 * ease)), (6, yy, bw - 12, 1))
        surf.blit(box, (x, y))
        g = art.glow_rect(bw, bh, PAL["neon_blue"], 16, 0.35 * ease)
        surf.blit(g, (x - 16, y - 16), special_flags=pygame.BLEND_ADD)
        # портрет
        mood = self.lines[min(self.idx, len(self.lines) - 1)][1]
        talk = int(self.t * 12) if self.typing else 0
        blink = (self.t % 3.4) < 0.12
        por = art.marvin_portrait(talk, blink, mood)
        surf.blit(por, (x + 22, y + 30))
        pygame.draw.rect(surf, PAL["neon_cyan"], (x + 20, y + 28, 100, 100), 2, border_radius=4)
        # имя
        name_r = pygame.Rect(x + 20, y - 16, 150, 32)
        pygame.draw.rect(surf, (14, 20, 44), name_r, border_radius=8)
        pygame.draw.rect(surf, PAL["neon_cyan"], name_r, 2, border_radius=8)
        ui.text(surf, "МАРВИН", name_r.center, 14, PAL["neon_cyan"], kind="title", center=True)
        # текст с анимацией появления букв
        if self.idx < len(self.lines):
            self._draw_text(surf, x + 146, y + 26, bw - 180)
        # индикатор продолжения
        if not self.typing and self.closing <= 0:
            a = int(160 + 95 * math.sin(self.t * 6))
            tri = [(x + bw - 40, y + bh - 30), (x + bw - 24, y + bh - 30), (x + bw - 32, y + bh - 20)]
            pygame.draw.polygon(surf, (*PAL["neon_cyan"][:3],), tri)
            ui.text(surf, "SPACE / ENTER", (x + bw - 190, y + bh - 34), 12, PAL["text_dim"], alpha=a)
        n = f"{self.idx + 1}/{len(self.lines)}"
        ui.text(surf, n, (x + bw - 60, y + 12), 12, PAL["text_dim"])

    def _draw_text(self, surf, x, y, max_w):
        f = art.font("text", 23)
        lines = ui.wrap(self.text, 23, max_w, kind="text")
        shown = int(self.shown)
        count = 0
        lh = 31
        for li, line in enumerate(lines):
            cx = x
            for ch in line:
                if count >= shown:
                    return
                # последние буквы «всплывают»
                age = self.shown - count
                rise = max(0.0, 1.0 - age / 4.0)
                if rise > 0:
                    col = art.mixc(PAL["text"], PAL["neon_cyan"], rise)
                    img = f.render(ch, True, col)
                    img.set_alpha(int(255 * (1 - rise * 0.6)))
                else:
                    img = _GLYPHS.get(ch)
                    if img is None:
                        img = _GLYPHS[ch] = f.render(ch, True, PAL["text"])
                surf.blit(img, (cx, y + li * lh - int(rise * 6)))
                cx += f.size(ch)[0]
                count += 1
            count += 1  # пробел, съеденный переносом
