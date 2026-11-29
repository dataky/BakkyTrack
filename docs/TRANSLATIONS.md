# Translating BakkyTrack

[English](../README.md) · [Deutsch](README.de.md) · [Français](README.fr.md)

English is the source and fallback language. The `ui_language` preference accepts `system`, `en`, `de`, and `fr`. System mode follows the first supported language from Qt’s system UI language preferences and uses its regional formatting. The title-bar menu applies the preference immediately.

The button shows the active language and the menu keeps the saved preference checked. If the requested catalog is unavailable or invalid, BakkyTrack logs the reason and uses English. Select the checked preference again after restoring the catalog to retry without restarting.

## Marking strings

- Use `tr("English source")` for text rendered on demand, such as a notification or a painter caption. Keep values outside the source string. Use named fields, for example `tr("Error: {error}", error=detail)`.
- Use `message("English source")` and `bind_text()` for persistent widgets. Existing label and button factories accept a message. The widget updates that property on Qt’s `LanguageChange` event. For editable fields, bind the placeholder and leave the input value alone.
- Use `add_combo_item()` when an item has a stable configuration key. Preserve the key as item data and read it with `currentData()`.
- Use `n=` and a `%n` placeholder for real plurals. Each catalog includes both plural forms. Use the locale helpers in `i18n.py` for presentation numbers, percentages, and timestamps.
- Keep API values, external identifiers, file paths, and exported CSV headers stable. Translate the UI presentation at the point of use. Browser overlays receive the active language, locale tag, rank names, and labels through `/locale` and the `locale` SSE event. `/stats` and the existing statistics events keep their original fields.

## Updating catalogs

Use an environment containing PyQt6 and Qt Linguist’s `lrelease`. For a local Windows build, Qt’s official `PySide6-Essentials` package provides the `pyside6-lrelease` wrapper.

```powershell
python tools/translations.py extract
# Update the .ts files in Qt Linguist or an XML editor.
python tools/translations.py compile
python tools/translations.py validate
python -m unittest discover -s tests
```

Extraction updates source locations and preserves existing translations. Compilation uses Qt’s `lrelease`. Validation checks source coverage, finished entries, plurals, named placeholders, and the actual contents loaded from each `.qm` file. Commit the `.ts` and regenerated `.qm` files together so source execution works without build tools. `build.bat` compiles the catalogs before packaging. The PyInstaller spec places them beside the application modules, and Inno Setup includes them through the packaged runtime directory.

## Terminology for review

- Epic's German support documentation confirms **Schneefrei**, **Großmeister**, and **Überschall-Legende**. BakkyTrack uses **Basketball** for Hoops as requested for this contribution. Epic's support wording is **Körbe**. German and French names that vary by playlist or game-client version still warrant review. [Rocket League Support](https://www.epicgames.com/help/c-37599050/c-32343914/a18475737?lang=de)
- **Smurf**, **Free Play**, and the short overlay captions for wins, losses, streak and win rate use community terms and compact abbreviations. Native speakers should check that the abbreviations read naturally at their fixed display sizes.
- OBS source names, capture methods, and options can vary by OBS version and language. Check the localized instructional text against the OBS version in use. The window titles OBS uses to find existing sources are stable.
- The German UI and documentation are AI-assisted drafts pending native-speaker review.

## Upstream README discrepancies

The translations preserve the claims of the original README at `3c86ce9`. The original lists port `8000`, while the code defines the overlay server port as `49124`. The original names an Options tab and asks for a username, while the current application uses Settings and expects a 64-bit Steam ID for Steam. The original describes muting system or music audio on goals, while the current streamer-mode code mutes Rocket League audio in the lobby and restores it in-game.
