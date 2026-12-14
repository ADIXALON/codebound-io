"""Визуальный редактор блоков в духе Scratch, но в стиле CODEBOUND.IO.

Слева — категории и палитра, в центре — рабочая область, справа —
живой предпросмотр механизма, задача, переменные и консоль отладки.
Блоки перетаскиваются мышью, примагничиваются друг к другу,
вкладываются в циклы и условия; поля редактируются кликом.
"""
import math

import pygame

from . import art, ui
from .block_interpreter import fmt
from .blocks import (BOOL, C, CATEGORY_ORDER, CATEGORY_UNLOCK, CMD, DEFS, E, HAT, REPORTER, Block, Inp)
from .config import CATEGORY_COLORS, CATEGORY_NAMES, CATEGORY_TIPS, PAL

FS = 14            # размер шрифта блоков
ROW_H = 36
PAD = 10
GAP = 6
ARM = 18
BOTTOM_H = 20
ELSE_H = 28
HAT_TOP = 12
VAL_H = 28
FIELD_H = 24
SNAP_DIST = 30

PANEL = pygame.Rect(16, 14, 1248, 692)
TOP_H = 58
CAT_W = 96
PAL_W = 300
RIGHT_W = 318


_TW = {}


def tw(s, bold=False):
    s = str(s)
    w = _TW.get(s)
    if w is None:
        w = _TW[s] = art.font("ui", FS).size(s)[0]
    return w


class Rec:
    def __init__(self):
        self.stack_hits = []   # (rect, block)
        self.value_hits = []   # (rect, block)
        self.input_hits = []   # (rect, owner, idx, kind)
        self.snaps = []        # (x, y, kind, block, idx)
        self.tabs = []         # (x, y, color)
        self.tops = []         # (x, y, block) — верх корневых цепочек


