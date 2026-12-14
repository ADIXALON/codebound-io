"""Объекты мира: программируемые механизмы, терминалы и декор."""
import math
import random

import pygame

from . import art
from .block_interpreter import Interpreter, ProgramError, fmt
from .blocks import Block
from .config import PAL, TILE


class WorldObject:
    solid = False
    interactable = False
    layer = 1  # 0 — фон, 1 — механизмы, 2 — передний план

    def __init__(self, world, x, y, w, h):
        self.world = world
        self.x = float(x)
        self.y = float(y)
        self.w = w
        self.h = h
        self.last_delta = (0, 0)

    @property
    def rect(self):
        return pygame.Rect(int(round(self.x)), int(round(self.y)), self.w, self.h)

    def collision_rect(self):
        return self.rect if self.solid else None

    def update(self, dt):
        pass

    def draw(self, surf, cam, t):
        pass

    def draw_lights(self, surf, cam, t):
        pass

    def on_screen(self, cam, margin=200):
        r = self.rect
        return (r.right > cam[0] - margin and r.left < cam[0] + surf_w() + margin
                and r.bottom > cam[1] - margin and r.top < cam[1] + surf_h() + margin)


_VIEW = [1280, 720]


def set_view(w, h):
    _VIEW[0], _VIEW[1] = w, h


def surf_w():
    return _VIEW[0]


def surf_h():
    return _VIEW[1]


def add_glow(surf, cam, x, y, radius, color, intensity=1.0):
    g = art.glow(radius, color, intensity)
    surf.blit(g, (int(x - radius - cam[0]), int(y - radius - cam[1])), special_flags=pygame.BLEND_ADD)


# ==========================================================================
# Терминал: связывает редактор блоков, интерпретатор и устройства
# ==========================================================================
class Terminal(WorldObject):
    interactable = True

    def __init__(self, world, tx, ty, spec):
        super().__init__(world, tx * TILE, ty * TILE - 12, 32, 44)
        self.spec = spec
        self.id = spec["id"]
        self.title = spec["title"]
        self.roots = []
        self.vars = dict(spec.get("vars", {}))
        self.console = []
        self.status = "idle"
        self.interp = Interpreter(self)
        self.used = False
        self.solved = False
        self.errors_fixed = 0
        self.had_error = False
        preset = spec.get("preset")
        if preset:
            self.roots = preset()

    # ---- программа
    def all_blocks(self):
        for r in self.roots:
            yield from r.walk()

    def block_count(self):
        return sum(1 for _ in self.all_blocks())

    def run(self):
        limit = self.spec.get("limit")
        if limit and self.block_count() > limit:
            self.interp.error = (f"Память терминала переполнена: {self.block_count()} блоков из {limit}. "
                                 "Упрости программу — например, с помощью «Моих блоков» или циклов.", None)
            self.status = "error"
            self.world.audio.play("error")
            return False
        hook = self.spec.get("on_run")
        if hook:
            hook(self)
        ok = self.interp.start(self.roots)
        if not ok:
            self.status = "error"
            self.world.audio.play("error")
        return ok

    def stop(self):
        self.interp.stop()
        hook = self.spec.get("on_stop")
        if hook:
            hook(self)

    def reset(self):
        self.interp.stop(silent=True)
        self.interp.error = None
        self.vars = dict(self.spec.get("vars", {}))
        self.status = "idle"
        hook = self.spec.get("on_reset")
        if hook:
            hook(self)
        self.log("Сброс: устройства возвращены в исходное состояние.")

    def reset_program(self):
        """Вернуть заготовку (или очистить)."""
        preset = self.spec.get("preset")
        self.roots = preset() if preset else []

    # ---- API контекста для интерпретатора
    def action(self, btype, args, block):
        fn = self.spec.get("actions", {}).get(btype)
        if fn is None:
            raise ProgramError("Этот блок не подключён к данному терминалу.", block)
        return fn(self, args, block)

    def sense(self, btype, args, block):
        fn = self.spec.get("sensors", {}).get(btype)
        if fn is None:
            raise ProgramError("Этот датчик недоступен на данном терминале.", block)
        return fn(self, args, block)

    def get_var(self, name, block):
        if name not in self.vars:
            raise ProgramError(f"Переменная «{name}» не существует.", block)
        return float(self.vars[name])

    def set_var(self, name, value, block):
        if name not in self.vars:
            raise ProgramError(f"Переменная «{name}» не существует.", block)
        old = float(self.vars[name])
        hook = self.spec.get("on_set_var")
        if hook:
            hook(self, name, old, float(value), block)
        self.vars[name] = float(value)

    def log(self, msg):
        self.console.append(msg)
        self.console = self.console[-60:]

    def on_program_start(self):
        self.status = "running"
        self.used = True
        self.log("▶ Программа запущена.")

    def on_program_stop(self):
        self.status = "idle"
        self.log("■ Программа остановлена.")

    def on_program_finish(self):
        self.status = "done"
        self.log("Программа выполнена до конца.")

    def on_program_error(self, msg):
        self.status = "error"
        self.had_error = True
        self.log("ОШИБКА: " + msg)
        self.world.audio.play("error")
        hook = self.spec.get("on_error")
        if hook:
            hook(self, msg)

    # ---- мир
    def update(self, dt):
        self.interp.update(dt)

    def draw(self, surf, cam, t):
        img = art.terminal_sprite(self.status != "error")
        surf.blit(img, (self.x - cam[0], self.y - cam[1]))
        # строка состояния на экране
        col = {"idle": PAL["neon_cyan"], "running": PAL["neon_green"], "done": PAL["neon_blue"],
               "error": PAL["neon_red"]}[self.status]
        if self.status == "running" and int(t * 6) % 2:
            col = art.shade(col, 0.6)
        pygame.draw.rect(surf, col, (self.x + 4 - cam[0], self.y + 14 - cam[1], 24, 2))

    def draw_lights(self, surf, cam, t):
        col = {"idle": PAL["neon_cyan"], "running": PAL["neon_green"], "done": PAL["neon_blue"],
               "error": PAL["neon_red"]}[self.status]
        k = 0.75 + 0.25 * math.sin(t * 3 + self.x)
        add_glow(surf, cam, self.x + 16, self.y + 8, 44, col, 0.7 * k)


