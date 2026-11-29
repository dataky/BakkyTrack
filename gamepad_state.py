# gamepad_state.py
#
# IMPORTANT — integration with an existing overlay / pygame loop:
#
#   In your main loop, call ONE TIME per frame:
#       gamepad_state.pump() ← updates the pygame state (fallback joystick)
#   Then as many times as you want:
#       st = gamepad_state.get_gamepad_state()
#
#   Si tu utilises uniquement le backend dualsense-controller (DualSense PS5),
#   pump() is not necessary — the lib rotates in its own thread.
#
#   If you already have pygame.event.get() or pygame.event.pump() in your
#   loop, you don't need to call gamepad_state.pump() in addition.

import ctypes, sys, os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
# NOTE: Do NOT put SDL_AUDIODRIVER=dummy here — pygame.mixer (services/sound.py)
# would inherit the mute driver and all the warning sounds would become silent.

# ── 0. dualsense-controller (PS5 DualSense native — maximum priority) ────────
#
#   pip install dualsense-controller
#
#   This backend reads directly the HID USB/Bluetooth of the DualSense without
#   bypasses XInput and SDL2. It works on Windows, macOS, and Linux
#   (udev rules required on Linux: see README of the project).
#
#   Mapping used : Mapping.NORMALIZED
#       sticks → float -1.0 .. 1.0 (Y already reversed by lib)
#       triggers → float   0.0 .. 1.0
#       buttons → bool .pressed
#
#   The lib runs in an internal thread; you just read the
#   last value available at each frame — no blocking call.

try:
    from dualsense_controller import DualSenseController as _DSC
    from dualsense_controller.api.DualSenseController import Mapping as _DSCMapping
    _HAS_DSC = True
except (ImportError, OSError):
    # ImportError: dualsense-controller not installed
    # OSError     : hidapi shared library missing (pip install hidapi)
    _DSC = _DSCMapping = None
    _HAS_DSC = False

_dsc_instance: "_DSC | None" = None
_dsc_active   = False
import time
import threading

_dsc_last_scan_time = 0.0
_DSC_SCAN_INTERVAL = 10.0  # limit device enumeration to once every 10 seconds if not active
_dsc_is_scanning = False

def _dsc_scan_worker():
    global _dsc_instance, _dsc_active, _dsc_is_scanning
    try:
        devs = _DSC.enumerate_devices()
        if not devs:
            return
        if _dsc_instance is not None:
            try:
                _dsc_instance.deactivate()
            except Exception:
                pass
        _dsc_instance = _DSC(
            mapping=_DSCMapping.NORMALIZED,   # sticks -1..1, triggers 0..1
            left_joystick_deadzone=0,
            right_joystick_deadzone=0,
            left_trigger_deadzone=0,
            right_trigger_deadzone=0,
        )
        _dsc_instance.activate()
        _dsc_active = True
    except Exception:
        _dsc_instance = None
        _dsc_active   = False
    finally:
        _dsc_is_scanning = False

def _dsc_init() -> bool:
    """Tent to activate DualSense via dualsense-controller. Samepotent and restrained in time."""
    global _dsc_instance, _dsc_active, _dsc_last_scan_time, _dsc_is_scanning
    if not _HAS_DSC:
        return False
    if _dsc_active and _dsc_instance is not None and _dsc_instance.is_active:
        return True
    
    # Throttle scan rate to prevent high CPU / micro-stutters from continuous USB/HID device enumeration
    now = time.time()
    if now - _dsc_last_scan_time < _DSC_SCAN_INTERVAL:
        return False
        
    if _dsc_is_scanning:
        return False

    _dsc_last_scan_time = now
    _dsc_is_scanning = True
    threading.Thread(target=_dsc_scan_worker, daemon=True).start()
    return False

