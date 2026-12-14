"""УРОВЕНЬ 4 — LOOP DISTRICT. Тема: переменные, математика, И / ИЛИ / НЕ.

Энергоузел: генератор, батарея и грузовой лифт на верхний ярус.
Мощность генератора — переменная «мощность». Её нельзя поднимать
больше чем на 20 за раз (защита от скачков), а выше 80 — перегрев.
Лифт поедет, только если ЗАРЯД > 50 И ГЕНЕРАТОР ВКЛЮЧЁН.
"""
from src import objects as O
from src.config import PAL, TILE

from .common import ElevatorReturn, generator_actions, power_rules

WIDTH = 50
UPPER = 8  # верх верхнего яруса


def build(b, game):
    GY = b.GY
    w = b.world
    b.fill(0, 0, WIDTH - 1, 2)
    b.floor(0, 29)
    b.fill(30, GY + 1, 32, b.world.h - 1)                 # дно шахты
    b.fill(33, UPPER, WIDTH - 1, b.world.h - 1)           # массив верхнего яруса
    b.fill(2, 5, 8, 11, "W")
    b.fill(19, 4, 27, 10, "W")
    b.fill(37, 3, 44, 6, "W")
    # балкон с лестницей (исследование)
    b.fill(2, 14, 6, 14, "-")
    b.fill(7, 14, 7, 19, "H")

    gen = b.add(O.Generator(w, b.X(13), GY - 2, mode="power"))
    bat = b.add(O.Battery(w, b.X(19), GY - 1, gen))
    elev = b.add(O.Elevator(w, b.X(30), GY, UPPER, 3))
    exit_door = b.door(48, UPPER - 4, 4)

    actions, sensors = generator_actions(gen, elev, need_charge=50)

    def on_reset(t):
        gen.on = False
        gen.power = 0
        gen.charge = 0
        gen.temp = 20
        gen.overheat_t = 0
        if not elev.at_top or not on_top(game.player):
            elev.target = elev.y_bottom

    def hint(t):
        types = [x.type for x in t.all_blocks()]
        if t.interp.error:
            return "Читай ошибку: в ней сказано, какое правило нарушено. Значения переменных — справа."
        if "var_set" not in types and "var_change" not in types:
            return "Мощность по умолчанию 0. Используй «изменить мощность на 20» в цикле — так скачков не будет."
        if "power_on" not in types:
            return "Не забудь включить генератор (категория «Устройства»)."
        if "and" not in types:
            return "Лифт требует ДВА условия сразу. Собери: < <заряд > 50> И <генератор включён?> >."
        return "Подсказка: «ждать пока <условие>» сам дождётся нужного заряда. Потом — «лифт: поднять наверх». Успей встать на лифт!"

    spec = dict(
        id="t4_energy", title="Энергоузел и грузовой лифт",
        task="Лифт поднимется, только если ЗАРЯД > 50 И генератор включён. Заряд растёт тем быстрее, "
             "чем больше переменная «мощность». Правила: поднимать мощность не больше чем на 20 за раз, "
             "выше 80 — перегрев.",
        blocks=["power_on", "power_off", "elevator_up", "elevator_down", "charge", "gen_on", "gen_temp"],
        options={"power": ["генератор"]},
        vars={"мощность": 0.0},
        actions=actions, sensors=sensors, on_set_var=power_rules(gen),
        on_reset=on_reset, hint=hint,
        focus=((b.X(22)) * TILE, GY * TILE - 120),
        watch=[("заряд батареи", lambda: round(gen.charge)), ("температура", lambda: round(gen.temp)),
               ("генератор", lambda: "ВКЛ" if gen.on else ("ПЕРЕГРЕВ" if gen.overheat_t > 0 else "выкл"))],
    )
    b.terminal(9, GY - 1, spec)

    def on_top(p):
        return p.rect.bottom <= UPPER * TILE + 4 and p.rect.centerx > b.X(29) * TILE

    returner = ElevatorReturn(game, elev, lambda p: on_top(p) or elev.ground_rider(p))

    # ---------------------------------------------------------------- декор
    for x in (4, 11, 17, 25, 36, 42, 47):
        b.lamp(x, 3, PAL["neon_green"] if x in (11, 17) else PAL["neon_blue"], flicker=x == 25)
    b.pipe_h(0, 3, 30, 10, (60, 90, 70))
    b.pipe_h(9, 4, 14, 20, (80, 60, 50))
    b.pipe_v(28, 3, 16, 6)
    b.cable(20, 3, 8, 50, 7)
    b.cable(33, 3, 14, 30, 8)
    b.rack(23, GY - 1, 31)
    b.rack(24, GY - 1, 32)
    b.rack(25, GY - 1, 33)
    b.rack(35, UPPER - 1, 34)
    b.monitor(3, 13)
    b.crate(4, 13)
    b.crate(27, GY - 1)
    b.fan(26, 12)
    b.fan(27, 12)
    b.steam(2, GY - 1)
    b.sparks(31, 4)
    b.sign(1, 12, "LOOP DISTRICT", PAL["neon_green"], 12, 0.3)
    b.sign(12, 12, "ЭНЕРГОУЗЕЛ", PAL["neon_amber"], 10, 0.2)
    b.sign(36, 7, "ГРУЗОВОЙ ЛИФТ ↑", PAL["neon_cyan"], 8, 0.0, kind="ui")
    b.sign(39, 4, "UPLINK", PAL["neon_pink"], 10, 0.5)

    def update(dt):
        returner.update(dt)

    def check():
        return on_top(game.player)

    def apply_solved():
        gen.on = True
        gen.power = 60
        gen.charge = 100
        elev.y = elev.target = elev.y_top

    return dict(
        title="LOOP DISTRICT", name="Сектор D · Энергоузел",
        checkpoint=(2, GY - 1),
        new_categories=["variables", "operators", "control"],
        intro=[
            ("LOOP DISTRICT — энергоузел. Отсюда питание расходилось по всему комплексу.", "open"),
            ("Лифт наверх поедет, только если заряд больше 50 И генератор включён. Мощность генератора хранится в переменной.", "open"),
            ("Переменные, математика, И, ИЛИ, НЕ — теперь всё это твоё. Следи за значениями в панели справа.", "happy"),
        ],
        praise=[
            ("Мы наверху! Ты управлял энергией как настоящий инженер.", "happy"),
            ("Переменная запомнила мощность, цикл поднимал её по шагам, а условие И проверило всё сразу. Вот это командная работа!", "open"),
            ("Впереди центральный сервер. Самое сложное ещё впереди...", "open"),
        ],
        check_complete=check, exit_door=exit_door, apply_solved=apply_solved, update=update,
        objectives=lambda: [(f"Заряд больше 50 ({int(gen.charge)}%)", gen.charge > 50),
                            ("Генератор включён", gen.on), ("Подняться на лифте", on_top(game.player))],
    )
