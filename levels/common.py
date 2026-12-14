"""Общие механики для уровней: тревога системы безопасности, генератор + лифт."""
from src.block_interpreter import ProgramError
from src.config import PAL


def security_alarm(game, term, reason, reset_devices):
    """Тревога: программа терминала останавливается, устройства возвращаются
    в безопасный режим, а Марвина «выбрасывает» к контрольной точке."""
    if term.interp.running:
        term.interp.stop(silent=True)
    term.status = "error"
    term.interp.error = ("ТРЕВОГА: " + reason, None)
    term.log("ТРЕВОГА: " + reason)
    reset_devices()
    game.audio.play("alarm", 0.9)
    game.camera_shake(6, 0.5)
    game.toasts.add("ТРЕВОГА! " + reason, PAL["neon_red"], 5.0)
    p = game.player
    game.world.particles.burst(p.rect.centerx, p.rect.centery, 30, PAL["neon_red"], 200)
    p.hurt()


def power_rules(gen, step_limit=20, max_power=200):
    """Хук для переменной «мощность»: защита от скачков и отрицательных значений."""

    def on_set_var(t, name, old, new, blk):
        if name != "мощность":
            return
        if new < 0:
            raise ProgramError("Мощность не может быть отрицательной.", blk)
        if new > max_power:
            raise ProgramError(f"Мощность {int(new)}? Генератор так не умеет.", blk)
        if new - old > step_limit + 1e-9:
            gen.trip()
            gen.power = 0
            t.vars["мощность"] = 0.0
            raise ProgramError(f"Скачок мощности: +{int(new - old)} за один раз! Защита сработала, генератор "
                               f"отключён. Повышай не больше чем на {step_limit} за шаг — используй цикл "
                               f"и «изменить мощность на ...».", blk)
        gen.power = new
    return on_set_var


def generator_actions(gen, elevator, need_charge=50):
    def power_on(t, args, blk):
        if gen.overheat_t > 0:
            raise ProgramError(f"Генератор остывает после перегрева ещё {gen.overheat_t:.0f} сек.", blk)
        gen.set_on(True)
        if gen.power <= 0:
            t.log("Генератор включён, но мощность = 0: заряд не растёт.")
        return 0.5

    def power_off(t, args, blk):
        gen.set_on(False)
        return 0.3

    def elev_up(t, args, blk):
        ok, msg = elevator.go_up()
        if not ok:
            raise ProgramError("Лифт не поднялся: " + msg, blk)
        return lambda: not elevator.busy

    def elev_down(t, args, blk):
        elevator.go_down()
        return lambda: not elevator.busy

    def requirement():
        ch = int(gen.charge)
        on = gen.on and gen.overheat_t <= 0
        if ch > need_charge and on:
            return True, ""
        parts = []
        if ch <= need_charge:
            parts.append(f"заряд {ch}% (нужно больше {need_charge}%)")
        if not on:
            parts.append("генератор выключен")
        return False, " и ".join(parts) + "."
    elevator.requirement = requirement

    actions = {"power_on": power_on, "power_off": power_off,
               "elevator_up": elev_up, "elevator_down": elev_down}
    sensors = {"charge": lambda t, a, b: float(round(gen.charge)),
               "gen_on": lambda t, a, b: bool(gen.on and gen.overheat_t <= 0),
               "gen_temp": lambda t, a, b: float(round(gen.temp))}
    return actions, sensors


class ElevatorReturn:
    """Если лифт уехал наверх без Марвина — через пару секунд возвращается."""

    def __init__(self, game, elevator, top_zone_check):
        self.game = game
        self.e = elevator
        self.t = 0.0
        self.check = top_zone_check

    def update(self, dt):
        e = self.e
        if e.at_top and not e.busy:
            p = self.game.player
            if self.check(p):
                self.t = 0.0
                return
            self.t += dt
            if self.t > 2.5:
                self.t = 0.0
                e.go_down()
                self.game.toasts.add("Лифт уехал без Марвина и вернулся вниз. Запусти программу ещё раз "
                                     "и успей встать на платформу!", PAL["neon_amber"], 4.5)
