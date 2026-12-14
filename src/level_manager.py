"""Сборка единой карты из пяти областей и логика прохождения.

Уровни не выбираются из меню: все пять областей — части одной непрерывной
карты. Игрок входит в область -> название + реплика Марвина -> решает задачу ->
похвала -> открывается дверь -> следующая область.
"""
import importlib
import os
import sys

from . import objects as O
from .blocks import Block
from .config import PAL, TILE
from .world import World

LEVEL_MODULES = ["level_1", "level_2", "level_3", "level_4", "level_5"]
GY = 20  # верх основного пола


class Builder:
    """Помощник для описания области в локальных координатах тайлов."""

    def __init__(self, world, ox, width):
        self.world = world
        self.ox = ox
        self.width = width
        self.GY = GY

    def X(self, lx):
        return self.ox + lx

    def fill(self, x0, y0, x1, y1, c="#"):
        for ty in range(y0, y1 + 1):
            for lx in range(x0, x1 + 1):
                self.world.set(self.ox + lx, ty, c)

    def floor(self, x0, x1, top=GY):
        self.fill(x0, top, x1, self.world.h - 1)

    def pit(self, x0, x1, top=GY):
        self.fill(x0, top, x1, self.world.h - 1, ".")
        self.fill(x0, self.world.h - 1, x1, self.world.h - 1, "~")

    def add(self, obj):
        return self.world.add(obj)

    # --- быстрые конструкторы (координаты локальные)
    def terminal(self, lx, ty, spec):
        return self.add(O.Terminal(self.world, self.X(lx), ty, spec))

    def lamp(self, lx, ty, color=None, flicker=False, radius=110):
        return self.add(O.Lamp(self.world, self.X(lx), ty, color, flicker, radius))

    def rack(self, lx, ty, seed=0):
        return self.add(O.Rack(self.world, self.X(lx), ty, seed))

    def sign(self, lx, ty, text, color, size=12, flicker=0.0, kind="title"):
        return self.add(O.NeonSign(self.world, self.X(lx), ty, text, color, size, flicker, kind))

    def fan(self, lx, ty):
        return self.add(O.Fan(self.world, self.X(lx), ty))

    def monitor(self, lx, ty, broken=False):
        return self.add(O.Monitor(self.world, self.X(lx), ty, broken))

    def sparks(self, lx, ty):
        return self.add(O.Sparks(self.world, self.X(lx), ty))

    def steam(self, lx, ty):
        return self.add(O.Steam(self.world, self.X(lx), ty))

    def sprite(self, lx, ty, img, dx=0, dy=0):
        return self.add(O.Sprite(self.world, self.X(lx) * TILE + dx, ty * TILE + dy, img))

    def pipe_h(self, lx, ty, length, dy=0, color=None):
        from . import art
        return self.sprite(lx, ty, art.pipe_h(length, color), 0, dy)

    def pipe_v(self, lx, ty, length, dx=0, color=None):
        from . import art
        return self.sprite(lx, ty, art.pipe_v(length, color), dx, 0)

    def cable(self, lx, ty, length_tiles, sag, seed=0):
        from . import art
        return self.sprite(lx, ty, art.cable(length_tiles * TILE, sag, seed + lx))

    def crate(self, lx, ty):
        from . import art
        return self.sprite(lx, ty, art.crate(lx))

    def door(self, lx, ty, h, kind="sealed", wall_above=True):
        if wall_above:
            self.fill(lx, 0, lx, ty - 1)
        return self.add(O.Door(self.world, self.X(lx), ty, h, kind))


class Area:
    def __init__(self, index, ox, width, data):
        self.index = index
        self.ox = ox
        self.width = width
        self.d = data

    def __getattr__(self, k):
        try:
            return self.__dict__["d"][k]
        except KeyError:
            raise AttributeError(k)

    @property
    def x0(self):
        return self.ox * TILE

    @property
    def x1(self):
        return (self.ox + self.width) * TILE


def load_level_module(name):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if root not in sys.path:
        sys.path.insert(0, root)
    return importlib.import_module("levels." + name)


def build_world(game):
    mods = [load_level_module(n) for n in LEVEL_MODULES]
    total = sum(m.WIDTH for m in mods)
    world = World(total, game.audio)
    areas = []
    ox = 0
    for i, m in enumerate(mods):
        b = Builder(world, ox, m.WIDTH)
        data = m.build(b, game)
        areas.append(Area(i, ox, m.WIDTH, data))
        ox += m.WIDTH
    return world, areas


