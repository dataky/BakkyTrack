"""Extract BakkyTrack TS messages, compile them with Qt lrelease, and validate them."""
import argparse
import ast
from collections import Counter, defaultdict
from pathlib import Path
import re
import shutil
from string import Formatter
import subprocess
import sys
import xml.etree.ElementTree as ET

from PyQt6.QtCore import QTranslator


ROOT = Path(__file__).resolve().parents[1]
LANGUAGES = {"en": "en_US", "de": "de_DE", "fr": "fr_FR"}
DIRECTORY = ROOT / "translations"


def sources():
    paths = list(ROOT.glob("*.py"))
    for folder in ("ui", "overlays", "services"):
        paths.extend((ROOT / folder).rglob("*.py"))
    messages = defaultdict(list)
    for path in sorted(paths):
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
        for call in ast.walk(tree):
            if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                    and call.func.id in {"tr", "message"}):
                continue
            if not call.args or not isinstance(call.args[0], ast.Constant) or not isinstance(call.args[0].value, str):
                raise ValueError(f"{path.relative_to(ROOT)}:{call.lineno}: use a literal English source")
            source = call.args[0].value
            plural = any(arg.arg == "n" for arg in call.keywords)
            if plural != bool(re.search(r"%L?n", source)):
                raise ValueError(f"{path.relative_to(ROOT)}:{call.lineno}: mismatched numerus and %n")
            fields = {field for _, field, _, _ in Formatter().parse(source) if field is not None}
            arguments = {arg.arg for arg in call.keywords if arg.arg != "n"}
            if arguments != fields:
                raise ValueError(f"{path.relative_to(ROOT)}:{call.lineno}: placeholder arguments do not match")
            messages[source, plural].append((path.relative_to(ROOT).as_posix(), call.lineno))
    return messages


def catalog_path(language, extension):
    return DIRECTORY / f"bakkytrack_{language}.{extension}"


def read_catalog(path):
    catalog = ET.parse(path).getroot()
    context = catalog.find("context")
    if context is None or context.findtext("name") != "BakkyTrack":
        raise ValueError(f"{path.name}: missing BakkyTrack context")
    messages = {}
    for message in context.findall("message"):
        key = (message.findtext("source"), message.get("numerus") == "yes")
        if key in messages:
            raise ValueError(f"{path.name}: duplicate {key[0]!r}")
        messages[key] = message.find("translation")
    return catalog, messages


def extract(messages):
    DIRECTORY.mkdir(exist_ok=True)
    for language, locale in LANGUAGES.items():
        path = catalog_path(language, "ts")
        previous = read_catalog(path)[1] if path.exists() else {}
        catalog = ET.Element("TS", version="2.1", sourcelanguage="en_US", language=locale)
        context = ET.SubElement(catalog, "context")
        ET.SubElement(context, "name").text = "BakkyTrack"
        for key, locations in sorted(messages.items()):
            source, plural = key
            item = ET.SubElement(context, "message", {"numerus": "yes"} if plural else {})
            for filename, line in sorted(set(locations)):
                ET.SubElement(item, "location", filename=f"../{filename}", line=str(line))
            ET.SubElement(item, "source").text = source
            existing = previous.get(key)
            if existing is not None:
                item.append(existing)
            else:
                translation = ET.SubElement(item, "translation")
                if language == "en" and not plural:
                    translation.text = source
                else:
                    translation.set("type", "unfinished")
                    if plural:
                        for _ in range(2):
                            ET.SubElement(translation, "numerusform")
        ET.indent(catalog, space="  ")
        path.write_text('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE TS>\n'
                        + ET.tostring(catalog, encoding="unicode") + "\n", encoding="utf-8", newline="\n")


def placeholders(text):
    named = Counter(field for _, field, _, _ in Formatter().parse(text) if field is not None)
    return named, Counter(re.findall(r"%L?n", text))


def validate(messages, compiled=False):
    issues = []
    for language, locale in LANGUAGES.items():
        path = catalog_path(language, "ts")
        catalog, translations = read_catalog(path)
        if catalog.get("language") != locale or catalog.get("sourcelanguage") != "en_US":
            issues.append(f"{path.name}: incorrect language metadata")
        for source, _ in sorted(set(translations) - set(messages)):
            issues.append(f"{path.name}: obsolete {source!r}")
        translator = QTranslator() if compiled else None
        if compiled and not translator.load(str(catalog_path(language, "qm"))):
            issues.append(f"{path.name}: cannot load compiled catalog")
            translator = None
        for key in messages:
            source, plural = key
            translation = translations.get(key)
            if translation is None or translation.get("type"):
                issues.append(f"{path.name}: missing or unfinished {source!r}")
                continue
            forms = [form.text for form in translation.findall("numerusform")] if plural else [translation.text]
            if len(forms) != (2 if plural else 1) or not all(forms):
                issues.append(f"{path.name}: incomplete translation for {source!r}")
                continue
            if any(placeholders(form) != placeholders(source) for form in forms):
                issues.append(f"{path.name}: placeholder mismatch in {source!r}")
            if translator is not None:
                numbers = (1, 2) if plural else (-1,)
                for form, count in zip(forms, numbers):
                    if translator.translate(b"BakkyTrack", source.encode("utf-8"), None, count) != form:
                        issues.append(f"{path.name}: compiled translation differs for {source!r}")
    if issues:
        raise ValueError("\n".join(issues))
    print(f"Validated {len(messages)} messages in {len(LANGUAGES)} catalogs.")


def compile_catalogs():
    executable = shutil.which("lrelease") or shutil.which("pyside6-lrelease")
    if executable is None:
        candidate = Path(sys.executable).with_name("pyside6-lrelease.exe")
        if candidate.is_file():
            executable = candidate
    if executable is None:
        raise ValueError("Install Qt Linguist tools or PySide6-Essentials and expose lrelease on PATH.")
    for language in LANGUAGES:
        subprocess.run([executable, "-nounfinished", str(catalog_path(language, "ts")),
                        "-qm", str(catalog_path(language, "qm"))], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["extract", "compile", "validate"])
    command = parser.parse_args().command
    try:
        messages = sources()
        if command == "extract":
            extract(messages)
        elif command == "compile":
            validate(messages)
            compile_catalogs()
            validate(messages, compiled=True)
        else:
            validate(messages, compiled=True)
    except (ValueError, OSError, SyntaxError, ET.ParseError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
