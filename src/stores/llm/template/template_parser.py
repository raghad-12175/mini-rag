import os
import importlib.util


class TemplateParser:
    def __init__(self, language: str = None, default_language: str = "english"):
        self.current_path = os.path.dirname(os.path.abspath(__file__))
        self.default_language = default_language or "english"
        self.language = None

        self.set_language(language)

    def set_language(self, language: str):
        language = language or self.default_language

        language_aliases = {
            "en": "english",
            "ar": "arabic"
        }

        language = language_aliases.get(language.lower(), language.lower())
        default = self.default_language.lower()
        default = language_aliases.get(default, default)

        language_path = os.path.join(
            self.current_path, "locales", language
        )

        if os.path.isdir(language_path):
            self.language = language
        else:
            self.language = default

    def get(self, group: str, key: str, vars: dict = None):
        if not group or not key:
            return None

        vars = vars or {}

        languages = [self.language]

        if self.default_language not in languages:
            languages.append(self.default_language)

        for language in languages:
            language_path = os.path.join(
                self.current_path, "locales", language
            )

            # Support existing filenames: rag-en.py and rag-ar.py
            suffixes = {
                "english": "en",
                "arabic": "ar"
            }

            suffix = suffixes.get(language)

            filenames = []

            if suffix:
                filenames.append(f"{group}-{suffix}.py")

            filenames.append(f"{group}.py")

            for filename in filenames:
                group_path = os.path.join(language_path, filename)

                if not os.path.isfile(group_path):
                    continue

                module_name = f"_template_{language}_{group}"

                spec = importlib.util.spec_from_file_location(
                    module_name, group_path
                )

                if spec is None or spec.loader is None:
                    continue

                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)

                key_attribute = getattr(module, key, None)

                if key_attribute is None:
                    continue

                return key_attribute.substitute(**vars)

        return None
