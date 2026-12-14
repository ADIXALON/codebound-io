"""CODEBOUND.IO — точка входа.

Запуск:  python main.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from src.game import main  # noqa: E402

if __name__ == "__main__":
    main()
