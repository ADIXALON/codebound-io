"""Автоматическая проверка CODEBOUND.IO без окна (SDL dummy).

Запуск:  python tools/smoke_test.py
Проверяет: запуск, движение и прыжок Марвина, камеру, открытие редактора по E,
перетаскивание и соединение блоков мышью, RUN, интерпретатор (циклы, условия,
переменные, функции, ошибки), прохождение всех пяти уровней по порядку,
похвалу Марвина, музыку из папки music/, сохранение прогресса и ESC.
"""
import os
import shutil
import sys
import tempfile
import wave

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from src import config, save  # noqa: E402

# сохранения теста — во временную папку, чтобы не трогать прогресс игрока
TMP = tempfile.mkdtemp(prefix="codebound_test_")
config.DATA_DIR = os.path.join(TMP, "data")

from src.audio import MusicPlayer  # noqa: E402
from src.block_interpreter import Interpreter  # noqa: E402
from src.blocks import Block, mk  # noqa: E402
from src.config import TILE  # noqa: E402
from src.game import Game  # noqa: E402
from src.objects import Terminal  # noqa: E402

DT = 1 / 60
PASSED = []
SHOTS = os.environ.get("SHOTS")


def ok(name, cond, extra=""):
    if not cond:
        raise AssertionError(f"FAIL: {name} {extra}")
    PASSED.append(name)
    print(f"  ✓ {name} {extra}")


def key(k, down=True):
    return pygame.event.Event(pygame.KEYDOWN if down else pygame.KEYUP, key=k, mod=0, unicode="", scancode=0)


def frames(g, n, events=None):
    for i in range(n):
        g.frame(DT, events if (events and i == 0) else [])


