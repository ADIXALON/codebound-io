"""Определения визуальных блоков и структура программы.

Программа хранится как дерево узлов Block (а не как текст):
  * next   — следующий блок в цепочке;
  * subs   — вложенные цепочки (тело цикла, ветви ЕСЛИ/ИНАЧЕ);
  * inputs — значения полей: число/строка либо вложенный блок-репортёр.
"""
import copy

# Формы блоков
HAT, CMD, C, E, REPORTER, BOOL = "hat", "cmd", "c", "e", "reporter", "bool"


class Inp:
    """Описание поля ввода внутри блока."""

    def __init__(self, kind, default=None, options=None):
        self.kind = kind          # num | text | bool | drop | var | label
        self.default = default
        self.options = options    # ключ списка вариантов в контексте терминала


class BlockDef:
    def __init__(self, bid, category, shape, parts, cap=False, level=1, help_text="", parts2=None):
        self.id = bid
        self.category = category
        self.shape = shape
        self.parts = parts          # строки и Inp
        self.parts2 = parts2        # подпись второй ветки (ИНАЧЕ)
        self.cap = cap              # нельзя присоединить блок снизу
        self.level = level          # уровень, с которого блок появляется
        self.help = help_text

    @property
    def inputs(self):
        return [p for p in self.parts if isinstance(p, Inp)]

    @property
    def mouths(self):
        return {C: 1, E: 2}.get(self.shape, 0)


def N(d=0):
    return Inp("num", d)


def T(d=""):
    return Inp("text", d)


def B():
    return Inp("bool")


def D(opt, d=None):
    return Inp("drop", d, opt)


def V(d=None):
    return Inp("var", d)


DEFS = {}


def _d(*a, **k):
    bd = BlockDef(*a, **k)
    DEFS[bd.id] = bd
    return bd


# ---------------------------------------------------------------- События
_d("flag", "events", HAT, ["когда нажат ▶ RUN"], help_text="Старт программы. Всё, что прикреплено снизу, выполняется по порядку.")

# ---------------------------------------------------------------- Движение
_d("bridge_extend", "motion", CMD, ["выдвинуть мост"], help_text="Мост выезжает над пропастью.")
_d("bridge_retract", "motion", CMD, ["убрать мост"])
_d("move_right", "motion", CMD, ["двигаться вправо на", N(3), "кл."], help_text="Сдвигает механизм вправо на N клеток.")
_d("move_left", "motion", CMD, ["двигаться влево на", N(3), "кл."])
_d("move_up", "motion", CMD, ["подняться на", N(2), "кл."])
_d("move_down", "motion", CMD, ["опуститься на", N(2), "кл."])
_d("elevator_up", "motion", CMD, ["лифт: поднять наверх"], help_text="Лифт поднимается, если хватает энергии.")
_d("elevator_down", "motion", CMD, ["лифт: опустить вниз"])

# ---------------------------------------------------------------- Устройства
_d("power_on", "devices", CMD, ["включить", D("power")])
_d("power_off", "devices", CMD, ["выключить", D("power")])
_d("pulse", "devices", CMD, ["подать импульс в", D("gen")], help_text="Один импульс заряжает генератор на 20%.")
_d("laser_on", "devices", CMD, ["включить лазер", D("laser")])
_d("laser_off", "devices", CMD, ["выключить лазер", D("laser")])
_d("door_open", "devices", CMD, ["открыть", D("door")])
_d("door_close", "devices", CMD, ["закрыть", D("door")])
_d("door_check", "devices", CMD, ["проверить питание двери", N(1)])
_d("door_unlock", "devices", CMD, ["открыть замок двери", N(1)])
_d("door_open_n", "devices", CMD, ["открыть дверь №", N(1)])
_d("sync_sector", "devices", CMD, ["синхронизировать сектор", N(1)])
_d("core_start", "devices", CMD, ["запустить центральное ядро"])

# ---------------------------------------------------------------- Управление
_d("wait", "control", CMD, ["ждать", N(1), "сек."], level=2, help_text="Пауза: программа ждёт N секунд.")
_d("repeat", "control", C, ["повторить", N(3), "раз"], level=2, help_text="Выполняет вложенные блоки N раз.")
_d("forever", "control", C, ["повторять всегда"], cap=True, level=2, help_text="Бесконечный цикл.")
_d("if", "control", C, ["если", B(), "то"], level=3, help_text="Выполняет вложенные блоки, только если условие истинно.")
_d("ifelse", "control", E, ["если", B(), "то"], parts2=["иначе"], level=3, help_text="Две ветки: ТО — если истинно, ИНАЧЕ — если ложно.")
_d("wait_until", "control", CMD, ["ждать пока", B()], level=4)
_d("repeat_until", "control", C, ["повторять пока не", B()], level=4)
_d("stop", "control", CMD, ["стоп программа"], cap=True, level=1)

# ---------------------------------------------------------------- Сенсоры
_d("sensor_active", "sensors", BOOL, ["датчик", D("sensor"), "активен?"])
_d("distance", "sensors", REPORTER, ["расстояние до Марвина"])
_d("charge", "sensors", REPORTER, ["заряд батареи"])
_d("gen_on", "sensors", BOOL, ["генератор включён?"])
_d("gen_temp", "sensors", REPORTER, ["температура генератора"])
_d("timer", "sensors", REPORTER, ["таймер"])

