"""ui/controller_render.py — Native overlays controller (QPainter + QSvgRenderer).

Replaces the old QWebEngineView/HTML display: same SVG, same
positions, but drawn directly by Qt. Removes QtWebEngine dependency
(~196 MB of Chromium and a separate process).

The LAYOUT tables below are the transcription of the style sheets
d'origine (gamepad/PS5/style.css, gamepad/xbox/custom.css, gamepad/ps4/custom.css).
Each layer follows the CSS principle: a board image ("sprite sheet")
returned to `sheet`, in which the thumbnail located at `sprite` is cut.
"""
import os
import re

from PyQt6.QtCore import Qt, QRectF, QByteArray
from PyQt6.QtGui import QPainter, QPixmap, QImage, QColor
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QWidget

from config import BASE_DIR

_GAMEPAD_DIR = os.path.join(BASE_DIR, "gamepad")

# XInput buttons
BTN_DPAD_UP, BTN_DPAD_DOWN = 0x0001, 0x0002
BTN_DPAD_LEFT, BTN_DPAD_RIGHT = 0x0004, 0x0008
BTN_START, BTN_BACK = 0x0010, 0x0020
BTN_L3, BTN_R3 = 0x0040, 0x0080
BTN_LB, BTN_RB = 0x0100, 0x0200
BTN_META = 0x0400
BTN_A, BTN_B, BTN_X, BTN_Y = 0x1000, 0x2000, 0x4000, 0x8000


def _layer(svg, rect, sprite=(0, 0), sheet=None, pressed=None, show="always",
           button=0, mirror=False, stick=None, trigger=None, press_dy=0.0):
    """Describes a layer. `rect` and `sheet` are in the reference space.

    show: "always" (switch sprites when pressed), "pressed" (draw only when
    pressed), or "trigger" (use the analog input for opacity).
    """
    return {"svg": svg, "rect": rect, "sprite": sprite, "sheet": sheet,
            "pressed": pressed, "show": show, "button": button, "mirror": mirror,
            "stick": stick, "trigger": trigger, "press_dy": press_dy}


# ── XBOX — reference space 750 x 630 (gamepad/xbox/custom.css) ────────
# Note: The original CSS contains positive background-positions for the Y
# button and the top arrow of the D-pad, which point out of the board —
# these two elements were never displayed. The correct offsets are used.
_XBOX = {
    "size": (750.0, 630.0),
    "base": "xbox/base.svg",
    "disconnected": "xbox/disconnected.svg",
    "stick_shift": 22.0,
    # Dark tints of the body, replaced by the selected color
    # (company of xboxBodyFills in the old gamepad/overlay.html).
    "shell_fills": ["#050505", "#0D0808", "#141414", "#0D0D0D", "#0A0A0A"],
    "layers": [
        # Analog triggers
        _layer("xbox/trigger.svg", (152, 0, 88, 121), show="trigger", trigger="L"),
        _layer("xbox/trigger.svg", (510, 0, 88, 121), show="trigger", trigger="R", mirror=True),
        # Bumpers
        _layer("xbox/bumper.svg", (107, 129, 170, 61), show="pressed", button=BTN_LB),
        _layer("xbox/bumper.svg", (473, 129, 170, 61), show="pressed", button=BTN_RB, mirror=True),
        # Guide
        _layer("xbox/quadrant.svg", (382, 372, 42, 42), show="pressed", button=BTN_META),
        # Back / Start
        _layer("xbox/start-select.svg", (306, 264, 33, 33), sprite=(0, 0),
               show="pressed", button=BTN_BACK),
        _layer("xbox/start-select.svg", (414, 264, 33, 33), sprite=(33, 0),
               show="pressed", button=BTN_START),
        # D-pad (visible only pressed)
        _layer("xbox/dpad.svg", (261, 345, 34, 56), sprite=(34, 0), show="pressed", button=BTN_DPAD_UP),
        _layer("xbox/dpad.svg", (261, 400, 34, 56), sprite=(0, 0), show="pressed", button=BTN_DPAD_DOWN),
        _layer("xbox/dpad.svg", (223, 383, 55, 35), sprite=(0, 93), show="pressed", button=BTN_DPAD_LEFT),
        _layer("xbox/dpad.svg", (278, 383, 55, 35), sprite=(0, 57), show="pressed", button=BTN_DPAD_RIGHT),
        # ABXY : still visible, the bottom thumbnail corresponds to the pressed state
        _layer("xbox/abxy.svg", (543, 300, 48, 48), sprite=(0, 0), pressed=(0, 48),
               button=BTN_A, press_dy=5),
        _layer("xbox/abxy.svg", (593, 250, 48, 48), sprite=(49, 0), pressed=(49, 48),
               button=BTN_B, press_dy=5),
        _layer("xbox/abxy.svg", (492, 250, 48, 48), sprite=(98, 0), pressed=(98, 48),
               button=BTN_X, press_dy=5),
        _layer("xbox/abxy.svg", (543, 199, 48, 48), sprite=(147, 0), pressed=(147, 48),
               button=BTN_Y, press_dy=5),
        # Sticks
        _layer("xbox/stick.svg", (144, 239, 83, 83), sprite=(85, 0), pressed=(0, 0),
               button=BTN_L3, stick="L"),
        _layer("xbox/stick.svg", (432, 352, 83, 83), sprite=(85, 0), pressed=(0, 0),
               button=BTN_R3, stick="R"),
    ],
}