def _poll_dualsense() -> "XINPUT_STATE | None":
    """
    Reads the current condition of the DualSense via
    dualsense-controller and returns it as standard XINPUT_STATE.

    Sticks are in float -1..1 (NORMALIZED) → converted to int16.
    The triggers are in float 0..1 → converted to uint8.
    The stick Y is already reversed by the lib (high = positive).
    """
    if not _dsc_init():
        return None
    dc = _dsc_instance
    if dc is None or not dc.is_active:
        return None
    try:
        st = XINPUT_STATE()
        gp = st.Gamepad

        # ── Buttons face ──────────────────────────────────────────────
        w = 0
        if dc.btn_cross.pressed:    w |= 0x1000  # A
        if dc.btn_circle.pressed:   w |= 0x2000  # B
        if dc.btn_square.pressed:   w |= 0x4000  # X
        if dc.btn_triangle.pressed: w |= 0x8000  # Y

        # ── Shoulder buttons ───────────────────────────────────────────
        if dc.btn_l1.pressed:       w |= 0x0100  # LB
        if dc.btn_r1.pressed:       w |= 0x0200  # RB

        # ── Sticks (click) ────────────────────────────────────────────
        if dc.btn_l3.pressed:       w |= 0x0040  # L3
        if dc.btn_r3.pressed:       w |= 0x0080  # R3

        # ── System buttons ───────────────────────────────────────────
        if dc.btn_create.pressed:   w |= 0x0020  # Create/Share → Back
        if dc.btn_options.pressed:  w |= 0x0010  # Options      → Start
        if dc.btn_ps.pressed:       w |= 0x0400  # PS Logo      → Guide

        # ── D-Pad ─────────────────────────────────────────────────────
        if dc.btn_up.pressed:       w |= 0x0001
        if dc.btn_down.pressed:     w |= 0x0002
        if dc.btn_left.pressed:     w |= 0x0004
        if dc.btn_right.pressed:    w |= 0x0008

        gp.wButtons = w

        # ── Sticks analogiques (NORMALIZED : -1.0 .. 1.0) ────────────
        def _stick(v: float) -> int:
            return int(max(-32768, min(32767, v * 32767)))

        lx = dc.left_stick_x.value  or 0.0
        ly = dc.left_stick_y.value  or 0.0   # already "high = positive" in NORMALIZED
        rx = dc.right_stick_x.value or 0.0
        ry = dc.right_stick_y.value or 0.0

        gp.sThumbLX =  _stick(lx)
        gp.sThumbLY =  _stick(ly)   # No reinversion: NORMALIZED does it
        gp.sThumbRX =  _stick(rx)
        gp.sThumbRY =  _stick(ry)

        # ── Analog triggers (NORMALIZED: 0.0 .. 1.0) ──────────
        def _trig(v: float) -> int:
            return int(max(0, min(255, (v or 0.0) * 255)))

        gp.bLeftTrigger  = _trig(dc.left_trigger.value)
        gp.bRightTrigger = _trig(dc.right_trigger.value)

        st.dwPacketNumber = 1
        return st

    except Exception:
        # Lost connection: reset to next call
        global _dsc_active
        _dsc_active = False
        return None

def dsc_set_lightbar(r: int, g: int, b: int) -> None:
    """
    Change the colour of the lightbar of the DualSense (0-255 per channel).
    Has no effect if the controller is not connected via this backend.
    """
    if _dsc_instance is not None and _dsc_instance.is_active:
        try:
            _dsc_instance.lightbar.set_color(r, g, b)
        except Exception:
            pass

def dsc_set_rumble(left: int, right: int) -> None:
    """
    Trigger a haptic return (0-255 per engine).
    Has no effect if the controller is not connected via this backend.
    """
    if _dsc_instance is not None and _dsc_instance.is_active:
        try:
            _dsc_instance.left_rumble.set(left)
            _dsc_instance.right_rumble.set(right)
        except Exception:
            pass

# ── Structures XInput ────────────────────────────────────────────────────────

class XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [
        ("wButtons",      ctypes.c_uint16),
        ("bLeftTrigger",  ctypes.c_uint8),
        ("bRightTrigger", ctypes.c_uint8),
        ("sThumbLX",      ctypes.c_int16),
        ("sThumbLY",      ctypes.c_int16),
        ("sThumbRX",      ctypes.c_int16),
        ("sThumbRY",      ctypes.c_int16),
    ]

class XINPUT_STATE(ctypes.Structure):
    _fields_ = [
        ("dwPacketNumber", ctypes.c_uint32),
        ("Gamepad",        XINPUT_GAMEPAD),
    ]

# ── 1. XInput (Windows) ──────────────────────────────────────────────────────

_xinput = None
if sys.platform == "win32":
    for _lib in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
        try:
            _xinput = getattr(ctypes.windll, _lib)
            break
        except OSError:
            pass