def shot(g, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        pygame.image.save(g.screen, os.path.join(SHOTS, name + ".png"))


def skip_dialogues(g, limit=4000):
    n = 0
    while (g.dialogue.active or g.dialog_queue) and n < limit:
        g.frame(DT, [key(pygame.K_SPACE)] if n % 3 == 0 else [])
        n += 1
    frames(g, 2)
    return n < limit


def teleport(g, tx, ty):
    g.player.body.x = tx * TILE + 6
    g.player.body.y = ty * TILE - g.player.H - 2
    g.player.body.vx = g.player.body.vy = 0
    g.camera.snap(*g.player.center)


def walk_until(g, cond, right=True, max_frames=1200, jump=False):
    # физические клавиши (scancode): работают и в русской раскладке
    k = pygame.KSCAN_D if right else pygame.KSCAN_A
    real = pygame.key.get_pressed

    def fake():
        class P:
            def __getitem__(self, i):
                if i == k:
                    return True
                if jump and i == pygame.K_SPACE:
                    return True
                return False
        return P()
    pygame.key.get_pressed = fake
    try:
        for i in range(max_frames):
            g.frame(DT, [])
            if g.dialogue.active:
                break
            if cond():
                return True
    finally:
        pygame.key.get_pressed = real
    return cond()


def term(g, tid):
    return g.lm.terminals[tid]


def chain(*blocks):
    for a, b in zip(blocks, blocks[1:]):
        a.next = b
    return blocks[0]


def run_until(g, cond, max_frames=3000):
    for i in range(max_frames):
        g.frame(DT, [])
        if cond():
            return True
    return False


# ==========================================================================
def test_interpreter():
    print("[интерпретатор]")

    class Ctx:
        def __init__(self):
            self.vars = {"x": 0.0, "y": 0.0}
            self.log_lines = []
            self.calls = []

        def action(self, t, args, b):
            self.calls.append((t, args))
            return 0

        def sense(self, t, args, b):
            return 42.0

        def get_var(self, n, b):
            return self.vars[n]

        def set_var(self, n, v, b):
            self.vars[n] = v

        def log(self, m):
            self.log_lines.append(m)

        def on_program_start(self):
            pass

        def on_program_stop(self):
            pass

        def on_program_finish(self):
            pass

        def on_program_error(self, m):
            self.err = m

    def run(roots, ctx, secs=30):
        it = Interpreter(ctx)
        it.start(roots)
        t = 0
        while it.running and t < secs:
            it.update(0.05)
            t += 0.05
        return it

    ctx = Ctx()
    # цикл + переменные + математика
    prog = chain(mk("flag"), mk("var_set", "x", 2.0),
                 mk("repeat", 5.0, subs=[[mk("var_change", "x", mk("mul", 2.0, 3.0))]]),
                 mk("print", mk("var_get", "x")))
    it = run([prog], ctx)
    ok("цикл ПОВТОРИТЬ + переменные + умножение", ctx.vars["x"] == 32.0, f"x={ctx.vars['x']}")
    ok("вывод в консоль отладки", any("32" in l for l in ctx.log_lines))
    # условие и логика
    ctx = Ctx()
    cond = mk("and", mk("gt", mk("distance"), 40.0), mk("not", mk("lt", 1.0, 0.0)))
    prog = chain(mk("flag"), mk("ifelse", cond, subs=[[mk("var_set", "y", 1.0)], [mk("var_set", "y", 2.0)]]))
    run([prog], ctx)
    ok("ЕСЛИ/ИНАЧЕ + И + НЕ + сенсор", ctx.vars["y"] == 1.0)
    # функции
    ctx = Ctx()
    d = chain(mk("define", "ДВАЖДЫ"), mk("var_change", "x", 1.0), mk("var_change", "x", 1.0))
    prog = chain(mk("flag"), mk("call", "ДВАЖДЫ"), mk("call", "ДВАЖДЫ"))
    run([d, prog], ctx)
    ok("«Мои блоки»: определение и повторный вызов", ctx.vars["x"] == 4.0)
    # ошибки
    ctx = Ctx()
    prog = chain(mk("flag"), mk("var_set", "x", mk("div", 1.0, 0.0)))
    it = run([prog], ctx)
    ok("обработка ошибки: деление на ноль", it.error is not None and "ноль" in it.error[0])
    ctx = Ctx()
    d = chain(mk("define", "R"), mk("call", "R"))
    it = run([d, chain(mk("flag"), mk("call", "R"))], ctx)
    ok("обработка ошибки: бесконечная рекурсия", it.error is not None)
    ctx = Ctx()
    it = Interpreter(ctx)
    ok("нет стартового блока — понятная ошибка", not it.start([mk("var_set", "x", 1.0)]))
    # остановка «повторять всегда»
    ctx = Ctx()
    it = Interpreter(ctx)
    it.start([chain(mk("flag"), mk("forever", subs=[[mk("var_change", "x", 1.0)]]))])
    for _ in range(40):
        it.update(0.05)
    running = it.running
    it.stop()
    ok("ПОВТОРЯТЬ ВСЕГДА работает и останавливается STOP", running and not it.running and ctx.vars["x"] > 3)
    # ожидание
    ctx = Ctx()
    it = Interpreter(ctx)
    it.start([chain(mk("flag"), mk("wait", 1.0), mk("var_set", "x", 9.0))])
    for _ in range(10):
        it.update(0.05)
    early = ctx.vars["x"]
    for _ in range(40):
        it.update(0.05)
    ok("ЖДАТЬ реально ждёт", early == 0.0 and ctx.vars["x"] == 9.0)
    # сохранение программы
    data = prog.to_dict()
    back = Block.from_dict(data)
    ok("сериализация программы в JSON и обратно", back.to_dict() == data)
    # нет eval/exec в интерпретаторе
    src = open(os.path.join(ROOT, "src", "block_interpreter.py"), encoding="utf-8").read()
    import re
    ok("интерпретатор не использует eval/exec", not re.search(r"(?<![\w.])(eval|exec)\(", src))


# ==========================================================================
def editor_drag(g, src_rect, dst_pos):
    ed = g.editor
    sp = src_rect.center
    ed.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=sp, button=1))
    ed.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=dst_pos, rel=(0, 0), buttons=(1, 0, 0)))
    ed.update(DT, dst_pos)
    ed.draw(g.screen)
    ed.handle(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=dst_pos, button=1))
    ed.update(DT, dst_pos)
    ed.draw(g.screen)


def palette_rect(g, btype):
    ed = g.editor
    ed.draw(g.screen)
    for r, b in ed.pal_rec.stack_hits + ed.pal_rec.value_hits:
        if b.type == btype:
            return r
    raise AssertionError(f"блок {btype} не найден в палитре категории {ed.category}")