# ==========================================================================
# Мост
# ==========================================================================
class Bridge(WorldObject):
    solid = True

    def __init__(self, world, tx, ty, length):
        super().__init__(world, tx * TILE, ty * TILE, length * TILE, 16)
        self.length = length
        self.ext = 0.0        # 0..1
        self.target = 0.0
        self.powered = False
        self.speed = 0.7

    def collision_rect(self):
        w = int(self.w * self.ext)
        if w < 4:
            return None
        return pygame.Rect(int(self.x), int(self.y), w, self.h)

    @property
    def busy(self):
        return abs(self.ext - self.target) > 1e-3

    def extend(self):
        self.target = 1.0
        self.world.audio.play("bridge", 0.8)

    def retract(self):
        self.target = 0.0
        self.world.audio.play("bridge", 0.8)

    def update(self, dt):
        if self.ext < self.target:
            self.ext = min(self.target, self.ext + self.speed * dt)
        elif self.ext > self.target:
            self.ext = max(self.target, self.ext - self.speed * dt)

    def draw(self, surf, cam, t):
        img = art.platform_sprite(self.length, "bridge")
        w = int(self.w * self.ext)
        if w > 0:
            surf.blit(img, (self.x - cam[0], self.y - cam[1]), (0, 0, w, img.get_height()))
            # опорная тележка
            pygame.draw.rect(surf, (30, 30, 52), (self.x + w - 6 - cam[0], self.y + 14 - cam[1], 6, 6))
        # база моста
        base = pygame.Rect(self.x - 20 - cam[0], self.y - 6 - cam[1], 20, 28)
        pygame.draw.rect(surf, (20, 20, 36), base)
        pygame.draw.rect(surf, (60, 64, 100), base, 2)
        led = PAL["neon_green"] if self.powered else PAL["neon_red"]
        pygame.draw.rect(surf, led, (base.x + 7, base.y + 5, 6, 4))

    def draw_lights(self, surf, cam, t):
        if self.powered:
            add_glow(surf, cam, self.x - 10, self.y + 2, 30, PAL["neon_green"], 0.5)
        if self.ext > 0.02:
            w = self.w * self.ext
            col = PAL["neon_blue"] if self.powered else PAL["neon_violet"]
            for k in range(int(w // 48) + 1):
                add_glow(surf, cam, self.x + k * 48 + 16, self.y + 8, 30, col, 0.35)


# ==========================================================================
# Движущаяся платформа
# ==========================================================================
class MovingPlatform(WorldObject):
    solid = True

    def __init__(self, world, tx, ty, w_tiles, bounds, broken=True):
        super().__init__(world, tx * TILE, ty * TILE, w_tiles * TILE, 16)
        self.w_tiles = w_tiles
        self.home = (self.x, self.y)
        self.bounds = bounds  # (min_tx, max_tx, min_ty, max_ty) для левого верхнего угла
        self.tx_target = self.x
        self.ty_target = self.y
        self.speed = 120.0
        self.broken = broken
        self.broken_t = 0.0
        self.auto_patrol = False
        self.patrol_dir = 1
        self.moving_sound = False

    @property
    def busy(self):
        return abs(self.x - self.tx_target) > 0.5 or abs(self.y - self.ty_target) > 0.5

    def command_move(self, dx_tiles, dy_tiles):
        self.broken = False
        self.auto_patrol = False
        mnx, mxx, mny, mxy = self.bounds
        cur_tx = round(self.tx_target / TILE)
        cur_ty = round(self.ty_target / TILE)
        ntx = cur_tx + dx_tiles
        nty = cur_ty + dy_tiles
        clamped = False
        if ntx < mnx or ntx > mxx or nty < mny or nty > mxy:
            clamped = True
        ntx = max(mnx, min(mxx, ntx))
        nty = max(mny, min(mxy, nty))
        self.tx_target = ntx * TILE
        self.ty_target = nty * TILE
        if self.busy:
            self.world.audio.play("servo", 0.6)
        return clamped

    def reset(self):
        self.x, self.y = self.home
        self.tx_target, self.ty_target = self.home
        self.broken = True
        self.auto_patrol = False

    def update(self, dt):
        ox, oy = self.x, self.y
        if self.broken:
            # неисправность: платформа беспорядочно дёргается на месте
            self.broken_t += dt
            self.y = self.home[1] + math.sin(self.broken_t * 7) * 10 + math.sin(self.broken_t * 23) * 3
            self.x = self.home[0] + math.sin(self.broken_t * 1.3) * 6
            self.tx_target, self.ty_target = self.home
        elif self.auto_patrol:
            mnx, mxx = self.bounds[0] * TILE, self.bounds[1] * TILE
            self.x += self.patrol_dir * self.speed * 0.8 * dt
            if self.x >= mxx:
                self.x = mxx
                self.patrol_dir = -1
            elif self.x <= mnx:
                self.x = mnx
                self.patrol_dir = 1
            self.tx_target, self.ty_target = self.x, self.y
        else:
            for attr, tgt in (("x", self.tx_target), ("y", self.ty_target)):
                cur = getattr(self, attr)
                d = tgt - cur
                step = self.speed * dt
                if abs(d) <= step:
                    setattr(self, attr, tgt)
                else:
                    setattr(self, attr, cur + step * (1 if d > 0 else -1))
        self.last_delta = (self.x - ox, self.y - oy)
        moving = (abs(self.last_delta[0]) + abs(self.last_delta[1])) > 0.05 and not self.broken
        if moving and not self.moving_sound:
            self.world.audio.start_loop(("motor", id(self)), "motor_loop", 0.35)
            self.moving_sound = True
        elif not moving and self.moving_sound:
            self.world.audio.stop_loop(("motor", id(self)))
            self.moving_sound = False

    def draw(self, surf, cam, t):
        img = art.platform_sprite(self.w_tiles)
        surf.blit(img, (self.x - cam[0], self.y - cam[1]))
        # подвесы-рельсы
        cx = self.x + self.w / 2 - cam[0]
        pygame.draw.line(surf, (40, 40, 66), (cx - 20, self.y - cam[1]), (cx - 20, self.y - 20 - cam[1]), 2)
        pygame.draw.line(surf, (40, 40, 66), (cx + 20, self.y - cam[1]), (cx + 20, self.y - 20 - cam[1]), 2)
        if self.broken and int(t * 8) % 3 == 0:
            for _ in range(2):
                sx = self.x + random.randint(0, self.w) - cam[0]
                pygame.draw.line(surf, (255, 230, 120), (sx, self.y + 16 - cam[1]),
                                 (sx + random.randint(-6, 6), self.y + 24 - cam[1]), 1)

    def draw_lights(self, surf, cam, t):
        col = PAL["neon_red"] if self.broken else PAL["neon_blue"]
        add_glow(surf, cam, self.x + self.w / 2, self.y + 12, self.w * 0.7, col, 0.45)


# ==========================================================================
# Двери
# ==========================================================================
class Door(WorldObject):
    solid = True

    def __init__(self, world, tx, ty, h_tiles, kind="sealed", label=""):
        super().__init__(world, tx * TILE, ty * TILE, TILE, h_tiles * TILE)
        self.h_tiles = h_tiles
        self.kind = kind
        self.label = label
        self.open_amt = 0.0
        self.target = 0.0
        self.locked = kind == "secure"
        self.power_checked = False
        self.alarm_t = 0.0

    @property
    def is_open(self):
        return self.target > 0.5

    @property
    def busy(self):
        return abs(self.open_amt - self.target) > 1e-3

    def collision_rect(self):
        visible = int(self.h * (1 - self.open_amt))
        if visible < 6:
            return None
        return pygame.Rect(int(self.x) + 6, int(self.y), self.w - 12, visible)

    def open(self, sound=True):
        if self.target < 1:
            self.target = 1.0
            if sound:
                self.world.audio.play("door_open", 0.8)

    def close(self, sound=True):
        if self.target > 0:
            self.target = 0.0
            if sound:
                self.world.audio.play("door_close", 0.8)

    def set_open_instant(self, v):
        self.open_amt = self.target = 1.0 if v else 0.0

    def update(self, dt):
        sp = 1.6
        if self.open_amt < self.target:
            self.open_amt = min(self.target, self.open_amt + sp * dt)
        elif self.open_amt > self.target:
            # не закрываемся, если внутри стоит Марвин
            p = self.world.player
            nxt = max(self.target, self.open_amt - sp * dt)
            vis = pygame.Rect(int(self.x) + 6, int(self.y), self.w - 12, int(self.h * (1 - nxt)))
            if p is not None and vis.colliderect(p.rect):
                return
            self.open_amt = nxt
        self.alarm_t = max(0.0, self.alarm_t - dt)

    def draw(self, surf, cam, t):
        img = art.door_sprite(self.h_tiles, "sealed" if self.kind in ("sealed", "secure") else "auto")
        vis = int(self.h * (1 - self.open_amt))
        # рама
        fx, fy = self.x - cam[0], self.y - cam[1]
        for px in (fx - 6, fx + self.w - 2):
            pygame.draw.rect(surf, (18, 18, 34), (px, fy - 8, 8, self.h + 8))
            pygame.draw.rect(surf, (60, 64, 100), (px, fy - 8, 8, self.h + 8), 1)
        pygame.draw.rect(surf, (18, 18, 34), (fx - 6, fy - 10, self.w + 12, 8))
        pygame.draw.rect(surf, (60, 64, 100), (fx - 6, fy - 10, self.w + 12, 8), 1)
        if vis > 0:
            surf.blit(img, (self.x - cam[0], self.y - cam[1]), (0, self.h - vis, self.w, vis))
        led = PAL["neon_green"] if self.is_open else (PAL["neon_amber"] if self.kind == "secure" and not self.locked
                                                      else PAL["neon_red"])
        pygame.draw.rect(surf, led, (self.x + 12 - cam[0], self.y - 6 - cam[1], 8, 4))
        if self.kind == "secure" and self.locked:
            pygame.draw.rect(surf, (200, 150, 50), (self.x + 10 - cam[0], self.y + self.h // 2 - cam[1], 12, 10), 2)

    def draw_lights(self, surf, cam, t):
        col = PAL["neon_green"] if self.is_open else PAL["neon_red"]
        if self.alarm_t > 0 and int(t * 8) % 2:
            col = PAL["neon_red"]
            add_glow(surf, cam, self.x + 16, self.y + self.h / 2, 120, col, 0.8)
        add_glow(surf, cam, self.x + 16, self.y - 4, 34, col, 0.8)


# ==========================================================================
# Лазер
# ==========================================================================
class Laser(WorldObject):
    def __init__(self, world, tx, ty_top, ty_bottom, name="лазер"):
        super().__init__(world, tx * TILE + 12, ty_top * TILE, 8, (ty_bottom - ty_top + 1) * TILE)
        self.on = True
        self.name = name
        self.off_since = 0.0
        self.forced = 0.0

    def set(self, on, sound=True):
        if on != self.on:
            self.on = on
            if sound:
                self.world.audio.play("laser_on" if on else "laser_off", 0.6)

    def update(self, dt):
        if not self.on:
            self.off_since += dt
        else:
            self.off_since = 0.0
        p = self.world.player
        if self.on and p is not None and p.hurt_t <= 0:
            beam = pygame.Rect(int(self.x) + 1, int(self.y) + 8, 6, self.h - 16)
            if beam.colliderect(p.rect):
                p.hurt()
                self.world.on_player_hurt("laser")

    def draw(self, surf, cam, t):
        em = art.laser_emitter()
        cx = self.x + 4 - cam[0]
        surf.blit(em, (cx - 10, self.y - cam[1]))
        surf.blit(pygame.transform.flip(em, False, True), (cx - 10, self.y + self.h - 12 - cam[1]))
        if self.on:
            flick = 0.7 + 0.3 * math.sin(t * 40 + self.x)
            top = self.y + 10 - cam[1]
            bot = self.y + self.h - 10 - cam[1]
            pygame.draw.line(surf, art.shade(PAL["neon_red"], flick), (cx, top), (cx, bot), 5)
            pygame.draw.line(surf, (255, 220, 230), (cx, top), (cx, bot), 1)

    def draw_lights(self, surf, cam, t):
        if self.on:
            for k in range(0, self.h, 72):
                add_glow(surf, cam, self.x + 4, self.y + k + 30, 34, PAL["neon_red"], 0.5)
        else:
            add_glow(surf, cam, self.x + 4, self.y + 6, 14, PAL["neon_green"], 0.6)


# ==========================================================================
# Датчик движения
# ==========================================================================
class MotionSensor(WorldObject):
    def __init__(self, world, tx, ty, zone, name="датчик"):
        super().__init__(world, tx * TILE + 4, ty * TILE, 24, 16)
        zx0, zy0, zx1, zy1 = zone
        self.zone = pygame.Rect(zx0 * TILE, zy0 * TILE, (zx1 - zx0 + 1) * TILE, (zy1 - zy0 + 1) * TILE)
        self.name = name
        self.active = False

    def update(self, dt):
        p = self.world.player
        self.active = bool(p is not None and p.hurt_t <= 0 and self.zone.colliderect(p.rect))

    def draw(self, surf, cam, t):
        surf.blit(art.sensor_sprite(self.active), (self.x - cam[0], self.y - cam[1]))
        # конус обзора
        z = self.zone.move(-cam[0], -cam[1])
        key = "_zone_on" if self.active else "_zone_off"
        s = getattr(self, key, None)
        if s is None:
            s = pygame.Surface((z.w, z.h), pygame.SRCALPHA)
            col = (255, 60, 90, 26) if self.active else (90, 140, 255, 14)
            s.fill(col)
            for x in range(0, z.w, 6):
                s.fill((col[0], col[1], col[2], col[3] + 10), (x, z.h - 3, 3, 3))
            s = art.fast(s)
            setattr(self, key, s)
        surf.blit(s, z.topleft)

    def draw_lights(self, surf, cam, t):
        col = PAL["neon_red"] if self.active else PAL["neon_blue"]
        add_glow(surf, cam, self.x + 12, self.y + 12, 26, col, 0.6)


# ==========================================================================
# Генератор и батарея
# ==========================================================================
class Generator(WorldObject):
    def __init__(self, world, tx, ty, mode="pulse"):
        super().__init__(world, tx * TILE, ty * TILE - 16, 80, 80)
        self.mode = mode
        self.on = False
        self.power = 0.0
        self.temp = 20.0
        self.charge = 0.0
        self.overheat_t = 0.0
        self.anim = 0.0
        self.flash = 0.0
        self.drain = 0.0

    def pulse(self):
        self.charge = min(100.0, self.charge + 20.0)
        self.flash = 0.4
        self.world.audio.play("pulse", 0.8)
        self.world.camera_shake(2, 0.15)

    def set_on(self, on):
        if on and self.overheat_t > 0:
            return False
        if on != self.on:
            self.on = on
            self.world.audio.play("power_up" if on else "power_down", 0.6)
        return True

    def trip(self):
        self.on = False
        self.overheat_t = 4.0
        self.world.audio.play("alarm", 0.6)
        self.world.camera_shake(4, 0.4)

    def update(self, dt):
        self.anim += dt * (8 if self.on else 0)
        self.flash = max(0.0, self.flash - dt)
        if self.mode == "power":
            target_t = 20 + (self.power * 0.9 if self.on else 0)
            self.temp += (target_t - self.temp) * min(1.0, dt * 0.9)
            if self.overheat_t > 0:
                self.overheat_t -= dt
            if self.on and self.temp > 92:
                self.trip()
                self.world.on_device_message("Генератор перегрелся и отключился! Мощность выше 80 — опасно.")
            if self.on and self.overheat_t <= 0:
                self.charge = min(100.0, self.charge + self.power / 6.0 * dt)
            else:
                self.charge = max(0.0, self.charge - 1.5 * dt)
            self.charge = max(0.0, self.charge - self.drain * dt)

    def draw(self, surf, cam, t):
        on_vis = self.on or (self.mode == "pulse" and self.charge >= 100)
        img = art.generator_sprite(on_vis, int(self.anim))
        surf.blit(img, (self.x - cam[0], self.y - cam[1]))
        # шкала заряда
        bar = pygame.Rect(self.x + 6 - cam[0], self.y - 12 - cam[1], 68, 6)
        pygame.draw.rect(surf, (14, 14, 26), bar)
        fill = bar.inflate(-2, -2)
        fill.w = int(fill.w * self.charge / 100)
        pygame.draw.rect(surf, art.mixc(PAL["neon_red"], PAL["neon_green"], self.charge / 100), fill)
        if self.mode == "power" and self.overheat_t > 0 and int(t * 6) % 2:
            f = art.font("ui", 12)
            surf.blit(f.render("ПЕРЕГРЕВ", True, PAL["neon_red"]), (self.x + 8 - cam[0], self.y - 30 - cam[1]))

    def draw_lights(self, surf, cam, t):
        on_vis = self.on or (self.mode == "pulse" and self.charge >= 100)
        k = 0.5 + 0.5 * self.charge / 100
        col = PAL["neon_amber"] if on_vis else (120, 60, 40)
        add_glow(surf, cam, self.x + 40, self.y + 44, 70 + 30 * k, col, 0.35 + 0.4 * k + self.flash)
        if self.overheat_t > 0:
            add_glow(surf, cam, self.x + 40, self.y + 40, 90, PAL["neon_red"], 0.5)


class Battery(WorldObject):
    def __init__(self, world, tx, ty, gen):
        super().__init__(world, tx * TILE, ty * TILE - 24, 28, 56)
        self.gen = gen

    def draw(self, surf, cam, t):
        surf.blit(art.battery_sprite(self.gen.charge), (self.x - cam[0], self.y - cam[1]))
        f = art.font("ui", 12)
        txt = f.render(f"{int(self.gen.charge)}%", True, PAL["text"])
        surf.blit(txt, (self.x + 14 - txt.get_width() // 2 - cam[0], self.y - 18 - cam[1]))

    def draw_lights(self, surf, cam, t):
        col = art.mixc(PAL["neon_red"], PAL["neon_green"], self.gen.charge / 100)
        add_glow(surf, cam, self.x + 14, self.y + 30, 34, col, 0.5)


# ==========================================================================
# Лифт
# ==========================================================================
class Elevator(WorldObject):
    solid = True

    def __init__(self, world, tx, ty_bottom, ty_top, w_tiles=3):
        super().__init__(world, tx * TILE, ty_bottom * TILE, w_tiles * TILE, 16)
        self.w_tiles = w_tiles
        self.y_bottom = ty_bottom * TILE
        self.y_top = ty_top * TILE
        self.target = self.y_bottom
        self.speed = 110.0
        self.fail_t = 0.0
        self.requirement = None  # функция -> (ok, сообщение)
        self.sound = False

    @property
    def busy(self):
        return abs(self.y - self.target) > 0.5 or self.fail_t > 0

    @property
    def at_top(self):
        return abs(self.y - self.y_top) < 1

    def ground_rider(self, p):
        return p is not None and p.ride is self

    def go_up(self):
        if self.requirement is not None:
            ok, msg = self.requirement()
            if not ok:
                self.fail_t = 1.6
                self.world.audio.play("power_down", 0.7)
                return False, msg
        self.target = self.y_top
        self.world.audio.play("servo", 0.7)
        return True, ""

    def go_down(self):
        self.target = self.y_bottom
        self.world.audio.play("servo", 0.7)

    def update(self, dt):
        oy = self.y
        if self.fail_t > 0:
            # не хватает энергии: лифт дёргается вверх и съезжает обратно
            self.fail_t -= dt
            ph = 1.6 - self.fail_t
            lift = math.sin(min(1.0, ph / 1.6) * math.pi) * 40
            self.y = self.target - lift
            if self.fail_t <= 0:
                self.y = self.target
        else:
            d = self.target - self.y
            step = self.speed * dt
            self.y = self.target if abs(d) <= step else self.y + step * (1 if d > 0 else -1)
        self.last_delta = (0, self.y - oy)
        moving = abs(self.last_delta[1]) > 0.05
        if moving and not self.sound:
            self.world.audio.start_loop(("elev", id(self)), "motor_loop", 0.4)
            self.sound = True
        elif not moving and self.sound:
            self.world.audio.stop_loop(("elev", id(self)))
            self.sound = False

    def draw(self, surf, cam, t):
        # шахта: направляющие
        for gx in (self.x - 4, self.x + self.w):
            pygame.draw.rect(surf, (24, 24, 44), (gx - cam[0], self.y_top - 40 - cam[1], 4,
                                                   self.y_bottom - self.y_top + 60))
        # трос
        pygame.draw.line(surf, (60, 60, 90), (self.x + self.w / 2 - cam[0], self.y_top - 60 - cam[1]),
                         (self.x + self.w / 2 - cam[0], self.y - cam[1]), 2)
        img = art.platform_sprite(self.w_tiles)
        surf.blit(img, (self.x - cam[0], self.y - cam[1]))
        pygame.draw.rect(surf, (40, 42, 70), (self.x - cam[0], self.y + 16 - cam[1], self.w, 10))

    def draw_lights(self, surf, cam, t):
        col = PAL["neon_red"] if self.fail_t > 0 else PAL["neon_cyan"]
        add_glow(surf, cam, self.x + self.w / 2, self.y + 10, 50, col, 0.5)


# ==========================================================================
# Центральное ядро
# ==========================================================================
class Core(WorldObject):
    def __init__(self, world, tx, ty):
        super().__init__(world, tx * TILE, ty * TILE, 128, 160)
        self.state = "off"
        self.synced = []
        self.anim = 0.0
        self.boost = 0.0

    def update(self, dt):
        self.anim += dt * (10 if self.state == "on" else 4)
        if self.state == "on":
            self.boost = min(1.0, self.boost + dt * 0.4)

    def draw(self, surf, cam, t):
        surf.blit(art.core_sprite(self.state, int(self.anim)), (self.x - cam[0], self.y - cam[1]))
        f = art.font("ui", 12)
        for i in range(4):
            on = (i + 1) in self.synced
            r = pygame.Rect(self.x + 18 + i * 24 - cam[0], self.y + 168 - cam[1], 18, 8)
            pygame.draw.rect(surf, PAL["neon_violet"] if on else (40, 30, 60), r)
            surf.blit(f.render(str(i + 1), True, PAL["text_dim"]), (r.x + 5, r.y + 10))

    def draw_lights(self, surf, cam, t):
        if self.state == "off":
            add_glow(surf, cam, self.x + 64, self.y + 80, 60, (80, 40, 120), 0.4)
        elif self.state == "sync":
            add_glow(surf, cam, self.x + 64, self.y + 80, 110, PAL["neon_violet"], 0.6 + 0.2 * math.sin(t * 4))
        else:
            add_glow(surf, cam, self.x + 64, self.y + 80, 180 + 60 * self.boost, PAL["neon_cyan"], 0.9)


# ==========================================================================
# Декор
# ==========================================================================
class Rack(WorldObject):
    layer = 0

    def __init__(self, world, tx, ty, seed=0):
        super().__init__(world, tx * TILE, ty * TILE - 32, 32, 64)
        self.seed = seed + tx * 7 + ty
        self.lights = art.rack_lights(self.seed)

    def draw(self, surf, cam, t):
        surf.blit(art.server_rack(self.seed), (self.x - cam[0], self.y - cam[1]))
        for lx, ly, c, f, ph in self.lights:
            if math.sin(t * f + ph) > -0.2:
                surf.fill(c, (self.x + lx - cam[0], self.y + ly - cam[1], 2, 2))

    def draw_lights(self, surf, cam, t):
        add_glow(surf, cam, self.x + 20, self.y + 30, 26, (40, 80, 120), 0.5)


class NeonSign(WorldObject):
    layer = 0

    def __init__(self, world, tx, ty, text, color, size=12, flicker=0.0, kind="title"):
        img = art.neon_text(text, size, color, kind)
        super().__init__(world, tx * TILE, ty * TILE, img.get_width(), img.get_height())
        self.text = text
        self.color = color
        self.size = size
        self.flicker = flicker
        self.kind = kind
        self.img = img
        self.dim = img.copy()
        self.dim.set_alpha(70)
        self.seed = random.random() * 10

    def lit(self, t):
        if self.flicker <= 0:
            return True
        v = math.sin(t * 13 + self.seed) + math.sin(t * 2.7 + self.seed * 3)
        return v > -1.6 + self.flicker * 1.2 or int(t * 30) % 17 == 0

    def draw(self, surf, cam, t):
        surf.blit(self.img if self.lit(t) else self.dim, (self.x - cam[0], self.y - cam[1]))

    def draw_lights(self, surf, cam, t):
        if self.lit(t):
            add_glow(surf, cam, self.x + self.w / 2, self.y + self.h / 2, max(40, self.w * 0.55), self.color, 0.35)


class Lamp(WorldObject):
    layer = 0

    def __init__(self, world, tx, ty, color=None, flicker=False, radius=110):
        super().__init__(world, tx * TILE + 8, ty * TILE, 16, 8)
        self.color = color or PAL["neon_blue"]
        self.flicker = flicker
        self.radius = radius
        self.seed = random.random() * 10

    def intensity(self, t):
        if not self.flicker:
            return 1.0
        v = math.sin(t * 17 + self.seed) * math.sin(t * 3.1 + self.seed)
        return 0.15 if v > 0.7 else 1.0

    def draw(self, surf, cam, t):
        pygame.draw.rect(surf, (20, 20, 36), (self.x - cam[0], self.y - cam[1], 16, 5))
        k = self.intensity(t)
        c = art.shade(self.color, 0.5 + 0.5 * k)
        pygame.draw.rect(surf, c, (self.x + 2 - cam[0], self.y + 5 - cam[1], 12, 2))

    def draw_lights(self, surf, cam, t):
        k = self.intensity(t)
        add_glow(surf, cam, self.x + 8, self.y + 6, 20, (230, 240, 255), 0.6 * k)
        add_glow(surf, cam, self.x + 8, self.y + 50, self.radius, self.color, 0.32 * k)


class Fan(WorldObject):
    layer = 0

    def __init__(self, world, tx, ty, speed=8):
        super().__init__(world, tx * TILE, ty * TILE, 32, 32)
        self.speed = speed

    def draw(self, surf, cam, t):
        surf.blit(art.fan(int(t * self.speed)), (self.x - cam[0], self.y - cam[1]))


class Sprite(WorldObject):
    """Статичная картинка декора (трубы, кабели, ящики, мониторы)."""
    layer = 0

    def __init__(self, world, x, y, img, glow_color=None):
        super().__init__(world, x, y, img.get_width(), img.get_height())
        self.img = img
        self.glow_color = glow_color

    def draw(self, surf, cam, t):
        surf.blit(self.img, (self.x - cam[0], self.y - cam[1]))


class Monitor(WorldObject):
    layer = 0

    def __init__(self, world, tx, ty, broken=False):
        super().__init__(world, tx * TILE, ty * TILE + 4, 32, 28)
        self.broken = broken
        self.seed = random.randint(0, 999)

    def draw(self, surf, cam, t):
        surf.blit(art.monitor(0), (self.x - cam[0], self.y - cam[1]))
        sx, sy = self.x + 4 - cam[0], self.y + 4 - cam[1]
        if self.broken:
            if int(t * 10 + self.seed) % 7 < 2:
                for k in range(3):
                    surf.fill((80, 90, 140), (sx + random.randint(0, 20), sy + random.randint(0, 12), 4, 1))
        else:
            off = int(t * 4 + self.seed)
            for k in range(4):
                w = 6 + (off + k * 5) % 16
                surf.fill(PAL["neon_cyan"] if k != (off % 4) else PAL["neon_violet"], (sx + 1, sy + 1 + k * 4, w, 2))

    def draw_lights(self, surf, cam, t):
        if not self.broken:
            add_glow(surf, cam, self.x + 16, self.y + 12, 26, PAL["neon_cyan"], 0.4)


class Sparks(WorldObject):
    """Оборванный кабель, периодически искрит."""
    layer = 2

    def __init__(self, world, tx, ty):
        super().__init__(world, tx * TILE + 16, ty * TILE, 4, 4)
        self.cool = random.uniform(1, 3)

    def update(self, dt):
        self.cool -= dt
        if self.cool <= 0:
            self.cool = random.uniform(1.5, 4.0)
            for _ in range(10):
                self.world.particles.spawn(self.x, self.y, random.uniform(-80, 80), random.uniform(-120, 10),
                                           random.uniform(0.3, 0.7), (255, 220, 120), 2, grav=500)

    def draw(self, surf, cam, t):
        pygame.draw.line(surf, (20, 20, 30), (self.x - cam[0], self.y - 30 - cam[1]), (self.x - cam[0], self.y - cam[1]), 2)


class Steam(WorldObject):
    layer = 2

    def __init__(self, world, tx, ty):
        super().__init__(world, tx * TILE + 16, ty * TILE + 30, 4, 4)
        self.acc = 0.0

    def update(self, dt):
        self.acc += dt
        while self.acc > 0.08:
            self.acc -= 0.08
            self.world.particles.spawn(self.x + random.uniform(-6, 6), self.y, random.uniform(-10, 10),
                                       random.uniform(-60, -30), random.uniform(1.0, 2.0), (120, 110, 170), 6,
                                       grav=-10, fade=True)


class Particles:
    def __init__(self):
        self.items = []

    def spawn(self, x, y, vx, vy, life, color, size, grav=0, fade=False):
        if len(self.items) < 600:
            self.items.append([x, y, vx, vy, life, life, color, size, grav, fade])

    def burst(self, x, y, n, color, speed=160, life=0.8, size=2):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            s = random.uniform(speed * 0.3, speed)
            self.spawn(x, y, math.cos(a) * s, math.sin(a) * s, random.uniform(life * 0.5, life), color, size, 300)

    def update(self, dt):
        keep = []
        for p in self.items:
            p[4] -= dt
            if p[4] > 0:
                p[0] += p[2] * dt
                p[1] += p[3] * dt
                p[3] += p[8] * dt
                keep.append(p)
        self.items = keep

    def draw(self, surf, cam):
        for x, y, vx, vy, life, mx, col, size, g, fade in self.items:
            k = life / mx
            if fade:
                s = pygame.Surface((size * 2, size * 2), pygame.SRCALPHA)
                pygame.draw.circle(s, (*col, int(50 * k)), (size, size), size)
                surf.blit(s, (x - size - cam[0], y - size - cam[1]))
            else:
                c = art.shade(col, 0.4 + 0.6 * k)
                surf.fill(c, (int(x - cam[0]), int(y - cam[1]), size, size))


def blocks_from(dicts):
    return [b for b in (Block.from_dict(d) for d in dicts) if b is not None]


__all__ = ["Terminal", "Bridge", "MovingPlatform", "Door", "Laser", "MotionSensor", "Generator",
           "Battery", "Elevator", "Core", "Rack", "NeonSign", "Lamp", "Fan", "Sprite", "Monitor",
           "Sparks", "Steam", "Particles", "ProgramError", "fmt", "add_glow", "set_view"]
