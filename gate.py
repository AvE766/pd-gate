"""Запуск шлюза из любой папки: python gate.py <команда> <клиент>"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from pdgate.gate import main  # noqa: E402

raise SystemExit(main())
