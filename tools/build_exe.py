"""Сборка CODEBOUND.IO в исполняемый файл через PyInstaller.

    pip install pyinstaller
    python tools/build_exe.py

Результат: dist/CODEBOUND.IO/ — запускаемый файл + папки music/ и data/ рядом.
Собирать нужно на той ОС, для которой нужен файл (Windows -> .exe, Linux -> бинарник).
"""
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    try:
        import PyInstaller.__main__ as pyi
    except ImportError:
        print("Установи PyInstaller:  pip install pyinstaller")
        sys.exit(1)
    os.chdir(ROOT)
    sep = os.pathsep
    args = [
        os.path.join(ROOT, "main.py"),
        "--name", "CODEBOUND.IO",
        "--noconfirm", "--clean", "--windowed", "--onedir",
        f"--add-data={os.path.join(ROOT, 'assets')}{sep}assets",
        "--hidden-import=levels", "--hidden-import=levels.common",
        "--distpath", os.path.join(ROOT, "dist"),
        "--workpath", os.path.join(ROOT, "build"),
        "--specpath", os.path.join(ROOT, "build"),
        "--paths", ROOT,
        "--exclude-module=numpy", "--exclude-module=yaml", "--exclude-module=tkinter",
    ]
    for i in range(1, 6):
        args.append(f"--hidden-import=levels.level_{i}")
    pyi.run(args)
    out = os.path.join(ROOT, "dist", "CODEBOUND.IO")
    # папки, которые игрок меняет сам, — рядом с исполняемым файлом
    os.makedirs(os.path.join(out, "music"), exist_ok=True)
    shutil.copy(os.path.join(ROOT, "music", "README.txt"), os.path.join(out, "music", "README.txt"))
    os.makedirs(os.path.join(out, "data"), exist_ok=True)
    shutil.copy(os.path.join(ROOT, "data", "settings.json"), os.path.join(out, "data", "settings.json"))
    with open(os.path.join(out, "data", "progress.json"), "w", encoding="utf-8") as f:
        f.write("{}")
    shutil.copy(os.path.join(ROOT, "README.md"), os.path.join(out, "README.md"))
    print("\nГотово:", out)


if __name__ == "__main__":
    main()
