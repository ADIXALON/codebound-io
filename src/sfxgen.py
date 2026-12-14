"""Процедурный синтез звуковых эффектов (чистый Python, без numpy).

Все звуки игры генерируются здесь. Скрипт tools/generate_assets.py сохраняет их
в assets/sfx/*.wav; если файлов нет, игра синтезирует их при запуске.
"""
import io
import math
import random
import struct
import wave

SR = 22050


def _env(i, n, attack=0.005, release=0.05):
    t = i / SR
    total = n / SR
    a = min(1.0, t / attack) if attack > 0 else 1.0
    r = min(1.0, (total - t) / release) if release > 0 else 1.0
    return max(0.0, min(a, r))


def tone(freq, dur, wave_type="sine", vol=0.5, attack=0.005, release=0.05,
         slide=0.0, vibrato=0.0, vib_rate=6.0, decay=0.0):
    n = int(SR * dur)
    out = []
    phase = 0.0
    for i in range(n):
        t = i / SR
        f = freq + slide * (t / max(dur, 1e-6))
        if vibrato:
            f += vibrato * math.sin(2 * math.pi * vib_rate * t)
        phase += f / SR
        p = phase % 1.0
        if wave_type == "sine":
            s = math.sin(2 * math.pi * p)
        elif wave_type == "square":
            s = 1.0 if p < 0.5 else -1.0
        elif wave_type == "saw":
            s = 2.0 * p - 1.0
        elif wave_type == "tri":
            s = 4.0 * abs(p - 0.5) - 1.0
        else:
            s = random.uniform(-1, 1)
        e = _env(i, n, attack, release)
        if decay:
            e *= math.exp(-decay * t)
        out.append(s * vol * e)
    return out


def noise(dur, vol=0.5, lowpass=0.5, attack=0.002, release=0.05, decay=0.0):
    n = int(SR * dur)
    out = []
    last = 0.0
    for i in range(n):
        last = last + lowpass * (random.uniform(-1, 1) - last)
        e = _env(i, n, attack, release)
        if decay:
            e *= math.exp(-decay * i / SR)
        out.append(last * vol * e)
    return out


def mix(*tracks, offsets=None):
    offsets = offsets or [0.0] * len(tracks)
    length = max(int(o * SR) + len(t) for t, o in zip(tracks, offsets))
    out = [0.0] * length
    for t, o in zip(tracks, offsets):
        start = int(o * SR)
        for i, s in enumerate(t):
            out[start + i] += s
    return out


def concat(*tracks):
    out = []
    for t in tracks:
        out.extend(t)
    return out


def gain(track, g):
    return [s * g for s in track]


def to_wav_bytes(samples):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        frames = bytearray()
        for s in samples:
            v = int(max(-1.0, min(1.0, s)) * 32000)
            frames += struct.pack("<h", v)
        w.writeframes(bytes(frames))
    return buf.getvalue()


# --------------------------------------------------------------------------
# Конкретные эффекты
# --------------------------------------------------------------------------

def sfx_step():
    return mix(noise(0.045, 0.35, 0.35, release=0.03, decay=40),
               tone(95, 0.04, "sine", 0.35, release=0.03, slide=-30))


def sfx_step2():
    return mix(noise(0.045, 0.3, 0.45, release=0.03, decay=45),
               tone(120, 0.035, "tri", 0.25, release=0.03, slide=-40),
               tone(1900, 0.012, "square", 0.05, release=0.01))


def sfx_jump():
    return mix(tone(260, 0.14, "square", 0.16, slide=420, release=0.06),
               noise(0.06, 0.15, 0.6, decay=30))


def sfx_land():
    return mix(noise(0.09, 0.45, 0.25, release=0.06, decay=25),
               tone(70, 0.1, "sine", 0.45, slide=-30, release=0.06))


def sfx_interact():
    return concat(tone(660, 0.05, "square", 0.15, release=0.02),
                  tone(990, 0.08, "square", 0.15, release=0.04))


def sfx_click():
    return mix(tone(1400, 0.02, "square", 0.12, release=0.015),
               noise(0.015, 0.15, 0.8, release=0.01))


