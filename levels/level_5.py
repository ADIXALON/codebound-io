"""УРОВЕНЬ 5 — SYSTEM FAILURE. Тема: функции, отладка, всё вместе.

Центральный сервер. Четыре терминала с ЗАРАНЕЕ НАПИСАННЫМИ программами,
в которых есть ошибки. Их нужно найти (пошаговый режим, замедление, консоль)
и исправить:
  A. Энергоблок: генератор + лифт (скачок мощности, неверное сравнение).
  B. Защищённые двери: «Мой блок» ОТКРЫТЬ ДВЕРЬ (неверный порядок, неверный счётчик).
  C. Охрана: лишний НЕ в условии.
  D. Центральное ядро: неверная начальная переменная и число повторений.
"""
from src import objects as O
from src.block_interpreter import ProgramError
from src.blocks import mk
from src.config import PAL, TILE

from .common import ElevatorReturn, generator_actions, power_rules, security_alarm

WIDTH = 80
UP = 15        # пол верхнего яруса (секции B–D)
GRACE = 1.0


def build(b, game):
    GY = b.GY
    w = b.world
    b.fill(0, 0, WIDTH - 1, 2)
    b.fill(0, 8, 2, b.world.h - 1)                         # уступ после двери LOOP DISTRICT
    b.floor(3, 16)
    b.fill(17, UP, WIDTH - 1, b.world.h - 1)               # массив верхнего яруса
    b.fill(WIDTH - 1, 0, WIDTH - 1, b.world.h - 1)         # правая стена
    b.fill(4, 4, 12, 9, "W")
    b.fill(60, 4, 66, 7, "W")
    b.fill(21, 4, 24, 7, "W")

    # ================================================================ A. Энергоблок
    gen = b.add(O.Generator(w, b.X(7), GY - 2, mode="power"))
    b.add(O.Battery(w, b.X(11), GY - 1, gen))
    elev = b.add(O.Elevator(w, b.X(14), GY, UP, 3))
    actions, sensors = generator_actions(gen, elev, need_charge=50)

    def preset_a():
        root = mk("flag")
        root.x, root.y = 20, 20
        cond = mk("lt", mk("charge"), 50.0)            # ОШИБКА: должно быть > 50
        chain = [mk("power_on", "генератор"),
                 mk("var_set", "мощность", 100.0),     # ОШИБКА: скачок мощности (+100) и перегрев
                 mk("wait_until", cond),
                 mk("elevator_up")]
        cur = root
        for c in chain:
            cur.next = c
            cur = c
        return [root]

    def reset_a(t):
        gen.on = False
        gen.power = 0
        gen.charge = 0
        gen.temp = 20
        gen.overheat_t = 0
        if not elev.ground_rider(game.player):
            elev.target = elev.y_bottom

    def on_top_a(p):
        return p.rect.bottom <= UP * TILE + 4 and p.rect.centerx > b.X(16) * TILE

    spec_a = dict(
        id="t5_power", title="Энергоблок сервера",
        task="Программа энергоблока повреждена: генератор перегревается, а лифт пытается ехать без энергии. "
             "Найди ошибки. Правила те же: мощность +20 за шаг максимум, выше 80 — перегрев; "
             "лифту нужен заряд > 50 и включённый генератор.",
        blocks=["power_on", "power_off", "elevator_up", "elevator_down", "charge", "gen_on", "gen_temp"],
        options={"power": ["генератор"]},
        vars={"мощность": 0.0},
        actions=actions, sensors=sensors, on_set_var=power_rules(gen),
        on_reset=reset_a, preset=preset_a,
        hint=lambda t: ("Включи «ПОШАГОВО» и жми «ШАГ ▸», чтобы увидеть, на каком блоке всё ломается."
                        if not t.used else
                        "Две ошибки: как поднимается мощность и какое сравнение стоит в «ждать пока»."),
        focus=((b.X(10)) * TILE, GY * TILE - 120),
        watch=[("заряд", lambda: round(gen.charge)), ("температура", lambda: round(gen.temp))],
    )
    b.terminal(4, GY - 1, spec_a)
    returner = ElevatorReturn(game, elev, lambda p: on_top_a(p) or elev.ground_rider(p))

    # ================================================================ B. Защищённые двери
    door_x = (26, 30, 34)
    doors = [b.door(x, UP - 4, 4, kind="secure") for x in door_x]

    def get_door(args, blk):
        try:
            n = int(round(float(args[0])))
        except (TypeError, ValueError):
            raise ProgramError("Номер двери должен быть числом.", blk)
        if n < 1 or n > 3:
            raise ProgramError(f"Двери №{n} не существует. Здесь двери 1, 2 и 3.", blk)
        return n, doors[n - 1]

    def d_check(t, args, blk):
        n, d = get_door(args, blk)
        if gen.charge < 30:
            raise ProgramError(f"Нет питания для двери {n}: заряд энергоблока {int(gen.charge)}%. "
                               "Сначала почини энергоблок.", blk)
        d.power_checked = True
        t.log(f"Дверь {n}: питание в норме.")
        game.audio.play("interact", 0.5)
        return 0.3

    def d_unlock(t, args, blk):
        n, d = get_door(args, blk)
        if not d.power_checked:
            raise ProgramError(f"Замок двери {n} заблокирован: сначала проверь питание этой двери!", blk)
        d.locked = False
        t.log(f"Дверь {n}: замок открыт.")
        game.audio.play("checkpoint", 0.5)
        return 0.3

    def d_open(t, args, blk):
        n, d = get_door(args, blk)
        if d.locked:
            raise ProgramError(f"Дверь {n} заперта: сначала «открыть замок двери {n}».", blk)
        d.open()
        return lambda: not d.busy

    def preset_b():
        define = mk("define", "ОТКРЫТЬ ДВЕРЬ")
        define.x, define.y = 20, 20
        define.next = mk("door_check", mk("var_get", "дверь"))
        define.next.next = mk("door_open_n", mk("var_get", "дверь"))        # ОШИБКА: порядок
        define.next.next.next = mk("door_unlock", mk("var_get", "дверь"))
        root = mk("flag")
        root.x, root.y = 20, 190
        loop = mk("repeat", 3.0, subs=[[mk("call", "ОТКРЫТЬ ДВЕРЬ"), mk("var_change", "дверь", 1.0)]])
        root.next = mk("var_set", "дверь", 0.0)                             # ОШИБКА: нумерация с 1
        root.next.next = loop
        return [define, root]

    def reset_b(t):
        for d in doors:
            if not d.is_open:
                d.locked = True
                d.power_checked = False

    spec_b = dict(
        id="t5_doors", title="Защищённые двери ядра",
        task="Три двери открываются одинаково: проверить питание -> открыть замок -> открыть дверь. "
             "Эти действия собраны в «Мой блок» ОТКРЫТЬ ДВЕРЬ, который вызывается в цикле. "
             "Но в программе две ошибки. Память терминала: 12 блоков.",
        blocks=["door_check", "door_unlock", "door_open_n"],
        vars={"дверь": 0.0}, preset=preset_b, limit=12,
        actions={"door_check": d_check, "door_unlock": d_unlock, "door_open_n": d_open},
        on_reset=reset_b,
        hint=lambda t: "Сравни порядок блоков в «Моём блоке» с заданием. И с какого номера начинаются двери?",
        focus=((b.X(30)) * TILE, UP * TILE - 70),
    )
    b.terminal(19, UP - 1, spec_b)

    # ================================================================ C. Охрана
    sensor = b.add(O.MotionSensor(w, b.X(49), 3, (b.X(44), UP - 4, b.X(55), UP - 1), "зал"))
    lasers = [b.add(O.Laser(w, b.X(47), 3, UP - 1, "A")),
              b.add(O.Laser(w, b.X(52), 3, UP - 1, "B"))]

    def pick(name, blk):
        if name in ("все", None, ""):
            return lasers
        for l in lasers:
            if l.name == name:
                return [l]
        raise ProgramError(f"Нет устройства «{name}».", blk)

    def l_on(t, args, blk):
        for l in pick(args[0], blk):
            l.set(True)
        return 0.0

    def l_off(t, args, blk):
        for l in pick(args[0], blk):
            l.set(False)
        return 0.0

    def lasers_reset(t=None):
        for l in lasers:
            l.set(True, sound=False)

    def preset_c():
        root = mk("flag")
        root.x, root.y = 20, 20
        cond = mk("not", mk("sensor_active", "зал"))            # ОШИБКА: лишний НЕ
        ife = mk("ifelse", cond, subs=[[mk("laser_off", "все")], [mk("laser_on", "все")]])
        root.next = mk("forever", subs=[[ife]])
        return [root]

    spec_c = dict(
        id="t5_security", title="Охрана серверного зала",
        task="Неисправная система безопасности выключает лазеры, когда в зале НИКОГО нет, — и тут же поднимает "
             "тревогу. Должно быть наоборот. Найди логическую ошибку в условии.",
        blocks=["laser_on", "laser_off", "sensor_active"],
        options={"laser": ["все", "A", "B"], "sensor": ["зал"]},
        actions={"laser_on": l_on, "laser_off": l_off},
        sensors={"sensor_active": lambda t, a, blk: sensor.active},
        preset=preset_c, on_reset=lasers_reset, on_stop=lambda t: lasers_reset(),
        hint=lambda t: "Прочитай условие вслух: «если НЕ датчик активен — выключить лазеры». Это то, что нужно?",
        focus=((b.X(49)) * TILE, UP * TILE - 120),
        watch=[("датчик «зал»", lambda: "АКТИВЕН" if sensor.active else "пусто")],
    )
    t_sec = b.terminal(40, UP - 1, spec_c)

    # ================================================================ D. Ядро
    core = b.add(O.Core(w, b.X(68), UP - 5))

    def sync(t, args, blk):
        try:
            n = int(round(float(args[0])))
        except (TypeError, ValueError):
            raise ProgramError("Номер сектора должен быть числом.", blk)
        if n < 1 or n > 4:
            raise ProgramError(f"Сектора {n} не существует (есть сектора 1–4).", blk)
        need = len(core.synced) + 1
        if n != need:
            if n in core.synced:
                raise ProgramError(f"Сектор {n} уже синхронизирован.", blk)
            raise ProgramError(f"Сектора синхронизируются по порядку: сейчас нужен сектор {need}.", blk)
        core.synced.append(n)
        core.state = "sync"
        game.audio.play("pulse", 0.6)
        t.log(f"Сектор {n} синхронизирован ({len(core.synced)}/4).")
        return 0.6

    def start_core(t, args, blk):
        if len(core.synced) < 4:
            raise ProgramError(f"Синхронизировано {len(core.synced)} из 4 секторов. Ядро не запустится.", blk)
        if not (gen.on and gen.charge > 70):
            raise ProgramError(f"Ядру нужен включённый генератор и заряд больше 70% (сейчас {int(gen.charge)}%).",
                               blk)
        core.state = "on"
        game.audio.play("core", 1.0)
        return 1.0

    def preset_d():
        root = mk("flag")
        root.x, root.y = 20, 20
        loop = mk("repeat", 3.0, subs=[[mk("sync_sector", mk("var_get", "сектор")),     # ОШИБКА: 3 вместо 4
                                        mk("var_change", "сектор", 1.0)]])
        root.next = mk("var_set", "сектор", 0.0)                                         # ОШИБКА: 0 вместо 1
        root.next.next = loop
        loop.next = mk("core_start")
        return [root]

    def reset_d(t):
        if core.state != "on":
            core.synced = []
            core.state = "off"

    spec_d = dict(
        id="t5_core", title="ЦЕНТРАЛЬНОЕ ЯДРО",
        task="Последний шаг. Синхронизируй сектора 1, 2, 3, 4 по порядку и запусти ядро. "
             "Ядру нужен заряд энергоблока больше 70%. В программе снова ошибки — отладь её.",
        blocks=["sync_sector", "core_start", "charge"],
        vars={"сектор": 0.0}, preset=preset_d,
        actions={"sync_sector": sync, "core_start": start_core},
        sensors={"charge": lambda t, a, blk: float(round(gen.charge))},
        on_reset=reset_d,
        hint=lambda t: "Используй «вывести (сектор)» из «Отладки» или пошаговый режим, чтобы увидеть значения.",
        focus=((b.X(70)) * TILE, UP * TILE - 110),
        watch=[("синхронизировано", lambda: f"{len(core.synced)}/4"), ("заряд", lambda: round(gen.charge))],
    )
    b.terminal(61, UP - 1, spec_d)

    # ---------------------------------------------------------------- декор
    for x in (5, 10, 15, 20, 37, 43, 58, 64, 72, 76):
        b.lamp(x, 3, PAL["neon_cyan"] if x > 55 else PAL["neon_violet"], flicker=x in (10, 37, 64))
    b.lamp(49, 3, PAL["neon_red"], radius=90)
    for x in range(21, 25, 1):
        b.rack(x, UP - 1, 50 + x)
    for x in (56, 57, 76, 77):
        b.rack(x, UP - 1, 70 + x)
    b.pipe_h(3, 3, 14, 4)
    b.pipe_h(17, 3, 60, 0, (70, 50, 90))
    b.pipe_h(17, 3, 60, 12, (50, 70, 100))
    b.cable(25, 3, 12, 40, 9)
    b.cable(58, 3, 8, 30, 2)
    b.monitor(38, UP - 1)
    b.monitor(39, UP - 1, broken=True)
    b.monitor(59, UP - 1)
    b.crate(3, GY - 1)
    b.sparks(16, 5)
    b.sparks(44, 4)
    b.steam(36, UP - 1)
    b.sign(4, 11, "SYSTEM FAILURE", PAL["neon_red"], 12, 0.7)
    b.sign(25, 3, "СЕРВЕРНАЯ", PAL["neon_cyan"], 8, 0.2)
    b.sign(62, 3, "CENTRAL CORE", PAL["neon_cyan"], 12, 0.1)

    st = {"power_ok": False, "doors_ok": False, "sec_ok": False, "passed_lasers": False}
    alarm = {"t": 0.0}

    def update(dt):
        returner.update(dt)
        p = game.player
        if not st["power_ok"] and on_top_a(p):
            st["power_ok"] = True
            game.toasts.add("Энергоблок восстановлен!", PAL["neon_green"])
            game.audio.play("success", 0.6)
            p.set_respawn(b.X(18) * TILE, (UP - 1) * TILE - 40)
        if not st["doors_ok"] and all(d.is_open for d in doors):
            st["doors_ok"] = True
            game.toasts.add("Защищённые двери открыты!", PAL["neon_green"])
            game.audio.play("success", 0.6)
            p.set_respawn(b.X(38) * TILE, (UP - 1) * TILE - 40)
        if not st["passed_lasers"] and p.rect.left > b.X(56) * TILE and p.rect.bottom <= UP * TILE + 4:
            st["passed_lasers"] = True
            st["sec_ok"] = True
            game.toasts.add("Охрана пропустила Марвина. Осталось ядро!", PAL["neon_green"])
            game.audio.play("success", 0.6)
            p.set_respawn(b.X(58) * TILE, (UP - 1) * TILE - 40)
        if p.hurt_t <= 0 and not st["passed_lasers"]:
            off_idle = any(not l.on for l in lasers) and not sensor.active
            alarm["t"] = alarm["t"] + dt if off_idle else 0.0
            if alarm["t"] > GRACE:
                alarm["t"] = 0.0
                security_alarm(game, t_sec, "лазеры отключены в пустом зале!", lasers_reset)

    def check():
        return core.state == "on"

    def apply_solved():
        core.state = "on"
        core.synced = [1, 2, 3, 4]

    return dict(
        title="SYSTEM FAILURE", name="Сектор E · Центральный сервер",
        checkpoint=(4, GY - 1),
        new_categories=["myblocks", "debug"],
        final=True,
        intro=[
            ("Центральный сервер. Сердце комплекса. Всё отключено... а программы на терминалах повреждены.", "worried"),
            ("В них есть ошибки. Найди и исправь. Новые инструменты: «Мои блоки», отладка, пошаговый режим и замедление.", "open"),
            ("Дальше я подсказываю меньше. Я в тебя верю.", "happy"),
        ],
        praise=[],
        check_complete=check, exit_door=None, apply_solved=apply_solved, update=update, core=core,
        objectives=lambda: [("Энергоблок и лифт", st["power_ok"]), ("Защищённые двери", st["doors_ok"]),
                            ("Система безопасности", st["sec_ok"]), ("Центральное ядро", core.state == "on")],
    )