def _poll_xinput(user_index=0):
    if not _xinput:
        return None
    st = XINPUT_STATE()
    return st if _xinput.XInputGetState(user_index, ctypes.byref(st)) == 0 else None

# ── 2. pygame (joystick brut — fallback uniquement) ──────────────────────────

try:
    import pygame as _pg
    # N'initialiser QUE display (dummy) + joystick.
    # _pg.init() also initialized the mixer — with SDL_AUDIODRIVER=dummy at the
    # time, which made all the sounds of the app mute. The mixer was initialized
    # by services/sound.py at the first sound, with the real audio driver.
    _HAS_PG = True
except Exception:
    _pg = None
    _HAS_PG = False

_last_pump_time = 0.0
_PUMP_MIN_INTERVAL_S = 0.010  # not more than one SDL pump every 10m
_pg_initialized = False


def _ensure_pygame():
    # Both initialization and event handling belong to the reader thread.
    global _pg_initialized
    if _pg is None:
        return False
    if not _pg_initialized:
        _pg.display.init()
        _pg.joystick.init()
        _pg_initialized = True
    return True


def _pump_locked():
    """Pumps SDL events. To be called ONLY by holding _cache_lock."""
    global _last_pump_time
    if not _ensure_pygame():
        return
    now = time.monotonic()
    if now - _last_pump_time < _PUMP_MIN_INTERVAL_S:
        return
    _last_pump_time = now
    try:
        _pg.event.pump()
        # Only joystick events belong to this reader; leave audio events alone.
        kinds = [_pg.JOYAXISMOTION, _pg.JOYBALLMOTION, _pg.JOYHATMOTION,
                 _pg.JOYBUTTONDOWN, _pg.JOYBUTTONUP, _pg.JOYDEVICEADDED,
                 _pg.JOYDEVICEREMOVED]
        _pg.event.clear(kinds)
    except Exception:
        pass


def pump():
    """
    Updates the pygame state of the controllers (falback joystick raw).

    Thread-safe: SDL pump is serialized with controllers via
    _cache_lock — SDL is not thread-safe and competing calls
    (overlay controller on the GUI thread + hotkey loop in the background)
    caused freezes on some machines or drivers.

    Call became optional: get_gamepad_state() pumpes
    already itself when the backend pygame is used.
    """
    get_gamepad_state()

# ── 3. Fallback joystick brut ────────────────────────────────────────────────
#
# Mappings officiels pygame.joystick (source : docs pygame v2.6) :
#
# ┌─────────────────────────────────────────────────────────────────────┐
# Promotional │ DualShock 4 — 6 axes, 16 buttons (recognized "PS4 Controller") │
# │  Btn  0=Cross  1=Circle  2=Square  3=Triangle                       │
# │  Btn  4=Share  5=PS  6=Options  7=L3  8=R3  9=L1  10=R1            │
# │  Btn 11=D↑  12=D↓  13=D←  14=D→  15=Touchpad                      │
# │  Axe  0=LX  1=LY  2=RX  3=RY  4=L2  5=R2                          │
# ├─────────────────────────────────────────────────────────────────────┤
# Promotional │ DualSense — 6 axes, 13 buttons, 1 hat (D-pad via hat 0) │
# │  Btn  0=Cross  1=Circle  2=Square  3=Triangle                       │
# │  Btn  4=L1  5=R1  6=L2(digital)  7=R2(digital)                     │
# │  Btn  8=Share  9=Options  10=PS  11=L3  12=R3                      │
# │  Axe  0=LX  1=LY  2=RX  3=RY  4=L2  5=R2                          │
# └─────────────────────────────────────────────────────────────────────┘

_fb_joy = None
_fb_cnt = 0
_last_joy_scan_time = 0.0
_JOY_SCAN_INTERVAL = 3.0  # limit pygame joystick scan to once every 3 seconds if not connected

def _get_joy_fb():
    global _fb_joy, _fb_cnt, _last_joy_scan_time
    if _pg is None:
        return None
    
    now = time.monotonic()
    if now - _last_joy_scan_time < _JOY_SCAN_INTERVAL:
        return _fb_joy
    _last_joy_scan_time = now

    try:
        n = _pg.joystick.get_count()
        if n == 0:
            _fb_joy = None
            return None
        if _fb_joy is None or n != _fb_cnt:
            try:
                j = _pg.joystick.Joystick(0)
                j.init()
                _fb_joy = j
                _fb_cnt = n
            except Exception:
                _fb_joy = None
    except Exception:
        _fb_joy = None
    return _fb_joy

