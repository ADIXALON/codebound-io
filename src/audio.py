"""Звуковая система: эффекты, фоновый шум комплекса, музыкальный плейлист, TTS."""
import io
import os
import queue
import random
import threading

import pygame

from . import config, sfxgen

MUSIC_END_EVENT = pygame.USEREVENT + 7
MUSIC_EXTS = (".mp3", ".ogg", ".wav")


class AudioManager:
    """Эффекты и зацикленные звуки. Безопасно работает без звуковой карты."""

    def __init__(self, settings):
        self.settings = settings
        self.ok = pygame.mixer.get_init() is not None
        self.sounds = {}
        self.loops = {}
        self.ambient_channel = None
        if not self.ok:
            return
        pygame.mixer.set_num_channels(32)
        pygame.mixer.set_reserved(2)
        self.ambient_channel = pygame.mixer.Channel(0)
        self.dialog_channel = pygame.mixer.Channel(1)
        for name in sfxgen.ALL_SFX:
            self.sounds[name] = self._load(name)

    def _load(self, name):
        path = os.path.join(config.SFX_DIR, name + ".wav")
        try:
            if os.path.exists(path):
                return pygame.mixer.Sound(path)
        except pygame.error:
            pass
        try:  # синтезируем на лету
            return pygame.mixer.Sound(file=io.BytesIO(sfxgen.generate(name)))
        except Exception:
            return None

    # ------------------------------------------------------------------
    def sfx_volume(self):
        if self.settings.get("mute"):
            return 0.0
        return float(self.settings.get("sfx_volume", 0.8))

    def play(self, name, vol=1.0):
        if not self.ok:
            return None
        snd = self.sounds.get(name)
        if snd is None:
            return None
        v = self.sfx_volume() * vol
        if v <= 0:
            return None
        ch = snd.play()
        if ch:
            ch.set_volume(v)
        return ch

    def play_step(self):
        self.play(random.choice(("step", "step2")), 0.55)

    def blip(self):
        if not self.ok:
            return
        snd = self.sounds.get(random.choice(("blip1", "blip2", "blip3", "blip4")))
        if snd:
            self.dialog_channel.set_volume(self.sfx_volume() * 0.6)
            self.dialog_channel.play(snd)

    def start_loop(self, key, name, vol=0.5):
        if not self.ok or key in self.loops:
            return
        snd = self.sounds.get(name)
        if snd is None:
            return
        ch = snd.play(loops=-1, fade_ms=120)
        if ch:
            ch.set_volume(self.sfx_volume() * vol)
            self.loops[key] = (ch, vol)

    def stop_loop(self, key):
        item = self.loops.pop(key, None)
        if item:
            item[0].fadeout(150)

    def stop_all_loops(self):
        for key in list(self.loops):
            self.stop_loop(key)

    def start_ambient(self):
        if not self.ok or self.ambient_channel is None:
            return
        snd = self.sounds.get("ambient")
        if snd and not self.ambient_channel.get_busy():
            self.ambient_channel.play(snd, loops=-1, fade_ms=1500)
        self.refresh_volumes()

    def refresh_volumes(self):
        if not self.ok:
            return
        if self.ambient_channel:
            self.ambient_channel.set_volume(self.sfx_volume() * 0.55)
        for ch, vol in self.loops.values():
            ch.set_volume(self.sfx_volume() * vol)


class MusicPlayer:
    """Непрерывный плейлист из папки music/.

    * файлы сортируются по имени (001_intro.ogg, 002_ambient.ogg, ...);
    * следующий трек ставится в очередь через pygame.mixer.music.queue;
    * после последнего трека плейлист начинается заново;
    * один файл — повторяется; пустая папка — тишина без ошибок.
    """

    def __init__(self, settings):
        self.settings = settings
        self.ok = pygame.mixer.get_init() is not None
        self.tracks = []
        self.index = 0
        self.started = False
        self.current_name = ""
        self.scan()

    def scan(self):
        self.tracks = []
        try:
            os.makedirs(config.MUSIC_DIR, exist_ok=True)
            files = sorted(os.listdir(config.MUSIC_DIR), key=lambda s: s.lower())
        except OSError:
            files = []
        for f in files:
            if f.lower().endswith(MUSIC_EXTS):
                self.tracks.append(os.path.join(config.MUSIC_DIR, f))

    def volume(self):
        if self.settings.get("mute"):
            return 0.0
        return float(self.settings.get("music_volume", 0.35))

    def start(self):
        """Запускается один раз за сессию; повторные вызовы ничего не делают."""
        if not self.ok or self.started or not self.tracks:
            return
        self.started = True
        pygame.mixer.music.set_endevent(MUSIC_END_EVENT)
        self._play_from(0)

    def _play_from(self, idx, attempts=0):
        if attempts > len(self.tracks):
            self.started = False
            return
        self.index = idx % len(self.tracks)
        try:
            pygame.mixer.music.load(self.tracks[self.index])
            pygame.mixer.music.set_volume(self.volume())
            if len(self.tracks) == 1:
                pygame.mixer.music.play(loops=-1)
            else:
                pygame.mixer.music.play()
                self._queue_next()
            self.current_name = os.path.basename(self.tracks[self.index])
        except pygame.error:
            # повреждённый файл — пропускаем
            self._play_from(self.index + 1, attempts + 1)

    def _queue_next(self):
        nxt = (self.index + 1) % len(self.tracks)
        try:
            pygame.mixer.music.queue(self.tracks[nxt])
        except pygame.error:
            pass

    def handle_event(self, event):
        if event.type != MUSIC_END_EVENT or not self.started or len(self.tracks) < 2:
            return
        # закончился трек: стартовал поставленный в очередь, ставим следующий
        self.index = (self.index + 1) % len(self.tracks)
        self.current_name = os.path.basename(self.tracks[self.index])
        if not pygame.mixer.music.get_busy():
            self._play_from(self.index)
        else:
            self._queue_next()

    def refresh_volume(self):
        if self.ok:
            pygame.mixer.music.set_volume(self.volume())


class Voice:
    """Необязательная русская речь через pyttsx3 (если установлен и есть русский голос)."""

    def __init__(self, settings):
        self.settings = settings
        self.available = False
        self._queue = queue.Queue()
        self._engine = None
        try:
            import pyttsx3  # noqa: F401
            self._pyttsx3 = pyttsx3
        except Exception:
            return
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()

    def _worker(self):
        try:
            engine = self._pyttsx3.init()
            ru = None
            for v in engine.getProperty("voices"):
                blob = (str(getattr(v, "id", "")) + str(getattr(v, "name", ""))
                        + str(getattr(v, "languages", ""))).lower()
                if "ru" in blob or "russian" in blob or "рус" in blob:
                    ru = v.id
                    break
            if ru is None:
                return
            engine.setProperty("voice", ru)
            engine.setProperty("rate", 175)
            self._engine = engine
            self.available = True
        except Exception:
            return
        while True:
            text = self._queue.get()
            if text is None:
                break
            try:
                self._engine.setProperty("volume", 0.0 if self.settings.get("mute") else
                                         float(self.settings.get("sfx_volume", 0.8)))
                self._engine.say(text)
                self._engine.runAndWait()
            except Exception:
                pass

    def say(self, text):
        if self.available and self.settings.get("tts", True):
            while not self._queue.empty():
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    break
            self._queue.put(text)
