"""Карта комплекса: тайлы, параллакс-фон, освещение, туман и объекты."""
import math

import pygame

from . import art
from .config import MAP_ROWS, PAL, TILE
from .objects import Particles

SOLID = "#"
EMPTY = "."
LADDER = "H"
HAZARD = "~"
WINDOW = "W"
ONEWAY = "-"

CHUNK = 16  # ширина чанка кэша в тайлах


class World:
    def __init__(self, width_tiles, audio):
        self.w = width_tiles
        self.h = MAP_ROWS
        self.grid = [[EMPTY] * self.w for _ in range(self.h)]
        self.objects = []
        self.player = None
        self.audio = audio
        self.particles = Particles()
        self.time = 0.0
        self._chunks = {}
        self._solid_objs = []
        self.events = []          # сообщения для игры (тосты, тряска и т.п.)
        self.brightness = 0.0     # дополнительная подсветка (финал)
        self.hazard_frame = 0

    # ------------------------------------------------------------------ карта
    @property
    def pixel_w(self):
        return self.w * TILE

    @property
    def pixel_h(self):
        return self.h * TILE

    def get(self, tx, ty):
        if tx < 0 or tx >= self.w:
            return SOLID
        if ty < 0:
            return SOLID
        if ty >= self.h:
            return EMPTY
        return self.grid[ty][tx]

    def set(self, tx, ty, c):
        if 0 <= tx < self.w and 0 <= ty < self.h:
            self.grid[ty][tx] = c

    def is_solid(self, tx, ty):
        return self.get(tx, ty) == SOLID

    def is_one_way(self, tx, ty):
        c = self.get(tx, ty)
        if c == ONEWAY:
            return True
        return c == LADDER and self.get(tx, ty - 1) != LADDER

    def ladder_at_rect(self, rect):
        tx = rect.centerx // TILE
        for ty in range(rect.top // TILE, (rect.bottom - 1) // TILE + 2):
            if self.get(tx, ty) == LADDER:
                # ниже верхушки лестницы — карабкаемся; стоя сверху — тоже можно спуститься
                return tx
        return None

    def add(self, obj):
        self.objects.append(obj)
        if obj.solid:
            self._solid_objs.append(obj)
        return obj

    def solid_objects(self):
        return self._solid_objs

    def invalidate(self):
        self._chunks.clear()

    # ------------------------------------------------------------------ события
    def on_player_hurt(self, cause):
        self.events.append(("hurt", cause))

    def on_device_message(self, text):
        self.events.append(("toast", text))

    def camera_shake(self, amp, t):
        self.events.append(("shake", (amp, t)))

    # ------------------------------------------------------------------ обновление
    def update(self, dt):
        self.time += dt
        for o in self.objects:
            o.update(dt)
        self.particles.update(dt)
        p = self.player
        if p is not None and p.hurt_t <= 0:
            r = p.rect
            # опасная жидкость
            hit = False
            for ty in range(r.top // TILE, (r.bottom - 1) // TILE + 1):
                for tx in range(r.left // TILE, (r.right - 1) // TILE + 1):
                    if self.get(tx, ty) == HAZARD:
                        hz = pygame.Rect(tx * TILE, ty * TILE + 10, TILE, TILE - 10)
                        if hz.colliderect(r):
                            hit = True
            if hit or r.top > self.pixel_h + 60:
                p.hurt()
                self.on_player_hurt("hazard")
            # выталкивание из твёрдых объектов (например, закрывающаяся дверь)
            for o in self._solid_objs:
                cr = o.collision_rect()
                if cr is not None and cr.colliderect(p.rect):
                    pr = p.rect
                    dx_l = pr.right - cr.left
                    dx_r = cr.right - pr.left
                    dy_u = pr.bottom - cr.top
                    m = min(dx_l, dx_r, dy_u)
                    if m == dy_u:
                        p.body.y -= dy_u
                    elif m == dx_l:
                        p.body.x -= dx_l
                    else:
                        p.body.x += dx_r

    # ------------------------------------------------------------------ рендер
    def _chunk(self, ci):
        if ci in self._chunks:
            return self._chunks[ci]
        surf = pygame.Surface((CHUNK * TILE, self.h * TILE), pygame.SRCALPHA)
        top = art.top_edge()
        side = art.side_edge()
        for ty in range(self.h):
            for lx in range(CHUNK):
                tx = ci * CHUNK + lx
                if tx >= self.w:
                    continue
                c = self.grid[ty][tx]
                px, py = lx * TILE, ty * TILE
                hsh = (tx * 73856093) ^ (ty * 19349663)
                if c == SOLID:
                    surf.blit(art.solid_tile_shaded(hsh % 13, self._depth(tx, ty)), (px, py))
                    if self.get(tx, ty - 1) != SOLID:
                        surf.blit(top, (px, py))
                    if self.get(tx - 1, ty) != SOLID:
                        surf.blit(side, (px, py))
                    if self.get(tx + 1, ty) != SOLID:
                        surf.blit(pygame.transform.flip(side, True, False), (px + TILE - 4, py))
                    if self.get(tx, ty + 1) != SOLID and ty + 1 < self.h:
                        surf.fill((10, 10, 20), (px, py + TILE - 3, TILE, 3))
                elif c == WINDOW:
                    # стекло: лёгкий тон и блики
                    surf.fill((40, 50, 110, 40), (px, py, TILE, TILE))
                    if (tx + ty) % 5 == 0:
                        pygame.draw.line(surf, (160, 170, 255, 30), (px, py + TILE), (px + TILE, py), 3)
                    for nx, ny, rect in ((0, -1, (px, py, TILE, 4)), (0, 1, (px, py + TILE - 4, TILE, 4)),
                                         (-1, 0, (px, py, 4, TILE)), (1, 0, (px + TILE - 4, py, 4, TILE))):
                        if self.get(tx + nx, ty + ny) not in (WINDOW,):
                            surf.fill((12, 12, 24), rect)
                            surf.fill((50, 54, 90), (rect[0], rect[1], rect[2], 1) if ny else (rect[0], rect[1], 1, rect[3]))
                    if tx % 3 == 0:
                        surf.fill((14, 14, 28), (px, py, 3, TILE))
                else:
                    surf.blit(art.back_tile(hsh % 23), (px, py))
                    if ty > 0 and self.get(tx, ty - 1) == SOLID:
                        surf.fill((6, 6, 14, 140), (px, py, TILE, 6))
                    if c == LADDER:
                        pygame.draw.rect(surf, (90, 96, 140), (px + 6, py, 3, TILE))
                        pygame.draw.rect(surf, (90, 96, 140), (px + TILE - 9, py, 3, TILE))
                        for k in range(4, TILE, 8):
                            pygame.draw.rect(surf, (130, 138, 190), (px + 6, py + k, TILE - 12, 2))
                    elif c == ONEWAY:
                        pygame.draw.rect(surf, (12, 12, 24), (px, py, TILE, 8))
                        pygame.draw.rect(surf, (100, 106, 150), (px, py, TILE, 3))
                        for k in range(2, TILE, 8):
                            pygame.draw.rect(surf, (40, 44, 70), (px + k, py + 3, 3, 5))
        surf = art.fast(surf)
        self._chunks[ci] = surf
        return surf

    def _depth(self, tx, ty):
        """Расстояние (до 3) от твёрдого тайла до ближайшей пустоты."""
        for r in (1, 2):
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    if max(abs(dx), abs(dy)) != r:
                        continue
                    yy = ty + dy
                    if yy >= self.h:
                        continue
                    if self.get(tx + dx, yy) != SOLID:
                        return r
        return 3

    def draw_background(self, surf, cam):
        W, H = surf.get_size()
        surf.blit(art.sky_gradient(W, H), (0, 0))
        far = art.skyline(0, 1600, 520, 11)
        mid = art.skyline(1, 1800, 460, 23)
        for layer, k, yb, y0 in ((far, 0.08, 0.05, 30), (mid, 0.22, 0.12, 150)):
            off = int(cam[0] * k) % layer.get_width()
            y = int(y0 * H / 720) - int(cam[1] * yb)
            x = -off
            while x < W:
                surf.blit(layer, (x, y))
                x += layer.get_width()
        # далёкие прожекторы
        t = self.time
        beam = self._beam_surf(W, H)
        beam.fill((0, 0, 0, 0))
        for i in range(3):
            bx = (i * 520 - cam[0] * 0.15) % (W + 400) - 200
            ang = math.sin(t * 0.25 + i * 2) * 0.35
            pts = [(bx, H), (bx + math.sin(ang - 0.05) * -H * 1.2, 0), (bx + math.sin(ang + 0.05) * -H * 1.2, 0)]
            pygame.draw.polygon(beam, (90, 70, 180, 14), pts)
        surf.blit(beam, (0, 0))

    def _beam_surf(self, W, H):
        key = (W, H)
        if getattr(self, "_beam_key", None) != key:
            self._beam = pygame.Surface((W, H), pygame.SRCALPHA)
            self._beam_key = key
        return self._beam

    def draw(self, surf, cam, lights=True, fog=True):
        W, H = surf.get_size()
        t = self.time
        self.draw_background(surf, cam)
        # тайлы (кэш чанков)
        c0 = max(0, cam[0] // (CHUNK * TILE))
        c1 = (cam[0] + W) // (CHUNK * TILE)
        for ci in range(c0, c1 + 1):
            if ci * CHUNK < self.w:
                surf.blit(self._chunk(ci), (ci * CHUNK * TILE - cam[0], -cam[1]))
        # анимированная жидкость
        tx0, tx1 = max(0, cam[0] // TILE), min(self.w - 1, (cam[0] + W) // TILE + 1)
        ty0, ty1 = max(0, cam[1] // TILE), min(self.h - 1, (cam[1] + H) // TILE + 1)
        frame = int(t * 6) % 16
        hz = art.hazard_tile(frame)
        hz_tiles = []
        for ty in range(ty0, ty1 + 1):
            row = self.grid[ty]
            for tx in range(tx0, tx1 + 1):
                if row[tx] == HAZARD:
                    surf.blit(hz, (tx * TILE - cam[0], ty * TILE - cam[1]))
                    hz_tiles.append((tx, ty))
        view = pygame.Rect(cam[0] - 300, cam[1] - 300, W + 600, H + 600)
        visible = [o for o in self.objects if o.rect.colliderect(view)]
        for layer in (0, 1):
            for o in visible:
                if o.layer == layer:
                    o.draw(surf, cam, t)
        if self.player is not None:
            self.player.draw(surf, cam)
        for o in visible:
            if o.layer == 2:
                o.draw(surf, cam, t)
        self.particles.draw(surf, cam)
        if lights:
            for o in visible:
                o.draw_lights(surf, cam, t)
            for i, (tx, ty) in enumerate(hz_tiles):
                if i % 2 == 0:
                    g = art.glow(40, (30, 140, 170), 0.5)
                    surf.blit(g, (tx * TILE + 16 - 40 - cam[0], ty * TILE + 10 - 40 - cam[1]),
                              special_flags=pygame.BLEND_ADD)
            if self.brightness > 0:
                b = int(40 * self.brightness)
                surf.fill((b // 2, b, int(b * 1.2)), special_flags=pygame.BLEND_ADD)
        if fog:
            f = art.fog_texture(W, H)
            off = int(t * 12 + cam[0] * 0.5) % W
            surf.blit(f, (-off, 0))
            surf.blit(f, (W - off, 0))
            # туман у пола
            band = art.glow_rect(W, 80, (40, 30, 80), 40, 0.6)
            surf.blit(band, (-40, H - 120 - (cam[1] - 48) * 0.3), special_flags=pygame.BLEND_ADD)
