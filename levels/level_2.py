"""УРОВЕНЬ 2 — LOW VOLTAGE. Тема: циклы и повторение.

Генераторная: сломанная платформа над пропастью и разряженный генератор.
* Платформу нужно заставить ездить туда-обратно (ПОВТОРЯТЬ ВСЕГДА + ЖДАТЬ).
* Генератору нужно 5 импульсов, а память терминала — 4 блока (ПОВТОРИТЬ N РАЗ).
"""
from src import objects as O
from src.block_interpreter import ProgramError
from src.config import PAL, TILE

WIDTH = 60


def build(b, game):
    GY = b.GY
    w = b.world
    b.fill(0, 0, WIDTH - 1, 2)
    b.floor(0, 6)
    b.pit(7, 24)
    b.floor(25, WIDTH - 1)
    # опоры и техэтаж
    b.fill(12, 3, 13, 4)
    b.fill(19, 3, 20, 4)
    b.fill(2, 6, 5, 10, "W")
    b.fill(9, 6, 22, 11, "W")
    b.fill(44, 5, 50, 11, "W")
    b.fill(27, 14, 31, 14, "-")
    b.fill(32, 14, 32, 19, "H")

    # ---------------------------------------------------------------- платформа
    plat = b.add(O.MovingPlatform(w, b.X(7), GY, 3, (b.X(7), b.X(22), GY, GY)))
    state = {"right_seen": False, "round_trip": False, "plat_prog": False}

    def check_n(args, blk):
        try:
            n = float(args[0])
        except (TypeError, ValueError):
            raise ProgramError("Нужно число клеток.", blk)
        if n < 0 or n > 30:
            raise ProgramError("Число клеток должно быть от 0 до 30.", blk)
        return int(round(n))

    def mv(dx_sign):
        def f(t, args, blk):
            n = check_n(args, blk)
            if plat.command_move(dx_sign * n, 0):
                t.log("Платформа упёрлась в край рельса (путь: 15 клеток).")
            return lambda: not plat.busy
        return f

    def plat_reset(t):
        plat.reset()
        state.update(right_seen=False, round_trip=False)

    def plat_stop(t):
        plat.tx_target, plat.ty_target = plat.x, plat.y

    def plat_hint(t):
        types = [x.type for x in t.all_blocks()]
        if state["round_trip"]:
            return "Платформа ходит по кругу! Закрой редактор и запрыгивай на неё, когда она рядом."
        if t.interp.error:
            return "Ошибка в программе: прочитай сообщение, исправь и снова RUN."
        if "forever" not in types:
            return "Платформа должна ездить ПОСТОЯННО. Возьми «повторять всегда» из «Управления» и вложи движение внутрь."
        if "wait" not in types:
            return "Добавь «ждать 2 сек.» после каждого движения — так ты успеешь запрыгнуть."
        if "move_left" not in types or "move_right" not in types:
            return "Внутри цикла нужно и «вправо на 15», и «влево на 15»."
        return "Нажми RUN. Цикл повторяет вложенные команды снова и снова."

    plat_spec = dict(
        id="t2_platform", title="Платформа-челнок B-2",
        task="Платформа сломана и дёргается на месте. Запрограммируй её ездить между краями пропасти: "
             "вправо на 15 клеток, ждать, влево на 15, ждать — и так ВСЕГДА. Успей запрыгнуть!",
        blocks=["move_right", "move_left"],
        actions={"move_right": mv(1), "move_left": mv(-1)},
        on_reset=plat_reset, on_stop=plat_stop, hint=plat_hint, limit=8,
        on_run=lambda t: state.update(plat_prog=True),
        focus=((b.X(15)) * TILE, GY * TILE - 60),
    )
    b.terminal(3, GY - 1, plat_spec)

    # ---------------------------------------------------------------- генератор
    gen = b.add(O.Generator(w, b.X(40), GY - 2, mode="pulse"))
    exit_door = b.door(57, GY - 4, 4)

    def act_pulse(t, args, blk):
        if gen.charge >= 100:
            t.log("Генератор уже заряжен на 100%.")
            return 0.2
        gen.pulse()
        t.log(f"Импульс! Заряд: {int(gen.charge)}%")
        return 0.6

    def gen_reset(t):
        gen.charge = 0.0

    def gen_hint(t):
        types = [x.type for x in t.all_blocks()]
        if gen.charge >= 100:
            return "Генератор заряжен! Закрой редактор."
        if t.interp.error:
            return "Исправь ошибку и запусти снова."
        if t.block_count() > 4:
            return "Слишком много блоков: в памяти только 4. Замени одинаковые команды циклом «повторить N раз»."
        if "repeat" not in types:
            return "Нужно 5 импульсов, а места — на 4 блока. «повторить 5 раз» с одним импульсом внутри — решение!"
        return "Проверь число повторений: один импульс = 20%. Сколько нужно до 100%?"

    gen_spec = dict(
        id="t2_generator", title="Генератор G-7",
        task="Генератор разряжен. Каждый импульс даёт 20% заряда. Но память терминала — всего 4 блока, "
             "пять одинаковых команд не поместятся. Используй цикл «повторить N раз».",
        blocks=["pulse"],
        options={"gen": ["генератор G-7"]},
        actions={"pulse": act_pulse},
        on_reset=gen_reset, hint=gen_hint, limit=4,
        focus=((b.X(40) + 1) * TILE, GY * TILE - 60),
        watch=[("заряд генератора", lambda: round(gen.charge))],
    )
    b.terminal(33, GY - 1, gen_spec)

    # ---------------------------------------------------------------- декор
    for x in (4, 10, 16, 23, 29, 36, 44, 51):
        b.lamp(x, 3, PAL["neon_amber"] if x % 3 == 0 else PAL["neon_blue"], flicker=x in (16, 36))
    b.pipe_h(0, 3, 12, 6)
    b.pipe_h(25, 4, 20, 0, (80, 60, 50))
    b.pipe_h(25, 4, 20, 14, (50, 70, 100))
    b.pipe_v(53, 3, 16, 4)
    b.pipe_v(54, 3, 16, 10, (80, 60, 50))
    b.cable(7, 3, 9, 60, 11)
    b.cable(15, 3, 10, 80, 12)
    b.steam(26, GY - 1)
    b.steam(48, GY - 1)
    b.sparks(24, 6)
    b.rack(46, GY - 1, 9)
    b.rack(47, GY - 1, 10)
    b.rack(28, 13, 11)
    b.crate(30, 13)
    b.monitor(29, 13)
    b.fan(36, 8)
    b.fan(37, 8)
    b.fan(38, 8)
    b.sign(2, 12, "LOW VOLTAGE", PAL["neon_amber"], 12, 0.5)
    b.sign(36, 12, "ГЕНЕРАТОРНАЯ G-7", PAL["neon_violet"], 10, 0.2)
    b.sign(9, 13, "!! НЕИСПРАВНОСТЬ ПЛАТФОРМЫ !!", PAL["neon_red"], 8, 0.7)

    def update(dt):
        if plat.broken or plat.auto_patrol:
            return
        if plat.x >= b.X(22) * TILE - 1:
            state["right_seen"] = True
        if state["right_seen"] and plat.x <= b.X(7) * TILE + 1:
            if not state["round_trip"]:
                state["round_trip"] = True
                game.toasts.add("Платформа сделала полный круг — цикл работает!", PAL["neon_green"])

    def check():
        return gen.charge >= 100 and state["round_trip"]

    def apply_solved():
        plat.broken = False
        plat.auto_patrol = True
        gen.charge = 100
        state["round_trip"] = True

    return dict(
        title="LOW VOLTAGE", name="Сектор B · Генераторная",
        checkpoint=(2, GY - 1),
        new_categories=["control"],
        intro=[
            ("Сектор B — генераторная. Напряжение почти на нуле... даже мои сервоприводы скрипят.", "open"),
            ("Платформа над пропастью сошла с ума и дёргается на месте. Её нужно заставить ездить туда-обратно, постоянно.", "worried"),
            ("А генератору нужно пять одинаковых импульсов. Писать одно и то же пять раз — скучно, да и память терминала крошечная.", "open"),
            ("В «Управлении» появились новые блоки: «повторить N раз», «повторять всегда» и «ждать». Циклы — наши лучшие друзья!", "happy"),
        ],
        praise=[
            ("Неплохо! Теперь мы можем управлять механизмами гораздо точнее.", "happy"),
            ("Цикл сделал работу за нас: одна команда внутри — и пять импульсов. Платформа ездит сама и не устаёт!", "open"),
            ("Генератор гудит, дверь открыта. Дальше — охраняемый сектор. Осторожнее там.", "open"),
        ],
        check_complete=check, exit_door=exit_door, apply_solved=apply_solved, update=update,
        objectives=lambda: [("Платформа ходит туда-обратно", state["round_trip"]),
                            (f"Генератор заряжен ({int(gen.charge)}%)", gen.charge >= 100)],
    )
