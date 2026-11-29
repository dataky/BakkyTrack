"""BakkyTrack's Qt translations and locale-aware presentation helpers."""
from dataclasses import dataclass, field
import logging
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QDateTime, QEvent, QLibraryInfo, QLocale, QObject, QSignalBlocker, QTranslator
from PyQt6.QtGui import QFont, QFontMetricsF


LANGUAGES = ("system", "en", "de", "fr")
CATALOG_DIR = Path(__file__).resolve().parent / "translations"
_LOG = logging.getLogger(__name__)


def locale_for(preference, system_locale=None):
    """Use the first supported system UI language, preserving its regional locale."""
    if preference in LANGUAGES[1:]:
        return QLocale(preference)
    if preference == "system":
        system_locale = system_locale if system_locale is not None else QLocale.system()
        for tag in system_locale.uiLanguages():
            if tag.split("-")[0] in LANGUAGES[1:]:
                return QLocale(tag)
    return QLocale("en")


class LanguageManager:
    def __init__(self, app, preference="system"):
        self.app = app
        self.language = "en"
        self.locale = None
        self.preference = "system"
        self.using_fallback = False
        self._catalog_loaded = False
        self.translators = []
        self.set_language(preference)

    def set_language(self, preference):
        self.preference = preference if preference in LANGUAGES else "en"
        locale = locale_for(self.preference)
        if locale == self.locale and self._catalog_loaded and not self.using_fallback:
            return
        language = locale.name().split("_")[0]
        catalog = self._load_catalog(language)
        self.using_fallback = catalog is None and language != "en"
        if self.using_fallback:
            locale = QLocale("en")
            language = "en"
            catalog = self._load_catalog(language)
        self._catalog_loaded = catalog is not None
        self.locale = locale
        self.language = language
        QLocale.setDefault(locale)
        for translator in self.translators:
            self.app.removeTranslator(translator)
            translator.deleteLater()
        self.translators.clear()

        qt_catalog = QTranslator(self.app)
        qt_dir = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        if qt_catalog.load(locale, "qtbase", "_", qt_dir):
            self.app.installTranslator(qt_catalog)
            self.translators.append(qt_catalog)
        else:
            qt_catalog.deleteLater()
        if catalog is not None:
            self.app.installTranslator(catalog)
            self.translators.append(catalog)
        # A locale change also needs to refresh formatting when there is no catalog.
        QCoreApplication.sendEvent(self.app, QEvent(QEvent.Type.LanguageChange))

    def _load_catalog(self, language):
        path = CATALOG_DIR / f"bakkytrack_{language}.qm"
        catalog = QTranslator(self.app)
        if catalog.load(str(path)) and not catalog.isEmpty():
            actual = catalog.language().replace("-", "_").split("_")[0]
            if actual == language and catalog.translate(b"BakkyTrack", b"Language"):
                return catalog
            if actual != language:
                reason = f"catalog declares {catalog.language()!r}, expected {language!r}"
            else:
                reason = "BakkyTrack language message is missing"
        else:
            reason = "file is missing" if not path.is_file() else "catalog is unreadable, invalid or empty"
        _LOG.warning("Could not load translation catalog %s (%s). Using English%s.",
                     path, reason, " source text" if language == "en" else " as fallback")
        catalog.deleteLater()
        return None


def tr(source, *, n=-1, **values):
    """Translate an English source message, then substitute named placeholders."""
    return _render(source, n, values)


def _render(source, n, values):
    text = QCoreApplication.translate("BakkyTrack", source, None, n)
    return text.format(**values) if values else text


@dataclass(frozen=True)
class Message:
    source: str
    n: int = -1
    values: dict = field(default_factory=dict)

    def __str__(self):
        return _render(self.source, self.n, self.values)


def message(source, *, n=-1, **values):
    """Declare text whose translation can be refreshed after a language switch."""
    return Message(source, n, values)


class _TextBindings(QObject):
    def __init__(self, widget):
        super().__init__(widget)
        self.refresh = {}
        widget.installEventFilter(self)

    def eventFilter(self, widget, event):
        if event.type() == QEvent.Type.LanguageChange:
            for update in tuple(self.refresh.values()):
                update()
        return False


def refresh_on_language_change(widget, key, update):
    bindings = getattr(widget, "_localized_text", None)
    if bindings is None:
        bindings = widget._localized_text = _TextBindings(widget)
    bindings.refresh[key] = update


