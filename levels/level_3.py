"""УРОВЕНЬ 3 — DEAD SIGNAL. Тема: условия и ветвление (ЕСЛИ / ИНАЧЕ, сравнения).

Охраняемый коридор: лазерный барьер с датчиком движения и шлюз с дальномером.
Протокол безопасности: устройства можно отключать только по показаниям датчиков,
иначе — тревога. Поэтому простая команда «выключить» не сработает —
программа должна принимать решения сама.
"""
from src import objects as O
from src.block_interpreter import ProgramError
from src.config import PAL, TILE

from .common import security_alarm

WIDTH = 60
GRACE = 1.0


def build(b, game):
    GY = b.GY
    w = b.world
    b.fill(0, 0, WIDTH - 1, 2)
    b.floor(0, WIDTH - 1)
    b.fill(3, 6, 7, 11, "W")
    b.fill(24, 5, 30, 10, "W")
    b.fill(46, 5, 54, 11, "W")
    b.fill(33, 3, 37, 3)

    # ---------------------------------------------------------------- лазерный барьер
    sensor = b.add(O.MotionSensor(w, b.X(16), 3, (b.X(10), GY - 6, b.X(22), GY - 1), "коридор"))
    lasers = [b.add(O.Laser(w, b.X(15), 3, GY - 1, "№1")),
              b.add(O.Laser(w, b.X(19), 3, GY - 1, "№2"))]
    st = {"passed_lasers": False, "passed_door": False, "alarms": 0}

    def pick(name, blk):
        if name in ("все", None, ""):
            return lasers
        for l in lasers:
            if l.name == name:
                return [l]
        raise ProgramError(f"Нет устройства «{name}».", blk)

    def laser_off(t, args, blk):
        for l in pick(args[0], blk):
            l.set(False)
        return 0.0

    def laser_on(t, args, blk):
        for l in pick(args[0], blk):
            l.set(True)
        return 0.0

    def lasers_reset(t=None):
        for l in lasers:
            l.set(True, sound=False)

    def laser_hint(t):
        types = [x.type for x in t.all_blocks()]
        if st["passed_lasers"]:
            return "Лазерный коридор пройден! Иди к шлюзу."
        if t.interp.error and "ТРЕВОГА" in t.interp.error[0]:
            return "Лазеры были выключены, когда датчик никого не видел. Нужна ветка ИНАЧЕ, которая включает их обратно."
        if "forever" not in types:
            return "Датчик нужно проверять постоянно — значит, всё внутри «повторять всегда»."
        if "ifelse" not in types:
            return "Возьми «если ... то ... иначе». В шестиугольное поле вставь голубой «датчик ... активен?»."
        if "sensor_active" not in types:
            return "В условие «если» нужно вставить датчик из категории «Сенсоры»."
        return "ТО: выключить лазеры. ИНАЧЕ: включить лазеры. Запусти и проходи через коридор!"

    laser_spec = dict(
        id="t3_lasers", title="Лазерный барьер C-3",
        task="Протокол безопасности: лазеры можно выключать ТОЛЬКО пока датчик коридора видит движение. "
             "Если лазеры выключены, а в коридоре никого нет — тревога. Программа должна сама решать: "
             "ЕСЛИ датчик активен — выключить, ИНАЧЕ — включить.",
        blocks=["laser_on", "laser_off", "sensor_active"],
        options={"laser": ["все", "№1", "№2"], "sensor": ["коридор"]},
        actions={"laser_on": laser_on, "laser_off": laser_off},
        sensors={"sensor_active": lambda t, a, blk: sensor.active},
        on_reset=lasers_reset, on_stop=lambda t: lasers_reset(), hint=laser_hint,
        focus=((b.X(17)) * TILE, GY * TILE - 90),
        watch=[("датчик «коридор»", lambda: "АКТИВЕН" if sensor.active else "пусто")],
    )
    t_laser = b.terminal(3, GY - 1, laser_spec)

    # ---------------------------------------------------------------- шлюз
    lock = b.door(40, GY - 4, 4, kind="auto")
    exit_door = b.door(57, GY - 4, 4)
    lock_state = {"far_open": 0.0}

    def distance():
        p = game.player
        return round(abs(p.rect.centerx - (lock.x + 16)) / TILE, 1)

    def door_open(t, args, blk):
        lock.open()
        return 0.0

    def door_close(t, args, blk):
        lock.close()
        return 0.0

    def door_hint(t):
        types = [x.type for x in t.all_blocks()]
        if st["passed_door"]:
            return "Шлюз пройден!"
        if t.interp.error and "ТРЕВОГА" in t.interp.error[0]:
            return "Шлюз был открыт, когда Марвин был далеко. Открывай, только если расстояние < 4, иначе закрывай."
        if "lt" not in types and "gt" not in types:
            return "Нужно сравнение. Зелёный блок «( ) < ( )» из «Операторов» + «расстояние до Марвина» внутри."
        return "Внутри «повторять всегда»: ЕСЛИ расстояние < 4 — открыть шлюз, ИНАЧЕ — закрыть."

    door_spec = dict(
        id="t3_lock", title="Шлюз C-4",
        task="Шлюз должен открываться только когда Марвин рядом: расстояние меньше 4 клеток. "
             "Если шлюз открыт, а рядом никого — тревога. Используй сравнение (<, >, =) и ЕСЛИ/ИНАЧЕ.",
        blocks=["door_open", "door_close", "distance"],
        options={"door": ["шлюз"]},
        actions={"door_open": door_open, "door_close": door_close},
        sensors={"distance": lambda t, a, blk: distance()},
        on_reset=lambda t: lock.close(), on_stop=lambda t: lock.close(), hint=door_hint,
        focus=((b.X(38)) * TILE, GY * TILE - 70),
        watch=[("расстояние до Марвина", distance)],
    )
    t_door = b.terminal(27, GY - 1, door_spec)

    # ---------------------------------------------------------------- декор
    for x in (2, 9, 24, 31, 44, 52):
        b.lamp(x, 3, PAL["neon_violet"], flicker=x == 31)
    b.lamp(13, 3, PAL["neon_red"], radius=90)
    b.lamp(21, 3, PAL["neon_red"], radius=90)
    b.pipe_h(0, 3, 10, 4)
    b.pipe_h(22, 3, 18, 8, (70, 50, 90))
    b.cable(31, 3, 8, 40, 4)
    b.rack(8, GY - 1, 21)
    b.rack(25, GY - 1, 22)
    b.rack(32, GY - 1, 23)
    b.rack(33, GY - 1, 24)
    b.monitor(29, GY - 1)
    b.monitor(44, GY - 1, broken=True)
    b.crate(45, GY - 1)
    b.fan(47, 13)
    b.sparks(36, 4)
    b.sign(1, 13, "DEAD SIGNAL", PAL["neon_violet"], 12, 0.4)
    b.sign(11, 12, "ВНИМАНИЕ: ЛАЗЕРЫ", PAL["neon_red"], 8, 0.5)
    b.sign(35, 12, "ШЛЮЗ C-4", PAL["neon_cyan"], 10, 0.1)

    alarm_t = {"laser": 0.0, "door": 0.0}

    def update(dt):
        p = game.player
        if p.hurt_t > 0:
            return
        if not st["passed_lasers"] and p.rect.left > b.X(23) * TILE:
            st["passed_lasers"] = True
            game.player.set_respawn(b.X(25) * TILE, (GY - 1) * TILE - 40)
            game.toasts.add("Лазерный коридор пройден!", PAL["neon_green"])
            game.audio.play("checkpoint")
        if not st["passed_door"] and p.rect.left > (lock.x + 40):
            st["passed_door"] = True
        # правило безопасности для лазеров
        if not st["passed_door"] and (not st["passed_lasers"] or t_laser.interp.running):
            off_idle = any(not l.on for l in lasers) and not sensor.active
            alarm_t["laser"] = alarm_t["laser"] + dt if off_idle else 0.0
            if alarm_t["laser"] > GRACE:
                alarm_t["laser"] = 0.0
                st["alarms"] += 1
                st["passed_lasers"] = False
                game.player.set_respawn(b.X(1) * TILE, (GY - 1) * TILE - 40)
                security_alarm(game, t_laser, "лазеры отключены, хотя датчик никого не видит! "
                               "Марвина вернули к началу сектора.", lasers_reset)
        # правило для шлюза
        if not st["passed_door"]:
            far = lock.is_open and distance() >= 5
            alarm_t["door"] = alarm_t["door"] + dt if far else 0.0
            if alarm_t["door"] > GRACE:
                alarm_t["door"] = 0.0
                st["alarms"] += 1
                lock.alarm_t = 1.0
                security_alarm(game, t_door, "шлюз открыт, а рядом никого!", lambda: lock.close())

    def check():
        return st["passed_door"]

    def apply_solved():
        st["passed_lasers"] = st["passed_door"] = True
        for l in lasers:
            l.set(False, sound=False)
        lock.set_open_instant(True)

    return dict(
        title="DEAD SIGNAL", name="Сектор C · Охраняемый коридор",
        checkpoint=(1, GY - 1),
        new_categories=["sensors", "operators", "control"],
        intro=[
            ("Сектор C — охраняемый коридор. Система безопасности всё ещё работает... и очень нервничает.", "worried"),
            ("Лазеры можно выключать, только когда датчик видит движение. Выключишь без причины — тревога, и нас выкинет назад.", "open"),
            ("Значит, программа должна сама принимать решения. Для этого есть «если... то... иначе», сенсоры и сравнения.", "open"),
        ],
        praise=[
            ("Вот это да! Ты быстро разобрался с условиями. Продолжаем!", "happy"),
            ("Теперь программа не просто выполняет команды по порядку — она смотрит на мир и выбирает ветку.", "open"),
        ],
        check_complete=check, exit_door=exit_door, apply_solved=apply_solved, update=update,
        objectives=lambda: [("Пройти лазерный коридор", st["passed_lasers"]), ("Пройти шлюз", st["passed_door"])],
    )