# ── PS5 — reference space 100 x 79.2 (vw units of gamepad/PS5/style.css) ──
_PS5 = {
    "size": (100.0, 79.2),
    "base": "PS5/shell.svg",
    "disconnected": "PS5/disconnected.svg",
    "stick_shift": 2.0,
    "shell_fills": ["#f9f9f9"],
    "layers": [
        # Touch pad and light bar (decorator, always visible)
        _layer("PS5/touchpad.svg", (29.8152, 13.4086, 40.2075, 21.9137),
               sheet=(42.207492, 46.827496), sprite=(1, 1), pressed=(1, 23.9138)),
        _layer("PS5/lightbar.svg", (28.9450, 15.6201, 42.1340, 21.1098), sheet="cover"),
        # Tasks: static bottom and analog part
        _layer("PS5/triggers.svg", (12.4240, 0, 12.4615, 11.6896),
               sheet=(27.923010, 26.379214), sprite=(1, 1)),
        _layer("PS5/triggers.svg", (74.8407, 0, 12.4615, 11.6896),
               sheet=(27.923010, 26.379214), sprite=(14.4615, 1)),
        _layer("PS5/triggers.svg", (12.4240, 0, 12.4615, 11.6896),
               sheet=(27.923010, 26.379214), sprite=(1, 13.6896), show="trigger", trigger="L"),
        _layer("PS5/triggers.svg", (74.8407, 0, 12.4615, 11.6896),
               sheet=(27.923010, 26.379214), sprite=(14.4615, 13.6896), show="trigger", trigger="R"),
        # Bumpers
        _layer("PS5/bumpers.svg", (12.120, 12.9847, 13.2734, 4.4238),
               sheet=(29.608984, 12.248846), sprite=(1, 1), pressed=(1, 6.6244), button=BTN_LB),
        _layer("PS5/bumpers.svg", (74.4384, 12.9371, 13.3356, 4.6244),
               sheet=(29.608984, 12.248846), sprite=(15.2734, 1), pressed=(15.2734, 6.6244), button=BTN_RB),
        # D-pad
        _layer("PS5/dpad.svg", (15.6988, 23.3223, 6.0612, 7.3023),
               sheet=(31.727148, 17.604692), sprite=(1, 1), pressed=(1, 9.3024), button=BTN_DPAD_UP),
        _layer("PS5/dpad.svg", (15.6988, 33.0537, 6.0612, 7.3023),
               sheet=(31.727148, 17.604692), sprite=(8.0613, 1), pressed=(8.0613, 9.3024), button=BTN_DPAD_DOWN),
        _layer("PS5/dpad.svg", (10.2705, 28.8623, 7.3023, 6.0612),
               sheet=(31.727148, 17.604692), sprite=(15.1226, 1.6205), pressed=(15.1226, 9.9229), button=BTN_DPAD_LEFT),
        _layer("PS5/dpad.svg", (19.8275, 28.8623, 7.3023, 6.0612),
               sheet=(31.727148, 17.604692), sprite=(23.4249, 1.6205), pressed=(23.4249, 9.9229), button=BTN_DPAD_RIGHT),
        # Share / Options
        _layer("PS5/back_start.svg", (25.1115, 18.5723, 2.8808, 4.6901),
               sheet=(8.761668, 12.380259), sprite=(1, 1), pressed=(1, 6.6902), button=BTN_BACK),
        _layer("PS5/back_start.svg", (71.9250, 18.5723, 2.8808, 4.6901),
               sheet=(8.761668, 12.380259), sprite=(4.8809, 1), pressed=(4.8809, 6.6902), button=BTN_START),
        # Cross / Round / Square / Triangle
        _layer("PS5/abxy.svg", (77.7648, 35.8442, 6.7998, 6.7998),
               sheet=(32.199429, 16.599693), sprite=(1, 1), pressed=(1, 8.7999), button=BTN_A),
        _layer("PS5/abxy.svg", (85.0912, 28.4474, 6.7998, 6.7998),
               sheet=(32.199429, 16.599693), sprite=(8.7999, 1), pressed=(8.7999, 8.7999), button=BTN_B),
        _layer("PS5/abxy.svg", (70.3329, 28.4474, 6.7998, 6.7998),
               sheet=(32.199429, 16.599693), sprite=(16.5997, 1), pressed=(16.5997, 8.7999), button=BTN_X),
        _layer("PS5/abxy.svg", (77.7648, 21.1210, 6.7998, 6.7998),
               sheet=(32.199429, 16.599693), sprite=(24.3996, 1), pressed=(24.3996, 8.7999), button=BTN_Y),
        # Logo PS
        _layer("PS5/meta.svg", (46.4426, 42.0609, 6.9435, 5.4249),
               sheet=(8.943500, 13.849788), sprite=(1, 1), pressed=(1, 7.4249), button=BTN_META),
        # Sticks
        _layer("PS5/sticks.svg", (28.5515, 40.2216, 10.6903, 10.6903),
               sheet=(24.380646, 24.380779), sprite=(1, 1), pressed=(1, 12.6905),
               button=BTN_L3, stick="L"),
        _layer("PS5/sticks.svg", (60.5479, 40.2216, 10.6903, 10.6903),
               sheet=(24.380646, 24.380779), sprite=(12.6903, 1), pressed=(12.6903, 12.6905),
               button=BTN_R3, stick="R"),
    ],
}

