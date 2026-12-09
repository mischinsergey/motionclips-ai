"""Проверка, что все ключи t("...") есть в словаре (EN и RU).

Сырые ключи вроде `hero.step1` доезжали до страницы, потому что TypeScript не видит
отсутствующие записи словаря. Этот тест ловит такое до сборки.
"""

from __future__ import annotations

import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src"
I18N = FRONTEND / "lib" / "i18n.tsx"

KEY_PATTERN = re.compile(r"""\bt\(\s*["'`]([a-zA-Z0-9_.]+)["'`]""")
DICT_ENTRY = re.compile(r'^\s*"([a-zA-Z0-9_.]+)"\s*:', re.MULTILINE)


def _dictionary_keys() -> tuple[set[str], set[str]]:
    text = I18N.read_text(encoding="utf-8")
    # Два словаря объявлены отдельными константами: const en / const ru.
    en_start = text.find("const en: Dictionary = {")
    ru_start = text.find("const ru: Dictionary = {")
    assert en_start >= 0 and ru_start > en_start, "не найдены словари en/ru"
    english = set(DICT_ENTRY.findall(text[en_start:ru_start]))
    russian = set(DICT_ENTRY.findall(text[ru_start:]))
    return english, russian


def _used_keys() -> set[str]:
    used: set[str] = set()
    for path in FRONTEND.rglob("*.tsx"):
        if "i18n" in path.name:
            continue
        used.update(KEY_PATTERN.findall(path.read_text(encoding="utf-8")))
    return used


def test_every_translation_key_exists_in_both_dictionaries():
    english, russian = _dictionary_keys()
    used = _used_keys()
    assert used, "не найдено ни одного вызова t()"

    missing_english = sorted(used - english)
    missing_russian = sorted(used - russian)

    assert not missing_english, f"нет в EN: {missing_english[:10]}"
    assert not missing_russian, f"нет в RU: {missing_russian[:10]}"