def sfx_snap():
    return mix(noise(0.03, 0.4, 0.5, decay=80),
               tone(880, 0.05, "sine", 0.25, release=0.04, slide=300),
               tone(220, 0.04, "tri", 0.3, release=0.03))


def sfx_delete():
    return mix(noise(0.18, 0.25, 0.3, release=0.12),
               tone(500, 0.15, "sine", 0.2, slide=-380, release=0.1))


def sfx_run():
    return concat(tone(523, 0.07, "square", 0.14, release=0.02),
                  tone(659, 0.07, "square", 0.14, release=0.02),
                  tone(784, 0.14, "square", 0.14, release=0.08))


def sfx_success():
    notes = [523, 659, 784, 1046]
    parts = [tone(f, 0.5, "tri", 0.22, release=0.4, decay=4) for f in notes]
    return mix(*parts, offsets=[0, 0.08, 0.16, 0.24])


def sfx_error():
    return concat(tone(220, 0.12, "square", 0.18, release=0.03, vibrato=12, vib_rate=40),
                  tone(160, 0.22, "square", 0.18, release=0.1, vibrato=12, vib_rate=40))


def sfx_servo():
    return mix(tone(110, 0.45, "saw", 0.12, attack=0.05, release=0.1, slide=40, vibrato=6, vib_rate=25),
               noise(0.45, 0.08, 0.2, attack=0.05, release=0.1))


def sfx_motor_loop():
    # бесшовный короткий цикл мотора (целое число периодов)
    dur = 0.5
    return mix(tone(100, dur, "saw", 0.10, attack=0, release=0),
               tone(200, dur, "sine", 0.06, attack=0, release=0),
               noise(dur, 0.05, 0.15, attack=0, release=0))


def sfx_door_open():
    return mix(noise(0.5, 0.3, 0.7, attack=0.01, release=0.35, decay=3),
               tone(160, 0.08, "sine", 0.4, release=0.05, slide=-60),
               tone(90, 0.12, "sine", 0.35, release=0.08), offsets=[0, 0, 0.42])


def sfx_door_close():
    return mix(noise(0.35, 0.25, 0.6, attack=0.05, release=0.2),
               tone(80, 0.15, "sine", 0.5, release=0.1, slide=-20),
               noise(0.08, 0.4, 0.3, decay=30), offsets=[0, 0.33, 0.33])


def sfx_bridge():
    out = []
    for k in range(10):
        out.extend(mix(tone(140 + k * 6, 0.1, "square", 0.08, release=0.03),
                       noise(0.1, 0.12, 0.3, release=0.05, decay=20)))
    return mix(out, tone(60, 1.0, "saw", 0.07, attack=0.1, release=0.3))


def sfx_laser_off():
    return tone(1200, 0.18, "saw", 0.12, slide=-1000, release=0.08)


def sfx_laser_on():
    return mix(tone(300, 0.2, "saw", 0.12, slide=1100, release=0.08),
               noise(0.1, 0.1, 0.9, decay=20))


def sfx_zap():
    out = []
    for _ in range(6):
        out.extend(mix(noise(0.04, 0.5, 0.95, release=0.01),
                       tone(random.randint(300, 900), 0.04, "square", 0.15, release=0.01)))
    return out


def sfx_radio():
    chirp = concat(tone(1200, 0.05, "square", 0.1, release=0.01),
                   tone(1800, 0.05, "square", 0.1, release=0.01),
                   tone(900, 0.07, "square", 0.1, release=0.03))
    static = noise(0.22, 0.22, 0.95, attack=0.01, release=0.08)
    return mix(static, chirp, offsets=[0, 0.16])


def sfx_blip(freq):
    return tone(freq, 0.03, "square", 0.07, attack=0.001, release=0.015)


def sfx_alarm():
    out = []
    for _ in range(3):
        out.extend(tone(880, 0.16, "square", 0.12, release=0.02))
        out.extend(tone(620, 0.16, "square", 0.12, release=0.02))
    return out


def sfx_power_up():
    return mix(tone(80, 1.2, "saw", 0.12, slide=500, attack=0.1, release=0.2),
               tone(160, 1.2, "sine", 0.12, slide=1000, attack=0.1, release=0.3))