# ── PS4 — Reference space 806 x 599 (gamepad/ps4/custom.css) ──────────
# The .svgz files in this folder are actually uncompressed XML:
# they are loaded via QByteArray to bypass the detection by extension.
_PS4 = {
    "size": (806.0, 599.0),
    "base": "ps4/base.svgz",
    "disconnected": "ps4/disconnected.svgz",
    "stick_shift": 22.0,
    "shell_fills": ["#0D0E13", "#0B0B0F", "#050505", "#13161F", "#10111A"],
    "layers": [
        _layer("ps4/triggers.svgz", (109, 0, 99, 90), sprite=(0, 0), show="trigger", trigger="L"),
        _layer("ps4/triggers.svgz", (598, 0, 99, 90), sprite=(99, 0), show="trigger", trigger="R"),
        _layer("ps4/bumper.svgz", (109, 94, 99, 23), show="pressed", button=BTN_LB),
        _layer("ps4/bumper.svgz", (598, 94, 99, 23), show="pressed", button=BTN_RB, mirror=True),
        _layer("ps4/start.svgz", (227, 142, 28, 46), show="pressed", button=BTN_BACK),
        _layer("ps4/start.svgz", (551, 142, 28, 46), show="pressed", button=BTN_START),
        # D-pad: always visible, bottom thumbnail if pressed
        _layer("ps4/dpad.svgz", (136, 181, 36, 52), sprite=(37, 0), pressed=(37, 52), button=BTN_DPAD_UP),
        _layer("ps4/dpad.svgz", (136, 255, 36, 52), sprite=(0, 0), pressed=(0, 52), button=BTN_DPAD_DOWN),
        _layer("ps4/dpad.svgz", (92, 226, 52, 36), sprite=(104, 0), pressed=(104, 52), button=BTN_DPAD_LEFT),
        _layer("ps4/dpad.svgz", (165, 226, 52, 36), sprite=(52, 0), pressed=(52, 52), button=BTN_DPAD_RIGHT),
        _layer("ps4/face.svgz", (625, 275, 55, 55), sprite=(0, 0), pressed=(0, 55), button=BTN_A),
        _layer("ps4/face.svgz", (682, 217, 55, 55), sprite=(57, 0), pressed=(57, 55), button=BTN_B),
        _layer("ps4/face.svgz", (567, 217, 55, 55), sprite=(113, 0), pressed=(113, 55), button=BTN_X),
        _layer("ps4/face.svgz", (625, 159, 55, 55), sprite=(169, 0), pressed=(169, 55), button=BTN_Y),
        _layer("ps4/sticks.svgz", (228, 308, 94, 94), sprite=(0, 0), pressed=(96, 0),
               button=BTN_L3, stick="L"),
        _layer("ps4/sticks.svgz", (484, 308, 94, 94), sprite=(0, 0), pressed=(192, 0),
               button=BTN_R3, stick="R"),
    ],
}