class LevelManager:
    def __init__(self, game):
        self.game = game
        self.world, self.areas = build_world(game)
        self.current = 0
        self.entered = set()
        self.completed = set()
        self.pending_praise = None
        self.terminals = {o.id: o for o in self.world.objects if isinstance(o, O.Terminal)}

    # ------------------------------------------------------------------
    def area_at(self, px):
        for a in self.areas:
            if a.x0 <= px < a.x1:
                return a
        return self.areas[-1]

    @property
    def unlocked_level(self):
        return max(self.entered) + 1 if self.entered else 1

    def terminal_level(self, term):
        """Уровень набора блоков для терминала = максимум из пройденного."""
        return self.unlocked_level

    def checkpoint(self, area):
        cx, cy = area.checkpoint
        return (area.ox + cx) * TILE, cy * TILE - 40

    # ------------------------------------------------------------------
    def update(self, dt):
        g = self.game
        p = g.player
        a = self.area_at(p.rect.centerx)
        # вход в новую область
        if a.index not in self.entered and p.rect.centerx > a.x0 + 2 * TILE:
            self.enter_area(a)
        self.current = a.index
        # логика областей (тревоги, правила и т.п.)
        for area in self.areas:
            fn = area.d.get("update")
            if fn and area.index in self.entered:
                fn(dt)
        # проверка выполнения задач
        for area in self.areas:
            if area.index in self.entered and area.index not in self.completed and self.pending_praise is None:
                if area.check_complete():
                    self.complete_area(area)

    def enter_area(self, a, silent=False):
        self.entered.add(a.index)
        cx, cy = self.checkpoint(a)
        self.game.player.set_respawn(cx, cy)
        if not silent:
            self.game.show_area_title(a)
            self.game.audio.play("area", 0.7)
            new_cats = a.d.get("new_categories", [])
            self.game.queue_dialogue(a.intro, after=lambda: self.game.announce_categories(new_cats))
            self.game.save_progress()

    def complete_area(self, a):
        self.completed.add(a.index)
        self.pending_praise = a
        self.game.audio.play("success")
        self.game.player.celebrate()
        self.game.toasts.add(f"Область «{a.title}» восстановлена!", PAL["neon_green"])

        def after():
            self.pending_praise = None
            fn = a.d.get("on_complete")
            if fn:
                fn()
            door = a.d.get("exit_door")
            if door is not None:
                door.open()
            self.game.save_progress()
        if a.d.get("final"):
            self.game.start_finale(a)
            self.pending_praise = None
        else:
            self.game.queue_dialogue(a.praise, after=after)

    def apply_completed(self, idx):
        a = self.areas[idx]
        self.completed.add(idx)
        self.entered.add(idx)
        fn = a.d.get("apply_solved")
        if fn:
            fn()
        door = a.d.get("exit_door")
        if door is not None:
            door.set_open_instant(True)

    # ------------------------------------------------------------------ сохранение
    def save_state(self):
        progs = {}
        for tid, t in self.terminals.items():
            progs[tid] = {"roots": [r.to_dict() for r in t.roots],
                          "custom_vars": getattr(t, "custom_vars", [])}
        return {"entered": sorted(self.entered), "completed": sorted(self.completed),
                "current": self.current, "programs": progs}

    def load_state(self, st):
        for idx in sorted(st.get("completed", [])):
            if 0 <= idx < len(self.areas):
                self.apply_completed(idx)
        for idx in st.get("entered", []):
            if 0 <= idx < len(self.areas):
                self.entered.add(idx)
        for tid, pd in st.get("programs", {}).items():
            t = self.terminals.get(tid)
            if t is None:
                continue
            roots = [Block.from_dict(d) for d in pd.get("roots", [])]
            t.roots = [r for r in roots if r is not None]
            for v in pd.get("custom_vars", []):
                t.vars.setdefault(v, 0.0)
            t.custom_vars = list(pd.get("custom_vars", []))
        # точка возрождения — первая незавершённая область
        cur = 0
        for a in self.areas:
            if a.index in self.completed:
                cur = min(a.index + 1, len(self.areas) - 1)
        self.current = cur
        a = self.areas[cur]
        cx, cy = self.checkpoint(a)
        self.game.player.set_respawn(cx, cy)
        self.game.player.respawn()
        return a