def _norm_trig(v):
    """
    Normalizes a trigger value in [0, 1].
    SDL2 joystick reports PS triggers in [-1, 1] (rest = -1).
    """
    if v < 0.0:
        return (v + 1.0) / 2.0
    return v

def _poll_fallback():
    """
    Fallback joystick raw with correct mappings DS4 and DualSense.
    Mappings based on the official pygame v2.6 documentation.
    """
    joy = _get_joy_fb()
    if joy is None:
        return None

    name = joy.get_name().lower()
    is_ps = any(term in name for term in (
        "wireless controller", "dualshock", "dualsense", "playstation",
        "sony", "ps4", "ps5", "ps4 controller"
    ))

    if not is_ps:
        return None

    # DS4 vs DS5 detection:
    # The DualSense presents itself as "Sony Interactive Entertainment Wireless Controller" or
    # contains "dualsense". The DS4 is presented as "PS4 Controller" or "Wireless Controller".
    is_ds5 = "dualsense" in name or ("wireless controller" in name and joy.get_numbuttons() <= 13)

    nb  = joy.get_numbuttons()
    w   = 0

    if is_ds5:
        # ── DualSense (PS5) via SDL2/pygame ──────────────────────────
        # Mapping corrected based on actual SDL2 behavior:
        #   Btn  0 = Croix      Btn  1 = Rond
        #   Btn 2 = Square Btn 3 = Triangle
        #   Btn  4 = Create     Btn  5 = PS Logo
        #   Btn  6 = Options    Btn  7 = L3
        #   Btn  8 = R3         Btn  9 = L1
        #   Btn 10 = R1         Btn 11..14 = D-Pad ↑↓←→
        #   Hat 0 = D-Pad (some drivers — kept as a complement)
        DS5_BUTTON_MAP = {
            0:  0x1000,  # Croix     → A
            1:  0x2000,  # Rond      → B
            2:  0x4000,  # Square → X
            3:  0x8000,  # Triangle  → Y
            4:  0x0020,  # Create    → Back
            5:  0x0400,  # PS Logo   → Guide
            6:  0x0010,  # Options   → Start
            7:  0x0040,  # L3        → L3
            8:  0x0080,  # R3        → R3
            9:  0x0100,  # L1        → LB
            10: 0x0200,  # R1        → RB
            11: 0x0001,  # D-Pad ↑
            12: 0x0002,  # D-Pad ↓
            13: 0x0004,  # D-Pad ←
            14: 0x0008,  # D-Pad →
            # 6=L2 digital, 7=R2 digital ignored → managed via 4/5 axes
        }
        for idx, mask in DS5_BUTTON_MAP.items():
            if idx < nb and joy.get_button(idx):
                w |= mask

        # D-pad via hat in addition (if buttons 11-14 absent)
        if joy.get_numhats() > 0 and not (w & 0x000F):
            hx, hy = joy.get_hat(0)
            if hy ==  1: w |= 0x0001  # up
            if hy == -1: w |= 0x0002  # down
            if hx == -1: w |= 0x0004  # left
            if hx ==  1: w |= 0x0008  # right

    else:
        # ── DualShock 4 (PS4) ────────────────────────────────────────
        # 16 buttons, D-pad in 11-14 buttons (and sometimes also via hat)
        DS4_BUTTON_MAP = {
            0:  0x1000,  # Cross     → A
            1:  0x2000,  # Circle    → B
            2:  0x4000,  # Square    → X
            3:  0x8000,  # Triangle  → Y
            4:  0x0020,  # Share → Back ← DS4: Share=4 (not L1!)
            5:  0x0400,  # PS Logo   → Guide    ← DS4: PS=5
            6:  0x0010,  # Options   → Start    ← DS4: Options=6
            7:  0x0040,  # L3        → L3       ← DS4: L3=7
            8:  0x0080,  # R3        → R3       ← DS4: R3=8
            9:  0x0100,  # L1        → LB       ← DS4: L1=9
            10: 0x0200,  # R1        → RB       ← DS4: R1=10
            11: 0x0001,  # D-Pad ↑ ← DS4: D-pad in buttons 11-14
            12: 0x0002,  # D-Pad ↓
            13: 0x0004,  # D-Pad ←
            14: 0x0008,  # D-Pad →
            15: 0x0000,  # Touchpad → Ignored
        }
        for idx, mask in DS4_BUTTON_MAP.items():
            if idx < nb and joy.get_button(idx):
                w |= mask

        # Note: on DS4, the D-pad is in buttons 11-14 (already in the map above).
        # Some old drivers also expose it via hat(0) — Hat detection is kept
        # as a complement, but only if no direction is already detected.
        if joy.get_numhats() > 0 and not (w & 0x000F):
            hx, hy = joy.get_hat(0)
            if hy ==  1: w |= 0x0001
            if hy == -1: w |= 0x0002
            if hx == -1: w |= 0x0004
            if hx ==  1: w |= 0x0008

    st = XINPUT_STATE()
    gp = st.Gamepad
    gp.wButtons = w

    # ── Axes (identiques DS4 et DS5) ─────────────────────────────────
    # Axe 0=LX  1=LY  2=RX  3=RY  4=L2  5=R2
    num_axes = joy.get_numaxes()
    def ax(i):
        return joy.get_axis(i) if i < num_axes else 0.0

    gp.sThumbLX = int(max(-32768, min(32767,  ax(0) * 32767)))
    gp.sThumbLY = int(max(-32768, min(32767, -ax(1) * 32767)))  # Inverted Y

    gp.sThumbRX = int(max(-32768, min(32767,  ax(2) * 32767)))
    gp.sThumbRY = int(max(-32768, min(32767, -ax(3) * 32767)))  # Inverted Y

    # Pickles: axes 4 (L2) and 5 (R2)
    # SDL2 joystick reports them to [-1, 1] with -1 = released, 1 = deep down
    lt_val = _norm_trig(ax(4)) if num_axes > 4 else 0.0
    rt_val = _norm_trig(ax(5)) if num_axes > 5 else 0.0
    gp.bLeftTrigger  = int(max(0, min(255, lt_val * 255)))
    gp.bRightTrigger = int(max(0, min(255, rt_val * 255)))

    st.dwPacketNumber = 1
    return st