def bind_text(widget, text, setter="setText", *, uppercase=False):
    """Apply a translated widget property and keep it current without rebuilding the UI."""
    apply = getattr(widget, setter)
    def update():
        value = str(text)
        apply(value.upper() if uppercase else value)

    if isinstance(text, Message):
        refresh_on_language_change(widget, setter, update)
    else:
        bindings = getattr(widget, "_localized_text", None)
        if bindings is not None:
            bindings.refresh.pop(setter, None)
    update()
    return widget


def add_combo_item(combo, text, *args):
    index = combo.count()
    combo.addItem(str(text), *args)

    def update():
        with QSignalBlocker(combo):
            combo.setItemText(index, str(text))

    refresh_on_language_change(combo, ("item", index), update)


def number(value, decimals=None):
    locale = QLocale()
    if decimals is None:
        return locale.toString(int(value))
    return locale.toString(float(value), "f", decimals)


def percent(value, decimals=0):
    return tr("{value}%", value=number(value, decimals))


def win_loss(wins, losses):
    return tr("{wins}W {losses}L", wins=number(wins), losses=number(losses))


def fitted_font(font, text, width):
    """Keep localized text within a fixed overlay rectangle."""
    advance = QFontMetricsF(font).horizontalAdvance(text)
    if advance <= width:
        return font
    fitted = QFont(font)
    scale = (width - 1) / advance
    if font.pixelSize() > 0:
        fitted.setPixelSize(max(1, int(font.pixelSize() * scale)))
    else:
        fitted.setPointSizeF(max(1.0, font.pointSizeF() * scale))
    return fitted


def date_time(timestamp):
    return QLocale().toString(QDateTime.fromSecsSinceEpoch(int(timestamp)), QLocale.FormatType.ShortFormat)


def rank_name(value):
    """Translate the displayed name while keeping game and database values intact."""
    value = value or "Unranked"
    tier, separator, level = value.rpartition(" ")
    if separator and level in ("I", "II", "III"):
        name = _RANK_NAMES.get(tier)
        if name:
            return tr("{tier} {level}", tier=str(name), level=level)
    return str(_RANK_NAMES.get(value, value))


_RANK_NAMES = {
    "Unranked": message("Unranked"),
    "Bronze": message("Bronze"),
    "Silver": message("Silver"),
    "Gold": message("Gold"),
    "Platinum": message("Platinum"),
    "Diamond": message("Diamond"),
    "Champion": message("Champion"),
    "Grand Champion": message("Grand Champion"),
    "Supersonic Legend": message("Supersonic Legend"),
}


_PLAYLIST_NAMES = {
    "casual": message("Casual"),
    "1v1": message("Ranked Duel 1v1"),
    "2v2": message("Ranked Doubles 2v2"),
    "3v3": message("Ranked Standard 3v3"),
    "4v4": message("Ranked Quads 4v4"),
    "hoops": message("Hoops"),
    "rumble": message("Rumble"),
    "dropshot": message("Dropshot"),
    "snowday": message("Snow Day"),
}


def playlist_name(key):
    return _PLAYLIST_NAMES.get(key, key)


def browser_locale(manager):
    """Publish presentation strings separately from the overlay stats protocol."""
    return {
        "language": manager.language,
        "locale": manager.locale.bcp47Name(),
        "ranks": {name: rank_name(name) for name in _RANK_NAMES},
        "text": {
            "overlayTitle": tr("Rocket League Overlay"),
            "neonTitle": tr("Rocket League Neon Overlay"),
            "win": tr("WIN"),
            "loss": tr("LOSS"),
            "streak": tr("STREAK"),
            "victory": tr("VICTORY"),
            "defeat": tr("DEFEAT"),
            "wellPlayed": tr("WELL PLAYED!"),
            "nextTime": tr("BETTER LUCK NEXT TIME"),
            "matchEnded": tr("Match ended"),
            "matchWon": tr("Match won!"),
            "currentRank": tr("Current rank"),
            "wins": tr("WINS"),
            "losses": tr("LOSSES"),
            "winRate": tr("WIN RATE"),
            "blue": tr("BLUE"),
            "orange": tr("ORANGE"),
            "live": tr("LIVE"),
            "offline": tr("OFFLINE"),
            "record": tr("{wins}W {losses}L", wins="%wins%", losses="%losses%"),
        },
    }
