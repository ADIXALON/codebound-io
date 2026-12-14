"""Главный класс игры: состояния (меню, игра, пауза, настройки, финал) и цикл."""
import asyncio
import math
import random
import time

import pygame

from . import art, config, save, ui
from .audio import AudioManager, MusicPlayer, Voice
from .block_editor import BlockEditor
from .blocks import CATEGORY_UNLOCK
from .camera import Camera
from .config import CATEGORY_NAMES, PAL, SCREEN_H, SCREEN_W, TILE
from .dialogue import Dialogue
from .level_manager import LevelManager
from .objects import Terminal, set_view
from .player import Player

INTRO = [
    ("П-привет! Проверка связи... раз, два... Отлично, ты меня слышишь!", "open"),
    ("Меня зовут Марвин. Я обслуживающий робот этого комплекса.", "happy"),
    ("Кажется, все системы вышли из строя, а я не могу восстановить их самостоятельно: мои протоколы умеют только чинить, но не программировать.", "worried"),
    ("Мне понадобится твоя помощь. Я буду ходить, а ты — программировать механизмы на терминалах. Нам предстоит пройти через весь комплекс и запустить его снова.", "open"),
    ("Управление: A / D — идти, SPACE — прыжок, W / S — лестницы, E — терминал, ESC — пауза. Начнём?", "happy"),
]

FINALE = [
    ("Ядро запущено... Смотри! Свет возвращается во весь комплекс!", "happy"),
    ("Генераторы, мосты, лифты, двери — всё снова работает. Это сделали твои программы.", "open"),
    ("Спасибо тебе. Без тебя я бы так и бродил здесь в темноте. Ты не просто помог — ты научился думать как программист.", "happy"),
    ("Последовательность, циклы, условия, переменные, функции, отладка... Ты прошёл весь путь!", "open"),
    ("Комплекс снова жив. А я наконец-то не один. До встречи, друг!", "happy"),
]


