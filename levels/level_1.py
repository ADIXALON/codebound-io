"""УРОВЕНЬ 1 — ACCESS DENIED. Тема: основы, последовательность команд.

Коридор доступа A-1: сложенный мост над пропастью и терминал управления.
Нужно собрать программу: КОГДА НАЖАТ RUN -> ВКЛЮЧИТЬ ПИТАНИЕ -> ВЫДВИНУТЬ МОСТ.
"""
from src import objects as O
from src.block_interpreter import ProgramError
from src.config import PAL, TILE

WIDTH = 50


def build(b, game):
    GY = b.GY
    w = b.world
    # ---------------------------------------------------------------- геометрия
    b.fill(0, 0, WIDTH - 1, 2)          # потолок
    b.fill(0, 0, 1, b.world.h - 1)                 # левая стена
    b.floor(2, 23)
    b.pit(24, 33)
    b.floor(34, WIDTH - 1)
    b.fill(8, 3, 14, 3)                 # балка
    b.fill(28, 3, 31, 4)
    # окна в мёртвый город
    b.fill(4, 5, 8, 11, "W")
    b.fill(36, 5, 44, 12, "W")
    b.fill(17, 6, 21, 10, "W")
    # уступ с лестницей
    b.fill(9, 15, 12, 15, "-")
    b.fill(13, 15, 13, 19, "H")

    # ---------------------------------------------------------------- механизмы
    bridge = b.add(O.Bridge(w, b.X(24), GY, 10))
    exit_door = b.door(47, GY - 4, 4)

    def act_power_on(t, args, blk):
        if not bridge.powered:
            bridge.powered = True
            game.audio.play("power_up", 0.6)
        return 0.6

    def act_power_off(t, args, blk):
        bridge.powered = False
        game.audio.play("power_down", 0.6)
        if bridge.target > 0:
            bridge.retract()
        return 0.4

    def act_extend(t, args, blk):
        if not bridge.powered:
            raise ProgramError("Мост без питания! Команда «включить питание моста» должна стоять ВЫШЕ "
                               "команды «выдвинуть мост». Порядок важен.", blk)
        bridge.extend()
        return lambda: not bridge.busy

    def act_retract(t, args, blk):
        if not bridge.powered:
            raise ProgramError("Мост без питания — механизм не двигается.", blk)
        bridge.retract()
        return lambda: not bridge.busy

    def on_reset(t):
        bridge.powered = False
        bridge.ext = bridge.target = 0.0

    def hint(t):
        types = [x.type for x in t.all_blocks()]
        if bridge.ext >= 1:
            return "Мост выдвинут! Закрой редактор (ESC или ×) и проходи по мосту."
        if t.interp.error:
            return "Прочитай сообщение об ошибке (красная рамка), поменяй порядок блоков и снова нажми RUN."
        if "flag" not in types:
            return "Шаг 1. Перетащи жёлтый блок «когда нажат ▶ RUN» из палитры слева в рабочую область."
        flag = next(r for r in t.roots if r.type == "flag")
        chain = [x.type for x in flag.chain()]
        if len(chain) == 1:
            return "Шаг 2. Открой «Устройства» и прицепи «включить питание моста» ПОД жёлтый блок — он примагнитится."
        if "power_on" in chain and "bridge_extend" not in chain:
            return "Шаг 3. В категории «Движение» возьми «выдвинуть мост» и присоедини его снизу."
        if "bridge_extend" in chain and "power_on" not in chain:
            return "Мосту нужно питание. Добавь «включить питание моста» над «выдвинуть мост»."
        return "Шаг 4. Нажми ▶ RUN и смотри в окно LIVE справа: блоки подсвечиваются по мере выполнения."

    spec = dict(
        id="t1_bridge", title="Мост сектора A-1",
        task="Мост через пропасть сложен и обесточен. Собери программу: «когда нажат RUN» -> "
             "«включить питание моста» -> «выдвинуть мост». Команды выполняются сверху вниз.",
        blocks=["bridge_extend", "bridge_retract", "power_on", "power_off"],
        options={"power": ["питание моста"]},
        actions={"power_on": act_power_on, "power_off": act_power_off,
                 "bridge_extend": act_extend, "bridge_retract": act_retract},
        on_reset=on_reset, hint=hint,
        focus=((b.X(24) + 5) * TILE, GY * TILE - 40),
    )
    term = b.terminal(19, GY - 1, spec)

    # ---------------------------------------------------------------- декор
    for x, flick in ((5, False), (16, True), (22, False), (31, True), (40, False), (45, False)):
        b.lamp(x, 3, PAL["neon_blue"] if x % 2 else PAL["neon_violet"], flick)
    b.pipe_h(2, 3, 6, 4)
    b.pipe_h(15, 4, 9, 2, (70, 50, 90))
    b.pipe_v(15, 4, 4, 4)
    b.rack(2, GY - 1, 1)
    b.rack(3, GY - 1, 2)
    b.rack(15, GY - 1, 3)
    b.rack(16, GY - 1, 4)
    b.monitor(10, 14)
    b.crate(11, 14)
    b.crate(21, GY - 1)
    b.monitor(35, GY - 1, broken=True)
    b.crate(36, GY - 1)
    b.cable(24, 3, 10, 50, 3)
    b.cable(25, 3, 6, 30, 7)
    b.sparks(33, 5)
    b.fan(10, 12)
    b.fan(45, 13)
    b.sign(2, 13, "SECTOR A-1", PAL["neon_cyan"], 12, 0.2)
    b.sign(38, 14, "ДОСТУП ЗАПРЕЩЁН", PAL["neon_red"], 10, 0.6)
    b.sign(18, 12, "МОСТ: НЕТ ПИТАНИЯ", PAL["neon_amber"], 8, 0.4)
    b.sign(41, 4, "CODEBOUND", PAL["neon_pink"], 14, 0.3)

    def check():
        return bridge.ext >= 0.999 and bridge.powered

    def apply_solved():
        bridge.powered = True
        bridge.ext = bridge.target = 1.0

    return dict(
        title="ACCESS DENIED", name="Сектор A-1 · Коридор доступа",
        checkpoint=(4, GY - 1),
        new_categories=["events", "motion", "devices", "control"],
        intro=[
            ("Это коридор доступа A-1. Когда-то здесь ходили тысячи людей... а теперь только пыль и я.", "open"),
            ("Видишь пропасть? Мост через неё сложился, когда отключилось питание. Его можно запустить с терминала.", "open"),
            ("Подойди к терминалу и нажми E. Откроется редактор: собери программу из цветных блоков и нажми RUN.", "open"),
            ("Подсказка: всё начинается с жёлтого блока «когда нажат RUN». А дальше важен порядок: сначала питание, потом мост!", "happy"),
        ],
        praise=[
            ("Отличная работа! Мост снова работает. Кажется, у нас получается!", "happy"),
            ("Ты только что написал свою первую программу — последовательность команд, которые выполняются сверху вниз.", "open"),
            ("Дверь в генераторную открыта. Идём дальше!", "happy"),
        ],
        check_complete=check, exit_door=exit_door, apply_solved=apply_solved,
        objectives=lambda: [("Включить питание моста", bridge.powered), ("Выдвинуть мост", bridge.ext >= 0.999)],
        terminal=term,
    )