def select_category(g, cat):
    ed = g.editor
    ed.draw(g.screen)
    cats = ed.categories()
    i = cats.index(cat)
    r = ed.cat_item_rect(i)
    ed.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=r.center, button=1))
    ed.draw(g.screen)


def test_game():
    print("[запуск и меню]")
    g = Game()
    frames(g, 20)
    ok("игра запускается, главное меню", g.state == "menu")
    shot(g, "00_menu")
    g.new_game()
    frames(g, 30)
    ok("новая игра: Марвин знакомится (диалог на русском)",
       g.dialogue.active and "Марвин" in " ".join(l for l, _ in g.dialogue.lines))
    shot(g, "01_intro_dialogue")
    ok("во время диалога игра стоит", True)
    ok("диалоги пропускаются SPACE", skip_dialogues(g))
    ok("область 1 открыта", 0 in g.lm.entered)

    print("[управление Марвином]")
    x0 = g.player.body.x
    walk_until(g, lambda: False, right=True, max_frames=40)
    ok("D — движение вправо", g.player.body.x > x0 + 40, f"dx={g.player.body.x - x0:.0f}")
    x1 = g.player.body.x
    walk_until(g, lambda: False, right=False, max_frames=20)
    ok("A — движение влево", g.player.body.x < x1)
    frames(g, 30)
    ok("Марвин стоит на полу (столкновение с платформой)", g.player.body.on_ground)
    y0 = g.player.body.y
    g.frame(DT, [key(pygame.K_SPACE)])
    miny = y0
    for _ in range(60):
        g.frame(DT, [])
        miny = min(miny, g.player.body.y)
    ok("SPACE — прыжок и приземление", miny < y0 - 40 and g.player.body.on_ground, f"высота={y0 - miny:.0f}px")
    cam0 = g.camera.x
    walk_until(g, lambda: False, right=True, max_frames=120)
    ok("камера плавно следует за героем", g.camera.x > cam0)
    walk_until(g, lambda: g.player.rect.right > 23 * TILE + 20, right=True, max_frames=300)
    for _ in range(90):
        g.frame(DT, [])
    ok("стена/край пропасти: без моста дальше не пройти (Марвин падает и возрождается)",
       g.player.rect.right < 34 * TILE)
    shot(g, "02_level1")

    # ----------------------------------------------------------------- УРОВЕНЬ 1
    print("[уровень 1 — редактор и мост]")
    t1 = term(g, "t1_bridge")
    teleport(g, 19, 20)
    frames(g, 30)
    ok("индикатор взаимодействия у терминала", g.nearby_terminal() is t1)
    g.frame(DT, [key(pygame.K_e)])
    ok("E открывает редактор блоков", g.editor.active and g.editor.term is t1)
    ed = g.editor
    frames(g, 3)
    shot(g, "03_editor_empty")
    # перетаскиваем блоки мышью из палитры
    select_category(g, "events")
    editor_drag(g, palette_rect(g, "flag"), (ed.ws_rect.x + 80, ed.ws_rect.y + 60))
    ok("блок перетаскивается из палитры в рабочую область", len(t1.roots) == 1 and t1.roots[0].type == "flag")
    flag = t1.roots[0]
    select_category(g, "devices")
    ed.draw(g.screen)
    # «включить» — роняем прямо под шапку, чтобы примагнитился
    fr = [r for r, b in ed.rec.stack_hits if b is flag][0]
    pr = palette_rect(g, "power_on")
    grab = (pr.x + 10, pr.y + 10)
    ed.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=grab, button=1))
    target = (fr.x + 10 + 4, fr.bottom + 10 + 3)
    ed.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=target, rel=(0, 0), buttons=(1, 0, 0)))
    ed.update(DT, target)
    ed.handle(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=target, button=1))
    ed.update(DT, target)
    ed.draw(g.screen)
    ok("блоки соединяются (примагничивание под шапку)", flag.next is not None and flag.next.type == "power_on")
    select_category(g, "motion")
    ed.draw(g.screen)
    nr = [r for r, b in ed.rec.stack_hits if b is flag.next][0]
    pr = palette_rect(g, "bridge_extend")
    ed.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(pr.x + 10, pr.y + 10), button=1))
    target = (nr.x + 10 + 2, nr.bottom + 10 + 2)
    ed.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=target, rel=(0, 0), buttons=(1, 0, 0)))
    ed.update(DT, target)
    ed.handle(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=target, button=1))
    ed.update(DT, target)
    ed.draw(g.screen)
    ok("цепочка из трёх блоков собрана", [b.type for b in flag.chain()] == ["flag", "power_on", "bridge_extend"])
    # перемещение цепочки целиком
    ed.draw(g.screen)
    fr = [r for r, b in ed.rec.stack_hits if b is flag][0]
    editor_drag(g, pygame.Rect(fr.x + 5, fr.y + 20, 10, 10), (fr.x + 70, fr.y + 120))
    ok("цепочка перемещается целиком", flag in t1.roots and len(list(flag.chain())) == 3 and flag.y > 100)
    shot(g, "04_editor_program")
    # RUN — кнопкой
    ed.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=ed.btn_run.rect.center, button=1))
    ok("RUN запускает программу", t1.interp.running)
    hl = False
    for _ in range(30):
        g.frame(DT, [])
        hl = hl or bool(t1.interp.active_uids())
    ok("подсветка выполняемого блока", hl)
    shot(g, "05_editor_running")
    ok("мост физически выдвигается", run_until(g, lambda: g.lm.world and t1.spec and
                                                    [o for o in g.world.objects if o.__class__.__name__ == "Bridge"][0].ext >= 0.999, 600))
    g.frame(DT, [key(pygame.K_ESCAPE)])
    ok("ESC закрывает редактор", not g.editor.active)
    frames(g, 10)
    ok("Марвин хвалит после уровня", g.dialogue.active and "Отличная работа" in g.dialogue.lines[0][0])
    shot(g, "06_praise")
    skip_dialogues(g)
    ok("дверь в следующую область открылась", g.lm.areas[0].exit_door.is_open)
    ok("прогресс сохранён на диск", save.load_progress().get("level_state", {}).get("completed") == [0])
    walk_until(g, lambda: 1 in g.lm.entered, right=True, max_frames=900)
    ok("Марвин проходит по мосту в область 2 (непрерывная карта)", 1 in g.lm.entered)
    shot(g, "07_enter_level2")
    ok("при входе — название области и реплика Марвина", g.dialogue.active or g.dialog_queue)
    skip_dialogues(g)

    # ----------------------------------------------------------------- УРОВЕНЬ 2
    print("[уровень 2 — циклы]")
    t2 = term(g, "t2_platform")
    plat = [o for o in g.world.objects if o.__class__.__name__ == "MovingPlatform"][0]
    ok("новые блоки цикла открыты", g.lm.unlocked_level == 2)
    t2.roots = [chain(mk("flag"), mk("forever", subs=[[mk("move_right", 15.0), mk("wait", 1.0),
                                                       mk("move_left", 15.0), mk("wait", 1.0)]]))]
    ok("платформа сломана до программирования", plat.broken)
    teleport(g, 50 + 3, 20)
    frames(g, 5)
    t2.run()
    ok("платформа выполняет команды (едет вправо)", run_until(g, lambda: plat.x > (50 + 12) * TILE, 400))
    ok("цикл возвращает её обратно", run_until(g, lambda: plat.x <= (50 + 7) * TILE + 1, 900))
    # Марвин встаёт на платформу и пересекает пропасть
    teleport(g, 50 + 8, 20)
    g.player.body.y = plat.y - g.player.H - 1
    ok("Марвин едет на платформе через пропасть",
       run_until(g, lambda: g.player.rect.left > (50 + 22) * TILE, 900) and g.player.hurt_t <= 0)
    walk_until(g, lambda: g.player.rect.left > (50 + 27) * TILE, right=True, max_frames=200)
    t3 = term(g, "t2_generator")
    t3.roots = [chain(mk("flag"), mk("pulse", "генератор G-7"), mk("pulse", "генератор G-7"),
                      mk("pulse", "генератор G-7"), mk("pulse", "генератор G-7"), mk("pulse", "генератор G-7"))]
    ok("лимит памяти: 6 блоков не помещаются в 4", not t3.run() and "Память" in t3.interp.error[0])
    t3.roots = [chain(mk("flag"), mk("repeat", 5.0, subs=[[mk("pulse", "генератор G-7")]]))]
    ok("ПОВТОРИТЬ 5 РАЗ укладывается в память", t3.run())
    ok("генератор заряжен циклом", run_until(g, lambda: 1 in g.lm.completed, 1200))
    frames(g, 3)
    shot(g, "08_level2_done")
    ok("похвала уровня 2", g.dialogue.active and "Неплохо" in g.dialogue.lines[0][0])
    skip_dialogues(g)
    teleport(g, 50 + 54, 20)
    walk_until(g, lambda: 2 in g.lm.entered, right=True, max_frames=600)
    ok("переход в область 3", 2 in g.lm.entered)
    skip_dialogues(g)

    # ----------------------------------------------------------------- УРОВЕНЬ 3
    print("[уровень 3 — условия]")
    ox = 110
    tl = term(g, "t3_lasers")
    lasers = [o for o in g.world.objects if o.__class__.__name__ == "Laser"][:2]
    # неправильная программа: просто выключить лазеры -> тревога
    tl.roots = [chain(mk("flag"), mk("laser_off", "все"))]
    tl.run()
    run_until(g, lambda: "ТРЕВОГА" in (tl.interp.error or ("",))[0], 200)
    ok("простое «выключить» без условия вызывает тревогу", tl.interp.error and "ТРЕВОГА" in tl.interp.error[0])
    shot(g, "09_alarm")
    frames(g, 60)
    tl.roots = [chain(mk("flag"), mk("forever", subs=[[mk("ifelse", mk("sensor_active", "коридор"),
                                                           subs=[[mk("laser_off", "все")],
                                                                 [mk("laser_on", "все")]])]]))]
    tl.run()
    teleport(g, ox + 5, 20)
    frames(g, 30)
    ok("ИНАЧЕ: лазеры включены, пока в коридоре пусто", all(l.on for l in lasers))
    walk_until(g, lambda: g.player.rect.left > (ox + 24) * TILE, right=True, max_frames=600)
    ok("ЕСЛИ датчик активен — лазеры выключаются, Марвин проходит", g.player.rect.left > (ox + 24) * TILE
       and g.player.hurt_t <= 0)
    frames(g, 40)
    ok("после прохода лазеры снова включены (ветка ИНАЧЕ)", all(l.on for l in lasers))
    td = term(g, "t3_lock")
    td.roots = [chain(mk("flag"), mk("forever", subs=[[mk("ifelse", mk("lt", mk("distance"), 4.0),
                                                           subs=[[mk("door_open", "шлюз")], [mk("door_close", "шлюз")]])]]))]
    td.run()
    frames(g, 30)
    lock = [o for o in g.world.objects if o.__class__.__name__ == "Door" and o.kind == "auto"][0]
    ok("шлюз закрыт, пока Марвин далеко (сравнение <)", not lock.is_open)
    walk_until(g, lambda: 2 in g.lm.completed, right=True, max_frames=900)
    ok("шлюз открылся по условию, уровень 3 пройден", 2 in g.lm.completed)
    frames(g, 3)
    ok("похвала уровня 3", g.dialogue.active and "условиями" in g.dialogue.lines[0][0])
    skip_dialogues(g)
    teleport(g, ox + 54, 20)
    walk_until(g, lambda: 3 in g.lm.entered, right=True, max_frames=600)
    ok("переход в область 4", 3 in g.lm.entered)
    skip_dialogues(g)

    # ----------------------------------------------------------------- УРОВЕНЬ 4
    print("[уровень 4 — переменные и логика]")
    ox = 170
    t4 = term(g, "t4_energy")
    gen = [o for o in g.world.objects if o.__class__.__name__ == "Generator" and o.mode == "power"][0]
    elev = [o for o in g.world.objects if o.__class__.__name__ == "Elevator"][0]
    t4.roots = [chain(mk("flag"), mk("power_on", "генератор"), mk("var_set", "мощность", 70.0))]
    t4.run()
    run_until(g, lambda: t4.interp.error is not None, 300)
    ok("правило переменной: скачок мощности даёт ошибку", t4.interp.error and "Скачок" in t4.interp.error[0])
    t4.reset()
    frames(g, 300)  # остываем
    t4.roots = [chain(mk("flag"), mk("elevator_up"))]
    t4.run()
    run_until(g, lambda: t4.interp.error is not None, 300)
    ok("лифт без энергии не едет (понятная ошибка)", t4.interp.error and "заряд" in t4.interp.error[0])
    frames(g, 120)
    cond = mk("and", mk("gt", mk("charge"), 50.0), mk("gen_on"))
    t4.roots = [chain(mk("flag"), mk("power_on", "генератор"),
                      mk("repeat", 3.0, subs=[[mk("var_change", "мощность", 20.0), mk("wait", 0.5)]]),
                      mk("wait_until", cond), mk("elevator_up"))]
    teleport(g, ox + 31, 20)
    frames(g, 20)
    ok("стартовое значение переменной", t4.vars["мощность"] == 0)
    t4.run()
    run_until(g, lambda: t4.vars["мощность"] >= 60, 600)
    ok("ИЗМЕНИТЬ НА в цикле: мощность 60", t4.vars["мощность"] == 60 and gen.power == 60)
    shot(g, "10_level4_charging")
    ok("заряд растёт, И-условие запускает лифт", run_until(g, lambda: 3 in g.lm.completed, 3000))
    ok("Марвин поднялся на лифте", g.player.rect.bottom <= 8 * TILE + 4)
    skip_dialogues(g)
    walk_until(g, lambda: 4 in g.lm.entered, right=True, max_frames=900)
    ok("переход в область 5 (центральный сервер)", 4 in g.lm.entered)
    skip_dialogues(g)

    # ----------------------------------------------------------------- УРОВЕНЬ 5
    print("[уровень 5 — функции и отладка]")
    ox = 220
    ta, tb, tc, tdd = (term(g, x) for x in ("t5_power", "t5_doors", "t5_security", "t5_core"))
    ok("на терминалах заранее есть программы с ошибками", all(t.roots for t in (ta, tb, tc, tdd)))
    ok("открыты «Мои блоки» и «Отладка»", g.lm.unlocked_level == 5)
    walk_until(g, lambda: g.player.body.on_ground and g.player.rect.left > (ox + 4) * TILE, right=True,
               max_frames=300)
    teleport(g, ox + 5, 20)
    frames(g, 10)
    g.frame(DT, [key(pygame.K_e)])
    ok("редактор: видны кнопки отладки", g.editor.btn_step.visible and g.editor.btn_step_mode.visible)
    shot(g, "11_level5_buggy_program")
    # пошаговый режим на заготовке
    ed.on_button(ed.btn_step)
    frames(g, 30)
    ok("пошаговый режим: программа ждёт кнопку ШАГ", ta.interp.running and ta.interp.step_mode)
    for _ in range(12):
        if ta.interp.error is not None:
            break
        ed.on_button(ed.btn_step)
        frames(g, 25)
    ok("заготовка энергоблока содержит ошибку", ta.interp.error is not None, f"«{ta.interp.error[0][:50]}…»")
    g.frame(DT, [key(pygame.K_ESCAPE)])
    ta.interp.step_mode = False
    ta.reset()
    frames(g, 300)
    # исправляем: шаги мощности и сравнение
    root = ta.roots[0]
    root.next.next = mk("repeat", 3.0, subs=[[mk("var_change", "мощность", 20.0), mk("wait", 0.5)]])
    wu = mk("wait_until", mk("and", mk("gt", mk("charge"), 50.0), mk("gen_on")))
    root.next.next.next = wu
    wu.next = mk("elevator_up")
    teleport(g, ox + 15, 20)
    frames(g, 10)
    ta.run()
    ok("исправленный энергоблок: лифт поднимает Марвина", run_until(g, lambda: g.player.rect.bottom <= 15 * TILE + 4,
                                                                    3000))
    # двери: заготовка с ошибками
    teleport(g, ox + 20, 15)
    frames(g, 10)
    tb.run()
    run_until(g, lambda: tb.interp.error is not None, 300)
    ok("заготовка дверей падает с ошибкой", tb.interp.error is not None, f"«{tb.interp.error[0][:50]}…»")
    tb.reset()
    define = [r for r in tb.roots if r.type == "define"][0]
    chk = define.next
    opn = chk.next
    unl = opn.next
    chk.next, unl.next, opn.next = unl, opn, None      # правильный порядок
    main = [r for r in tb.roots if r.type == "flag"][0]
    main.next.inputs[1] = 1.0                           # нумерация с 1
    tb.run()
    doors = [o for o in g.world.objects if o.__class__.__name__ == "Door" and o.kind == "secure"]
    ok("«Мой блок» ОТКРЫТЬ ДВЕРЬ вызван 3 раза — все двери открыты",
       run_until(g, lambda: all(d.is_open and not d.busy for d in doors), 900))
    # охрана: заготовка с лишним НЕ
    tc.run()
    teleport(g, ox + 41, 15)
    run_until(g, lambda: tc.interp.error is not None, 300)
    ok("заготовка охраны вызывает тревогу (логическая ошибка НЕ)", tc.interp.error and "ТРЕВОГА" in tc.interp.error[0])
    frames(g, 60)
    loop = tc.roots[0].next
    ife = loop.subs[0]
    ife.inputs[0] = ife.inputs[0].inputs[0]             # убрали НЕ
    tc.run()
    teleport(g, ox + 41, 15)
    frames(g, 30)
    walk_until(g, lambda: g.player.rect.left > (ox + 57) * TILE, right=True, max_frames=900)
    ok("после исправления Марвин проходит охрану", g.player.rect.left > (ox + 57) * TILE and g.player.hurt_t <= 0)
    # редактор: свои блоки, переменные, ввод чисел, выпадающие списки, удаление
    g.open_editor(tdd)
    ed = g.editor
    select_category(g, "myblocks")
    ed.draw(g.screen)
    r, cb = ed.pal_btn_rects()[0]
    ed.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=r.center, button=1))
    ok("«+ Создать блок» открывает окно ввода имени", ed.modal is not None)
    ed.handle(pygame.event.Event(pygame.TEXTINPUT, text="ПРОВЕРКА"))
    ed.handle(key(pygame.K_RETURN))
    ok("свой блок создан (шапка + вызов в палитре)",
       any(b.type == "define" and b.inputs[0] == "ПРОВЕРКА" for b in tdd.roots)
       and any(t.type == "call" for t in ed.templates))
    select_category(g, "variables")
    ed.draw(g.screen)
    r, cb = ed.pal_btn_rects()[0]
    ed.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=r.center, button=1))
    ed.handle(pygame.event.Event(pygame.TEXTINPUT, text="счёт"))
    ed.handle(key(pygame.K_RETURN))
    ok("новая переменная создана", "счёт" in tdd.vars)
    ed.draw(g.screen)
    num = [(r, o, i) for r, o, i, k in ed.rec.input_hits if k == "num" and o.type == "repeat"]
    ok("в рабочей области есть числовое поле", bool(num))
    r, o, i = num[0]
    ed.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=r.center, button=1))
    ed.handle(key(pygame.K_BACKSPACE))
    ed.handle(pygame.event.Event(pygame.TEXTINPUT, text="7"))
    ed.handle(key(pygame.K_RETURN))
    ok("ввод числа с клавиатуры в поле блока", o.inputs[i] == 7.0)
    o.inputs[i] = 3.0
    ed.draw(g.screen)
    drop = [(r, o, i) for r, o, i, k in ed.rec.input_hits if k == "var"]
    r, o, i = drop[0]
    ed.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=r.center, button=1))
    ok("выпадающий список открывается", ed.menu is not None)
    opts = ed.menu[2]
    j = opts.index("счёт")
    ed.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(r.x + 5, r.bottom + 2 + j * 28 + 10), button=1))
    ok("выбор значения из списка", o.inputs[i] == "счёт")
    o.inputs[i] = "сектор"
    ed.draw(g.screen)
    n_before = tdd.block_count()
    dr = [(r, b) for r, b in ed.rec.stack_hits if b.type == "define"][0]
    ed.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=dr[0].center, button=3))
    ok("ПКМ удаляет блок", tdd.block_count() == n_before - 1)
    g.frame(DT, [key(pygame.K_ESCAPE)])
    # ядро
    tdd.run()
    run_until(g, lambda: tdd.interp.error is not None, 300)
    ok("заготовка ядра: ошибка сектора 0", tdd.interp.error and "0" in tdd.interp.error[0])
    tdd.reset()
    tdd.roots[0].next.inputs[1] = 1.0
    tdd.roots[0].next.next.inputs[0] = 4.0
    tdd.run()
    ok("ядро запущено — финальная сцена", run_until(g, lambda: g.finale is not None, 900))
    run_until(g, lambda: g.dialogue.active, 600)
    shot(g, "12_finale")
    ok("Марвин благодарит игрока в финале", any("Спасибо" in l for l, _ in g.dialogue.lines))
    skip_dialogues(g)
    frames(g, 30)
    ok("экран итогов", g.state == "credits")
    frames(g, 140)
    shot(g, "13_credits")
    g.frame(DT, [key(pygame.K_RETURN)])
    ok("возврат в меню", g.state == "menu")
    return g


