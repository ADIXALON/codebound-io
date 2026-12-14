"""Собственный интерпретатор визуальных блоков.

Никакого eval/exec: программа — дерево Block, интерпретатор обходит его
генераторами. Каждый «поток» (скрипт под шапкой «когда нажат RUN») — это
генератор, который уступает управление при ожидании, поэтому циклы
не замораживают игру, а механизмы двигаются параллельно с программой.
"""
from .blocks import Block

STEP_TIME = 0.12        # пауза на каждом блоке (видно подсветку исполнения)
MAX_DEPTH = 40          # ограничение рекурсии «Моих блоков»
MAX_REPEAT = 10000


class ProgramError(Exception):
    def __init__(self, msg, block=None):
        super().__init__(msg)
        self.msg = msg
        self.block = block


class _Stop(Exception):
    pass


class Thread:
    def __init__(self, gen, root):
        self.gen = gen
        self.root = root
        self.block = None
        self.wait_t = 0.0
        self.wait_pred = None
        self.done = False
        self.paused = False


def fmt(v):
    if isinstance(v, bool):
        return "да" if v else "нет"
    if isinstance(v, float):
        if v.is_integer():
            return str(int(v))
        return f"{v:.2f}".rstrip("0").rstrip(".")
    return str(v)


class Interpreter:
    def __init__(self, ctx):
        self.ctx = ctx
        self.threads = []
        self.running = False
        self.error = None          # (сообщение, block)
        self.step_mode = False
        self.speed = 1.0
        self.defines = {}
        self.timer = 0.0
        self.run_count = 0
        self.finished_ok = False
        self.step_credit = 0

    # ------------------------------------------------------------------
    def start(self, roots):
        self.stop(silent=True)
        self.error = None
        self.finished_ok = False
        self.defines = {}
        flags = []
        for r in roots:
            if r.type == "define":
                name = str(r.inputs[0])
                self.defines[name] = r
            elif r.type == "flag":
                flags.append(r)
        if not flags:
            self.error = ("Нет стартового блока «когда нажат ▶ RUN». Программе неоткуда начать!", None)
            return False
        for f in flags:
            self.threads.append(Thread(self._run_chain(f.next, 0), f))
        self.running = True
        self.timer = 0.0
        self.run_count += 1
        self.ctx.on_program_start()
        return True

    def stop(self, silent=False):
        was = self.running
        for th in self.threads:
            try:
                th.gen.close()
            except Exception:
                pass
        self.threads = []
        self.running = False
        if was and not silent:
            self.ctx.on_program_stop()

    def request_step(self):
        paused = [th for th in self.threads if th.paused]
        for th in paused:
            th.paused = False
        if not paused:
            self.step_credit = 1   # шаг «запоминается», если блок ещё ждёт

    def active_uids(self):
        return {th.block.uid for th in self.threads if th.block is not None and not th.done}

    # ------------------------------------------------------------------
    def update(self, dt):
        if not self.running:
            return
        self.timer += dt
        for th in self.threads:
            if th.done:
                continue
            if th.paused:
                continue
            if th.wait_t > 0:
                th.wait_t -= dt * self.speed
                if th.wait_t > 0:
                    continue
            if th.wait_pred is not None:
                try:
                    ok = th.wait_pred()
                except ProgramError as e:
                    self._fail(e)
                    return
                if not ok:
                    continue
                th.wait_pred = None
            for _ in range(500):
                try:
                    tok = next(th.gen)
                except StopIteration:
                    th.done = True
                    th.block = None
                    break
                except _Stop:
                    self.stop()
                    self.ctx.log("Программа остановлена блоком «стоп».")
                    self.finished_ok = True
                    return
                except ProgramError as e:
                    self._fail(e)
                    return
                except Exception as e:  # защита от любых непредвиденных ошибок
                    self._fail(ProgramError(f"Внутренняя ошибка: {e}", th.block))
                    return
                kind = tok[0]
                if kind == "step":
                    th.block = tok[1]
                    th.wait_t = STEP_TIME
                    if self.step_mode:
                        if self.step_credit > 0:
                            self.step_credit -= 1
                        else:
                            th.paused = True
                    break
                if kind == "wait":
                    th.wait_t = max(0.0, tok[1])
                    break
                if kind == "until":
                    th.wait_pred = tok[1]
                    break
                if kind == "frame":
                    break
        if self.running and all(th.done for th in self.threads):
            self.running = False
            self.finished_ok = True
            self.ctx.on_program_finish()

    def _fail(self, e):
        self.error = (e.msg, e.block)
        self.stop(silent=True)
        self.ctx.on_program_error(e.msg)

    # ------------------------------------------------------------------
    def _run_chain(self, b, depth):
        while b is not None:
            yield from self._exec(b, depth)
            b = b.next

    def _exec(self, b, depth):
        t = b.type
        yield ("step", b)
        if t == "wait":
            secs = self.num(b, 0)
            if secs < 0:
                raise ProgramError("Нельзя ждать отрицательное время.", b)
            if secs > 60:
                raise ProgramError("Слишком долгое ожидание (больше 60 сек.).", b)
            yield ("wait", secs)
        elif t == "repeat":
            n = self.num(b, 0)
            if n < 0 or n > MAX_REPEAT:
                raise ProgramError(f"Число повторений должно быть от 0 до {MAX_REPEAT}.", b)
            for _ in range(int(n)):
                yield from self._run_chain(b.subs[0], depth)
                yield ("frame",)
        elif t == "forever":
            while True:
                yield from self._run_chain(b.subs[0], depth)
                yield ("frame",)
        elif t == "if":
            if self.cond(b, 0):
                yield from self._run_chain(b.subs[0], depth)
        elif t == "ifelse":
            if self.cond(b, 0):
                yield from self._run_chain(b.subs[0], depth)
            else:
                yield from self._run_chain(b.subs[1], depth)
        elif t == "wait_until":
            while not self.cond(b, 0):
                yield ("frame",)
        elif t == "repeat_until":
            guard = 0
            while not self.cond(b, 0):
                yield from self._run_chain(b.subs[0], depth)
                yield ("frame",)
                guard += 1
                if guard > 100000:
                    raise ProgramError("Цикл никогда не заканчивается.", b)
        elif t == "stop":
            raise _Stop()
        elif t == "var_set":
            name = self.varname(b, 0)
            self.ctx.set_var(name, self.num(b, 1), b)
        elif t == "var_change":
            name = self.varname(b, 0)
            self.ctx.set_var(name, self.ctx.get_var(name, b) + self.num(b, 1), b)
        elif t == "call":
            name = str(b.inputs[0])
            d = self.defines.get(name)
            if d is None:
                raise ProgramError(f"Мой блок «{name}» не описан. Добавь шапку «мой блок: {name}».", b)
            if depth >= MAX_DEPTH:
                raise ProgramError("Слишком глубокая рекурсия: блок вызывает сам себя без конца.", b)
            yield from self._run_chain(d.next, depth + 1)
        elif t == "print":
            self.ctx.log("» " + fmt(self.value(b, 0)))
        elif t == "breakpoint":
            self.step_mode = True
            self.ctx.log("Точка останова: пошаговый режим включён.")
        else:
            args = [self.value(b, i) for i in range(len(b.inputs))]
            res = self.ctx.action(t, args, b)
            if isinstance(res, (int, float)) and not isinstance(res, bool):
                if res > 0:
                    yield ("wait", res)
            elif callable(res):
                yield ("until", res)

    # ------------------------------------------------------------------
    def value(self, b, idx):
        v = b.inputs[idx]
        if isinstance(v, Block):
            return self.evaluate(v)
        return v

    def num(self, b, idx):
        v = self.value(b, idx)
        return self.to_num(v, b)

    def to_num(self, v, b):
        if isinstance(v, bool):
            return 1.0 if v else 0.0
        if isinstance(v, (int, float)):
            return float(v)
        try:
            return float(str(v).replace(",", ".").strip())
        except ValueError:
            raise ProgramError(f"«{v}» — не число.", b)

    def cond(self, b, idx):
        v = b.inputs[idx]
        if v is None:
            raise ProgramError("В блоке нет условия. Вставь в шестиугольное поле блок-условие.", b)
        return bool(self.evaluate(v)) if isinstance(v, Block) else bool(v)

    def varname(self, b, idx):
        v = b.inputs[idx]
        if not v:
            raise ProgramError("Не выбрана переменная.", b)
        return str(v)

    def evaluate(self, b):
        t = b.type
        if t == "gt":
            return self.num(b, 0) > self.num(b, 1)
        if t == "lt":
            return self.num(b, 0) < self.num(b, 1)
        if t == "eq":
            return abs(self.num(b, 0) - self.num(b, 1)) < 1e-9
        if t == "add":
            return self.num(b, 0) + self.num(b, 1)
        if t == "sub":
            return self.num(b, 0) - self.num(b, 1)
        if t == "mul":
            return self.num(b, 0) * self.num(b, 1)
        if t == "div":
            d = self.num(b, 1)
            if d == 0:
                raise ProgramError("Деление на ноль!", b)
            return self.num(b, 0) / d
        if t == "and":
            return self.cond(b, 0) and self.cond(b, 1)
        if t == "or":
            return self.cond(b, 0) or self.cond(b, 1)
        if t == "not":
            return not self.cond(b, 0)
        if t == "random":
            import random
            lo, hi = int(self.num(b, 0)), int(self.num(b, 1))
            if lo > hi:
                lo, hi = hi, lo
            return float(random.randint(lo, hi))
        if t == "var_get":
            return self.ctx.get_var(self.varname(b, 0), b)
        if t == "timer":
            return round(self.timer, 1)
        args = [self.value(b, i) for i in range(len(b.inputs))]
        return self.ctx.sense(t, args, b)