def sfx_power_down():
    return tone(500, 0.8, "saw", 0.12, slide=-440, release=0.3)


def sfx_pulse():
    return mix(tone(200, 0.25, "sine", 0.3, slide=300, release=0.15, decay=6),
               noise(0.12, 0.2, 0.8, decay=25))


def sfx_core():
    parts = [tone(f, 3.0, "tri", 0.1, attack=0.8, release=1.2, vibrato=2, vib_rate=3)
             for f in (110, 165, 220, 330, 440)]
    return mix(*parts, sfx_power_up())


def sfx_checkpoint():
    return concat(tone(784, 0.06, "sine", 0.18, release=0.02),
                  tone(1175, 0.12, "sine", 0.18, release=0.08))


def sfx_area():
    return mix(tone(220, 1.4, "tri", 0.12, attack=0.2, release=0.8),
               tone(330, 1.4, "tri", 0.09, attack=0.3, release=0.8),
               tone(440, 1.2, "sine", 0.06, attack=0.4, release=0.6), offsets=[0, 0.15, 0.3])


def sfx_ambient():
    """Тихий городской шум: гул оборудования, вентиляция, треск.
    6 секунд, частоты подобраны так, чтобы цикл был бесшовным."""
    dur = 6.0
    n = int(SR * dur)
    out = [0.0] * n
    rnd = random.Random(42)
    last = 0.0
    last2 = 0.0
    for i in range(n):
        t = i / SR
        hum = (0.05 * math.sin(2 * math.pi * 50 * t) + 0.03 * math.sin(2 * math.pi * 100 * t)
               + 0.012 * math.sin(2 * math.pi * 150 * t))
        hum *= 0.8 + 0.2 * math.sin(2 * math.pi * t / 3.0)
        last = last + 0.02 * (rnd.uniform(-1, 1) - last)       # вентиляция
        last2 = last2 + 0.3 * (rnd.uniform(-1, 1) - last2)
        vent = last * 0.9 * (0.75 + 0.25 * math.sin(2 * math.pi * t / 2.0))
        out[i] = hum + vent + last2 * 0.006
    # редкий электрический треск и далёкие сигналы
    for _ in range(9):
        pos = rnd.randint(0, n - 3000)
        ln = rnd.randint(200, 1600)
        for k in range(ln):
            out[pos + k] += rnd.uniform(-1, 1) * 0.05 * (1 - k / ln)
    for start, f in ((1.1, 740), (3.9, 554)):
        tt = tone(f, 0.6, "sine", 0.015, attack=0.1, release=0.4)
        s0 = int(start * SR)
        for k, s in enumerate(tt):
            out[s0 + k] += s
    # мягкая склейка начала и конца
    fade = int(0.05 * SR)
    for k in range(fade):
        a = k / fade
        out[k] = out[k] * a + out[n - fade + k] * (1 - a)
    return out[: n - fade]


ALL_SFX = {
    "step": sfx_step, "step2": sfx_step2, "jump": sfx_jump, "land": sfx_land,
    "interact": sfx_interact, "click": sfx_click, "snap": sfx_snap, "delete": sfx_delete,
    "run": sfx_run, "success": sfx_success, "error": sfx_error, "servo": sfx_servo,
    "motor_loop": sfx_motor_loop, "door_open": sfx_door_open, "door_close": sfx_door_close,
    "bridge": sfx_bridge, "laser_off": sfx_laser_off, "laser_on": sfx_laser_on, "zap": sfx_zap,
    "radio": sfx_radio, "blip1": lambda: sfx_blip(620), "blip2": lambda: sfx_blip(740),
    "blip3": lambda: sfx_blip(840), "blip4": lambda: sfx_blip(560), "alarm": sfx_alarm,
    "power_up": sfx_power_up, "power_down": sfx_power_down, "pulse": sfx_pulse,
    "core": sfx_core, "checkpoint": sfx_checkpoint, "area": sfx_area, "ambient": sfx_ambient,
}


def generate(name):
    random.seed(sum(ord(c) * (i + 1) for i, c in enumerate(name)))
    return to_wav_bytes(ALL_SFX[name]())