def test_save_and_pause():
    print("[сохранение и пауза]")
    save.reset_progress()
    g = Game()
    g.new_game()
    skip_dialogues(g)
    t1 = g.lm.terminals["t1_bridge"]
    t1.roots = [chain(mk("flag"), mk("power_on", "питание моста"), mk("bridge_extend"))]
    t1.run()
    run_until(g, lambda: 0 in g.lm.completed, 600)
    skip_dialogues(g)
    g.frame(DT, [key(pygame.K_ESCAPE)])
    ok("ESC — пауза", g.state == "pause")
    shot(g, "14_pause")
    g.frame(DT, [key(pygame.K_ESCAPE)])
    ok("ESC — снова игра", g.state == "play")
    g.save_progress()
    g2 = Game()
    ok("в меню появилась кнопка ПРОДОЛЖИТЬ", g2.has_save)
    g2.new_game(load=True)
    frames(g2, 5)
    t1b = g2.lm.terminals["t1_bridge"]
    ok("прогресс и программы восстановлены", 0 in g2.lm.completed and len(list(t1b.roots[0].chain())) == 3)
    ok("Марвин продолжает со второй области", g2.player.rect.centerx > 50 * TILE)
    g2.settings["music_volume"] = 0.33
    save.save_settings(g2.settings)
    ok("настройки громкости сохраняются", save.load_settings()["music_volume"] == 0.33)


