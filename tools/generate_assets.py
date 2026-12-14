"""Генерирует ресурсы игры в папку assets/ (звуки WAV и превью спрайтов PNG).

Игра умеет синтезировать всё сама при запуске, но готовые файлы
ускоряют старт и позволяют заменить любой звук/спрайт своим.

Запуск:  python tools/generate_assets.py
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from src import art, config, sfxgen  # noqa: E402


def main():
    os.makedirs(config.SFX_DIR, exist_ok=True)
    for name in sfxgen.ALL_SFX:
        with open(os.path.join(config.SFX_DIR, name + ".wav"), "wb") as f:
            f.write(sfxgen.generate(name))
    print(f"звуки: {len(sfxgen.ALL_SFX)} файлов -> assets/sfx/")

    pygame.init()
    pygame.display.set_mode((1, 1))
    sp = os.path.join(config.ASSETS_DIR, "sprites")
    os.makedirs(sp, exist_ok=True)
    frames = art.marvin_frames()
    for state, imgs in frames.items():
        w, h = imgs[0].get_size()
        sheet = pygame.Surface((w * len(imgs), h), pygame.SRCALPHA)
        for i, im in enumerate(imgs):
            sheet.blit(im, (i * w, 0))
        pygame.image.save(sheet, os.path.join(sp, f"marvin_{state}.png"))
    pygame.image.save(art.generator_sprite(True, 0), os.path.join(sp, "generator.png"))
    pygame.image.save(art.core_sprite("on", 3), os.path.join(sp, "core.png"))
    pygame.image.save(art.terminal_sprite(True), os.path.join(sp, "terminal.png"))
    ui = os.path.join(config.ASSETS_DIR, "ui")
    os.makedirs(ui, exist_ok=True)
    pygame.image.save(art.marvin_portrait(1, False, "happy"), os.path.join(ui, "marvin_portrait.png"))
    bg = os.path.join(config.ASSETS_DIR, "backgrounds")
    os.makedirs(bg, exist_ok=True)
    pygame.image.save(art.skyline(0, 1600, 520, 11), os.path.join(bg, "skyline_far.png"))
    pygame.image.save(art.skyline(1, 1800, 460, 23), os.path.join(bg, "skyline_mid.png"))
    print("спрайты и фоны -> assets/sprites, assets/ui, assets/backgrounds")


if __name__ == "__main__":
    main()