LAYOUTS = {"xbox": _XBOX, "ps5": _PS5, "ps4": _PS4}


class _SvgCache:
    """Returns SVG in QPixmap, with optional body recoloration.

    The cache is indexed by (file, size, color): without
    it, each image would be re-rasterized at 60 Hz."""

    def __init__(self):
        self._pixmaps = {}
        self._sources = {}

    def clear(self):
        self._pixmaps.clear()
        self._sources.clear()

    def _source(self, rel_path, color_hex=None, body_fills=None):
        # body_fills is part of the key: the same file can be requested
        # with and without recoloration (hull vs. single layer).
        key = (rel_path, color_hex, tuple(body_fills) if body_fills else None)
        if key in self._sources:
            return self._sources[key]
        path = os.path.join(_GAMEPAD_DIR, rel_path.replace("/", os.sep))
        try:
            with open(path, "rb") as f:
                raw = f.read()
        except OSError:
            self._sources[key] = None
            return None
        if color_hex and body_fills:
            text = raw.decode("utf-8", errors="replace")
            for orig in body_fills:
                # Insensitive to the case, like the RegExp 'gi' of the old JS:
                # SVG mixes #0A0A0A and #0a0a0a.
                text = re.sub(f'fill="{re.escape(orig)}"', f'fill="{color_hex}"',
                              text, flags=re.IGNORECASE)
                text = re.sub(f'fill:{re.escape(orig)};', f'fill:{color_hex};',
                              text, flags=re.IGNORECASE)
            raw = text.encode("utf-8")
        self._sources[key] = raw
        return raw

    def pixmap(self, rel_path, w, h, color_hex=None, body_fills=None):
        w, h = max(1, int(round(w))), max(1, int(round(h)))
        key = (rel_path, w, h, color_hex, tuple(body_fills) if body_fills else None)
        pm = self._pixmaps.get(key)
        if pm is not None:
            return pm
        raw = self._source(rel_path, color_hex, body_fills)
        if raw is None:
            return None
        # QByteArray: the .svgz of the ps4 folder are not really gzipped,
        # QSvgRenderer would reject them if he relied on the extension.
        renderer = QSvgRenderer(QByteArray(raw))
        if not renderer.isValid():
            return None
        img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        renderer.render(p)
        p.end()
        pm = QPixmap.fromImage(img)
        self._pixmaps[key] = pm
        return pm