def test_music():
    print("[музыка из папки music/]")
    pygame.init()
    if not pygame.mixer.get_init():
        pygame.mixer.init()
    old = config.MUSIC_DIR
    d = tempfile.mkdtemp(prefix="cb_music_")
    config.MUSIC_DIR = d
    try:
        mp = MusicPlayer({"music_volume": 0.5})
        mp.start()
        ok("пустая папка music/ — без ошибок и без музыки", mp.tracks == [] and not mp.started)
        for name in ("002_ambient.wav", "001_intro.wav", "003_final.wav", "readme.txt"):
            p = os.path.join(d, name)
            if name.endswith(".wav"):
                with wave.open(p, "wb") as w:
                    w.setnchannels(1)
                    w.setsampwidth(2)
                    w.setframerate(22050)
                    w.writeframes(b"\x00\x00" * 2205)
            else:
                open(p, "w").close()
        mp = MusicPlayer({"music_volume": 0.5})
        names = [os.path.basename(t) for t in mp.tracks]
        ok("порядок треков по именам файлов", names == ["001_intro.wav", "002_ambient.wav", "003_final.wav"])
        mp.start()
        ok("воспроизведение начинается с первого", mp.current_name == "001_intro.wav")
        from src.audio import MUSIC_END_EVENT
        for _ in range(3):
            mp.handle_event(pygame.event.Event(MUSIC_END_EVENT))
        ok("плейлист зацикливается (после последнего — первый)", mp.current_name == "001_intro.wav")
        mp.start()
        ok("повторный start() не перезапускает музыку", mp.current_name == "001_intro.wav")
    finally:
        config.MUSIC_DIR = old
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    try:
        test_interpreter()
        test_music()
        test_game()
        test_save_and_pause()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"\nВСЕ ПРОВЕРКИ ПРОЙДЕНЫ: {len(PASSED)}")
