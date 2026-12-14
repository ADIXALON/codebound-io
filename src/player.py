"""Марвин — главный герой. Управление, физика, анимации, звуки шагов."""
import math

import pygame

from . import art, config
from .config import TILE
from .physics import Body


class Player:
    W, H = 20, 34

    def __init__(self, x, y, audio):
        self.body = Body(x, y, self.W, self.H)
        self.audio = audio
        self.facing = 1
        self.state = "idle"
        self.anim_t = 0.0
        self.coyote = 0.0
        self.jump_buffer = 0.0
        self.was_ground = True
        self.step_dist = 0.0
        self.climbing = False
        self.interact_t = 0.0
        self.celebrate_t = 0.0
        self.hurt_t = 0.0
        self.frozen = False
        self.respawn_point = (x, y)
        self.ride = None
        self.fall_start_y = y
        self.frames = art.marvin_frames()
        self.landing_squash = 0.0
        self.deaths = 0

    # ------------------------------------------------------------------
    @property
    def rect(self):
        return self.body.rect

    @property
    def center(self):
        r = self.rect
        return r.centerx, r.centery

    def set_respawn(self, x, y):
        self.respawn_point = (x, y)

    def respawn(self):
        self.body.x, self.body.y = self.respawn_point
        self.body.vx = self.body.vy = 0
        self.hurt_t = 0.0
        self.climbing = False

    def hurt(self):
        if self.hurt_t > 0:
            return
        self.hurt_t = 0.8
        self.deaths += 1
        self.audio.play("zap")

    def interact_anim(self):
        self.interact_t = 0.45

    def celebrate(self, t=2.2):
        self.celebrate_t = t

    # ------------------------------------------------------------------
    def update(self, dt, world, ctl):
        """ctl: dict(left,right,up,down,jump_pressed,jump_held)."""
        b = self.body
        if self.hurt_t > 0:
            self.hurt_t -= dt
            b.vx *= 0.8
            if self.hurt_t <= 0:
                self.respawn()
            self._anim(dt)
            return
        if self.frozen:
            ctl = {}
        if self.celebrate_t > 0:
            self.celebrate_t -= dt
        if self.interact_t > 0:
            self.interact_t -= dt

        # --- катание на движущихся объектах
        if self.ride is not None:
            dx, dy = self.ride.last_delta
            if dx or dy:
                b.move(world, dx, 0)
                b.move(world, 0, dy)

        left, right = ctl.get("left"), ctl.get("right")
        up, down = ctl.get("up"), ctl.get("down")
        move = (1 if right else 0) - (1 if left else 0)
        if move:
            self.facing = move

        # --- лестницы
        on_ladder = world.ladder_at_rect(self.rect)
        if on_ladder is not None and (up or (down and not b.on_ground)) and not self.climbing:
            self.climbing = True
            b.x += (on_ladder * TILE + TILE / 2 - (b.x + b.w / 2)) * 0.6
        if self.climbing:
            if on_ladder is None:
                self.climbing = False
            else:
                b.vy = (-150 if up else 0) + (150 if down else 0)
                b.vx = move * 90
                b.move(world, b.vx * dt, b.vy * dt, one_way_ok=not down, drop=down)
                if ctl.get("jump_pressed"):
                    self.climbing = False
                    b.vy = -config.JUMP_VELOCITY * 0.7
                if b.on_ground and down:
                    self.climbing = False
                self.step_sound(abs(b.vy) * dt * 0.6)
                self._anim(dt)
                return

        # --- горизонталь с инерцией
        target = move * config.MOVE_SPEED
        accel = config.ACCEL_GROUND if b.on_ground else config.ACCEL_AIR
        if move:
            if b.vx * move < 0:
                accel *= 1.6  # быстрый разворот
            b.vx += max(-accel * dt, min(accel * dt, target - b.vx))
        else:
            fr = config.FRICTION * dt if b.on_ground else config.ACCEL_AIR * 0.35 * dt
            if abs(b.vx) <= fr:
                b.vx = 0
            else:
                b.vx -= fr * (1 if b.vx > 0 else -1)

        # --- прыжок (койот-тайм и буфер)
        if ctl.get("jump_pressed"):
            self.jump_buffer = config.JUMP_BUFFER
        else:
            self.jump_buffer = max(0.0, self.jump_buffer - dt)
        if b.on_ground:
            self.coyote = config.COYOTE_TIME
        else:
            self.coyote = max(0.0, self.coyote - dt)
        if self.jump_buffer > 0 and self.coyote > 0:
            b.vy = -config.JUMP_VELOCITY
            self.jump_buffer = 0
            self.coyote = 0
            self.audio.play("jump", 0.7)
        # переменная высота прыжка: отпустил SPACE — прыжок ниже
        cut_v = -config.JUMP_VELOCITY * config.JUMP_CUT
        if not ctl.get("jump_held") and b.vy < cut_v:
            b.vy = cut_v

        # --- гравитация
        b.vy = min(config.MAX_FALL, b.vy + config.GRAVITY * dt)

        was_ground = b.on_ground
        vy_before = b.vy
        b.move(world, b.vx * dt, b.vy * dt, drop=down)
        if not b.on_ground and was_ground and b.vy >= 0:
            # проверяем опору (например, стоим на движущейся платформе)
            if b.is_supported(world):
                b.on_ground = True
        if b.on_ground and not was_ground:
            if vy_before > 300:
                self.audio.play("land", min(1.0, vy_before / 900))
                self.landing_squash = 0.12
        self.ride = b.ground_probe(world) if b.on_ground else None

        if b.on_ground and abs(b.vx) > 20:
            self.step_sound(abs(b.vx) * dt)
        self._anim(dt)

    def step_sound(self, dist):
        self.step_dist += dist
        if self.step_dist > 34:
            self.step_dist = 0
            self.audio.play_step()

    def _anim(self, dt):
        b = self.body
        self.anim_t += dt
        self.landing_squash = max(0.0, self.landing_squash - dt)
        prev = self.state
        if self.hurt_t > 0:
            self.state = "hurt"
        elif self.celebrate_t > 0:
            self.state = "celebrate"
        elif self.interact_t > 0:
            self.state = "interact"
        elif self.climbing:
            self.state = "walk" if abs(b.vy) > 1 else "idle"
        elif not b.on_ground:
            self.state = "jump" if b.vy < 0 else "fall"
        elif abs(b.vx) > 25:
            self.state = "walk"
        else:
            self.state = "idle"
        if prev != self.state:
            self.anim_t = 0.0

    def current_frame(self):
        frames = self.frames[self.state]
        speed = {"idle": 3.0, "walk": 12.0, "fall": 8.0, "interact": 10.0,
                 "celebrate": 9.0, "jump": 1.0, "hurt": 1.0}[self.state]
        i = int(self.anim_t * speed) % len(frames)
        img = frames[i]
        if self.facing < 0:
            img = pygame.transform.flip(img, True, False)
        return img

    def draw(self, surf, cam):
        r = self.rect
        img = self.current_frame()
        x = r.centerx - img.get_width() // 2 - cam[0]
        y = r.bottom - img.get_height() + 2 - cam[1]
        if self.landing_squash > 0:
            sq = pygame.transform.scale(img, (img.get_width() + 4, img.get_height() - 3))
            surf.blit(sq, (x - 2, y + 3))
        elif self.hurt_t > 0:
            if int(self.hurt_t * 20) % 2 == 0:
                surf.blit(img, (x, y))
        else:
            surf.blit(img, (x, y))
        # свечение ядра и глаз
        gl = art.glow(26, (40, 120, 200), 0.6)
        surf.blit(gl, (r.centerx - 26 - cam[0], r.centery - 30 - cam[1]),
                  special_flags=pygame.BLEND_ADD)
        if self.state == "interact":
            t = self.anim_t
            sx = r.centerx + self.facing * 16 - cam[0]
            sy = r.centery - 4 - cam[1]
            for k in range(3):
                a = t * 20 + k * 2.1
                pygame.draw.circle(surf, (120, 240, 255),
                                   (int(sx + math.cos(a) * 5), int(sy + math.sin(a) * 5)), 1)