# ---------------------------------------------------------------- Операторы
_d("gt", "operators", BOOL, [N(0), ">", N(50)], level=3)
_d("lt", "operators", BOOL, [N(0), "<", N(50)], level=3)
_d("eq", "operators", BOOL, [N(0), "=", N(50)], level=3)
_d("add", "operators", REPORTER, [N(0), "+", N(0)], level=4)
_d("sub", "operators", REPORTER, [N(0), "−", N(0)], level=4)
_d("mul", "operators", REPORTER, [N(0), "×", N(0)], level=4)
_d("div", "operators", REPORTER, [N(0), "÷", N(1)], level=4)
_d("and", "operators", BOOL, [B(), "И", B()], level=4)
_d("or", "operators", BOOL, [B(), "ИЛИ", B()], level=4)
_d("not", "operators", BOOL, ["НЕ", B()], level=4)
_d("random", "operators", REPORTER, ["случайное от", N(1), "до", N(10)], level=4)

# ---------------------------------------------------------------- Переменные
_d("var_get", "variables", REPORTER, [V()], level=4)
_d("var_set", "variables", CMD, ["задать", V(), "=", N(0)], level=4)
_d("var_change", "variables", CMD, ["изменить", V(), "на", N(1)], level=4)

# ---------------------------------------------------------------- Мои блоки
_d("define", "myblocks", HAT, ["мой блок:", Inp("label")], level=5)
_d("call", "myblocks", CMD, [Inp("label")], level=5)

# ---------------------------------------------------------------- Отладка
_d("print", "debug", CMD, ["вывести", T("привет")], level=5, help_text="Печатает значение в консоль отладки.")
_d("breakpoint", "debug", CMD, ["точка останова"], level=5, help_text="Ставит программу на паузу (пошаговый режим).")


CATEGORY_ORDER = ["events", "motion", "devices", "control", "sensors", "operators",
                  "variables", "myblocks", "debug"]

# Категории, открывающиеся с уровнем (сохраняются и на следующих уровнях)
CATEGORY_UNLOCK = {
    "events": 1, "motion": 1, "devices": 1, "control": 1,
    "sensors": 3, "operators": 3, "variables": 4, "myblocks": 5, "debug": 5,
}


# ==========================================================================
class Block:
    __slots__ = ("type", "inputs", "next", "subs", "x", "y", "uid")
    _uid = 0

    def __init__(self, btype, inputs=None):
        d = DEFS[btype]
        self.type = btype
        if inputs is None:
            inputs = [copy.copy(i.default) for i in d.inputs]
        self.inputs = list(inputs)
        self.next = None
        self.subs = [None] * d.mouths
        self.x = 0.0
        self.y = 0.0
        Block._uid += 1
        self.uid = Block._uid

    @property
    def d(self):
        return DEFS[self.type]

    @property
    def shape(self):
        return DEFS[self.type].shape

    def is_stack(self):
        return self.shape in (HAT, CMD, C, E)

    def is_value(self):
        return self.shape in (REPORTER, BOOL)

    def chain(self):
        b = self
        while b is not None:
            yield b
            b = b.next

    def tail(self):
        b = self
        while b.next is not None:
            b = b.next
        return b

    def walk(self):
        """Все узлы поддерева: этот блок, его поля, вложения и следующие."""
        for b in self.chain():
            yield b
            for inp in b.inputs:
                if isinstance(inp, Block):
                    yield from inp.walk()
            for s in b.subs:
                if s is not None:
                    yield from s.walk()

    def clone(self):
        nb = Block(self.type, [i.clone() if isinstance(i, Block) else copy.copy(i) for i in self.inputs])
        nb.subs = [s.clone() if s is not None else None for s in self.subs]
        nb.next = self.next.clone() if self.next is not None else None
        nb.x, nb.y = self.x, self.y
        return nb

    def clone_single(self):
        """Копия блока вместе с полями и вложенными цепочками, но без next."""
        nxt = self.next
        self.next = None
        try:
            return self.clone()
        finally:
            self.next = nxt

    # ---------------------------------------------------------- сохранение
    def to_dict(self):
        return {
            "t": self.type,
            "in": [i.to_dict() if isinstance(i, Block) else i for i in self.inputs],
            "subs": [s.to_dict() if s is not None else None for s in self.subs],
            "next": self.next.to_dict() if self.next is not None else None,
            "x": round(self.x), "y": round(self.y),
        }

    @staticmethod
    def from_dict(d):
        if d is None or d.get("t") not in DEFS:
            return None
        b = Block(d["t"])
        ins = d.get("in", [])
        for k in range(min(len(ins), len(b.inputs))):
            v = ins[k]
            b.inputs[k] = Block.from_dict(v) if isinstance(v, dict) else v
        subs = d.get("subs", [])
        for k in range(min(len(subs), len(b.subs))):
            b.subs[k] = Block.from_dict(subs[k])
        b.next = Block.from_dict(d.get("next"))
        b.x, b.y = d.get("x", 0), d.get("y", 0)
        return b


def make_chain(*blocks):
    """Утилита для заготовок: связывает блоки цепочкой и возвращает первый."""
    for a, b in zip(blocks, blocks[1:]):
        a.next = b
    return blocks[0]


def mk(btype, *inputs, subs=None):
    b = Block(btype)
    for i, v in enumerate(inputs):
        if i < len(b.inputs):
            b.inputs[i] = v
    if subs:
        for i, s in enumerate(subs):
            if isinstance(s, (list, tuple)):
                s = make_chain(*s) if s else None
            b.subs[i] = s
    return b