class Game:
    def __init__(self, headless=False):
        self.headless = headless
        self.settings = save.load_settings()
        try:
            pygame.mixer.pre_init(44100, -16, 2, 512)
        except Exception:
            pass
        pygame.init()
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
        except pygame.error:
            pass
        pygame.display.set_caption(config.TITLE)
        self.screen = self._make_display()
        try:
            icon = art.marvin_portrait()
            pygame.display.set_icon(pygame.transform.scale(icon, (64, 64)))
        except Exception:
            pass
        self.clock = pygame.time.Clock()
        self.audio = AudioManager(self.settings)
        self.music = MusicPlayer(self.settings)
        self.voice = Voice(self.settings)
        self.toasts = ui.Toasts()
        self.state = "menu"
        self.prev_state = "menu"
        self.running = True
        self.t = 0.0
        self.lm = None
        self.world = None
        self.player = None
        self.camera = None
        self.dialogue = Dialogue(self.audio, self.voice)
        self.dialog_queue = []
        self.editor = BlockEditor(self)
        self.paused = False
        self.area_title = None
        self.area_title_t = 0.0
        self.show_help = True
        self.help_t = 0.0
        self.finale = None
        self.play_time = 0.0
        self.autosave_t = 0.0
        self.moved = False
        self.credits_t = 0.0
        self.stats = {}
        self._build_menus()
        self.music.start()
        self.audio.start_ambient()

    # ================================================================== дисплей
    def _make_display(self):
        flags = pygame.SCALED | pygame.RESIZABLE
        if self.settings.get("fullscreen"):
            flags |= pygame.FULLSCREEN
        try:
            return pygame.display.set_mode((SCREEN_W, SCREEN_H), flags, vsync=1)
        except (pygame.error, TypeError):
            try:
                return pygame.display.set_mode((SCREEN_W, SCREEN_H), flags)
            except pygame.error:
                return pygame.display.set_mode((SCREEN_W, SCREEN_H))

    def toggle_fullscreen(self):
        self.settings["fullscreen"] = not self.settings.get("fullscreen")
        try:
            pygame.display.toggle_fullscreen()
        except pygame.error:
            pass
        save.save_settings(self.settings)

    # ================================================================== меню
    def _build_menus(self):
        cx = SCREEN_W // 2
        self.menu_buttons = {
            "continue": ui.Button((cx - 170, 360, 340, 54), "ПРОДОЛЖИТЬ", PAL["neon_green"], 18),
            "new": ui.Button((cx - 170, 426, 340, 54), "НАЧАТЬ ИГРУ", PAL["neon_cyan"], 18),
            "settings": ui.Button((cx - 170, 492, 340, 54), "НАСТРОЙКИ", PAL["neon_violet"], 18),
            "quit": ui.Button((cx - 170, 558, 340, 54), "ВЫХОД", PAL["neon_pink"], 18),
        }
        self.pause_buttons = {
            "resume": ui.Button((cx - 160, 300, 320, 52), "ПРОДОЛЖИТЬ", PAL["neon_green"], 18),
            "settings": ui.Button((cx - 160, 364, 320, 52), "НАСТРОЙКИ", PAL["neon_violet"], 18),
            "menu": ui.Button((cx - 160, 428, 320, 52), "ГЛАВНОЕ МЕНЮ", PAL["neon_pink"], 18),
        }
        self.sl_music = ui.Slider((cx - 200, 250, 400, 14), "Громкость музыки", self.settings["music_volume"])
        self.sl_sfx = ui.Slider((cx - 200, 340, 400, 14), "Громкость эффектов", self.settings["sfx_volume"])
        self.tg_mute = ui.Toggle((cx - 200, 400, 56, 28), "Выключить весь звук", self.settings["mute"])
        self.tg_tts = ui.Toggle((cx - 200, 446, 56, 28), "Голос Марвина (TTS, если доступен)", self.settings["tts"])
        self.tg_full = ui.Toggle((cx - 200, 492, 56, 28), "Полноэкранный режим (F11)", self.settings["fullscreen"])
        self.btn_back = ui.Button((cx - 140, 580, 280, 50), "НАЗАД", PAL["neon_cyan"], 18)
        self.has_save = save.has_progress()

    # ================================================================== запуск игры
    def new_game(self, load=False):
        self.lm = LevelManager(self)
        self.world = self.lm.world
        sx, sy = self.lm.checkpoint(self.lm.areas[0])
        self.player = Player(sx, sy, self.audio)
        self.world.player = self.player
        self.camera = Camera(self.world.pixel_w, self.world.pixel_h)
        self.dialog_queue = []
        self.dialogue.active = False
        self.editor.close()
        self.finale = None
        self.world.brightness = 0.0
        self.play_time = 0.0
        self.moved = False
        self.show_help = True
        self.help_t = 0.0
        prog = save.load_progress() if load else {}
        if load and prog.get("level_state"):
            area = self.lm.load_state(prog["level_state"])
            self.play_time = prog.get("play_time", 0.0)
            self.camera.snap(*self.player.center)
            self.state = "play"
            # повторно показываем название области и короткое напоминание
            self.show_area_title(area)
            self.toasts.add("Прогресс загружен. Продолжаем!", PAL["neon_green"])
        else:
            save.reset_progress()
            self.camera.snap(*self.player.center)
            self.state = "play"
            self.queue_dialogue(INTRO)
        self.audio.start_ambient()

    def save_progress(self):
        if self.lm is None:
            return
        data = {"level_state": self.lm.save_state(), "intro_seen": True,
                "play_time": round(self.play_time, 1), "finished": self.finale is not None and self.finale.get("done")}
        save.save_progress(data)
        self.has_save = save.has_progress()

    # ================================================================== служебное для уровней
    def queue_dialogue(self, lines, after=None):
        self.dialog_queue.append((lines, after))

    def _pump_dialogue(self):
        if self.dialogue.active or not self.dialog_queue or self.editor.active:
            return
        lines, after = self.dialog_queue.pop(0)
        self.dialogue.start(lines, after)

    def show_area_title(self, area):
        self.area_title = area
        self.area_title_t = 4.2

    def announce_categories(self, cats):
        lvl = self.lm.unlocked_level
        new = [c for c in cats if CATEGORY_UNLOCK.get(c, 1) == lvl]
        if lvl > 1 and new:
            names = ", ".join(CATEGORY_NAMES[c] for c in new)
            self.toasts.add(f"Открыты новые блоки: {names}", PAL["neon_pink"], 5.0)
        elif lvl > 1:
            self.toasts.add("В «Управлении» появились новые блоки.", PAL["neon_pink"], 4.0)

    def camera_shake(self, amp, t):
        if self.camera:
            self.camera.shake(amp, t)

    # ================================================================== редактор
    def nearby_terminal(self):
        if self.player is None:
            return None
        pr = self.player.rect.inflate(40, 20)
        best, bd = None, 1e9
        for o in self.world.objects:
            if isinstance(o, Terminal) and o.rect.colliderect(pr):
                d = abs(o.rect.centerx - pr.centerx)
                if d < bd:
                    best, bd = o, d
        return best

    def open_editor(self, term):
        self.audio.play("interact")
        self.player.interact_anim()
        lvl = self.lm.unlocked_level
        new_cats = [c for c, l in CATEGORY_UNLOCK.items() if l == lvl]
        self.editor.open(term, lvl, new_cats)
        self._editor_bg = None
        self.draw_play(self.screen, overlays=False)
        self._editor_bg = self.screen.copy()

    def close_editor(self):
        self.audio.play("click")
        self.editor.close()

    def render_preview(self, surf, focus):
        if self.world is None or focus is None:
            surf.fill((0, 0, 0))
            return
        W, H = surf.get_size()
        # мир рисуется в двукратно большем буфере и уменьшается: видно больше механизма
        big = getattr(self, "_pv_big", None)
        if big is None or big.get_size() != (W * 2, H * 2):
            big = self._pv_big = pygame.Surface((W * 2, H * 2))
        self._pv_n = getattr(self, "_pv_n", 0) + 1
        if self._pv_n % 3 != 1:
            return  # предпросмотр обновляется каждые 3 кадра — экономим время
        cam = (int(focus[0] - W), int(focus[1] - H))
        self.world.draw(big, cam, lights=True, fog=False)
        pygame.transform.smoothscale(big, (W, H), surf)

    # ================================================================== финал
    def start_finale(self, area):
        self.finale = {"t": 0.0, "core": area.d["core"], "stage": 0, "done": False}
        for t in self.lm.terminals.values():
            t.interp.step_mode = False
        self.editor.close()
        self.camera.focus = (area.d["core"].rect.centerx, area.d["core"].rect.centery + 60)
        self.audio.play("power_up")
        self.player.celebrate(9.0)
        self.save_progress()

    def _update_finale(self, dt):
        f = self.finale
        f["t"] += dt
        core = f["core"]
        self.world.brightness = min(1.0, f["t"] / 4.0)
        if random.random() < 0.3:
            r = core.rect
            self.world.particles.spawn(r.centerx + random.uniform(-60, 60), r.bottom - 10, random.uniform(-30, 30),
                                       random.uniform(-200, -80), random.uniform(1, 2),
                                       random.choice([PAL["neon_cyan"], PAL["neon_violet"], (255, 255, 255)]), 3)
        if f["stage"] == 0 and f["t"] > 2.5:
            f["stage"] = 1
            self.camera.focus = None
            for o in self.world.objects:
                if hasattr(o, "flicker") and isinstance(getattr(o, "flicker"), bool):
                    o.flicker = False
                name = o.__class__.__name__
                if name == "Laser":
                    o.set(False, sound=False)
                elif name == "Door":
                    o.open(sound=False)
            for t in self.lm.terminals.values():
                t.interp.stop(silent=True)
            self.queue_dialogue(FINALE, after=self._finale_done)

    def _finale_done(self):
        self.finale["done"] = True
        self.stats = {
            "time": self.play_time,
            "runs": sum(t.interp.run_count for t in self.lm.terminals.values()),
            "bugs": sum(1 for t in self.lm.terminals.values() if t.had_error),
            "deaths": self.player.deaths,
        }
        self.save_progress()
        self.credits_t = 0.0
        self.state = "credits"
        self.audio.play("success")

    # ================================================================== цикл
    async def run(self):
        import os
        auto = int(os.environ.get("CODEBOUND_AUTOTEST_FRAMES", "0") or 0)
        n = 0
        while self.running:
            n += 1
            if auto and n == 30:
                self.new_game()
            if auto and n >= auto:
                self.running = False
            dt = min(self.clock.tick(config.FPS) / 1000.0, 1 / 20)
            self.frame(dt, pygame.event.get())
            pygame.display.flip()
            await asyncio.sleep(0)
        self.shutdown()

    def shutdown(self):
        if self.lm is not None and self.state in ("play", "pause"):
            self.save_progress()
        save.save_settings(self.settings)

    def frame(self, dt, events):
        self.t += dt
        mouse = pygame.mouse.get_pos()
        for ev in events:
            if ev.type == pygame.QUIT:
                self.running = False
            self.music.handle_event(ev)
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_F11:
                self.toggle_fullscreen()
                self.tg_full.value = self.settings["fullscreen"]
                continue
            handler = getattr(self, "ev_" + self.state)
            handler(ev)
        getattr(self, "up_" + self.state)(dt, mouse)
        getattr(self, "draw_" + self.state)(self.screen)
        self.toasts.update(dt)
        if self.state == "play" and self.editor.active:
            self.toasts.draw(self.screen, 560)
        else:
            self.toasts.draw(self.screen, 80 if self.state == "play" else 20)

    # ------------------------------------------------------------------ МЕНЮ
    def ev_menu(self, ev):
        for key, b in self.menu_buttons.items():
            if key == "continue" and not self.has_save:
                continue
            if b.clicked(ev):
                self.audio.play("click")
                if key == "continue":
                    self.new_game(load=True)
                elif key == "new":
                    self.new_game(load=False)
                elif key == "settings":
                    self.prev_state = "menu"
                    self.state = "settings"
                elif key == "quit":
                    self.running = False
        if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_RETURN, pygame.K_SPACE):
            self.audio.play("click")
            self.new_game(load=self.has_save)

    def up_menu(self, dt, mouse):
        self.menu_buttons["continue"].visible = self.has_save
        for b in self.menu_buttons.values():
            b.update(dt, mouse)

    def _draw_city(self, surf, speed=20):
        W, H = surf.get_size()
        surf.blit(art.sky_gradient(W, H), (0, 0))
        for layer, k, seed, hh in ((0, 0.3, 11, 520), (1, 1.0, 23, 460)):
            img = art.skyline(layer, 1600 if layer == 0 else 1800, hh, seed)
            off = int(self.t * speed * k) % img.get_width()
            x = -off
            while x < W:
                surf.blit(img, (x, H - img.get_height() + 40))
                x += img.get_width()
        fog = art.fog_texture(W, H)
        off = int(self.t * 25) % W
        surf.blit(fog, (-off, 0))
        surf.blit(fog, (W - off, 0))

    def draw_menu(self, surf):
        self._draw_city(surf)
        W, H = surf.get_size()
        # заголовок с лёгким «глитчем»
        title = art.neon_text("CODEBOUND.IO", 56, PAL["neon_cyan"])
        tx = W // 2 - title.get_width() // 2
        ty = 120
        if random.random() < 0.05:
            surf.blit(title, (tx + random.randint(-8, 8), ty + random.randint(-2, 2)),
                      special_flags=pygame.BLEND_ADD)
        surf.blit(title, (tx, ty))
        ui.text(surf, "Помоги роботу Марвину перезапустить заброшенный комплекс — с помощью программ из блоков",
                (W // 2, 230), 16, PAL["text_dim"], center=True)
        # Марвин на краю крыши
        frames = art.marvin_frames()["idle"]
        img = frames[int(self.t * 3) % len(frames)]
        big = pygame.transform.scale(img, (img.get_width() * 2, img.get_height() * 2))
        surf.blit(big, (W // 2 + 270, 520))
        g = art.glow(60, (40, 120, 220), 0.6)
        surf.blit(g, (W // 2 + 270 + 36 - 60, 520 + 40 - 60), special_flags=pygame.BLEND_ADD)
        for b in self.menu_buttons.values():
            b.draw(surf)
        ui.text(surf, "Управление: A/D — ходьба · SPACE — прыжок · E — терминал · ESC — пауза · F11 — полный экран",
                (W // 2, H - 40), 13, PAL["text_dim"], center=True)
        if self.music.tracks:
            ui.text(surf, f"Музыка: {self.music.current_name}", (16, H - 30), 12, PAL["text_dim"])
        else:
            ui.text(surf, "Музыка: положи свои треки в папку music/ (см. music/README.txt)", (16, H - 30), 12,
                    PAL["text_dim"])
        surf.blit(art.vignette(W, H), (0, 0))

    # ------------------------------------------------------------------ НАСТРОЙКИ
    def ev_settings(self, ev):
        changed = False
        changed |= self.sl_music.handle(ev)
        changed |= self.sl_sfx.handle(ev)
        if self.tg_mute.handle(ev):
            changed = True
            self.audio.play("click")
        if self.tg_tts.handle(ev):
            changed = True
            self.audio.play("click")
        if self.tg_full.handle(ev):
            self.audio.play("click")
            self.toggle_fullscreen()
            self.tg_full.value = self.settings["fullscreen"]
        if changed:
            self.settings["music_volume"] = round(self.sl_music.value, 2)
            self.settings["sfx_volume"] = round(self.sl_sfx.value, 2)
            self.settings["mute"] = self.tg_mute.value
            self.settings["tts"] = self.tg_tts.value
            self.music.refresh_volume()
            self.audio.refresh_volumes()
            if ev.type == pygame.MOUSEBUTTONUP:
                self.audio.play("click")
        if ev.type == pygame.MOUSEBUTTONUP and (self.sl_sfx.rect.inflate(0, 30).collidepoint(ev.pos)):
            self.audio.play("blip2")
        if self.btn_back.clicked(ev) or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE):
            self.audio.play("click")
            save.save_settings(self.settings)
            self.state = self.prev_state

    def up_settings(self, dt, mouse):
        self.btn_back.update(dt, mouse)

    def draw_settings(self, surf):
        if self.prev_state == "pause" and self.world is not None:
            self.draw_play(surf, overlays=False)
            dim = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
            dim.fill((4, 4, 12, 200))
            surf.blit(dim, (0, 0))
        else:
            self._draw_city(surf, 8)
        W = surf.get_width()
        ui.panel(surf, (W // 2 - 330, 120, 660, 540), PAL["ui_bg"], PAL["neon_violet"], 14, 235)
        ui.text(surf, "НАСТРОЙКИ", (W // 2, 160), 22, PAL["neon_violet"], kind="title", center=True)
        self.sl_music.draw(surf)
        self.sl_sfx.draw(surf)
        self.tg_mute.draw(surf)
        self.tg_tts.draw(surf)
        if not self.voice.available:
            ui.text(surf, "(русский голос в системе не найден — работает текст + роботизированные сигналы)",
                    (W // 2 - 200, 478), 11, PAL["text_dim"])
        self.tg_full.draw(surf)
        n = len(self.music.tracks)
        ui.text(surf, f"Треков в папке music/: {n}" + ("" if n else "  — добавь свои .ogg / .mp3 / .wav"),
                (W // 2 - 200, 540), 13, PAL["text_dim"])
        self.btn_back.draw(surf)

    # ------------------------------------------------------------------ ИГРА
    def controls(self):
        k = pygame.key.get_pressed()
        return {
            # KSCAN_* — физическая клавиша, работает и в русской раскладке (ц ф ы в)
            "left": k[pygame.KSCAN_A] or k[pygame.K_LEFT],
            "right": k[pygame.KSCAN_D] or k[pygame.K_RIGHT],
            "up": k[pygame.KSCAN_W] or k[pygame.K_UP],
            "down": k[pygame.KSCAN_S] or k[pygame.K_DOWN],
            "jump_held": k[pygame.K_SPACE],
            "jump_pressed": self._jump_pressed,
        }

    def ev_play(self, ev):
        if self.editor.active:
            self.editor.handle(ev)
            return
        if self.dialogue.active:
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                self.pause()
                return
            self.dialogue.handle(ev)
            return
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.pause()
            elif ev.key == pygame.K_SPACE:
                self._jump_pressed = True
            elif (ev.scancode == pygame.KSCAN_E or ev.key == pygame.K_e) and self.finale is None:
                t = self.nearby_terminal()
                if t is not None:
                    self.open_editor(t)
            elif ev.scancode == pygame.KSCAN_R or ev.key == pygame.K_r:
                t = self.nearby_terminal()
                if t is not None and t.roots:
                    t.stop()
                    if t.run():
                        self.audio.play("run")
                        self.toasts.add(f"Программа «{t.title}» перезапущена", PAL["neon_green"], 2.0)
            elif ev.key == pygame.K_F1:
                self.show_help = not self.show_help
                self.help_t = 0.0

    def pause(self):
        self.state = "pause"
        self.audio.play("click")
        self.audio.stop_all_loops()
        self.save_progress()

    _jump_pressed = False

    def up_play(self, dt, mouse):
        if self.dialogue.active:
            self.dialogue.update(dt)
            self._jump_pressed = False
        else:
            self._pump_dialogue()
        if self.dialogue.active:
            # во время диалога игровой процесс стоит
            self.area_title_t = max(0.0, self.area_title_t - dt * 0.3)
            return
        self.play_time += dt
        self.autosave_t += dt
        if self.autosave_t > 30:
            self.autosave_t = 0
            self.save_progress()
        if self.editor.active:
            self.editor.update(dt, mouse)
            self.player.update(dt, self.world, {})
        else:
            ctl = self.controls()
            if self.finale is not None:
                ctl = {}
            if ctl.get("left") or ctl.get("right"):
                self.moved = True
            self.player.update(dt, self.world, ctl)
        self._jump_pressed = False
        self.world.update(dt)
        self.lm.update(dt)
        for kind, data in self.world.events:
            if kind == "toast":
                self.toasts.add(data, PAL["neon_amber"])
            elif kind == "shake":
                self.camera.shake(*data)
            elif kind == "hurt":
                self.camera.shake(5, 0.3)
                self.world.particles.burst(self.player.rect.centerx, self.player.rect.centery, 24,
                                           PAL["neon_cyan"], 180)
        self.world.events.clear()
        if self.finale is not None:
            self._update_finale(dt)
        look_up = (not self.editor.active and pygame.key.get_pressed()[pygame.KSCAN_W]
                   and self.player.body.on_ground and not self.player.climbing and abs(self.player.body.vx) < 5)
        self.camera.update(dt, self.player.center, self.player.facing, self.player.body.vx, look_up)
        self.area_title_t = max(0.0, self.area_title_t - dt)
        self.help_t += dt

    def draw_play(self, surf, overlays=True):
        set_view(*surf.get_size())
        cam = self.camera.offset
        W, H = surf.get_size()
        if overlays and self.editor.active and getattr(self, "_editor_bg", None) is not None:
            # мир за окном редактора почти не виден — рисуем сохранённый кадр
            surf.blit(self._editor_bg, (0, 0))
            self.editor.draw(surf)
            return
        self.world.draw(surf, cam)
        surf.blit(art.screen_overlay(W, H), (0, 0))
        if not overlays:
            return
        self.draw_hud(surf, cam)
        self.dialogue.draw(surf)
        self.editor.draw(surf)

    def draw_hud(self, surf, cam):
        W, H = surf.get_size()
        if self.editor.active:
            return
        a = self.lm.areas[self.lm.current]
        # название области
        ui.panel(surf, (14, 12, 330, 50), PAL["ui_bg"], None, 8, 170, shadow=False)
        ui.text(surf, f"{a.index + 1}/5 · {a.title}", (26, 18), 10, PAL["neon_cyan"], kind="title")
        ui.text(surf, a.name, (26, 36), 13, PAL["text_dim"])
        # задачи области
        obj = a.d.get("objectives")
        if obj and a.index in self.lm.entered:
            y = 70
            for label, done in obj():
                col = PAL["neon_green"] if done else PAL["text"]
                mark = "■" if done else "□"
                ui.text(surf, f"{mark} {label}", (22, y), 13, col)
                y += 20
        # индикатор взаимодействия у терминала
        t = self.nearby_terminal()
        if t is not None and not self.dialogue.active and self.finale is None:
            k = ui.pulse(self.t, 5)
            px = t.rect.centerx - cam[0]
            py = t.rect.top - cam[1] - 34 - int(k * 4)
            label = f"E — {t.title}"
            f = art.font("ui", 14)
            w = f.size(label)[0] + 24
            r = pygame.Rect(px - w // 2, py, w, 26)
            pygame.draw.rect(surf, (10, 12, 26), r, border_radius=6)
            pygame.draw.rect(surf, PAL["neon_cyan"], r, 2, border_radius=6)
            ui.text(surf, label, r.center, 14, PAL["text"], center=True)
            if t.roots:
                ui.text(surf, "R — перезапустить программу", (r.x, r.bottom + 4), 11, PAL["text_dim"])
        # подсказка управления
        if self.show_help and (not self.moved or self.help_t < 8) and not self.dialogue.active:
            x = 18
            y = H - 40
            for key, lab in (("A/D", "ходьба"), ("SPACE", "прыжок"), ("W/S", "лестницы"), ("E", "терминал"),
                             ("ESC", "пауза"), ("F1", "скрыть")):
                x = ui.key_hint(surf, key, lab, (x, y), 13)
        # название новой области
        if self.area_title_t > 0 and self.area_title is not None:
            k = min(1.0, self.area_title_t / 0.6, (4.2 - self.area_title_t) / 0.5)
            ar = self.area_title
            img = art.neon_text(f"УРОВЕНЬ {ar.index + 1} — {ar.title}", 24, PAL["neon_cyan"])
            img2 = art.neon_text(ar.name, 18, PAL["neon_violet"], kind="ui")
            img = img.copy()
            img.set_alpha(int(255 * k))
            img2 = img2.copy()
            img2.set_alpha(int(255 * k))
            surf.blit(img, (W // 2 - img.get_width() // 2, 230))
            surf.blit(img2, (W // 2 - img2.get_width() // 2, 278))

    # ------------------------------------------------------------------ ПАУЗА
    def ev_pause(self, ev):
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            self.audio.play("click")
            self.state = "play"
            return
        for key, b in self.pause_buttons.items():
            if b.clicked(ev):
                self.audio.play("click")
                if key == "resume":
                    self.state = "play"
                elif key == "settings":
                    self.prev_state = "pause"
                    self.state = "settings"
                elif key == "menu":
                    self.save_progress()
                    self.audio.stop_all_loops()
                    self.has_save = save.has_progress()
                    self.state = "menu"

    def up_pause(self, dt, mouse):
        for b in self.pause_buttons.values():
            b.update(dt, mouse)

    def draw_pause(self, surf):
        self.draw_play(surf, overlays=False)
        dim = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        dim.fill((4, 4, 12, 170))
        surf.blit(dim, (0, 0))
        W = surf.get_width()
        ui.panel(surf, (W // 2 - 220, 180, 440, 340), PAL["ui_bg"], PAL["neon_cyan"], 14, 235)
        ui.text(surf, "ПАУЗА", (W // 2, 230), 24, PAL["neon_cyan"], kind="title", center=True)
        for b in self.pause_buttons.values():
            b.draw(surf)
        ui.text(surf, "Прогресс сохраняется автоматически", (W // 2, 498), 12, PAL["text_dim"], center=True)

    # ------------------------------------------------------------------ ТИТРЫ
    def ev_credits(self, ev):
        if self.credits_t > 2.0 and ((ev.type == pygame.KEYDOWN and ev.key in (pygame.K_RETURN, pygame.K_SPACE,
                                                                                 pygame.K_ESCAPE))
                                     or (ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1)):
            self.audio.play("click")
            self.has_save = save.has_progress()
            self.state = "menu"

    def up_credits(self, dt, mouse):
        self.credits_t += dt
        if self.world is not None:
            self.world.update(dt)
            self.player.update(dt, self.world, {})

    def draw_credits(self, surf):
        self.draw_play(surf, overlays=False)
        W, H = surf.get_size()
        k = min(1.0, self.credits_t / 1.5)
        dim = pygame.Surface((W, H), pygame.SRCALPHA)
        dim.fill((4, 4, 14, int(200 * k)))
        surf.blit(dim, (0, 0))
        title = art.neon_text("КОМПЛЕКС ВОССТАНОВЛЕН", 30, PAL["neon_cyan"])
        surf.blit(title, (W // 2 - title.get_width() // 2, 110))
        por = art.marvin_portrait(int(self.t * 6) % 4 if self.credits_t < 3 else 0, False, "happy")
        surf.blit(por, (W // 2 - 48, 190))
        s = self.stats
        mins = int(s.get("time", 0) // 60)
        secs = int(s.get("time", 0) % 60)
        lines = [
            f"Время прохождения: {mins} мин {secs:02d} сек",
            f"Запусков программ: {s.get('runs', 0)}",
            f"Терминалов, где ты нашёл и исправил ошибки: {s.get('bugs', 0)}",
            f"Перезапусков Марвина: {s.get('deaths', 0)}",
        ]
        for i, l in enumerate(lines):
            ui.text(surf, l, (W // 2, 330 + i * 30), 18, PAL["text"], center=True)
        ui.text(surf, "Ты изучил: последовательность · циклы · условия · переменные · логику · функции · отладку",
                (W // 2, 470), 15, PAL["neon_green"], center=True)
        ui.text(surf, "CODEBOUND.IO — спасибо за игру!", (W // 2, 540), 18, PAL["neon_violet"], kind="title",
                center=True)
        if self.credits_t > 2.0:
            a = int(150 + 100 * math.sin(self.t * 4))
            ui.text(surf, "Нажми ENTER, чтобы вернуться в меню", (W // 2, 620), 14, PAL["text_dim"], center=True,
                    alpha=a)


def main():
    game = Game()
    asyncio.run(game.run())
    pygame.quit()