class ControllerCanvas(QWidget):
    """Overlay controller designed entirely by Qt (no web engine)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._cache = _SvgCache()
        self._type = "ps5"
        self._state = None
        self._color_hex = None

    # ── API (equivalent to the one exposed to the JS of the old overlay) ───────
    def set_controller_type(self, ctype: str):
        ctype = ctype if ctype in LAYOUTS else "ps5"
        if ctype != self._type:
            self._type = ctype
            self.update()

    def set_state(self, state):
        self._state = state
        self.update()

    def set_color(self, color_hex):
        if color_hex != self._color_hex:
            self._color_hex = color_hex
            self._cache.clear()
            self.update()

    def aspect_ratio(self) -> float:
        w, h = LAYOUTS[self._type]["size"]
        return h / w

    # ── Rendering ────────────────────────────────────────────────────────────
    def paintEvent(self, _event):
        lay = LAYOUTS[self._type]
        ref_w, ref_h = lay["size"]
        scale = self.width() / ref_w if ref_w else 1.0
        if scale <= 0:
            return

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        connected = self._state is not None
        body_fills = lay.get("shell_fills")

        # Coque
        base = lay["base"] if connected else lay["disconnected"]
        pm = self._cache.pixmap(base, ref_w * scale, ref_h * scale,
                                self._color_hex if connected else None, body_fills)
        if pm is not None:
            p.setOpacity(1.0 if connected else 0.75)
            p.drawPixmap(0, 0, pm)
            p.setOpacity(1.0)

        if not connected:
            p.end()
            return

        st = self._state
        buttons = getattr(st, "wButtons", 0)
        for layer in lay["layers"]:
            self._draw_layer(p, layer, scale, buttons, st)
        p.end()

    def _draw_layer(self, p, layer, scale, buttons, st):
        pressed = bool(layer["button"] and (buttons & layer["button"]))

        opacity = 1.0
        if layer["show"] == "pressed":
            if not pressed:
                return
        elif layer["show"] == "trigger":
            raw = st.bLeftTrigger if layer["trigger"] == "L" else st.bRightTrigger
            opacity = max(0.0, min(1.0, raw / 255.0))
            if opacity <= 0.01:
                return

        x, y, w, h = layer["rect"]
        sprite = layer["pressed"] if (pressed and layer["pressed"]) else layer["sprite"]

        # Analog stripping of sticks
        if layer["stick"]:
            shift = LAYOUTS[self._type]["stick_shift"]
            if layer["stick"] == "L":
                ax, ay = st.sThumbLX / 32768.0, -st.sThumbLY / 32768.0
            else:
                ax, ay = st.sThumbRX / 32768.0, -st.sThumbRY / 32768.0
            x += ax * shift
            y += ay * shift
        if pressed and layer["press_dy"]:
            y += layer["press_dy"]

        sheet = layer["sheet"]
        if sheet == "cover":                      # background-size: cover
            sheet_w, sheet_h = w, h
        elif sheet is None:                       # natural size of the SVG
            nat = self._natural_size(layer["svg"])
            if nat is None:
                return
            sheet_w, sheet_h = nat
        else:
            sheet_w, sheet_h = sheet

        pm = self._cache.pixmap(layer["svg"], sheet_w * scale, sheet_h * scale,
                                self._color_hex, LAYOUTS[self._type].get("shell_fills")
                                if layer["svg"] == LAYOUTS[self._type]["base"] else None)
        if pm is None:
            return

        target = QRectF(x * scale, y * scale, w * scale, h * scale)
        source = QRectF(sprite[0] * scale, sprite[1] * scale, w * scale, h * scale)

        p.setOpacity(opacity)
        if layer["mirror"]:
            p.save()
            p.translate(target.center().x(), 0)
            p.scale(-1, 1)
            p.translate(-target.center().x(), 0)
            p.drawPixmap(target, pm, source)
            p.restore()
        else:
            p.drawPixmap(target, pm, source)
        p.setOpacity(1.0)

    _natural_cache: dict = {}

    def _natural_size(self, rel_path):
        if rel_path in self._natural_cache:
            return self._natural_cache[rel_path]
        path = os.path.join(_GAMEPAD_DIR, rel_path.replace("/", os.sep))
        try:
            with open(path, "rb") as f:
                raw = f.read()
        except OSError:
            self._natural_cache[rel_path] = None
            return None
        r = QSvgRenderer(QByteArray(raw))
        if not r.isValid():
            self._natural_cache[rel_path] = None
            return None
        vb = r.viewBoxF()
        size = (vb.width(), vb.height()) if vb.width() else (
            r.defaultSize().width(), r.defaultSize().height())
        self._natural_cache[rel_path] = size
        return size