class BlockEditor:
    def __init__(self, game):
        self.game = game
        self.term = None
        self.level = 1
        self.active = False
        self.category = "events"
        self.scroll = [0.0, 0.0]
        self.pal_scroll = 0.0
        self.drag = None
        self.pan = None
        self.edit = None
        self.menu = None
        self.modal = None
        self.rec = Rec()
        self.pal_rec = Rec()
        self.t = 0.0
        self.templates = []
        self.pal_buttons = []
        self.clear_confirm = 0.0
        self.hover_block = None
        self.mouse = (0, 0)
        self.new_cats = set()
        self.preview = pygame.Surface((RIGHT_W - 24, 170))
        self.speed_idx = 0
        self.best_snap_cached = None
        self.pal_content_h = 0
        self._build_layout()

    # ------------------------------------------------------------------ раскладка
    def _build_layout(self):
        P = PANEL
        self.cat_rect = pygame.Rect(P.x + 8, P.y + TOP_H + 8, CAT_W - 8, P.h - TOP_H - 16)
        self.pal_rect = pygame.Rect(self.cat_rect.right + 6, P.y + TOP_H + 8, PAL_W, P.h - TOP_H - 16)
        self.right_rect = pygame.Rect(P.right - RIGHT_W - 8, P.y + TOP_H + 8, RIGHT_W, P.h - TOP_H - 16)
        self.ws_rect = pygame.Rect(self.pal_rect.right + 8, P.y + TOP_H + 8,
                                   self.right_rect.x - self.pal_rect.right - 16, P.h - TOP_H - 16 - 44)
        self.hint_rect = pygame.Rect(self.ws_rect.x, self.ws_rect.bottom + 6, self.ws_rect.w, 38)
        bx = P.x + 520
        y = P.y + 10
        self.btn_run = ui.Button((bx, y, 110, 38), "▶ RUN", PAL["neon_green"], 16)
        self.btn_stop = ui.Button((bx + 118, y, 100, 38), "■ STOP", PAL["neon_red"], 16)
        self.btn_reset = ui.Button((bx + 226, y, 110, 38), "RESET", PAL["neon_amber"], 16,
                                   tooltip="Вернуть устройства в исходное состояние")
        self.btn_step_mode = ui.Button((bx + 344, y, 118, 38), "ПОШАГОВО", PAL["text_dim"], 14)
        self.btn_step = ui.Button((bx + 468, y, 76, 38), "ШАГ ▸", PAL["neon_cyan"], 14)
        self.btn_speed = ui.Button((bx + 550, y, 92, 38), "×1", PAL["neon_violet"], 14)
        self.btn_close = ui.Button((P.right - 52, y, 38, 38), "×", PAL["neon_pink"], 22)
        self.btn_clear = ui.Button((self.ws_rect.right - 128, self.ws_rect.y + 8, 120, 28), "ОЧИСТИТЬ",
                                   PAL["neon_red"], 12)
        self.buttons = [self.btn_run, self.btn_stop, self.btn_reset, self.btn_step_mode, self.btn_step,
                        self.btn_speed, self.btn_close, self.btn_clear]

    # ------------------------------------------------------------------ открытие
    def open(self, term, level, new_cats=()):
        self.term = term
        self.level = level
        self.active = True
        self.drag = self.edit = self.menu = self.modal = None
        self.new_cats = set(new_cats)
        cats = self.categories()
        if self.category not in cats:
            self.category = cats[0]
        if not term.roots:
            self.category = "events"
        self.scroll = [0.0, 0.0]
        self.pal_scroll = 0.0
        self.build_templates()
        debug = level >= 5
        for b in (self.btn_step_mode, self.btn_step, self.btn_speed):
            b.visible = debug
        if not debug:
            self.term.interp.step_mode = False
            self.term.interp.speed = 1.0

    def close(self):
        self.active = False
        self.drag = self.edit = self.menu = self.modal = None
        if self.term:
            self.term.interp.step_mode = False

    # ------------------------------------------------------------------ палитра
    def categories(self):
        out = []
        for c in CATEGORY_ORDER:
            if CATEGORY_UNLOCK.get(c, 1) > self.level:
                continue
            if self.category_blocks(c) or c in ("variables", "myblocks"):
                out.append(c)
        return out

    def category_blocks(self, cat):
        spec = self.term.spec
        allowed = spec.get("blocks", [])
        res = []
        for bid, d in DEFS.items():
            if d.category != cat:
                continue
            if cat in ("motion", "devices", "sensors"):
                if bid in allowed:
                    res.append(bid)
            elif cat == "events":
                res.append(bid)
            elif cat in ("control", "operators", "debug"):
                if d.level <= self.level and bid not in spec.get("hide_blocks", []):
                    res.append(bid)
            elif cat == "variables":
                if self.term.vars:
                    res.append(bid)
            elif cat == "myblocks":
                pass
        return res

    def options_for(self, inp, block=None):
        if inp.kind == "var":
            return list(self.term.vars.keys())
        if inp.kind == "drop":
            return list(self.term.spec.get("options", {}).get(inp.options, []))
        return []

    def fill_defaults(self, b):
        for k, inp in enumerate(b.d.inputs):
            if inp.kind in ("drop", "var") and b.inputs[k] in (None, ""):
                opts = self.options_for(inp)
                if opts:
                    b.inputs[k] = opts[0]
        return b

    def build_templates(self):
        self.templates = []
        self.pal_buttons = []
        cat = self.category
        if cat == "variables":
            self.pal_buttons.append(("+ Создать переменную", self.ask_new_var))
            for name in self.term.vars:
                self.templates.append(Block("var_get", [name]))
            if self.term.vars:
                for bid in ("var_set", "var_change"):
                    self.templates.append(self.fill_defaults(Block(bid)))
        elif cat == "myblocks":
            self.pal_buttons.append(("+ Создать блок", self.ask_new_func))
            for r in self.term.roots:
                if r.type == "define":
                    self.templates.append(Block("call", [r.inputs[0]]))
        else:
            for bid in self.category_blocks(cat):
                self.templates.append(self.fill_defaults(Block(bid)))

    # ------------------------------------------------------------------ модальные окна
    def ask_new_var(self):
        def ok(name):
            name = name.strip()[:16]
            if not name or name in self.term.vars:
                self.game.toasts.add("Такое имя уже есть или оно пустое.", PAL["neon_red"])
                return
            self.term.vars[name] = 0.0
            self.term.custom_vars = getattr(self.term, "custom_vars", []) + [name]
            self.build_templates()
        self.modal = {"title": "Имя новой переменной:", "buf": "", "ok": ok}

    def ask_new_func(self):
        def ok(name):
            name = name.strip()[:18]
            exists = any(r.type == "define" and r.inputs[0] == name for r in self.term.roots)
            if not name or exists:
                self.game.toasts.add("Такой блок уже есть или имя пустое.", PAL["neon_red"])
                return
            d = Block("define", [name])
            d.x, d.y = self.scroll[0] + 40, self.free_y() + 20
            self.term.roots.append(d)
            self.build_templates()
            self.game.audio.play("snap")
        self.modal = {"title": "Название своего блока (функции):", "buf": "", "ok": ok}

    def free_y(self):
        y = self.scroll[1] + 10
        for r in self.term.roots:
            y = max(y, r.y + self.chain_height(r) + 10)
        return y

    # ------------------------------------------------------------------ измерения
    def measure_input(self, b, k, inp):
        v = b.inputs[k]
        if isinstance(v, Block):
            return self.measure_value(v)
        if inp.kind == "num":
            return max(34, tw(fmt(v) if v is not None else "") + 18), FIELD_H
        if inp.kind == "text":
            return max(44, tw(str(v)) + 18), FIELD_H
        if inp.kind in ("drop", "var"):
            return tw(str(v or "?")) + 32, FIELD_H
        if inp.kind == "bool":
            return 46, 22
        if inp.kind == "label":
            return tw(str(v)), FIELD_H
        return 30, FIELD_H

    def measure_parts(self, b, parts):
        w = 0
        h = 0
        k = 0
        for p in parts:
            if isinstance(p, str):
                w += tw(p) + GAP
            else:
                idx = b.d.inputs.index(p) if p in b.d.inputs else k
                iw, ih = self.measure_input(b, idx, p)
                w += iw + GAP
                h = max(h, ih)
                k += 1
        return max(0, w - GAP), h

    def measure_value(self, b):
        w, h = self.measure_parts(b, b.d.parts)
        w += 20 if b.shape == BOOL else 16
        if b.shape == BOOL:
            w += 8
        return w, max(VAL_H, h + 6)

    def head_size(self, b):
        w, h = self.measure_parts(b, b.d.parts)
        hh = max(ROW_H, h + 12)
        if b.shape == HAT:
            hh += HAT_TOP
        return max(w + PAD * 2, 70 if b.shape != HAT else 150), hh

    def block_height(self, b):
        w, hh = self.head_size(b)
        if b.shape == C:
            return hh + self.mouth_h(b.subs[0]) + BOTTOM_H
        if b.shape == E:
            return hh + self.mouth_h(b.subs[0]) + ELSE_H + self.mouth_h(b.subs[1]) + BOTTOM_H
        return hh

    def mouth_h(self, sub):
        return self.chain_height(sub) if sub is not None else 24

    def chain_height(self, head):
        h = 0
        b = head
        while b is not None:
            if b.is_value():
                return self.measure_value(b)[1]
            h += self.block_height(b)
            b = b.next
        return h

    # ------------------------------------------------------------------ отрисовка блоков
    def color(self, b):
        return CATEGORY_COLORS[b.d.category]

    def render_chain(self, surf, head, x, y, rec, interactive=True):
        cy = y
        b = head
        while b is not None:
            cy += self.render_block(surf, b, x, cy, rec, interactive)
            b = b.next
        return cy - y

    def render_block(self, surf, b, x, y, rec, interactive=True):
        col = self.color(b)
        dark = art.shade(col, 0.62)
        light = art.mixc(col, (255, 255, 255), 0.25)
        w, hh = self.head_size(b)
        shape = b.shape
        total = self.block_height(b)
        if shape in (C, E):
            w = max(w, 150)
        x, y = int(x), int(y)
        # --- корпус
        def body(r, radius=6):
            pygame.draw.rect(surf, dark, r.move(0, 2), border_radius=radius)
            pygame.draw.rect(surf, col, r, border_radius=radius)
            pygame.draw.line(surf, light, (r.x + 4, r.y + 1), (r.right - 5, r.y + 1))
        if shape == HAT:
            head = pygame.Rect(x, y + HAT_TOP, w, hh - HAT_TOP)
            pygame.draw.ellipse(surf, dark, (x, y + 2, 90, HAT_TOP * 2 + 6))
            pygame.draw.ellipse(surf, col, (x, y, 90, HAT_TOP * 2 + 6))
            body(head)
            pygame.draw.rect(surf, col, (x + 4, y + HAT_TOP, 80, 8))
            text_y = y + HAT_TOP
            text_h = hh - HAT_TOP
        else:
            head = pygame.Rect(x, y, w, hh)
            text_y, text_h = y, hh
        if shape in (C, E):
            m1 = self.mouth_h(b.subs[0])
            arm = pygame.Rect(x, y, ARM, total)
            body(pygame.Rect(x, y + hh - 8, ARM, total - hh + 8), 4)
            body(head)
            yy = y + hh + m1
            if shape == E:
                er = pygame.Rect(x, yy, w, ELSE_H)
                body(er)
                pygame.draw.rect(surf, col, (x, yy - 6, ARM, 12))
                self.render_parts(surf, b, b.d.parts2, x + PAD, yy, ELSE_H, rec, interactive)
                m2 = self.mouth_h(b.subs[1])
                yy += ELSE_H + m2
            bot = pygame.Rect(x, yy, w, BOTTOM_H)
            body(bot)
            pygame.draw.rect(surf, col, (x, yy - 6, ARM, 12))
            if b.d.cap:   # стрелка «по кругу» у бесконечного цикла
                cx, cy = bot.right - 16, bot.centery
                pygame.draw.arc(surf, (255, 255, 255), (cx - 6, cy - 6, 12, 12), 0.6, 5.6, 2)
                pygame.draw.polygon(surf, (255, 255, 255), [(cx + 4, cy - 7), (cx + 8, cy - 1), (cx + 1, cy - 2)])
            if interactive:
                rec.stack_hits.append((arm, b))
                rec.stack_hits.append((bot, b))
                if shape == E:
                    rec.stack_hits.append((pygame.Rect(x, y + hh + m1, w, ELSE_H), b))
        elif shape != HAT:
            body(head)
        # «выемка» сверху и место для «шипа»
        if shape != HAT:
            pygame.draw.rect(surf, dark, (x + 14, y, 20, 4), border_bottom_left_radius=3, border_bottom_right_radius=3)
        if interactive:
            rec.stack_hits.append((pygame.Rect(x, y, w, hh), b))
        self.render_parts(surf, b, b.d.parts, x + PAD, text_y, text_h, rec, interactive)
        # вложенные цепочки
        if shape in (C, E):
            my = y + hh
            for i in range(b.d.mouths):
                sub = b.subs[i]
                if interactive:
                    rec.snaps.append((x + ARM, my, "mouth", b, i))
                rec.tabs.append((x + ARM + 14, my, col))
                if sub is not None:
                    self.render_chain(surf, sub, x + ARM, my, rec, interactive)
                my += self.mouth_h(sub) + ELSE_H
        if not b.d.cap:
            rec.tabs.append((x + 14, y + total, col))
            if interactive:
                rec.snaps.append((x, y + total, "next", b, 0))
        # подсветка исполнения / ошибки
        self.highlight(surf, b, pygame.Rect(x, y, w, total))
        return total

    def highlight(self, surf, b, r):
        if self.term is None:
            return
        interp = self.term.interp
        if interp.running and b.uid in interp.active_uids():
            k = 0.6 + 0.4 * math.sin(self.t * 10)
            pygame.draw.rect(surf, (255, 255, 200), r.inflate(6, 6), 3, border_radius=8)
            g = art.glow_rect(r.w, min(r.h, 60), (255, 220, 120), 14, 0.3 * k)
            surf.blit(g, (r.x - 14, r.y - 14), special_flags=pygame.BLEND_ADD)
        if interp.error and interp.error[1] is b:
            k = 0.5 + 0.5 * math.sin(self.t * 8)
            pygame.draw.rect(surf, art.mixc(PAL["neon_red"], (255, 255, 255), k * 0.4), r.inflate(8, 8), 3,
                             border_radius=8)

    def render_parts(self, surf, b, parts, x, y, h, rec, interactive):
        k = 0
        cx = x
        for p in parts:
            if isinstance(p, str):
                img = ui.render_cached(p, FS, (255, 255, 255))
                surf.blit(img, (cx, y + h // 2 - img.get_height() // 2))
                cx += img.get_width() + GAP
            else:
                idx = b.d.inputs.index(p)
                iw, ih = self.measure_input(b, idx, p)
                iy = y + h // 2 - ih // 2
                self.render_input(surf, b, idx, p, cx, iy, iw, ih, rec, interactive)
                cx += iw + GAP
                k += 1

    def render_input(self, surf, b, idx, inp, x, y, w, h, rec, interactive):
        v = b.inputs[idx]
        r = pygame.Rect(x, y, w, h)
        if isinstance(v, Block):
            self.render_value(surf, v, x, y, rec, interactive)
            if interactive:
                rec.input_hits.append((r, b, idx, inp.kind))
            return
        f = art.font("ui", FS)
        editing = self.edit is not None and self.edit[0] is b and self.edit[1] == idx
        if inp.kind in ("num", "text"):
            pygame.draw.rect(surf, (250, 250, 255), r, border_radius=h // 2 if inp.kind == "num" else 5)
            s = self.edit[2] if editing else (fmt(v) if inp.kind == "num" and v is not None else str(v))
            if editing and int(self.t * 2) % 2 == 0:
                s += "|"
            img = ui.render_cached(s, FS, (30, 30, 40))
            surf.blit(img, (r.centerx - img.get_width() // 2, r.centery - img.get_height() // 2))
            if editing:
                pygame.draw.rect(surf, PAL["neon_cyan"], r.inflate(4, 4), 2, border_radius=h // 2)
        elif inp.kind in ("drop", "var"):
            col = art.shade(self.color(b), 0.72)
            pygame.draw.rect(surf, col, r, border_radius=6)
            pygame.draw.rect(surf, art.shade(self.color(b), 0.5), r, 1, border_radius=6)
            img = ui.render_cached(str(v or "?"), FS, (255, 255, 255))
            surf.blit(img, (r.x + 8, r.centery - img.get_height() // 2))
            pygame.draw.polygon(surf, (255, 255, 255), [(r.right - 16, r.centery - 2), (r.right - 8, r.centery - 2),
                                                        (r.right - 12, r.centery + 3)])
        elif inp.kind == "bool":
            pts = self.hex_pts(r)
            pygame.draw.polygon(surf, art.shade(self.color(b), 0.55), pts)
        elif inp.kind == "label":
            img = ui.render_cached(str(v), FS, (255, 255, 255))
            surf.blit(img, (r.x, r.centery - img.get_height() // 2))
            return
        if interactive:
            rec.input_hits.append((r, b, idx, inp.kind))

    @staticmethod
    def hex_pts(r):
        h2 = r.h // 2
        return [(r.x + h2 // 1.4, r.y), (r.right - h2 // 1.4, r.y), (r.right, r.centery),
                (r.right - h2 // 1.4, r.bottom), (r.x + h2 // 1.4, r.bottom), (r.x, r.centery)]

    def render_value(self, surf, v, x, y, rec, interactive=True):
        w, h = self.measure_value(v)
        r = pygame.Rect(int(x), int(y), w, h)
        col = self.color(v)
        dark = art.shade(col, 0.62)
        if v.shape == BOOL:
            pygame.draw.polygon(surf, dark, [(px, py + 2) for px, py in self.hex_pts(r)])
            pygame.draw.polygon(surf, col, self.hex_pts(r))
            pad = 14
        else:
            pygame.draw.rect(surf, dark, r.move(0, 2), border_radius=h // 2)
            pygame.draw.rect(surf, col, r, border_radius=h // 2)
            pad = 8
        if interactive:
            rec.value_hits.append((r, v))
        self.render_parts(surf, v, v.d.parts, r.x + pad, r.y, h, rec, interactive)
        if self.term and self.term.interp.error and self.term.interp.error[1] is v:
            pygame.draw.rect(surf, PAL["neon_red"], r.inflate(6, 6), 3, border_radius=h // 2)
        return w, h

    def draw_tabs(self, surf, rec):
        for x, y, col in rec.tabs:
            r = pygame.Rect(x, y - 1, 20, 6)
            pygame.draw.rect(surf, art.shade(col, 0.62), r.move(0, 1), border_bottom_left_radius=4,
                             border_bottom_right_radius=4)
            pygame.draw.rect(surf, col, r, border_bottom_left_radius=4, border_bottom_right_radius=4)

    def render_root(self, surf, root, sx, sy, rec, interactive=True):
        if root.is_value():
            self.render_value(surf, root, sx, sy, rec, interactive)
        else:
            if interactive and root.shape != HAT:
                rec.tops.append((sx, sy, root))
            self.render_chain(surf, root, sx, sy, rec, interactive)

    # ------------------------------------------------------------------ поиск связей
    def find_parent(self, target):
        """Возвращает (тип, владелец, индекс): root / next / sub / input."""
        for r in self.term.roots:
            if r is target:
                return ("root", None, 0)
        for r in self.term.roots:
            for b in r.walk():
                if b.next is target:
                    return ("next", b, 0)
                for i, s in enumerate(b.subs):
                    if s is target:
                        return ("sub", b, i)
                for i, v in enumerate(b.inputs):
                    if v is target:
                        return ("input", b, i)
        return (None, None, 0)

    def detach(self, b):
        kind, owner, idx = self.find_parent(b)
        if kind == "root":
            self.term.roots.remove(b)
        elif kind == "next":
            owner.next = None
        elif kind == "sub":
            owner.subs[idx] = None
        elif kind == "input":
            inp = owner.d.inputs[idx]
            owner.inputs[idx] = inp.default if inp.kind != "bool" else None

    def delete_single(self, b):
        kind, owner, idx = self.find_parent(b)
        if b.is_value():
            self.detach(b)
            return
        nxt = b.next
        b.next = None
        if kind == "root":
            i = self.term.roots.index(b)
            self.term.roots.remove(b)
            if nxt is not None:
                nxt.x, nxt.y = b.x, b.y
                self.term.roots.insert(i, nxt)
        elif kind == "next":
            owner.next = nxt
        elif kind == "sub":
            owner.subs[idx] = nxt

    # ------------------------------------------------------------------ события
    def ws_origin(self):
        return self.ws_rect.x - self.scroll[0], self.ws_rect.y - self.scroll[1]

    def handle(self, ev):
        if not self.active:
            return False
        if self.modal is not None:
            return self.handle_modal(ev)
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
            if self.pan is not None:
                mx, my, sx, sy = self.pan
                self.scroll[0] = max(-200, sx - (ev.pos[0] - mx))
                self.scroll[1] = max(-200, sy - (ev.pos[1] - my))
            return True
        if ev.type == pygame.KEYDOWN:
            return self.handle_key(ev)
        if ev.type == pygame.TEXTINPUT and self.edit is not None:
            b, idx, buf = self.edit
            kind = b.d.inputs[idx].kind
            for ch in ev.text:
                if kind == "num" and ch not in "0123456789.-,":
                    continue
                if len(buf) < 14:
                    buf += ch
            self.edit = (b, idx, buf)
            return True
        if ev.type == pygame.MOUSEWHEEL:
            mx, my = self.mouse
            if self.pal_rect.collidepoint((mx, my)):
                self.pal_scroll = max(0.0, self.pal_scroll - ev.y * 40)
            elif self.ws_rect.collidepoint((mx, my)):
                if pygame.key.get_mods() & pygame.KMOD_SHIFT:
                    self.scroll[0] = max(-200, self.scroll[0] - ev.y * 40)
                else:
                    self.scroll[1] = max(-200, self.scroll[1] - ev.y * 40)
                self.scroll[0] = max(-200, self.scroll[0] - getattr(ev, "x", 0) * 40)
            return True
        if ev.type == pygame.MOUSEBUTTONDOWN:
            self.mouse = ev.pos
            if ev.button in (4, 5):
                return True
            return self.mouse_down(ev)
        if ev.type == pygame.MOUSEBUTTONUP:
            self.mouse = ev.pos
            if self.pan is not None and ev.button in (1, 2, 3):
                self.pan = None
            if self.drag is not None and ev.button == 1:
                self.drop()
            return True
        return False

    def handle_modal(self, ev):
        m = self.modal
        if ev.type == pygame.TEXTINPUT:
            if len(m["buf"]) < 18:
                m["buf"] += ev.text
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_BACKSPACE:
                m["buf"] = m["buf"][:-1]
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.modal = None
                m["ok"](m["buf"])
            elif ev.key == pygame.K_ESCAPE:
                self.modal = None
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            box = pygame.Rect(0, 0, 520, 170)
            box.center = (640, 360)
            ok_r = pygame.Rect(box.right - 150, box.bottom - 52, 130, 36)
            if ok_r.collidepoint(ev.pos):
                self.modal = None
                m["ok"](m["buf"])
            elif not box.collidepoint(ev.pos):
                self.modal = None
        return True

    def handle_key(self, ev):
        if self.edit is not None:
            b, idx, buf = self.edit
            if ev.key == pygame.K_BACKSPACE:
                self.edit = (b, idx, buf[:-1])
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_ESCAPE, pygame.K_TAB):
                self.commit_edit()
            return True
        if self.menu is not None and ev.key == pygame.K_ESCAPE:
            self.menu = None
            return True
        if ev.key == pygame.K_ESCAPE:
            self.game.close_editor()
            return True
        if ev.key in (pygame.K_DELETE, pygame.K_BACKSPACE) and self.hover_block is not None:
            self.delete_single(self.hover_block)
            self.game.audio.play("delete")
            return True
        if ev.key == pygame.K_F5 or (ev.key == pygame.K_r and pygame.key.get_mods() & pygame.KMOD_CTRL):
            self.do_run()
            return True
        return True

    def commit_edit(self):
        if self.edit is None:
            return
        b, idx, buf = self.edit
        kind = b.d.inputs[idx].kind
        if kind == "num":
            try:
                v = float(buf.replace(",", ".")) if buf not in ("", "-", ".") else 0.0
                b.inputs[idx] = v
            except ValueError:
                pass
        else:
            b.inputs[idx] = buf
        self.edit = None

    def mouse_down(self, ev):
        pos = ev.pos
        if self.edit is not None:
            self.commit_edit()
        # выпадающее меню
        if self.menu is not None:
            b, idx, opts, r = self.menu
            for i, o in enumerate(opts):
                orr = pygame.Rect(r.x, r.bottom + 2 + i * 28, max(r.w, 170), 28)
                if orr.collidepoint(pos):
                    b.inputs[idx] = o
                    self.game.audio.play("click")
            self.menu = None
            return True
        # кнопки
        for btn in self.buttons:
            if btn.clicked(ev):
                self.game.audio.play("click")
                self.on_button(btn)
                return True
        if ev.button == 1 and self.cat_rect.collidepoint(pos):
            for i, c in enumerate(self.categories()):
                if self.cat_item_rect(i).collidepoint(pos):
                    self.category = c
                    self.pal_scroll = 0
                    self.build_templates()
                    self.game.audio.play("click")
            return True
        if self.pal_rect.collidepoint(pos):
            if ev.button == 1:
                for r, cb in self.pal_btn_rects():
                    if r.collidepoint(pos):
                        self.game.audio.play("click")
                        cb()
                        return True
                for r, b in reversed(self.pal_rec.stack_hits + self.pal_rec.value_hits):
                    if r.collidepoint(pos):
                        nb = b.clone()
                        nb.next = None
                        ox, oy = pos[0] - r.x, pos[1] - r.y
                        self.start_drag(nb, ox, oy, True)
                        return True
            return True
        if self.ws_rect.collidepoint(pos):
            # поля ввода
            if ev.button == 1:
                for r, owner, idx, kind in reversed(self.rec.input_hits):
                    if r.collidepoint(pos) and not isinstance(owner.inputs[idx], Block):
                        if kind in ("num", "text"):
                            v = owner.inputs[idx]
                            self.edit = (owner, idx, (fmt(v) if kind == "num" else str(v)))
                            return True
                        if kind in ("drop", "var"):
                            opts = self.options_for(owner.d.inputs[idx], owner)
                            if opts:
                                self.menu = (owner, idx, opts, r)
                            return True
            hit = self.hit_block(pos)
            if hit is not None:
                r, b = hit
                if ev.button == 3:
                    self.delete_single(b)
                    self.game.audio.play("delete")
                    return True
                if ev.button == 1:
                    self.detach(b)
                    self.start_drag(b, pos[0] - r.x, pos[1] - r.y, False)
                    return True
            if ev.button in (1, 2, 3):
                self.pan = (pos[0], pos[1], self.scroll[0], self.scroll[1])
            return True
        return True

    def hit_block(self, pos):
        for r, b in reversed(self.rec.value_hits):
            if r.collidepoint(pos):
                return r, b
        for r, b in reversed(self.rec.stack_hits):
            if r.collidepoint(pos):
                # для блоков с телом нужна позиция начала блока
                return self.block_origin(b, r), b
        return None

    def block_origin(self, b, fallback):
        for r, bb in self.rec.stack_hits:
            if bb is b:
                return r  # первый записанный прямоугольник
        return fallback

    def start_drag(self, b, ox, oy, from_palette):
        self.drag = {"block": b, "ox": ox, "oy": oy, "pal": from_palette}

    def on_button(self, btn):
        t = self.term
        if btn is self.btn_run:
            self.do_run()
        elif btn is self.btn_stop:
            t.stop()
        elif btn is self.btn_reset:
            t.reset()
        elif btn is self.btn_close:
            self.game.close_editor()
        elif btn is self.btn_step_mode:
            t.interp.step_mode = not t.interp.step_mode
            if not t.interp.step_mode:
                t.interp.request_step()
            self.game.toasts.add("Пошаговый режим: " + ("ВКЛ — жми «ШАГ ▸»" if t.interp.step_mode else "ВЫКЛ"),
                                 PAL["neon_cyan"], 2.0)
        elif btn is self.btn_step:
            if not t.interp.running:
                t.interp.step_mode = True
                self.do_run()
            t.interp.request_step()
        elif btn is self.btn_speed:
            speeds = [1.0, 0.5, 0.25, 2.0]
            self.speed_idx = (self.speed_idx + 1) % len(speeds)
            t.interp.speed = speeds[self.speed_idx]
            btn.label = f"×{fmt(speeds[self.speed_idx])}"
        elif btn is self.btn_clear:
            if self.clear_confirm > 0:
                t.stop()
                t.reset_program()
                self.build_templates()
                self.clear_confirm = 0
                self.game.audio.play("delete")
                self.game.toasts.add("Программа возвращена к исходной." if t.spec.get("preset") else
                                     "Рабочая область очищена.", PAL["neon_amber"], 2.0)
            else:
                self.clear_confirm = 2.0
                self.game.toasts.add("Нажми «ОЧИСТИТЬ» ещё раз для подтверждения.", PAL["neon_amber"], 2.0)

    def do_run(self):
        if self.term.run():
            self.game.audio.play("run")

    # ------------------------------------------------------------------ сброс перетаскиваемого
    def dragged_screen_pos(self):
        mx, my = self.mouse
        return mx - self.drag["ox"], my - self.drag["oy"]

    def best_snap(self):
        """Ищем лучшую точку присоединения для перетаскиваемого блока."""
        b = self.drag["block"]
        sx, sy = self.dragged_screen_pos()
        if not self.ws_rect.collidepoint(self.mouse):
            return None
        if b.is_value():
            cx, cy = sx + 6, sy + self.measure_value(b)[1] // 2
            best = None
            for r, owner, idx, kind in self.rec.input_hits:
                if kind not in ("num", "text", "bool"):
                    continue
                if kind == "bool" and b.shape != BOOL:
                    continue
                if any(v is owner for v in b.walk()):
                    continue
                if r.inflate(12, 10).collidepoint(cx, cy):
                    area = r.w * r.h
                    if best is None or area < best[0]:
                        best = (area, ("input", owner, idx, r))
            return best[1] if best else None
        tail = b.tail()
        is_hat = b.shape == HAT
        best = None
        if not is_hat:
            for px, py, kind, owner, idx in self.rec.snaps:
                if tail.d.cap:
                    nxt = owner.next if kind == "next" else owner.subs[idx]
                    if nxt is not None:
                        continue
                d = math.hypot(sx - px, sy - py)
                if d < SNAP_DIST and (best is None or d < best[0]):
                    best = (d, (kind, owner, idx, (px, py)))
        if not tail.d.cap:
            h = self.chain_height(b)
            for px, py, root in self.rec.tops:
                d = math.hypot(sx - px, sy + h - py)
                if d < SNAP_DIST and (best is None or d < best[0]):
                    best = (d, ("top", root, 0, (px, py - h)))
        return best[1] if best else None

    def drop(self):
        d = self.drag
        self.drag = None
        b = d["block"]
        mx, my = self.mouse
        if self.pal_rect.collidepoint((mx, my)) or self.cat_rect.collidepoint((mx, my)) or \
                not PANEL.collidepoint((mx, my)):
            if not d["pal"]:
                self.game.audio.play("delete")
            return
        if not self.ws_rect.collidepoint((mx, my)):
            if not d["pal"]:
                self.game.audio.play("delete")
            return
        snap = self.best_snap_cached
        ox, oy = self.ws_origin()
        sx, sy = mx - d["ox"], my - d["oy"]
        if snap is None:
            b.x, b.y = sx - ox, sy - oy
            self.term.roots.append(b)
            self.game.audio.play("click", 0.6)
        else:
            kind, owner, idx, extra = snap
            if kind == "input":
                old = owner.inputs[idx]
                owner.inputs[idx] = b
                if isinstance(old, Block):
                    old.x, old.y = sx - ox + 30, sy - oy + 40
                    self.term.roots.append(old)
            elif kind == "next":
                b.tail().next = owner.next
                owner.next = b
            elif kind == "mouth":
                b.tail().next = owner.subs[idx]
                owner.subs[idx] = b
            elif kind == "top":
                root = owner
                b.tail().next = root
                b.x, b.y = root.x, root.y - self.chain_height(b)
                i = self.term.roots.index(root)
                self.term.roots[i] = b
            self.game.audio.play("snap")
        if b.type == "define":
            self.build_templates()

    # ------------------------------------------------------------------ обновление
    def update(self, dt, mouse):
        if not self.active:
            return
        self.t += dt
        self.mouse = mouse
        self.clear_confirm = max(0.0, self.clear_confirm - dt)
        for b in self.buttons:
            b.update(dt, mouse)
        interp = self.term.interp
        self.btn_stop.enabled = interp.running
        self.btn_step.enabled = True
        self.btn_step_mode.color = PAL["neon_cyan"] if interp.step_mode else PAL["text_dim"]
        self.btn_step_mode.label = "ПОШАГ: ВКЛ" if interp.step_mode else "ПОШАГОВО"
        self.best_snap_cached = self.best_snap() if self.drag else None
        # блок под курсором (для Delete)
        self.hover_block = None
        if self.drag is None and self.ws_rect.collidepoint(mouse):
            hit = self.hit_block(mouse)
            if hit:
                self.hover_block = hit[1]

    # ------------------------------------------------------------------ отрисовка
    def cat_item_rect(self, i):
        return pygame.Rect(self.cat_rect.x + 4, self.cat_rect.y + 6 + i * 62, self.cat_rect.w - 8, 58)

    def pal_btn_rects(self):
        out = []
        y = self.pal_rect.y + 52 - self.pal_scroll
        for label, cb in self.pal_buttons:
            out.append((pygame.Rect(self.pal_rect.x + 12, y, self.pal_rect.w - 24, 32), cb))
            y += 40
        return out

    def draw(self, surf):
        if not self.active:
            return
        P = PANEL
        dim = getattr(self, "_dim", None)
        if dim is None or dim.get_size() != surf.get_size():
            dim = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
            dim.fill((4, 4, 12, 150))
            self._dim = dim = art.fast(dim)
        surf.blit(dim, (0, 0))
        ui.panel(surf, P, PAL["ui_bg"], PAL["neon_blue"], 14, 245)
        # верхняя панель
        ui.text(surf, "ТЕРМИНАЛ", (P.x + 20, P.y + 10), 10, PAL["neon_cyan"], kind="title")
        ui.text(surf, self.term.title, (P.x + 20, P.y + 28), 18, PAL["text"])
        st = {"idle": ("ожидание", PAL["text_dim"]), "running": ("выполняется", PAL["neon_green"]),
              "done": ("завершено", PAL["neon_blue"]), "error": ("ошибка", PAL["neon_red"])}[self.term.status]
        ui.text(surf, "● " + st[0], (P.x + 300, P.y + 30), 14, st[1])
        for b in self.buttons:
            b.draw(surf)
        self.draw_categories(surf)
        self.draw_palette(surf)
        self.draw_workspace(surf)
        self.draw_hint(surf)
        self.draw_right(surf)
        # перетаскиваемый блок поверх всего
        if self.drag is not None:
            b = self.drag["block"]
            sx, sy = self.dragged_screen_pos()
            snap = self.best_snap_cached
            if snap is not None:
                kind, owner, idx, extra = snap
                if kind == "input":
                    pygame.draw.rect(surf, (255, 255, 255), extra.inflate(8, 8), 3, border_radius=10)
                else:
                    px, py = extra
                    gh = self.chain_height(b)
                    ghost = pygame.Surface((180, gh), pygame.SRCALPHA)
                    ghost.fill((255, 255, 255, 60))
                    surf.blit(ghost, (px, py))
                    pygame.draw.line(surf, (255, 255, 255), (px, py), (px + 160, py), 3)
            rec = Rec()
            self.render_root(surf, b, sx, sy, rec, False)
            self.draw_tabs(surf, rec)
            if self.pal_rect.collidepoint(self.mouse):
                ui.text(surf, "Отпусти, чтобы удалить", (self.pal_rect.x + 40, self.pal_rect.bottom - 40), 14,
                        PAL["neon_red"])
        if self.menu is not None:
            b, idx, opts, r = self.menu
            for i, o in enumerate(opts):
                orr = pygame.Rect(r.x, r.bottom + 2 + i * 28, max(r.w, 170), 28)
                hov = orr.collidepoint(self.mouse)
                pygame.draw.rect(surf, (40, 40, 70) if hov else (24, 24, 44), orr)
                pygame.draw.rect(surf, PAL["ui_line"], orr, 1)
                ui.text(surf, o, (orr.x + 10, orr.y + 5), 14)
        if self.modal is not None:
            self.draw_modal(surf)

    def draw_categories(self, surf):
        ui.panel(surf, self.cat_rect, PAL["ui_panel"], None, 10, 255, shadow=False)
        for i, c in enumerate(self.categories()):
            r = self.cat_item_rect(i)
            col = CATEGORY_COLORS[c]
            sel = c == self.category
            if sel:
                pygame.draw.rect(surf, (40, 40, 70), r, border_radius=8)
            pygame.draw.circle(surf, art.shade(col, 0.6), (r.centerx, r.y + 18), 13)
            pygame.draw.circle(surf, col, (r.centerx, r.y + 16), 13)
            if sel:
                pygame.draw.circle(surf, (255, 255, 255), (r.centerx, r.y + 16), 13, 2)
            name = CATEGORY_NAMES[c]
            ui.text(surf, name, (r.centerx, r.y + 44), 11, PAL["text"] if sel else PAL["text_dim"], center=True,
                    shadow=False)
            if c in self.new_cats:
                k = ui.pulse(self.t, 5)
                pygame.draw.rect(surf, art.mixc(PAL["neon_pink"], (255, 255, 255), k * 0.3),
                                 (r.right - 30, r.y + 2, 30, 13), border_radius=4)
                ui.text(surf, "NEW", (r.right - 27, r.y + 2), 10, (255, 255, 255), shadow=False)

    def draw_palette(self, surf):
        R = self.pal_rect
        ui.panel(surf, R, PAL["ui_panel"], None, 10, 255, shadow=False)
        col = CATEGORY_COLORS[self.category]
        prev_clip = surf.get_clip()
        surf.set_clip(R)
        ui.text(surf, CATEGORY_NAMES[self.category], (R.x + 14, R.y + 12 - self.pal_scroll), 16, col)
        self.pal_rec = Rec()
        for r, cb in self.pal_btn_rects():
            label = [l for l, c in self.pal_buttons if c is cb][0]
            hov = r.collidepoint(self.mouse)
            pygame.draw.rect(surf, (50, 50, 84) if hov else (34, 34, 60), r, border_radius=8)
            pygame.draw.rect(surf, col, r, 2, border_radius=8)
            ui.text(surf, label, r.center, 14, center=True)
        y = R.y + 52 + len(self.pal_buttons) * 40 - self.pal_scroll
        for tb in self.templates:
            if tb.is_value():
                w, h = self.measure_value(tb)
                self.render_value(surf, tb, R.x + 14, y, self.pal_rec, True)
            else:
                h = self.block_height(tb)
                self.render_block(surf, tb, R.x + 14, y, self.pal_rec, True)
                self.pal_rec.snaps.clear()
            y += h + 16
        self.draw_tabs(surf, self.pal_rec)
        # пояснение категории
        tip = CATEGORY_TIPS.get(self.category, "")
        lines = ui.wrap(tip, 12, R.w - 28)
        ty = y + 10
        for l in lines:
            ui.text(surf, l, (R.x + 14, ty), 12, PAL["text_dim"], shadow=False)
            ty += 17
        self.pal_content_h = ty + self.pal_scroll - R.y
        self.pal_scroll = min(self.pal_scroll, max(0, self.pal_content_h - R.h + 20))
        surf.set_clip(prev_clip)
        # палитра «подсвечивается» как зона удаления
        if self.drag is not None and R.collidepoint(self.mouse):
            s = pygame.Surface(R.size, pygame.SRCALPHA)
            s.fill((255, 60, 90, 40))
            surf.blit(s, R.topleft)
            pygame.draw.rect(surf, PAL["neon_red"], R, 2, border_radius=10)

    def draw_workspace(self, surf):
        R = self.ws_rect
        pygame.draw.rect(surf, (16, 16, 32), R, border_radius=10)
        prev = surf.get_clip()
        surf.set_clip(R)
        # сетка
        ox, oy = self.ws_origin()
        step = 28
        gx0 = int(ox) % step
        gy0 = int(oy) % step
        for x in range(R.x + gx0 - step, R.right, step):
            for y in range(R.y + gy0 - step, R.bottom, step):
                surf.fill((34, 34, 60), (x, y, 2, 2))
        self.rec = Rec()
        for root in list(self.term.roots):
            self.render_root(surf, root, ox + root.x, oy + root.y, self.rec, True)
        self.draw_tabs(surf, self.rec)
        if not self.term.roots:
            ui.text(surf, "Перетащи сюда блоки из палитры слева", R.center, 16, PAL["text_dim"], center=True)
        # ошибка — пузырь рядом с блоком
        err = self.term.interp.error
        if err:
            self.draw_error_bubble(surf, err)
        # счётчик блоков / память
        limit = self.term.spec.get("limit")
        cnt = self.term.block_count()
        label = f"Блоков: {cnt}" + (f" / {limit}" if limit else "")
        c = PAL["neon_red"] if limit and cnt > limit else PAL["text_dim"]
        ui.text(surf, label, (R.x + 12, R.bottom - 26), 13, c)
        self.btn_clear.draw(surf)
        surf.set_clip(prev)
        pygame.draw.rect(surf, PAL["ui_line"], R, 2, border_radius=10)

    def draw_error_bubble(self, surf, err):
        msg, blk = err
        pos = None
        if blk is not None:
            for r, b in self.rec.stack_hits + self.rec.value_hits:
                if b is blk:
                    pos = (r.right + 10, r.y)
                    break
        lines = ui.wrap(msg, 13, 300)
        h = 16 + len(lines) * 18
        if pos is None:
            pos = (self.ws_rect.x + 20, self.ws_rect.bottom - h - 40)
        x = min(pos[0], self.ws_rect.right - 320)
        y = max(self.ws_rect.y + 8, min(pos[1], self.ws_rect.bottom - h - 36))
        r = pygame.Rect(x, y, 312, h)
        pygame.draw.rect(surf, (50, 14, 26), r, border_radius=8)
        pygame.draw.rect(surf, PAL["neon_red"], r, 2, border_radius=8)
        for i, l in enumerate(lines):
            ui.text(surf, l, (r.x + 10, r.y + 8 + i * 18), 13, (255, 200, 210), shadow=False)

    def draw_hint(self, surf):
        R = self.hint_rect
        pygame.draw.rect(surf, (20, 26, 48), R, border_radius=8)
        pygame.draw.rect(surf, PAL["neon_amber"], R, 1, border_radius=8)
        hint_fn = self.term.spec.get("hint")
        hint = hint_fn(self.term) if hint_fn else ""
        if not hint:
            hint = "ЛКМ — тащить • ПКМ / Delete — удалить блок • колесо — прокрутка • ESC — закрыть"
        lines = ui.wrap("► " + hint, 13, R.w - 20)
        for i, l in enumerate(lines[:2]):
            ui.text(surf, l, (R.x + 10, R.y + 3 + i * 17), 13, PAL["neon_amber"], shadow=False)

    def draw_right(self, surf):
        R = self.right_rect
        ui.panel(surf, R, PAL["ui_panel"], None, 10, 255, shadow=False)
        # живой предпросмотр механизма
        pv = self.preview
        self.game.render_preview(pv, self.term.spec.get("focus"))
        pr = pygame.Rect(R.x + 12, R.y + 12, pv.get_width(), pv.get_height())
        surf.blit(pv, pr.topleft)
        pygame.draw.rect(surf, PAL["neon_cyan"], pr, 2, border_radius=4)
        ui.text(surf, "LIVE", (pr.x + 8, pr.y + 6), 10, PAL["neon_red"] if int(self.t * 2) % 2 else PAL["text"],
                kind="title")
        y = pr.bottom + 10
        ui.text(surf, "ЗАДАЧА", (R.x + 14, y), 10, PAL["neon_amber"], kind="title")
        y += 18
        for l in ui.wrap(self.term.spec.get("task", ""), 13, R.w - 28):
            ui.text(surf, l, (R.x + 14, y), 13, PAL["text"], shadow=False)
            y += 17
        y += 8
        # переменные
        if self.term.vars:
            ui.text(surf, "ПЕРЕМЕННЫЕ", (R.x + 14, y), 10, CATEGORY_COLORS["variables"], kind="title")
            y += 18
            for name, val in list(self.term.vars.items())[:5]:
                r = pygame.Rect(R.x + 14, y, R.w - 28, 22)
                pygame.draw.rect(surf, (34, 26, 30), r, border_radius=6)
                ui.text(surf, name, (r.x + 8, r.y + 2), 13, CATEGORY_COLORS["variables"], shadow=False)
                ui.text(surf, fmt(float(val)), (r.right - 70, r.y + 2), 13, PAL["text"], shadow=False)
                y += 25
            y += 4
        # датчики (живые значения)
        watch = self.term.spec.get("watch")
        if watch:
            for label, fn in watch:
                try:
                    v = fn()
                except Exception:
                    v = "?"
                ui.text(surf, f"{label}: {fmt(v) if not isinstance(v, str) else v}", (R.x + 14, y), 13,
                        CATEGORY_COLORS["sensors"], shadow=False)
                y += 18
            y += 4
        # консоль
        ui.text(surf, "КОНСОЛЬ", (R.x + 14, y), 10, PAL["text_dim"], kind="title")
        y += 16
        box = pygame.Rect(R.x + 10, y, R.w - 20, R.bottom - y - 10)
        if box.h > 20:
            pygame.draw.rect(surf, (8, 8, 18), box, border_radius=6)
            lines = []
            for msg in self.term.console[-12:]:
                col = PAL["neon_red"] if msg.startswith("ОШИБКА") else (
                    PAL["neon_green"] if msg.startswith("▶") else PAL["text_dim"])
                for l in ui.wrap(msg, 12, box.w - 16):
                    lines.append((l, col))
            maxl = max(1, (box.h - 8) // 16)
            for i, (l, col) in enumerate(lines[-maxl:]):
                ui.text(surf, l, (box.x + 8, box.y + 4 + i * 16), 12, col, shadow=False)

    def draw_modal(self, surf):
        box = pygame.Rect(0, 0, 520, 170)
        box.center = (640, 360)
        dim = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 120))
        surf.blit(dim, (0, 0))
        ui.panel(surf, box, PAL["ui_panel2"], PAL["neon_pink"], 12, 250)
        ui.text(surf, self.modal["title"], (box.x + 20, box.y + 18), 16)
        field = pygame.Rect(box.x + 20, box.y + 56, box.w - 40, 38)
        pygame.draw.rect(surf, (250, 250, 255), field, border_radius=6)
        s = self.modal["buf"] + ("|" if int(self.t * 2) % 2 == 0 else "")
        ui.text(surf, s, (field.x + 10, field.y + 8), 18, (20, 20, 30), shadow=False)
        ok_r = pygame.Rect(box.right - 150, box.bottom - 52, 130, 36)
        pygame.draw.rect(surf, PAL["neon_green"], ok_r, border_radius=8)
        ui.text(surf, "СОЗДАТЬ", ok_r.center, 15, (10, 20, 10), center=True, shadow=False)
        ui.text(surf, "Enter — создать, Esc — отмена", (box.x + 20, box.bottom - 44), 12, PAL["text_dim"])
