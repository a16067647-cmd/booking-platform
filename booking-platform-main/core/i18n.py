"""
Simple i18n system. Translations in locales/*.json
"""
import json
from pathlib import Path
from typing import Dict

LOCALES_DIR = Path(__file__).parent.parent / "locales"

class I18n:
    def __init__(self):
        self.translations: Dict[str, Dict] = {}
        self.load()
    
    def load(self):
        for lang in ["uz", "ru", "en"]:
            path = LOCALES_DIR / f"{lang}.json"
            if path.exists():
                with open(path, "r", encoding="utf-8") as f:
                    self.translations[lang] = json.load(f)
    
    def t(self, key: str, lang: str = "uz", **kwargs) -> str:
        text = self.translations.get(lang, {}).get(key, key)
        if kwargs:
            try:
                return text.format(**kwargs)
            except Exception:
                return text
        return text

i18n = I18n()
