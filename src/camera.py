"""Плавная камера с упреждением, ограничением по краям карты и тряской."""
import math
import random

from .config import SCREEN_H, SCREEN_W


class Camera:
    def __init__(self, world_w, world_h, view_w=SCREEN_W, view_h=SCREEN_H):
        self.x = 0.0
        self.y = 0.0
        self.world_w = world_w
        self.world_h = world_h
        self.view_w = view_w
        self.view_h = view_h
        self.look = 0.0
        self.shake_t = 0.0
        self.shake_amp = 0.0
        self.focus = None  # принудительная точка (для катсцен)

    def snap(self, cx, cy):
        self.x = cx - self.view_w / 2
        self.y = cy - self.view_h / 2 - 40
        self._clamp()

    def shake(self, amp=6, t=0.3):
        self.shake_amp = max(self.shake_amp, amp)
        self.shake_t = max(self.shake_t, t)

    def update(self, dt, target, facing=1, vx=0.0, look_up=False):
        tx, ty = target
        if self.focus is not None:
            tx, ty = self.focus
            want_look = 0
        else:
            want_look = facing * 90 if abs(vx) > 40 else self.look * 0.98
        self.look += (want_look - self.look) * min(1.0, dt * 2.0)
        gx = tx + self.look - self.view_w / 2
        gy = ty - self.view_h / 2 - 40 - (140 if look_up else 0)
        k = 1 - math.exp(-dt * (4.0 if self.focus is None else 1.8))
        self.x += (gx - self.x) * k
        self.y += (gy - self.y) * (1 - math.exp(-dt * 3.0))
        self._clamp()
        if self.shake_t > 0:
            self.shake_t -= dt
        else:
            self.shake_amp = 0

    def _clamp(self):
        self.x = max(0, min(self.world_w - self.view_w, self.x))
        self.y = max(0, min(self.world_h - self.view_h, self.y))

    @property
    def offset(self):
        ox, oy = self.x, self.y
        if self.shake_amp > 0:
            ox += random.uniform(-self.shake_amp, self.shake_amp)
            oy += random.uniform(-self.shake_amp, self.shake_amp)
        return int(ox), int(oy)