# ── API publique ─────────────────────────────────────────────────────────────

_active_backend = -1  # -1 = none, 0 = dualsense, 1 = xinput, 2 = fallback

# ── Cache shared with TTL to avoid competing XInput/SDL calls ─────
# Plusieurs composants (controller overlay, overlay_hold_loop, hotkey_loop)
# Called get_gamepad_state() simultaneously from different
# threads, multiplying calls to XInputGetState() — API shared
# with Rocket League, causing micro-stalls/freezes in the game.
# The TTL cache guarantees that only one physical call is made in 30ms.
_cached_state      = None
_cached_state_time = 0.0
_CACHE_TTL_S       = 0.030  # 30ms — suitable for a 20Hz (50ms) poll
_cache_lock        = threading.Lock()

def get_gamepad_state(user_index=0):
    """
    Returns XINPUT_STATE or None if no controller is connected.

    Backend Order of Priority:
      0. dualsense-controller  — DualSense PS5 via HID natif (pip install dualsense-controller)
      1. XInput — Windows only, all XInput controllers
      2. Joystick brut pygame  — fallback PS4/PS5 via pygame.joystick

    Once a controller is found, we don't look for the other backends anymore.
    The result is cached 30ms to avoid competing calls since
    plusieurs threads (controller overlay + hotkey loop + overlay hold loop).
    """
    return _reader.get(user_index)[0]


def _get_gamepad_state_raw(user_index=0):
    """Real controller poll — only called from get_gamepad_state()."""
    global _active_backend

    # ── Fast path if a backend is already active ──
    if _active_backend == 0:
        st = _poll_dualsense()
        if st is not None: return st
        _active_backend = -1
    elif _active_backend == 1:
        st = _poll_xinput(user_index)
        if st is not None: return st
        _active_backend = -1
    elif _active_backend == 2:
        _pump_locked()
        st = _poll_fallback()
        if st is not None: return st
        _active_backend = -1

    # Prefer XInput before enumerating USB/HID devices. Once connected,
    # keep the same backend until the device disconnects.
    if sys.platform == "win32":
        st = _poll_xinput(user_index)
        if st is not None:
            _active_backend = 1
            return st

    st = _poll_dualsense()
    if st is not None:
        _active_backend = 0
        return st

    # 2. Joystick brut (fallback)
    _pump_locked()
    st = _poll_fallback()
    if st is not None:
        _active_backend = 2
        return st

    return None

