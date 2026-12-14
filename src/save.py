"""Сохранение прогресса и настроек в JSON (с защитой от ошибок записи)."""
import json
import os

from . import config

DEFAULT_SETTINGS = {
    "music_volume": 0.35,
    "sfx_volume": 0.8,
    "mute": False,
    "tts": True,
    "fullscreen": False,
}


def _fallback_dir():
    home = os.path.expanduser("~")
    return os.path.join(home, ".codebound_io")


def _path(fname):
    """data/ рядом с игрой; если туда нельзя писать — папка в домашнем каталоге."""
    for d in (config.DATA_DIR, _fallback_dir()):
        try:
            os.makedirs(d, exist_ok=True)
            test = os.path.join(d, ".write_test")
            with open(test, "w") as f:
                f.write("ok")
            os.remove(test)
            return os.path.join(d, fname)
        except OSError:
            continue
    return None


def _load(fname, default):
    p = _path(fname)
    if p is None or not os.path.exists(p):
        return dict(default)
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return dict(default)
        out = dict(default)
        out.update(data)
        return out
    except (OSError, ValueError):
        return dict(default)


def _save(fname, data):
    p = _path(fname)
    if p is None:
        return False
    try:
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, p)
        return True
    except OSError:
        return False


def load_settings():
    return _load("settings.json", DEFAULT_SETTINGS)


def save_settings(s):
    return _save("settings.json", s)


def load_progress():
    return _load("progress.json", {})


def save_progress(p):
    return _save("progress.json", p)


def has_progress():
    p = load_progress()
    return bool(p.get("level_state", {}).get("entered")) and not p.get("finished")


def reset_progress():
    return _save("progress.json", {})
