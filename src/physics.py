"""Простая и надёжная AABB-физика: столкновения с тайлами и динамическими телами."""
import math

import pygame

from .config import TILE


def tiles_in_rect(rect):
    x0 = int(math.floor(rect.left / TILE))
    x1 = int(math.floor((rect.right - 1) / TILE))
    y0 = int(math.floor(rect.top / TILE))
    y1 = int(math.floor((rect.bottom - 1) / TILE))
    for ty in range(y0, y1 + 1):
        for tx in range(x0, x1 + 1):
            yield tx, ty


def solid_rects_near(world, rect):
    """Все твёрдые прямоугольники (тайлы и объекты), пересекающие rect."""
    out = []
    for tx, ty in tiles_in_rect(rect):
        if world.is_solid(tx, ty):
            out.append(pygame.Rect(tx * TILE, ty * TILE, TILE, TILE))
    for obj in world.solid_objects():
        r = obj.collision_rect()
        if r is not None and r.colliderect(rect):
            out.append(r)
    return out


class Body:
    """Тело с плавающей позицией и прямоугольником столкновений."""

    def __init__(self, x, y, w, h):
        self.x = float(x)
        self.y = float(y)
        self.w = w
        self.h = h
        self.vx = 0.0
        self.vy = 0.0
        self.on_ground = False
        self.hit_ceiling = False
        self.hit_wall = 0

    @property
    def rect(self):
        return pygame.Rect(int(round(self.x)), int(round(self.y)), self.w, self.h)

    def move(self, world, dx, dy, one_way_ok=True, drop=False):
        self.on_ground = False
        self.hit_ceiling = False
        self.hit_wall = 0
        # --- по горизонтали (шагами, чтобы не проскакивать сквозь тонкие объекты)
        steps = max(1, int(abs(dx) // 8) + 1)
        for _ in range(steps):
            self.x += dx / steps
            r = self.rect
            for s in solid_rects_near(world, r):
                if r.colliderect(s):
                    if dx > 0:
                        self.x = s.left - self.w
                        self.hit_wall = 1
                    elif dx < 0:
                        self.x = s.right
                        self.hit_wall = -1
                    self.vx = 0
                    r = self.rect
        # --- по вертикали
        steps = max(1, int(abs(dy) // 8) + 1)
        prev_bottom = self.y + self.h
        for _ in range(steps):
            self.y += dy / steps
            r = self.rect
            for s in solid_rects_near(world, r):
                if r.colliderect(s):
                    if dy > 0:
                        self.y = s.top - self.h
                        self.on_ground = True
                        self.vy = 0
                    elif dy < 0:
                        self.y = s.bottom
                        self.hit_ceiling = True
                        self.vy = 0
                    r = self.rect
            # односторонние платформы (верх лестниц)
            if dy > 0 and one_way_ok and not drop:
                bottom = self.y + self.h
                for tx, ty in tiles_in_rect(pygame.Rect(int(self.x), int(bottom) - 1, self.w, 2)):
                    if world.is_one_way(tx, ty):
                        top = ty * TILE
                        if prev_bottom <= top + 1 and bottom >= top:
                            self.y = top - self.h
                            self.on_ground = True
                            self.vy = 0
        return self

    def ground_probe(self, world):
        """Возвращает динамический объект, на котором стоит тело (или None)."""
        probe = pygame.Rect(int(round(self.x)) + 2, int(round(self.y)) + self.h, self.w - 4, 2)
        for obj in world.solid_objects():
            r = obj.collision_rect()
            if r is not None and r.colliderect(probe):
                return obj
        return None

    def is_supported(self, world):
        probe = pygame.Rect(int(round(self.x)) + 1, int(round(self.y)) + self.h, self.w - 2, 1)
        for s in solid_rects_near(world, probe):
            if s.colliderect(probe):
                return True
        for tx, ty in tiles_in_rect(probe):
            if world.is_one_way(tx, ty) and abs(ty * TILE - (self.y + self.h)) < 2:
                return True
        return False