def _detected_controller_type_raw() -> str:
    """
    Returns 'ps5', 'ps4' or 'xbox' according to the active controller.
    """
    global _active_backend
    if _active_backend == 0:
        return "ps5"
    elif _active_backend == 1:
        return "xbox"
    elif _active_backend == 2:
        joy = _get_joy_fb()
        name = joy.get_name().lower() if joy else ""
        if name:
            if any(term in name for term in ("dualsense", "ps5")):
                return "ps5"
            if any(term in name for term in ("dualshock", "ps4", "playstation", "sony", "wireless controller")):
                return "ps4"
        return "xbox"
    return "xbox"


def _read_controller(index):
    state = _get_gamepad_state_raw(index)
    return state, _detected_controller_type_raw()


def _close_controller():
    global _pg_initialized
    if _dsc_instance is not None:
        try:
            _dsc_instance.deactivate()
        except Exception:
            pass
    if _pg_initialized:
        _pg.joystick.quit()
        _pg.display.quit()
        _pg_initialized = False


from services.controller_reader import ControllerReader
_reader = ControllerReader(_read_controller, _close_controller)


def get_detected_controller_type() -> str:
    return _reader.controller_type


def shutdown():
    _reader.stop()

# ── Diagnostic ───────────────────────────────────────────────────────────────


def print_raw_state():
    import time
    if not _HAS_PG and not _HAS_DSC:
        print("No backend available (pygame and dualsense-controller are missing).")
        return
    print("Waiting for a controller… (Ctrl+C to quit)\n")
    last_name = None
    while True:
        pump()

        # ── Backend 0 : dualsense-controller ──────────────────────────
        if _dsc_init() and _dsc_instance is not None and _dsc_instance.is_active:
            dc = _dsc_instance
            name = "DualSense [dualsense-controller]"
            if name != last_name:
                print(f"\n>>> '{name}'  mode=dualsense_controller")
                last_name = name
            try:
                pressed = []
                btns = {
                    "Cross": dc.btn_cross, "Circle": dc.btn_circle,
                    "Square": dc.btn_square, "Triangle": dc.btn_triangle,
                    "L1": dc.btn_l1, "R1": dc.btn_r1,
                    "L3": dc.btn_l3, "R3": dc.btn_r3,
                    "Create": dc.btn_create, "Options": dc.btn_options,
                    "PS": dc.btn_ps,
                    "↑": dc.btn_up, "↓": dc.btn_down,
                    "←": dc.btn_left, "→": dc.btn_right,
                }
                for label, btn in btns.items():
                    if btn.pressed:
                        pressed.append(label)
                axes = {
                    "LX": round(dc.left_stick_x.value or 0, 3),
                    "LY": round(dc.left_stick_y.value or 0, 3),
                    "RX": round(dc.right_stick_x.value or 0, 3),
                    "RY": round(dc.right_stick_y.value or 0, 3),
                    "LT": round(dc.left_trigger.value or 0, 3),
                    "RT": round(dc.right_trigger.value or 0, 3),
                }
                print(f"\rPressed={pressed}  Axes={axes}   ", end="", flush=True)
            except Exception as e:
                print(f"\r[DualSense read error: {e}]", end="", flush=True)
            time.sleep(0.05)
            continue

        # ── Backend 1/2 : XInput / joystick brut ──────────────────────
        joy = _get_joy_fb()
        if joy is None:
            print("\r[no controller]", end="", flush=True)
            time.sleep(0.2)
            continue

        name = joy.get_name()
        if name != last_name:
            print(f"\n>>> '{name}'  mode=joystick_fallback")
            last_name = name

        axes = [round(joy.get_axis(i), 3) for i in range(joy.get_numaxes())]
        btns = [joy.get_button(i) for i in range(joy.get_numbuttons())]
        hats = [joy.get_hat(i) for i in range(joy.get_numhats())]
        print(f"\rAxes={axes}  Btns={btns}  Hats={hats}   ", end="", flush=True)
        time.sleep(0.05)

if __name__ == "__main__":
    print_raw_state()
