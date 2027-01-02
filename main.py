import pygame
import math
import sys
import os
import json
import random
import array
import colorsys
import time

# ==================== CRASH REPORT (privremeno, za trazenje greske) ====================
import faulthandler, traceback

def _setup_crash_report():
    base = os.environ.get("ANDROID_PRIVATE") or os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(base, "crash_report.txt")
    old = ""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f: old = f.read().strip()
    except Exception: pass
    if old:
        try:
            pygame.init()
            scr = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            w, h = scr.get_size()
            font = pygame.font.Font(None, max(24, w // 30))
            lines = ["GRESKA - napravi screenshot pa dodirni ekran", ""]
            for raw in old.splitlines()[-30:]:
                while raw:
                    lines.append(raw[:64]); raw = raw[64:]
            scr.fill((0, 0, 0))
            y = h // 12
            for line in lines[:2] + lines[2:][-40:]:
                scr.blit(font.render(line, True, (255, 255, 255)), (w // 40, y))
                y += font.get_linesize()
            pygame.display.flip()
            shown = time.time(); waiting = True
            while waiting:
                for ev in pygame.event.get():
                    if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.QUIT) and time.time() - shown > 1.5: waiting = False
                time.sleep(0.05)
        except Exception: pass
    try:
        log = open(path, "w", encoding="utf-8")
        faulthandler.enable(file=log)
        def hook(etype, value, tb):
            traceback.print_exception(etype, value, tb, file=log); log.flush()
            traceback.print_exception(etype, value, tb)
        sys.excepthook = hook
    except Exception: pass

_setup_crash_report()

# ==================== PATHS, SETTINGS & SAVE SYSTEM ====================
def _get_base_data_dir():
    ap = os.environ.get("ANDROID_PRIVATE")
    if ap and os.path.isdir(ap): return ap
    try:
        from jnius import autoclass
        act = autoclass('org.kivy.android.PythonActivity').mActivity
        if act and act.getFilesDir():
            p = act.getFilesDir().getAbsolutePath()
            if p and os.path.isdir(p): return p
    except Exception: pass
    try: return os.path.dirname(os.path.abspath(__file__))
    except Exception: return os.getcwd()

def _data_path(fn): return os.path.join(_get_base_data_dir(), fn)

SETTINGS_FILE = _data_path("apex_titan_settings.json")
SAVE_FILE = _data_path("apex_titan_save.json")

DEFAULT_CTRL_BINDINGS = {
    "SLAM":       {"type": "btn",  "id": 0},
    "BURROW":     {"type": "btn",  "id": 1},
    "LEAP":       {"type": "btn",  "id": 3},
    "STATS":      {"type": "axis", "id": 4, "dir": 1},
    "UI_CONFIRM": {"type": "btn",  "id": 0},
    "UI_BACK":    {"type": "btn",  "id": 1},
}

game_settings = {
    "sound": True, "haptics": True, "haptic_lvl": 2, "shake": True, "lighting": True, "fps": 60,
    "ctrl_move_stick": "LEFT", "ctrl_dpad_play": False, "ctrl_rumble": True, "ctrl_rumble_lvl": 2,
    "ctrl_bindings": {k: dict(v) for k, v in DEFAULT_CTRL_BINDINGS.items()},
}

def load_settings():
    try:
        if os.path.exists(SETTINGS_FILE):
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f: data = json.load(f)
            if isinstance(data, dict):
                for k in ("sound", "haptics", "shake", "lighting", "ctrl_dpad_play", "ctrl_rumble"):
                    if k in data: game_settings[k] = bool(data[k])
                if "haptic_lvl" in data: game_settings["haptic_lvl"] = max(1, min(3, int(data["haptic_lvl"])))
                if "ctrl_rumble_lvl" in data: game_settings["ctrl_rumble_lvl"] = max(1, min(3, int(data["ctrl_rumble_lvl"])))
                if "fps" in data: game_settings["fps"] = 30 if int(data["fps"]) <= 30 else 60
                if data.get("ctrl_move_stick") in ("LEFT", "RIGHT"): game_settings["ctrl_move_stick"] = data["ctrl_move_stick"]
                bd = data.get("ctrl_bindings")
                if isinstance(bd, dict):
                    for k in DEFAULT_CTRL_BINDINGS:
                        if isinstance(bd.get(k), dict) and "type" in bd[k] and "id" in bd[k]:
                            game_settings["ctrl_bindings"][k] = dict(bd[k])
    except Exception: pass

def save_settings():
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f: json.dump(game_settings, f, indent=2)
    except Exception: pass

def has_save_file():
    try: return os.path.exists(SAVE_FILE)
    except Exception: return False

def get_save_summary():
    try:
        with open(SAVE_FILE, "r", encoding="utf-8") as f: data = json.load(f)
        lvl = int(data["scorpion"]["evo_level"])
        ah = sum(1 for h in data["anthills"] if h.get("active"))
        return f"LVL {lvl} | {ah}/8 ANTHILLS"
    except Exception: return None

def delete_save_file():
    try:
        if os.path.exists(SAVE_FILE): os.remove(SAVE_FILE)
    except Exception: pass

load_settings()

# ==================== PHONE HAPTICS (AUTO-OFF WHEN CONTROLLER CONNECTED) ====================
vibrate_fn = lambda ms, strength=255: None
try:
    from jnius import autoclass
    act = autoclass('org.kivy.android.PythonActivity').mActivity
    vib = act.getSystemService(autoclass('android.content.Context').VIBRATOR_SERVICE)
    sdk_int = autoclass('android.os.Build$VERSION').SDK_INT
    VE = autoclass('android.os.VibrationEffect') if sdk_int >= 26 else None
    def trigger_vibe(ms, strength=255):
        try:
            if vib and vib.hasVibrator():
                if VE and sdk_int >= 26: vib.vibrate(VE.createOneShot(int(ms), min(255, max(1, int(strength)))))
                else: vib.vibrate(int(ms))
        except Exception: pass
    vibrate_fn = trigger_vibe
except Exception: pass

_HAPTIC_MULT = {1: 0.35, 2: 0.65, 3: 1.0}

# ==================== ANDROID 12+ DUALSENSE LED + RUMBLE BRIDGE & CONTROLLER MANAGER ====================
try:
    from pygame._sdl2 import controller as _sdl2_ctrl
except Exception:
    _sdl2_ctrl = None

FORM_LED_COLORS = {
    "NORMAL": (210, 226, 255), "OVERDRIVE": (255, 32, 46), "MAGMA": (255, 92, 10),
    "POISON": (36, 255, 58), "CROWN": (255, 198, 22), "OVERLORD": (255, 44, 20), "DOWNED": (140, 24, 34),
}

CTRL_ACTIONS_UI = (
    ("OPTIONS",    "F · OPTIONS/PAUSE",  True,  "F MENU (LOCKED)"),
    ("SHARE",      "B · SCREENSHOT",     True,  "B SHARE (LOCKED)"),
    ("SPEED_TOG",  "L3/R3 · SPRINT",     True,  "STICK PRESS (+50%)"),
    ("STATS",      "LIVE STATS",         False, None),
    ("SLAM",       "SLAM ATTACK",        False, None),
    ("BURROW",     "BURROW",             False, None),
    ("LEAP",       "LEAP (BURROWED)",    False, None),
    ("UI_CONFIRM", "MENU SELECT",        False, None),
    ("UI_BACK",    "MENU BACK",          False, None),
)

def format_ctrl_binding(b):
    if not isinstance(b, dict): return "NONE"
    t, bid = b.get("type"), b.get("id", 0)
    if t == "btn":
        return {0:"CROSS / A",1:"CIRCLE / B",2:"SQUARE / X",3:"TRIANGLE / Y",4:"B SHARE",5:"PS HOME",
                6:"F MENU",7:"L3",8:"R3",9:"L1",10:"R1",11:"DPAD UP",12:"DPAD DN",13:"DPAD L",14:"DPAD R"}.get(bid, f"BTN {bid}")
    if t == "axis": return "L2 TRIGGER" if bid in (4, 2) else ("R2 TRIGGER" if bid == 5 else f"AXIS {bid}")
    if t == "hat":
        vx, vy = b.get("val", (0, 0))
        return "DPAD " + ("UP" if vy > 0 else ("DN" if vy < 0 else ("R" if vx > 0 else "L")))
    return "NONE"

class _AndroidDualSenseBridge:
    def __init__(self):
        self.ready = False; self._InputDevice = self._VE = self._LSB = self._LRB = None
        self._light_session = None; self._rgb_lights = []; self._vib_mgr = None
        try:
            from jnius import autoclass
            if autoclass('android.os.Build$VERSION').SDK_INT >= 31:
                self._InputDevice = autoclass('android.view.InputDevice')
                self._VE = autoclass('android.os.VibrationEffect')
                self._LSB = autoclass('android.hardware.lights.LightState$Builder')
                self._LRB = autoclass('android.hardware.lights.LightsRequest$Builder')
                self.ready = True; self.scan()
        except Exception: self.ready = False
    def close(self):
        if self._light_session is not None:
            try: self._light_session.close()
            except Exception: pass
        self._light_session = None; self._rgb_lights = []; self._vib_mgr = None
    def scan(self):
        if not self.ready: return
        try:
            self.close()
            for did in self._InputDevice.getDeviceIds():
                dev = self._InputDevice.getDevice(int(did))
                if dev is None: continue
                src = int(dev.getSources())
                if not ((src & 0x00000401) == 0x00000401 or (src & 0x01000010) == 0x01000010): continue
                try:
                    vm = dev.getVibratorManager()
                    if vm is not None and len(vm.getVibratorIds()) > 0: self._vib_mgr = vm
                except Exception: pass
                try:
                    lm = dev.getLightsManager()
                    if lm is not None:
                        ls = lm.getLights()
                        rgb = [ls.get(i) for i in range(ls.size()) if ls.get(i).hasRgbControl()]
                        if rgb: self._rgb_lights = rgb; self._light_session = lm.openSession()
                except Exception: pass
                break
        except Exception: self.close()
    def set_led(self, r, g, b):
        if not self.ready or self._light_session is None or not self._rgb_lights: return False
        try:
            argb = (0xFF << 24) | ((r & 255) << 16) | ((g & 255) << 8) | (b & 255)
            if argb >= 0x80000000: argb -= 0x100000000
            st = self._LSB().setColor(int(argb)).build(); rb = self._LRB()
            for lt in self._rgb_lights: rb.addLight(lt, st)
            self._light_session.requestLights(rb.build()); return True
        except Exception: return False
    def rumble(self, low, high, ms):
        if not self.ready or self._vib_mgr is None: return False
        try:
            vids = self._vib_mgr.getVibratorIds(); n = len(vids)
            if n >= 2:
                a0, a1 = int(max(0.0, min(1.0, low))*255), int(max(0.0, min(1.0, high))*255)
                if a0 > 0: self._vib_mgr.getVibrator(int(vids[0])).vibrate(self._VE.createOneShot(int(ms), a0))
                if a1 > 0: self._vib_mgr.getVibrator(int(vids[1])).vibrate(self._VE.createOneShot(int(ms), a1))
                return True
            elif n == 1:
                a = int(max(0.0, min(1.0, max(low, high)))*255)
                if a > 0: self._vib_mgr.getVibrator(int(vids[0])).vibrate(self._VE.createOneShot(int(ms), a))
                return True
        except Exception: pass
        return False

class ControllerManager:
    DEADZONE = 0.22
    _SENSOR_WORDS = ("accel", "gyro", "sensor", "motion", "gravity", "orient", "rotat", "touch", "fingerprint", "compass", "magnet")
    def __init__(self):
        self.joys, self.sdl_ctrls = {}, {}
        self.android_bridge = _AndroidDualSenseBridge()
        self.input_mode = "TOUCH"
        self.move_x = self.move_y = 0.0; self.dpad_x = self.dpad_y = 0
        self.nav_cd = 0.0; self.axis_active, self.axis_rested = {}, {}; self.prev_dpad = (0, 0); self._last_led = None
        self.live_lstick = (0.0, 0.0); self.live_rstick = (0.0, 0.0); self.live_pressed = set()
    def init_devices(self):
        pygame.joystick.init()
        if _sdl2_ctrl is not None:
            try: _sdl2_ctrl.init()
            except Exception: pass
        self.refresh_all()
    def is_connected(self): return len(self.joys) > 0
    def _is_real_gamepad(self, j):
        try:
            name = j.get_name().lower()
            return (not any(w in name for w in self._SENSOR_WORDS)) and j.get_numbuttons() >= 6
        except Exception: return False
    def _attach_joy(self, dev_idx):
        try:
            j = pygame.joystick.Joystick(dev_idx); j.init()
            if not self._is_real_gamepad(j):
                try: j.quit()
                except Exception: pass
                return
            iid = j.get_instance_id(); self.joys[iid] = j
            if _sdl2_ctrl is not None:
                try: self.sdl_ctrls[iid] = _sdl2_ctrl.Controller.from_joystick(j)
                except Exception: pass
            self.android_bridge.scan(); self._last_led = None
        except Exception: pass
    def refresh_all(self):
        self.joys.clear(); self.sdl_ctrls.clear()
        for i in range(pygame.joystick.get_count()): self._attach_joy(i)
    def on_device_added(self, dev_idx): self._attach_joy(dev_idx)
    def on_device_removed(self, inst_id):
        self.joys.pop(inst_id, None); self.sdl_ctrls.pop(inst_id, None); self.android_bridge.scan()
        if not self.joys:
            self.move_x = self.move_y = 0.0; self.dpad_x = self.dpad_y = 0
            self.live_lstick = self.live_rstick = (0.0, 0.0); self.live_pressed.clear(); self.input_mode = "TOUCH"
    def close(self): self.android_bridge.close()
    def set_led(self, rgb):
        r, g, b = max(0, min(255, int(rgb[0]))), max(0, min(255, int(rgb[1]))), max(0, min(255, int(rgb[2])))
        if self._last_led == (r, g, b) or not self.joys: return
        self._last_led = (r, g, b)
        if self.android_bridge.set_led(r, g, b): return
        for iid, j in self.joys.items():
            done = False
            if hasattr(j, "set_led"):
                try: j.set_led(r, g, b); done = True
                except Exception: pass
            if not done and iid in self.sdl_ctrls and hasattr(self.sdl_ctrls[iid], "set_led"):
                try: self.sdl_ctrls[iid].set_led(r, g, b)
                except Exception: pass
    def rumble(self, low_freq=0.5, high_freq=0.5, duration_ms=150, force=False):
        if not self.joys or (not force and not game_settings.get("ctrl_rumble", True)): return
        mult = _HAPTIC_MULT.get(int(game_settings.get("ctrl_rumble_lvl", 2)), 0.65)
        lf, hf, ms = max(0.0, min(1.0, low_freq*mult)), max(0.0, min(1.0, high_freq*mult)), max(15, int(duration_ms))
        if self.android_bridge.rumble(lf, hf, ms): return
        for iid, j in self.joys.items():
            ok = False
            try: ok = bool(j.rumble(lf, hf, ms))
            except Exception: ok = False
            if not ok and iid in self.sdl_ctrls:
                try: self.sdl_ctrls[iid].rumble(lf, hf, ms)
                except Exception: pass
    def _profile(self, j):
        if j is None: return "XBOX"
        name, nb = j.get_name().lower(), j.get_numbuttons()
        is_ps = any(k in name for k in ("ps4", "ps5", "dualshock", "dualsense", "sony", "wireless controller"))
        return "PS_SDL" if (is_ps and nb >= 15) else ("PS_HID" if (is_ps and nb == 14) else "XBOX")
    def special_button_role(self, joy_inst_id, btn_idx):
        prof = self._profile(self.joys.get(joy_inst_id))
        if prof == "PS_SDL": return {6:"OPTIONS", 4:"SHARE", 7:"L3", 8:"R3"}.get(btn_idx)
        if prof == "PS_HID": return {9:"OPTIONS", 8:"SHARE", 10:"L3", 11:"R3"}.get(btn_idx)
        return {7:"OPTIONS", 6:"SHARE", 8:"L3", 9:"R3"}.get(btn_idx)
    def is_dpad_button(self, joy_inst_id, btn_idx):
        return self._profile(self.joys.get(joy_inst_id)) == "PS_SDL" and btn_idx in (11, 12, 13, 14)
    def is_active_sprint_button(self, joy_inst_id, btn_idx):
        role = self.special_button_role(joy_inst_id, btn_idx)
        return (role == "L3" and game_settings["ctrl_move_stick"] == "LEFT") or (role == "R3" and game_settings["ctrl_move_stick"] == "RIGHT")
    def matches_binding(self, action, ev_type, ev_id, ev_val=None):
        b = game_settings["ctrl_bindings"].get(action)
        if not b or b.get("type") != ev_type or b.get("id") != ev_id: return False
        if ev_type == "hat": return tuple(b.get("val", (0, 0))) == tuple(ev_val)
        if ev_type == "axis": return b.get("dir", 1) == ev_val
        return True
    def _read_dpad(self, j):
        dx = dy = 0
        try:
            if j.get_numhats() > 0:
                hx, hy = j.get_hat(0)
                if hx != 0: dx = 1 if hx > 0 else -1
                if hy != 0: dy = -1 if hy > 0 else 1
            if dx == 0 and dy == 0 and self._profile(j) == "PS_SDL":
                if j.get_button(11): dy = -1
                elif j.get_button(12): dy = 1
                if j.get_button(13): dx = -1
                elif j.get_button(14): dx = 1
        except Exception: pass
        return dx, dy
    def _read_move_stick(self, j):
        try:
            na = j.get_numaxes()
            if game_settings["ctrl_move_stick"] == "RIGHT" and na >= 4: return j.get_axis(2), j.get_axis(3)
            if na >= 2: return j.get_axis(0), j.get_axis(1)
        except Exception: pass
        return 0.0, 0.0
    def poll(self, dt):
        if self.nav_cd > 0: self.nav_cd = max(0.0, self.nav_cd - dt)
        sx = sy = 0.0; dx = dy = 0
        ls = (0.0, 0.0); rs = (0.0, 0.0); pressed = set()
        for iid, j in self.joys.items():
            ax, ay = self._read_move_stick(j)
            if math.hypot(ax, ay) > math.hypot(sx, sy): sx, sy = ax, ay
            jdx, jdy = self._read_dpad(j)
            if jdx != 0: dx = jdx
            if jdy != 0: dy = jdy
            try:
                na = j.get_numaxes()
                if na >= 2: ls = (j.get_axis(0), j.get_axis(1))
                if na >= 4: rs = (j.get_axis(2), j.get_axis(3))
                if na >= 5 and j.get_axis(4) > 0.35: pressed.add("L2")
                if na >= 6 and j.get_axis(5) > 0.35: pressed.add("R2")
                nb = j.get_numbuttons()
                for bi in range(min(16, nb)):
                    if j.get_button(bi):
                        rl = self.special_button_role(iid, bi)
                        if rl: pressed.add(rl)
                        elif bi == 0: pressed.add("CROSS")
                        elif bi == 1: pressed.add("CIRCLE")
                        elif bi == 2: pressed.add("SQUARE")
                        elif bi == 3: pressed.add("TRIANGLE")
                        elif bi == 9: pressed.add("L1")
                        elif bi == 10: pressed.add("R1")
            except Exception: pass
        if dx < 0: pressed.add("DPAD_L")
        elif dx > 0: pressed.add("DPAD_R")
        if dy < 0: pressed.add("DPAD_U")
        elif dy > 0: pressed.add("DPAD_D")
        self.live_lstick, self.live_rstick, self.live_pressed = ls, rs, pressed
        mag = math.hypot(sx, sy)
        if mag > self.DEADZONE:
            sc = max(0.0, min(1.0, (mag - self.DEADZONE)/(1.0 - self.DEADZONE)))
            self.move_x, self.move_y = (sx/mag)*sc, (sy/mag)*sc; self.input_mode = "CONTROLLER"
        else: self.move_x = self.move_y = 0.0
        self.dpad_x, self.dpad_y = dx, dy
        if dx != 0 or dy != 0:
            self.input_mode = "CONTROLLER"
            if game_settings["ctrl_dpad_play"] and self.move_x == 0.0 and self.move_y == 0.0:
                dln = math.hypot(dx, dy); self.move_x, self.move_y = dx/dln, dy/dln
    def get_menu_nav_dir(self):
        cur = (self.dpad_x, self.dpad_y)
        if cur != (0, 0) and self.prev_dpad == (0, 0):
            self.prev_dpad = cur; self.nav_cd = 0.24; return cur
        self.prev_dpad = cur
        if self.nav_cd > 0: return 0, 0
        dx = dy = 0
        if cur != (0, 0): dx, dy = cur
        elif abs(self.move_y) > 0.52: dy = 1 if self.move_y > 0 else -1
        elif abs(self.move_x) > 0.52: dx = 1 if self.move_x > 0 else -1
        if dx or dy: self.nav_cd = 0.20
        return dx, dy

ctrl_mgr = ControllerManager()

def haptic(ms, strength=255, force=False, low=None, high=None):
    """Kad je spojen kontroler: vibrira SAMO kontroler, mobitel NE vibrira!"""
    if ctrl_mgr.is_connected():
        lf = (strength / 255.0) if low is None else low
        hf = (strength / 255.0) * 0.85 if high is None else high
        ctrl_mgr.rumble(lf, hf, ms, force=force)
        return
    if (force or game_settings["haptics"]) and vibrate_fn:
        try:
            mult = _HAPTIC_MULT.get(int(game_settings.get("haptic_lvl", 2)), 0.65)
            vibrate_fn(ms, max(1, min(255, int(round(strength * mult)))))
        except Exception: pass

# ==================== UPGRADED PROCEDURAL 16-BIT AUDIO (NATURAL RAIN + BOSS SFX!) ====================
audio_enabled = False
snd_step = snd_catch = snd_tear = snd_chew = snd_sting = None
snd_evolve = snd_burrow = snd_breath = snd_slam = snd_door = None
snd_charge = snd_dna = snd_hurt = snd_queen = snd_build = None
snd_frenzy = snd_fly = snd_clank = snd_crack = snd_poison = None
snd_leap = snd_spark = None
snd_sp_descend = snd_sp_drop = snd_sp_step = snd_sp_hiss = None
snd_sp_web = snd_webbed = snd_sp_pounce = snd_sp_bite = snd_sp_death = None
snd_amb_cricket = snd_amb_sand = snd_amb_rain = snd_amb_rain_drop = snd_amb_thunder = snd_amb_wind = None
snd_vespa_buzz = snd_vespa_dive = snd_vespa_strafe = snd_vespa_barrage = snd_vespa_gale = snd_vespa_swarm = snd_roar = None
snd_mantis_flutter = snd_mantis_snik = snd_mantis_cross = snd_ricochet = snd_scissors = snd_parry = snd_leaf = None
try:
    pygame.mixer.pre_init(22050, -16, 1, 512)
    pygame.init(); pygame.mixer.init()
    def make_snd(fn, dur, vol=0.7):
        sr = 22050; buf = array.array('h')
        for i in range(int(sr * dur)):
            buf.append(int(max(-1.0, min(1.0, fn(i / sr, dur))) * vol * 32767))
        return pygame.mixer.Sound(buffer=buf.tobytes())
    def make_lp_noise(dur, alpha=0.14, mod_fn=None, vol=0.22):
        """Low-pass filtrirani prirodni šum (meka kiša i vjetar bez pištanja!)."""
        sr = 22050; n = int(sr * dur); buf = array.array('h'); lp = 0.0; lp2 = 0.0
        for i in range(n):
            t = i / sr; lp += (random.uniform(-1.0, 1.0) - lp) * alpha; lp2 += (lp - lp2) * (alpha * 0.8)
            env = math.sin(math.pi * t / dur)
            if mod_fn is not None: env *= mod_fn(t, dur)
            buf.append(int(max(-1.0, min(1.0, lp2 * 2.4 * env)) * vol * 32767))
        return pygame.mixer.Sound(buffer=buf.tobytes())
    pi2 = 2 * math.pi
    snd_step   = make_snd(lambda t, d: (math.sin(pi2*(140-t*2000)*t)*0.6+random.uniform(-0.3,0.3))*(1-t/d)**2, 0.05, 0.42)
    snd_catch  = make_snd(lambda t, d: (random.uniform(-0.9,0.9) if t<0.015 else math.sin(pi2*320*t)*(1-t/d)), 0.08, 0.68)
    snd_tear   = make_snd(lambda t, d: (random.uniform(-0.7,0.7)*math.sin(pi2*60*t))*(1-(t/d)**0.5), 0.14, 0.74)
    snd_chew   = make_snd(lambda t, d: math.sin(pi2*(260-t*800)*t)*(1-t/d)+random.uniform(-0.25,0.25)*(1-t/d), 0.09, 0.56)
    snd_sting  = make_snd(lambda t, d: (math.sin(pi2*(190+t*860)*t)*0.68+(random.uniform(-0.7,0.7) if t>0.09 else 0))*(1-t/d), 0.22, 0.86)
    snd_evolve = make_snd(lambda t, d: math.sin(pi2*(110+t*650)*t)*math.sin(pi2*12*t)*(1-(t/d)**2), 0.45, 0.85)
    snd_burrow = make_snd(lambda t, d: (random.uniform(-0.8,0.8)*math.sin(pi2*45*t))*(1-t/d), 0.25, 0.68)
    snd_breath = make_snd(lambda t, d: (random.uniform(-0.35,0.35)*(1-math.cos(pi2*t/d)))*0.5, 0.42, 0.24)
    snd_slam   = make_snd(lambda t, d: (math.sin(pi2*(82-t*240)*t)*0.82+random.uniform(-0.5,0.5))*(1-t/d), 0.32, 0.90)
    snd_door   = make_snd(lambda t, d: (math.sin(pi2*72*t)+math.sin(pi2*108*t)*0.35+random.uniform(-0.25,0.25))*(1-math.cos(pi2*t/d)), 0.58, 0.70)
    snd_charge = make_snd(lambda t, d: math.sin(pi2*(70+t*420)*t)*(1-t/d), 0.35, 0.84)
    snd_dna    = make_snd(lambda t, d: math.sin(pi2*(520+t*950)*t)*(1-t/d), 0.18, 0.74)
    snd_hurt   = make_snd(lambda t, d: (math.sin(pi2*(160-t*300)*t)+random.uniform(-0.4,0.4))*(1-t/d), 0.22, 0.82)
    snd_queen  = make_snd(lambda t, d: (math.sin(pi2*(440+t*520)*t)*0.5+math.sin(pi2*(660+t*780)*t)*0.35+math.sin(pi2*220*t)*0.22)*math.sin(math.pi*t/d), 0.54, 0.66)
    snd_build  = make_snd(lambda t, d: (math.sin(pi2*(180+t*280)*t)*0.65+math.sin(pi2*390*t)*0.25)*(1-t/d)**1.3, 0.26, 0.52)
    snd_frenzy = make_snd(lambda t, d: (math.sin(pi2*(300+t*900)*t)*0.6+math.sin(pi2*(450+t*1100)*t)*0.3)*(1-t/d)**0.8, 0.24, 0.68)
    snd_fly    = make_snd(lambda t, d: math.sin(pi2*(760+t*480)*t)*(1-t/d)**1.6, 0.08, 0.30)
    snd_clank  = make_snd(lambda t, d: (math.sin(pi2*880*t)*0.55+math.sin(pi2*1340*t)*0.35)*(1-t/d)**2.2, 0.10, 0.58)
    snd_crack  = make_snd(lambda t, d: (random.uniform(-0.9,0.9)*0.7+math.sin(pi2*(420-t*1600)*t)*0.4)*(1-t/d)**1.5, 0.16, 0.78)
    snd_poison = make_snd(lambda t, d: (random.uniform(-0.5,0.5)*math.sin(pi2*24*t)+math.sin(pi2*(280-t*420)*t)*0.55)*(1-t/d), 0.28, 0.78)
    snd_leap   = make_snd(lambda t, d: (math.sin(pi2*(150+t*820)*t)*0.55+random.uniform(-0.35,0.35))*(1-t/d)**0.9, 0.20, 0.76)
    snd_spark  = make_snd(lambda t, d: (math.sin(pi2*(1180+t*920)*t)*0.6+math.sin(pi2*1760*t)*0.3)*(1-t/d)**2.0, 0.09, 0.44)
    snd_sp_descend = make_snd(lambda t, d: (random.uniform(-0.4,0.4)*0.6+math.sin(pi2*(420-t*280)*t)*0.4)*math.sin(math.pi*t/d), 0.45, 0.58)
    snd_sp_drop    = make_snd(lambda t, d: (math.sin(pi2*(52-t*110)*t)*0.9+random.uniform(-0.65,0.65))*(1-t/d)**0.75, 0.44, 0.94)
    snd_sp_step    = make_snd(lambda t, d: (math.sin(pi2*(190-t*2400)*t)*0.55+random.uniform(-0.4,0.4))*(1-t/d)**2.4, 0.04, 0.36)
    snd_sp_hiss    = make_snd(lambda t, d: (random.uniform(-0.7,0.7)*(0.5+0.5*math.sin(pi2*32*t))+math.sin(pi2*(620-t*400)*t)*0.3)*math.sin(math.pi*t/d), 0.38, 0.72)
    snd_sp_web     = make_snd(lambda t, d: (math.sin(pi2*(680-t*1900)*t)*0.65+random.uniform(-0.35,0.35))*(1-t/d)**1.4, 0.14, 0.66)
    snd_webbed     = make_snd(lambda t, d: (math.sin(pi2*(340+t*480)*t)*0.55+random.uniform(-0.4,0.4)*math.sin(pi2*18*t))*(1-t/d), 0.24, 0.72)
    snd_sp_pounce  = make_snd(lambda t, d: (math.sin(pi2*(110+t*620)*t)*0.65+random.uniform(-0.45,0.45))*(1-t/d)**0.85, 0.24, 0.80)
    snd_sp_bite    = make_snd(lambda t, d: (random.uniform(-0.95,0.95) if t<0.02 else math.sin(pi2*(220-t*600)*t)*0.75)*(1-t/d)**1.1, 0.18, 0.86)
    snd_sp_death   = make_snd(lambda t, d: (math.sin(pi2*(130-t*180)*t)*0.6+random.uniform(-0.6,0.6)*math.sin(pi2*16*t))*(1-t/d)**0.8, 0.62, 0.88)
    # Nova prirodna atmosfera (bez digitalnog pištanja kiše!)
    snd_amb_rain      = make_lp_noise(1.10, alpha=0.19, mod_fn=lambda t, d: 0.78 + 0.22*math.sin(pi2*1.4*t), vol=0.22)
    snd_amb_rain_drop = make_snd(lambda t, d: math.sin(pi2*(520 + (1.0-t/d)*420)*t) * ((1.0-t/d)**2.8), 0.055, 0.16)
    snd_amb_thunder   = make_lp_noise(1.80, alpha=0.045, mod_fn=lambda t, d: (1.0-t/d)**0.85 * (0.65+0.35*math.sin(pi2*5.5*t)), vol=0.50)
    snd_amb_wind      = make_lp_noise(0.95, alpha=0.085, mod_fn=lambda t, d: 0.55 + 0.45*math.sin(pi2*2.2*t), vol=0.26)
    snd_amb_sand      = make_lp_noise(0.75, alpha=0.13, mod_fn=lambda t, d: 0.65 + 0.35*math.sin(pi2*3.0*t), vol=0.11)
    snd_amb_cricket   = make_snd(lambda t, d: (math.sin(pi2*2850*t)*0.55+math.sin(pi2*5700*t)*0.15)*(1.0 if (int(t*18)%2==0) else 0.15)*math.sin(math.pi*t/d), 0.26, 0.10)
    # Novi snažniji zvukovi za Vespu i Mantisa!
    snd_vespa_buzz    = make_snd(lambda t, d: (math.sin(pi2*142*t)*0.58+math.sin(pi2*284*t)*0.30+math.sin(pi2*426*t)*0.12)*math.sin(math.pi*t/d), 0.34, 0.52)
    snd_vespa_dive    = make_snd(lambda t, d: (math.sin(pi2*(540-t*960)*t)*0.65+random.uniform(-0.3,0.3))*(1-t/d)**0.8, 0.28, 0.80)
    snd_vespa_strafe  = make_snd(lambda t, d: (math.sin(pi2*(260 - 110*abs(t/d - 0.5)*2.0)*t)*0.62+random.uniform(-0.2,0.2))*math.sin(math.pi*t/d), 0.62, 0.62)
    snd_vespa_barrage = make_snd(lambda t, d: (math.sin(pi2*(180+t*820)*t)*0.55+math.sin(pi2*360*t)*0.25)*(1-t/d)**0.7, 0.38, 0.78)
    snd_vespa_gale    = make_lp_noise(0.48, alpha=0.12, mod_fn=lambda t, d: (1.0-t/d)**0.7, vol=0.72)
    snd_vespa_swarm   = make_snd(lambda t, d: (math.sin(pi2*(215+math.sin(pi2*24*t)*48)*t)*0.55+random.uniform(-0.28,0.28))*math.sin(math.pi*t/d), 0.44, 0.64)
    snd_roar          = make_snd(lambda t, d: (math.sin(pi2*(118-t*132)*t)*0.65+random.uniform(-0.5,0.5)*(0.6+0.4*math.sin(pi2*28*t)))*(1-t/d)**0.65, 0.50, 0.86)
    snd_mantis_flutter= make_lp_noise(0.28, alpha=0.26, mod_fn=lambda t, d: 0.5+0.5*math.sin(pi2*36*t), vol=0.58)
    snd_mantis_snik   = make_snd(lambda t, d: (math.sin(pi2*(1380-t*3800)*t)*0.62+random.uniform(-0.55,0.55)*(1-t/d))*(1-t/d)**1.3, 0.16, 0.86)
    snd_mantis_cross  = make_snd(lambda t, d: (math.sin(pi2*960*t)*0.55+math.sin(pi2*1520*t)*0.40)*(1-t/d)**1.9, 0.16, 0.74)
    snd_ricochet      = make_snd(lambda t, d: (math.sin(pi2*(1850-t*2600)*t)*0.60+math.sin(pi2*2620*t)*0.32)*(1-t/d)**1.6, 0.24, 0.90)
    snd_scissors      = make_snd(lambda t, d: (math.sin(pi2*(1120-t*4200)*t)*0.65 if t<0.10 else (math.sin(pi2*(95-t*280)*t)*0.8+random.uniform(-0.6,0.6)))*(1-t/d)**1.2, 0.28, 0.92)
    snd_parry         = make_snd(lambda t, d: (math.sin(pi2*1420*t)*0.55+math.sin(pi2*2180*t)*0.40)*(1-t/d)**1.7, 0.20, 0.82)
    snd_leaf          = make_lp_noise(0.36, alpha=0.24, mod_fn=lambda t, d: 0.5+0.5*math.sin(pi2*9*t), vol=0.20)
    audio_enabled = True
except Exception:
    pygame.init()

ctrl_mgr.init_devices()
_snd_last_ms = {}
def play_snd(snd, cd_ms=80):
    if game_settings["sound"] and audio_enabled and snd:
        try:
            now = pygame.time.get_ticks(); sid = id(snd)
            if now - _snd_last_ms.get(sid, -999) >= cd_ms:
                _snd_last_ms[sid] = now; snd.play()
        except Exception: pass

# ==================== SCREEN, LOW-RES RENDERING & PALETTE ====================
info = pygame.display.Info()
WIDTH = info.current_w if info.current_w > 0 else 1080
HEIGHT = info.current_h if info.current_h > 0 else 1920
screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.FULLSCREEN if hasattr(pygame, 'FULLSCREEN') else 0)
WIDTH, HEIGHT = screen.get_size()
pygame.display.set_caption("Apex Titan · 16-Bit Pixel Edition")
for _ic_p in (_data_path("icon.png"), os.path.join(os.getcwd(), "icon.png")):
    if os.path.exists(_ic_p):
        try: pygame.display.set_icon(pygame.image.load(_ic_p))
        except Exception: pass
        break
clock = pygame.time.Clock()

PX = max(2, min(3, int(round(min(WIDTH, HEIGHT) / 360.0))))
PW = max(220, WIDTH // PX)
PH = max(220, HEIGHT // PX)
_SI = 1.0 / float(PX)
UI_P = max(2, min(4, int(round(min(WIDTH, HEIGHT) / 300.0))))
LIGHT_X, LIGHT_Y = -0.60, -0.80

def _pt(x, y): return (int(x * _SI), int(y * _SI))
def _pts(seq): return [(int(p[0] * _SI), int(p[1] * _SI)) for p in seq]
def _lw(w): return max(1, int(round(w * _SI)))
def _lr(r): return max(1, int(round(r * _SI)))
def _lrc(x, y, w, h): return (int(x * _SI), int(y * _SI), max(1, int(round(w * _SI))), max(1, int(round(h * _SI))))

UI_BG, UI_PANEL, UI_RIBBON = (26, 23, 32), (38, 34, 46), (52, 46, 66)
UI_BORDER, UI_HI, UI_SH = (116, 106, 128), (78, 70, 94), (14, 12, 20)
UI_TEXT, UI_TEXT_SOFT = (224, 218, 204), (156, 148, 168)
UI_ACCENT, UI_GOLD = (210, 120, 62), (236, 196, 72)
UI_SAGE, UI_CRIMSON, UI_SLATE, UI_PLUM = (62, 128, 78), (158, 56, 66), (64, 98, 138), (108, 66, 124)
UI_VENOM = (88, 218, 96)
GOLD_DARK, GOLD_MAIN, GOLD_HI = (176, 126, 28), (242, 200, 68), (254, 240, 156)
SLAM_COST = 20

DAY_TINT, DUSK_TINT, NIGHT_TINT = (1.00, 1.00, 1.00), (0.74, 0.59, 0.65), (0.37, 0.39, 0.58)
TERR_ABYSS, TERR_PIT, TERR_DEEP, TERR_BASE = (18,13,18), (28,21,24), (38,30,32), (52,42,38)
TERR_MID, TERR_WARM, TERR_SAND, TERR_HI, TERR_CREST = (66,54,46), (82,68,54), (98,82,66), (124,106,84), (148,128,98)
def tint_rgb(c, t): return (max(0, min(255, int(c[0]*t[0]))), max(0, min(255, int(c[1]*t[1]))), max(0, min(255, int(c[2]*t[2]))))
def mix_rgb(c1, c2, t): return (int(c1[0]+(c2[0]-c1[0])*t), int(c1[1]+(c2[1]-c1[1])*t), int(c1[2]+(c2[2]-c1[2])*t))

# ==================== EMBEDDED 5x7 PIXEL BITMAP FONT (COMPLETE SYMBOLS!) ====================
_PIXEL_GLYPHS = {
    ' ':("   ",)*9,'A':("     ","     "," ### ","#   #","#####","#   #","#   #","#   #","     "),'B':("     ","     ","#### ","#   #","#### ","#   #","#   #","#### ","     "),
    'C':("     ","     "," ####","#    ","#    ","#    ","#    "," ####","     "),'D':("     ","     ","#### ","#   #","#   #","#   #","#   #","#### ","     "),
    'E':("     ","     ","#####","#    ","#### ","#    ","#    ","#####","     "),'F':("     ","     ","#####","#    ","#### ","#    ","#    ","#    ","     "),
    'G':("     ","     "," ####","#    ","# ###","#   #","#   #"," ####","     "),'H':("     ","     ","#   #","#   #","#####","#   #","#   #","#   #","     "),
    'I':("   ","   ","###"," # "," # "," # "," # ","###","   "),'J':("     ","     ","  ###","   # ","   # ","   # ","#  # "," ##  ","     "),
    'K':("     ","     ","#   #","#  # ","###  ","#  # ","#   #","#   #","     "),'L':("     ","     ","#    ","#    ","#    ","#    ","#    ","#####","     "),
    'M':("     ","     ","#   #","## ##","# # #","#   #","#   #","#   #","     "),'N':("     ","     ","#   #","##  #","# # #","#  ##","#   #","#   #","     "),
    'O':("     ","     "," ### ","#   #","#   #","#   #","#   #"," ### ","     "),'P':("     ","     ","#### ","#   #","#### ","#    ","#    ","#    ","     "),
    'Q':("     ","     "," ### ","#   #","#   #","# # #","#  # "," ## #","     "),'R':("     ","     ","#### ","#   #","#### ","#  # ","#   #","#   #","     "),
    'S':("     ","     "," ####","#    "," ### ","    #","    #","#### ","     "),'T':("     ","     ","#####","  #  ","  #  ","  #  ","  #  ","  #  ","     "),
    'U':("     ","     ","#   #","#   #","#   #","#   #","#   #"," ### ","     "),'V':("     ","     ","#   #","#   #","#   #","#   #"," # # ","  #  ","     "),
    'W':("     ","     ","#   #","#   #","#   #","# # #","## ##","#   #","     "),'X':("     ","     ","#   #"," # # ","  #  "," # # ","#   #","#   #","     "),
    'Y':("     ","     ","#   #"," # # ","  #  ","  #  ","  #  ","  #  ","     "),'Z':("     ","     ","#####","   # ","  #  "," #   ","#    ","#####","     "),
    'a':("    ","    ","    "," ## ","   #"," ###","#  #"," ###","    "),'b':("    ","    ","#   ","#   ","### ","#  #","#  #","### ","    "),
    'c':("    ","    ","    "," ###","#   ","#   ","#   "," ###","    "),'d':("    ","    ","   #","   #"," ###","#  #","#  #"," ###","    "),
    'e':("    ","    ","    "," ## ","#  #","####","#   "," ###","    "),'f':("   ","   "," ##","#  ","###","#  ","#  ","#  ","   "),
    'g':("    ","    ","    "," ###","#  #","#  #"," ###","   #"," ## "),'h':("    ","    ","#   ","#   ","### ","#  #","#  #","#  #","    "),
    'i':("  ","  ","# ","  ","# ","# ","# ","# ","  "),'j':("   ","   ","  #","   ","  #","  #","  #","# #"," # "),
    'k':("    ","    ","#   ","#  #","### ","#  #","#  #","#  #","    "),'l':("  ","  ","# ","# ","# ","# ","# "," #","  "),
    'm':("     ","     ","     ","## # ","# # #","# # #","# # #","#   #","     "),'n':("    ","    ","    ","### ","#  #","#  #","#  #","#  #","    "),
    'o':("    ","    ","    "," ## ","#  #","#  #","#  #"," ## ","    "),'p':("    ","    ","    ","### ","#  #","#  #","### ","#   ","#   "),
    'q':("    ","    ","    "," ###","#  #","#  #"," ###","   #","   #"),'r':("    ","    ","    ","# ##","##  ","#   ","#   ","#   ","    "),
    's':("    ","    ","    "," ###","#   "," ## ","   #","### ","    "),'t':("   ","   "," # ","###"," # "," # "," # ","  #","   "),
    'u':("    ","    ","    ","#  #","#  #","#  #","#  #"," ###","    "),'v':("    ","    ","    ","#  #","#  #","#  #"," ## "," ## ","    "),
    'w':("     ","     ","     ","#   #","#   #","# # #","# # #"," # # ","     "),'x':("    ","    ","    ","#  #"," ## "," ## ","#  #","#  #","    "),
    'y':("    ","    ","    ","#  #","#  #","#  #"," ###","   #"," ## "),'z':("    ","    ","    ","####","  # "," #  ","#   ","####","    "),
    '0':("    ","    "," ## ","#  #","# ##","## #","#  #"," ## ","    "),'1':("   ","   "," # ","## "," # "," # "," # ","###","   "),
    '2':("    ","    "," ## ","#  #","  # "," #  ","#   ","####","    "),'3':("    ","    ","### ","   #"," ## ","   #","   #","### ","    "),
    '4':("    ","    ","#  #","#  #","####","   #","   #","   #","    "),'5':("    ","    ","####","#   ","### ","   #","   #","### ","    "),
    '6':("    ","    "," ## ","#   ","### ","#  #","#  #"," ## ","    "),'7':("    ","    ","####","   #","  # "," #  "," #  "," #  ","    "),
    '8':("    ","    "," ## ","#  #"," ## ","#  #","#  #"," ## ","    "),'9':("    ","    "," ## ","#  #"," ###","   #","   #"," ## ","    "),
    '.':("  ","  ","  ","  ","  ","  ","  ","# ","  "),',':("  ","  ","  ","  ","  ","  ","  "," #","# "),':':("  ","  ","  ","  ","# ","  ","  ","# ","  "),
    '!':("  ","  ","# ","# ","# ","# ","  ","# ","  "),'?':("    ","    "," ## ","#  #","  # "," #  ","    "," #  ","    "),'+':("    ","    ","    "," #  ","### "," #  ","    ","    ","    "),
    '-':("    ","    ","    ","    ","### ","    ","    ","    ","    "),'=':("    ","    ","    ","####","    ","####","    ","    ","    "),'*':("   ","   ","   ","# #"," # ","# #","   ","   ","   "),
    '~':("     ","     ","     "," ## #","#  # ","     ","     ","     ","     "),'/':("    ","    ","   #","  # ","  # "," #  ","#   ","#   ","    "),
    '%':("     ","     ","#   #","   # ","  #  "," #   ","#   #","     ","     "),'|':("  ","  ","# ","# ","# ","# ","# ","# ","  "),'(':("  ","  "," #","# ","# ","# ","# "," #","  "),
    ')':("  ","  ","# "," #"," #"," #"," #","# ","  "),'·':("  ","  ","  ","  ","  ","# ","  ","  ","  "),'★':("     ","     ","  #  "," ### ","#####"," ### "," # # ","     ","     "),
    '\'':("  ","  ","# ","# ","  ","  ","  ","  ","  "),'&':("     ","     "," ##  ","#  # "," ## #","#  # ","#  # "," ## #","     "),
    '<':("   ","   ","  #"," # ","#  "," # ","  #","   ","   "),'>':("   ","   ","#  "," # ","  #"," # ","#  ","   ","   "),
}
_px_text_cache = {}
class PixelFont:
    def __init__(self, scale=2): self.scale = max(1, int(scale)); self._h = 9 * self.scale
    def get_height(self): return self._h
    def size(self, text):
        if not text: return (0, self._h)
        w = sum(len((_PIXEL_GLYPHS.get(c) or _PIXEL_GLYPHS.get(c.upper(), _PIXEL_GLYPHS[' ']))[0]) + 1 for c in str(text))
        return (max(0, w - 1) * self.scale, self._h)
    def render(self, text, aa, color):
        s_txt, col = str(text), (int(color[0]), int(color[1]), int(color[2])); key = (s_txt, self.scale, col)
        cached = _px_text_cache.get(key)
        if cached is not None: return cached
        glyphs = [_PIXEL_GLYPHS.get(c) or _PIXEL_GLYPHS.get(c.upper(), _PIXEL_GLYPHS[' ']) for c in s_txt]
        lw = max(1, sum(len(g[0])+1 for g in glyphs)-1); CK = (1,0,1)
        if col == CK: col = (2,0,2)
        base = pygame.Surface((lw, 9)); base.fill(CK); cx = 0
        for g in glyphs:
            for ry, row in enumerate(g):
                for rx, ch in enumerate(row):
                    if ch == '#': base.set_at((cx+rx, ry), col)
            cx += len(g[0]) + 1
        surf = pygame.transform.scale(base, (lw*self.scale, 9*self.scale)) if self.scale > 1 else base
        surf.set_colorkey(CK)
        if len(_px_text_cache) > 450: _px_text_cache.clear()
        _px_text_cache[key] = surf; return surf

_font_cache, _fit_cache = {}, {}
def load_ui_font(size, bold=False):
    sc = max(1, int(round(size / 8.5)))
    if sc not in _font_cache: _font_cache[sc] = PixelFont(sc)
    return _font_cache[sc]
def fit_font(text, max_w, start_size, min_size=9, bold=True):
    key = (text, int(max_w), int(start_size), int(min_size))
    if key in _fit_cache: return _fit_cache[key]
    sc, min_sc = max(1, int(round(start_size/8.5))), max(1, int(round(min_size/8.5)))
    while sc > min_sc:
        f = PixelFont(sc)
        if f.size(text)[0] <= max_w: res = f; break
        sc -= 1
    else: res = PixelFont(min_sc)
    if len(_fit_cache) > 180: _fit_cache.clear()
    _fit_cache[key] = res; return res
def wrap_text(text, font, max_w):
    lines, cur = [], ""
    for w in text.split():
        cand = w if not cur else f"{cur} {w}"
        if font.size(cand)[0] <= max_w: cur = cand
        else:
            if cur: lines.append(cur)
            cur = w
    if cur: lines.append(cur)
    return lines
def draw_text_shadow(surf, font, text, pos, color, shadow=UI_SH, align_right=False, align_center=False, off=None):
    if off is None: off = max(1, font.scale)
    s_txt, f_txt = font.render(text, False, shadow), font.render(text, False, color); x, y = int(pos[0]), int(pos[1])
    if align_right: x -= f_txt.get_width()
    elif align_center: x -= f_txt.get_width()//2
    surf.blit(s_txt, (x+off, y+off)); surf.blit(f_txt, (x, y)); return f_txt.get_width()

# ==================== MEANINGFUL PIXEL ICONS, REWARDS & TROPHIES ====================
PIXEL_ICONS = {
    "play":     ["........",".DW.....",".DWW....",".DWWW...",".DWWWW..",".DWWW...",".DWW....",".DW....."],
    "book":     [".DDDDDD.",".DWWWWWD",".DWDDWWD",".DWWWWWD",".DWDDWWD",".DWWWWWD",".DDDDDDD","........"],
    "gear":     ["..D..D..",".DWWWW..","DWWDDWWD",".WWDDWW.","DWWDDWWD",".DWWWW..","..D..D..","........"],
    "door":     [".DDDDDD.",".DBBBBD.",".DBR.BD.",".DBRRBD.",".DBR.BD.",".DBBBBD.",".DBBBBD.",".DDDDDD."],
    "disk":     [".DDDDDD.",".DCCCCD.",".DCWWCD.",".DCCCCD.",".DDDDDD.",".DWWWWWD",".DWDDWWD",".DDDDDDD"],
    "home":     ["...RR...","..RRRR..",".RRRRRR.","RRRRRRRR",".DWWWWWD",".DWDDWWD",".DWDWDWD",".DDDDDDD"],
    "gamepad":  ["........",".DDDDDD.","DWDWWGRD","DWWWWWWD","DWWWWWW.",".DD..DD.","........","........"],
    "lock":     ["..DDDD..",".D....D.",".D.DD.D.","DDDDDDDD","DWWYYWWD","DWWYYWWD","DDDDDDDD","........"],
    "crown":    ["........",".Y....Y.",".YY..YY.",".YYYYYY.",".YRYRYR.",".YYYYYY.",".DDDDDD.","........"],
    "heart":    ["........",".RR..RR.","RWRRRR.R","RRRRRRRR",".RRRRRR.","..RRRR..","...RR...","........"],
    "flame":    ["....O...","...OO...","..OYOO..",".OOYYOO.",".OYYYYO.",".OYYWYO.","..OOOO..","........"],
    "bolt":     ["....YY..","...YY...","..YYYY..",".YYYY...","...YY...","..YY....",".Y......","........"],
    "hill":     ["........","...DD...","..DBBD..",".DBKKBD.",".DBBBBD.","DBBBBBBD","DDDDDDDD","........"],
    "scorpion": ["....OO..O.","...O..OO..",".R..OO....","R.ROOOR.R.",".ROOOOOR..","..OOOOO...",".O.OOO.O..","O..OOO..O.","...O.O...."],
    "boss":     [".R......R.","RR.DDDD.RR",".RDDDDRRD.","..DRWWDD..","..DDDDDD..",".D.DRRD.D.","D...DD...D"],
    "sun":      ["...Y....",".Y.Y.Y..","..YYY...","YYYYYYY.","..YYY...",".Y.Y.Y..","...Y...."],
    "sunset":   ["...O....",".O.Y.O..","..YYY...",".OYWYO..","DDDDDDDD","..O..O..","........"],
    "moon":     ["...CCC..","..CC....",".CC.....",".CC.....",".CC.....","..CC....","...CCC.."],
    "w_clear":  ["........","..WWW...",".WWWWW..","........","...CC...","..CCCC..","........"],
    "w_rain":   ["..WWWW..",".WWWWWW.",".CCCCCC.","..C..C..",".C..C...","..C..C..","........"],
    "w_sand":   ["........",".OOOOO..","....OO..","..YYYYY.",".OO.....",".YYYYO..","........"],
    "dna_0":    ["..D..D..",".DGDDCD.",".DGGGGD.","..DGGD..",".DCCGGD.",".DCWWCD.","..D..D.."],
    "dna_1":    ["..D..D..",".DCDDGD.",".DCCCCD.","..DCCD..",".DGGCCD.",".DGWWGD.","..D..D.."],
    "nugget":   ["...DDDD...","..DYYYYD..",".DYWYYYYD.","DYYOOYYYYD","DYOYYYYOOD",".DOOYYOOD.","..DDDDDD.."],
    "trophy_0": [".C......C.","CC.DDDD.CC",".CDDCCDDC.",".CDWDDWDC.","..DDDDDD..",".D.DCCD.D.","..D....D..",".........."],
    "trophy_1": ["..CCCCCC..",".CDDDDDDC.","CDWWCCWWDC","CDDDDDDDDC",".CDCCCCDC.","..DDDDDD..",".CC....CC.",".........."],
    "trophy_2": ["...CCCC...",".CCDDDDCC.","CDWCDWCDWC",".CDDDDDDC.","..CDCCDC..",".C.DDDD.C.","C..C..C..C",".........."],
    "trophy_3": ["....CC....",".C.CDDC.C.","CCDDDDDDCC",".CDWDDWDC.","..CDCCDC..",".C.DDDD.C.","..C....C..",".........."],
    "trophy_4": ["..C.CC.C..",".CCWWWWCC.","CCDDDDDDCC",".CDWCCWDC.","..CDDDDC..",".CC.CC.CC.","...C..C...",".........."],
    "trophy_q": [".Y..YY..Y.",".YY.YY.YY.",".YYYYYYYY.",".YRYWWRYY.",".YYYYYYYY.","..YDDDDY..",".YYDDDDYY.","..DDDDDD.."],
    "trophy_m": ["R........R",".RW....WR.","..GGDDGG..",".GGRDDRGG.","..DDDDDD..",".G.DGGD.G.","G...DD...G",".........."],
    "trophy_v": ["W..OOOO..W",".WWYYYYWW.","..DYYYYD..",".DDYDDYDD.","..DYYYYD..","...DDDD...","....YY....",".........."],
    "trophy_t": ["B........B",".B.BBBB.B.","B.BBOOBB.B",".BBRBBRBB.","B.BBBBBB.B",".B.B..B.B.","B..B..B..B",".........."],
}
_ICON_PAL = {'Y':(242,202,74),'O':(204,132,52),'R':(224,52,64),'W':(244,244,240),'D':(34,26,42),'B':(142,88,54),'K':(22,18,26),'G':(82,216,118),'C':(104,204,244)}
_icon_cache = {}
def blit_pixel_icon(surf, name, x, y, scale=2, tint=None, center=False, silhouette=False):
    key = (name, int(scale), tint, bool(silhouette)); spr = _icon_cache.get(key)
    if spr is None:
        grid = PIXEL_ICONS[name]; CK = (1,0,1); base = pygame.Surface((len(grid[0]), len(grid))); base.fill(CK)
        for ry, row in enumerate(grid):
            for rx, ch in enumerate(row):
                if ch != '.': base.set_at((rx,ry), (14,12,20) if silhouette else (tint if (tint and ch not in ('D','K','W')) else _ICON_PAL.get(ch,(230,230,230))))
        spr = pygame.transform.scale(base, (len(grid[0])*scale, len(grid)*scale)); spr.set_colorkey(CK); _icon_cache[key] = spr
    px, py = int(x), int(y)
    if center: px -= spr.get_width()//2; py -= spr.get_height()//2
    surf.blit(spr, (px, py)); return spr.get_width(), spr.get_height()

CYBER_BOSS_REWARDS = (
    {"hp":5.0,"hung":0.06,"xp":0.03,"evo":3,"boss_hp":65,"contact":18.0,"special":22.0},
    {"hp":10.0,"hung":0.08,"xp":0.04,"evo":4,"boss_hp":105,"contact":23.0,"special":26.0},
    {"hp":15.0,"hung":0.10,"xp":0.05,"evo":5,"boss_hp":150,"contact":28.0,"special":28.0},
    {"hp":20.0,"hung":0.12,"xp":0.06,"evo":6,"boss_hp":205,"contact":33.0,"special":30.0},
    {"hp":25.0,"hung":0.14,"xp":0.07,"evo":7,"boss_hp":275,"contact":39.0,"special":38.0},
)
TROPHY_INFO = {
    0:{"title":"CRIMSON · MANTIS STRIKER","lore":"High-speed cyber assassin armed with razor mantis blades and sudden dash lunges.","buffs":"+5 MAX HP · -6% HUNGER · +3% XP · +3 EVO","color":(218,58,76)},
    1:{"title":"TITAN · SIEGE BREAKER","lore":"Heavily armored juggernaut that slams the dunes and crushes active anthills.","buffs":"+10 MAX HP · -8% HUNGER · +4% XP · +4 EVO","color":(228,166,46)},
    2:{"title":"PHANTOM · EMP STRIDER","lore":"Flickering stealth hunter that scans the arena and detonates electric EMP rings.","buffs":"+15 MAX HP · -10% HUNGER · +5% XP · +5 EVO","color":(74,198,226)},
    3:{"title":"CORRUPTOR · ACID PROWLER","lore":"Perimeter stalker firing triple corrosive bursts and hunting stray colony ants.","buffs":"+20 MAX HP · -12% HUNGER · +6% XP · +6 EVO","color":(96,214,108)},
    4:{"title":"SOLARIS · APEX GUARDIAN","lore":"Radiant solar-glaive sovereign dominating the inner dunes with blazing shockwaves.","buffs":"+25 MAX HP · -14% HUNGER · +7% XP · +7 EVO","color":(242,204,68)},
    "q":{"title":"GOLDEN QUEEN · MATRIARCH","lore":"Ancient gilded sovereign slumbering beneath the sands, awakened by colony tribute.","buffs":"CROWN · +50 HP · +5% SPD · -25% HUNG · +10% DNA · +15% SLAM/LEAP","color":(244,204,68)},
    "m":{"title":"EMPEROR MANTIS · CANOPY DUELIST","lore":"Apex ambush duelist hidden beneath falling canopy leaves, wielding serrated bone scythes that punish reckless strikes.","buffs":"+35 MAX HP · +15% BASE DMG · +15% FRENZY GAIN","color":(102,224,118)},
    "v":{"title":"VESPA SOVEREIGN · DUSK EMPRESS","lore":"Colossal dusk hornet matriarch ruling the upper air, descending in lethal dives to defend her swarm.","buffs":"+40 MAX HP · +8% MOVE SPD · +20% LEAP RANGE/SPD · +10% HEAT","color":(248,176,56)},
    "t":{"title":"TARAGOLIATH · BROOD LORD","lore":"Night-rain colossus with immortal broodlings, silk traps and hanging cocoons.","buffs":"OVERLORD · +75 HP · 0.55s LEAP · +25% LEAP · 1.0s SLAM · -50% PSN/WEB · -30% FRZ DECAY","color":(224,112,62)},
}

_BAYER2 = ((0, 2), (3, 1))
BAYER_4X4 = ((0,8,2,10),(12,4,14,6),(3,11,1,9),(15,7,13,5))
_band_add_cache, _hud_glow_cache, _gate_bloom_cache = {}, {}, {}

def _get_banded_circle(cache, rb, col, bands):
    key = (rb, col, bands); spr = cache.get(key)
    if spr is None:
        sz = rb*2+1; spr = pygame.Surface((sz,sz)).convert(); spr.fill((0,0,0))
        for frac, mult in bands:
            pygame.draw.circle(spr, (min(255,int(col[0]*mult)),min(255,int(col[1]*mult)),min(255,int(col[2]*mult))), (rb,rb), max(1,int(round(rb*frac))))
        if len(cache) > 100: cache.clear()
        cache[key] = spr
    return spr

def stamp_glow(low_surf, wx, wy, rad_px, color, add_strength=0.30):
    rb = max(4, (int(round(rad_px*_SI))//4)*4); ast = 0.42 if add_strength>=0.36 else (0.28 if add_strength>=0.24 else 0.18)
    spr = _get_banded_circle(_band_add_cache, rb, (int(color[0]),int(color[1]),int(color[2])), ((1.0,0.22*ast),(0.70,0.44*ast),(0.40,0.74*ast)))
    low_surf.blit(spr, (int(wx*_SI)-rb, int(wy*_SI)-rb), special_flags=pygame.BLEND_RGB_ADD)

def stamp_glow_low(low_surf, lx, ly, rad_low, color, add_strength=0.30):
    rb = max(4, (int(round(rad_low))//3)*3); ast = 0.42 if add_strength>=0.36 else (0.28 if add_strength>=0.24 else 0.18)
    spr = _get_banded_circle(_band_add_cache, rb, (int(color[0]),int(color[1]),int(color[2])), ((1.0,0.22*ast),(0.68,0.44*ast),(0.38,0.76*ast)))
    low_surf.blit(spr, (int(lx)-rb, int(ly)-rb), special_flags=pygame.BLEND_RGB_ADD)

def stamp_gate_golden_light(low_surf, gx, gy, rad_px, intensity=1.0):
    rw = max(14, int(round(rad_px*_SI))); rh = max(10, int(round(rw*0.78))); tier = 2 if intensity>=1.25 else (1 if intensity>=0.9 else 0)
    key = (rw, rh, tier); spr = _gate_bloom_cache.get(key)
    if spr is None:
        spr = pygame.Surface((rw*2+2, rh+4)).convert(); spr.fill((0,0,0)); mul = (0.72,0.92,1.15)[tier]
        for f, a in ((1.00,0.08),(0.86,0.15),(0.72,0.24),(0.58,0.36),(0.44,0.50),(0.30,0.68),(0.16,0.88)):
            ew, eh = max(2,int(rw*f*2)), max(2,int(rh*f*2)); v = min(1.0, a*mul)
            pygame.draw.ellipse(spr, (int(252*v), int((168+(238-168)*v)*v), int((48+(138-48)*v)*v)), (rw+1-ew//2, -eh//2, ew, eh))
        if len(_gate_bloom_cache) > 12: _gate_bloom_cache.clear()
        _gate_bloom_cache[key] = spr
    low_surf.blit(spr, (int(gx*_SI)-rw-1, int(gy*_SI)), special_flags=pygame.BLEND_RGB_ADD)

def blit_hud_banded_glow(surf, x, y, radius, color, strength=0.36):
    rb = max(4, (int(round(radius*_SI))//2)*2); st = 0.40 if strength>=0.32 else 0.24; col = (int(color[0]),int(color[1]),int(color[2]))
    key = (rb, col, st); spr = _hud_glow_cache.get(key)
    if spr is None:
        low = _get_banded_circle(_band_add_cache, rb, col, ((1.0,0.22*st),(0.65,0.48*st),(0.34,0.80*st)))
        spr = pygame.transform.scale(low, (low.get_width()*PX, low.get_height()*PX)).convert()
        if len(_hud_glow_cache) > 36: _hud_glow_cache.clear()
        _hud_glow_cache[key] = spr
    surf.blit(spr, (int(x)-spr.get_width()//2, int(y)-spr.get_height()//2), special_flags=pygame.BLEND_RGB_ADD)

def draw_pixel_box(surf, rect, p, bg, border=UI_BORDER, hi=None, sh=None, notch=1):
    x, y, w, h = rect.x, rect.y, rect.width, rect.height; n = notch*p
    if w <= n*2 or h <= n*2:
        pygame.draw.rect(surf, bg, rect)
        if border: pygame.draw.rect(surf, border, rect, p)
        return
    pygame.draw.rect(surf, bg, (x+n,y,w-2*n,h)); pygame.draw.rect(surf, bg, (x,y+n,w,h-2*n))
    if hi: pygame.draw.rect(surf, hi, (x+n,y+p,w-2*n,p)); pygame.draw.rect(surf, hi, (x+p,y+n,p,h-2*n))
    if sh: pygame.draw.rect(surf, sh, (x+n,y+h-2*p,w-2*n,p)); pygame.draw.rect(surf, sh, (x+w-2*p,y+n,p,h-2*n))
    if border:
        pygame.draw.rect(surf, border, (x+n,y,w-2*n,p)); pygame.draw.rect(surf, border, (x+n,y+h-p,w-2*n,p))
        pygame.draw.rect(surf, border, (x,y+n,p,h-2*n)); pygame.draw.rect(surf, border, (x+w-p,y+n,p,h-2*n))
        for i in range(notch):
            off = (i+1)*p
            for cx, cy in ((x+n-off,y+off),(x+w-n+off-p,y+off),(x+n-off,y+h-off-p),(x+w-n+off-p,y+h-off-p)):
                pygame.draw.rect(surf, border, (cx, cy, p, p))

def draw_controller_focus_glow(surf, rect, t_sec):
    p = max(2, UI_P); pulse = 0.5 + 0.5*math.sin(t_sec*8.0)
    gr = rect.inflate(p*6, p*6); gs = pygame.Surface((gr.width, gr.height)).convert(); gs.fill((0,0,0))
    pygame.draw.rect(gs, (int(80+65*pulse),int(62+56*pulse),int(20+22*pulse)), (0,0,gr.width,gr.height), p*2)
    pygame.draw.rect(gs, (int(130+80*pulse),int(105+70*pulse),int(35+33*pulse)), (p,p,gr.width-p*2,gr.height-p*2), p)
    surf.blit(gs, gr.topleft, special_flags=pygame.BLEND_RGB_ADD)
    pygame.draw.rect(surf, (255,244,172) if pulse>0.45 else UI_GOLD, rect.inflate(p*2, p*2), p)
    cl = max(10, p*4)
    for cx, cy, sx, sy in ((rect.left-p*2,rect.top-p*2,1,1),(rect.right+p*2-p,rect.top-p*2,-1,1),(rect.left-p*2,rect.bottom+p*2-p,1,-1),(rect.right+p*2-p,rect.bottom+p*2-p,-1,-1)):
        pygame.draw.rect(surf, (255,255,245), (cx if sx>0 else cx-cl+p, cy, cl, p)); pygame.draw.rect(surf, (255,255,245), (cx, cy if sy>0 else cy-cl+p, p, cl))

def draw_pixel_ribbon(surf, rect, p, bg=UI_RIBBON):
    x, y, w, h = rect.x, rect.y, rect.width, rect.height; st = p*2
    pygame.draw.rect(surf, bg, (x+st*2,y,w-st*4,h)); pygame.draw.rect(surf, bg, (x+st,y+p*2,w-st*2,h-p*4))
    pygame.draw.rect(surf, bg, (x,y+p*4,w,max(p*2,h-p*8))); pygame.draw.rect(surf, UI_HI, (x+st*2,y,w-st*4,p)); pygame.draw.rect(surf, UI_SH, (x+st*2,y+h-p,w-st*4,p))

def draw_pixel_wave(surf, x, y, count, p, color=UI_ACCENT):
    for i in range(count): wx = x+i*p*4; pygame.draw.rect(surf, color, (wx,y+p,p*2,p)); pygame.draw.rect(surf, color, (wx+p*2,y,p*2,p))

def draw_pixel_badge(surf, x, y, text, p, bg, fg=UI_TEXT, border=None, fixed_h=None):
    tw, th = font_badge.size(text); bw = tw + p*5; bh = fixed_h if fixed_h is not None else max(th+p*3, int(20*UI_S))
    r = pygame.Rect(int(x), int(y), bw, bh); draw_pixel_box(surf, r, p, bg, border=border or UI_BORDER, notch=1)
    draw_text_shadow(surf, font_badge, text, (r.centerx, r.y+(bh-th)//2), fg, UI_SH, align_center=True, off=max(1,p//2))
    return bw, bh

def draw_dark_card(surf, rect, bg=UI_BG, border=UI_BORDER):
    p = UI_P; draw_pixel_box(surf, rect.move(p*2,p*2), p, (10,8,14), border=None, notch=2)
    draw_pixel_box(surf, rect, p, bg, border=border, hi=UI_HI, sh=UI_SH, notch=2)
    inner = rect.inflate(-p*4, -p*4)
    if inner.width > p*8 and inner.height > p*8: pygame.draw.rect(surf, UI_RIBBON, inner, max(1, p//2))

UI_S = max(0.88, min(1.28, WIDTH / 900.0))
font_title_size = max(16, int(20*UI_S))
font_tiny = PixelFont(1)
font_badge = load_ui_font(max(12, int(14*UI_S)))
font_label = load_ui_font(max(12, int(14*UI_S)))
font_value = load_ui_font(max(12, int(14*UI_S)))
font_float_base = max(13, int(16*UI_S))
font_menu_body = load_ui_font(max(12, int(15*UI_S)))
font_menu_small = load_ui_font(max(11, int(13*UI_S)))

HUD_PAD_X = max(12, int(16*UI_S)); HUD_ROW1_Y = int(8*UI_S)
HUD_ROW1_H = max(font_badge.get_height()+UI_P*5, int(36*UI_S))
HUD_ROW2_Y = HUD_ROW1_Y+HUD_ROW1_H+int(8*UI_S); HUD_BAR_H = max(font_label.get_height()+UI_P*3, int(23*UI_S))
HUD_ROW3_Y = HUD_ROW2_Y+HUD_BAR_H+int(6*UI_S); HUD_ROW4_Y = HUD_ROW3_Y+HUD_BAR_H+int(6*UI_S)
HUD_ROW5_Y = HUD_ROW4_Y+HUD_BAR_H+int(7*UI_S); HUD_ROW5_H = max(font_label.get_height()+UI_P*4, int(26*UI_S))
HUD_BAR_HEIGHT = HUD_ROW5_Y+HUD_ROW5_H+int(9*UI_S)

SAFE_PAD_X = max(12, int(WIDTH*0.022)); SAFE_PAD_BOTTOM = max(16, int(HEIGHT*0.020))
MIN_X, MAX_X = (SAFE_PAD_X//PX)*PX, ((WIDTH-SAFE_PAD_X)//PX)*PX
MIN_Y, MAX_Y = ((HUD_BAR_HEIGHT+PX)//PX)*PX, ((HEIGHT-SAFE_PAD_BOTTOM)//PX)*PX
CAM_X, CAM_Y = (MIN_X + MAX_X)*0.5, MIN_Y + (MAX_Y - MIN_Y)*0.46
def lerp(a, b, t): return a + (b - a) * t
def safe_set_at(surf, x, y, col):
    ix, iy = int(round(x)), int(round(y))
    if 0 <= ix < surf.get_width() and 0 <= iy < surf.get_height(): surf.set_at((ix, iy), col)
def clamp(v, mn, mx): return max(mn, min(mx, v))
def clamp_x(v, extra=0): return max(MIN_X+extra, min(MAX_X-extra, v))
def clamp_y(v, extra=0): return max(MIN_Y+extra, min(MAX_Y-extra, v))
def get_border_rim_tint(x, y, max_dist=75):
    md = min(x-MIN_X, MAX_X-x, y-MIN_Y, MAX_Y-y)
    return 1.0 - (max(0, md)/float(max_dist)) if md < max_dist else 0.0

border_col, border_glow = [156.0, 128.0, 96.0], [208.0, 182.0, 138.0]
def get_border_tuple(): return (int(border_col[0]), int(border_col[1]), int(border_col[2]))
def get_border_glow_tuple(): return (int(border_glow[0]), int(border_glow[1]), int(border_glow[2]))
def update_border_color(t_sec, boss, dt):
    if boss is not None: tc, tg, k = boss.spec["c_main"], boss.spec["c_glow"], min(1.0, dt*5.0)
    else:
        r, g, b = colorsys.hsv_to_rgb((t_sec*0.07)%1.0, 0.38, 0.72)
        tc = (r*255, g*255, b*255); tg = (min(255,tc[0]+42), min(255,tc[1]+42), min(255,tc[2]+42)); k = min(1.0, dt*3.0)
    for i in range(3): border_col[i] += (tc[i]-border_col[i])*k; border_glow[i] += (tg[i]-border_glow[i])*k

def get_day_blend(ms):
    t = (ms * 0.001) % 96.0
    if t < 52.0: return 1.0
    if t < 62.0: return 1.0 - (t - 52.0)/10.0
    if t < 86.0: return 0.0
    return (t - 86.0)/10.0

# ==================== TERRARIUM VARIANTS & CLEAN IMAGE LOADER ====================
def generate_terrarium_variants():
    low = pygame.Surface((PW, PH)).convert(); rng = random.Random(77)
    c_moss_d, c_moss, c_moss_hi, c_out = (42,62,44),(62,92,56),(94,132,74),(24,18,28)
    strata = (TERR_BASE, TERR_MID, TERR_WARM, TERR_MID, TERR_DEEP, TERR_BASE, TERR_MID)
    for y in range(PH):
        for x in range(PW):
            wave = math.sin(x*0.025+y*0.008)*18.0 + math.cos(x*0.06-y*0.015)*7.0
            tf = max(0.0, min(len(strata)-1.001, ((y+wave)/float(PH))*(len(strata)-1))); idx = int(tf)
            low.set_at((x,y), strata[idx+1] if (tf-idx)>((_BAYER2[y&1][x&1]+0.5)/4.0) else strata[idx])
    for _ in range(30):
        cx, cy, rx, ry = rng.randint(0,PW), rng.randint(0,PH), rng.randint(20,52), rng.randint(14,34)
        p1, p2, col = rng.uniform(0,6.28), rng.uniform(0,6.28), rng.choice((TERR_DEEP,TERR_MID,TERR_WARM,TERR_SAND))
        for py in range(max(0,cy-int(ry*1.4)), min(PH,cy+int(ry*1.4))):
            dy = (py-cy)/float(ry)
            for px in range(max(0,cx-int(rx*1.4)), min(PW,cx+int(rx*1.4))):
                dx = (px-cx)/float(rx); ang = math.atan2(dy, dx)
                d = math.hypot(dx, dy)/(1.0+math.sin(ang*3+p1)*0.24+math.cos(ang*5+p2)*0.14)
                if d<1.0 and ((1-d)>0.48 or (1-d)>((_BAYER2[py&1][px&1]+0.5)/4.0)*0.68): low.set_at((px,py), col)
    specks = (TERR_DEEP, TERR_MID, TERR_WARM, TERR_SAND, (32,24,28), (114,96,76))
    for _ in range(int(PW*PH*0.015)): low.set_at((rng.randint(0,PW-1), rng.randint(0,PH-1)), rng.choice(specks))
    for side in (-1, 1):
        for r_i in range(4):
            rx = 0 if side==-1 else PW-1; ry = int(PH*(0.20+r_i*0.20))+rng.randint(-18,18)
            ang = rng.uniform(-0.35,0.35) if side==-1 else math.pi+rng.uniform(-0.35,0.35); pts = [(rx,ry)]
            for _ in range(7):
                ang += rng.uniform(-0.32,0.32); rx += int(math.cos(ang)*rng.randint(6,11)); ry += int(math.sin(ang)*rng.randint(5,9)); pts.append((rx,ry))
            pygame.draw.lines(low, c_out, False, pts, 4); pygame.draw.lines(low, (72,50,38), False, pts, 2)
            pygame.draw.lines(low, (112,82,58), False, [(p[0],p[1]-1) for p in pts[:-2]], 1)
    for _ in range(14):
        fx, fy = rng.randint(24,PW-24), rng.randint(int(PH*0.14),PH-24)
        for _ in range(3): nx, ny = fx+rng.randint(-6,6), fy+rng.randint(-5,5); pygame.draw.line(low,(34,26,30),(fx,fy),(nx,ny),1); fx, fy = nx, ny
    for _ in range(28):
        kx, ky, kw, kh = rng.randint(12,PW-16), rng.randint(int(PH*0.12),PH-16), rng.randint(5,11), rng.randint(3,6)
        pygame.draw.ellipse(low,(20,14,24),(kx+1,ky+1,kw+2,kh+2)); pygame.draw.ellipse(low,c_out,(kx-1,ky-1,kw+2,kh+2))
        pygame.draw.ellipse(low,(88,76,74),(kx,ky,kw,kh)); pygame.draw.ellipse(low,(116,102,94),(kx+1,ky,max(2,kw-3),max(2,kh-2))); low.set_at((kx+2,ky+1),(154,140,126))
        if rng.random()<0.35: mx,my = kx+kw, ky+kh-1; safe_set_at(low,mx,my,c_moss_d); safe_set_at(low,mx+1,my-1,c_moss); safe_set_at(low,mx,my-1,c_moss_hi)
        if rng.random()<0.22: mx,my = kx-2, ky+kh-2; safe_set_at(low,mx,my+1,(212,198,174)); pygame.draw.rect(low,(186,68,62),(mx-1,my-1,3,2)); safe_set_at(low,mx,my-1,(242,224,206))
    for _ in range(52):
        kx, ky, kw, kh = rng.randint(6,PW-8), rng.randint(10,PH-8), rng.randint(2,4), rng.randint(1,2)
        pygame.draw.rect(low,c_out,(kx-1,ky,kw+2,kh+2)); pygame.draw.rect(low,(98,86,78),(kx,ky,kw,kh)); low.set_at((kx,ky),(138,124,110))
    for _ in range(44):
        mx, my = rng.randint(10,PW-10), rng.randint(int(PH*0.12),PH-10)
        safe_set_at(low,mx,my,c_moss_d); safe_set_at(low,mx+1,my,c_moss_d); safe_set_at(low,mx-1,my-1,c_moss); safe_set_at(low,mx+1,my-1,c_moss); safe_set_at(low,mx+2,my-1,c_moss_hi); safe_set_at(low,mx,my-2,c_moss_hi)
    def _bake(tint):
        s = low.copy(); tmp = pygame.Surface((PW, PH)).convert(); tmp.fill(tint_rgb((255,255,255), tint))
        s.blit(tmp, (0,0), special_flags=pygame.BLEND_RGB_MULT); return s
    return low, _bake(DUSK_TINT), _bake(NIGHT_TINT)

terrain_day, terrain_dusk, terrain_night = generate_terrarium_variants()

def load_custom_bg(base_name):
    dirs = []
    try: dirs.append(os.path.dirname(os.path.abspath(__file__)))
    except Exception: pass
    dirs.extend((_get_base_data_dir(), os.getcwd()))
    for d in dirs:
        if not d: continue
        for ext in (".png", ".jpg", ".jpeg", ".webp"):
            p = os.path.join(d, base_name + ext)
            if os.path.exists(p):
                try:
                    img = pygame.image.load(p).convert(); iw, ih = img.get_size()
                    sc = max(WIDTH/float(iw), HEIGHT/float(ih)); nw, nh = max(1, int(round(iw*sc))), max(1, int(round(ih*sc)))
                    out = pygame.Surface((WIDTH, HEIGHT)).convert(); out.blit(pygame.transform.smoothscale(img, (nw, nh)), ((WIDTH-nw)//2, (HEIGHT-nh)//2))
                    return out
                except Exception: pass
    fb = pygame.Surface((WIDTH, HEIGHT)).convert(); fb.fill(UI_BG); return fb

loading_bg_surf = load_custom_bg("loading_bg")
menu_bg_surf = load_custom_bg("menu_bg")
menu_motes = [[random.uniform(0,WIDTH), random.uniform(0,HEIGHT), random.uniform(-12,12), random.uniform(-20,-6),
               random.choice(((242,206,86),(238,162,92),(118,204,232),(252,232,164))), random.uniform(0,6.28), random.uniform(3.5,6.5)] for _ in range(12)]
day_motes = [[random.uniform(MIN_X,MAX_X), random.uniform(MIN_Y,MAX_Y), random.uniform(-6,8), random.uniform(-9,-3)] for _ in range(14)]

# Ultra-fast RGB surfaces (ZERO full-screen SRCALPHA!)
low_world_surf = pygame.Surface((PW, PH)).convert()
low_mercy_overlay = pygame.Surface((PW, PH)).convert(); low_mercy_overlay.fill((8,6,14)); low_mercy_overlay.set_alpha(118)
menu_scrim = pygame.Surface((WIDTH, HEIGHT)).convert(); menu_scrim.fill((14,10,18)); menu_scrim.set_alpha(44)
flash_surf = pygame.Surface((WIDTH, HEIGHT)).convert()

def _make_rgb_eye_glow(r, col):
    s = pygame.Surface((r*2+1, r*2+1)).convert(); s.fill((0, 0, 0))
    pygame.draw.circle(s, (col[0]//5, col[1]//5, col[2]//5), (r, r), r)
    pygame.draw.circle(s, (col[0]//2, col[1]//2, col[2]//2), (r, r), max(1, int(r*0.58)))
    pygame.draw.circle(s, (min(255,col[0]), min(255,col[1]), min(255,col[2])), (r, r), max(1, int(r*0.28)))
    return s

_eye_glow_surf = _make_rgb_eye_glow(9, (195, 24, 34))
VESPA_EYE_GLOW = _make_rgb_eye_glow(14, (220, 72, 28))
MANTIS_EYE_GLOW = _make_rgb_eye_glow(14, (228, 36, 48))

C_GROUND_SHADOW, C_CHROME, C_OUT = (22, 16, 28), (224, 228, 236), (14, 11, 20)
SCORPION_FORMS = {
    "NORMAL":    {"carbon":(42,46,60),"void":(78,86,106),"dark":(136,144,164),"plate":(204,212,226),"mid":(230,236,246),"lit":(246,248,255),"spec":(255,255,255),"metal_d":(62,68,86),"metal_m":(136,146,168),"metal_h":(228,236,248),"edge":(238,244,254),"neon":(242,54,76),"core":(255,198,128),"eye":(255,58,78),"glow":(236,68,88),"venom":(252,72,92),"gold":False,"overlord":False,"spikes":False},
    "OVERDRIVE": {"carbon":(36,16,24),"void":(64,22,32),"dark":(112,38,48),"plate":(168,52,60),"mid":(214,80,74),"lit":(246,140,104),"spec":(255,230,182),"metal_d":(76,28,34),"metal_m":(174,88,64),"metal_h":(252,210,118),"edge":(252,160,74),"neon":(254,218,78),"core":(255,248,198),"eye":(255,234,92),"glow":(248,124,52),"venom":(255,224,92),"gold":False,"overlord":False,"spikes":True},
    "MAGMA":     {"carbon":(26,14,16),"void":(44,20,18),"dark":(72,30,22),"plate":(108,42,26),"mid":(162,62,28),"lit":(236,118,40),"spec":(255,232,124),"metal_d":(58,24,18),"metal_m":(166,70,28),"metal_h":(255,204,78),"edge":(254,154,48),"neon":(255,226,82),"core":(255,252,220),"eye":(255,246,140),"glow":(252,138,42),"venom":(255,216,76),"gold":False,"overlord":False,"spikes":True},
    "POISON":    {"carbon":(18,32,24),"void":(28,56,36),"dark":(46,94,54),"plate":(72,148,78),"mid":(102,188,96),"lit":(152,236,122),"spec":(222,255,196),"metal_d":(30,60,44),"metal_m":(80,154,96),"metal_h":(186,254,158),"edge":(136,248,124),"neon":(156,255,114),"core":(228,255,192),"eye":(186,255,134),"glow":(92,236,102),"venom":(152,255,112),"gold":False,"overlord":False,"spikes":False},
    "CROWN":     {"carbon":(42,36,52),"void":(84,72,82),"dark":(138,124,118),"plate":(208,202,196),"mid":(236,230,218),"lit":(252,246,230),"spec":(255,252,238),"metal_d":(138,96,22),"metal_m":(220,174,44),"metal_h":(255,240,148),"edge":(248,208,72),"neon":(252,218,78),"core":(255,250,206),"eye":(255,232,104),"glow":(248,208,68),"venom":(254,228,98),"gold":True,"overlord":False,"spikes":True},
    "OVERLORD":  {"carbon":(24,16,26),"void":(46,24,34),"dark":(78,36,48),"plate":(112,48,58),"mid":(150,68,64),"lit":(216,132,78),"spec":(255,244,178),"metal_d":(140,92,20),"metal_m":(226,174,44),"metal_h":(255,238,146),"edge":(250,202,66),"neon":(255,56,72),"core":(255,220,102),"eye":(255,52,68),"glow":(246,92,56),"venom":(255,60,76),"gold":True,"overlord":True,"spikes":True},
    "DOWNED":    {"carbon":(22,18,26),"void":(34,28,38),"dark":(48,42,54),"plate":(66,58,72),"mid":(84,76,92),"lit":(108,102,116),"spec":(132,126,142),"metal_d":(40,36,46),"metal_m":(72,66,80),"metal_h":(112,106,120),"edge":(122,116,128),"neon":(116,54,62),"core":(112,74,46),"eye":(116,44,52),"glow":(116,54,62),"venom":(116,54,62),"gold":False,"overlord":False,"spikes":False},
}

# ==================== PRECOMPUTED TRIG TABLES & 2.5D IK PRIMITIVES ====================
_UNIT_OVALS = {n: tuple((math.cos(math.tau*i/n), math.sin(math.tau*i/n)) for i in range(n)) for n in (6, 8, 10, 12, 14)}
def _get_unit_oval(n):
    u = _UNIT_OVALS.get(n)
    if u is None: u = tuple((math.cos(math.tau*i/n), math.sin(math.tau*i/n)) for i in range(n)); _UNIT_OVALS[n] = u
    return u

def damp(k, dt60): return 1.0 - (1.0 - max(0.0, min(0.999, k))) ** max(0.01, dt60)
def lerp_3d(p1, p2, t): return (lerp(p1[0], p2[0], t), lerp(p1[1], p2[1], t), lerp(p1[2], p2[2], t))
def cubic_bez_3d(p0, p1, p2, p3, t):
    mt = 1.0 - t; mt2 = mt*mt; t2 = t*t; a, b, c, d = mt2*mt, 3.0*mt2*t, 3.0*mt*t2, t2*t
    return [a*p0[0]+b*p1[0]+c*p2[0]+d*p3[0], a*p0[1]+b*p1[1]+c*p2[1]+d*p3[1], a*p0[2]+b*p1[2]+c*p2[2]+d*p3[2]]
def ease_in_out_quint(t): t = clamp(t, 0.0, 1.0); return t*t*t*(t*(t*6.0 - 15.0) + 10.0)
def smoothstep(t): t = clamp(t, 0.0, 1.0); return t*t*(3.0 - 2.0*t)
def norm_angle(a): return (a + math.pi) % (2.0 * math.pi) - math.pi
def angle_diff(a, b): return (b - a + math.pi) % (2.0 * math.pi) - math.pi
def ip(p): return (int(round(p[0])), int(round(p[1])))
def safe_px(surf, x, y, col): safe_set_at(surf, x, y, col)
def local_to_world(cx, cy, ang, lx, ly): c, s = math.cos(ang), math.sin(ang); return cx + lx*c - ly*s, cy + lx*s + ly*c
def proj25(x, y, z): return (x, y - z * 0.65)
def solve_knee_3d(hip, foot, l1, l2, ox, oy):
    dx, dy, dz = foot[0]-hip[0], foot[1]-hip[1], foot[2]-hip[2]
    d = max(0.5, math.sqrt(dx*dx + dy*dy + dz*dz))
    mx, my, mz = (hip[0]+foot[0])*0.5, (hip[1]+foot[1])*0.5, (hip[2]+foot[2])*0.5
    arch = max(2.2, math.sqrt(max(0.0, ((l1+l2)*0.5)**2 - (d*0.46)**2)))
    return (mx + ox*arch*0.45, my + oy*arch*0.45, max(hip[2]+1.5, mz + arch*0.82))
def draw_px_oval(surf, col, cx, cy, rx, ry, ang=0.0, n=10):
    c, s = math.cos(ang), math.sin(ang)
    pts = [(int(round(cx + ux*rx*c - uy*ry*s)), int(round(cy + ux*rx*s + uy*ry*c))) for ux, uy in _get_unit_oval(n)]
    pygame.draw.polygon(surf, col, pts)
def draw_px_line(surf, col, p1, p2, w=1):
    pygame.draw.line(surf, col, ip(p1), ip(p2), max(1, int(round(w))))
def draw_tapered_seg(surf, col, p1, p2, r1, r2):
    dx, dy = p2[0]-p1[0], p2[1]-p1[1]; ln = math.hypot(dx, dy)
    if ln < 0.4: pygame.draw.circle(surf, col, ip(p1), max(1, int(round(r1)))); return
    nx, ny = -dy/ln, dx/ln
    pygame.draw.polygon(surf, col, (ip((p1[0]+nx*r1, p1[1]+ny*r1)), ip((p2[0]+nx*r2, p2[1]+ny*r2)), ip((p2[0]-nx*r2, p2[1]-ny*r2)), ip((p1[0]-nx*r1, p1[1]-ny*r1))))
def circle_hits_list(cx, cy, r, clist, extra=0.0):
    for ox, oy, orad in clist:
        if math.hypot(cx-ox, cy-oy) < r + orad + extra: return True
    return False
def circles_overlap(list_a, list_b, extra=0.0):
    for ax, ay, ar in list_a:
        for bx, by, br in list_b:
            if math.hypot(ax-bx, ay-by) < ar + br + extra: return True
    return False
def scale_vec_to_len(vx, vy, vz, tl):
    ln = math.sqrt(vx*vx + vy*vy + vz*vz)
    if ln < 0.0001: return tl, 0.0, 0.0
    inv = tl / ln; return vx*inv, vy*inv, vz*inv
def steer_inward(x, y, ang, margin=56.0, k=0.22):
    ix = (1.0 if x < MIN_X+margin else (-1.0 if x > MAX_X-margin else 0.0))
    iy = (1.0 if y < MIN_Y+margin else (-1.0 if y > MAX_Y-margin else 0.0))
    return norm_angle(ang + norm_angle(math.atan2(iy, ix) - ang)*k) if (ix != 0.0 or iy != 0.0) else ang
def solve_ik(p0x, p0y, p2x, p2y, l1, l2, flip=1):
    dx, dy = p2x-p0x, p2y-p0y; rd = math.hypot(dx, dy); md = max(0.5, abs(l1-l2)+0.5); d = max(md, min(rd, max(md+0.1, l1+l2-0.15)))
    ja = math.atan2(dy, dx) + math.acos(max(-1.0, min(1.0, (l1*l1+d*d-l2*l2)/(2.0*l1*d)))) * flip
    return p0x + math.cos(ja)*l1, p0y + math.sin(ja)*l1
def solve_3seg_ik_25d(root3d, foot3d, l1, l2, l3, femur_lift_bias=0.0):
    rx, ry, rz = root3d; fx, fy, fz = foot3d; hx, hy = fx-rx, fy-ry; horiz = math.hypot(hx, hy)
    ux, uy = (hx/horiz, hy/horiz) if horiz>=0.001 else (1.0, 0.0); horiz = max(0.001, horiz)
    dz_total = fz-rz; ext = clamp(math.hypot(horiz, dz_total)/max(0.01, l1+l2+l3), 0.12, 0.995)
    alpha1 = clamp(lerp(1.16, 0.25, ext**0.85) + femur_lift_bias, 0.06, 1.42)
    r1, z1 = math.cos(alpha1)*l1, rz + math.sin(alpha1)*l1
    max_23, min_23 = max(0.05, l2+l3-0.05), abs(l2-l3)+0.05; dr, dz = horiz-r1, fz-z1; d23 = math.hypot(dr, dz)
    if d23 > max_23:
        alpha1 = lerp(alpha1, clamp(math.atan2(dz_total, horiz)+0.18, -0.3, 1.2), clamp((d23-max_23)/max(0.5, l1*0.65), 0.0, 1.0))
        r1, z1 = math.cos(alpha1)*l1, rz + math.sin(alpha1)*l1; dr, dz = horiz-r1, fz-z1; d23 = math.hypot(dr, dz)
    d23 = clamp(d23, min_23, max_23)
    ang2 = math.atan2(dz, dr) + math.acos(clamp((l2*l2+d23*d23-l3*l3)/max(0.001, 2.0*l2*d23), -1.0, 1.0))
    return (rx+ux*r1, ry+uy*r1, z1), (rx+ux*(r1+math.cos(ang2)*l2), ry+uy*(r1+math.cos(ang2)*l2), max(fz+0.5, z1+math.sin(ang2)*l2))
def clamp_reach(hx, hy, fx, fy, mr):
    dx, dy = fx-hx, fy-hy; d = math.hypot(dx, dy)
    return (hx + dx/d*mr, hy + dy/d*mr) if (d > mr and d > 1e-4) else (fx, fy)
def to_world(lx, ly, bx, by, ang, sw=1.0, S=1.0):
    c, s = math.cos(ang), math.sin(ang); ly *= sw; return int(bx + (lx*c - ly*s)*S), int(by + (lx*s + ly*c)*S)
def rot_oval_pts(cx, cy, rx, ry, ang, taper=0.0, n=10):
    ck, sk = math.cos(ang), math.sin(ang); pts = []
    for ux, uy in _get_unit_oval(n):
        lx, ly = ux*rx, uy*ry
        if taper and lx < 0.0: ly *= max(0.26, 1.0 + ux*taper)
        pts.append((int(cx + lx*ck - ly*sk), int(cy + lx*sk + ly*ck)))
    return pts
def curved_stripe_pts(cx, cy, lx, hw, curve, ang):
    ck, sk = math.cos(ang), math.sin(ang)
    return [(int(cx+(lx-(1.0-s*s)*curve)*ck-s*hw*sk), int(cy+(lx-(1.0-s*s)*curve)*sk+s*hw*ck)) for s in (-1.0,-0.5,0.0,0.5,1.0)]
def draw_dashed_line_low(surf, color, p1, p2, width=2, dash=12, gap=8):
    dx, dy = p2[0]-p1[0], p2[1]-p1[1]; dist = math.hypot(dx, dy)
    if dist < 2: return
    ux, uy, cur, w = dx/dist, dy/dist, 0.0, _lw(width)
    while cur < dist:
        end = min(dist, cur+dash); pygame.draw.line(surf, color, _pt(p1[0]+ux*cur, p1[1]+uy*cur), _pt(p1[0]+ux*end, p1[1]+uy*end), w); cur += dash+gap
def draw_arc_low(surf, p1, p2, cm, cc=C_CHROME, segs=3, jit=4, S=1.0):
    pts = [p1]; dx, dy = (p2[0]-p1[0])/float(segs), (p2[1]-p1[1])/float(segs)
    for i in range(1, segs): pts.append((p1[0]+dx*i+random.uniform(-jit,jit)*S, p1[1]+dy*i+random.uniform(-jit,jit)*S))
    pts.append(p2); lp = _pts(pts); pygame.draw.lines(surf, cm, False, lp, _lw(2.6*S)); pygame.draw.lines(surf, cc, False, lp, _lw(1.2*S))
def draw_hose_low(surf, p1, p2, sag, ix, iy, cb, cg, S=1.0):
    mx, my = (p1[0]+p2[0])/2+ix, (p1[1]+p2[1])/2+sag+iy
    lp = [_pt((1-t)**2*p1[0]+2*(1-t)*t*mx+t**2*p2[0], (1-t)**2*p1[1]+2*(1-t)*t*my+t**2*p2[1]) for t in (0,0.25,0.5,0.75,1)]
    pygame.draw.lines(surf, cb, False, lp, _lw(3.2*S)); pygame.draw.lines(surf, cg, False, lp, _lw(1.4*S))
def draw_spring_low(surf, p1, p2, comp, cs, n=4, S=1.0):
    dx, dy = p2[0]-p1[0], p2[1]-p1[1]; dist = math.hypot(dx, dy)
    if dist < 2: return
    ux, uy = dx/dist, dy/dist; nx, ny = -uy, ux; cr = (3.8+(1.0-comp)*3.2)*S
    pygame.draw.line(surf, C_CHROME, _pt(*p1), _pt(*p2), _lw(2.4*S))
    pts = [p1]+[(p1[0]+ux*(dist*i/(n*2.0))+nx*(cr*(1 if i%2 else -1)), p1[1]+uy*(dist*i/(n*2.0))+ny*(cr*(1 if i%2 else -1))) for i in range(1,n*2)]+[p2]
    lp = _pts(pts); pygame.draw.lines(surf, (22,18,26), False, lp, _lw(3.6*S)); pygame.draw.lines(surf, cs, False, lp, _lw(1.8*S))
def xform_poly(cx, cy, ang, k, pts): c, s = math.cos(ang), math.sin(ang); return [(int(round(cx+(lx*c-ly*s)*k)),int(round(cy+(lx*s+ly*c)*k))) for lx,ly in pts]
def xform_pt(cx, cy, ang, k, lx, ly): c, s = math.cos(ang), math.sin(ang); return cx+(lx*c-ly*s)*k, cy+(lx*s+ly*c)*k
def draw_shadow_seg(surf, p1, p2, w1, w2, col):
    dx, dy = p2[0]-p1[0], p2[1]-p1[1]; ln = math.hypot(dx, dy)
    if ln < 0.4: return
    nx, ny = -dy/ln, dx/ln; h1, h2 = max(0.8,w1*0.5), max(0.8,w2*0.5)
    pygame.draw.polygon(surf, col, ((int(p1[0]+nx*h1),int(p1[1]+ny*h1)),(int(p2[0]+nx*h2),int(p2[1]+ny*h2)),(int(p2[0]-nx*h2),int(p2[1]-ny*h2)),(int(p1[0]-nx*h1),int(p1[1]-ny*h1))))
def draw_modern_limb(surf, p1, p2, w1, w2, pal, accent_core=False, metallic=False):
    x1, y1 = p1; x2, y2 = p2; dx, dy = x2-x1, y2-y1; ln = math.hypot(dx, dy)
    if ln < 0.7: return
    ux, uy = dx/ln, dy/ln; nx, ny = -uy, ux; ls = 1.0 if (nx*LIGHT_X+ny*LIGHT_Y)>=0.0 else -1.0
    def poly(pad=0.0, shift=0.0):
        h1, h2 = max(0.6,(w1+pad)*0.5), max(0.6,(w2+pad)*0.5); sx, sy = nx*shift, ny*shift
        return [(int(round(x1+sx+nx*h1)),int(round(y1+sy+ny*h1))),(int(round(x2+sx+nx*h2)),int(round(y2+sy+ny*h2))),(int(round(x2+sx-nx*h2)),int(round(y2+sy-ny*h2))),(int(round(x1+sx-nx*h1)),int(round(y1+sy-ny*h1)))]
    pygame.draw.polygon(surf, C_OUT, poly(2.2)); pygame.draw.polygon(surf, pal["carbon"], poly(0.0))
    cm, ch, cs = (pal["metal_m"],pal["metal_h"],pal["metal_d"]) if metallic else (pal["plate"],pal["lit"],pal["dark"])
    pygame.draw.polygon(surf, cm, poly(-0.35, ls*0.35)); os_ = -ls*max(0.8,min(w1,w2)*0.28); oh = ls*max(0.7,min(w1,w2)*0.26)
    pygame.draw.line(surf, cs, (int(round(x1+nx*os_)),int(round(y1+ny*os_))), (int(round(x2+nx*os_)),int(round(y2+ny*os_))), max(1,int(min(w1,w2)*0.30)))
    pygame.draw.line(surf, ch, (int(round(x1+nx*oh)),int(round(y1+ny*oh))), (int(round(x2+nx*oh)),int(round(y2+ny*oh))), max(1,int(min(w1,w2)*0.26)))
    if min(w1,w2)>=2.8:
        oh2 = ls*max(0.9,min(w1,w2)*0.34); pygame.draw.line(surf, pal["spec"], (int(round(lerp(x1,x2,0.18)+nx*oh2)),int(round(lerp(y1,y2,0.18)+ny*oh2))), (int(round(lerp(x1,x2,0.76)+nx*oh2)),int(round(lerp(y1,y2,0.76)+ny*oh2))), 1)
    if accent_core and ln>4.0: pygame.draw.line(surf, pal["neon"], (int(round(lerp(x1,x2,0.28))),int(round(lerp(y1,y2,0.28)))), (int(round(lerp(x1,x2,0.72))),int(round(lerp(y1,y2,0.72)))), 1)
def draw_joint_ring(surf, pos, r, pal, glow_core=False):
    ix, iy = int(round(pos[0])), int(round(pos[1])); ir = max(2, int(round(r)))
    pygame.draw.circle(surf, C_OUT, (ix,iy), ir+1); pygame.draw.circle(surf, pal["carbon"], (ix,iy), ir)
    pygame.draw.circle(surf, pal["metal_m"], (ix-(1 if ir>=3 else 0), iy-(1 if ir>=3 else 0)), max(1,ir-1))
    if glow_core: pygame.draw.circle(surf, pal["neon"], (ix,iy), max(1,ir//2)); safe_set_at(surf, ix, iy, pal["core"])
    else: safe_set_at(surf, ix-max(1,ir//2), iy-max(1,ir//2), pal["metal_h"])
def draw_sculpted_plate(surf, cx, cy, ang, k, outer_pts, inner_pts, pal, gold_band=False, ridge_pts=None, soft_seam=False):
    po_sh, po = xform_poly(cx+0.8,cy+1.1,ang,k,outer_pts), xform_poly(cx,cy,ang,k,outer_pts)
    pygame.draw.polygon(surf,C_OUT,po_sh); pygame.draw.polygon(surf,C_OUT,po,3 if not soft_seam else 2); pygame.draw.polygon(surf,pal["dark"],po)
    pygame.draw.polygon(surf,pal["metal_m"] if gold_band else pal["plate"],xform_poly(cx-0.5,cy-0.7,ang,k,inner_pts))
    if ridge_pts: pygame.draw.polygon(surf,pal["metal_h"] if gold_band else pal["mid"],xform_poly(cx-0.8,cy-1.1,ang,k,ridge_pts))
    n = len(po)
    for i in range(n):
        p1, p2 = po[i], po[(i+1)%n]; edx, edy = p2[0]-p1[0], p2[1]-p1[1]; eln = math.hypot(edx, edy)
        if eln<0.8: continue
        enx, eny = -edy/eln, edx/eln; mx, my = (p1[0]+p2[0])*0.5, (p1[1]+p2[1])*0.5
        if enx*(mx-cx)+eny*(my-cy)<0: enx, eny = -enx, -eny
        dot = enx*LIGHT_X + eny*LIGHT_Y
        if dot>0.22: pygame.draw.line(surf, pal["metal_h"] if pal["gold"] else (pal["spec"] if dot>0.62 else pal["lit"]), p1, p2, 1)
        elif dot<-0.25: pygame.draw.line(surf, pal["void"], p1, p2, 1)
    pygame.draw.polygon(surf, pal["void"] if soft_seam else C_OUT, po, 1)
def draw_sculpted_tail_vertebra(surf, p1, p2, r1, r2, pal, idx, pulse_phase, is_od, is_hot, draw_root_cap=True):
    dx, dy = p2[0]-p1[0], p2[1]-p1[1]; ln = math.hypot(dx, dy)
    if ln<0.6:
        ix, iy = int(round((p1[0]+p2[0])*0.5)), int(round((p1[1]+p2[1])*0.5)); rm = max(2,int(round((r1+r2)*0.52)))
        pygame.draw.circle(surf,C_OUT,(ix,iy),rm+1); pygame.draw.circle(surf,pal["dark"],(ix,iy),rm)
        pygame.draw.circle(surf,pal["metal_m"] if (pal["gold"] and idx%2==1) else pal["plate"],(ix,iy),max(1,rm-1))
        pygame.draw.circle(surf,pal["lit"],(ix-1,iy-1),max(1,rm//2)); safe_set_at(surf,ix,iy,pal["neon"]); return
    ux, uy = dx/ln, dy/ln; nx, ny = -uy, ux; ls = 1.0 if (nx*LIGHT_X+ny*LIGHT_Y)>=0.0 else -1.0
    if draw_root_cap:
        jr = max(2, int(round(r1*0.88))); pygame.draw.circle(surf,C_OUT,(int(round(p1[0])),int(round(p1[1]))),jr+1); pygame.draw.circle(surf,pal["carbon"],(int(round(p1[0])),int(round(p1[1]))),jr)
    rm = (r1+r2)*0.53; a1 = (p1[0]-ux*(0.3 if not draw_root_cap else 0.8), p1[1]-uy*(0.3 if not draw_root_cap else 0.8))
    am = ((p1[0]+p2[0])*0.5,(p1[1]+p2[1])*0.5); a2 = (p2[0]+ux*1.15, p2[1]+uy*1.15)
    def hp(pad=0.0, sc_w=1.0, sx=0.0, sy=0.0):
        h1, hm, h2 = max(0.8,r1*sc_w+pad), max(0.8,rm*sc_w+pad), max(0.8,r2*sc_w+pad)
        return ((int(round(a1[0]+sx+nx*h1)),int(round(a1[1]+sy+ny*h1))),(int(round(am[0]+sx+nx*hm)),int(round(am[1]+sy+ny*hm))),(int(round(a2[0]+sx+nx*h2)),int(round(a2[1]+sy+ny*h2))),
                (int(round(a2[0]+sx-nx*h2)),int(round(a2[1]+sy-ny*h2))),(int(round(am[0]+sx-nx*hm)),int(round(am[1]+sy-ny*hm))),(int(round(a1[0]+sx-nx*h1)),int(round(a1[1]+sy-ny*h1))))
    ig = (pal["gold"] and idx%2==1); cm, ct, cs = (pal["metal_m"],pal["metal_h"],pal["metal_d"]) if ig else (pal["plate"],pal["mid"],pal["dark"])
    pygame.draw.polygon(surf,C_OUT,hp(1.15)); pygame.draw.polygon(surf,cs,hp(0.0)); pygame.draw.polygon(surf,cm,hp(-0.25,0.90,nx*ls*0.35,ny*ls*0.35)); pygame.draw.polygon(surf,ct,hp(-0.4,0.56,nx*ls*0.55,ny*ls*0.55))
    pygame.draw.line(surf,pal["void"],(int(round(a1[0]-nx*ls*r1*0.68)),int(round(a1[1]-ny*ls*r1*0.68))),(int(round(a2[0]-nx*ls*r2*0.68)),int(round(a2[1]-ny*ls*r2*0.68))),max(1,int(rm*0.28)))
    pygame.draw.line(surf,pal["metal_h"] if ig else pal["spec"],(int(round(a1[0]+nx*ls*r1*0.64)),int(round(a1[1]+ny*ls*r1*0.64))),(int(round(a2[0]+nx*ls*r2*0.64)),int(round(a2[1]+ny*ls*r2*0.64))),1)
    if draw_root_cap:
        pygame.draw.line(surf,pal["carbon"],(int(round(p1[0]+nx*r1*0.86)),int(round(p1[1]+ny*r1*0.86))),(int(round(p1[0]-nx*r1*0.86)),int(round(p1[1]-ny*r1*0.86))),1)
        safe_set_at(surf,p1[0]+nx*ls*r1*0.5,p1[1]+ny*ls*r1*0.5,pal["metal_h"])
    ef = max(0.0,1.0-abs((idx+7)-pulse_phase)/2.3)
    v1, v2 = (int(round(lerp(p1[0],p2[0],0.24))),int(round(lerp(p1[1],p2[1],0.24)))), (int(round(lerp(p1[0],p2[0],0.76))),int(round(lerp(p1[1],p2[1],0.76))))
    pygame.draw.line(surf,pal["carbon"],v1,v2,2)
    if ef>0.25 or is_hot or is_od: pygame.draw.line(surf,pal["core"] if ef>0.55 else pal["neon"],v1,v2,1)
    else: safe_set_at(surf,(v1[0]+v2[0])*0.5,(v1[1]+v2[1])*0.5,pal["neon"])
def draw_straight_conical_stinger(surf, p_start, p_end, r_base, pal, is_hot=False, time_acc=0.0):
    dx, dy = p_end[0]-p_start[0], p_end[1]-p_start[1]; length = max(3.0, math.hypot(dx, dy))
    c, s = dx/length, dy/length; nx, ny = -s, c; ls = 1.0 if (nx*LIGHT_X+ny*LIGHT_Y)>=0.0 else -1.0
    steps = 7; lo, ro, li, ri, hp, sp, mp = [], [], [], [], [], [], []
    for i in range(steps+1):
        t = i/float(steps); bx, by = p_start[0]+c*(length*t), p_start[1]+s*(length*t); r = max(0.18, r_base*(1.0-t)); rb = r+1.0
        lo.append((int(round(bx+nx*rb)),int(round(by+ny*rb)))); ro.append((int(round(bx-nx*rb)),int(round(by-ny*rb))))
        li.append((int(round(bx+nx*r)),int(round(by+ny*r)))); ri.append((int(round(bx-nx*r)),int(round(by-ny*r))))
        hp.append((int(round(bx+nx*ls*r*0.46)),int(round(by+ny*ls*r*0.46)))); sp.append((int(round(bx-nx*ls*r*0.52)),int(round(by-ny*ls*r*0.52)))); mp.append((bx,by))
    pygame.draw.polygon(surf,C_OUT,lo+list(reversed(ro))); pygame.draw.polygon(surf,pal["metal_m"] if pal["gold"] else pal["plate"],li+list(reversed(ri)))
    for i in range(steps):
        tm = (i+0.5)/float(steps); rm = r_base*(1.0-tm)
        pygame.draw.line(surf,pal["dark"] if tm<0.7 else pal["void"],sp[i],sp[i+1],max(1,int(rm*0.65)))
        pygame.draw.line(surf,pal["spec"] if tm>0.30 else (pal["metal_h"] if pal["gold"] else pal["lit"]),hp[i],hp[i+1],max(1,int(rm*0.55)))
    pygame.draw.line(surf,pal["carbon"],li[0],ri[0],2); pygame.draw.line(surf,pal["metal_h"],li[0],hp[0] if ls>0 else ri[0],1)
    tip = (int(round(mp[-1][0])), int(round(mp[-1][1]))); safe_set_at(surf, tip[0], tip[1], (255,255,255))
    if int(time_acc*4)%2==0 or is_hot: safe_set_at(surf, int(round(mp[-1][0]+c*1.2)), int(round(mp[-1][1]+s*1.2)), pal["venom"])
    return tip
# ==================== FLOATING TEXT, PICKUPS & TERRARIUM CREATURES ====================
class FloatingText:
    def __init__(self, x, y, text, color, scale=1.0, life=48.0):
        self.x, self.y = clamp_x(x, 28), clamp_y(y, 24); self.vy = -1.15 * max(0.75, scale); self.life = self.max_life = float(life)
        f = load_ui_font(max(11, int(font_float_base * scale)))
        self.surf, self.sh_surf, self.off, self._la = f.render(text, False, color), f.render(text, False, UI_SH), max(2, f.scale), -1
    def update(self, dt60): self.y += self.vy*dt60; self.vy *= 0.95**dt60; self.life -= dt60; return self.life > 0
    def draw(self, surf):
        a = int(255 * max(0.0, min(1.0, self.life / (self.max_life * 0.45)))) // 32 * 32
        if a != self._la: self._la = a; self.surf.set_alpha(a); self.sh_surf.set_alpha(a)
        px, py = (int(self.x - self.surf.get_width()//2)//PX)*PX, (int(self.y - self.surf.get_height()//2)//PX)*PX
        surf.blit(self.sh_surf, (px+self.off, py+self.off)); surf.blit(self.surf, (px, py))

floating_texts = []
def spawn_float_text(x, y, text, color, scale=1.0, life=48.0):
    if len(floating_texts) >= 14: floating_texts.pop(0)
    floating_texts.append(FloatingText(x, y, text, color, scale, life))

FIREFLY_PALETTES = [(132,232,182),(244,214,96),(118,210,238),(238,146,198),(186,232,112),(242,168,102),(186,146,232),(238,118,126)]

class Firefly:
    def __init__(self, rare=False):
        self.x, self.y = random.uniform(MIN_X+30, MAX_X-30), random.uniform(MIN_Y+30, MAX_Y-30)
        self.is_rare, self.color = rare, (252,234,128) if rare else random.choice(FIREFLY_PALETTES)
        self.angle, self.speed = random.uniform(-math.pi, math.pi), random.uniform(1.05,1.40)*(1.12 if rare else 1.0)
        self.phase, self.twinkle_spd, self.wing_phase = random.uniform(0,6.28), random.uniform(0.09,0.16), random.uniform(0,6.28)
        self.turn_timer, self.target_angle, self.caught = random.uniform(25,90), self.angle, False
    def respawn(self):
        self.x, self.y = random.uniform(MIN_X+30, MAX_X-30), random.uniform(MIN_Y+30, MAX_Y-30)
        self.angle = self.target_angle = random.uniform(-math.pi, math.pi); self.caught = False
    def update(self, dt60, px, py, burrowed):
        if self.caught: return False
        self.phase += self.twinkle_spd*dt60; self.wing_phase += 0.95*dt60; self.turn_timer -= dt60
        if self.turn_timer <= 0: self.turn_timer = random.uniform(35,110); self.target_angle = self.angle+random.uniform(-1.7,1.7)
        if not burrowed:
            dx, dy = self.x-px, self.y-py
            if 1 < math.hypot(dx, dy) < 95: self.target_angle = math.atan2(dy, dx)+math.sin(self.phase*2)*0.4
        self.target_angle = steer_inward(self.x, self.y, self.target_angle, margin=42.0, k=0.45)
        self.angle = norm_angle(self.angle+norm_angle(self.target_angle-self.angle)*damp(0.08,dt60))
        wob = math.sin(self.phase*2.4)*0.35
        self.x, self.y = clamp_x(self.x+math.cos(self.angle+wob)*self.speed*dt60,14), clamp_y(self.y+math.sin(self.angle+wob)*self.speed*dt60,14)
        return True
    def draw_low(self, surf):
        tw = 0.5+0.5*math.sin(self.phase); ix, iy = _pt(self.x, self.y); col = self.color
        if self.is_rare: r, g, b = colorsys.hsv_to_rgb((self.phase*0.16)%1.0, 0.45, 1.0); col = (int(r*255),int(g*255),int(b*255))
        surf.set_at((min(PW-1, ix+1), min(PH-1, iy+2)), C_GROUND_SHADOW)
        wx, perp = abs(math.sin(self.wing_phase))*1.4, self.angle+1.5708
        for side in (-1, 1): pygame.draw.line(surf, (232,238,246), (ix,iy), (int(ix+math.cos(perp)*side*(1.4+wx)), int(iy+math.sin(perp)*side*(1.4+wx))), 1)
        sz = 2 if self.is_rare else 1
        pygame.draw.rect(surf, (30,22,36), (ix-1, iy-1, sz+2, sz+2)); pygame.draw.rect(surf, col, (ix, iy, sz, sz))
        if tw > 0.60: surf.set_at((min(PW-1, ix), min(PH-1, iy)), (254,252,242))

CAT_PALETTES = (((128,198,86),(192,238,128),(34,56,26)), ((154,212,96),(218,246,146),(40,62,28)), ((218,172,72),(250,224,134),(66,44,18)))

class Caterpillar:
    def __init__(self):
        self.x, self.y = random.uniform(MIN_X+56, MAX_X-56), random.uniform(MIN_Y+56, MAX_Y-56)
        self.angle, self.speed = random.uniform(-math.pi, math.pi), random.uniform(0.28, 0.42)
        self.phase, self.turn_timer, self.life, self.eaten = random.uniform(0,6.28), random.uniform(60,140), 1800.0, False
        self.c_body, self.c_hi, self.c_out = random.choice(CAT_PALETTES)
    def update(self, dt60):
        if self.eaten: return False
        self.life -= dt60; self.phase += 0.14*dt60; self.turn_timer -= dt60
        if self.turn_timer <= 0: self.turn_timer = random.uniform(55,130); self.angle = norm_angle(self.angle + random.uniform(-1.1,1.1))
        self.angle = steer_inward(self.x, self.y, self.angle, margin=54.0, k=damp(0.18, dt60))
        spd = self.speed*(0.55+0.85*max(0.0, math.sin(self.phase)))
        self.x, self.y = clamp_x(self.x+math.cos(self.angle)*spd*dt60,24), clamp_y(self.y+math.sin(self.angle)*spd*dt60,24)
        return self.life > 0
    def draw_low(self, surf):
        ca, sa = math.cos(self.angle), math.sin(self.angle); nx, ny = -sa, ca
        for i in range(4, -1, -1):
            wob = math.sin(self.phase-i*0.85)*1.0; sx = int(self.x*_SI - ca*i*2.1 + nx*wob); sy = int(self.y*_SI - sa*i*2.1 + ny*wob); rad = 2 if i < 4 else 1
            pygame.draw.circle(surf, C_GROUND_SHADOW, (sx+1, sy+1), rad); pygame.draw.circle(surf, self.c_out, (sx, sy), rad+1)
            pygame.draw.circle(surf, self.c_body if i>0 else self.c_hi, (sx, sy), rad)
            if i < 3: safe_set_at(surf, sx, sy-1, self.c_hi)
            if i == 0: safe_set_at(surf, sx+ca, sy+sa, (24,18,22))

class ArmoredLadybug:
    def __init__(self, instant=False):
        self.land_x, self.land_y = random.uniform(MIN_X+90, MAX_X-90), random.uniform(MIN_Y+90, MAX_Y-90)
        self.speed, self.turn_timer, self.phase = random.uniform(0.68, 0.94), random.uniform(55, 145), random.uniform(0, 6.28)
        self.armor_hp, self.exposed_timer, self.clank_cd, self.alive = 2, 0.0, 0.0, True
        self.rx, self.ry, self.cat_eat_cd = 40.0, 34.0, random.uniform(14.0, 26.0)
        self.munch_timer, self.munch_col = 0.0, (154, 212, 96)
        self.wing_phase, self.fold_t, self.altitude = random.uniform(0.0, 6.28), 0.0, 0.0
        if instant:
            self.x, self.y, self.angle = self.land_x, self.land_y, random.uniform(-math.pi, math.pi)
            self.flight_state, self.flight_t, self.flight_dur = "ground", 1.0, 1.0
            self.start_x, self.start_y, self.curve_dir = self.x, self.y, 1.0
        else:
            edge = random.randint(0, 3)
            if edge == 0: self.start_x, self.start_y = MIN_X - 74.0, random.uniform(MIN_Y+40, MAX_Y-40)
            elif edge == 1: self.start_x, self.start_y = MAX_X + 74.0, random.uniform(MIN_Y+40, MAX_Y-40)
            elif edge == 2: self.start_x, self.start_y = random.uniform(MIN_X+40, MAX_X-40), MIN_Y - 74.0
            else: self.start_x, self.start_y = random.uniform(MIN_X+40, MAX_X-40), MAX_Y + 74.0
            self.x, self.y = self.start_x, self.start_y; self.angle = math.atan2(self.land_y - self.start_y, self.land_x - self.start_x)
            self.flight_state, self.flight_t, self.flight_dur, self.altitude = "flying", 0.0, random.uniform(1.35, 1.75), 1.0
            self.curve_dir = random.choice((-1.0, 1.0)) * random.uniform(28.0, 56.0); play_snd(snd_fly, 180)
    def get_hit_circles(self):
        if not self.alive or self.flight_state != "ground": return ()
        ck, sk = math.cos(self.angle), math.sin(self.angle)
        return ((self.x, self.y, 35.0), (self.x + ck*self.rx*0.82, self.y + sk*self.rx*0.82, 18.0))
    def hit_by_slam(self, is_magma=False):
        if not self.alive or self.armor_hp <= 0 or self.flight_state != "ground": return
        self.munch_timer = 0.0; self.armor_hp = max(0, self.armor_hp - (2 if is_magma else 1))
        if self.armor_hp == 1:
            play_snd(snd_crack); haptic(90, 180); emit_particles(self.x, self.y, (214,52,58), 12, 1.05); spawn_float_text(self.x, self.y-38, "CRACKED!", (248,196,98), 0.92, 42)
        else: self.shatter_shell()
    def shatter_shell(self):
        if not self.alive or self.flight_state != "ground": return
        self.armor_hp = 0; self.exposed_timer = 11.0; self.munch_timer = 0.0; play_snd(snd_crack); haptic(130, 220)
        emit_particles(self.x, self.y, (196,38,46), 20, 1.35); emit_particles(self.x, self.y, (242,208,128), 10, 0.95)
        spawn_float_text(self.x, self.y-40, "SHATTERED!", (250,222,108), 0.98, 46)
    def consume(self, player):
        if not self.alive or self.flight_state != "ground": return
        self.alive = False
        for _ in range(random.randint(2, 3)):
            ang, r = random.uniform(0, 6.28), random.uniform(18, 42); dna_pickups.append(DNAPickup(self.x + math.cos(ang)*r, self.y + math.sin(ang)*r))
        player.add_xp(50.0); player.add_heat(20.0); player.hp = min(player.max_hp, player.hp + 12.0)
        player.hunger = min(player.max_hunger, player.hunger + 360.0); player.add_frenzy(14.0)
        play_snd(snd_tear); play_snd(snd_chew); haptic(85, 190); spill_blood(self.x, self.y, (218,72,68), 16, 5.4)
        spawn_float_text(self.x, self.y-36, "+50 XP · +20 HEAT", (252,218,96), 0.98, 56)
    def update(self, dt60, cats_list=None):
        if not self.alive: return False
        dt_sec = dt60 / 60.0
        if self.flight_state == "flying":
            self.flight_t = min(1.0, self.flight_t + dt_sec/self.flight_dur); self.wing_phase += 52.0*dt_sec; t = self.flight_t; ez = t*(2.0-t)
            self.altitude = max(0.0, (1.0-t)**1.35); dx0, dy0 = self.land_x-self.start_x, self.land_y-self.start_y; ln = max(1.0, math.hypot(dx0, dy0))
            arc = math.sin(t*math.pi)*self.curve_dir; nx_p, ny_p = lerp(self.start_x, self.land_x, ez)+(-dy0/ln)*arc, lerp(self.start_y, self.land_y, ez)+(dx0/ln)*arc
            if math.hypot(nx_p-self.x, ny_p-self.y) > 0.2: self.angle = norm_angle(self.angle + norm_angle(math.atan2(ny_p-self.y, nx_p-self.x)-self.angle)*damp(0.28, dt60))
            self.x, self.y = nx_p, ny_p
            if random.random() < 0.08*dt60: play_snd(snd_fly, 280)
            if self.flight_t >= 1.0:
                self.x, self.y, self.altitude, self.flight_state, self.fold_t = self.land_x, self.land_y, 0.0, "folding", 0.0
                play_snd(snd_step, 100); emit_particles(self.x, self.y, (132,110,84), 8, 0.78)
            return True
        if self.flight_state == "folding":
            self.fold_t = min(1.0, self.fold_t + dt_sec/0.26); self.wing_phase += 24.0*dt_sec*(1.0-self.fold_t)
            if self.fold_t >= 1.0: self.flight_state = "ground"
            return True
        if self.clank_cd > 0: self.clank_cd = max(0.0, self.clank_cd-dt_sec)
        if self.cat_eat_cd > 0: self.cat_eat_cd = max(0.0, self.cat_eat_cd-dt_sec)
        self.phase += (0.24 if self.armor_hp > 0 else 0.55)*dt60
        if self.armor_hp == 0: self.exposed_timer -= dt_sec; return self.exposed_timer > 0
        if self.munch_timer > 0:
            self.munch_timer -= dt_sec; self.angle = norm_angle(self.angle + math.sin(self.phase*1.4)*0.04)
            if random.random() < 0.14*dt60: emit_particles(self.x+math.cos(self.angle)*self.rx, self.y+math.sin(self.angle)*self.rx, self.munch_col, 2, 0.55)
            return True
        spd = self.speed; chased_cat = None
        if self.cat_eat_cd <= 0 and cats_list:
            near = [c for c in cats_list if not c.eaten and math.hypot(c.x-self.x, c.y-self.y) < 195]
            if near:
                chased_cat = min(near, key=lambda c: math.hypot(c.x-self.x, c.y-self.y))
                self.angle = norm_angle(self.angle + norm_angle(math.atan2(chased_cat.y-self.y, chased_cat.x-self.x)-self.angle)*damp(0.14, dt60)); spd = self.speed*1.32
                if math.hypot(chased_cat.x-self.x, chased_cat.y-self.y) < 42:
                    chased_cat.eaten = True; self.munch_col = chased_cat.c_body; self.munch_timer = 1.5; self.cat_eat_cd = random.uniform(28.0, 34.0)
                    play_snd(snd_chew); emit_particles(chased_cat.x, chased_cat.y, chased_cat.c_body, 9, 0.7); return True
        if chased_cat is None:
            self.turn_timer -= dt60
            if self.turn_timer <= 0: self.turn_timer = random.uniform(55, 140); self.angle = norm_angle(self.angle + random.uniform(-1.15, 1.15))
        self.angle = steer_inward(self.x, self.y, self.angle, margin=86.0, k=damp(0.22, dt60))
        vx, vy = math.cos(self.angle)*spd, math.sin(self.angle)*spd; nx_p, ny_p = self.x+vx*dt60, self.y+vy*dt60; pad, bounced = 48.0, False
        if nx_p < MIN_X+pad: nx_p = MIN_X+pad; vx = abs(vx); bounced = True
        elif nx_p > MAX_X-pad: nx_p = MAX_X-pad; vx = -abs(vx); bounced = True
        if ny_p < MIN_Y+pad: ny_p = MIN_Y+pad; vy = abs(vy); bounced = True
        elif ny_p > MAX_Y-pad: ny_p = MAX_Y-pad; vy = -abs(vy); bounced = True
        if bounced: self.angle = norm_angle(math.atan2(vy, vx) + random.uniform(-0.35, 0.35))
        self.x, self.y = nx_p, ny_p; return True
    def _draw_flying_low(self, surf):
        a, ck, sk = self.angle, math.cos(self.angle), math.sin(self.angle); nx, ny = -sk, ck
        alt = self.altitude if self.flight_state == "flying" else 0.0; sc = 1.0+0.30*alt; open_f = 1.0 if self.flight_state == "flying" else (1.0-self.fold_t); sh_sc = max(0.55, 1.0-0.34*alt)
        pygame.draw.polygon(surf, C_GROUND_SHADOW, _pts(rot_oval_pts(self.x+8+alt*26, self.y+10+alt*38, self.rx*sh_sc, self.ry*sh_sc, a, n=10)))
        bx, by = self.x, self.y-40.0*alt; rx, ry = self.rx*sc, self.ry*sc
        ab_pts = _pts(rot_oval_pts(bx-ck*4*sc, by-sk*4*sc, rx*0.86, ry*0.76, a, n=10)); pygame.draw.polygon(surf,(28,22,32),ab_pts); pygame.draw.polygon(surf,(58,48,68),ab_pts,1)
        if open_f > 0.15:
            flap = math.sin(self.wing_phase)*0.34*open_f
            for side in (-1, 1):
                wa = a+side*(1.28*open_f+flap); wc, ws = math.cos(wa), math.sin(wa); wcx, wcy = bx+ck*6*sc+wc*(rx*0.72*open_f), by+sk*6*sc+ws*(rx*0.72*open_f)
                wp = _pts(rot_oval_pts(wcx, wcy, rx*0.74*open_f, ry*0.30*open_f, wa, n=8)); pygame.draw.polygon(surf,(132,134,152),wp); pygame.draw.polygon(surf,(66,62,82),wp,1)
                pygame.draw.line(surf,(206,208,224),_pt(bx+ck*6*sc,by+sk*6*sc),_pt(wcx+wc*rx*0.4*open_f,wcy+ws*rx*0.4*open_f),1)
        hx_h, hy_h = bx+ck*(rx*0.52), by+sk*(rx*0.52)
        for side in (-1, 1):
            ea = a+side*(0.68*open_f); ec, es = math.cos(ea), math.sin(ea); enx, eny = -es, ec
            ecx, ecy = hx_h-ec*(rx*0.56)+enx*(side*ry*0.36), hy_h-es*(rx*0.56)+eny*(side*ry*0.36)
            ep = _pts(rot_oval_pts(ecx, ecy, rx*0.72, ry*0.44, ea, n=10)); pygame.draw.polygon(surf,(176,32,42),ep); pygame.draw.polygon(surf,(20,14,24),ep,_lw(2.4))
            for so, sl in ((0.18,0.08),(-0.22,0.14)): pygame.draw.circle(surf,(20,14,24),_pt(ecx+ec*(rx*so)+enx*(side*ry*sl),ecy+es*(rx*so)+eny*(side*ry*sl)),max(1,_lr(4.8*sc)))
        hx, hy = bx+ck*(rx*0.82), by+sk*(rx*0.82); hp = _pts(rot_oval_pts(hx, hy, 14.5*sc, 19.5*sc, a, n=10)); pygame.draw.polygon(surf,(26,22,30),hp); pygame.draw.polygon(surf,(62,54,70),hp,1)
        for side in (-1, 1):
            px_w, py_w = _pt(hx+ck*3.5*sc+nx*side*9.0*sc, hy+sk*3.5*sc+ny*side*9.0*sc); pygame.draw.rect(surf,(238,232,220),(max(0,min(PW-2,px_w-1)),max(0,min(PH-2,py_w-1)),2,2))
    def draw_low(self, surf):
        if self.flight_state != "ground": self._draw_flying_low(surf); return
        a, ck, sk = self.angle, math.cos(self.angle), math.sin(self.angle); nx, ny = -sk, ck
        pygame.draw.polygon(surf, C_GROUND_SHADOW, _pts(rot_oval_pts(self.x+7, self.y+9, self.rx*1.05, self.ry*1.03, a, n=12)))
        for side in (-1, 1):
            for idx, (fx_o, fy_o) in enumerate(((15,22),(0,26),(-15,22))):
                wob = math.sin(self.phase+idx*1.9+side*1.5)*6.0; bx, by = self.x+ck*fx_o+nx*(side*fy_o*0.76), self.y+sk*fx_o+ny*(side*fy_o*0.76)
                tx, ty = self.x+ck*(fx_o+wob)+nx*(side*(fy_o+12.0)), self.y+sk*(fx_o+wob)+ny*(side*(fy_o+12.0))
                pygame.draw.line(surf,(22,16,24),_pt(bx,by),_pt(tx,ty),_lw(3.4)); pygame.draw.line(surf,(58,46,58),_pt(bx,by),_pt(tx,ty),1)
        if self.armor_hp == 0:
            bp = _pts(rot_oval_pts(self.x, self.y, self.rx*0.80, self.ry*0.78, a, n=12)); pygame.draw.polygon(surf,(226,188,108),bp); pygame.draw.polygon(surf,(132,74,38),bp,1)
            pygame.draw.polygon(surf,(252,232,168),_pts(rot_oval_pts(self.x-4,self.y-4,self.rx*0.42,self.ry*0.36,a,n=8)))
            if (pygame.time.get_ticks()//160)%2==0: pygame.draw.circle(surf,(252,234,128),_pt(self.x,self.y),_lr(self.rx*1.12),1)
            return
        hx, hy = self.x+ck*(self.rx*0.84), self.y+sk*(self.rx*0.84); hp = _pts(rot_oval_pts(hx,hy,15.0,20.0,a,n=10)); pygame.draw.polygon(surf,(26,22,30),hp); pygame.draw.polygon(surf,(62,54,70),hp,1)
        for side in (-1, 1):
            px_w, py_w = _pt(hx+ck*3.5+nx*side*9.5, hy+sk*3.5+ny*side*9.5); pygame.draw.rect(surf,(238,232,220),(max(0,min(PW-2,px_w-1)),max(0,min(PH-2,py_w-1)),2,2))
        outer = _pts(rot_oval_pts(self.x,self.y,self.rx,self.ry,a,n=14)); pygame.draw.polygon(surf,(124,20,30),outer)
        pygame.draw.polygon(surf,(186,36,44),_pts(rot_oval_pts(self.x-ck*2.5,self.y-sk*2.5,self.rx*0.84,self.ry*0.82,a,n=12)))
        pygame.draw.polygon(surf,(244,152,146),_pts(rot_oval_pts(self.x-5.5,self.y-7.5,self.rx*0.44,self.ry*0.32,a,n=10))); pygame.draw.polygon(surf,(20,14,24),outer,_lw(3.0))
        pygame.draw.line(surf,(22,14,24),_pt(self.x+ck*self.rx*0.74,self.y+sk*self.rx*0.74),_pt(self.x-ck*self.rx*0.92,self.y-sk*self.rx*0.92),_lw(2.6))
        for lx, ly, sr in ((10,13.5,6.0),(-8,17.0,6.6),(-21,9.0,5.2)):
            for side in (-1, 1): pygame.draw.circle(surf,(20,14,24),_pt(self.x+ck*lx+nx*(side*ly),self.y+sk*lx+ny*(side*ly)),max(2,_lr(sr)))
        gx, gy = _pt(self.x-7.0, self.y-9.0); pygame.draw.rect(surf,(254,240,234),(max(0,min(PW-2,gx)),max(0,min(PH-2,gy)),2,2))
        if self.armor_hp == 1:
            c0,c1,c2 = _pt(self.x+ck*7,self.y+sk*7), _pt(self.x-ck*9+nx*12,self.y-sk*9+ny*12), _pt(self.x-ck*24-nx*5,self.y-sk*24-ny*5)
            c3,c4 = _pt(self.x+ck*2-nx*19,self.y+sk*2-ny*19), _pt(self.x-ck*14+nx*21,self.y-sk*14+ny*21)
            pygame.draw.lines(surf,(22,14,20),False,[c3,c0,c1,c2],3); pygame.draw.lines(surf,(248,224,156),False,[c3,c0,c1,c2],1)
            pygame.draw.line(surf,(22,14,20),c1,c4,2); pygame.draw.line(surf,(248,224,156),c1,c4,1)

CENTIPEDE_PALETTES = [
    {"rim":(70,16,24),"dark":(115,28,36),"main":(182,48,52),"stripe":(142,34,42),"light":(230,98,96),"leg_b":(214,105,36),"leg_m":(242,162,56),"leg_t":(252,234,104),"ant1":(156,78,48),"ant2":(214,105,36),"ant3":(252,234,104),"hi":(242,162,56)},
    {"rim":(18,54,28),"dark":(28,96,48),"main":(48,158,78),"stripe":(36,124,62),"light":(134,234,142),"leg_b":(158,184,48),"leg_m":(204,226,82),"leg_t":(244,252,158),"ant1":(72,148,66),"ant2":(158,214,78),"ant3":(238,252,146),"hi":(134,234,142)},
    {"rim":(44,16,66),"dark":(84,32,122),"main":(136,56,184),"stripe":(104,40,148),"light":(208,136,244),"leg_b":(206,118,58),"leg_m":(238,168,86),"leg_t":(252,232,144),"ant1":(138,76,166),"ant2":(212,132,96),"ant3":(252,226,136),"hi":(208,136,244)},
    {"rim":(64,28,14),"dark":(118,56,22),"main":(186,98,38),"stripe":(148,74,28),"light":(246,186,92),"leg_b":(196,86,34),"leg_m":(236,144,54),"leg_t":(254,228,124),"ant1":(146,72,34),"ant2":(218,128,48),"ant3":(254,232,138),"hi":(246,186,92)},
    {"rim":(16,44,64),"dark":(28,82,114),"main":(48,132,174),"stripe":(36,104,142),"light":(134,224,248),"leg_b":(114,174,204),"leg_m":(168,218,238),"leg_t":(232,250,255),"ant1":(78,136,168),"ant2":(138,204,234),"ant3":(224,248,255),"hi":(134,224,248)},
    {"rim":(18,14,24),"dark":(38,32,48),"main":(62,52,74),"stripe":(46,38,56),"light":(148,128,162),"leg_b":(178,42,54),"leg_m":(226,74,78),"leg_t":(252,172,118),"ant1":(128,36,48),"ant2":(214,68,74),"ant3":(252,188,122),"hi":(226,74,78)},
]
last_centipede_pal_idx = -1

class Centipede:
    START_SEGS = 18; MAX_SEGS = 32
    def __init__(self, avoid_x=None, avoid_y=None):
        global last_centipede_pal_idx
        pidx = random.choice([i for i in range(len(CENTIPEDE_PALETTES)) if i != last_centipede_pal_idx]); last_centipede_pal_idx = pidx; self.pal = CENTIPEDE_PALETTES[pidx]
        for _ in range(12):
            sx, sy = random.uniform(MIN_X+95, MAX_X-95), random.uniform(MIN_Y+110, MAX_Y-95)
            if avoid_x is None or math.hypot(sx-avoid_x, sy-avoid_y) > 190: break
        ang = math.atan2(CAM_Y-sy, CAM_X-sx) + random.uniform(-0.85, 0.85)
        self.hole_x, self.hole_y, self.emerge_tremble, self.emerge_dist, self.hole_fade = sx, sy, 0.85, 0.0, 1.0
        self.x, self.y, self.angle, self.vx, self.vy, self.growth, self.base_spacing = float(sx), float(sy), float(ang), 0.0, 0.0, 1.0, 15.4
        self.segs = [{"x":sx,"y":sy,"angle":ang,"angular_vel":0.0,"phase":(i*0.55)%6.2832} for i in range(self.START_SEGS)]
        self.antennas = {-1:[ang,ang,ang], 1:[ang,ang,ang]}; self.alive, self.captured_by_player = True, False
        self.alive_time, self.time_acc, self.dust_timer, self.base_speed = 0.0, random.uniform(0,10.0), 0.0, 136.0
        self.wander_tx, self.wander_ty = self._pick_natural_waypoint(); self.wander_timer = random.uniform(2.5,5.2)
        self.scent_pause, self.scent_cd, self.tempo_mult, self.hunt_burst_timer, self.hunt_cd = 0.0, random.uniform(4.5,8.5), 1.0, 0.0, random.uniform(3.5,7.0)
        self.ant_eat_cd = self.eat_timer = 0.0; self.eat_ant_ref = None; self.eat_marks = set()
        self.coil_timer = 0.0; self.coil_cx, self.coil_cy, self.coil_dir = sx, sy, 1
        self.bolt_timer = 0.0; self.bolt_tx, self.bolt_ty, self.bite_cd = WIDTH//2, HEIGHT//2, 0.0; play_snd(snd_burrow, 160)
    @property
    def seg_spacing(self): return self.base_spacing * self.growth
    @property
    def visible_count(self): return 0 if self.emerge_tremble > 0 else min(len(self.segs), max(1, int(self.emerge_dist / max(4.0, self.seg_spacing)) + 1))
    def get_hit_circles(self):
        vn = self.visible_count
        return () if (vn <= 0 or not self.alive) else [(s["x"], s["y"], 14.0*self.growth) for s in self.segs[:vn:2]]
    def _pick_natural_waypoint(self):
        if random.random() < 0.65:
            side = random.randint(0, 3)
            if side == 0: return random.uniform(MIN_X+68, MIN_X+145), random.uniform(MIN_Y+85, MAX_Y-85)
            if side == 1: return random.uniform(MAX_X-145, MAX_X-68), random.uniform(MIN_Y+85, MAX_Y-85)
            if side == 2: return random.uniform(MIN_X+85, MAX_X-85), random.uniform(MIN_Y+75, MIN_Y+155)
            return random.uniform(MIN_X+85, MAX_X-85), random.uniform(MAX_Y-155, MAX_Y-75)
        return random.uniform(MIN_X+110, MAX_X-110), random.uniform(MIN_Y+110, MAX_Y-110)
    def release_eaten_ant(self):
        if self.eat_ant_ref is not None: self.eat_ant_ref.captured_by_centipede = False; self.eat_ant_ref.respawn(get_day_blend(play_time_ms) < 0.35); self.eat_ant_ref = None
        self.eat_timer = 0.0; self.eat_marks.clear()
    def trigger_slam_bolt(self, sx, sy):
        if self.captured_by_player or self.emerge_tremble > 0: return
        self.release_eaten_ant(); self.coil_timer = self.scent_pause = 0.0; cx_m, cy_m = (MIN_X+MAX_X)*0.5, (MIN_Y+MAX_Y)*0.5
        tx = random.uniform(cx_m+45, MAX_X-70) if sx < cx_m else random.uniform(MIN_X+70, cx_m-45)
        ty = random.uniform(cy_m+45, MAX_Y-70) if sy < cy_m else random.uniform(MIN_Y+70, cy_m-45)
        self.bolt_tx, self.bolt_ty, self.bolt_timer = clamp_x(tx,52), clamp_y(ty,52), 1.9
        self.angle = math.atan2(self.bolt_ty-self.y, self.bolt_tx-self.x); self.segs[0]["angle"] = self.angle
        emit_particles(self.x, self.y, self.pal["hi"], 12, 1.15); spawn_float_text(self.x, self.y-24, "SCATTERED!", self.pal["hi"], 0.88, 38)
    def kill_and_reward(self, player, via_leap=False):
        global dna_collected, next_centipede_timer
        if not self.alive: return
        self.release_eaten_ant(); self.alive = False; next_centipede_timer = random.uniform(35.0, 50.0)
        player.add_frenzy(30.0); player.hp = min(player.max_hp, player.hp+25.0); player.add_xp(45.0)
        dg = player.dna_bonus(10); dna_collected = min(100, dna_collected+dg); player.hunger = min(player.max_hunger, player.hunger+420.0)
        play_snd(snd_tear); play_snd(snd_frenzy); haptic(150, 230)
        for seg in self.segs[:max(1, self.visible_count):3]: spill_blood(seg["x"], seg["y"], self.pal["main"], 4, 4.8)
        spawn_float_text(self.x, self.y-34, "AMBUSH KILL!" if via_leap else "CENTIPEDE!", self.pal["hi"], 1.04, 52)
        spawn_float_text(self.x, self.y-12, f"+45 XP · +{dg} DNA · +30% FRZ", (142,242,168), 0.86, 56)
    def _grow_from_ant(self):
        self.growth = min(1.36, self.growth * 1.04)
        for _ in range(2):
            if len(self.segs) < self.MAX_SEGS:
                last = self.segs[-1]
                self.segs.append({"x":clamp_x(last["x"]-math.cos(last["angle"])*self.seg_spacing,14),"y":clamp_y(last["y"]-math.sin(last["angle"])*self.seg_spacing,14),"angle":last["angle"],"angular_vel":0.0,"phase":(last["phase"]+0.55)%6.2832})
        emit_particles(self.x, self.y, self.pal["hi"], 12, 1.0); spawn_float_text(self.x, self.y-24, "CENTIPEDE GREW!", self.pal["hi"], 0.86, 44)
    def _update_antennas(self, dt, cur_spd_l, scenting=False):
        head = self.segs[0]; sr = min(cur_spd_l/130.0, 1.0); tb = max(-0.55, min(0.55, head["angular_vel"]*0.08)); wmul = 2.2 if scenting else 1.0
        for side in (-1, 1):
            t0 = norm_angle(head["angle"] + side*(0.42+sr*0.35) + math.sin(self.time_acc*5.2*wmul+side*1.4)*(0.22*wmul-sr*0.08) - tb*0.5)
            self.antennas[side][0] = norm_angle(self.antennas[side][0] + norm_angle(t0 - self.antennas[side][0])*min(1.0, 14.0*dt))
            t1 = norm_angle(self.antennas[side][0] + side*0.22 + math.sin(self.time_acc*6.8*wmul+side)*0.16 - tb*0.7)
            self.antennas[side][1] = norm_angle(self.antennas[side][1] + norm_angle(t1 - self.antennas[side][1])*min(1.0, 10.0*dt))
            t2 = norm_angle(self.antennas[side][1] + side*0.25 + math.cos(self.time_acc*8.2*wmul+side)*0.20 - tb)
            self.antennas[side][2] = norm_angle(self.antennas[side][2] + norm_angle(t2 - self.antennas[side][2])*min(1.0, 7.5*dt))
    def update(self, dt60, player, ants_list, flies_list, cats_list, boss):
        if not self.alive: return False
        dt = max(0.001, min(0.05, dt60/60.0)); self.time_acc += dt; self.alive_time += dt
        if self.bite_cd > 0: self.bite_cd = max(0.0, self.bite_cd-dt)
        if self.ant_eat_cd > 0: self.ant_eat_cd = max(0.0, self.ant_eat_cd-dt)
        head = self.segs[0]
        if self.emerge_tremble > 0:
            self.emerge_tremble -= dt
            if random.random() < 0.45*dt60: emit_particles(self.hole_x+random.uniform(-10,10), self.hole_y+random.uniform(-8,8), (124,102,76), 1, 0.7)
            return True
        if self.visible_count >= len(self.segs) and self.hole_fade > 0: self.hole_fade = max(0.0, self.hole_fade - dt*0.7)
        if self.captured_by_player:
            self.release_eaten_ant(); self.coil_timer = 0.0
            for i, seg in enumerate(self.segs):
                seg["phase"] = (seg["phase"]+14.0*dt)%6.2832
                if i > 0: seg["x"] += math.sin(self.time_acc*26+i)*1.1; seg["y"] += math.cos(self.time_acc*24+i)*1.1
            self._update_antennas(dt, 45.0); return True
        head_p = player.segments[0]
        flee_boss = (boss is not None and boss.state != "captured" and math.hypot(self.x-boss.x, self.y-boss.y) < 250)
        flee_magma = (player.is_magma and not player.is_burrowed and mercy_timer <= 0 and math.hypot(self.x-head_p.x, self.y-head_p.y) < 280)
        if flee_boss or flee_magma:
            if self.eat_timer > 0: self.release_eaten_ant()
            self.coil_timer = self.scent_pause = 0.0
        if self.eat_timer > 0:
            self.eat_timer -= dt; head["angle"] = norm_angle(head["angle"]+math.sin(self.time_acc*26.0)*0.05); self.angle = head["angle"]
            if self.eat_ant_ref is not None:
                jx, jy = head["x"]+math.cos(head["angle"])*(17.0*self.growth), head["y"]+math.sin(head["angle"])*(17.0*self.growth)
                self.eat_ant_ref.x, self.eat_ant_ref.y = jx+random.uniform(-2,2), jy+random.uniform(-2,2)
                self.eat_ant_ref.angle = norm_angle(head["angle"]+math.pi+math.sin(self.time_acc*32)*0.35)
                for mk in (2.3, 1.5, 0.7):
                    if self.eat_timer <= mk and mk not in self.eat_marks: self.eat_marks.add(mk); spill_blood(jx,jy,self.eat_ant_ref.blood_col,6,3.6); play_snd(snd_chew if mk!=1.5 else snd_tear)
            for seg in self.segs: seg["phase"] = (seg["phase"]+3.2*dt)%6.2832
            self._update_antennas(dt, 18.0)
            if self.eat_timer <= 0:
                self.release_eaten_ant(); self.ant_eat_cd = 20.0; self._grow_from_ant()
                if random.random() < 0.50: self.coil_timer, self.coil_cx, self.coil_cy, self.coil_dir = 10.0, clamp_x(self.x,70), clamp_y(self.y,70), random.choice((-1,1))
            return True
        if self.coil_timer > 0:
            self.coil_timer = max(0.0, self.coil_timer-dt); sp = self.seg_spacing*0.92; arc_r = 15.0*self.growth; theta = self.time_acc*0.08*self.coil_dir; kc = min(1.0, 5.2*dt)
            for seg in self.segs:
                tx_c, ty_c = self.coil_cx+math.cos(theta)*arc_r, self.coil_cy+math.sin(theta)*arc_r; tang = norm_angle(theta-self.coil_dir*1.5708)
                seg["x"], seg["y"] = clamp_x(lerp(seg["x"],tx_c,kc),16), clamp_y(lerp(seg["y"],ty_c,kc),16)
                seg["angle"] = norm_angle(seg["angle"]+norm_angle(tang-seg["angle"])*kc); seg["angular_vel"] = 0.0; seg["phase"] = (seg["phase"]+dt)%6.2832
                theta += (sp/max(14.0, arc_r))*self.coil_dir; arc_r += sp*0.145
            self.x, self.y, self.angle = head["x"], head["y"], head["angle"]; self._update_antennas(dt, 6.0); return True
        if self.scent_pause > 0 and self.bolt_timer <= 0:
            self.scent_pause -= dt; head["angular_vel"] = math.sin(self.time_acc*4.0)*0.8
            for seg in self.segs: seg["phase"] = (seg["phase"]+1.4*dt)%6.2832
            self._update_antennas(dt, 10.0, True); return True
        spd = self.base_speed * self.tempo_mult; desired_angle = head["angle"]
        if self.bolt_timer > 0:
            self.bolt_timer = max(0.0, self.bolt_timer-dt); spd = 395.0; dx, dy = self.bolt_tx-self.x, self.bolt_ty-self.y
            if math.hypot(dx, dy) < 52: self.bolt_timer = 0.0
            else: desired_angle = math.atan2(dy, dx)
        elif flee_boss: desired_angle = math.atan2(self.y-boss.y, self.x-boss.x); spd = 235.0
        elif flee_magma: desired_angle = math.atan2(self.y-head_p.y, self.x-head_p.x)+math.sin(self.time_acc*4.5)*0.25; spd = 230.0
        else:
            prey = None
            if self.visible_count >= len(self.segs):
                if self.alive_time >= 30.0 and self.ant_eat_cd <= 0:
                    va = [a for a in ants_list if a.is_visible()]
                    if va:
                        ca = min(va, key=lambda a: math.hypot(a.x-self.x, a.y-self.y))
                        if math.hypot(ca.x-self.x, ca.y-self.y) < 250: prey = ("ant", ca)
                if prey is None:
                    if self.hunt_burst_timer > 0:
                        self.hunt_burst_timer -= dt; cands = [("cat",c) for c in cats_list if not c.eaten and math.hypot(c.x-self.x,c.y-self.y)<210] + [("fly",fl) for fl in flies_list if not fl.caught and math.hypot(fl.x-self.x,fl.y-self.y)<185]
                        if cands: prey = min(cands, key=lambda it: math.hypot(it[1].x-self.x, it[1].y-self.y))
                    else:
                        self.hunt_cd -= dt
                        if self.hunt_cd <= 0:
                            if random.random() < 0.65: self.hunt_burst_timer = random.uniform(3.0, 5.5)
                            self.hunt_cd = random.uniform(4.5, 9.0)
            if prey is not None:
                kind, obj = prey; desired_angle = math.atan2(obj.y-self.y, obj.x-self.x); spd = 178.0 if kind=="ant" else 160.0
                if math.hypot(obj.x-self.x, obj.y-self.y) < 26.0*self.growth:
                    if kind == "cat": obj.eaten = True; emit_particles(obj.x,obj.y,obj.c_body,8,0.7); play_snd(snd_chew); self.hunt_burst_timer = 0.0
                    elif kind == "fly": obj.caught = True; emit_particles(obj.x,obj.y,obj.color,6,0.6); play_snd(snd_fly); self.hunt_burst_timer = 0.0
                    elif kind == "ant":
                        obj.drop_heavy(); obj.captured_by_centipede = True; self.eat_ant_ref, self.eat_timer = obj, 3.0; self.eat_marks.clear()
                        play_snd(snd_catch); spill_blood(obj.x,obj.y,obj.blood_col,7,3.8); return True
            else:
                self.wander_timer -= dt; self.scent_cd -= dt
                if self.scent_cd <= 0 and self.visible_count >= len(self.segs): self.scent_pause = random.uniform(0.8,1.6); self.scent_cd = random.uniform(5.5,10.5); self.tempo_mult = random.choice((0.78,1.0,1.22))
                if self.wander_timer <= 0 or math.hypot(self.wander_tx-self.x, self.wander_ty-self.y) < 58: self.wander_tx, self.wander_ty = self._pick_natural_waypoint(); self.wander_timer = random.uniform(2.8,5.5); self.tempo_mult = random.choice((0.82,1.0,1.18))
                desired_angle = math.atan2(self.wander_ty-self.y, self.wander_tx-self.x)
        desired_angle = steer_inward(self.x, self.y, desired_angle, margin=68.0, k=0.45); prev_h = head["angle"]; diff = norm_angle(desired_angle-head["angle"])
        mt = (10.5 if self.bolt_timer>0 else 6.0)*dt; head["angle"] = norm_angle(head["angle"]+max(-mt, min(mt, diff*9.5*dt)))
        wob = math.sin(self.time_acc*9.5)*0.055*min(spd/150.0, 1.0); self.vx, self.vy = math.cos(head["angle"]+wob)*spd, math.sin(head["angle"]+wob)*spd
        ox, oy = head["x"], head["y"]; head["x"], head["y"] = clamp_x(head["x"]+self.vx*dt,24), clamp_y(head["y"]+self.vy*dt,24)
        self.emerge_dist += math.hypot(head["x"]-ox, head["y"]-oy); self.x, self.y, self.angle = head["x"], head["y"], head["angle"]
        head["angular_vel"] = norm_angle(head["angle"]-prev_h)/max(dt, 0.001); cur_spd_l = math.hypot(self.vx, self.vy)*_SI; sp = self.seg_spacing; vis_n = self.visible_count
        for i in range(1, len(self.segs)):
            prev, curr = self.segs[i-1], self.segs[i]; old_a = curr["angle"]
            if i >= vis_n: curr["x"], curr["y"], curr["angle"] = self.hole_x, self.hole_y, prev["angle"]; continue
            sdx, sdy = prev["x"]-curr["x"], prev["y"]-curr["y"]
            if math.hypot(sdx, sdy) > 0.001:
                fa = math.atan2(sdy, sdx); bd = clamp(norm_angle(fa-prev["angle"]), -0.42, 0.42); curr["angle"] = norm_angle(prev["angle"]+bd)
                curr["x"], curr["y"] = clamp_x(prev["x"]-math.cos(curr["angle"])*sp,14), clamp_y(prev["y"]-math.sin(curr["angle"])*sp,14)
            curr["angular_vel"] = norm_angle(curr["angle"]-old_a)/max(dt, 0.001); curr["phase"] = (curr["phase"]+((cur_spd_l*0.11)+min(abs(curr["angular_vel"])*0.8,4.0))*dt)%6.2832
        self._update_antennas(dt, cur_spd_l); self.dust_timer += dt
        if cur_spd_l > 20.0 and self.dust_timer > 0.09 and vis_n >= len(self.segs):
            self.dust_timer = 0.0; tail = self.segs[-1]; particles.append([clamp_x(tail["x"]+random.uniform(-5,5)), clamp_y(tail["y"]+random.uniform(-5,5)), random.uniform(-0.4,0.4), random.uniform(-0.4,0.4), 15.0, 15.0, (76,68,86)])
        return True
    def draw_low(self, surf):
        if self.hole_fade > 0.02:
            hp = _pt(self.hole_x, self.hole_y); hr = max(2, int(round(_lr(16)*self.hole_fade)))
            pygame.draw.ellipse(surf,(84,66,48),(hp[0]-hr-1,hp[1]-max(1,int(hr*0.7))-1,(hr+1)*2,max(2,int((hr+1)*1.4))))
            pygame.draw.ellipse(surf,(18,12,20),(hp[0]-hr,hp[1]-max(1,int(hr*0.65)),hr*2,max(2,int(hr*1.3))))
        vis_n = self.visible_count
        if vis_n <= 0: return
        p, n, sc, tucked = self.pal, len(self.segs), (0.78*self.growth)*(3.0/float(PX)), (0.45 if self.coil_timer>0 else 1.0)
        def px_c(col, x, y, r): pygame.draw.circle(surf, col, (int(round(x)), int(round(y))), max(1, int(round(r))))
        def px_l(col, p1, p2, w=1): pygame.draw.line(surf, col, (int(round(p1[0])),int(round(p1[1]))), (int(round(p2[0])),int(round(p2[1]))), w)
        for i in range(vis_n-1, -1, -1):
            seg = self.segs[i]; sx, sy, ang = seg["x"]*_SI, seg["y"]*_SI, seg["angle"]
            rad = (5.2 if i<=1 else (max(3.0, 6.2-(i-(n-5))*0.9) if i>=n-4 else 6.2))*sc
            if i > 0:
                lc = norm_angle(self.segs[i-1]["angle"]-ang)
                for side in (-1, 1):
                    ts = max(0.25, min(1.35, 1.0+lc*side*0.65)); lp = seg["phase"]+(0.0 if side==-1 else math.pi); sw = math.sin(lp)*0.52*ts*tucked
                    fa = ang+math.pi*0.52*side+sw; fl = (rad+(3.6+(0.7 if math.cos(lp)>0 else 0.0))*sc)*(0.78 if self.coil_timer>0 else 1.0)
                    kx, ky = sx+math.cos(fa)*fl, sy+math.sin(fa)*fl; ta = fa+0.40*side-sw*0.30; ax, ay = kx+math.cos(ta)*4.6*sc*tucked, ky+math.sin(ta)*4.6*sc*tucked
                    px_l(C_GROUND_SHADOW,(sx,sy+2),(kx,ky+2)); px_l(p["leg_b"],(sx,sy),(kx,ky)); px_l(p["leg_m"],(kx,ky),(ax,ay)); px_l(p["leg_t"],(ax,ay),(ax+math.cos(ta+0.26*side)*2.5*sc*tucked,ay+math.sin(ta+0.26*side)*2.5*sc*tucked))
            if i == n-1:
                for side in (-1, 1):
                    ca = ang+math.pi+0.32*side+math.sin(self.time_acc*4.5+side)*0.12; cx1, cy1 = sx+math.cos(ca)*6.5*sc, sy+math.sin(ca)*6.5*sc
                    px_l(p["ant1"],(sx,sy),(cx1,cy1)); px_l(p["ant2"],(cx1,cy1),(cx1+math.cos(ca+side*0.2)*5.5*sc,cy1+math.sin(ca+side*0.2)*5.5*sc))
            px_c(C_GROUND_SHADOW,sx,sy+2,rad+1); px_c(p["rim"],sx,sy,rad+1); px_c(p["dark"],sx,sy+2,rad+1); px_c(p["main"],sx,sy,rad)
            if i>0 and i%2==0: px_c(p["stripe"],sx,sy,max(1,rad-2))
            px_c(p["light"],sx-math.cos(ang)*1.2*sc,sy-math.sin(ang)*1.2*sc-1,max(1,rad-3))
            if i == 0:
                if self.eat_timer > 0 and self.eat_ant_ref is not None:
                    ea = self.eat_ant_ref; ep = ea.p; ex, ey, ea_a, es = ea.x, ea.y, ea.angle, ea.s
                    pygame.draw.polygon(surf,ep["zadak"],_pts(rot_oval_pts(ex-math.cos(ea_a)*14*es,ey-math.sin(ea_a)*14*es,14*es,9*es,ea_a,ep["zadak_vrh"],8)))
                    pygame.draw.polygon(surf,ep["prsa"],_pts(rot_oval_pts(ex,ey,10*es,5.5*es,ea_a,n=6))); pygame.draw.polygon(surf,ep["glava"],_pts(rot_oval_pts(ex+math.cos(ea_a)*13*es,ey+math.sin(ea_a)*13*es,7.5*es,6*es,ea_a,n=6)))
                jspd, jamp = (22.0, 0.22) if self.eat_timer > 0 else (9.0, 0.08)
                for side in (-1, 1):
                    ja = ang+0.35*side+math.sin(self.time_acc*jspd)*jamp; px_l(p["leg_t"],(sx,sy),(sx+math.cos(ja)*7.2*sc,sy+math.sin(ja)*7.2*sc))
                    a0, a1, a2 = self.antennas[side]; p0 = (sx+math.cos(ang+side*0.3)*3.2*sc, sy+math.sin(ang+side*0.3)*3.2*sc)
                    p1 = (p0[0]+math.cos(a0)*6.0*sc, p0[1]+math.sin(a0)*6.0*sc); p2 = (p1[0]+math.cos(a1)*5.4*sc, p1[1]+math.sin(a1)*5.4*sc)
                    px_l(p["ant1"],p0,p1); px_l(p["ant2"],p1,p2); px_l(p["ant3"],p2,(p2[0]+math.cos(a2)*4.8*sc,p2[1]+math.sin(a2)*4.8*sc))
                    ea_e = ang+0.72*side; safe_set_at(surf, sx+math.cos(ea_e)*4.0*sc, sy+math.sin(ea_e)*4.0*sc, (255,255,255))

class ScarabBall:
    def __init__(self, x, y, is_gold=False):
        self.x, self.y, self.is_gold, self.radius = clamp_x(x,28), clamp_y(y,28), is_gold, 20.0
        self.spin_phase, self.carriers, self.target_hill, self.life, self.cur_speed = random.uniform(0,6.28), [], None, 2600.0, 0.0
        self.spots = [(random.uniform(0,6.28), random.uniform(0.22,0.72), random.randint(2,4)) for _ in range(7)]; self.pick_target_hill()
    def pick_target_hill(self):
        inc = [h for h in anthills if not h.active or h.needs_repair]; pool = inc if inc else ([h for h in anthills if h.active] or anthills)
        self.target_hill = min(pool, key=lambda h: math.hypot(h.x-self.x, h.y-self.y))
    def release_all_carriers(self):
        for a in list(self.carriers):
            if a.carrying_ball is self: a.carrying_ball = None
        self.carriers.clear()
    def attach_carrier(self, ant):
        if ant in self.carriers or len(self.carriers) >= 2: return False
        ant.drop_heavy(); self.carriers.append(ant); ant.carrying_ball = self
        if self.target_hill is None: self.pick_target_hill()
        return True
    def update(self, active_ants, dt60=1.0):
        self.life -= dt60; self.cur_speed = 0.0; valid = []
        for a in self.carriers:
            ok = (a in active_ants and a.is_visible() and not a.is_fleeing and a.paralyzed_timer<=0 and a.carrying_ball is self and math.hypot(a.x-self.x, a.y-self.y)<84.0)
            if ok and a not in valid and len(valid)<2: valid.append(a)
            elif a.carrying_ball is self: a.carrying_ball = None
        self.carriers = valid
        if self.target_hill is None: self.pick_target_hill()
        elif self.target_hill.active and not self.target_hill.needs_repair:
            inc = [h for h in anthills if not h.active or h.needs_repair]
            if inc: self.target_hill = min(inc, key=lambda h: math.hypot(h.x-self.x, h.y-self.y))
        if self.carriers and self.target_hill:
            dx, dy = self.target_hill.x-self.x, self.target_hill.y-self.y; d = math.hypot(dx, dy)
            if d < 32.0:
                val = 8 if self.is_gold else 4
                if not self.target_hill.active or self.target_hill.needs_repair:
                    for _ in range(val): self.target_hill.add_grain()
                elif is_queen_feeding_active(): add_queen_ritual(val)
                if self.is_gold:
                    emit_particles(self.target_hill.x,self.target_hill.y,UI_GOLD,26,1.35); shockwaves.append([self.target_hill.x,self.target_hill.y,6.0,96.0,UI_GOLD])
                    spawn_float_text(self.target_hill.x,self.target_hill.y-28,"+8 GOLDEN GRAINS!",UI_GOLD,1.02,58)
                else:
                    emit_particles(self.target_hill.x,self.target_hill.y,(196,152,74),10,0.65); spawn_float_text(self.target_hill.x,self.target_hill.y-24,"+4 GRAINS!",(244,210,114),0.92,48)
                self.release_all_carriers(); return False
            spd = 0.44 if len(self.carriers)==1 else 1.28; self.cur_speed = spd
            self.x, self.y = clamp_x(self.x+dx/d*spd*dt60,26), clamp_y(self.y+dy/d*spd*dt60,26); self.spin_phase += spd*0.14*dt60
        if self.is_gold and random.random()<0.18*dt60: emit_particles(self.x+random.uniform(-14,14),self.y+random.uniform(-14,14),UI_GOLD,1,0.3)
        if self.life <= 0: self.release_all_carriers(); return False
        return True
    def draw_low(self, surf):
        cx, cy = _pt(self.x, self.y); r = _lr(self.radius); pygame.draw.ellipse(surf, C_GROUND_SHADOW, (cx-r+2, cy-int(r*0.55)+3, r*2+2, int(r*1.45)))
        co, cd, cm, ch, csp = ((78,52,14),(168,120,26),(234,192,58),(254,244,168),(138,94,20)) if self.is_gold else ((28,20,22),(76,56,38),(108,82,54),(146,114,76),(54,38,26))
        pygame.draw.circle(surf,co,(cx,cy),r+1); pygame.draw.circle(surf,cd,(cx,cy),r); pygame.draw.circle(surf,cm,(cx-1,cy-1),max(1,int(r*0.82))); pygame.draw.circle(surf,ch,(cx-max(1,r//3),cy-max(1,r//3)),max(1,int(r*0.34)))
        for sa, rf, sz in self.spots: ang = sa+self.spin_phase; pygame.draw.rect(surf,csp,(cx+int(math.cos(ang)*r*rf),cy+int(math.sin(ang)*r*rf),max(1,sz//PX),max(1,sz//PX)))
        if len(self.carriers)==1: pygame.draw.circle(surf, UI_GOLD if self.is_gold else (226,186,102), (cx,cy), _lr(self.radius+9+math.sin(self.spin_phase*3)*3), 1)

class ScarabRoller:
    def __init__(self):
        self.is_gold = (random.random()<0.07); self.rx, self.ry, self.ball_rad = 36.0, 26.0, 20.0; edge = random.randint(0,3)
        if edge==0: self.x,self.y,tx,ty = MIN_X-42.0,random.uniform(MIN_Y+95,MAX_Y-95),random.uniform(MIN_X+160,MAX_X-110),random.uniform(MIN_Y+95,MAX_Y-95)
        elif edge==1: self.x,self.y,tx,ty = MAX_X+42.0,random.uniform(MIN_Y+95,MAX_Y-95),random.uniform(MIN_X+110,MAX_X-160),random.uniform(MIN_Y+95,MAX_Y-95)
        elif edge==2: self.x,self.y,tx,ty = random.uniform(MIN_X+95,MAX_X-95),MIN_Y-42.0,random.uniform(MIN_X+95,MAX_X-95),random.uniform(MIN_Y+160,MAX_Y-110)
        else: self.x,self.y,tx,ty = random.uniform(MIN_X+95,MAX_X-95),MAX_Y+42.0,random.uniform(MIN_X+95,MAX_X-95),random.uniform(MIN_Y+110,MAX_Y-160)
        self.move_ang = math.atan2(ty-self.y, tx-self.x); self.body_ang = norm_angle(self.move_ang+math.pi)
        self.dest_x, self.dest_y, self.state, self.entered_arena = tx, ty, "rolling", False
        self.protect_timer, self.claim_roll_cd, self.phase, self.ball_spin = 10.0, 0.6, 0.0, 0.0
        self.ball_spots = [(random.uniform(0,6.28), random.uniform(0.22,0.72), random.randint(2,4)) for _ in range(7)]
        self.bump_cd, self.leave_ang, self.roam_timer = 0.0, self.move_ang, 45.0
        if self.is_gold: play_snd(snd_queen); spawn_float_text(clamp_x(self.x,70), clamp_y(self.y,40), "★ GOLDEN SCARAB!", UI_GOLD, 1.02, 68)
    def get_hit_circles(self):
        ck, sk = math.cos(self.body_ang), math.sin(self.body_ang); return ((self.x,self.y,32.0),(self.x+ck*26.0,self.y+sk*26.0,14.0))
    def get_ball_pos(self): off = self.rx+self.ball_rad-4.0; return self.x+math.cos(self.move_ang)*off, self.y+math.sin(self.move_ang)*off
    def release_ball_to_ants(self, first_ant):
        bx, by = self.get_ball_pos(); ball = ScarabBall(bx, by, is_gold=self.is_gold); ball.spots, ball.spin_phase = list(self.ball_spots), self.ball_spin
        ball.attach_carrier(first_ant); scarab_balls.append(ball); self.state = "leaving"; a = random.uniform(-math.pi, math.pi)
        self.leave_ang = math.atan2(((MIN_Y-70) if math.sin(a)<0 else (MAX_Y+70))-self.y, ((MIN_X-70) if math.cos(a)<0 else (MAX_X+70))-self.x)
    def update(self, dt60, ants_list, player):
        dt_sec = dt60/60.0
        if self.bump_cd > 0: self.bump_cd = max(0.0, self.bump_cd-dt_sec)
        if not player.is_burrowed and player.leap_state != "leaping" and player.cocoon_timer <= 0 and mercy_timer <= 0:
            if circles_overlap(player.get_body_circles(), self.get_hit_circles()):
                hp = player.segments[0]; dxp, dyp = hp.x-self.x, hp.y-self.y; dp = max(0.1, math.hypot(dxp, dyp))
                player.nudge_head((dxp/dp)*8.0, (dyp/dp)*8.0)
                if self.bump_cd <= 0: self.bump_cd = 0.65; play_snd(snd_clank); emit_particles((hp.x+self.x)*0.5,(hp.y+self.y)*0.5,UI_GOLD if self.is_gold else (218,192,148),5,0.7)
        if self.state == "rolling":
            spd = 0.78; self.phase += 0.16*dt60; self.ball_spin += spd*0.12*dt60; dx, dy = self.dest_x-self.x, self.dest_y-self.y
            if math.hypot(dx, dy) < 42: self.dest_x, self.dest_y = random.uniform(MIN_X+110,MAX_X-110), random.uniform(MIN_Y+110,MAX_Y-110)
            else: self.move_ang = norm_angle(self.move_ang + norm_angle(math.atan2(dy,dx)-self.move_ang)*damp(0.06,dt60))
            self.body_ang = norm_angle(self.move_ang+math.pi); self.x += math.cos(self.move_ang)*spd*dt60; self.y += math.sin(self.move_ang)*spd*dt60
            if self.entered_arena: self.x, self.y = clamp_x(self.x,38), clamp_y(self.y,38); self.protect_timer = max(0.0, self.protect_timer-dt_sec); self.roam_timer -= dt_sec
            elif (MIN_X+44 <= self.x <= MAX_X-44) and (MIN_Y+44 <= self.y <= MAX_Y-44): self.entered_arena = True
            if self.is_gold and random.random()<0.22*dt60: emit_particles(self.x+random.uniform(-24,24),self.y+random.uniform(-18,18),UI_GOLD,1,0.35)
            if self.entered_arena and self.protect_timer <= 0:
                self.claim_roll_cd -= dt_sec
                if self.claim_roll_cd <= 0:
                    self.claim_roll_cd = 0.55
                    free = [a for a in ants_list if a.is_visible() and not a.is_fleeing and a.paralyzed_timer<=0 and not a.has_sand and not a.has_residue and a.carrying_nugget is None and a.carrying_ball is None and a.seeking_scarab is None and a.enrage_timer<=0]
                    if free and random.random()<0.65: random.choice(free).seeking_scarab = self
                bx, by = self.get_ball_pos()
                for a in ants_list:
                    if a.seeking_scarab is self and a.is_visible() and math.hypot(a.x-bx, a.y-by) < 36:
                        for o in ants_list:
                            if o.seeking_scarab is self: o.seeking_scarab = None
                        self.release_ball_to_ants(a); return True
                if self.roam_timer <= 0: bx, by = self.get_ball_pos(); scarab_balls.append(ScarabBall(bx,by,is_gold=self.is_gold)); self.state = "leaving"; self.leave_ang = norm_angle(self.body_ang)
            return True
        self.phase += 0.14*dt60; self.body_ang = norm_angle(self.body_ang+norm_angle(self.leave_ang-self.body_ang)*damp(0.10,dt60))
        self.x += math.cos(self.body_ang)*1.15*dt60; self.y += math.sin(self.body_ang)*1.15*dt60
        return not (self.x<MIN_X-75 or self.x>MAX_X+75 or self.y<MIN_Y-75 or self.y>MAX_Y+75)
    def draw_low(self, surf):
        a, ck, sk = self.body_ang, math.cos(self.body_ang), math.sin(self.body_ang); nx, ny = -sk, ck
        if self.state == "rolling":
            bx, by = self.get_ball_pos(); bcx, bcy = _pt(bx, by); br = _lr(self.ball_rad)
            pygame.draw.ellipse(surf, C_GROUND_SHADOW, (bcx-br+2, bcy-int(br*0.55)+3, br*2+2, int(br*1.45)))
            co, cd, cm, ch, csp = ((78,52,14),(168,120,26),(234,192,58),(254,244,168),(138,94,20)) if self.is_gold else ((28,20,22),(76,56,38),(108,82,54),(146,114,76),(54,38,26))
            pygame.draw.circle(surf,co,(bcx,bcy),br+1); pygame.draw.circle(surf,cd,(bcx,bcy),br); pygame.draw.circle(surf,cm,(bcx-1,bcy-1),max(1,int(br*0.82))); pygame.draw.circle(surf,ch,(bcx-max(1,br//3),bcy-max(1,br//3)),max(1,int(br*0.34)))
            for sa, rf, sz in self.ball_spots: ang = sa+self.ball_spin; pygame.draw.rect(surf,csp,(bcx+int(math.cos(ang)*br*rf),bcy+int(math.sin(ang)*br*rf),max(1,sz//PX),max(1,sz//PX)))
        pygame.draw.polygon(surf, C_GROUND_SHADOW, _pts(rot_oval_pts(self.x+6,self.y+8,self.rx*1.04,self.ry*1.04,a,n=12)))
        co, cb, cm, ch, cs, cl = ((74,48,12),(166,118,24),(224,178,44),(248,224,104),(254,248,198),(142,98,22)) if self.is_gold else ((20,14,22),(62,36,28),(102,58,38),(154,96,58),(224,172,116),(48,30,24))
        for side in (-1, 1):
            for idx, (fx_o, fy_o) in enumerate(((16,18),(0,22),(-18,17))):
                wob = math.sin(self.phase+idx*1.8+side*1.6)*5.0; hx, hy = self.x+ck*fx_o+nx*(side*fy_o*0.85), self.y+sk*fx_o+ny*(side*fy_o*0.85)
                if self.state=="rolling" and idx==2: bxb, byb = self.get_ball_pos(); tx, ty = lerp(hx,bxb+nx*side*13,0.85)+ck*wob*0.5, lerp(hy,byb+ny*side*13,0.85)+sk*wob*0.5
                else: tx, ty = self.x+ck*(fx_o+wob)+nx*(side*(fy_o+14)), self.y+sk*(fx_o+wob)+ny*(side*(fy_o+14))
                mx, my = (hx+tx)*0.5+nx*side*4, (hy+ty)*0.5+ny*side*4; pygame.draw.lines(surf,co,False,[_pt(hx,hy),_pt(mx,my),_pt(tx,ty)],_lw(6)); pygame.draw.lines(surf,cl,False,[_pt(hx,hy),_pt(mx,my),_pt(tx,ty)],_lw(3))
        ex, ey = self.x-ck*6, self.y-sk*6; op = _pts(rot_oval_pts(ex,ey,self.rx*0.84,self.ry*0.96,a,n=12))
        pygame.draw.polygon(surf,cb,op); pygame.draw.polygon(surf,cm,_pts(rot_oval_pts(ex-ck*1.5,ey-sk*1.5,self.rx*0.68,self.ry*0.78,a,n=10)))
        pygame.draw.polygon(surf,ch,_pts(rot_oval_pts(ex-3,ey-4,self.rx*0.38,self.ry*0.32,a,n=8))); pygame.draw.polygon(surf,co,op,1)
        pygame.draw.line(surf,co,_pt(ex+ck*self.rx*0.72,ey+sk*self.rx*0.72),_pt(ex-ck*self.rx*0.80,ey-sk*self.rx*0.80),1)
        prp = _pts(rot_oval_pts(self.x+ck*16,self.y+sk*16,15,21,a,n=10)); pygame.draw.polygon(surf,cm,prp); pygame.draw.polygon(surf,co,prp,1)
        hdx, hdy = self.x+ck*29, self.y+sk*29; hdp = _pts(rot_oval_pts(hdx,hdy,9.5,12,a,n=8)); pygame.draw.polygon(surf,cb,hdp); pygame.draw.polygon(surf,co,hdp,1)
        for side in (-1, 1):
            h0, h1, h2 = _pt(hdx+ck*4+nx*side*6,hdy+sk*4+ny*side*6), _pt(hdx+ck*15+nx*side*9,hdy+sk*15+ny*side*9), _pt(hdx+ck*21+nx*side*3,hdy+sk*21+ny*side*3)
            pygame.draw.lines(surf,co,False,[h0,h1,h2],_lw(4)); pygame.draw.lines(surf,ch,False,[h0,h1,h2],_lw(2))
        sp = _pt(ex-5, ey-6); pygame.draw.rect(surf,cs,(max(0,min(PW-2,sp[0])),max(0,min(PH-2,sp[1])),2,1))

class DNAPickup:
    def __init__(self, x, y): self.x, self.y, self.life, self.pulse = clamp_x(x,15), clamp_y(y,15), 720.0, random.uniform(0,6.28)
    def update(self, dt60=1.0): self.pulse += 0.08*dt60; self.life -= dt60; return self.life > 0
    def draw_low(self, surf):
        ix, iy = _pt(self.x, self.y); pygame.draw.ellipse(surf, C_GROUND_SHADOW, (ix-3, iy+3, 6, 2))
        blit_pixel_icon(surf, "dna_0" if (int(self.pulse*1.6)%2==0) else "dna_1", ix, iy+int(math.sin(self.pulse*1.5)), scale=1, center=True)

class BigNugget:
    def __init__(self, x, y):
        self.x, self.y, self.radius, self.life, self.carriers, self.target_hill, self.pulse, self.cur_speed = clamp_x(x,60), clamp_y(y,60), 12.0, 1400.0, [], None, random.uniform(0,6.28), 0.0
    def release_all_carriers(self):
        for a in list(self.carriers):
            if a.carrying_nugget is self: a.carrying_nugget = None
        self.carriers.clear()
    def attach_carrier(self, ant):
        if ant in self.carriers or len(self.carriers) >= 2: return False
        ant.drop_heavy(); self.carriers.append(ant); ant.carrying_nugget = self; return True
    def update(self, active_ants, dt60=1.0):
        self.life -= dt60; self.pulse += 0.06*dt60; self.cur_speed = 0.0; valid = []
        for a in self.carriers:
            ok = (a in active_ants and a.is_visible() and not a.is_fleeing and a.paralyzed_timer<=0 and a.carrying_nugget is self and math.hypot(a.x-self.x,a.y-self.y)<62.0)
            if ok and a not in valid and len(valid)<2: valid.append(a)
            elif a.carrying_nugget is self: a.carrying_nugget = None
        self.carriers = valid; feeding = is_queen_feeding_active()
        if self.target_hill and not feeding and self.target_hill.active and not self.target_hill.needs_repair:
            inc = [h for h in anthills if not h.active or h.needs_repair]; self.target_hill = min(inc, key=lambda h: math.hypot(h.x-self.x,h.y-self.y)) if inc else None
        if self.carriers and self.target_hill is None:
            inc = [h for h in anthills if not h.active or h.needs_repair]
            self.target_hill = min(inc, key=lambda h: math.hypot(h.x-self.x,h.y-self.y)) if inc else (min(anthills, key=lambda h: math.hypot(h.x-self.x,h.y-self.y)) if feeding else None)
        if self.carriers and self.target_hill:
            dx, dy = self.target_hill.x-self.x, self.target_hill.y-self.y; d = math.hypot(dx, dy)
            if d < 28:
                if feeding and self.target_hill.active and not self.target_hill.needs_repair: add_queen_ritual(3); emit_particles(self.target_hill.x,self.target_hill.y,(196,152,74),6,0.5)
                else:
                    for _ in range(3): self.target_hill.add_grain()
                    spawn_float_text(self.target_hill.x,self.target_hill.y-22,"+3 GRAINS!",(244,210,114),0.9)
                self.release_all_carriers(); return False
            spd = 0.30 if len(self.carriers)==1 else 1.15; self.cur_speed = spd; self.x, self.y = clamp_x(self.x+dx/d*spd*dt60,24), clamp_y(self.y+dy/d*spd*dt60,24)
        if self.life <= 0: self.release_all_carriers(); return False
        return True
    def draw_low(self, surf):
        ix, iy = _pt(self.x, self.y); pygame.draw.ellipse(surf, C_GROUND_SHADOW, (ix-3, iy+2, 8, 3)); blit_pixel_icon(surf, "nugget", ix, iy, scale=1, center=True)
        if len(self.carriers)==1: pygame.draw.circle(surf, (226,186,102), (ix, iy), _lr(16+math.sin(self.pulse)*4), 1)

class ParticleDot:
    def __init__(self, x, y, vx, vy, color, size, life, molten=False):
        self.x, self.y, self.vx, self.vy, self.color, self.size, self.life, self.max_life, self.molten = x, y, vx, vy, color, size, float(life), float(life), molten
    def update(self, dt60=1.0):
        if abs(self.vx)>0.08 or abs(self.vy)>0.08: self.x, self.y = clamp_x(self.x+self.vx*dt60), clamp_y(self.y+self.vy*dt60); dr = 0.84**dt60; self.vx *= dr; self.vy *= dr
        self.life -= dt60; return self.life > 0
    def draw_low(self, surf):
        f = max(0.0, min(1.0, self.life/(40.0 if not self.molten else self.max_life))); ix, iy = _pt(self.x, self.y)
        if self.molten:
            r = _lr(self.size*f); pygame.draw.rect(surf,(int(240*f),int(84*f),int(34*f)),(ix-r,iy-r,r*2,r*2)); pygame.draw.rect(surf,(int(252*f),int(218*f),int(96*f)),(ix-r//2,iy-r//2,max(1,r),max(1,r)))
        else:
            sz = _lr(self.size*(0.8+0.2*f)); pygame.draw.rect(surf,(int(self.color[0]*f),int(self.color[1]*f),int(self.color[2]*f)),(ix-sz//2,iy-sz//2,sz,sz))

# ==================== 2:FIS CRACKED CRUST EFFECT ====================
class GroundCrackEffect:
    def __init__(self, x, y, max_radius=145, is_magma=False, is_royal=False, is_red=False, ang=0.0):
        self.lx, self.ly = clamp_x(x,15)*_SI, clamp_y(y,15)*_SI; self.rad = max(18.0, max_radius*_SI*0.78)
        self.is_magma, self.is_royal, self.is_red = is_magma, is_royal, is_red; self.duration = self.timer = 260.0
        rng = random.Random(random.randint(1, 999999))
        self.core_shape = [rng.uniform(0.78, 1.24) for _ in range(12)]; self.inner_shape = [rng.uniform(0.80, 1.20) for _ in range(10)]
        self.branches, self.micro_cracks, self.chips = [], [], []; n_br = rng.randint(7, 9)
        for i in range(n_br):
            ba = ang + i*(math.tau/n_br) + rng.uniform(-0.28, 0.28); bl = self.rad*rng.uniform(0.82, 1.26)
            cx, cy = self.lx+math.cos(ba)*self.rad*0.12, self.ly+math.sin(ba)*self.rad*0.12; segs = []
            for s in range(5):
                a = ba + rng.uniform(-0.44, 0.44); sl_ = bl*(0.25-s*0.025)
                nx, ny = clamp(cx+math.cos(a)*sl_,3,PW-3), clamp(cy+math.sin(a)*sl_*0.88,3,PH-3); segs.append((cx,cy,nx,ny,3 if s==0 else (2 if s<=2 else 1)))
                if s in (1,2) and rng.random()<0.72:
                    sa = a+rng.choice((-1,1))*rng.uniform(0.45,0.98); sl2 = bl*rng.uniform(0.20,0.34)
                    mx, my = clamp(nx+math.cos(sa)*sl2*0.55,3,PW-3), clamp(ny+math.sin(sa)*sl2*0.55*0.88,3,PH-3)
                    ex, ey = clamp(mx+math.cos(sa+rng.uniform(-0.4,0.4))*sl2*0.55,3,PW-3), clamp(my+math.sin(sa+rng.uniform(-0.4,0.4))*sl2*0.55*0.88,3,PH-3)
                    segs.append((nx,ny,mx,my,2 if s==1 else 1)); self.micro_cracks.append((mx,my,ex,ey))
                elif s==3 and rng.random()<0.60:
                    ma = a+rng.choice((-1,1))*rng.uniform(0.35,0.85); ml = bl*rng.uniform(0.12,0.22); self.micro_cracks.append((nx,ny,clamp(nx+math.cos(ma)*ml,3,PW-3),clamp(ny+math.sin(ma)*ml*0.88,3,PH-3)))
                if s<=3 and rng.random()<0.75:
                    oa = a+rng.choice((-1,1))*1.57; od = rng.uniform(2.5,6.5); self.chips.append((clamp(nx+math.cos(oa)*od,3,PW-3),clamp(ny+math.sin(oa)*od,3,PH-3),rng.choice((1,2,2,3)),rng.choice((1,1,2)),rng.random()))
                cx, cy = nx, ny
            self.branches.append(segs)
    def update(self, dt60=1.0):
        self.timer -= dt60
        if self.is_magma and random.random()<0.16*dt60: emit_magma_embers(self.lx*PX+random.uniform(-24,24), self.ly*PX+random.uniform(-24,24), 1)
        return self.timer > 0
    def _c(self, rgb, f, st): return mix_rgb(tint_rgb(TERR_MID, st), tint_rgb(rgb, st), f)
    def _ov(self, cx, cy, rx, ry, facs): n = len(facs); return [(int(round(cx+math.cos(i*math.tau/n)*rx*f)),int(round(cy+math.sin(i*math.tau/n)*ry*f))) for i,f in enumerate(facs)]
    def draw_low(self, surf, soil_tint=DAY_TINT):
        f = clamp(self.timer / 110.0, 0.0, 1.0)
        ca, cp, cd, cw, cs, ch, cc = (self._c(x,f,soil_tint) for x in (TERR_ABYSS,TERR_PIT,TERR_DEEP,TERR_WARM,TERR_SAND,TERR_HI,TERR_CREST))
        r, ry = self.rad, self.rad*0.84
        pygame.draw.polygon(surf,cw,self._ov(self.lx-0.6,self.ly-0.8,r*0.46,ry*0.46,self.core_shape)); pygame.draw.polygon(surf,cd,self._ov(self.lx,self.ly,r*0.36,ry*0.36,self.core_shape))
        pygame.draw.polygon(surf,ca,self._ov(self.lx,self.ly,r*0.24,ry*0.24,self.inner_shape)); pygame.draw.polygon(surf,cp,self._ov(self.lx+1.0,self.ly+1.2,r*0.16,ry*0.16,self.inner_shape))
        for x1,y1,x2,y2 in self.micro_cracks: pygame.draw.line(surf,cs,(int(x1+1),int(y1+1)),(int(x2+1),int(y2+1)),1); pygame.draw.line(surf,cd,(int(x1),int(y1)),(int(x2),int(y2)),1)
        for br in self.branches:
            for x1,y1,x2,y2,th in br:
                pygame.draw.line(surf,cc if th>=2 else ch,(int(x1+1),int(y1+1)),(int(x2+1),int(y2+1)),th); pygame.draw.line(surf,ca,(int(x1),int(y1)),(int(x2),int(y2)),th+1)
                if self.is_magma and th>=2: pygame.draw.line(surf,(int(248*f),int(124*f),int(38*f)),(int(x1),int(y1)),(int(x2),int(y2)),1)
                elif self.is_red and th>=2: pygame.draw.line(surf,(int(232*f),int(66*f),int(76*f)),(int(x1),int(y1)),(int(x2),int(y2)),1)
                elif self.is_royal and th>=3: pygame.draw.line(surf,(int(228*f),int(186*f),int(64*f)),(int(x1),int(y1)),(int(x2),int(y2)),1)
                else: pygame.draw.line(surf,cp,(int(x1),int(y1)),(int(x2),int(y2)),1)
        for cx,cy,w_,h_,rnd in self.chips:
            ix, iy = int(round(cx)), int(round(cy)); pygame.draw.rect(surf,ca,(ix+1,iy+1,w_,h_)); pygame.draw.rect(surf,cd if rnd<0.28 else cw,(ix,iy,w_,h_))
            if w_>=2: safe_set_at(surf,ix,iy,cc)
        if self.is_magma: pygame.draw.circle(surf,(int(252*f),int(152*f),int(44*f)),(int(self.lx),int(self.ly)),2); safe_set_at(surf,self.lx,self.ly,(int(255*f),int(232*f),int(108*f)))

# ==================== UPGRADED CANOPY LEAF OMEN (EMPEROR MANTIS SUMMON) ====================
class CanopyLeafOmen:
    LEAF_PALS = (
        ((38, 108, 46), (86, 198, 84), (168, 246, 134)),
        ((46, 126, 52), (108, 218, 96), (192, 252, 152)),
        ((32, 88, 42),  (74, 174, 78), (146, 232, 118)),
    )
    def __init__(self, dur=21.0):
        self.timer = float(dur); self.vortex_t = 0.0; self.vortex_active = False
        self.vortex_x, self.vortex_y = CAM_X, CAM_Y; self.snd_cd = 0.4; self.leaves = []
        for i in range(28): self._spawn_leaf(start_anywhere=(i < 16), special=(i in (0, 1)))
        play_snd(snd_leaf, 250)
    def _spawn_leaf(self, start_anywhere=False, special=False):
        bx0, by0 = _pt(MIN_X + 16, MIN_Y + 8); bx1, by1 = _pt(MAX_X - 16, MAX_Y - 16)
        lx = random.uniform(bx0, bx1); ly = random.uniform(by0, by1 - 24) if start_anywhere else (by0 - random.uniform(4, 24))
        pal = ((58, 24, 34), (112, 232, 116), (242, 74, 88)) if special else random.choice(self.LEAF_PALS)
        self.leaves.append({
            "x": lx, "y": ly, "z": random.uniform(16.0, 34.0) if not start_anywhere else random.uniform(6.0, 30.0),
            "vy": random.uniform(16.0, 28.0) * (0.85 if special else 1.0),
            "sway_a": random.uniform(0, 6.28), "sway_spd": random.uniform(2.6, 4.4),
            "sway_amp": random.uniform(12.0, 24.0), "ang": random.uniform(0, 6.28),
            "spin": random.uniform(-2.6, 2.6), "sz": random.uniform(5.2, 7.6) if not special else 8.8,
            "pal": pal, "special": special, "landed": 0.0,
        })
    def trigger_vortex(self, wx, wy):
        if self.vortex_active: return
        self.vortex_active = True; self.vortex_t = 1.35
        self.vortex_x, self.vortex_y = clamp_x(wx, 75), clamp_y(wy, 75)
        play_snd(snd_mantis_snik); play_snd(snd_mantis_flutter); add_shake(14); haptic(180, 220)
        shockwaves.append([self.vortex_x, self.vortex_y, 8.0, 210.0, (102, 224, 118)])
    def update(self, dt, is_clear_day):
        self.snd_cd -= dt
        if self.snd_cd <= 0: self.snd_cd = random.uniform(1.1, 2.1); play_snd(snd_leaf, 400)
        if self.vortex_active:
            self.vortex_t -= dt; vxl, vyl = self.vortex_x * _SI, self.vortex_y * _SI
            for lf in self.leaves:
                dx, dy = vxl - lf["x"], vyl - lf["y"]; d = max(2.0, math.hypot(dx, dy)); ang_v = math.atan2(dy, dx) + 1.05
                lf["x"] += (math.cos(ang_v)*145.0 + (dx/d)*75.0)*dt; lf["y"] += (math.sin(ang_v)*145.0 + (dy/d)*75.0)*dt
                lf["z"] = lerp(lf["z"], 26.0, dt*3.0); lf["ang"] += 11.0*dt
            return "SPAWN_MANTIS" if self.vortex_t <= 0.0 else "ACTIVE"
        self.timer -= dt
        if not is_clear_day: self.timer = min(self.timer, 1.5)
        by1 = (MAX_Y - 10) * _SI; bx0, bx1 = (MIN_X + 8) * _SI, (MAX_X - 8) * _SI
        for lf in self.leaves:
            if lf["landed"] > 0:
                lf["landed"] -= dt
                if lf["landed"] <= 0 and self.timer > 2.2:
                    lf["x"] = random.uniform(bx0 + 6, bx1 - 6); lf["y"] = (MIN_Y * _SI) - random.uniform(4, 16); lf["z"] = random.uniform(18.0, 34.0)
            else:
                lf["sway_a"] += lf["sway_spd"]*dt; lf["ang"] += lf["spin"]*dt
                lf["x"] = clamp(lf["x"] + math.cos(lf["sway_a"])*lf["sway_amp"]*dt, bx0, bx1)
                lf["y"] += lf["vy"]*dt; lf["z"] = max(0.0, lf["z"] - dt*5.2)
                if lf["z"] <= 0.1 or lf["y"] >= by1: lf["z"] = 0.0; lf["landed"] = random.uniform(0.9, 1.8)
        return "DONE" if self.timer <= 0.0 else "ACTIVE"
    def draw_low(self, surf):
        for lf in self.leaves:
            lx, ly, lz = lf["x"], lf["y"], lf["z"]; a = lf["ang"]; sz = lf["sz"]; ck, sk = math.cos(a), math.sin(a); nx, ny = -sk, ck
            draw_px_oval(surf, C_GROUND_SHADOW, lx + lz*0.25 + 1.5, ly + lz*0.30 + 2.0, sz*0.58, sz*0.28, a, 6)
            px, py = lx, ly - lz*0.65; cd, cm, ch = lf["pal"]; w_f = 0.44 + 0.14*abs(math.sin(lf["sway_a"]))
            pts = (ip((px+ck*sz, py+sk*sz)), ip((px+ck*sz*0.12+nx*sz*w_f, py+sk*sz*0.12+ny*sz*w_f)), ip((px-ck*sz*0.82, py-sk*sz*0.82)), ip((px+ck*sz*0.12-nx*sz*w_f, py+sk*sz*0.12-ny*sz*w_f)))
            pygame.draw.polygon(surf, (16, 22, 16), pts, 2); pygame.draw.polygon(surf, cd, pts)
            inner = (ip((px+ck*sz*0.72, py+sk*sz*0.72)), ip((px+ck*sz*0.08+nx*sz*w_f*0.66, py+sk*sz*0.08+ny*sz*w_f*0.66)), ip((px-ck*sz*0.56, py-sk*sz*0.56)), ip((px+ck*sz*0.08-nx*sz*w_f*0.66, py+sk*sz*0.08-ny*sz*w_f*0.66)))
            pygame.draw.polygon(surf, cm, inner); pygame.draw.line(surf, ch, ip((px-ck*sz*0.65, py-sk*sz*0.65)), ip((px+ck*sz*0.75, py+sk*sz*0.75)), 1)
            pygame.draw.line(surf, (44, 72, 36), ip((px-ck*sz*0.82, py-sk*sz*0.82)), ip((px-ck*(sz*1.12), py-sk*(sz*1.12))), 1)
            if lf["special"] and game_settings["lighting"]: stamp_glow_low(surf, px, py, 14, (112, 232, 118), 0.24)

# ==================== UPGRADED SCOUT WASP OMEN (FAST RGB SHADOW, ZERO SRCALPHA!) ====================
class ScoutWasp:
    def __init__(self):
        side = random.choice((-1, 1))
        self.x = (MIN_X - 36.0) if side == -1 else (MAX_X + 36.0)
        self.y = random.uniform(MIN_Y + 95, MAX_Y - 110); self.z = 78.0
        self.angle = 0.0 if side == -1 else math.pi; self.life = 25.0; self.time_acc = 0.0; self.wing_ph = 0.0
        self.wp_x = clamp_x(CAM_X + random.uniform(-160, 160), 90); self.wp_y = clamp_y(CAM_Y + random.uniform(-160, 160), 95)
        self.hover_t = 0.0; self.buzz_cd = 0.5; self.dodge_cd = 0.0; self.downed = False; self.alarm_t = 0.0
        self._sh_ck = (1, 0, 1); self._sh_buf = pygame.Surface((120, 96)).convert(); self._sh_buf.set_colorkey(self._sh_ck); self._sh_buf.set_alpha(118)
        play_snd(snd_vespa_buzz, 200)
    def hit_by_leap(self):
        if self.downed: return False
        self.downed = True; self.z = 0.0; self.alarm_t = 1.65
        play_snd(snd_vespa_swarm); play_snd(snd_crack); add_shake(16); haptic(210, 235)
        emit_particles(self.x, self.y, (248, 198, 56), 24, 1.45); shockwaves.append([self.x, self.y, 6.0, 220.0, (248, 196, 52)])
        spawn_float_text(self.x, self.y - 38, "SCOUT DOWNED!", (252, 206, 68), 1.06, 52); return True
    def update(self, dt, player):
        self.time_acc += dt; self.wing_ph += dt * (64.0 if not self.downed else 14.0)
        if self.downed:
            self.alarm_t -= dt
            if random.random() < 0.45*(dt*60): emit_particles(self.x+random.uniform(-12,12), self.y+random.uniform(-10,10), (248,198,62), 1, 0.7)
            return "SPAWN_VESPA" if self.alarm_t <= 0.0 else "ACTIVE"
        self.life -= dt; self.buzz_cd -= dt; self.dodge_cd = max(0.0, self.dodge_cd - dt)
        if self.buzz_cd <= 0: self.buzz_cd = random.uniform(1.6, 2.8); play_snd(snd_vespa_buzz, 500)
        if self.life <= 0.0:
            self.x += math.cos(self.angle)*320.0*dt; self.y += math.sin(self.angle)*320.0*dt
            return "DONE" if (self.x<MIN_X-70 or self.x>MAX_X+70 or self.y<MIN_Y-70 or self.y>MAX_Y+70) else "ACTIVE"
        head = player.segments[0]; dp = math.hypot(head.x - self.x, head.y - self.y)
        if not player.is_burrowed and dp < 120.0 and self.dodge_cd <= 0:
            self.dodge_cd = 0.85; away = math.atan2(self.y - head.y, self.x - head.x) + random.uniform(-0.5, 0.5)
            self.wp_x, self.wp_y = clamp_x(self.x+math.cos(away)*185, 85), clamp_y(self.y+math.sin(away)*185, 95); self.hover_t = 0.0
        if self.hover_t > 0:
            self.hover_t -= dt; self.z = 74.0 + math.sin(self.time_acc*7.5)*6.0; self.angle = norm_angle(self.angle + math.sin(self.time_acc*3.8)*1.1*dt)
        else:
            dx, dy = self.wp_x - self.x, self.wp_y - self.y
            if math.hypot(dx, dy) < 36.0: self.hover_t = random.uniform(1.1, 2.0); self.wp_x, self.wp_y = random.uniform(MIN_X+90, MAX_X-90), random.uniform(MIN_Y+95, MAX_Y-95)
            else:
                self.angle = norm_angle(self.angle + norm_angle(math.atan2(dy, dx) - self.angle)*min(1.0, dt*6.5))
                spd = 148.0 if dp > 120 else 210.0; self.x = clamp_x(self.x+math.cos(self.angle)*spd*dt, 42); self.y = clamp_y(self.y+math.sin(self.angle)*spd*dt, 42)
                self.z = 78.0 + math.sin(self.time_acc*6.0)*7.0
        return "ACTIVE"
    def draw_low(self, surf):
        lx, ly, lz = self.x*_SI, self.y*_SI, self.z*_SI; a = self.angle; ck, sk = math.cos(a), math.sin(a)
        draw_px_oval(surf, C_GROUND_SHADOW, lx + lz*0.30, ly + lz*0.25 + 3.0, 7.5, 4.5, a, 8)
        if not self.downed:
            pulse_r = 12 + int(math.sin(self.time_acc*8.0)*2); pygame.draw.circle(surf, (238,192,58), (int(lx), int(ly+2)), pulse_r, 1)
            for k in range(3): pygame.draw.rect(surf, (238,192,58), (int(lx), int(lerp(ly-lz*0.65+4, ly+2, k/3.0)), 1, 2))
        else:
            prog = 1.0 - clamp(self.alarm_t/1.65, 0.0, 1.0)
            fly_y = int(lerp(-40.0, PH+40.0, prog)); fly_x = int(PW*0.5 + math.sin(prog*3.14)*18.0)
            self._sh_buf.fill(self._sh_ck)
            draw_px_oval(self._sh_buf, (10,6,12), 60, 48, 22, 40, 0.0, 10)
            draw_px_oval(self._sh_buf, (10,6,12), 30, 42, 28, 12, -0.25, 8)
            draw_px_oval(self._sh_buf, (10,6,12), 90, 42, 28, 12, 0.25, 8)
            surf.blit(self._sh_buf, (fly_x - 60, fly_y - 48))
        bx, by = proj25(lx, ly, lz); stroke = math.sin(self.wing_ph)
        for sd in (-1, 1):
            wa = a + sd*(1.55 + stroke*0.48); draw_px_oval(surf, (242,224,174), bx+math.cos(wa)*7.2, by+math.sin(wa)*7.2, 6.8, 2.2, wa, 8)
            pygame.draw.line(surf, (124,88,42), ip((bx,by)), ip((bx+math.cos(wa)*11.5, by+math.sin(wa)*11.5)), 1)
        ax, ay = bx - ck*5.2, by - sk*5.2
        draw_px_oval(surf,(18,12,14),ax,ay,5.4,3.6,a,8); draw_px_oval(surf,(248,194,46),ax,ay,4.4,2.8,a,8); draw_px_oval(surf,(22,16,18),ax-ck*1.4,ay-sk*1.4,1.5,2.8,a,6)
        draw_px_oval(surf,(18,12,14),bx,by,3.8,3.0,a,8); draw_px_oval(surf,(46,32,26),bx,by,2.8,2.2,a,8)
        hx, hy = bx + ck*4.4, by + sk*4.4; draw_px_oval(surf,(228,134,28),hx,hy,2.8,3.0,a,8)
        safe_px(surf,hx+ck*1.2-sk*1.5,hy+sk*1.2+ck*1.5,(255,58,36)); safe_px(surf,hx+ck*1.2+sk*1.5,hy+sk*1.2-ck*1.5,(255,58,36))
        if not self.downed and game_settings["lighting"]: stamp_glow_low(surf, bx, by, 14, (248,196,56), 0.24)

# ==================== 2.5D WEATHER SYSTEM (KIŠA & PJEŠČANA OLUJA KOJE STVARNO PADAJU NA TLO!) ====================
class WeatherSystem:
    def __init__(self):
        self.mode = "CLEAR"; self.timer = 0.0; self.check_cd = random.uniform(22.0, 42.0)
        self.amb_cd = random.uniform(1.8, 3.6); self.drop_snd_cd = 0.3; self.thunder_cd = random.uniform(9.0, 18.0)
        self.drops, self.ripples, self.splashes = [], [], []
        self.sand_grains, self.sand_drifts, self.gusts, self.sand_puffs = [], [], [], []
    def set_weather(self, mode, dur=28.0):
        self.mode = mode; self.timer = float(dur) if mode != "CLEAR" else 0.0
        self.drops.clear(); self.ripples.clear(); self.splashes.clear()
        self.sand_grains.clear(); self.sand_drifts.clear(); self.gusts.clear(); self.sand_puffs.clear()
        bx0, by0 = _pt(MIN_X, MIN_Y); bx1, by1 = _pt(MAX_X, MAX_Y)
        if mode == "RAIN":
            # Svaka kap ima točku udara na tlu (land_x, land_y) i visinu (z)!
            for i in range(44):
                layer = 1 if i < 20 else 0  # 1 = bliže, 0 = dalje
                lx, ly = random.uniform(bx0 + 4, bx1 - 4), random.uniform(by0 + 10, by1 - 4)
                self.drops.append([lx, ly, random.uniform(0.0, 42.0), random.uniform(105, 145) if layer else random.uniform(76, 102), layer])
        elif mode == "SAND":
            # Zrnca pijeska koja koso padaju sa sjenom na tlu i odskaču pri udaru (saltation!)
            for _ in range(36):
                gx, gy = random.uniform(bx0, bx1), random.uniform(by0 + 6, by1 - 4)
                self.sand_grains.append([gx, gy, random.uniform(0.0, 26.0), random.uniform(78, 128), random.uniform(-24, -46), random.uniform(16, 30), random.randint(0, 1)])
            # Niski pješčani nanosi koji kližu uz površinu dina
            for _ in range(16):
                self.sand_drifts.append([random.uniform(bx0, bx1), random.uniform(by0 + 10, by1 - 4), random.uniform(62, 105), random.randint(7, 14), random.uniform(0, 6.28)])
            # Brzi gornji naleti vjetra
            for _ in range(14):
                self.gusts.append([random.uniform(bx0, bx1), random.uniform(by0, by1), random.uniform(140, 215), random.randint(8, 15)])
    def update(self, dt, is_night, day_blend, player):
        bx0, by0 = _pt(MIN_X, MIN_Y); bx1, by1 = _pt(MAX_X, MAX_Y)
        if self.mode == "CLEAR":
            self.check_cd -= dt
            if self.check_cd <= 0:
                self.check_cd = random.uniform(26.0, 46.0); r = random.random()
                if is_night:
                    if r < 0.38: self.set_weather("RAIN", random.uniform(22.0, 32.0))
                elif day_blend > 0.65:
                    if r < 0.15: self.set_weather("SAND", random.uniform(20.0, 28.0))
                    elif r < 0.25: self.set_weather("RAIN", random.uniform(20.0, 28.0))
                elif r < 0.14: self.set_weather("RAIN", random.uniform(20.0, 28.0))
        else:
            self.timer -= dt
            if self.mode == "SAND" and day_blend < 0.50: self.timer = min(self.timer, 2.0)
            if self.timer <= 0: self.set_weather("CLEAR", 0.0); self.check_cd = random.uniform(32.0, 56.0)
        if self.mode == "RAIN":
            for d in self.drops:
                d[2] -= d[3] * dt  # pad visine z prema tlu
                if d[2] <= 0.0:
                    if len(self.ripples) < 24:
                        self.ripples.append([d[0], d[1], 1.2, random.uniform(4.8, 7.2) if d[4] else random.uniform(3.2, 4.8)])
                    if d[4] and len(self.splashes) < 18:
                        self.splashes.append([d[0], d[1], 0.22])
                    d[0] = random.uniform(bx0 + 4, bx1 - 4); d[1] = random.uniform(by0 + 10, by1 - 4)
                    d[2] = random.uniform(36.0, 52.0)
            self.ripples = [[rp[0], rp[1], rp[2] + 13.5*dt, rp[3]] for rp in self.ripples if rp[2] < rp[3]]
            self.splashes = [[sp[0], sp[1], sp[2] - dt] for sp in self.splashes if sp[2] - dt > 0]
            if player.is_magma and not player.is_burrowed and random.random() < 0.45*(dt*60):
                rs = random.choice(player.spine); particles.append([rs["x"]*PX+random.uniform(-12,12), rs["y"]*PX+random.uniform(-10,10), random.uniform(-0.4,0.4), random.uniform(-1.8,-0.7), 18.0, 18.0, (226,234,240)])
        elif self.mode == "SAND":
            for g in self.sand_grains:
                g[0] += g[3]*dt; g[1] += g[3]*0.18*dt; g[4] -= 138.0*dt; g[2] += g[4]*dt
                if g[2] <= 0.0:
                    g[2] = 0.0
                    if g[6] == 0:
                        # Prvi udar u tlo -> nizak odskok + mali puf prašine!
                        g[6] = 1; g[4] = random.uniform(22.0, 34.0)
                        if len(self.sand_puffs) < 18: self.sand_puffs.append([g[0], g[1], 0.24])
                    else:
                        g[6] = 0; g[0] = random.uniform(bx0 - 16, bx1 - 12); g[1] = random.uniform(by0 + 8, by1 - 4)
                        g[2] = random.uniform(22.0, 34.0); g[4] = random.uniform(-24, -42)
                if g[0] > bx1 + 8 or g[1] > by1 + 6:
                    g[6] = 0; g[0] = bx0 - random.uniform(2, 16); g[1] = random.uniform(by0 + 8, by1 - 4); g[2] = random.uniform(18.0, 32.0); g[4] = random.uniform(-20, -38)
            self.sand_puffs = [[pf[0], pf[1], pf[2] - dt] for pf in self.sand_puffs if pf[2] - dt > 0]
            for dr in self.sand_drifts:
                dr[4] += dt * 7.5; dr[0] += dr[2]*dt; dr[1] += dr[2]*0.16*dt
                if dr[0] > bx1 + 10 or dr[1] > by1 + 6: dr[0] = bx0 - random.uniform(4, 18); dr[1] = random.uniform(by0 + 10, by1 - 4)
            for gs in self.gusts:
                gs[0] += gs[2]*dt; gs[1] += gs[2]*0.22*dt
                if gs[0] > bx1 + 12 or gs[1] > by1 + 8: gs[0] = bx0 - random.uniform(4, 20); gs[1] = random.uniform(by0 - 8, by1)
        # Nova bogata atmosfera zvuka!
        self.amb_cd -= dt
        if self.amb_cd <= 0:
            if self.mode == "RAIN": play_snd(snd_amb_rain, 820); self.amb_cd = random.uniform(0.85, 1.08)
            elif self.mode == "SAND": play_snd(snd_amb_wind, 760); self.amb_cd = random.uniform(0.75, 1.15)
            elif is_night: play_snd(snd_amb_cricket, 950); self.amb_cd = random.uniform(2.4, 4.8)
            else: play_snd(snd_amb_sand, 1400); self.amb_cd = random.uniform(3.2, 6.2)
        if self.mode == "RAIN":
            self.drop_snd_cd -= dt
            if self.drop_snd_cd <= 0: play_snd(snd_amb_rain_drop, 120); self.drop_snd_cd = random.uniform(0.18, 0.44)
            if is_night:
                self.thunder_cd -= dt
                if self.thunder_cd <= 0: play_snd(snd_amb_thunder, 4000); self.thunder_cd = random.uniform(14.0, 26.0)
    def draw_low(self, surf):
        if self.mode == "RAIN":
            # 1. Eliptični 2.5D valovi na pijesku (dvostruki prsten!)
            for rp in self.ripples:
                r = rp[2]; h = max(1, int(r * 0.56)); rx, ry = int(rp[0]), int(rp[1]); f = 1.0 - r / rp[3]
                c1 = (int(84 + 54*f), int(126 + 58*f), int(156 + 68*f))
                pygame.draw.ellipse(surf, c1, (rx - int(r), ry - h, max(2, int(r*2)), max(2, h*2)), 1)
                if r > 2.8:
                    r2 = int(r * 0.55); h2 = max(1, int(r2 * 0.56))
                    pygame.draw.ellipse(surf, (108, 152, 184), (rx - r2, ry - h2, max(2, r2*2), max(2, h2*2)), 1)
            # 2. V-odskok mikro kapljica pri udaru u tlo
            for sp in self.splashes:
                u = 1.0 - sp[2] / 0.22; sx, sy = int(sp[0]), int(sp[1]); dx = int(u * 3.8); dy = int(math.sin(u * math.pi) * 3.8)
                safe_px(surf, sx - dx, sy - dy, (194, 232, 252)); safe_px(surf, sx + dx, sy - dy, (194, 232, 252))
                if u < 0.5: safe_px(surf, sx, sy - dy - 1, (238, 248, 255))
            # 3. Kose 2.5D kapi koje stvarno putuju od vrha do svoje točke na tlu
            for d in self.drops:
                lx, ly, lz, _, layer = d
                dx_off = lz * 0.14; px = int(lx + dx_off); py = int(ly - lz * 0.72)
                ln = 5 if layer else 3
                pygame.draw.line(surf, (118, 168, 208) if layer else (86, 128, 162), (px, py - ln), (px, py), 1)
                if layer: safe_px(surf, px, py, (214, 242, 255))
        elif self.mode == "SAND":
            # 1. Pješčani nanosi koji kližu nisko uz površinu dina
            for dr in self.sand_drifts:
                x, y, _, ln, ph = dr; w = math.sin(ph) * 1.2
                pygame.draw.line(surf, (162, 126, 78), (int(x), int(y)), (int(x + ln), int(y + w)), 1)
                safe_px(surf, x + ln, y + w, (228, 194, 126))
            # 2. Mini pufovi prašine gdje zrnce udari u tlo
            for pf in self.sand_puffs:
                u = 1.0 - pf[2] / 0.24; px, py = int(pf[0]), int(pf[1])
                safe_px(surf, px - int(u*2), py - 1, (214, 178, 118)); safe_px(surf, px + int(u*3), py, (176, 138, 86))
            # 3. Padajuća i odskačuća zrnca pijeska sa sjenom na tlu!
            for g in self.sand_grains:
                gx, gy, gz = g[0], g[1], g[2]
                safe_px(surf, gx + 1, gy + 1, (68, 52, 38))
                safe_px(surf, gx, gy - gz * 0.55, (238, 206, 136) if gz > 6.0 else (206, 168, 106))
            # 4. Brzi gornji naleti oluje
            for gs in self.gusts:
                pygame.draw.line(surf, (198, 164, 108), (int(gs[0]), int(gs[1])), (int(gs[0] + gs[3]), int(gs[1] + 2)), 1)

dna_collected = 45
dna_pickups, big_nuggets, fireflies, caterpillars = [], [], [], []
ladybugs, centipedes, scarab_rollers, scarab_balls = [], [], [], []
silk_traps, spider_projectiles, mini_wasps, dust_clouds, enemy_projs = [], [], [], [], []
blood_drops, footprints = [], []
ground_cracks, shockwaves, alarm_rings, pheromone_trails = [], [], [], []
particles, boss_projectiles = [], []
screen_shake = flash_alpha = hitstop_timer = 0.0; flash_color = (240, 232, 214)
last_click_time = 0; DOUBLE_CLICK_THRESH = 280
active_boss = None; boss_schedule = [25, 45, 65, 85, 100]
boss_schedule_idx = bosses_defeated = 0
flies_eaten = slams_used = leaps_used = 0
queen_cooldown_sec = play_time_ms = autosave_timer = save_toast_timer = 0.0
autosave_needed = False; god_mode = False
game_state = "LOADING"; loading_timer = 4.0
options_return_state = "MENU"; last_death_stats = None; selected_trophy = None

QUEEN_RITUAL_TARGET = 100; QUEEN_REMATCH_TARGET = 150
queen_ritual_pts = 0; queen_omen50_done = queen_omen80_done = queen_spawned = queen_defeated = False
queen_event_mode = None; queen_event_timer = 0.0; queen_dread_beat_idx = queen_death_count = 0
queen_rematch_kills = 0; queen_rematch_wait_days = 0; last_day_index = 0
mercy_timer = 0.0; mercy_outcome = False; mercy_beat_idx = 0
teaser_spider = None; teaser_spawn_delay = 0.0
mantis_defeated = False; vespa_defeated = False; taragoliath_defeated = False
taragoliath_summon_timer = 0.0
mantis_leaf_omen = None; mantis_omen_cd = 6.0
scout_wasp = None; vespa_omen_day_done = -1
show_live_stats = False; shot_flash = shot_toast = 0.0; shot_counter = 1
menu_focus = 0; ctrl_listening_action = None
dev_pin_buf = ""; dev_pin_err_t = 0.0
weather = WeatherSystem()

def get_taragoliath_mults(player):
    pb = player.get_paragon_bonuses()
    hp_m = 1.0 + (0.18 if mantis_defeated else 0.0) + (0.18 if vespa_defeated else 0.0) + 0.15 * queen_rematch_kills + 0.03 * pb["t10"]
    dmg_m = 1.0 + (0.10 if mantis_defeated else 0.0) + (0.10 if vespa_defeated else 0.0) + 0.08 * queen_rematch_kills + 0.02 * pb["t10"]
    return hp_m, dmg_m

def get_mantis_vespa_mults(player, is_vespa=False):
    base_hp = 520.0 if is_vespa else 480.0
    other_done = mantis_defeated if is_vespa else vespa_defeated
    hp_ratio = max(1.0, player.max_hp / 225.0); dmg_ratio = max(1.0, player.get_base_dmg_mult())
    hp_m = 1.0 + 0.16 * queen_rematch_kills + (0.14 if other_done else 0.0) + (hp_ratio - 1.0)*0.45 + (dmg_ratio - 1.0)*0.35
    dmg_m = 1.0 + 0.09 * queen_rematch_kills + (0.08 if other_done else 0.0) + (hp_ratio - 1.0)*0.25
    tg_hp_m, tg_dmg_m = get_taragoliath_mults(player); tg_hp = 768.0 * tg_hp_m
    cap_hp = tg_hp * (0.86 if is_vespa else 0.82); cap_dmg = tg_dmg_m * (0.90 if is_vespa else 0.88)
    return min(cap_hp, base_hp * hp_m) / base_hp, min(cap_dmg, dmg_m)

def clear_boss_side_effects():
    mini_wasps.clear(); dust_clouds.clear(); enemy_projs.clear()

def is_queen_feeding_active():
    if not all(h.active for h in anthills) or active_boss is not None or taragoliath_summon_timer > 0: return False
    if (not queen_defeated and not queen_spawned and queen_event_mode != "dread5s"
            and queen_ritual_pts < QUEEN_RITUAL_TARGET and boss_schedule_idx >= len(boss_schedule)): return True
    if queen_defeated and queen_ritual_pts < QUEEN_REMATCH_TARGET: return True
    return False

def add_queen_ritual(pts):
    global queen_ritual_pts, queen_omen50_done, queen_omen80_done
    global queen_event_mode, queen_event_timer, queen_dread_beat_idx, door_open_progress, autosave_needed
    if not is_queen_feeding_active(): return
    if queen_defeated:
        queen_ritual_pts = min(QUEEN_REMATCH_TARGET, queen_ritual_pts + int(pts)); autosave_needed = True; return
    queen_ritual_pts = min(QUEEN_RITUAL_TARGET, queen_ritual_pts + int(pts)); autosave_needed = True
    if queen_ritual_pts >= 50 and not queen_omen50_done:
        queen_omen50_done = True; queen_event_mode, queen_event_timer = "omen50", 3.0; play_snd(snd_door); haptic(90, 120)
    elif queen_ritual_pts >= 80 and not queen_omen80_done:
        queen_omen80_done = True; queen_event_mode, queen_event_timer = "omen80", 2.0
        door_open_progress = 0.52; play_snd(snd_door); play_snd(snd_slam); add_shake(14); haptic(220, 200)
    elif queen_ritual_pts >= QUEEN_RITUAL_TARGET:
        queen_event_mode, queen_event_timer, queen_dread_beat_idx = "dread5s", 5.45, 0
        door_open_progress = 1.0; play_snd(snd_door); add_shake(12); haptic(180, 190)

def add_shake(amt):
    global screen_shake
    if game_settings["shake"]: screen_shake = max(screen_shake, amt)
def emit_alarm(x, y):
    if len(alarm_rings) < 5: alarm_rings.append([x, y, 8.0, 125.0, (215,112,82)])
def add_pheromone(x, y, color, tx, ty):
    if len(pheromone_trails) >= 45: pheromone_trails.pop(0)
    pheromone_trails.append([x, y, 360.0, 360.0, color, tx, ty])
def spill_blood(x, y, color, count=14, spread=5.2):
    for _ in range(count):
        a, spd = random.uniform(0, 6.28), random.uniform(1.2, spread)
        blood_drops.append(ParticleDot(x, y, math.cos(a)*spd, math.sin(a)*spd, color, random.randint(max(3,PX), max(5,PX+2)), 190))
    if len(blood_drops) > 90: del blood_drops[:len(blood_drops)-90]
def emit_particles(x, y, color, count=10, speed_mult=1.0):
    for _ in range(count):
        a, spd, lf = random.uniform(0, 6.28), random.uniform(2.0, 5.2)*speed_mult, float(random.randint(12, 20))
        particles.append([clamp_x(x), clamp_y(y), math.cos(a)*spd, math.sin(a)*spd, lf, lf, color])
def emit_magma_embers(x, y, count=6):
    for _ in range(count):
        a, spd, lf = random.uniform(-2.5, -0.6), random.uniform(1.5, 4.0), float(random.randint(14, 26))
        particles.append([clamp_x(x), clamp_y(y), math.cos(a)*spd, math.sin(a)*spd, lf, lf, random.choice(((242,84,42),(248,166,54),(252,226,102)))])

# ==================== 8 UNIQUE ANTHILLS ====================
ANTHILL_THEMES = [
    {"dot":(166,122,82),"species":"brown","base":(68,50,36),"mid":(94,68,48),"lit":(128,96,66),"shade":(44,32,24),"rim":(146,114,80),"accent":(176,138,92),"style":"classic"},
    {"dot":(214,82,58),"species":"red","base":(78,40,32),"mid":(112,54,42),"lit":(152,76,54),"shade":(48,24,20),"rim":(172,84,58),"accent":(224,102,62),"style":"gravel"},
    {"dot":(92,186,104),"species":"green","base":(44,56,38),"mid":(64,84,50),"lit":(92,122,68),"shade":(28,36,24),"rim":(106,142,78),"accent":(112,206,116),"style":"moss"},
    {"dot":(228,184,72),"species":"yellow","base":(82,62,34),"mid":(118,90,44),"lit":(162,126,64),"shade":(50,36,20),"rim":(192,152,76),"accent":(238,198,86),"style":"tower"},
    {"dot":(86,162,224),"species":"blue","base":(42,50,62),"mid":(62,76,94),"lit":(92,114,138),"shade":(26,32,40),"rim":(112,144,178),"accent":(106,192,238),"style":"crystal"},
    {"dot":(186,92,218),"species":"purple","base":(58,38,64),"mid":(86,52,94),"lit":(122,74,132),"shade":(34,22,40),"rim":(154,92,168),"accent":(206,116,232),"style":"fissure"},
    {"dot":(224,138,48),"species":"orange","base":(74,50,30),"mid":(108,72,38),"lit":(148,98,54),"shade":(44,28,18),"rim":(182,122,62),"accent":(236,162,64),"style":"fortress"},
    {"dot":(244,212,86),"species":"bastion","base":(84,64,32),"mid":(126,96,40),"lit":(184,144,58),"shade":(52,38,18),"rim":(224,184,72),"accent":(248,224,118),"style":"bastion"},
]

class Anthill:
    def __init__(self, x, y, theme_idx, active=False):
        self.x, self.y = clamp_x(x, 65), clamp_y(y, 65); self.theme = ANTHILL_THEMES[theme_idx % len(ANTHILL_THEMES)]
        self.grains_needed, self.active = 9, active; self.grains = 9 if active else 0; self.radius = 30 if active else 14
        self.pulse = random.uniform(0, 6.28); self.flash_timer = self.damage_flash = 0.0
        self.outer_shape = [random.uniform(0.84, 1.18) for _ in range(14)]
        self.mid_shape = [random.uniform(0.86, 1.14) for _ in range(12)]
        self.top_shape = [random.uniform(0.88, 1.12) for _ in range(10)]
        self.granules = [(random.uniform(0,6.28), random.uniform(0.85,1.65), random.choice([PX,PX,PX*2]), random.uniform(-0.18,0.22)) for _ in range(20)]
        self.pebbles = [(random.uniform(0,6.28), random.uniform(0.62,1.24), random.randint(max(3,PX), max(6,PX+2))) for _ in range(8)]
        self.paths = [(random.uniform(0,6.28), random.uniform(0.9,1.55)) for _ in range(3)]
        self.cracks = [(random.uniform(0,6.28), random.uniform(0.42,1.05)) for _ in range(5)]
    @property
    def needs_repair(self): return self.active and self.grains < self.grains_needed
    def take_damage(self, amount=2):
        if self.active and self.grains > 4: self.grains = max(4, self.grains-amount); self.damage_flash = 45.0; emit_particles(self.x, self.y, self.theme["lit"], 10, 0.9)
    def add_grain(self):
        global autosave_needed
        was_dmg = self.needs_repair
        if self.grains < self.grains_needed:
            self.grains += 1; emit_particles(self.x, self.y, self.theme["accent"], 4, 0.5)
            if not self.active and self.grains >= self.grains_needed:
                self.active, self.flash_timer, autosave_needed = True, 65.0, True; play_snd(snd_build)
                emit_particles(self.x, self.y, self.theme["accent"], 26, 1.3); shockwaves.append([self.x, self.y, 6.0, 95.0, self.theme["accent"]])
                spawn_float_text(self.x, self.y-28, "ANTHILL ACTIVE!", self.theme["accent"], 0.92, 65); add_shake(7)
            elif was_dmg and self.grains >= self.grains_needed: self.flash_timer = 28.0; emit_particles(self.x, self.y, self.theme["accent"], 10, 0.8)
        self.radius = 14 + int(17 * (self.grains / float(self.grains_needed)))
    def update(self, dt60):
        self.pulse += 0.045*dt60
        if self.flash_timer > 0: self.flash_timer = max(0.0, self.flash_timer-dt60)
        if self.damage_flash > 0: self.damage_flash = max(0.0, self.damage_flash-dt60)
        if self.active and self.theme["style"] in ("tower","bastion") and random.random() < 0.03*dt60:
            emit_particles(self.x+random.uniform(-10,10), self.y+random.uniform(-6,6), self.theme["accent"], 1, 0.25)
    def _poly(self, rx, ry, factors, ox=0.0, oy=0.0):
        n = len(factors); return [_pt(self.x+ox+math.cos(6.2832*i/n)*rx*f, self.y+oy+math.sin(6.2832*i/n)*ry*f) for i, f in enumerate(factors)]
    def _t(self, c, d, st): return tint_rgb((max(0,min(255,int(c[0]+d*255))), max(0,min(255,int(c[1]+d*255))), max(0,min(255,int(c[2]+d*255)))), st)
    def draw_low(self, surf, soil_tint=DAY_TINT, golden_omen=False):
        th, prog, style = self.theme, min(1.0, self.grains/float(self.grains_needed)), self.theme["style"]
        c_mid, c_lit, c_shade, c_rim = tint_rgb(th["mid"], soil_tint), tint_rgb(th["lit"], soil_tint), tint_rgb(th["shade"], soil_tint), tint_rgb(th["rim"], soil_tint)
        c_acc = tint_rgb(th["accent"], (lerp(1,soil_tint[0],0.45), lerp(1,soil_tint[1],0.45), lerp(1,soil_tint[2],0.45)))
        c_shd, c_out = tint_rgb(C_GROUND_SHADOW, soil_tint), tint_rgb((28,20,32), soil_tint)
        r = 14 + 17*prog + ((2 if style=="tower" else (5 if style=="bastion" else 0)) if self.active else 0); ry = r*0.72
        pygame.draw.polygon(surf, self._t(th["base"], -0.08, soil_tint), self._poly(r*1.48, ry*1.48, self.outer_shape, 0, PX))
        sh = PX + 3*prog + (PX if style in ("tower","bastion") else 0)
        pygame.draw.polygon(surf, c_shd, self._poly(r*1.12, ry*1.06, self.outer_shape, sh, sh+PX))
        for ang, df, sz, sd in self.granules:
            if not self.active and df > 1.0+prog*0.65: continue
            pygame.draw.rect(surf, self._t(th["mid"], sd, soil_tint), _lrc(self.x+math.cos(ang)*r*df, self.y+math.sin(ang)*ry*df, sz, sz))
        if prog >= 0.33:
            for ang, lf in self.paths: pygame.draw.line(surf, c_shade, _pt(self.x+math.cos(ang)*r*0.32, self.y+math.sin(ang)*ry*0.32), _pt(self.x+math.cos(ang)*r*lf, self.y+math.sin(ang)*ry*lf), _lw(3))
        pygame.draw.polygon(surf, c_shade, self._poly(r*1.04, ry*1.02, self.mid_shape, PX, PX))
        mp = self._poly(r*0.96, ry*0.94, self.mid_shape); pygame.draw.polygon(surf, c_mid, mp); pygame.draw.polygon(surf, UI_GOLD if golden_omen else c_out, mp, 1)
        if prog >= 0.33: tp = self._poly(r*0.72, ry*0.70, self.top_shape, -PX, -PX); pygame.draw.polygon(surf, c_lit, tp); pygame.draw.lines(surf, c_rim, False, tp[len(tp)//2:], 1)
        if self.active:
            if style == "moss":
                cm1, cm2 = tint_rgb((58,112,54), soil_tint), tint_rgb((112,178,86), soil_tint)
                for ang, df, sz in self.pebbles[:6]: mx, my = _pt(self.x+math.cos(ang)*r*(0.55+df*0.35), self.y+math.sin(ang)*ry*(0.55+df*0.35)); lsz = _lr(sz); pygame.draw.rect(surf,cm1,(mx-lsz,my-lsz,lsz*2,lsz*2)); pygame.draw.rect(surf,cm2,(mx-lsz,my-lsz,lsz,lsz))
            elif style == "tower": pygame.draw.polygon(surf,c_rim,self._poly(r*0.56,ry*0.54,self.top_shape,-1,-2),1); pygame.draw.polygon(surf,c_mid,self._poly(r*0.44,ry*0.42,self.top_shape,0,-3))
            elif style == "crystal":
                pygame.draw.polygon(surf,c_rim,self._poly(r*0.80,ry*0.78,self.outer_shape),1)
                for ang, df, sz in self.pebbles[:6]:
                    kx, ky = _pt(self.x+math.cos(ang)*r*(0.50+df*0.35), self.y+math.sin(ang)*ry*(0.50+df*0.35)); lsz = _lr(sz)
                    pygame.draw.polygon(surf,c_acc,[(kx,ky-lsz-1),(kx+lsz,ky),(kx,ky+lsz),(kx-lsz,ky)]); safe_set_at(surf,kx,ky-lsz,tint_rgb((214,244,255),soil_tint))
            elif style == "fissure":
                for ang, lf in self.cracks: pygame.draw.line(surf,c_acc,_pt(self.x+math.cos(ang)*r*0.24,self.y+math.sin(ang)*ry*0.24),_pt(self.x+math.cos(ang+0.15)*r*lf,self.y+math.sin(ang+0.15)*ry*lf),1)
            elif style == "fortress":
                for i in range(8): a = 6.2832*i/8.0; bx, by = _pt(self.x+math.cos(a)*r*0.84,self.y+math.sin(a)*ry*0.84); pygame.draw.rect(surf,tint_rgb((38,28,28),soil_tint),(bx-2,by-1,4,2)); pygame.draw.rect(surf,tint_rgb((124,102,82),soil_tint),(bx-1,by-2,3,2))
            elif style == "bastion": pygame.draw.polygon(surf,c_rim,self._poly(r*0.86,ry*0.84,self.outer_shape),1); pygame.draw.polygon(surf,c_acc,self._poly(r*0.62,ry*0.60,self.mid_shape),1)
        for ang, df, sz in self.pebbles:
            if not self.active and df > 0.95: continue
            kx, ky = _pt(self.x+math.cos(ang)*r*df, self.y+math.sin(ang)*ry*df); lsz = _lr(sz)
            pygame.draw.rect(surf,c_out,(kx-lsz+1,ky-lsz//2+1,lsz*2,max(1,lsz))); pygame.draw.rect(surf,self._t(th["rim"],-0.10,soil_tint),(kx-lsz,ky-lsz//2,lsz*2,max(1,lsz)))
        cx, cy = _pt(self.x, self.y)
        if self.active:
            hx, hy = max(2, _lr(r*0.27)), max(2, _lr(ry*0.28))
            pygame.draw.ellipse(surf, UI_GOLD if golden_omen else c_rim, (cx-hx-1,cy-hy-1,(hx+1)*2,(hy+1)*2))
            pygame.draw.ellipse(surf, tint_rgb((28,18,22),soil_tint), (cx-hx,cy-hy,hx*2,hy*2))
            pygame.draw.ellipse(surf, (248,214,82) if golden_omen else (12,9,16), (cx-int(hx*0.78),cy-int(hy*0.60)+1,max(1,int(hx*1.56)),max(1,int(hy*1.32))))
        else:
            pygame.draw.ellipse(surf, tint_rgb((44,32,26),soil_tint), (cx-3,cy-2,6,4)); pygame.draw.rect(surf, c_acc, (cx-1,cy-1,2,2))
            bw, bx, by = _lr(36), cx-_lr(18), cy-_lr(ry+14); pygame.draw.rect(surf,(24,18,24),(bx,by,bw,2))
            if prog > 0: pygame.draw.rect(surf, c_acc, (bx+1, by, max(1,int((bw-2)*prog)), 2))
        if self.needs_repair or self.damage_flash > 0:
            bw, bx, by = _lr(34), cx-_lr(17), cy-_lr(ry+14); pygame.draw.rect(surf,(36,18,18),(bx,by,bw,2)); pygame.draw.rect(surf,(242,172,72),(bx,by,int(bw*prog),2))
        if self.flash_timer > 0: pygame.draw.circle(surf, c_acc, (cx, cy), _lr(r*(1.2+(65.0-self.flash_timer)*0.02)), 1)

def create_initial_anthills():
    hills = [Anthill(MIN_X+max(95,int(WIDTH*0.14)), MIN_Y+max(130,int(HEIGHT*0.14)), 0, True),
             Anthill(WIDTH//2, HEIGHT//2+int(HEIGHT*0.06), 1, True),
             Anthill(MAX_X-max(95,int(WIDTH*0.14)), MAX_Y-max(140,int(HEIGHT*0.14)), 2, True)]
    spots = [(MAX_X-max(110,int(WIDTH*0.18)), MIN_Y+max(150,int(HEIGHT*0.16))),
             (MIN_X+max(110,int(WIDTH*0.18)), MAX_Y-max(160,int(HEIGHT*0.16))),
             (WIDTH//2, MIN_Y+max(140,int(HEIGHT*0.18))),
             (MIN_X+max(100,int(WIDTH*0.16)), HEIGHT//2),
             (MAX_X-max(100,int(WIDTH*0.16)), HEIGHT//2)]
    for i, (sx, sy) in enumerate(spots): hills.append(Anthill(sx+random.uniform(-25,25), sy+random.uniform(-25,25), 3+i, False))
    return hills

anthills = create_initial_anthills()

# ==================== ANTS ====================
def _make_ant(k, gold, sk, grx, gry, prx, pry, zrx, zry, zv, ns, dn, ans, cs, stp, sf, mspd, fd, agr, spr, pau,
              z, zr, zo, zp, p, pr_, po, g, gr, go, bd, pk, zg, ant, cl, ok, osj, bl, ph):
    eff_sk = sk if gold else (sk * 0.90)
    return {"key":k,"is_gold":gold,"skala":eff_sk,"glava_rx":grx,"glava_ry":gry,"prsa_rx":prx,"prsa_ry":pry,"zadak_rx":zrx,"zadak_ry":zry,
            "zadak_vrh":zv,"noge_skala":ns,"debljina_nogu":dn,"antena_skala":ans,"celjust_skala":cs,"broj_pruga":stp,"sjena_faktor":sf,
            "max_spd":mspd,"flee_dist":fd,"agresivan":agr,"sprinter":spr,"sansa_pauza":pau,"zadak":z,"zadak_rub":zr,"zadak_odsjaj":zo,
            "zadak_pruga":zp,"prsa":p,"prsa_rub":pr_,"prsa_odsjaj":po,"glava":g,"glava_rub":gr,"glava_odsjaj":go,"bedro":bd,
            "potkoljenica":pk,"zglob":zg,"antena":ant,"celjust":cl,"oko":ok,"oko_sjaj":osj,"blood":bl,"pheromone":ph}

ANT_GOLD_SPECIES = _make_ant("gold",True,0.84,1.06,1.02,1.04,1.02,1.15,1.16,0.28,1.06,1.04,1.24,1.08,3,1.12,4.1,195,False,False,0.22,(214,166,42),(106,72,18),(252,244,186),(248,218,96),(236,190,48),(118,82,20),(254,248,202),(226,178,44),(112,76,18),(252,242,192),(182,138,38),(234,192,68),(108,76,20),(248,222,114),(252,242,188),(28,20,14),(254,252,242),(248,222,82),(198,170,92))
ANT_SPECIES_MAP = {
    "brown":  _make_ant("brown",False,0.72,1.00,1.00,1.00,1.00,1.00,1.00,0.36,1.00,1.02,1.00,1.00,2,1.00,3.3,180,False,False,0.18,(132,90,60),(58,36,24),(210,168,126),(172,126,84),(158,110,70),(68,44,28),(222,180,138),(144,98,64),(62,40,26),(216,172,130),(118,80,52),(168,124,86),(58,38,24),(204,162,118),(236,218,194),(24,18,14),(246,242,234),(196,136,84),(122,94,68)),
    "red":    _make_ant("red",False,0.72,1.16,1.16,1.04,1.06,0.96,0.94,0.48,0.98,1.08,0.96,1.38,2,1.02,3.9,162,True,False,0.14,(184,54,46),(86,24,22),(246,152,108),(228,98,62),(214,66,52),(102,28,24),(248,174,126),(198,58,48),(94,26,22),(246,162,116),(158,46,38),(216,86,58),(88,26,22),(244,156,102),(248,224,210),(24,14,14),(252,236,228),(228,66,56),(158,78,62)),
    "green":  _make_ant("green",False,0.73,1.04,0.90,1.12,0.90,1.08,0.88,0.44,1.18,0.96,1.28,1.06,2,1.00,3.4,195,False,False,0.22,(62,156,82),(28,74,38),(176,238,154),(112,212,114),(76,188,94),(34,88,44),(194,242,168),(68,172,88),(30,80,40),(184,240,160),(56,134,72),(102,202,106),(28,68,36),(176,238,136),(232,248,230),(16,26,18),(238,250,238),(82,224,108),(78,138,88)),
    "yellow": _make_ant("yellow",False,0.68,0.95,0.94,0.94,0.92,1.04,1.12,0.24,1.04,0.94,1.20,0.84,3,0.84,3.8,225,False,False,0.30,(184,136,46),(94,66,20),(248,222,134),(224,178,72),(214,162,54),(110,78,24),(252,232,148),(200,150,48),(102,72,22),(250,226,138),(158,114,38),(212,164,66),(86,60,20),(248,220,128),(252,244,218),(26,20,12),(254,248,230),(238,198,78),(158,134,78)),
    "blue":   _make_ant("blue",False,0.73,1.00,0.96,1.02,0.96,1.04,1.02,0.34,1.06,1.00,1.18,1.02,3,1.02,3.7,205,False,False,0.24,(62,118,186),(28,56,98),(168,220,248),(102,178,234),(74,140,212),(34,68,114),(184,230,250),(68,128,198),(30,62,106),(174,224,248),(56,102,166),(106,176,230),(26,52,90),(152,216,246),(232,244,252),(16,22,32),(236,248,254),(102,196,242),(82,126,172)),
    "purple": _make_ant("purple",False,0.70,1.02,0.96,1.08,0.92,1.06,0.92,0.50,1.12,0.98,1.14,1.10,3,0.96,4.2,215,False,True,0.28,(146,68,182),(70,30,92),(226,176,248),(196,114,234),(176,82,212),(86,36,110),(234,192,250),(162,74,198),(78,32,102),(224,182,246),(128,62,160),(178,134,236),(66,28,88),(182,218,248),(242,234,252),(22,14,28),(238,244,252),(212,102,238),(136,84,158)),
    "orange": _make_ant("orange",False,0.80,1.20,1.18,1.08,1.14,1.10,1.14,0.26,0.96,1.18,0.92,1.28,3,1.18,3.0,152,True,False,0.16,(188,108,38),(92,50,18),(248,212,134),(232,158,62),(218,128,46),(108,58,20),(250,222,144),(204,118,42),(100,54,18),(248,216,138),(158,92,34),(216,148,64),(86,48,18),(248,208,118),(252,240,218),(26,18,12),(254,248,230),(238,134,56),(156,110,64)),
}
_ANT_LEG_TEMPLATE = [(-1,0,-0.55,18,23,31,0),(1,0,0.55,18,23,31,1),(-1,1,-1.50,16,23,32,1),(1,1,1.50,16,23,32,0),(-1,2,-2.48,21,29,40,0),(1,2,2.48,21,29,40,1)]

class Ant:
    def __init__(self):
        self.paralyzed_timer = self.pause_timer = self.greet_timer = self.greet_cooldown = self.in_tunnel_timer = self.pheromone_timer = 0.0
        self.enrage_timer = self.bite_cooldown = self.fly_buff_timer = self.queen_heal_cd = 0.0
        self.carry_grains = 1; self.fly_buff_col = (140, 232, 198)
        self.march_phase, self.anim_time, self.scan_phase = random.uniform(0,2), random.uniform(0,20), random.uniform(0,6.28)
        self.target_wx = self.target_wy = self.target_timer = 0.0
        self.has_sand = self.has_residue = self.captured_by_boss = self.captured_by_centipede = self.is_fleeing = False
        self.carrying_nugget = self.carrying_ball = self.seeking_scarab = self.target_anthill = self.greet_partner = None
        self.home_anthill = anthills[0]; self.role = "builder"; self.guard_angle = random.uniform(0,6.28)
        self._bob_x = self._bob_y = 0.0; self.p = ANT_SPECIES_MAP["brown"]; self.s, self.ns = self.p["skala"], self.p["noge_skala"]; self.legs = []
        self.respawn()
    def drop_heavy(self):
        if self.carrying_ball is not None:
            if self in self.carrying_ball.carriers: self.carrying_ball.carriers.remove(self)
            self.carrying_ball = None
        if self.carrying_nugget is not None:
            if self in self.carrying_nugget.carriers: self.carrying_nugget.carriers.remove(self)
            self.carrying_nugget = None
        self.seeking_scarab = None
    def get_hit_circles(self):
        if not self.is_visible(): return ()
        ck, sk = math.cos(self.angle), math.sin(self.angle); s = self.s
        return ((self.x, self.y, 14.0*s), (self.x + ck*16.0*s, self.y + sk*16.0*s, 11.0*s), (self.x - ck*18.0*s, self.y - sk*18.0*s, 14.0*s))
    def get_spawn_anthill(self): ah = [h for h in anthills if h.active]; return random.choice(ah) if ah else anthills[0]
    def _get_hip(self, idx, side):
        of, ol = [9,1,-8][idx]*self.s*self.p["prsa_rx"], [3.6,4.8,3.6][idx]*side*self.s*self.p["prsa_ry"]; ck, sk = math.cos(self.angle), math.sin(self.angle)
        return self.x+ck*of-sk*ol, self.y+sk*of+ck*ol
    def _get_ideal_foot(self, side, idx, koff, rasp, lead, trs):
        hx, hy = self._get_hip(idx, side); ang = self.angle+koff+max(-0.14, min(0.14, trs*0.022)); sl = lead*max(0.80, min(1.20, 1.0-side*trs*0.035))
        return hx+math.cos(ang)*rasp+math.cos(self.angle)*sl, hy+math.sin(ang)*rasp+math.sin(self.angle)*sl
    def _reset_legs(self):
        self.legs = []
        for side, idx, koff, l1, l2, rasp, grp in _ANT_LEG_TEMPLATE:
            l1s, l2s, rs = l1*self.s*self.ns, l2*self.s*self.ns, rasp*self.s*self.ns; ix, iy = self._get_ideal_foot(side, idx, koff, rs, 0.0, 0.0)
            self.legs.append({"side":side,"idx":idx,"kut_off":koff,"l1":l1s,"l2":l2s,"raspon":rs,"group":grp,"fx":ix,"fy":iy,"sx":ix,"sy":iy,"tx":ix,"ty":iy,"air":False,"t":0.0,"lift":0.0})
    def _can_spawn_gold(self, is_night=False):
        if queen_cooldown_sec > 0 or any(a is not self and a.is_gold for a in ants): return False
        ac = sum(1 for h in anthills if h.active)
        return random.random() < (0.022 + (0.022 if ac>=8 else ac*0.002))*(0.45 if is_night else 1.0)
    def respawn(self, is_night=False):
        self.drop_heavy(); sh = self.get_spawn_anthill(); self.home_anthill = sh
        self.x, self.y = sh.x+random.uniform(-4,4), sh.y+random.uniform(-4,4); self.angle = self.head_angle = self.gaster_angle = random.uniform(-math.pi, math.pi)
        self.vx, self.vy = math.cos(self.angle)*0.6, math.sin(self.angle)*0.6; self.has_sand = self.has_residue = self.captured_by_boss = self.captured_by_centipede = self.is_fleeing = False
        self.target_anthill = self.greet_partner = None
        self.pause_timer = self.greet_timer = self.paralyzed_timer = self.in_tunnel_timer = self.enrage_timer = self.bite_cooldown = self.fly_buff_timer = self.queen_heal_cd = 0.0
        self.carry_grains = 1; self.greet_cooldown, self.pheromone_timer = float(random.randint(60,160)), float(random.randint(15,45)); self._bob_x = self._bob_y = 0.0
        if self._can_spawn_gold(is_night):
            chosen = ANT_GOLD_SPECIES; play_snd(snd_queen); emit_particles(sh.x, sh.y, (248,218,96), 22, 1.1); shockwaves.append([sh.x, sh.y, 4.0, 72.0, (248,218,96)])
        else:
            sk = sh.theme["species"]; chosen = random.choice(list(ANT_SPECIES_MAP.values())) if (sk=="bastion" or sk not in ANT_SPECIES_MAP or random.random()>=0.78) else ANT_SPECIES_MAP[sk]
        self.p, self.s, self.ns, self.blood_col, self.max_spd, self.is_gold = chosen, chosen["skala"], chosen["noge_skala"], chosen["blood"], chosen["max_spd"], chosen["is_gold"]
        self.role = random.choice(["guard","builder"] if self.p["key"] in ("orange","red") else (["scout","builder"] if self.p["key"] in ("yellow","green") else ["builder","cleaner","scout"]))
        self.choose_new_target(is_night); self._reset_legs()
    def choose_new_target(self, is_night=False):
        dmg = [h for h in anthills if h.needs_repair]
        if dmg and not self.has_sand and random.random() < 0.72: self.target_anthill, self.target_wx, self.target_wy, self.target_timer = random.choice(dmg), random.randint(MIN_X+75,MAX_X-75), random.randint(MIN_Y+75,MAX_Y-75), 190.0; return
        inc = [h for h in anthills if not h.active]; feeding = is_queen_feeding_active()
        if (self.has_sand or self.has_residue) and self.target_anthill:
            if not feeding and self.target_anthill.grains >= self.target_anthill.grains_needed and inc: self.target_anthill = random.choice(inc)
            if feeding or self.target_anthill.grains < self.target_anthill.grains_needed: self.target_wx, self.target_wy, self.target_timer = self.target_anthill.x, self.target_anthill.y, 260.0; return
            self.has_sand = self.has_residue = False; self.target_anthill = None
        if not self.has_sand and inc and (self.role=="builder" or random.random()<0.50): self.target_anthill, self.target_wx, self.target_wy, self.target_timer = random.choice(inc), random.randint(MIN_X+80,MAX_X-80), random.randint(MIN_Y+80,MAX_Y-80), 200.0; return
        if not self.has_sand and not self.has_residue and feeding and random.random()<0.76: self.target_anthill, self.target_wx, self.target_wy, self.target_timer = random.choice(anthills), random.randint(MIN_X+80,MAX_X-80), random.randint(MIN_Y+80,MAX_Y-80), 190.0; return
        if self.role=="cleaner" and blood_drops and not self.has_residue and random.random()<0.65: dr = random.choice(blood_drops); self.target_anthill, self.target_wx, self.target_wy, self.target_timer = self.home_anthill, dr.x, dr.y, 170.0; return
        if self.role=="guard" and self.home_anthill and self.home_anthill.active and random.random()<0.68:
            self.guard_angle += random.uniform(0.9,1.8); rad = random.uniform(34,65) if is_night else random.uniform(46,95)
            self.target_wx, self.target_wy, self.target_timer = clamp_x(self.home_anthill.x+math.cos(self.guard_angle)*rad,55), clamp_y(self.home_anthill.y+math.sin(self.guard_angle)*rad,55), 120.0; return
        if pheromone_trails and random.random()<0.35:
            cand = [f for f in pheromone_trails if math.hypot(f[0]-self.x, f[1]-self.y)<120]
            if cand: best = max(cand, key=lambda f: f[2]); self.target_wx, self.target_wy, self.target_timer = clamp_x(best[5],60), clamp_y(best[6],60), 140.0; return
        self.target_anthill = None
        if is_night and self.home_anthill: a, r = random.uniform(0,6.28), random.uniform(60,175); self.target_wx, self.target_wy = clamp_x(self.home_anthill.x+math.cos(a)*r,70), clamp_y(self.home_anthill.y+math.sin(a)*r,70)
        else: self.target_wx, self.target_wy = random.randint(MIN_X+95,MAX_X-95), random.randint(MIN_Y+95,MAX_Y-95)
        self.target_timer = float(random.randint(85,200))
    def update(self, pred_x, pred_y, is_pred_burrowed, other_ants=None, dt60=1.0, day_blend=0.5, flies=None, player=None, boss=None):
        if self.captured_by_boss or self.captured_by_centipede: return
        is_night, is_twilight = day_blend < 0.35, 0.35 <= day_blend <= 0.65; dt = max(0.001, min(0.05, dt60/60.0)); self.anim_time += dt
        for attr in ("greet_cooldown","enrage_timer","bite_cooldown","fly_buff_timer","queen_heal_cd"):
            v = getattr(self, attr)
            if v > 0: setattr(self, attr, max(0.0, v-dt60))
        if self.in_tunnel_timer > 0:
            self.in_tunnel_timer -= dt60
            if self.in_tunnel_timer <= 0: self._reset_legs(); emit_particles(self.x, self.y, self.home_anthill.theme["accent"], 4, 0.35); self.choose_new_target(is_night)
            return
        if self.paralyzed_timer > 0:
            self.drop_heavy(); self.paralyzed_timer -= dt60; dr = 0.86**dt60; self.vx *= dr; self.vy *= dr
            self.x, self.y = clamp_x(self.x+self.vx*dt60,12), clamp_y(self.y+self.vy*dt60,12); self.head_angle = norm_angle(self.angle+math.sin(self.anim_time*36+self.scan_phase)*0.2)
            for leg in self.legs:
                ix, iy = self._get_ideal_foot(leg["side"], leg["idx"], leg["kut_off"], leg["raspon"]*0.92, 0, 0)
                leg["fx"] += (ix-leg["fx"])*damp(0.25,dt60)+math.sin(self.anim_time*30+leg["idx"])*0.6; leg["fy"] += (iy-leg["fy"])*damp(0.25,dt60)+math.cos(self.anim_time*28+leg["side"])*0.6
                leg["lift"] = abs(math.sin(self.anim_time*24+leg["idx"]))*1.6*self.s
            return
        if queen_event_mode == "dread5s" or mercy_timer > 0:
            self.enrage_timer = 0.0; dr = 0.82**dt60; self.vx *= dr; self.vy *= dr; self.head_angle = norm_angle(self.angle+math.sin(self.anim_time*8+self.scan_phase)*0.18); return
        if self.carrying_ball is not None and (self.carrying_ball not in scarab_balls or self.carrying_ball.life <= 0 or self not in self.carrying_ball.carriers): self.carrying_ball = None
        if self.carrying_nugget is not None and (self.carrying_nugget not in big_nuggets or self.carrying_nugget.life <= 0 or self not in self.carrying_nugget.carriers): self.carrying_nugget = None
        if self.seeking_scarab and (self.seeking_scarab not in scarab_rollers or self.seeking_scarab.state != "rolling"): self.seeking_scarab = None
        boss_is_queen = (boss is not None and getattr(boss, "is_golden_queen", False))
        boost = (1.14 if all(h.active for h in anthills) else 1.0)*(1.15 if (is_twilight and (self.has_sand or self.has_residue)) else 1.0)*(1.25 if self.fly_buff_timer>0 else 1.0)
        self.pheromone_timer -= dt60
        if self.pheromone_timer <= 0:
            if self.is_gold: self.pheromone_timer = 18.0; add_pheromone(self.x,self.y,(230,192,72),self.target_wx,self.target_wy)
            elif self.has_sand or self.has_residue: self.pheromone_timer = 36.0; add_pheromone(self.x,self.y,self.p["pheromone"],self.target_wx,self.target_wy)
            else: self.pheromone_timer = 65.0
        tx = ty = None; td = 99999.0; t_boss = False; flee_lim = self.p["flee_dist"]
        if not is_pred_burrowed and (player is None or player.cocoon_timer <= 0):
            dp = math.hypot(self.x-pred_x, self.y-pred_y)
            if 0 < dp < flee_lim: tx, ty, td = pred_x, pred_y, dp
        if boss is not None and not boss_is_queen and boss.state != "captured":
            bf = max(flee_lim*0.82, 165.0); db = math.hypot(self.x-boss.x, self.y-boss.y)
            if 0 < db < bf and db < td: tx, ty, td, t_boss = boss.x, boss.y, db, True
        feeding = is_queen_feeding_active()
        if self.target_anthill and not feeding and self.target_anthill.grains >= self.target_anthill.grains_needed:
            inc = [h for h in anthills if not h.active or h.needs_repair]
            if (self.has_sand or self.has_residue) and inc: self.target_anthill = random.choice(inc); self.target_wx, self.target_wy = self.target_anthill.x, self.target_anthill.y
            else: self.has_sand = self.has_residue = False; self.target_anthill = None
        trs = 0.0; pushing_heavy = False; push_anim_spd = 0.0
        if self.enrage_timer > 0 and (self.p["agresivan"] or boss_is_queen) and not is_pred_burrowed and player is not None and not player.is_feasting and player.cocoon_timer <= 0 and not (t_boss and td < 110):
            self.drop_heavy(); self.is_fleeing = False; self.pause_timer = self.greet_timer = 0.0
            ca = math.atan2(pred_y-self.y, pred_x-self.x); cs = self.max_spd*1.24*boost
            self.vx += (math.cos(ca)*cs-self.vx)*damp(0.24,dt60); self.vy += (math.sin(ca)*cs-self.vy)*damp(0.24,dt60)
            if player.hits_circles(self.get_hit_circles()) and self.bite_cooldown <= 0:
                self.bite_cooldown = 95.0; player.take_damage(3.0, False, "SOLDIER"); spawn_float_text(pred_x, pred_y-26, "-3 BITE!", (242,118,86), 0.86)
        elif boss_is_queen and boss.state=="active" and boss.hp < boss.max_hp and self.queen_heal_cd <= 0 and math.hypot(self.x-pred_x,self.y-pred_y) > 95 and random.random()<0.85:
            self.drop_heavy(); self.is_fleeing = False; dq = math.hypot(boss.x-self.x, boss.y-self.y); qa = math.atan2(boss.y-self.y, boss.x-self.x); qs = self.max_spd*1.05*boost
            self.vx += (math.cos(qa)*qs-self.vx)*damp(0.18,dt60); self.vy += (math.sin(qa)*qs-self.vy)*damp(0.18,dt60)
            if dq < 72: boss.hp = min(boss.max_hp, boss.hp+2.0); self.queen_heal_cd = 220.0; emit_particles(boss.x, boss.y, UI_GOLD, 5, 0.6)
        elif tx is not None:
            self.drop_heavy(); self.is_fleeing = True; self.pause_timer = self.greet_timer = 0.0; self.greet_partner = None; ah = [h for h in anthills if h.active]; th = None
            if (not self.p["agresivan"] or t_boss) and ah:
                nh = min(ah, key=lambda h: math.hypot(h.x-self.x, h.y-self.y)); dh = math.hypot(nh.x-self.x, nh.y-self.y)
                if dh<135 and (is_pred_burrowed or math.hypot(nh.x-pred_x,nh.y-pred_y)>80) and (boss is None or boss_is_queen or math.hypot(nh.x-boss.x,nh.y-boss.y)>105):
                    th = nh
                    if dh < 16: self.in_tunnel_timer, self.home_anthill, self.x, self.y = float(random.randint(150,240)), nh, nh.x, nh.y; emit_particles(nh.x,nh.y,nh.theme["mid"],5,0.4); return
            fa = math.atan2(th.y-self.y, th.x-self.x) if th else math.atan2(self.y-ty, self.x-tx)
            if not th and not t_boss:
                if self.p["sprinter"]: fa += math.sin(self.anim_time*13+self.scan_phase)*0.50
                elif self.p["key"]=="yellow": fa += math.sin(self.anim_time*10+self.scan_phase)*0.34
            fs = self.max_spd*((1.14*(0.86 if (self.has_sand or self.has_residue) else 1.0)) if t_boss else 1.38)*boost
            self.vx += (math.cos(fa)*fs-self.vx)*damp(0.22 if t_boss else 0.24,dt60); self.vy += (math.sin(fa)*fs-self.vy)*damp(0.22 if t_boss else 0.24,dt60)
        elif self.carrying_ball or self.carrying_nugget:
            self.is_fleeing = False; pushing_heavy = True; old_x, old_y = self.x, self.y
            obj = self.carrying_ball if self.carrying_ball else self.carrying_nugget; nc = len(obj.carriers); idx_c = obj.carriers.index(self)
            ah_b = math.atan2(obj.target_hill.y-obj.y, obj.target_hill.x-obj.x) if obj.target_hill else self.angle
            rad_back = (obj.radius+19.0*self.s) if self.carrying_ball else (12.0+16.0*self.s)
            slot_ang = norm_angle(ah_b + math.pi + (0.0 if nc==1 else (-0.42 if idx_c==0 else 0.42)))
            cur_ang = math.atan2(self.y-obj.y, self.x-obj.x); cur_dist = max(rad_back*0.85, math.hypot(self.x-obj.x, self.y-obj.y))
            new_ang = norm_angle(cur_ang + norm_angle(slot_ang-cur_ang)*damp(0.18,dt60)); new_dist = lerp(cur_dist, rad_back, damp(0.22,dt60))
            self.x, self.y = clamp_x(obj.x+math.cos(new_ang)*new_dist,14), clamp_y(obj.y+math.sin(new_ang)*new_dist,14)
            step_a = norm_angle(math.atan2(obj.y-self.y, obj.x-self.x)-self.angle)*damp(0.26,dt60); self.angle = norm_angle(self.angle+step_a); trs = max(-6, min(6, step_a/dt))
            self.vx, self.vy = math.cos(ah_b)*obj.cur_speed, math.sin(ah_b)*obj.cur_speed; push_anim_spd = max(obj.cur_speed, math.hypot(self.x-old_x, self.y-old_y)/max(0.01,dt60))
        elif self.seeking_scarab is not None:
            self.is_fleeing = False; bx, by = self.seeking_scarab.get_ball_pos(); dx_s, dy_s = bx-self.x, by-self.y; ds_s = math.hypot(dx_s, dy_s)
            if ds_s > 1: ws = self.max_spd*0.92*boost; self.vx += (dx_s/ds_s*ws-self.vx)*damp(0.16,dt60); self.vy += (dy_s/ds_s*ws-self.vy)*damp(0.16,dt60)
        elif self.greet_timer > 0:
            self.is_fleeing = False; self.greet_timer -= dt60; dr = 0.72**dt60; self.vx *= dr; self.vy *= dr
            if self.greet_partner: trs = max(-4,min(4,norm_angle(math.atan2(self.greet_partner.y-self.y,self.greet_partner.x-self.x)-self.angle)*4)); self.angle = norm_angle(self.angle+trs*dt)
            if self.greet_timer <= 0: self.greet_partner = None
        elif self.pause_timer > 0: self.is_fleeing = False; self.pause_timer -= dt60; dr = 0.74**dt60; self.vx *= dr; self.vy *= dr
        else:
            self.is_fleeing = False; chased = None
            if not self.has_sand and not self.has_residue and scarab_balls:
                for bl in scarab_balls:
                    if len(bl.carriers)<2 and self not in bl.carriers and math.hypot(bl.x-self.x, bl.y-self.y)<215:
                        self.target_wx, self.target_wy = bl.x, bl.y
                        if math.hypot(bl.x-self.x, bl.y-self.y)<42: bl.attach_carrier(self)
                        chased = bl; break
            if chased is None and not self.has_sand and not self.has_residue:
                near_cat = [c for c in caterpillars if not c.eaten and math.hypot(c.x-self.x, c.y-self.y)<190]
                if near_cat:
                    chased = min(near_cat, key=lambda c: math.hypot(c.x-self.x, c.y-self.y)); self.target_wx, self.target_wy = chased.x, chased.y
                    if math.hypot(chased.x-self.x, chased.y-self.y)<24:
                        chased.eaten = True; self.fly_buff_timer = 520.0; self.fly_buff_col = chased.c_body; self.pause_timer = 45.0; emit_particles(chased.x,chased.y,chased.c_body,10,0.75); play_snd(snd_chew)
                        inc = [h for h in anthills if not h.active or h.needs_repair]
                        if inc: self.has_sand, self.carry_grains, self.target_anthill = True, 2, min(inc, key=lambda h: math.hypot(h.x-self.x,h.y-self.y)); self.target_wx, self.target_wy, self.target_timer = self.target_anthill.x, self.target_anthill.y, 260.0
                        elif feeding: self.has_sand, self.carry_grains, self.target_anthill = True, 2, min(anthills, key=lambda h: math.hypot(h.x-self.x,h.y-self.y)); self.target_wx, self.target_wy, self.target_timer = self.target_anthill.x, self.target_anthill.y, 260.0
                        spawn_float_text(self.x, self.y-16, "FEAST!", chased.c_body, 0.76, 36)
                elif flies:
                    cf = [fl for fl in flies if not fl.caught and math.hypot(fl.x-self.x, fl.y-self.y)<165]
                    if cf:
                        chased = min(cf, key=lambda fl: math.hypot(fl.x-self.x, fl.y-self.y)); self.target_wx, self.target_wy = chased.x, chased.y
                        if math.hypot(chased.x-self.x, chased.y-self.y)<24:
                            chased.caught = True; self.fly_buff_timer = 480.0; self.fly_buff_col = chased.color; self.pause_timer = 16.0; emit_particles(chased.x,chased.y,chased.color,8,0.7); play_snd(snd_fly)
                            inc = [h for h in anthills if not h.active or h.needs_repair]
                            if inc: self.has_sand, self.carry_grains, self.target_anthill = True, 1, min(inc, key=lambda h: math.hypot(h.x-self.x,h.y-self.y)); self.target_wx, self.target_wy, self.target_timer = self.target_anthill.x, self.target_anthill.y, 260.0
                            elif feeding: self.has_sand, self.carry_grains, self.target_anthill = True, 2, min(anthills, key=lambda h: math.hypot(h.x-self.x,h.y-self.y)); self.target_wx, self.target_wy, self.target_timer = self.target_anthill.x, self.target_anthill.y, 260.0
                            spawn_float_text(self.x, self.y-16, "YUM!", chased.color, 0.72, 32)
            if chased is None and not self.has_sand and not self.has_residue and big_nuggets and (any(not h.active or h.needs_repair for h in anthills) or feeding):
                for nug in big_nuggets:
                    if len(nug.carriers)<2 and self not in nug.carriers and math.hypot(nug.x-self.x, nug.y-self.y)<115:
                        self.target_wx, self.target_wy = nug.x, nug.y
                        if math.hypot(nug.x-self.x, nug.y-self.y)<28: nug.attach_carrier(self)
                        break
            if chased is None:
                self.target_timer -= dt60
                if self.target_timer <= 0: self.choose_new_target(is_night)
            dx_t, dy_t = self.target_wx-self.x, self.target_wy-self.y; dist_t = math.hypot(dx_t, dy_t)
            if (self.has_sand or self.has_residue) and self.target_anthill:
                self.target_wx, self.target_wy = self.target_anthill.x, self.target_anthill.y
                if dist_t < 28:
                    if feeding and self.target_anthill.active and self.target_anthill.grains >= self.target_anthill.grains_needed: add_queen_ritual(self.carry_grains); emit_particles(self.target_anthill.x, self.target_anthill.y, (196,158,86), 3, 0.35)
                    else:
                        for _ in range(self.carry_grains): self.target_anthill.add_grain()
                        if (self.p["key"]=="blue" or self.fly_buff_timer>0) and self.has_sand and random.random()<0.35: self.target_anthill.add_grain()
                    self.has_sand = self.has_residue = False; self.carry_grains = 1; self.target_anthill = None; self.pause_timer = float(random.randint(10,22)); self.choose_new_target(is_night)
            elif chased is None and not self.has_sand and not self.has_residue and self.target_anthill and dist_t < 28:
                if self.role=="cleaner" and blood_drops:
                    self.has_residue = True; nd = min(blood_drops, key=lambda b: math.hypot(b.x-self.x, b.y-self.y))
                    if math.hypot(nd.x-self.x, nd.y-self.y)<42: blood_drops.remove(nd)
                else: self.has_sand = True; self.carry_grains = 1
                self.target_wx, self.target_wy, self.target_timer, self.pause_timer = self.target_anthill.x, self.target_anthill.y, 260.0, float(random.randint(10,20))
            elif chased is None and dist_t < 32:
                if random.random()<self.p["sansa_pauza"]: self.pause_timer = float(random.randint(16,48))
                self.choose_new_target(is_night)
            if chased is None and other_ants and self.greet_cooldown <= 0:
                for o in other_ants:
                    if o is self or o.paralyzed_timer>0 or o.is_fleeing or o.greet_timer>0 or o.greet_cooldown>0 or not o.is_visible() or o.carrying_ball or o.carrying_nugget: continue
                    if 22 < math.hypot(o.x-self.x, o.y-self.y) < 46*max(self.s,o.s)/0.68:
                        self.greet_timer = o.greet_timer = float(random.randint(24,42)); self.greet_cooldown = o.greet_cooldown = float(random.randint(220,360)); self.greet_partner, o.greet_partner = o, self; break
            if dist_t > 1:
                ws = self.max_spd*(0.94 if chased else (0.74 if (self.has_sand or self.has_residue) else 0.78))*boost*(0.86 if (is_night and not self.is_gold) else 1.0)
                acc = damp(0.18 if chased else (0.15 if self.p["sprinter"] else 0.09), dt60); self.vx += (dx_t/dist_t*ws-self.vx)*acc; self.vy += (dy_t/dist_t*ws-self.vy)*acc
        if not pushing_heavy:
            if other_ants:
                for o in other_ants:
                    if o is self or not o.is_visible(): continue
                    md = 32*(self.s+o.s); dxo, dyo = self.x-o.x, self.y-o.y; do = math.hypot(dxo, dyo)
                    if 0.01 < do < md: pu = ((md-do)/md)*0.30*dt60; self.vx += dxo/do*pu; self.vy += dyo/do*pu
            if self.x < MIN_X+88: self.vx += (MIN_X+88-self.x)*0.065*dt60
            elif self.x > MAX_X-88: self.vx -= (self.x-(MAX_X-88))*0.065*dt60
            if self.y < MIN_Y+88: self.vy += (MIN_Y+88-self.y)*0.065*dt60
            elif self.y > MAX_Y-88: self.vy -= (self.y-(MAX_Y-88))*0.065*dt60
            spd_f, lim = math.hypot(self.vx, self.vy), self.max_spd*1.48*boost
            if spd_f > lim: self.vx, self.vy, spd_f = self.vx/spd_f*lim, self.vy/spd_f*lim, lim
            if spd_f > 0.22 and self.greet_timer<=0: step = norm_angle(math.atan2(self.vy, self.vx)-self.angle)*damp(0.24,dt60); self.angle = norm_angle(self.angle+step); trs = max(-8,min(8,step/dt))
            self.x, self.y = clamp_x(self.x+self.vx*dt60,14), clamp_y(self.y+self.vy*dt60,14)
        else: spd_f = push_anim_spd
        scan = math.sin(self.anim_time*4.5+self.scan_phase)*0.28 if self.pause_timer>0 else (math.sin(self.anim_time*10+self.scan_phase)*0.12 if self.greet_timer>0 else (0 if (self.is_fleeing or pushing_heavy) else math.sin(self.anim_time*4.8+self.scan_phase)*0.07))
        self.head_angle = norm_angle(self.head_angle+norm_angle(self.angle+trs*0.055+scan-self.head_angle)*min(1.0,13*dt))
        self.gaster_angle = norm_angle(self.gaster_angle+norm_angle(self.angle-math.sin(self.march_phase*math.pi)*(0.052 if spd_f>0.35 else 0.008)-self.gaster_angle)*min(1.0,9*dt))
        spd_s, eff_s = spd_f*60, self.s*self.ns; pspd = min(18,(spd_s/(20*eff_s))+2) if spd_s>6 else 4.2; lead = min(8.8*eff_s,(spd_s/pspd)*0.48) if spd_s>6 else 0
        self.march_phase = (self.march_phase+pspd*dt)%2.0; grp, sw_spd = int(self.march_phase)%2, pspd*1.38
        sway = math.sin(self.march_phase*math.pi)*(self.s if spd_s>10 else 0); self._bob_x, self._bob_y = -math.sin(self.angle)*sway, math.cos(self.angle)*sway
        for leg in self.legs:
            hx, hy = self._get_hip(leg["idx"], leg["side"]); ix, iy = self._get_ideal_foot(leg["side"], leg["idx"], leg["kut_off"], leg["raspon"], lead, trs)
            di, st = math.hypot(ix-leg["fx"], iy-leg["fy"]), math.hypot(leg["fx"]-hx, leg["fy"]-hy); mr = leg["l1"]+leg["l2"]-self.s
            if st > mr*1.4: leg["fx"], leg["fy"], leg["air"], leg["lift"] = ix, iy, False, 0.0; continue
            if not leg["air"] and ((leg["group"]==grp and di>(4.6 if spd_s>10 else 5.8)*eff_s) or st>mr): leg["air"], leg["t"], leg["sx"], leg["sy"], leg["tx"], leg["ty"] = True, 0.0, leg["fx"], leg["fy"], ix, iy
            if leg["air"]:
                leg["tx"], leg["ty"], leg["t"] = ix, iy, leg["t"]+sw_spd*dt
                if leg["t"]>=1: leg["t"], leg["fx"], leg["fy"], leg["air"], leg["lift"] = 1.0, ix, iy, False, 0.0
                else: t = leg["t"]; ez = t*t*(3-2*t); leg["fx"], leg["fy"], leg["lift"] = lerp(leg["sx"],leg["tx"],ez), lerp(leg["sy"],leg["ty"],ez), math.sin(t*math.pi)*5*eff_s
    def _layout(self):
        s, p = self.s, self.p; cx, cy = self.x+self._bob_x, self.y+self._bob_y
        prx, pry, grx, gry, zrx, zry = 14.5*s*p["prsa_rx"], 7.2*s*p["prsa_ry"], 10.8*s*p["glava_rx"], 8.8*s*p["glava_ry"], 19*s*p["zadak_rx"], 13*s*p["zadak_ry"]
        gx, gy = cx+math.cos(self.angle)*prx*0.96+math.cos(self.head_angle)*grx*0.96, cy+math.sin(self.angle)*prx*0.96+math.sin(self.head_angle)*grx*0.96
        pet_x, pet_y = cx-math.cos(self.angle)*prx, cy-math.sin(self.angle)*prx
        return cx, cy, prx, pry, gx, gy, grx, gry, pet_x, pet_y, pet_x-math.cos(self.gaster_angle)*(zrx*1.06+s), pet_y-math.sin(self.gaster_angle)*(zrx*1.06+s), zrx, zry
    def is_visible(self): return self.in_tunnel_timer <= 0 and not self.captured_by_boss and not self.captured_by_centipede
    def draw_shadow_low(self, surf):
        if not self.is_visible(): return
        s, p = self.s, self.p; sdx, sdy = 4*s*p["sjena_faktor"], 6*s*p["sjena_faktor"]
        cx,cy,prx,pry,gx,gy,grx,gry,_,_,zx,zy,zrx,zry = self._layout(); shw = _lw(2*s*p["debljina_nogu"])
        for leg in self.legs:
            hx, hy = self._get_hip(leg["idx"], leg["side"]); hx += self._bob_x+sdx*0.5; hy += self._bob_y+sdy*0.5
            fx, fy = clamp_reach(hx, hy, leg["fx"]+leg["lift"]*0.22, leg["fy"]+leg["lift"]*0.32, leg["l1"]+leg["l2"]-0.5)
            jx, jy = solve_ik(hx, hy, fx, fy, leg["l1"], leg["l2"], -leg["side"] if leg["idx"]==2 else leg["side"])
            pygame.draw.lines(surf, C_GROUND_SHADOW, False, [_pt(hx,hy), _pt(jx,jy), _pt(fx,fy)], shw)
        for ox,oy,rx,ry,a,tp in ((zx,zy,zrx,zry,self.gaster_angle,p["zadak_vrh"]),(cx,cy,prx,pry,self.angle,0),(gx,gy,grx,gry,self.head_angle,0)):
            pygame.draw.polygon(surf, C_GROUND_SHADOW, _pts(rot_oval_pts(ox+sdx, oy+sdy, rx, ry, a, tp, 8)))
    def draw_legs_low(self, surf):
        if not self.is_visible(): return
        s, p, dn = self.s, self.p, self.p["debljina_nogu"]; wf_o, wf, wt = _lw(4.5*s*dn), _lw(3*s*dn), _lw(2.2*s*dn)
        for leg in self.legs:
            hx, hy = self._get_hip(leg["idx"], leg["side"]); hx += self._bob_x; hy += self._bob_y; vis = leg["lift"]
            fx, fy = clamp_reach(hx, hy, leg["fx"]-vis*0.45, leg["fy"]-vis*0.72, leg["l1"]+leg["l2"]-0.5)
            jx, jy = solve_ik(hx, hy, fx, fy, leg["l1"], leg["l2"], -leg["side"] if leg["idx"]==2 else leg["side"])
            ph, pj, pf = _pt(hx,hy), _pt(jx,jy), _pt(fx,fy)
            pygame.draw.line(surf, p["zglob"], ph, pj, wf_o); pygame.draw.line(surf, p["bedro"], ph, pj, wf)
            pygame.draw.line(surf, p["zglob"], pj, pf, wt+1); pygame.draw.line(surf, p["potkoljenica"], pj, pf, wt)
    def draw_body_low(self, surf):
        if not self.is_visible(): return
        s, p, dn = self.s, self.p, self.p["debljina_nogu"]; cx,cy,prx,pry,gx,gy,grx,gry,px,py,zx,zy,zrx,zry = self._layout()
        bt, at = (21,0.23) if self.is_fleeing else ((22,0.28) if self.greet_timer>0 else ((9,0.24) if self.pause_timer>0 else (6.5,0.14)))
        ants_s = p["antena_skala"]*s
        for side in (-1,1):
            w = math.sin(self.anim_time*bt+side*1.5+self.scan_phase)*at; kx,ky = gx+math.cos(self.head_angle+side*0.42)*grx*0.72, gy+math.sin(self.head_angle+side*0.42)*grx*0.72
            a1 = self.head_angle+side*(0.34 if self.greet_timer>0 else 0.56)+w; jx,jy = kx+math.cos(a1)*13.5*ants_s, ky+math.sin(a1)*13.5*ants_s
            a2 = a1-side*(0.34 if self.greet_timer>0 else 0.48)+math.cos(self.anim_time*bt*1.35+side)*at
            pygame.draw.lines(surf, p["antena"], False, [_pt(kx,ky), _pt(jx,jy), _pt(jx+math.cos(a2)*14.5*ants_s, jy+math.sin(a2)*14.5*ants_s)], 1)
        cs = p["celjust_skala"]*s; oa = math.sin(self.anim_time*18+self.scan_phase)*(0.14 if (self.is_fleeing or self.enrage_timer>0) else 0.04)
        if self.has_sand or self.has_residue:
            mx, my = _pt(gx+math.cos(self.head_angle)*(grx*0.88+5.8*cs), gy+math.sin(self.head_angle)*(grx*0.88+5.8*cs)); rm = _lr(4.2*s if self.carry_grains>1 else 3.6*s)
            c_out = (40,68,28) if self.carry_grains>1 else ((132,96,58) if self.has_sand else (112,38,40))
            c_in  = (192,238,128) if self.carry_grains>1 else ((238,202,126) if self.has_sand else (216,84,76))
            pygame.draw.rect(surf, c_out, (mx-rm, my-rm, rm*2, rm*2)); pygame.draw.rect(surf, c_in, (mx-rm+1, my-rm+1, max(1,rm), max(1,rm)))
        for side in (-1,1):
            bx,by = gx+math.cos(self.head_angle+side*0.35)*grx*0.80, gy+math.sin(self.head_angle+side*0.35)*grx*0.80
            pygame.draw.lines(surf, p["celjust"], False, [_pt(bx,by), _pt(bx+math.cos(self.head_angle+side*(0.48+oa))*5.8*cs, by+math.sin(self.head_angle+side*(0.48+oa))*5.8*cs), _pt(bx+math.cos(self.head_angle+side*(0.10+oa*0.8))*10*cs, by+math.sin(self.head_angle+side*(0.10+oa*0.8))*10*cs)], _lw(2.2*s*dn))
        gp = _pts(rot_oval_pts(zx,zy,zrx,zry,self.gaster_angle,p["zadak_vrh"],8)); pygame.draw.polygon(surf,p["zadak"],gp); pygame.draw.polygon(surf,p["zadak_rub"],gp,1)
        for lx,hw in (((zrx*0.36,zry*0.80),(0,zry*0.90),(-zrx*0.36,zry*0.72)) if p["broj_pruga"]>=3 else ((zrx*0.28,zry*0.85),(-zrx*0.18,zry*0.86))):
            pygame.draw.lines(surf, p["zadak_pruga"], False, _pts(curved_stripe_pts(zx,zy,lx,hw,2.2*s,self.gaster_angle)), _lw(2*s))
        pygame.draw.polygon(surf, p["zadak_odsjaj"], _pts(rot_oval_pts(zx-1.8*s,zy-2.6*s,zrx*0.44,zry*0.24,self.gaster_angle,n=6)))
        pp = _pts(rot_oval_pts(px,py,5.2*s,3.4*s,self.angle,n=6)); pygame.draw.polygon(surf,p["prsa"],pp); pygame.draw.polygon(surf,p["prsa_rub"],pp,1)
        tp = _pts(rot_oval_pts(cx,cy,prx,pry,self.angle,n=8)); pygame.draw.polygon(surf,p["prsa"],tp); pygame.draw.polygon(surf,p["prsa_rub"],tp,1)
        pygame.draw.polygon(surf, p["prsa_odsjaj"], _pts(rot_oval_pts(cx-s,cy-1.8*s,prx*0.50,pry*0.26,self.angle,n=6)))
        hp = _pts(rot_oval_pts(gx,gy,grx,gry,self.head_angle,n=8)); pygame.draw.polygon(surf,p["glava"],hp); pygame.draw.polygon(surf,p["glava_rub"],hp,1)
        ec = (252,82,62) if self.enrage_timer>0 else p["oko"]
        for side in (-1,1):
            ox, oy = _pt(gx+math.cos(self.head_angle+side*1.05)*grx*0.58, gy+math.sin(self.head_angle+side*1.05)*gry*0.72)
            safe_set_at(surf, ox, oy, ec)# ==================== UPGRADED 2.5D PIXEL ART APEX TITAN SCORPION ====================
class Segment:
    def __init__(self, x, y, length, radius, angle=0.0):
        self.x, self.y, self.length, self.radius, self.angle = clamp_x(x), clamp_y(y), length, radius, angle

class ScorpionLeg25D:
    def __init__(self, index, pair, side, seg_idx, local_root, rest_local, group):
        self.index, self.pair, self.side, self.seg_idx = index, pair, side, seg_idx
        self.local_root, self.rest_local, self.group = local_root, rest_local, group
        dx, dy = rest_local[0]-local_root[0], rest_local[1]-local_root[1]
        self.rest_angle, self.rest_dist, self.max_sector = math.atan2(dy, dx), math.hypot(dx, dy), 0.44
        self.foot_x = self.foot_y = self.foot_z = self.start_x = self.start_y = self.target_x = self.target_y = 0.0
        self.stepping = False; self.pending_delay = -1.0; self.step_progress = self.lift_height = 0.0
    def _seg_ref(self, sc): return sc.spine[min(self.seg_idx, len(sc.spine)-1)]
    def l2w(self, sc, lx, ly):
        seg = self._seg_ref(sc); c, s = math.cos(seg["a"]), math.sin(seg["a"]); k = sc.scale
        return seg["x"]+(lx*c-ly*s)*k, seg["y"]+(lx*s+ly*c)*k
    def w2l(self, sc, wx, wy):
        seg = self._seg_ref(sc); dx, dy = (wx-seg["x"])/max(0.1, sc.scale), (wy-seg["y"])/max(0.1, sc.scale)
        c, s = math.cos(-seg["a"]), math.sin(-seg["a"]); return dx*c-dy*s, dx*s+dy*c
    def reset(self, sc):
        wx, wy = self.l2w(sc, *self.rest_local)
        self.foot_x = self.target_x = self.start_x = wx; self.foot_y = self.target_y = self.start_y = wy
        self.foot_z = self.lift_height = self.step_progress = 0.0; self.stepping = False; self.pending_delay = -1.0
    def clamp_sector(self, sc, wx, wy):
        lx, ly = self.w2l(sc, wx, wy); dx, dy = lx-self.local_root[0], ly-self.local_root[1]
        ca = self.rest_angle + clamp(angle_diff(self.rest_angle, math.atan2(dy, dx)), -self.max_sector, self.max_sector)
        cd = clamp(math.hypot(dx, dy), self.rest_dist*0.72, self.rest_dist*1.16)
        return self.l2w(sc, self.local_root[0]+math.cos(ca)*cd, self.local_root[1]+math.sin(ca)*cd)
    def desired(self, sc, lead=0.14):
        rl = clamp(sc.angular_vel*(lead*0.85), -0.35, 0.35); cr, sr = math.cos(rl), math.sin(rl)
        rx_l, ry_l = self.rest_local; wx, wy = self.l2w(sc, rx_l*cr-ry_l*sr, rx_l*sr+ry_l*cr)
        ldx, ldy = sc.vx_l*lead, sc.vy_l*lead; lmag = math.hypot(ldx, ldy); max_l = self.rest_dist*0.42*sc.scale
        if lmag > max_l and lmag > 1e-4: ldx, ldy = ldx/lmag*max_l, ldy/lmag*max_l
        return self.clamp_sector(sc, wx+ldx, wy+ldy)
    def start_step(self, tx, ty, delay=0.0):
        if delay > 0.0: self.pending_delay = delay; self.target_x, self.target_y = tx, ty
        else:
            self.start_x, self.start_y = self.foot_x, self.foot_y; self.target_x, self.target_y = tx, ty
            self.stepping = True; self.pending_delay = -1.0; self.step_progress = 0.0
    def update(self, dt, sc, step_speed=11.0):
        if self.pending_delay >= 0.0 and not self.stepping:
            self.pending_delay -= dt
            if self.pending_delay <= 0.0: self.start_step(*self.desired(sc, 0.13), 0.0)
        if self.stepping:
            if self.step_progress < 0.70:
                nx, ny = self.desired(sc, 0.12)
                self.target_x = lerp(self.target_x, nx, min(1.0, dt*14.0)); self.target_y = lerp(self.target_y, ny, min(1.0, dt*14.0))
            self.step_progress += dt * step_speed
            if self.step_progress >= 1.0:
                self.step_progress = 1.0; self.stepping = False; self.foot_x, self.foot_y = self.target_x, self.target_y; self.foot_z = self.lift_height = 0.0
                if not sc.is_burrowed and sc.leap_state != "leaping":
                    wx, wy = self.foot_x * PX, self.foot_y * PX
                    if sc.is_magma: footprints.append(ParticleDot(wx, wy, 0, 0, (240,84,34), 6, 80, True))
                    else:
                        for dr in blood_drops:
                            if math.hypot(wx-dr.x, wy-dr.y) < 18:
                                if len(footprints) < 50: footprints.append(ParticleDot(wx, wy, 0, 0, dr.color, 4, 100))
                                break
                    if self.pair == 1 and self.side == 1: play_snd(snd_step, 130)
            else:
                st = ease_in_out_quint(self.step_progress); self.foot_x = lerp(self.start_x, self.target_x, st); self.foot_y = lerp(self.start_y, self.target_y, st)
                self.lift_height = (math.sin(self.step_progress*math.pi)**0.85)*11.5*sc.scale; self.foot_z = self.lift_height
        else:
            self.foot_z = self.lift_height = 0.0
        rx, ry = self.l2w(sc, *self.local_root); max_phys = self.rest_dist * 1.24 * sc.scale
        dx, dy = self.foot_x - rx, self.foot_y - ry; d = math.hypot(dx, dy)
        if d > max_phys and d > 1e-4:
            self.foot_x, self.foot_y = rx + (dx/d)*max_phys, ry + (dy/d)*max_phys
            if not self.stepping: self.start_step(*self.desired(sc, 0.12), 0.0)
    def pose_3d(self, sc, body_z, pitch, roll):
        k = sc.scale; tl = self.rest_dist*1.38*k; l1, l2, l3 = tl*0.39, tl*0.34, tl*0.27
        rx, ry = self.l2w(sc, *self.local_root); rz = max(2.5, body_z+self.local_root[0]*0.12*pitch+self.local_root[1]*0.18*roll); fx, fy, fz = self.foot_x, self.foot_y, self.foot_z
        if sc.leap_state == "leaping":
            sp = lerp(0.86, 1.14, math.sin(sc.leap_t*math.pi)); fx, fy = self.l2w(sc, self.rest_local[0]*sp, self.rest_local[1]*sp); fz = max(2.0, body_z-(14.0 if self.pair>=3 else 9.0)*k)
        max_r = (l1 + l2 + l3) * 0.94; dx, dy = fx - rx, fy - ry; d = math.hypot(dx, dy)
        if d > max_r and d > 1e-4: fx, fy = rx + (dx/d)*max_r, ry + (dy/d)*max_r
        fb = sc.breath_phase*0.04 + (0.30*(self.lift_height/max(1.0,11.5*k)) if self.stepping else 0.0) + (math.sin(sc.slam_anim_t*math.pi)*(0.34 if self.pair<=2 else 0.16) if sc.slam_anim_t>0 else 0.0)
        j1, j2 = solve_3seg_ik_25d((rx,ry,rz), (fx,fy,fz), l1, l2, l3, fb); return (rx,ry,rz), j1, j2, (fx,fy,fz)

class Scorpion:
    CLAW_SCALE = 0.85
    def __init__(self, x, y):
        self.evo_level, self.bugs_eaten, self.evo_xp, self.total_xp, self.pulse_phase = 1, 0, 0.0, 0.0, 0.0
        self.is_crowned = False; self.is_overlord = False; self.has_mantis_buff = False; self.has_vespa_buff = False
        self.max_hp = self.hp = 100.0; self.hunger_drain_mult = self.xp_mult = 1.0
        self.ctrl_sprint = False  # L3/R3 +50% Sprint (samo kontroler!)
        self.invulnerable_timer = self.boss_hit_cooldown = self.dna_fail_timer = self.slam_cooldown = 0.0
        self.poison_timer = self.claw_spark_timer = self.webbed_timer = 0.0
        self.cocoon_timer = 0.0; self.cocoon_max = 3.0; self.cocoon_tick_acc = 0.0; self.cocoon_ticks_done = 0
        self.cocoon_pos = (x, y); self.cocoon_wrap_prog = 0.0; self.cocoon_sway_t = 0.0
        self._slam_was_ready = True
        self.leap_state = None; self.leap_charge = 0.0; self._charge_rumble_cd = 0.0
        self.leap_touch_start = self.leap_aim_pos = self.leap_start_pos = self.leap_end_pos = (x, y)
        self.leap_t = 0.0; self.leap_dur = 0.42; self.leap_z = 0.0
        self.max_hunger = self.hunger = 1800.0; self.auto_hunting = False; self.auto_hunt_target = None
        self.ambush_timer = self.heat = 0.0; self.max_heat = 100.0; self.is_magma, self.magma_timer = False, 0.0
        self.frenzy, self.frenzy_tier, self.frenzy_hold_timer = 0.0, 0, 0.0
        self.is_idle = self.is_burrowed = self.is_overdrive = self.is_feasting = self.feasting_gold = self.is_stinging = False
        self.idle_stand_ticks = self.idle_stretch_timer = self.tail_whip_timer = self.feast_timer = self.ambush_cooldown = self.slam_timer = 0.0
        self.feast_target = self.sting_target = (0, 0); self.feast_angle = 0.0; self.feast_bug_color = (240, 234, 224)
        self.feasting_boss = self.feasting_centipede = self.ambush_target = None
        self.sting_progress, self._sting_hit_done, self._feast_ticks_done = 0.0, False, set()
        self.breath_timer, self.breath_anim = random.uniform(6.5, 10), 0.0
        self.time_acc = self.breath_phase = self.vx_l = self.vy_l = self.angular_vel = 0.0
        self.tail_sway_pos = self.tail_sway_vel = self.idle_flick_t = 0.0; self.idle_flick_cd = random.uniform(3.5, 6.5)
        self.body_pitch = self.body_roll = self.body_sway_z = self.burrow_depth = self.slam_anim_t = 0.0
        self.base_z = 9.5; self.seg_len = 10; self.spine = []; self.segments = []; self.legs = []; self.limbs = []; self.active_group = 0
        rng_m = random.Random(303)
        self.mound_shape = [rng_m.uniform(0.91, 1.11) for _ in range(14)]
        self.mound_pebbles = [(rng_m.uniform(0, math.tau), rng_m.uniform(0.55, 1.18), rng_m.choice((1, 1, 2))) for _ in range(14)]
        self.sh_ck = (1, 0, 1); self.sh_lo_sz = 136; self.sh_hi_sz = 272
        self.sh_lo = pygame.Surface((self.sh_lo_sz, self.sh_lo_sz)).convert()
        self.sh_hi = pygame.Surface((self.sh_hi_sz, self.sh_hi_sz)).convert(); self.sh_hi.set_colorkey(self.sh_ck)
        self.rebuild_skeleton(x, y)

    def _evo_scale(self): return lerp(0.62, 1.16, clamp((min(100, self.evo_level) - 1) / 99.0, 0.0, 1.0))
    @property
    def evo_f(self): return clamp((min(100, self.evo_level) - 1) / 99.0, 0.0, 1.0)
    @property
    def active_form_key(self):
        if mercy_timer > 0: return "DOWNED"
        if self.is_magma: return "MAGMA"
        if self.is_overlord: return "OVERLORD"
        if self.is_crowned: return "CROWN"
        if self.is_overdrive: return "OVERDRIVE"
        return "NORMAL"
    @property
    def active_led_rgb(self):
        if mercy_timer > 0: return FORM_LED_COLORS["DOWNED"]
        if self.poison_timer > 0 and not self.is_magma: return FORM_LED_COLORS["POISON"]
        k = self.active_form_key; base = FORM_LED_COLORS.get(k, (210, 226, 255))
        if k == "MAGMA":
            fl = 0.85 + 0.15 * math.sin(self.time_acc * 14.0)
            return (int(base[0]*fl), int(base[1]*fl), int(base[2]*fl))
        return base
    @property
    def pal(self):
        fk = self.active_form_key
        if self.poison_timer > 0 and not self.is_magma and mercy_timer <= 0:
            p = dict(SCORPION_FORMS["POISON"]); bp = SCORPION_FORMS[fk]
            p["spikes"] = bp["spikes"]; p["gold"] = bp["gold"]; p["overlord"] = bp["overlord"]; return p
        return SCORPION_FORMS[fk]

    def _sync_segments_from_spine(self):
        k = self.scale; rads = (11.5, 11.5, 12.2, 12.0, 11.0, 9.6, 8.2)
        if len(self.segments) != len(self.spine):
            self.segments = [Segment(nd["x"]*PX, nd["y"]*PX, self.seg_len, rads[i]*k*PX*0.65, nd["a"]) for i, nd in enumerate(self.spine)]
        else:
            for i, nd in enumerate(self.spine):
                sg = self.segments[i]; sg.x, sg.y, sg.angle = nd["x"]*PX, nd["y"]*PX, nd["a"]; sg.radius = rads[i]*k*PX*0.65
    def _solve_spine(self):
        for i, sp0 in enumerate((9.1, 7.5, 7.5, 7.1, 6.9, 6.3), start=1):
            prev, cur = self.spine[i-1], self.spine[i]; dx, dy = prev["x"]-cur["x"], prev["y"]-cur["y"]
            if math.hypot(dx, dy) > 0.001:
                cur["a"] = norm_angle(prev["a"] + clamp(angle_diff(prev["a"], math.atan2(dy, dx)), -0.18, 0.18))
                sp = sp0*self.scale; cur["x"] = prev["x"]-math.cos(cur["a"])*sp; cur["y"] = prev["y"]-math.sin(cur["a"])*sp
        self._sync_segments_from_spine()
    def nudge_head(self, dx_w, dy_w):
        h = self.spine[0]; h["x"] = clamp_x(h["x"]*PX + dx_w, 25)*_SI; h["y"] = clamp_y(h["y"]*PX + dy_w, 25)*_SI; self._solve_spine()
    def reset_legs(self):
        for lg in self.legs: lg.reset(self)
    def set_pose(self, wx, wy, ang):
        lx, ly = clamp_x(wx, 35)*_SI, clamp_y(wy, 35)*_SI; self.scale = self._evo_scale(); self.spine = []
        for d_off in (0.0, 9.1, 16.6, 24.1, 31.2, 38.1, 44.4):
            dist = d_off * self.scale; self.spine.append({"x": lx-math.cos(ang)*dist, "y": ly-math.sin(ang)*dist, "a": ang})
        self._sync_segments_from_spine(); self.reset_legs()
    def rebuild_skeleton(self, x, y):
        ang = self.spine[0]["a"] if self.spine else -math.pi*0.5; self.scale = self._evo_scale()
        lx, ly = clamp_x(x, 35)*_SI, clamp_y(y, 35)*_SI; self.seg_len = int(round(9.0*self.scale*PX))
        self.spine = [{"x": lx-math.cos(ang)*d*self.scale, "y": ly-math.sin(ang)*d*self.scale, "a": ang} for d in (0.0,9.1,16.6,24.1,31.2,38.1,44.4)]
        leg_specs = ((1,-1,1,(3.0,-8.6),(21.0,-25.5),0),(1,1,1,(3.0,8.6),(21.0,25.5),1),(2,-1,2,(1.0,-9.4),(8.5,-32.5),1),(2,1,2,(1.0,9.4),(8.5,32.5),0),
                     (3,-1,3,(-0.6,-9.4),(-6.5,-33.0),0),(3,1,3,(-0.6,9.4),(-6.5,33.0),1),(4,-1,4,(-2.4,-8.6),(-20.5,-27.0),1),(4,1,4,(-2.4,8.6),(-20.5,27.0),0))
        self.legs = [ScorpionLeg25D(i, *sp) for i, sp in enumerate(leg_specs)]
        self._sync_segments_from_spine(); self.reset_legs()

    def get_body_circles(self): return [(s.x, s.y, s.radius) for s in self.segments]
    def get_front_circles(self):
        h = self.segments[0]; ck, sk = math.cos(h.angle), math.sin(h.angle); r = h.radius + 4.0
        return ((h.x, h.y, r), (h.x + ck*14.0*self.scale*PX*0.5, h.y + sk*14.0*self.scale*PX*0.5, r*0.85), (self.segments[1].x, self.segments[1].y, self.segments[1].radius+2.0))
    def hits_circle(self, cx, cy, hit_radius): return circle_hits_list(cx, cy, hit_radius, self.get_body_circles())
    def hits_circles(self, clist, extra=0.0): return circles_overlap(self.get_body_circles(), clist, extra)
    def front_hits_circles(self, clist, extra=0.0): return circles_overlap(self.get_front_circles(), clist, extra)

    def xp_for_next_level(self): return 100.0 if self.evo_level < 100 else min(1200.0, 100.0 + (self.evo_level - 100)*15.0)
    def get_paragon_bonuses(self):
        over = max(0, self.evo_level - 100); t5, t10 = over//5, over//10
        return {"t5":t5,"t10":t10,"hp":3.0*t5,"dmg":1.0+min(0.40,0.01*t5),"spd":1.0+min(0.15,0.01*t10),"hf":1.0+min(0.30,0.02*t10),"rad":1.0+min(0.25,0.02*t10)}
    def get_base_dmg_mult(self): return (1.15 if self.has_mantis_buff else 1.0) * self.get_paragon_bonuses()["dmg"]
    def recalc_stats(self, add_hp_delta=False):
        old_max = self.max_hp; pb = self.get_paragon_bonuses()
        self.max_hp = (100.0 + sum(r["hp"] for r in CYBER_BOSS_REWARDS[:bosses_defeated])
                       + (50.0 if self.is_crowned else 0.0) + (35.0 if self.has_mantis_buff else 0.0)
                       + (40.0 if self.has_vespa_buff else 0.0) + (75.0 if self.is_overlord else 0.0) + pb["hp"])
        self.hunger_drain_mult = max(0.25, 1.0 - sum(r["hung"] for r in CYBER_BOSS_REWARDS[:bosses_defeated]) - (0.25 if self.is_crowned else 0.0))
        self.xp_mult = 1.0 + sum(r["xp"] for r in CYBER_BOSS_REWARDS[:bosses_defeated])
        if add_hp_delta and self.max_hp > old_max: self.hp = min(self.max_hp, self.hp + (self.max_hp - old_max))
    def add_xp(self, pts):
        pts = max(0.0, float(pts)); self.total_xp += pts; self.evo_xp += pts
        while self.evo_xp >= self.xp_for_next_level(): self.evo_xp -= self.xp_for_next_level(); self.evolve_by(1)
    def gain_ant_xp(self): self.bugs_eaten += 1; self.add_xp(20.0 * self.xp_mult)
    def apply_royal_crown(self, refill=False):
        self.is_crowned = True; self.recalc_stats(False)
        if refill: self.hp = self.max_hp; self.hunger = self.max_hunger
    def apply_mantis_buff(self, refill=False):
        self.has_mantis_buff = True; self.recalc_stats(False)
        if refill: self.hp = self.max_hp; self.hunger = self.max_hunger
    def apply_vespa_buff(self, refill=False):
        self.has_vespa_buff = True; self.recalc_stats(False)
        if refill: self.hp = self.max_hp; self.hunger = self.max_hunger
    def apply_apex_overlord(self, refill=False):
        self.is_overlord = True; self.recalc_stats(False)
        if refill: self.hp = self.max_hp; self.hunger = self.max_hunger
    def dna_bonus(self, base): return int(math.ceil(base*(1.10 if self.is_crowned else 1.0)))
    def get_hitbox_bonus(self): return min(14.0, min(100, self.evo_level)*0.14)
    def get_frenzy_tier(self): return 3 if self.frenzy>=90 else (2 if self.frenzy>=60 else (1 if self.frenzy>=25 else 0))
    def get_frenzy_mults(self):
        t = self.get_frenzy_tier(); pb = self.get_paragon_bonuses()
        spd_m = (1.0,1.12,1.24,1.36)[t]*(1.05 if self.is_crowned else 1.0)*(1.08 if self.has_vespa_buff else 1.0)*pb["spd"]
        dmg_m = (1.0,1.15,1.30,1.50)[t]*self.get_base_dmg_mult()
        heat_m = (1.0,1.25,1.50,1.85)[t]*(1.10 if self.has_vespa_buff else 1.0)*pb["hf"]
        return {"tier":t,"label":("CALM","HUNT","FRENZY","APEX!")[t],"tag":("x1.0","x1.5","x2.0","x3.0")[t],
                "dna":(1.0,1.5,2.0,3.0)[t],"speed":spd_m,"heat":heat_m,"dmg":dmg_m,"heal":(1.0,1.15,1.30,1.50)[t]}
    def add_frenzy(self, amt):
        pb = self.get_paragon_bonuses(); ot = self.get_frenzy_tier()
        self.frenzy = min(100.0, self.frenzy + amt*pb["hf"]*(1.15 if self.has_mantis_buff else 1.0)); self.frenzy_hold_timer = 2.2
        nt = self.get_frenzy_tier(); self.frenzy_tier = nt
        if nt > ot:
            h = self.segments[0]; col = ((244,196,86),(228,122,216),(248,224,92))[nt-1]
            spawn_float_text(h.x, h.y-42, ("HUNT x1.5!","FRENZY x2.0!","APEX x3.0!")[nt-1], col, 1.12, 60)
            shockwaves.append([h.x, h.y, 6, 95+nt*25, col]); play_snd(snd_frenzy); haptic(85, 180, low=0.35, high=0.72)
    def apply_webbed(self, dur=3.0):
        if self.is_magma or self.leap_state == "leaping" or self.cocoon_timer > 0 or mercy_timer > 0: return
        self.webbed_timer = max(self.webbed_timer, float(dur)*(0.50 if self.is_overlord else 1.0))
        play_snd(snd_webbed, 200); haptic(65, 150, low=0.28, high=0.55); h = self.segments[0]
        emit_particles(h.x, h.y, (232,232,244), 10, 0.9); spawn_float_text(h.x, h.y-34, "WEBBED!", (238,238,250), 0.96, 44)
    def start_cocoon(self, dur=3.0):
        if self.cocoon_timer > 0 or mercy_timer > 0: return
        if self.feasting_centipede is not None: self.feasting_centipede.captured_by_player = False; self.feasting_centipede = None
        self.is_feasting = self.is_stinging = self.is_burrowed = False; self.feasting_boss = None; self.leap_state = None
        self.webbed_timer = 0.0; self.cocoon_timer = self.cocoon_max = float(dur)
        self.cocoon_tick_acc = 0.0; self.cocoon_ticks_done = 0; self.cocoon_wrap_prog = self.cocoon_sway_t = 0.0
        h = self.segments[0]; self.cocoon_pos = (clamp_x(h.x, 48), clamp_y(h.y, 48))
        play_snd(snd_webbed); play_snd(snd_sp_hiss); add_shake(18); haptic(220, 240, low=0.75, high=0.82)
        spawn_float_text(h.x, h.y-44, "WRAPPED IN SILK!", (248,244,252), 1.12, 54)
    def apply_poison(self, dmg=None, dur=None, from_boss=False, killer="CENTIPEDE"):
        if mercy_timer > 0 or self.invulnerable_timer > 0 or self.leap_state == "leaping" or self.cocoon_timer > 0: return
        self.frenzy = self.frenzy_hold_timer = 0.0; self.frenzy_tier = 0
        eff_dur = (float(dur) if dur is not None else 5.0) * (0.50 if self.is_overlord else 1.0)
        eff_dmg = float(dmg) if dmg is not None else (8.0 if self.is_overlord else 15.0)
        self.poison_timer = max(self.poison_timer, eff_dur)
        self.take_damage(eff_dmg, from_boss, killer); play_snd(snd_poison)
        h = self.segments[0]; emit_particles(h.x, h.y, UI_VENOM, 16, 1.15); spawn_float_text(h.x, h.y-36, f"POISONED! -{int(round(eff_dmg))} HP", UI_VENOM, 1.04, 56)
    def add_heat(self, amt):
        if not self.is_magma:
            self.heat = min(self.max_heat, self.heat + amt*0.75*(1.20 if weather.mode=="SAND" else 1.0)*self.get_frenzy_mults()["heat"])
            if self.heat >= self.max_heat:
                self.is_magma, self.magma_timer, self.heat, self.webbed_timer = True, 600.0, self.max_heat, 0.0
                play_snd(snd_charge); add_shake(25); haptic(450, 255, low=0.95, high=0.85); h = self.segments[0]
                shockwaves.append([h.x, h.y, 0, 320, (242,136,52)]); emit_magma_embers(h.x, h.y, 28); spawn_float_text(h.x, h.y-36, "MELTDOWN!", (248,224,86), 1.22, 68)
    def start_burrow_leap(self, tx, ty):
        global leaps_used
        leaps_used += 1; h = self.segments[0]; dist = math.hypot(tx-h.x, ty-h.y)
        self.leap_state = "leaping"; self.is_burrowed = False; self.burrow_depth = 0.0; self.is_idle = False; self.is_stinging = False
        self.leap_start_pos = (h.x, h.y); self.leap_end_pos = (clamp_x(tx, 28), clamp_y(ty, 28))
        self.leap_t = 0.0; self.leap_dur = max(0.32, min(0.54, 0.24 + dist/1800.0)) * (0.82 if self.has_vespa_buff else 1.0)
        self.spine[0]["a"] = math.atan2(ty-h.y, tx-h.x); self._sync_segments_from_spine()
        play_snd(snd_leap); play_snd(snd_burrow); haptic(155, 210, low=0.62, high=0.48); add_shake(8)
        emit_particles(h.x, h.y, (132,112,88), 22, 1.5); shockwaves.append([h.x, h.y, 6.0, 95.0, (226,62,74)])
    def _finish_burrow_leap(self, bugs_list):
        global dna_collected, hitstop_timer, queen_cooldown_sec
        lx, ly = self.leap_end_pos; self.leap_state = None; self.leap_charge = self.leap_z = 0.0
        self.spine[0]["x"], self.spine[0]["y"] = lx*_SI, ly*_SI; self._solve_spine(); self.reset_legs(); hitstop_timer = 0.05
        pb = self.get_paragon_bonuses(); ov_l = 1.25 if self.is_overlord else 1.0; rad_m = ov_l * pb["rad"]
        play_snd(snd_slam); add_shake(24); haptic(320, 255, low=1.0, high=0.88)
        emit_particles(lx, ly, (146,122,94), 26, 1.55); emit_particles(lx, ly, (232,62,74), 16, 1.3)
        shockwaves.append([lx, ly, 8.0, 175.0*rad_m, (232,62,74)])
        if len(ground_cracks) < 6: ground_cracks.append(GroundCrackEffect(lx, ly, int(150*rad_m), is_magma=self.is_magma, is_red=True, ang=self.spine[0]["a"]))
        fm = self.get_frenzy_mults(); cs = 1.15 if self.is_crowned else 1.0; blast_r = 128.0*rad_m
        if scout_wasp is not None and not scout_wasp.downed and math.hypot(scout_wasp.x - lx, scout_wasp.y - ly) < blast_r + 36.0:
            scout_wasp.hit_by_leap()
        if mantis_leaf_omen is not None and not mantis_leaf_omen.vortex_active:
            mantis_leaf_omen.trigger_vortex(lx, ly)
        surv_mw = []
        for mw in mini_wasps:
            if math.hypot(mw[0] - lx, mw[1] - ly) < blast_r + 24.0: emit_particles(mw[0], mw[1], (248,196,58), 8, 1.0)
            else: surv_mw.append(mw)
        mini_wasps[:] = surv_mw
        for lb in list(ladybugs):
            if lb.alive and lb.flight_state == "ground" and circle_hits_list(lx, ly, blast_r, lb.get_hit_circles()): lb.shatter_shell(); lb.consume(self)
        for cp in list(centipedes):
            if cp.alive and circle_hits_list(lx, ly, blast_r, cp.get_hit_circles()): cp.kill_and_reward(self, via_leap=True)
        ants_hit = 0
        for b in bugs_list:
            if b.is_visible() and circle_hits_list(lx, ly, blast_r, b.get_hit_circles()):
                ants_hit += 1; spill_blood(b.x, b.y, b.blood_col, 10, 4.8)
                if random.random() < 0.20 or b.is_gold: dna_pickups.append(DNAPickup(b.x, b.y))
                self.add_frenzy(26.0 if b.is_gold else 10.0); fm2 = self.get_frenzy_mults()
                if b.is_gold:
                    self.bugs_eaten += 1; dg = self.dna_bonus(int(round(14*fm2["dna"]))); dna_collected = min(100, dna_collected+dg)
                    self.hp = min(self.max_hp, self.hp+35*fm2["heal"]); self.hunger = self.max_hunger; queen_cooldown_sec = 35.0; self.evolve_by(1)
                else:
                    dg = self.dna_bonus(int(round(3*fm2["dna"]))); dna_collected = min(100, dna_collected+dg)
                    self.hp = min(self.max_hp, self.hp+8*fm2["heal"]); self.hunger = min(self.max_hunger, self.hunger+300); self.gain_ant_xp()
                self.add_heat(8); b.respawn(get_day_blend(play_time_ms) < 0.35)
        if ants_hit > 0: spawn_float_text(lx, ly-32, f"CRUSHED x{ants_hit}!", (244,98,108), 1.02, 46)
        if active_boss and active_boss.state != "captured":
            hc = active_boss.get_hit_circles(air_ok=True) if (getattr(active_boss,"is_vespa",False) or getattr(active_boss,"is_mantis",False)) else active_boss.get_hit_circles()
            if hc and circle_hits_list(lx, ly, blast_r, hc):
                is_rico = (getattr(active_boss, "is_mantis", False) and active_boss.state == "crossed_guard")
                if not is_rico: self.add_frenzy(14.0); self.add_heat(18)
                active_boss.take_leap_hit(self.is_magma, fm["dmg"]*cs*ov_l)
    def trigger_slam(self, bugs_list):
        global dna_collected, slams_used, taragoliath_summon_timer
        if mercy_timer > 0 or self.slam_cooldown > 0 or self.leap_state is not None or self.cocoon_timer > 0: return
        head = self.segments[0]
        if dna_collected < SLAM_COST:
            self.dna_fail_timer = 30.0; spawn_float_text(head.x, head.y-28, "NO DNA!", (242,102,102), 0.9, 40); play_snd(snd_catch); haptic(40, 90); return
        dna_collected -= SLAM_COST; slams_used += 1; self.slam_timer = 25.0; self.slam_anim_t = 0.001
        self.slam_cooldown = 1.0 if self.is_overlord else 1.5
        if self.webbed_timer > 0:
            self.webbed_timer = 0.0; emit_particles(head.x, head.y, (238,238,250), 14, 1.1); spawn_float_text(head.x, head.y-44, "BROKE FREE!", (238,238,250), 0.90, 38)
        pb = self.get_paragon_bonuses(); fm, cs = self.get_frenzy_mults(), (1.15 if self.is_crowned else 1.0)
        play_snd(snd_slam); haptic(270, 255, low=1.0, high=0.72); add_shake(24 if self.is_magma else 20)
        ix, iy = clamp_x(head.x + math.cos(head.angle)*60), clamp_y(head.y + math.sin(head.angle)*60)
        if len(ground_cracks) < 6: ground_cracks.append(GroundCrackEffect(ix, iy, int(155*cs*pb["rad"]), self.is_magma, self.is_crowned, ang=head.angle))
        if self.is_crowned: emit_particles(ix, iy, UI_GOLD, 12, 1.1)
        spawn_float_text(ix, iy-16, "SLAM!", UI_GOLD if (self.is_magma or self.is_crowned) else (138,236,158), 1.05, 42)
        self.add_heat(15); emit_alarm(ix, iy)
        silk_traps[:] = [st for st in silk_traps if math.hypot(st.x-ix, st.y-iy) > 150*pb["rad"]]
        if mantis_leaf_omen is not None and not mantis_leaf_omen.vortex_active: mantis_leaf_omen.trigger_vortex(ix, iy)
        if (teaser_spider is not None and teaser_spider.state=="hidden" and not taragoliath_defeated and active_boss is None and taragoliath_summon_timer<=0 and get_day_blend(play_time_ms)<0.35 and weather.mode=="RAIN"):
            taragoliath_summon_timer = 2.1; play_snd(snd_sp_hiss); add_shake(16); haptic(200, 220); shockwaves.append([teaser_spider.cx, teaser_spider.cy, 8.0, 220.0, (224,52,64)])
        sr = (260 if self.is_magma else 240)*cs*pb["rad"]
        surv_mw = []
        for mw in mini_wasps:
            if math.hypot(mw[0]-ix, mw[1]-iy) < sr*0.72: emit_particles(mw[0], mw[1], (248,196,58), 7, 0.9)
            else: surv_mw.append(mw)
        mini_wasps[:] = surv_mw
        for h in anthills:
            if h.active and math.hypot(h.x-ix, h.y-iy) < 115:
                h.take_damage(2)
                if h.theme["species"] in ("red", "orange"):
                    for b in bugs_list:
                        if b.p["agresivan"] and b.is_visible() and math.hypot(b.x-h.x, b.y-h.y) < 240: b.enrage_timer = 300.0
                    spawn_float_text(h.x, h.y-26, "SOLDIERS!", (244,118,74), 0.84, 46)
        for lb in ladybugs:
            if lb.alive and lb.flight_state=="ground" and lb.armor_hp>0 and circle_hits_list(ix, iy, sr, lb.get_hit_circles()): lb.hit_by_slam(self.is_magma)
        for cp in centipedes:
            if cp.alive and not cp.captured_by_player and circle_hits_list(ix, iy, sr, cp.get_hit_circles()): cp.trigger_slam_bolt(ix, iy)
        for b in bugs_list:
            if not b.is_visible(): continue
            d = math.hypot(b.x-ix, b.y-iy)
            if d < sr:
                b.paralyzed_timer = 200.0; pa, ps = math.atan2(iy-b.y, ix-b.x), (1-d/sr)*16; b.vx += math.cos(pa)*ps; b.vy += math.sin(pa)*ps
                if self.is_magma and d < 120: emit_magma_embers(b.x, b.y, 3)
        if active_boss and active_boss.state != "captured":
            hc = active_boss.get_hit_circles()
            if hc and circle_hits_list(ix, iy, sr, hc):
                is_rico = (getattr(active_boss, "is_mantis", False) and active_boss.state == "crossed_guard")
                if not is_rico: self.add_frenzy(7.0)
                active_boss.take_slam_hit(self.is_magma, fm["dmg"]*cs)

    def _lock_feast_angle(self, bx, by):
        h = self.segments[0]
        self.feast_angle = math.atan2(by - h.y, bx - h.x) if math.hypot(bx - h.x, by - h.y) > 4.0 else h.angle
        self.vx_l = self.vy_l = 0.0
    def trigger_feast(self, bx, by, bc, is_gold=False):
        global dna_collected, queen_cooldown_sec
        if self.is_feasting or mercy_timer>0 or self.leap_state is not None or self.cocoon_timer>0: return
        if self.is_burrowed: self.unburrow()
        fm = self.get_frenzy_mults(); self.auto_hunt_target = None; self._lock_feast_angle(bx, by)
        self.is_feasting, self.feasting_boss, self.feasting_centipede, self.feast_timer = True, None, None, max(20.0, 35.0/fm["speed"])
        self._feast_ticks_done, self.feast_target, self.feast_bug_color, self.feasting_gold = set(), (clamp_x(bx), clamp_y(by)), bc, is_gold
        self.add_frenzy(26.0 if is_gold else 12.0); fm = self.get_frenzy_mults()
        dg = self.dna_bonus(int(round((14 if is_gold else 3)*fm["dna"]))); self.add_heat(35 if is_gold else 8)
        dna_collected = min(100, dna_collected+dg); self.hp = min(self.max_hp, self.hp+(35.0 if is_gold else 10.0)*fm["heal"])
        if is_gold: queen_cooldown_sec = 35.0; spawn_float_text(bx, by-26, f"+{dg} GOLDEN DNA", UI_GOLD, 1.06, 62)
        else: spawn_float_text(bx, by-18, f"+{dg} DNA"+(f" ({fm['tag']})" if fm["tier"]>0 else ""), (116,232,144), 0.86+fm["tier"]*0.05)
        play_snd(snd_catch); haptic(100, 180, low=0.45, high=0.55); spill_blood(bx, by, bc, 14, 5.2); emit_alarm(bx, by)
    def trigger_centipede_feast(self, cp):
        if self.is_feasting or mercy_timer>0 or self.leap_state is not None or self.cocoon_timer>0: return
        if self.is_burrowed: self.unburrow()
        cp.captured_by_player = True; cp.release_eaten_ant(); cp.coil_timer = 0.0; self.auto_hunt_target = None; self._lock_feast_angle(cp.x, cp.y)
        self.is_feasting, self.feasting_boss, self.feasting_centipede, self.feast_timer = True, None, cp, 44.0
        self._feast_ticks_done, self.feast_target, self.feast_bug_color, self.feasting_gold = set(), (clamp_x(cp.x), clamp_y(cp.y)), cp.pal["main"], False
        play_snd(snd_catch); haptic(120, 200, low=0.50, high=0.62); add_shake(10); spill_blood(cp.x, cp.y, cp.pal["main"], 12, 5.4)
    def trigger_boss_feast(self, boss):
        global dna_collected
        if self.is_burrowed: self.unburrow()
        clear_boss_side_effects()
        self.leap_state = None; self.cocoon_timer = self.webbed_timer = 0.0; self._lock_feast_angle(boss.x, boss.y)
        self.is_feasting, self.feasting_boss, self.feasting_centipede, self.feast_timer, self.auto_hunt_target = True, boss, None, 150.0, None
        self._feast_ticks_done, self.feast_target, self.feast_bug_color, self.feasting_gold = set(), (clamp_x(boss.x), clamp_y(boss.y)), boss.spec["c_main"], False
        self.hp = min(self.max_hp, self.hp+40); self.add_frenzy(30); self.add_heat(50); dna_collected = 100
        if getattr(boss, "is_taragoliath", False): lbl = "TARAGOLIATH SLAIN!"
        elif getattr(boss, "is_golden_queen", False): lbl = "GOLDEN QUEEN SLAIN!"
        elif getattr(boss, "is_mantis", False): lbl = "EMPEROR MANTIS SLAIN!"
        elif getattr(boss, "is_vespa", False): lbl = "VESPA SOVEREIGN SLAIN!"
        else: lbl = "BOSS DEFEATED!"
        spawn_float_text(boss.x, boss.y-(152 if getattr(boss,"is_golden_queen",False) else 64), lbl, boss.spec["c_main"], 1.2, 76)
        play_snd(snd_sp_death if getattr(boss,"is_taragoliath",False) else snd_catch); add_shake(22); haptic(320, 255, low=0.95, high=0.80); spill_blood(boss.x, boss.y, boss.spec["c_main"], 24, 6.8)
    def trigger_sting(self, tx, ty):
        self.is_stinging, self.sting_progress, self.sting_target, self._sting_hit_done = True, 0.0, (clamp_x(tx), clamp_y(ty)), False
    def take_damage(self, amount, from_boss=False, killer_name="", bypass_invuln=False):
        global game_state, last_death_stats
        if mercy_timer > 0 or self.leap_state == "leaping": return
        if god_mode: h = self.segments[0]; emit_particles(h.x, h.y, UI_GOLD, 4, 0.6); return
        if not bypass_invuln and self.invulnerable_timer > 0: return
        self.hp = max(0.0, self.hp - amount)
        if not bypass_invuln: self.invulnerable_timer = 44.0 if from_boss else 28.0
        self.add_heat(10 if from_boss else 3); add_shake(15 if from_boss else 6); haptic(170 if from_boss else 55, 245 if from_boss else 140, low=0.85 if from_boss else 0.4, high=0.6); play_snd(snd_hurt)
        h = self.segments[0]; spill_blood(h.x, h.y, (218,66,74), 10 if from_boss else 5)
        if self.hp <= 0:
            if self.feasting_centipede is not None: self.feasting_centipede.captured_by_player = False; self.feasting_centipede = None
            if from_boss and active_boss is not None and getattr(active_boss,"is_golden_queen",False): start_queen_mercy()
            elif from_boss:
                clear_boss_side_effects()
                last_death_stats = {"lvl":self.evo_level,"bugs":self.bugs_eaten,"hills":sum(1 for x in anthills if x.active),"boss":killer_name or (active_boss.spec["name"] if active_boss else "BOSS")}
                delete_save_file(); game_state = "GAME_OVER"; add_shake(28); haptic(500, 255, low=1.0, high=1.0)
            else:
                self.hp, self.hunger, self.heat, self.is_magma, self.invulnerable_timer = self.max_hp*0.55, self.max_hunger*0.55, 0.0, False, 180.0
                self.poison_timer = self.webbed_timer = self.cocoon_timer = 0.0; self.evo_level, self.bugs_eaten = max(1,self.evo_level-3), max(0,self.bugs_eaten-2)
                self.is_feasting = self.is_stinging = self.is_burrowed = False; self.feasting_boss = self.feasting_centipede = self.auto_hunt_target = None; self.leap_state = None
                self.recalc_stats(False); spawn_float_text(h.x, h.y-36, "RECOVERY -3 LVL", (242,128,102), 1.02, 68); self.rebuild_skeleton(h.x, h.y)
    def unburrow(self):
        if self.is_burrowed:
            self.is_burrowed = False; self.leap_state = None; self.leap_charge = 0.0; h = self.segments[0]
            play_snd(snd_burrow); emit_particles(h.x, h.y, (118,98,78), 18, 1.4); add_shake(12); haptic(140, 190, low=0.55, high=0.30)
    def evolve_by(self, count=1):
        global flash_alpha, flash_color, autosave_needed
        actual = max(0, int(count))
        if actual <= 0: return
        old_lvl = self.evo_level; old_t5, old_t10 = max(0, (old_lvl-100)//5), max(0, (old_lvl-100)//10)
        self.evo_level += actual; autosave_needed = True; h = self.segments[0]
        if old_lvl < 100: self.rebuild_skeleton(h.x, h.y)
        new_t5, new_t10 = max(0, (self.evo_level-100)//5), max(0, (self.evo_level-100)//10)
        flash_alpha, flash_color = 165.0, UI_GOLD if (self.feasting_gold or actual>1 or new_t5>old_t5) else (238,232,220)
        shockwaves.append([h.x, h.y, 0, 190+min(300, min(100, self.evo_level)*5), flash_color])
        if new_t5 > old_t5:
            self.recalc_stats(True); self.hp = min(self.max_hp, self.hp+self.max_hp*0.25)
            spawn_float_text(h.x, h.y-44, f"APEX LVL {self.evo_level}★!", UI_GOLD, 1.18, 72)
            spawn_float_text(h.x, h.y-16, "+3 HP · +1% DMG · +SPD · +HEAT" if new_t10>old_t10 else "+3 MAX HP · +1% DMG · +25% HEAL", (154,242,168), 0.88, 70)
        else: spawn_float_text(h.x, h.y-40, f"EVO +{actual}!", UI_GOLD, 1.15 if actual>1 else 1.0, 64)
        add_shake(24); play_snd(snd_evolve); haptic(280, 255, low=0.45, high=0.82)
    def _set_leap_aim(self, mx, my):
        h = self.segments[0]; dx, dy = mx-h.x, my-h.y; d = math.hypot(dx, dy)
        max_rng = 864.0 if self.has_vespa_buff else 720.0
        if d > max_rng: mx, my = h.x+dx/d*max_rng, h.y+dy/d*max_rng
        self.leap_aim_pos = (clamp_x(mx, 28), clamp_y(my, 28))

    def _apply_cocoon_tick(self):
        self.cocoon_ticks_done += 1; dmg_t = 100.0 / 6.0
        self.take_damage(dmg_t, True, "TARAGOLIATH", bypass_invuln=True)
        spawn_float_text(self.cocoon_pos[0], self.cocoon_pos[1]-96, f"-{int(round(dmg_t))} SILK!", (248,128,138), 0.90, 30)
        if active_boss is not None and getattr(active_boss,"is_taragoliath",False) and active_boss.state!="captured" and active_boss.hp>0:
            heal_t = (175.0 * 0.85) / 6.0
            active_boss.hp = min(active_boss.max_hp, active_boss.hp + heal_t)
            emit_particles(active_boss.x, active_boss.y, (132,232,148), 5, 0.65)
            spawn_float_text(active_boss.x, active_boss.y-76, f"+{int(round(heal_t))} DRAIN", (142,238,152), 0.84, 30)

    def update(self, tx, ty, user_touching, bugs_list, dt60=1.0, stick_vec=None):
        global active_boss, queen_cooldown_sec, autosave_needed, dna_collected
        global queen_defeated, mantis_defeated, vespa_defeated, taragoliath_defeated, bosses_defeated
        global flash_alpha, flash_color, teaser_spawn_delay, queen_ritual_pts, queen_rematch_kills, queen_rematch_wait_days, last_day_index
        if mercy_timer > 0: return
        dt_sec = max(0.001, min(0.05, dt60 / 60.0)); fm = self.get_frenzy_mults()
        self.time_acc += dt_sec; self.breath_phase = math.sin(self.time_acc*3.2)
        self.pulse_phase = (self.pulse_phase + dt_sec*(12.5 if (self.is_overdrive or self.is_magma) else 7.4)) % 14.0
        self.burrow_depth = lerp(self.burrow_depth, 1.0 if self.is_burrowed else 0.0, min(1.0, dt_sec*8.5))
        head_l = self.spine[0]; prev_a = head_l["a"]
        if self.slam_cooldown > 0: self.slam_cooldown = max(0.0, self.slam_cooldown-dt_sec)
        if self.slam_anim_t > 0:
            self.slam_anim_t += dt_sec/0.46
            if self.slam_anim_t >= 1.0: self.slam_anim_t = 0.0
        if self.claw_spark_timer > 0: self.claw_spark_timer = max(0.0, self.claw_spark_timer-dt60)
        if self.webbed_timer > 0: self.webbed_timer = max(0.0, self.webbed_timer-dt_sec)
        now_ready = (self.slam_cooldown <= 0 and dna_collected >= SLAM_COST)
        if now_ready and not self._slam_was_ready: self.claw_spark_timer = 16.0; play_snd(snd_spark, 200)
        self._slam_was_ready = now_ready
        if self.poison_timer > 0:
            self.poison_timer = max(0.0, self.poison_timer-dt_sec)
            if random.random() < 0.38*dt60:
                rs = random.choice(self.spine); emit_particles(rs["x"]*PX+random.uniform(-10,10), rs["y"]*PX+random.uniform(-10,10), random.choice((UI_VENOM,(146,252,112),(56,174,72))), 1, 0.45)
        for attr in ("invulnerable_timer","boss_hit_cooldown","dna_fail_timer"):
            v = getattr(self, attr)
            if v > 0: setattr(self, attr, max(0.0, v-dt60))

        if self.cocoon_timer > 0:
            self.cocoon_timer = max(0.0, self.cocoon_timer-dt_sec); self.cocoon_wrap_prog = min(1.0, self.cocoon_wrap_prog+dt_sec*3.5)
            self.cocoon_sway_t += dt_sec; self.cocoon_tick_acc += dt_sec
            while self.cocoon_tick_acc >= 0.50 and self.cocoon_ticks_done < 6 and self.hp > 0:
                self.cocoon_tick_acc -= 0.50; self._apply_cocoon_tick()
            if self.cocoon_timer <= 0:
                while self.cocoon_ticks_done < 6 and self.hp > 0: self._apply_cocoon_tick()
                if self.hp > 0:
                    play_snd(snd_crack); add_shake(14); emit_particles(self.cocoon_pos[0], self.cocoon_pos[1], (242,240,250), 22, 1.35)
                    spawn_float_text(self.cocoon_pos[0], self.cocoon_pos[1]-42, "ESCAPED!", UI_GOLD, 1.04, 48); self.invulnerable_timer = 50.0
            return

        has_stick = (stick_vec is not None and math.hypot(*stick_vec) > 0.08)
        if self.is_burrowed and self.leap_state is None and has_stick and not user_touching: self.unburrow()

        if self.leap_state == "charging":
            self.leap_charge = min(1.0, self.leap_charge + dt_sec/(0.55 if self.is_overlord else 1.0))
            self._charge_rumble_cd -= dt_sec
            if self._charge_rumble_cd <= 0: self._charge_rumble_cd = 0.14; haptic(70, 120, low=0.15+0.35*self.leap_charge, high=0.25+0.45*self.leap_charge)
            if self.leap_charge >= 1.0:
                self.leap_state = "aiming"; haptic(100, 190, low=0.30, high=0.80); play_snd(snd_spark, 120)
                self._set_leap_aim(*(pygame.mouse.get_pos() if user_touching else (self.segments[0].x, self.segments[0].y)))
            return
        if self.leap_state == "aiming":
            if has_stick and not user_touching:
                self._set_leap_aim(self.leap_aim_pos[0] + stick_vec[0]*680.0*dt_sec, self.leap_aim_pos[1] + stick_vec[1]*680.0*dt_sec)
            return
        if self.leap_state == "leaping":
            self.leap_t += dt_sec / max(0.1, self.leap_dur); t = min(1.0, self.leap_t); ez = t*(2.0-t); self.leap_z = math.sin(t*math.pi)*70.0
            nx, ny = lerp(self.leap_start_pos[0], self.leap_end_pos[0], ez), lerp(self.leap_start_pos[1], self.leap_end_pos[1], ez)
            head_l["a"] = math.atan2(self.leap_end_pos[1]-self.leap_start_pos[1], self.leap_end_pos[0]-self.leap_start_pos[0])
            head_l["x"], head_l["y"] = clamp_x(nx, 25)*_SI, clamp_y(ny, 25)*_SI; self._solve_spine()
            if self.leap_t >= 1.0: self._finish_burrow_leap(bugs_list)
            return

        if self.frenzy_hold_timer > 0: self.frenzy_hold_timer = max(0.0, self.frenzy_hold_timer-dt_sec)
        elif self.frenzy > 0 and not self.is_feasting:
            self.frenzy = max(0.0, self.frenzy - (3.0,4.2,5.6,7.2)[fm["tier"]]*(0.70 if self.is_overlord else 1.0)*dt_sec); self.frenzy_tier = self.get_frenzy_tier()
        hpct = self.hunger / self.max_hunger
        if hpct > 0.65 and self.hp < self.max_hp: self.hp = min(self.max_hp, self.hp + (2.5/60)*(1.15 if self.is_crowned else 1.0)*dt60)
        if self.is_magma:
            self.magma_timer -= dt60; self.heat = max(0.0, (self.magma_timer/600)*self.max_heat)
            if self.magma_timer <= 0: self.is_magma, self.heat = False, 0.0
            if random.random() < 0.25*dt60: rs = random.choice(self.spine); emit_magma_embers(rs["x"]*PX, rs["y"]*PX, 1)
            for b in bugs_list:
                if b.is_visible() and math.hypot(b.x-self.segments[0].x, b.y-self.segments[0].y) < 65 and random.random() < 0.16*dt60: emit_magma_embers(b.x, b.y, 1); b.paralyzed_timer = max(b.paralyzed_timer, 60)
        else: self.heat = max(0.0, self.heat - 0.05*dt60)
        self.breath_anim += 0.045*dt60; self.breath_timer -= dt_sec
        if self.breath_timer <= 0:
            self.breath_timer = random.uniform(7.5, 11.5)
            if not self.is_feasting: play_snd(snd_breath)
        tx, ty = clamp_x(tx, 35), clamp_y(ty, 35); self.hunger = max(0.0, self.hunger - dt60*self.hunger_drain_mult); self.is_overdrive = hpct < 0.50
        if hpct <= 0.05: self.auto_hunting = True
        elif hpct >= 0.40: self.auto_hunting = False; self.auto_hunt_target = None
        if user_touching or has_stick: self.ambush_timer = 0.0
        elif self.ambush_timer > 0: self.ambush_timer = max(0.0, self.ambush_timer-dt60)
        dist_t = math.hypot(tx - self.segments[0].x, ty - self.segments[0].y)
        self.is_idle = (not has_stick and (dist_t < 25 or (self.ambush_timer > 0 and not user_touching)) and not self.is_feasting and not self.auto_hunting)
        if self.is_idle: self.idle_stand_ticks += dt60
        else: self.idle_stand_ticks = 0.0
        for attr in ("idle_stretch_timer","tail_whip_timer","slam_timer"):
            v = getattr(self, attr)
            if v > 0: setattr(self, attr, max(0.0, v-dt60))
        if self.is_idle and not user_touching and hpct > 0.45 and self.webbed_timer <= 0:
            if not self.is_burrowed and random.random() < 0.012*dt60:
                self.is_burrowed = True; play_snd(snd_burrow); emit_particles(self.segments[0].x, self.segments[0].y, (118,98,78), 14); haptic(80, 120, low=0.45, high=0.25); spawn_float_text(self.segments[0].x, self.segments[0].y-26, "AMBUSH", (232,208,162), 0.82, 40)
        elif (hpct <= 0.45 or self.auto_hunting) and self.is_burrowed and not self.is_stinging: self.unburrow()
        if self.is_burrowed and not self.is_stinging and not self.is_feasting:
            self.ambush_cooldown += dt60
            if self.ambush_cooldown >= 20:
                self.ambush_cooldown = 0.0; tx_b, ty_b = self.segments[-1].x, self.segments[-1].y
                cands = [b for b in bugs_list if b.is_visible() and math.hypot(b.x-tx_b, b.y-ty_b) < 225]
                if active_boss and active_boss.state != "captured" and active_boss.get_hit_circles() and math.hypot(active_boss.x-tx_b, active_boss.y-ty_b) < 225: cands.append(active_boss)
                if cands and random.random() < 0.30: tgt = random.choice(cands); self.trigger_sting(tgt.x, tgt.y); self.ambush_target = tgt; spawn_float_text(tx_b, ty_b-20, "AMBUSH!", (242,118,126), 0.9, 34)

        if self.is_feasting:
            self.feast_timer -= dt60; self.vx_l = self.vy_l = 0.0
            mouth_off = 22.0 * self.scale * PX * 0.55; chew = math.sin(self.time_acc * 28.0) * 2.2
            ax = self.feast_target[0] - math.cos(self.feast_angle) * (mouth_off - chew)
            ay = self.feast_target[1] - math.sin(self.feast_angle) * (mouth_off - chew)
            head_l["x"] = clamp_x(head_l["x"]*PX + (ax - head_l["x"]*PX)*damp(0.28, dt60), 25)*_SI
            head_l["y"] = clamp_y(head_l["y"]*PX + (ay - head_l["y"]*PX)*damp(0.28, dt60), 25)*_SI
            want_a = norm_angle(self.feast_angle + math.sin(self.time_acc * 24.0) * 0.045)
            head_l["a"] = norm_angle(head_l["a"] + norm_angle(want_a - head_l["a"]) * damp(0.32, dt60))
            if self.feasting_boss:
                for mk in (115, 70, 25):
                    if self.feast_timer <= mk and mk not in self._feast_ticks_done: self._feast_ticks_done.add(mk); play_snd(snd_tear); add_shake(15); haptic(180, 220, low=0.65, high=0.72); spill_blood(self.feast_target[0], self.feast_target[1], self.feasting_boss.spec["c_main"], 12)
                if self.feast_timer <= 0:
                    fb_ref = self.feasting_boss
                    was_gq, was_tg = getattr(fb_ref,"is_golden_queen",False), getattr(fb_ref,"is_taragoliath",False)
                    was_m, was_v = getattr(fb_ref,"is_mantis",False), getattr(fb_ref,"is_vespa",False)
                    gq_loop = getattr(fb_ref, "loop_tier", 0)
                    self.is_feasting, self.feasting_boss, active_boss, self.hunger = False, None, None, self.max_hunger; h = self.segments[0]
                    clear_boss_side_effects()
                    if was_tg:
                        taragoliath_defeated = True; self.apply_apex_overlord(True); dna_collected = 100
                        flash_alpha, flash_color = 220.0, UI_GOLD; shockwaves.append([h.x,h.y,8,380,UI_GOLD]); emit_particles(h.x,h.y,UI_GOLD,38,1.6)
                        play_snd(snd_queen); play_snd(snd_evolve); add_shake(30); haptic(480, 255); spawn_float_text(h.x,h.y-56,"APEX OVERLORD! +75 HP",UI_GOLD,1.20,100)
                        spawn_float_text(h.x,h.y-26,"0.55s LEAP · 1.0s SLAM · -50% PSN/WEB",(248,224,148),0.86,100)
                    elif was_m:
                        mantis_defeated = True; self.apply_mantis_buff(True); dna_collected = 100
                        flash_alpha, flash_color = 205.0, (112,238,128); shockwaves.append([h.x,h.y,8,340,(102,224,118)]); emit_particles(h.x,h.y,(112,238,128),34,1.5)
                        play_snd(snd_evolve); add_shake(26); haptic(400, 255)
                        spawn_float_text(h.x,h.y-52,"MANTIS TROPHY! +35 HP",(126,246,142),1.18,95)
                        spawn_float_text(h.x,h.y-24,"+15% DMG · +15% FRENZY GAIN",(248,232,148),0.90,95)
                    elif was_v:
                        vespa_defeated = True; self.apply_vespa_buff(True); dna_collected = 100
                        flash_alpha, flash_color = 210.0, (248,188,62); shockwaves.append([h.x,h.y,8,350,(248,188,62)]); emit_particles(h.x,h.y,(248,188,62),34,1.5)
                        play_snd(snd_evolve); add_shake(26); haptic(400, 255)
                        spawn_float_text(h.x,h.y-52,"VESPA TROPHY! +40 HP",(252,204,72),1.18,95)
                        spawn_float_text(h.x,h.y-24,"+8% SPD · +20% LEAP · +10% HEAT",(248,232,148),0.90,95)
                    elif was_gq:
                        if not queen_defeated:
                            queen_defeated = True; teaser_spawn_delay = 3.5; queen_ritual_pts = 0; queen_rematch_wait_days = 0
                            last_day_index = int((play_time_ms*0.001)//96.0); self.apply_royal_crown(True); dna_collected = 100; flash_alpha, flash_color = 210.0, UI_GOLD
                            shockwaves.append([h.x,h.y,6,360,UI_GOLD]); emit_particles(h.x,h.y,UI_GOLD,36,1.5); play_snd(snd_queen); play_snd(snd_evolve); add_shake(28); haptic(450,255)
                            spawn_float_text(h.x,h.y-52,"CROWNED! +50 MAX HP",UI_GOLD,1.18,95); spawn_float_text(h.x,h.y-24,"+5% SPD · -25% HUNGER",(248,232,148),0.92,95)
                        else:
                            queen_rematch_kills += 1; queen_ritual_pts = 0; queen_rematch_wait_days = 0; last_day_index = int((play_time_ms*0.001)//96.0)
                            self.hp = self.max_hp; self.hunger = self.max_hunger; dna_collected = 100; xp_gain = 100*max(1, gq_loop); self.add_xp(xp_gain)
                            for k_i in range(5): a_d = 6.2832*k_i/5.0; dna_pickups.append(DNAPickup(h.x+math.cos(a_d)*44, h.y+math.sin(a_d)*44))
                            flash_alpha, flash_color = 210.0, UI_GOLD; shockwaves.append([h.x,h.y,8,380,UI_GOLD]); emit_particles(h.x,h.y,UI_GOLD,40,1.6)
                            play_snd(snd_queen); play_snd(snd_evolve); add_shake(28); haptic(440,255); spawn_float_text(h.x,h.y-52,f"QUEEN LOOP {queen_rematch_kills} SLAIN!",UI_GOLD,1.20,95)
                    else:
                        rew = CYBER_BOSS_REWARDS[min(4, bosses_defeated)]; bosses_defeated = min(5, bosses_defeated+1); self.recalc_stats(True); self.evolve_by(rew["evo"])
                        spawn_float_text(h.x,h.y-68,f"+{int(rew['hp'])} HP · -{int(rew['hung']*100)}% HUNG · +{int(rew['xp']*100)}% XP",(152,238,168),0.92,85)
                    save_game(False); autosave_needed = True; self.ambush_timer = 0.0 if user_touching else 180.0
            elif self.feasting_centipede is not None:
                for mk, is_t in ((34,True),(26,False),(18,True),(10,False)):
                    if self.feast_timer <= mk and mk not in self._feast_ticks_done:
                        self._feast_ticks_done.add(mk)
                        if is_t: play_snd(snd_tear); add_shake(6); haptic(55,170); spill_blood(self.feast_target[0],self.feast_target[1],self.feast_bug_color,8,5.0)
                        else: play_snd(snd_chew); haptic(35,120)
                if self.feast_timer <= 0:
                    cp_ref = self.feasting_centipede; self.is_feasting = False; self.feasting_centipede = None
                    if cp_ref.alive: cp_ref.kill_and_reward(self, via_leap=False)
                    self.ambush_timer, self.pulse_phase = (0.0 if user_touching else 180.0), 0.0
            else:
                for mk, is_t in ((24,True),(19,False),(12,True),(7,False)):
                    if self.feast_timer <= mk and mk not in self._feast_ticks_done:
                        self._feast_ticks_done.add(mk)
                        if is_t: play_snd(snd_tear); haptic(35,140,low=0.32,high=0.62); spill_blood(self.feast_target[0],self.feast_target[1],self.feast_bug_color,6)
                        else: play_snd(snd_chew); haptic(25,100,low=0.18,high=0.42)
                if self.feast_timer <= 0:
                    self.is_feasting = False
                    if self.feasting_gold: self.bugs_eaten += 1; self.hunger = self.max_hunger; self.evolve_by(1)
                    else: self.hunger = min(self.max_hunger, self.hunger+self.max_hunger/3); self.gain_ant_xp()
                    self.ambush_timer, self.pulse_phase, self.feasting_gold = (0.0 if user_touching else 180.0), 0.0, False
        elif not self.is_idle and not self.is_burrowed and self.webbed_timer <= 0:
            psn_spd = 0.55 if self.poison_timer > 0 else 1.0
            if has_stick and not user_touching:
                smag = clamp(math.hypot(*stick_vec), 0.0, 1.0); pace_mul = 1.50 if self.ctrl_sprint else 1.0
                spd_l = (142.0 if (self.is_magma or self.is_overdrive) else 108.0) * fm["speed"] * psn_spd * pace_mul * smag
                diff = angle_diff(head_l["a"], math.atan2(stick_vec[1], stick_vec[0]))
                head_l["a"] = norm_angle(head_l["a"] + diff * min(1.0, dt_sec*11.5))
                self.vx_l = lerp(self.vx_l, math.cos(head_l["a"])*spd_l*max(0.35, math.cos(diff)), min(1.0, dt_sec*11.0))
                self.vy_l = lerp(self.vy_l, math.sin(head_l["a"])*spd_l*max(0.35, math.cos(diff)), min(1.0, dt_sec*11.0))
                head_l["x"] = clamp_x(head_l["x"]*PX + self.vx_l*PX*dt_sec, 25)*_SI
                head_l["y"] = clamp_y(head_l["y"]*PX + self.vy_l*PX*dt_sec, 25)*_SI
            else:
                sm = 0.92 * fm["speed"] * psn_spd
                spd = ((0.22 if (dist_t<120 and not user_touching) else 0.13) if self.is_magma else ((0.20 if (dist_t<120 and not user_touching) else 0.12) if self.is_overdrive else (0.17 if (dist_t<120 and not user_touching) else 0.09)))*sm
                mdx, mdy = (tx - head_l["x"]*PX)*spd, (ty - head_l["y"]*PX)*spd
                step_w = math.hypot(mdx, mdy); max_step_w = 18.5 * fm["speed"] * psn_spd
                if step_w > max_step_w and step_w > 1e-4: mdx, mdy = mdx/step_w*max_step_w, mdy/step_w*max_step_w
                head_l["x"] = clamp_x(head_l["x"]*PX + mdx*dt60, 25)*_SI; head_l["y"] = clamp_y(head_l["y"]*PX + mdy*dt60, 25)*_SI
                self.vx_l, self.vy_l = mdx * 60.0 * _SI, mdy * 60.0 * _SI
                if math.hypot(mdx, mdy) > 0.45: head_l["a"] = norm_angle(head_l["a"] + norm_angle(math.atan2(mdy, mdx)-head_l["a"])*damp(0.22 if self.auto_hunting else (0.26 if (self.is_magma or self.is_overdrive) else 0.20), dt60))
        else:
            self.vx_l *= max(0.0, 1.0 - dt_sec*12.0); self.vy_l *= max(0.0, 1.0 - dt_sec*12.0)

        if self.is_stinging:
            if self.sting_progress == 0: play_snd(snd_sting); haptic(85, 190, low=0.25, high=0.75)
            self.sting_progress += 0.062*dt60
            if not self._sting_hit_done and self.sting_progress >= 0.44:
                self._sting_hit_done = True; add_shake(10); haptic(160, 255, low=0.48, high=0.95); emit_particles(self.sting_target[0], self.sting_target[1], (242,136,52) if self.is_magma else (228,68,84), 12)
                if self.ambush_target:
                    play_snd(snd_tear)
                    if self.ambush_target == active_boss: active_boss.take_stinger_hit(int(round((16 if self.is_magma else 12)*fm["dmg"])))
                    elif hasattr(self.ambush_target, 'blood_col') and self.ambush_target.is_visible():
                        spill_blood(self.ambush_target.x, self.ambush_target.y, self.ambush_target.blood_col, 14)
                        if self.ambush_target.is_gold:
                            self.bugs_eaten += 1; self.hp = min(self.max_hp, self.hp+35.0); self.hunger = self.max_hunger; queen_cooldown_sec = 35.0
                            spawn_float_text(self.ambush_target.x, self.ambush_target.y-24, "GOLDEN FEAST!", UI_GOLD, 0.96); self.evolve_by(1)
                        else:
                            self.hp = min(self.max_hp, self.hp+8.0); self.hunger = min(self.max_hunger, self.hunger+350.0)
                            spawn_float_text(self.ambush_target.x, self.ambush_target.y-18, "FED!", (236,206,128), 0.82); self.gain_ant_xp()
                        self.ambush_target.respawn(get_day_blend(play_time_ms) < 0.35)
                    self.ambush_target = None
            if self.sting_progress >= 1: self.is_stinging, self.sting_progress = False, 0.0

        self.angular_vel = lerp(self.angular_vel, angle_diff(prev_a, head_l["a"])/dt_sec, min(1.0, dt_sec*10.0))
        spd_now = math.hypot(self.vx_l, self.vy_l)
        if spd_now < 8.0 and not self.is_stinging and self.slam_anim_t <= 0:
            self.idle_flick_cd -= dt_sec
            if self.idle_flick_cd <= 0: self.idle_flick_t = 0.55; self.idle_flick_cd = random.uniform(4.0, 7.5)
        if self.idle_flick_t > 0: self.idle_flick_t = max(0.0, self.idle_flick_t - dt_sec)
        self.tail_sway_vel += ((clamp(-self.angular_vel*0.10, -0.24, 0.24) - self.tail_sway_pos)*46.0 - self.tail_sway_vel*8.2)*dt_sec
        self.tail_sway_pos = clamp(self.tail_sway_pos + self.tail_sway_vel*dt_sec, -0.28, 0.28)
        self._solve_spine()

        step_spd = clamp(10.5 + spd_now * 0.085, 10.5, 26.0) * (0.72 if self.poison_timer > 0 else 1.0)
        for lg in self.legs: lg.update(dt_sec, self, step_spd)
        if not self.is_burrowed:
            grp_busy = [any(lg.pending_delay>=0.0 or (lg.stepping and lg.step_progress<0.68) for lg in self.legs if lg.group==g) for g in (0, 1)]
            thr = (6.4 if (spd_now>12.0 or abs(self.angular_vel)>0.6) else 9.8)*self.scale; gn = [False, False]
            for lg in self.legs:
                if lg.stepping or lg.pending_delay >= 0.0: continue
                dx_l, dy_l = lg.desired(self, 0.13); err = math.hypot(dx_l-lg.foot_x, dy_l-lg.foot_y)
                if err > 13.5 * self.scale: lg.start_step(dx_l, dy_l, 0.0)
                elif err > thr: gn[lg.group] = True
            chosen = None
            if gn[self.active_group] and not grp_busy[1-self.active_group] and not grp_busy[self.active_group]: chosen = self.active_group; self.active_group = 1-self.active_group
            elif gn[1-self.active_group] and not grp_busy[self.active_group] and not grp_busy[1-self.active_group]: chosen = 1-self.active_group; self.active_group = 1-chosen
            if chosen is not None:
                for lg in self.legs:
                    if lg.group == chosen and not lg.stepping and lg.pending_delay < 0.0: lg.start_step(*lg.desired(self, 0.13), (lg.pair-1)*0.018)
        step_roll = sum(-lg.side*0.35 for lg in self.legs if lg.stepping)
        self.body_roll = lerp(self.body_roll, step_roll+clamp(-self.angular_vel*0.25, -0.75, 0.75), min(1.0, dt_sec*10.0))
        self.body_pitch = lerp(self.body_pitch, (-2.0*math.sin(self.slam_anim_t*math.pi)) if self.slam_anim_t>0 else (-0.30 if spd_now>18 else 0.0), min(1.0, dt_sec*10.0))
        self.body_sway_z = lerp(self.body_sway_z, self.breath_phase*1.15+(math.sin(self.time_acc*12.0)*0.85 if spd_now>12.0 else 0.0)+(math.sin(self.slam_anim_t*math.pi)*5.2 if self.slam_anim_t>0 else 0.0), min(1.0, dt_sec*10.0))

    def _compute_tail_3d(self, body_z):
        k = self.scale; rear = self.spine[-1]; root_a = rear["a"]; cr, sr = math.cos(root_a), math.sin(root_a)
        arch_a = norm_angle(root_a + angle_diff(root_a, self.spine[3]["a"])*0.25); ca, sa = math.cos(arch_a), math.sin(arch_a); nxa, nya = -sa, ca
        if self.burrow_depth > 0.35:
            mc = self.spine[3]; bx, by, bz = lerp(rear["x"]-cr*3.6*k, mc["x"]-ca*13.0*k, self.burrow_depth), lerp(rear["y"]-sr*3.6*k, mc["y"]-sa*13.0*k, self.burrow_depth), 4.5*k
        else: bx, by, bz = rear["x"]-cr*3.8*k, rear["y"]-sr*3.8*k, body_z+0.2
        fl = math.sin((self.idle_flick_t/0.55)*math.pi)*5.5*k if self.idle_flick_t>0 else 0.0
        cc_ = -8.0*k*self.leap_charge if self.leap_state=="charging" else 0.0; oa = 1.06 if (self.is_overdrive or self.is_magma) else 1.0
        side_poise = 4.2*k*abs(sa)*(1.0 if self.tail_sway_pos>=0 else -1.0); rest_nodes = []
        for idx, (lu, lz) in enumerate(((-8.2,1.0),(-17.0,4.2),(-25.0,12.2),(-28.4,23.5),(-25.4,34.2),(-18.6,40.5))):
            frac = (idx+1)/6.0; seg_a = norm_angle(root_a + angle_diff(root_a, arch_a)*clamp(idx/3.0,0.0,1.0))
            cs_a, ss_a = math.cos(seg_a), math.sin(seg_a); sm = max(0.0,(idx-0.6)/5.4)
            lat = math.sin(self.time_acc*3.0-idx*0.48)*1.3*k*sm + self.tail_sway_pos*10.5*k*(sm*sm) + math.sin(frac*math.pi)*side_poise
            rest_nodes.append([bx+cs_a*((lu+fl*0.25)*k)-ss_a*lat, by+ss_a*((lu+fl*0.25)*k)+cs_a*lat, max(3.5, bz+lz*k*oa+fl*frac+cc_*frac)])
        tl = math.sin(self.time_acc*3.0-3.0)*1.4*k + self.tail_sway_pos*11.0*k
        rest_tel = [bx+ca*((-11.2+fl*0.32)*k)+nxa*tl, by+sa*((-11.2+fl*0.32)*k)+nya*tl, max(4.0, bz+42.2*k*oa+fl+cc_)]
        st_a = norm_angle(arch_a + self.tail_sway_pos*0.14); st_len = 16.0*k
        rest_st_s = [rest_tel[0]+math.cos(st_a)*4.2*k, rest_tel[1]+math.sin(st_a)*4.2*k, rest_tel[2]-0.2*k]
        rest_st_e = [rest_st_s[0]+math.cos(st_a)*st_len, rest_st_s[1]+math.sin(st_a)*st_len, max(2.0, rest_st_s[2]-st_len*0.08)]
        if not self.is_stinging: return (bx,by,bz), rest_nodes, rest_tel, rest_st_s, rest_st_e
        stx, sty = self.sting_target[0]*_SI, self.sting_target[1]*_SI; adx, ady = stx-bx, sty-by; ad = max(1.0, math.hypot(adx, ady)); ux, uy = adx/ad, ady/ad
        tel_st = [stx-ux*17.5*k, sty-uy*17.5*k, 7.0*k]; p1 = [bx-ux*10.0*k, by-uy*10.0*k, bz+48.0*k]; p2 = [lerp(bx,tel_st[0],0.72), lerp(by,tel_st[1],0.72), bz+52.0*k]
        s_nodes = [cubic_bez_3d([bx,by,bz], p1, p2, tel_st, (i+1)/7.0) for i in range(6)]
        s_st_s, s_st_e = [tel_st[0]+ux*4.0*k, tel_st[1]+uy*4.0*k, 6.2*k], [stx, sty, 1.8]; sp = self.sting_progress
        if sp < 0.22:
            u = ease_in_out_quint(sp/0.22)
            nodes = [[nd[0]-ca*6.5*k*u*((i+1)/6.0), nd[1]-sa*6.5*k*u*((i+1)/6.0), nd[2]+10.5*k*u*((i+1)/6.0)] for i, nd in enumerate(rest_nodes)]
            telson = [rest_tel[0]-ca*7.5*k*u, rest_tel[1]-sa*7.5*k*u, rest_tel[2]+12.0*k*u]
            st_s = [rest_st_s[0]-ca*7.5*k*u, rest_st_s[1]-sa*7.5*k*u, rest_st_s[2]+12.0*k*u]; st_e = [rest_st_e[0]-ca*7.5*k*u, rest_st_e[1]-sa*7.5*k*u, rest_st_e[2]+14.5*k*u]
        else:
            sw = ease_in_out_quint((sp-0.22)/0.23) if sp<0.45 else (1.0 if sp<0.58 else 1.0-ease_in_out_quint((sp-0.58)/0.42))
            nodes = [[lerp(rest_nodes[i][0],s_nodes[i][0],sw), lerp(rest_nodes[i][1],s_nodes[i][1],sw), lerp(rest_nodes[i][2],s_nodes[i][2],sw)] for i in range(6)]
            telson = [lerp(rest_tel[0],tel_st[0],sw), lerp(rest_tel[1],tel_st[1],sw), lerp(rest_tel[2],tel_st[2],sw)]
            st_s = [lerp(rest_st_s[0],s_st_s[0],sw), lerp(rest_st_s[1],s_st_s[1],sw), lerp(rest_st_s[2],s_st_s[2],sw)]
            st_e = [lerp(rest_st_e[0],s_st_e[0],sw), lerp(rest_st_e[1],s_st_e[1],sw), lerp(rest_st_e[2],s_st_e[2],sw)]
        return (bx,by,bz), nodes, telson, st_s, st_e

    def _compute_claws_3d(self, body_z):
        k, cs, h = self.scale, self.CLAW_SCALE, self.spine[0]; c, s = math.cos(h["a"]), math.sin(h["a"]); nx, ny = -s, c
        sf_v = clamp(math.hypot(self.vx_l, self.vy_l)/110.0, 0.0, 1.0); res = []; sl = sf = 0.0
        if self.slam_anim_t > 0:
            if self.slam_anim_t < 0.36: u = ease_in_out_quint(self.slam_anim_t/0.36); sl, sf = 26.0*k*cs*u, -4.5*k*cs*u
            elif self.slam_anim_t < 0.54: u = (self.slam_anim_t-0.36)/0.18; sl, sf = lerp(26.0*k*cs,-body_z+1.5,u*u), lerp(-4.5*k*cs,13.0*k*cs,u)
            else: u = ease_in_out_quint((self.slam_anim_t-0.54)/0.46); sl, sf = lerp(-body_z+1.5,0.0,u), lerp(13.0*k*cs,0.0,u)
        for side in (-1, 1):
            sw = math.sin(self.time_acc*3.4+side*1.1); sh = (h["x"]+c*5.6*k+nx*side*7.9*k, h["y"]+s*5.6*k+ny*side*7.9*k, max(2.0, body_z+1.5))
            if self.is_feasting:
                tr = math.sin(self.time_acc*28.0+side*math.pi); ef, el, ez = (16.2+tr*2.6)*cs, 21.0*cs, body_z+4.0; wf, wl, wz = (26.5+tr*3.6)*cs, (10.5-tr*2.0)*cs, body_z+2.0; po = 0.08+abs(tr)*0.32
            else:
                ef, el, ez = (16.0+sw*1.1+sf_v*2.2)*cs+sf*0.4, (24.4+(2.4 if self.slam_anim_t>0 else sf_v*2.0)-self.angular_vel*side*1.2)*cs, max(2.5,body_z+4.8*k*cs+sl*0.65)
                wf, wl, wz = (32.0+sw*1.5+sf_v*2.8)*cs+sf, (19.0-(4.6 if self.slam_anim_t>0 else 0.0)+sf_v*1.6)*cs, max(2.0,body_z+3.4*k*cs+sl)
                po = 0.30+math.sin(self.time_acc*4.5+side)*0.11+(0.14 if self.slam_anim_t>0 else 0.0)
            res.append((side, sh, (h["x"]+c*ef*k+nx*side*el*k, h["y"]+s*ef*k+ny*side*el*k, ez), (h["x"]+c*wf*k+nx*side*wl*k, h["y"]+s*wf*k+ny*side*wl*k, wz), po))
        return res

    def _draw_burrow_sand_mound(self, surf, st):
        bd = self.burrow_depth
        if bd <= 0.06: return
        k = self.scale*bd; mid = self.spine[3]; a = mid["a"]; c, s = math.cos(a), math.sin(a)
        tx = math.sin(self.time_acc*45.0)*1.1*self.leap_charge if self.leap_state=="charging" else 0.0
        ty = math.cos(self.time_acc*39.0)*0.8*self.leap_charge if self.leap_state=="charging" else 0.0
        cx, cy = mid["x"]-c*1.0*k+tx, mid["y"]-s*1.0*k+ty; rx, ry = 28.5*k, 16.4*k
        t_shd, t_deep, t_base, t_mid, t_warm, t_sand, t_hi = (tint_rgb(x, st) for x in ((24,18,22),TERR_DEEP,TERR_BASE,TERR_MID,TERR_WARM,TERR_SAND,TERR_HI))
        def mp(sr, ox=0.0, oy=0.0):
            n = len(self.mound_shape)
            return [(int(round(cx+ox+(math.cos(i*math.tau/n)*rx*sr*f)*c-(math.sin(i*math.tau/n)*ry*sr*f)*s)), int(round(cy+oy+(math.cos(i*math.tau/n)*rx*sr*f)*s+(math.sin(i*math.tau/n)*ry*sr*f)*c))) for i, f in enumerate(self.mound_shape)]
        pygame.draw.polygon(surf,t_shd,mp(1.06,2.5,3.2)); pygame.draw.polygon(surf,t_deep,mp(1.05,0.8,1.0)); pygame.draw.polygon(surf,t_base,mp(1.00))
        pygame.draw.polygon(surf,t_mid,mp(0.84,-0.6,-0.9)); pygame.draw.polygon(surf,t_warm,mp(0.62,-1.5,-2.0)); pygame.draw.polygon(surf,t_sand,mp(0.38,-2.2,-2.8))
        cr = mp(0.24,-2.6,-3.2)
        if len(cr)>=4: pygame.draw.lines(surf,t_hi,False,cr[:len(cr)//2],1)
        for pa, pf, psz in self.mound_pebbles:
            lx, ly = math.cos(pa)*rx*pf, math.sin(pa)*ry*pf; pygame.draw.rect(surf,t_hi if (lx*LIGHT_X+ly*LIGHT_Y)>0 else t_deep,(int(round(cx+lx*c-ly*s)),int(round(cy+lx*s+ly*c)),psz,psz))
        rh = (int(round(self.spine[3]["x"]-c*13.0*k)), int(round(self.spine[3]["y"]-s*13.0*k))); pygame.draw.ellipse(surf,t_shd,(rh[0]-6,rh[1]-4,12,8))

    def _draw_massive_chela(self, surf, side, pe, pw_p, po, pal):
        k = self.scale*self.CLAW_SCALE*(1.0+0.14*self.evo_f); ca = norm_angle(math.atan2(pw_p[1]-pe[1],pw_p[0]-pe[0])-side*0.24); c, s = math.cos(ca), math.sin(ca)
        oa, ia = ca+side*(0.14+po*0.45), ca-side*(0.28-po*0.72); oc, os_ = math.cos(oa), math.sin(oa); onx, ony = -os_, oc
        bo = (pw_p[0]+c*7.5*k-s*side*2.8*k, pw_p[1]+s*7.5*k+c*side*2.8*k); mo = (bo[0]+oc*9.8*k+onx*side*2.0*k, bo[1]+os_*9.8*k+ony*side*2.0*k); to = (bo[0]+oc*18.0*k-onx*side*3.0*k, bo[1]+os_*18.0*k-ony*side*3.0*k)
        p_out = ((int(bo[0]+onx*side*3.4*k),int(bo[1]+ony*side*3.4*k)),(int(mo[0]+onx*side*2.3*k),int(mo[1]+ony*side*2.3*k)),(int(to[0]),int(to[1])),(int(mo[0]-onx*side*1.5*k),int(mo[1]-ony*side*1.5*k)),(int(bo[0]-onx*side*1.9*k),int(bo[1]-ony*side*1.9*k)))
        pygame.draw.polygon(surf,C_OUT,p_out,3); pygame.draw.polygon(surf,pal["carbon"],p_out); pygame.draw.line(surf,pal["plate"],p_out[0],p_out[1],2)
        pygame.draw.line(surf,pal["metal_h"] if pal["gold"] else pal["spec"],p_out[0],p_out[1],1); pygame.draw.line(surf,pal["edge"],p_out[1],p_out[2],1); pygame.draw.polygon(surf,C_OUT,p_out,1)
        ic, is_ = math.cos(ia), math.sin(ia); inx, iny = -is_, ic
        bi = (pw_p[0]+c*6.5*k+s*side*2.6*k, pw_p[1]+s*6.5*k-c*side*2.6*k); mi = (bi[0]+ic*8.5*k-inx*side*1.3*k, bi[1]+is_*8.5*k-iny*side*1.3*k); ti = (bi[0]+ic*14.8*k+inx*side*2.7*k, bi[1]+is_*14.8*k+iny*side*2.7*k)
        p_in = ((int(bi[0]-inx*side*2.7*k),int(bi[1]-iny*side*2.7*k)),(int(mi[0]-inx*side*1.8*k),int(mi[1]-iny*side*1.8*k)),(int(ti[0]),int(ti[1])),(int(mi[0]+inx*side*1.1*k),int(mi[1]+iny*side*1.1*k)),(int(bi[0]+inx*side*1.6*k),int(bi[1]+iny*side*1.6*k)))
        pygame.draw.polygon(surf,C_OUT,p_in,3); pygame.draw.polygon(surf,pal["dark"],p_in); pygame.draw.line(surf,pal["lit"],p_in[0],p_in[2],1); pygame.draw.polygon(surf,C_OUT,p_in,1)
        for ft in (0.32,0.56,0.78): safe_set_at(surf,lerp(bo[0],to[0],ft)-onx*side*1.6*k,lerp(bo[1],to[1],ft)-ony*side*1.6*k,pal["spec"])
        s_o = side
        draw_sculpted_plate(surf,pw_p[0],pw_p[1],ca,k,((-8.5,-3.6*s_o),(-3.2,-7.6*s_o),(5.8,-8.0*s_o),(11.8,-3.8*s_o),(11.8,3.2*s_o),(5.2,6.4*s_o),(-3.5,5.8*s_o),(-8.5,3.4*s_o)),
                            ((-5.8,-2.3*s_o),(-1.5,-5.2*s_o),(4.6,-5.5*s_o),(8.8,-2.4*s_o),(8.8,1.9*s_o),(4.2,4.2*s_o),(-2.2,3.8*s_o),(-5.8,1.9*s_o)),
                            pal,ridge_pts=((-2.0,-2.8*s_o),(4.8,-3.0*s_o),(6.8,-0.4*s_o),(3.8,1.5*s_o),(-2.6,1.1*s_o)))
        ca1, ca2 = xform_pt(pw_p[0],pw_p[1],ca,k,-6.4,-4.6*s_o), xform_pt(pw_p[0],pw_p[1],ca,k,-6.4,4.0*s_o)
        pygame.draw.line(surf,pal["carbon"],(int(ca1[0]),int(ca1[1])),(int(ca2[0]),int(ca2[1])),3); pygame.draw.line(surf,pal["metal_h"] if pal["gold"] else pal["metal_m"],(int(ca1[0]),int(ca1[1])),(int(ca2[0]),int(ca2[1])),1)
        v1, v2 = xform_pt(pw_p[0],pw_p[1],ca,k,-2.8,0.0), xform_pt(pw_p[0],pw_p[1],ca,k,6.4,0.0)
        pygame.draw.line(surf,pal["carbon"],(int(v1[0]),int(v1[1])),(int(v2[0]),int(v2[1])),3); pygame.draw.line(surf,pal["neon"],(int(v1[0]),int(v1[1])),(int(v2[0]),int(v2[1])),1); safe_set_at(surf,v2[0],v2[1],pal["core"])
        if self.claw_spark_timer > 0:
            sr = max(2, int(6*(self.claw_spark_timer/16.0))); tx_i, ty_i = int(to[0]), int(to[1])
            pygame.draw.line(surf,pal["neon"],(tx_i-sr,ty_i),(tx_i+sr,ty_i),1); pygame.draw.line(surf,pal["neon"],(tx_i,ty_i-sr),(tx_i,ty_i+sr),1); safe_set_at(surf,tx_i,ty_i,(255,255,255))

    def _draw_head_prosoma(self, surf, hp, ang, k, ev, pal, peeking=False):
        jw = 0 if mercy_timer>0 else math.sin(self.time_acc*(30.0 if self.is_feasting else (5.5 if peeking else 4.2)))*(0.34 if self.is_feasting else 0.24)
        for side in (-1, 1):
            pts = tuple((int(p[0]),int(p[1])) for p in (xform_pt(hp[0],hp[1],ang,k,10.2,side*3.0), xform_pt(hp[0],hp[1],ang,k,14.8,side*(4.3+jw*3.5)), xform_pt(hp[0],hp[1],ang,k,17.5,side*(1.8+jw*2.2))))
            pygame.draw.lines(surf,C_OUT,False,pts,3); pygame.draw.lines(surf,pal["metal_h"] if pal["gold"] else pal["spec"],False,pts,1)
        hw = 10.4*(1.0+0.08*ev)
        draw_sculpted_plate(surf,hp[0],hp[1],ang,k,((13.2,0.0),(8.8,-hw*0.74),(-1.2,-hw),(-8.6,-hw*0.76),(-9.8,0.0),(-8.6,hw*0.76),(-1.2,hw),(8.8,hw*0.74)),
                            ((9.8,0.0),(6.2,-hw*0.52),(-0.8,-hw*0.74),(-6.2,-hw*0.52),(-7.0,0.0),(-6.2,hw*0.52),(-0.8,hw*0.74),(6.2,hw*0.52)),
                            pal,ridge_pts=((7.2,0.0),(2.4,-hw*0.34),(-4.2,-hw*0.28),(-4.2,hw*0.28),(2.4,hw*0.34)))
        for sd in (-1, 1):
            g1, g2 = xform_pt(hp[0],hp[1],ang,k,1.0,sd*hw*0.64), xform_pt(hp[0],hp[1],ang,k,-5.2,sd*hw*0.58)
            pygame.draw.line(surf,pal["carbon"],(int(g1[0]),int(g1[1])),(int(g2[0]),int(g2[1])),2); safe_set_at(surf,lerp(g1[0],g2[0],0.4),lerp(g1[1],g2[1],0.4),pal["neon"])
        cr1, cr2 = xform_pt(hp[0],hp[1],ang,k,8.2,0.0), xform_pt(hp[0],hp[1],ang,k,-5.8,0.0); pygame.draw.line(surf,pal["carbon"],(int(cr1[0]),int(cr1[1])),(int(cr2[0]),int(cr2[1])),1)
        if pal["gold"]:
            cp = tuple((int(p[0]),int(p[1])) for p in (xform_pt(hp[0],hp[1],ang,k,-2.2,-hw*0.58), xform_pt(hp[0],hp[1],ang,k,4.2,0.0), xform_pt(hp[0],hp[1],ang,k,-2.2,hw*0.58)))
            pygame.draw.lines(surf,C_OUT,False,cp,3); pygame.draw.lines(surf,pal["metal_h"],False,cp,1); pygame.draw.circle(surf,pal["neon"] if pal["overlord"] else pal["spec"],cp[1],1)
        for sd in (-1, 1):
            ea, eb = xform_pt(hp[0],hp[1],ang,k,7.8,sd*2.0), xform_pt(hp[0],hp[1],ang,k,5.2,sd*4.3)
            pygame.draw.line(surf,C_OUT,(int(ea[0]),int(ea[1])),(int(eb[0]),int(eb[1])),3); pygame.draw.line(surf,pal["eye"],(int(ea[0]),int(ea[1])),(int(eb[0]),int(eb[1])),1)
            safe_set_at(surf,ea[0],ea[1],pal["core"]); e2 = xform_pt(hp[0],hp[1],ang,k,2.8,sd*6.1); safe_set_at(surf,e2[0],e2[1],pal["eye"])

    def _draw_tail_transition_collar(self, surf, sp6_p, rear_ang, k, ev, pal, is_od, is_hot):
        wf, wb = 8.0*(1.0+0.08*ev), 6.5*(1.0+0.06*ev)
        draw_sculpted_plate(surf,sp6_p[0],sp6_p[1],rear_ang,k,((2.2,-wf*0.86),(-0.8,-wf*0.92),(-5.2,-wb),(-6.8,0.0),(-5.2,wb),(-0.8,wf*0.92),(2.2,wf*0.86)),
                            ((1.2,-wf*0.64),(-0.8,-wf*0.68),(-4.0,-wb*0.74),(-5.2,0.0),(-4.0,wb*0.74),(-0.8,wf*0.68),(1.2,wf*0.64)),
                            pal,gold_band=pal["gold"],ridge_pts=((0.6,-wf*0.36),(-3.4,-wb*0.42),(-3.4,wb*0.42),(0.6,wf*0.36)),soft_seam=True)
        r1, r2 = xform_pt(sp6_p[0],sp6_p[1],rear_ang,k,-4.6,-wb*0.84), xform_pt(sp6_p[0],sp6_p[1],rear_ang,k,-4.6,wb*0.84); pygame.draw.line(surf,pal["carbon"],(int(r1[0]),int(r1[1])),(int(r2[0]),int(r2[1])),2)
        v1, v2 = xform_pt(sp6_p[0],sp6_p[1],rear_ang,k,0.6,0.0), xform_pt(sp6_p[0],sp6_p[1],rear_ang,k,-4.2,0.0)
        pygame.draw.line(surf,pal["carbon"],(int(v1[0]),int(v1[1])),(int(v2[0]),int(v2[1])),3); pygame.draw.line(surf,pal["neon"] if (is_od or is_hot) else pal["core"],(int(v1[0]),int(v1[1])),(int(v2[0]),int(v2[1])),1)

    def _draw_unified_shadow(self, surf, body_z, leg_poses, claws_3d, tail_base, tail_nodes, telson, st_tip_3d, hidden_body):
        self.sh_lo.fill(self.sh_ck); sh_col = (10,7,14); anchor = self.spine[3]
        gx, gy = (int(round(anchor["x"]))//2)*2, (int(round(anchor["y"]))//2)*2; hlo = self.sh_lo_sz*0.5; sc_s = 0.5; cs = self.CLAW_SCALE
        def ts(wx, wy, wz): return (wx+wz*0.25-gx)*sc_s+hlo, (wy+wz*0.31-gy)*sc_s+hlo
        if not hidden_body:
            for _, (r3, j1, j2, f3) in leg_poses:
                sr, s1, s2, sf = ts(*r3), ts(*j1), ts(*j2), ts(*f3)
                draw_shadow_seg(self.sh_lo,sr,s1,5.6*self.scale*sc_s,4.4*self.scale*sc_s,sh_col); draw_shadow_seg(self.sh_lo,s1,s2,4.2*self.scale*sc_s,3.0*self.scale*sc_s,sh_col); draw_shadow_seg(self.sh_lo,s2,sf,2.8*self.scale*sc_s,1.6*self.scale*sc_s,sh_col)
            for _, sh, el, wr, _ in claws_3d:
                ss, se, sw = ts(*sh), ts(*el), ts(*wr)
                draw_shadow_seg(self.sh_lo,ss,se,7.2*cs*self.scale*sc_s,6.2*cs*self.scale*sc_s,sh_col); draw_shadow_seg(self.sh_lo,se,sw,6.8*cs*self.scale*sc_s,9.4*cs*self.scale*sc_s,sh_col); pygame.draw.circle(self.sh_lo,sh_col,(int(sw[0]),int(sw[1])),max(3,int(9.2*cs*self.scale*sc_s)))
            for seg, r in zip(self.spine, (10.8,11.0,11.7,11.3,10.3,8.8,7.7)):
                sp = ts(seg["x"], seg["y"], body_z); pygame.draw.circle(self.sh_lo, sh_col, (int(sp[0]),int(sp[1])), max(2,int(r*self.scale*sc_s)))
        else:
            sp_h = ts(self.spine[0]["x"]+math.cos(self.spine[0]["a"])*4.0*self.scale, self.spine[0]["y"]+math.sin(self.spine[0]["a"])*4.0*self.scale, 3.5); pygame.draw.circle(self.sh_lo, sh_col, (int(sp_h[0]),int(sp_h[1])), max(2,int(9.8*self.scale*sc_s)))
        tw = (13.4,12.0,10.8,9.6,8.4,7.4,6.4); prev = ts(*tail_base)
        for idx, nd in enumerate(tail_nodes): cur = ts(*nd); draw_shadow_seg(self.sh_lo,prev,cur,tw[idx]*self.scale*sc_s,tw[idx+1]*self.scale*sc_s,sh_col); prev = cur
        st_tel, st_end = ts(*telson), ts(*st_tip_3d); draw_shadow_seg(self.sh_lo,prev,st_tel,6.4*self.scale*sc_s,5.2*self.scale*sc_s,sh_col); draw_shadow_seg(self.sh_lo,st_tel,st_end,4.8*self.scale*sc_s,1.0*self.scale*sc_s,sh_col)
        pygame.transform.scale(self.sh_lo, (self.sh_hi_sz,self.sh_hi_sz), self.sh_hi); self.sh_hi.set_alpha(int(lerp(144,62,clamp(self.leap_z/72.0,0.0,1.0)))); surf.blit(self.sh_hi, self.sh_hi.get_rect(center=(gx,gy)))

    def draw_leap_aim_low(self, surf):
        h = self.segments[0]; hp_l = _pt(h.x, h.y)
        if self.leap_state == "charging":
            rad = _lr(24); pygame.draw.circle(surf, (84,24,30), hp_l, rad, 1)
            pts = [(int(hp_l[0]+math.cos(-1.5708+6.2832*i/20.0)*rad), int(hp_l[1]+math.sin(-1.5708+6.2832*i/20.0)*rad)) for i in range(max(1,int(20*self.leap_charge))+1)]
            if len(pts) >= 2: pygame.draw.lines(surf, (238,62,74), False, pts, 2)
            pygame.draw.circle(surf, (248,128,134), hp_l, max(1,int(3*self.leap_charge)))
        elif self.leap_state == "aiming":
            ax, ay = self.leap_aim_pos; dist = math.hypot(ax-h.x, ay-h.y); dots = max(6, int(dist/26))
            for i in range(1, dots):
                t = i/float(dots); dp = _pt(lerp(h.x,ax,t), lerp(h.y,ay,t)-math.sin(t*math.pi)*min(96.0,dist*0.28))
                pygame.draw.rect(surf, (244,72,82) if i%2==0 else (176,38,48), (dp[0]-1, dp[1]-1, 2, 2))
            ap_l = _pt(ax, ay); cr = _lr(14); pulse = 1.0 + 0.06*math.sin(pygame.time.get_ticks()*0.015)
            ring_r = _lr(124*(1.25 if self.is_overlord else 1.0)*self.get_paragon_bonuses()["rad"])
            pygame.draw.circle(surf, (156,34,44), ap_l, ring_r, 1); pygame.draw.circle(surf, (242,66,76), ap_l, max(4,int(_lr(24)*pulse)), 1)
            pygame.draw.line(surf,(248,108,114),(ap_l[0]-cr,ap_l[1]),(ap_l[0]+cr,ap_l[1]),1); pygame.draw.line(surf,(248,108,114),(ap_l[0],ap_l[1]-cr),(ap_l[0],ap_l[1]+cr),1)

    def draw_cocoon_low(self, surf):
        cx, cy = self.cocoon_pos; sway_x = math.sin(self.cocoon_sway_t*3.6)*14.0; sway_y = math.cos(self.cocoon_sway_t*2.6)*6.0
        sp_sh = _pt(cx+sway_x*0.35, cy+12); pygame.draw.ellipse(surf, C_GROUND_SHADOW, (sp_sh[0]-_lr(24), sp_sh[1]-_lr(12), _lr(48), _lr(24)))
        op = _pt(cx+sway_x, cy+sway_y-96.0*self.cocoon_wrap_prog); pygame.draw.line(surf,(226,224,240),_pt(cx,max(MIN_Y+4,cy-165.0)),op,1)
        rw, rh = _lr(22), _lr(32)
        pygame.draw.ellipse(surf,(132,126,148),(op[0]-rw-1,op[1]-rh-1,(rw+1)*2,(rh+1)*2)); pygame.draw.ellipse(surf,(218,214,228),(op[0]-rw,op[1]-rh,rw*2,rh*2))
        pygame.draw.ellipse(surf,(248,246,254),(op[0]-rw//2,op[1]-rh+2,max(2,rw),max(2,int(rh*0.65))))
        for k_y in (-12,-5,2,9,16):
            yy = op[1]+int(k_y*_SI*1.5); pygame.draw.line(surf,(164,158,178),(op[0]-rw+2,yy-2),(op[0]+rw-2,yy+2),1); pygame.draw.line(surf,(244,242,252),(op[0]-rw+2,yy+2),(op[0]+rw-2,yy-2),1)
        bw = _lr(52); bx, by = op[0]-bw//2, op[1]-rh-7; pygame.draw.rect(surf,(28,20,26),(bx,by,bw,3))
        pygame.draw.rect(surf,(238,68,78),(bx+1,by+1,max(1,int((bw-2)*(self.cocoon_timer/max(0.1,self.cocoon_max)))),1))

    def draw_low(self, surf, soil_tint=DAY_TINT):
        if self.cocoon_timer > 0: self.draw_cocoon_low(surf); return
        pal, k, cs, ev = self.pal, self.scale, self.CLAW_SCALE, self.evo_f
        body_z = max(2.0, self.base_z*k + self.body_sway_z + self.leap_z - self.burrow_depth*14.0)
        hidden_body = (self.burrow_depth >= 0.42); is_od = (self.is_overdrive and not self.is_magma and mercy_timer <= 0); is_hot = (self.is_magma or (self.poison_timer>0 and mercy_timer<=0))
        def p3(pt): return (pt[0], pt[1]-pt[2]*0.65)
        leg_poses = [(lg, lg.pose_3d(self, body_z, self.body_pitch, self.body_roll)) for lg in self.legs]
        claws_3d = self._compute_claws_3d(body_z); tail_base, tail_nodes, telson, st_s, st_e = self._compute_tail_3d(body_z)
        self._draw_unified_shadow(surf, body_z, leg_poses, claws_3d, tail_base, tail_nodes, telson, st_e, hidden_body)
        p_chain = [p3(tail_base)] + [p3(nd) for nd in tail_nodes]; base_r = (6.6,5.95,5.3,4.7,4.15,3.6,3.15); zr = max(2.0,body_z) if not hidden_body else 4.0
        radii = [base_r[i]*k*(1.0+(pt[2]-zr)*0.0038) for i, pt in enumerate([tail_base]+tail_nodes)]
        if not hidden_body:
            leg_poses.sort(key=lambda it: it[1][1][1])
            for _, (r3, j1, j2, f3) in leg_poses:
                pr, p1, p2, pf = p3(r3), p3(j1), p3(j2), p3(f3)
                draw_modern_limb(surf,pr,p1,6.0*k,4.7*k,pal,accent_core=is_od); draw_modern_limb(surf,p1,p2,4.5*k,3.2*k,pal); draw_modern_limb(surf,p2,pf,3.0*k,1.7*k,pal,metallic=pal["gold"])
                draw_joint_ring(surf,p1,2.5*k,pal,glow_core=(is_od or pal["gold"])); draw_joint_ring(surf,p2,1.8*k,pal)
                ta = math.atan2(pf[1]-p2[1],pf[0]-p2[0]); tf = (pf[0]+math.cos(ta)*2.8*k, pf[1]+math.sin(ta)*2.8*k)
                pygame.draw.line(surf,C_OUT,(int(pf[0]),int(pf[1])),(int(tf[0]),int(tf[1])),2); safe_set_at(surf,tf[0],tf[1],pal["edge"])
            for side, sh, el, wr, po in claws_3d:
                ps, pe, pw_p = p3(sh), p3(el), p3(wr)
                draw_modern_limb(surf,ps,pe,7.6*k*cs,6.4*k*cs,pal,accent_core=is_od); draw_modern_limb(surf,pe,pw_p,6.6*k*cs,7.4*k*cs,pal,accent_core=is_od,metallic=pal["gold"])
                pygame.draw.line(surf,pal["metal_m"],(int(lerp(ps[0],pe[0],0.32)),int(lerp(ps[1],pe[1],0.32))),(int(lerp(pe[0],pw_p[0],0.35)),int(lerp(pe[1],pw_p[1],0.35))),1)
                draw_joint_ring(surf,pe,4.0*k*cs,pal,glow_core=True); self._draw_massive_chela(surf,side,pe,pw_p,po,pal)
            for i in range(6, 0, -1):
                pa, pb = p3((self.spine[i]["x"],self.spine[i]["y"],body_z)), p3((self.spine[i-1]["x"],self.spine[i-1]["y"],body_z))
                pygame.draw.line(surf,pal["carbon"],(int(pa[0]),int(pa[1])),(int(pb[0]),int(pb[1])),max(4,int(9*k)))
            sp6_p = p3((self.spine[6]["x"],self.spine[6]["y"],body_z)); ra = self.spine[6]["a"]
            tail_under = (not self.is_stinging and p_chain[1][1] < sp6_p[1]-0.5); start_tail_idx = 0
            if tail_under:
                ue = 2 if (p_chain[2][1] < sp6_p[1]+2.0) else 1
                for idx in range(ue): draw_sculpted_tail_vertebra(surf,p_chain[idx],p_chain[idx+1],radii[idx],radii[idx+1],pal,idx,self.pulse_phase,is_od,is_hot,draw_root_cap=(idx>0))
                start_tail_idx = ue
            self._draw_tail_transition_collar(surf, sp6_p, ra, k, ev, pal, is_od, is_hot)
            for i in range(6, 0, -1):
                seg = self.spine[i]; sp_p = p3((seg["x"],seg["y"],body_z)); wp = (10.1,11.3,11.7,11.0,9.7,8.3)[i-1]*(1.0+0.10*ev); lp = (7.7,8.3,8.3,7.8,7.5,7.1)[i-1]
                if pal["spikes"]:
                    sl = (3.4+3.6*ev)*(1.0 if i<=4 else 0.65)
                    for sd in (-1, 1):
                        tri = tuple((int(p[0]),int(p[1])) for p in (xform_pt(sp_p[0],sp_p[1],seg["a"],k,lp*0.25,sd*wp*0.86), xform_pt(sp_p[0],sp_p[1],seg["a"],k,-lp*0.65,sd*wp*0.76), xform_pt(sp_p[0],sp_p[1],seg["a"],k,-lp*0.95,sd*(wp+sl))))
                        pygame.draw.polygon(surf,C_OUT,tri,2); pygame.draw.polygon(surf,pal["carbon"],tri); pygame.draw.line(surf,pal["metal_h"] if pal["gold"] else pal["lit"],tri[0],tri[2],1); safe_set_at(surf,tri[2][0],tri[2][1],pal["spec"])
                draw_sculpted_plate(surf,sp_p[0],sp_p[1],seg["a"],k,((lp*0.90,-wp*0.74),(lp*0.22,-wp),(-lp*0.74,-wp*0.92),(-lp*1.08,0.0),(-lp*0.74,wp*0.92),(lp*0.22,wp),(lp*0.90,wp*0.74)),
                                    ((lp*0.62,-wp*0.54),(lp*0.14,-wp*0.78),(-lp*0.52,-wp*0.70),(-lp*0.74,0.0),(-lp*0.52,wp*0.70),(lp*0.14,wp*0.78),(lp*0.62,wp*0.54)),
                                    pal,gold_band=(pal["gold"] and i%2==1),ridge_pts=((lp*0.36,-wp*0.38),(-lp*0.36,-wp*0.44),(-lp*0.36,wp*0.44),(lp*0.36,wp*0.38)),soft_seam=True)
                ef = max(0.0,1.0-abs(i-self.pulse_phase)/2.4); cc = pal["core"] if (ef>0.55 or self.is_magma) else (pal["neon"] if (ef>0.18 or is_od or is_hot) else pal["carbon"])
                c1, c2 = xform_pt(sp_p[0],sp_p[1],seg["a"],k,lp*0.34,0.0), xform_pt(sp_p[0],sp_p[1],seg["a"],k,-lp*0.44,0.0)
                pygame.draw.line(surf,pal["carbon"],(int(c1[0]),int(c1[1])),(int(c2[0]),int(c2[1])),3); pygame.draw.line(surf,cc,(int(c1[0]),int(c1[1])),(int(c2[0]),int(c2[1])),1)
            if not tail_under:
                draw_sculpted_tail_vertebra(surf,p_chain[0],p_chain[1],radii[0],radii[1],pal,0,self.pulse_phase,is_od,is_hot,draw_root_cap=False)
                lp_ = tuple((int(p[0]),int(p[1])) for p in (xform_pt(sp6_p[0],sp6_p[1],ra,k,-3.4,-6.2), xform_pt(sp6_p[0],sp6_p[1],ra,k,-5.2,0.0), xform_pt(sp6_p[0],sp6_p[1],ra,k,-3.4,6.2)))
                pygame.draw.lines(surf,C_OUT,False,lp_,3); pygame.draw.lines(surf,pal["metal_h"] if pal["gold"] else pal["lit"],False,lp_,1); start_tail_idx = 1
            h = self.spine[0]; self._draw_head_prosoma(surf,p3((h["x"],h["y"],body_z)),norm_angle(h["a"]+(math.sin(self.time_acc*26.0)*0.06 if self.is_feasting else 0.0)),k,ev,pal,False)
        else:
            self._draw_burrow_sand_mound(surf,soil_tint); h = self.spine[0]; ha_p = norm_angle(h["a"]+(math.sin(self.time_acc*1.9)*0.14 if self.leap_state is None else 0.0))
            c_h, s_h = math.cos(h["a"]), math.sin(h["a"]); nx_h, ny_h = -s_h, c_h
            self._draw_head_prosoma(surf,p3((h["x"]+c_h*5.2*k,h["y"]+s_h*5.2*k,3.5)),ha_p,k*0.96,ev,pal,True)
            tw, tm, ts_c = tint_rgb(TERR_WARM,soil_tint), tint_rgb(TERR_MID,soil_tint), tint_rgb(TERR_SAND,soil_tint)
            for ol, rc, cc_ in ((-7.4,3.0,tm),(-3.8,3.6,tw),(0.0,4.0,ts_c),(3.8,3.6,tw),(7.4,3.0,tm)):
                pygame.draw.circle(surf,cc_,(int(round(h["x"]-c_h*2.5*k+nx_h*ol*k)),int(round(h["y"]-s_h*2.5*k+ny_h*ol*k))),max(2,int(rc*k)))
            start_tail_idx = 0
        for idx in range(start_tail_idx, len(p_chain)-1): draw_sculpted_tail_vertebra(surf,p_chain[idx],p_chain[idx+1],radii[idx],radii[idx+1],pal,idx,self.pulse_phase,is_od,is_hot,True)
        p_last, p_tel, p_ss, p_st = p_chain[-1], p3(telson), p3(st_s), p3(st_e); pt = 1.0+(telson[2]-max(2.0,body_z))*0.0040
        draw_sculpted_tail_vertebra(surf,p_last,p_tel,radii[-1],2.95*k*pt,pal,6,self.pulse_phase,is_od,is_hot,True)
        draw_straight_conical_stinger(surf,p_ss,p_st,2.95*k*pt,pal,is_hot,self.time_acc)
        ta_t = math.atan2(p_st[1]-p_tel[1], p_st[0]-p_tel[0])
        draw_sculpted_plate(surf,p_tel[0],p_tel[1],ta_t,k*pt,((6.4,0.0),(3.4,-3.7),(-3.2,-3.9),(-6.8,-1.8),(-6.8,1.8),(-3.2,3.9),(3.4,3.7)),((4.4,0.0),(2.0,-2.5),(-2.2,-2.7),(-4.6,0.0),(-2.2,2.7),(2.0,2.5)),pal,gold_band=pal["gold"])
        tv1, tv2 = xform_pt(p_tel[0],p_tel[1],ta_t,k*pt,-3.0,0.0), xform_pt(p_tel[0],p_tel[1],ta_t,k*pt,3.2,0.0)
        pygame.draw.line(surf,pal["carbon"],(int(tv1[0]),int(tv1[1])),(int(tv2[0]),int(tv2[1])),3); pygame.draw.line(surf,pal["neon"],(int(tv1[0]),int(tv1[1])),(int(tv2[0]),int(tv2[1])),1); safe_set_at(surf,tv2[0],tv2[1],pal["core"])
        if self.webbed_timer > 0 and self.leap_state != "leaping":
            hp_l = _pt(self.segments[0].x, self.segments[0].y); wr = _lr(26*k)
            for aw in (0.3, 1.4, 2.5, 3.6): pygame.draw.line(surf,(238,238,250),(int(hp_l[0]+math.cos(aw)*wr),int(hp_l[1]+math.sin(aw)*wr)),(int(hp_l[0]-math.cos(aw+0.4)*wr),int(hp_l[1]-math.sin(aw+0.4)*wr)),1)
        if game_settings["lighting"] and mercy_timer <= 0:
            stamp_glow_low(surf, p_tel[0], p_tel[1], 18*k, pal["glow"], 0.30 if (is_hot or is_od) else 0.18)
            if hidden_body or is_hot or pal["gold"]:
                hp_g = p3((self.spine[0]["x"], self.spine[0]["y"], 3.5 if hidden_body else body_z))
                stamp_glow_low(surf, hp_g[0], hp_g[1], 16*k if hidden_body else 22*k, pal["glow"], 0.22)

def start_queen_mercy():
    global mercy_timer, mercy_outcome, mercy_beat_idx, queen_death_count, is_user_touching, boss_projectiles
    chance = max(0.0, 0.50 - 0.10*queen_death_count); queen_death_count += 1; mercy_outcome = (random.random() < chance)
    mercy_timer, mercy_beat_idx, is_user_touching = 5.0, 0, False; boss_projectiles = []
    if scorpion.feasting_centipede is not None: scorpion.feasting_centipede.captured_by_player = False
    scorpion.is_feasting = scorpion.is_stinging = scorpion.is_burrowed = False; scorpion.feasting_boss = scorpion.feasting_centipede = None; scorpion.leap_state = None
    if active_boss is not None: active_boss.telegraph_timer = active_boss.dash_timer = 0.0
    add_shake(16); haptic(220, 220, low=0.80, high=0.70); play_snd(snd_hurt)
# ==================== ESCALATED CYBER BOSSES ====================
class ModularLeg:
    def __init__(self, boss, side, ml, ift, mft, gid, pseg, spec):
        self.boss, self.side, self.ml, self.ift, self.mft, self.gid, self.pseg, self.spec = boss, side, ml, ift, mft, gid, pseg, spec
        self.cp, self.tp, self.sp, self.lift, self.st, self.comp = [0.,0.], [0.,0.], [0.,0.], 0., 1., 1.
    def init_pos(self, bx, by, ang):
        fx, fy = to_world(self.ift[0], self.ift[1], bx, by, ang, self.spec["scale_w"], self.boss.scale)
        self.cp, self.tp = [float(fx), float(fy)], [float(fx), float(fy)]
    def update(self, bx, by, ang, mv, spd, vx, vy, grp, bl, dt60=1.0):
        S = self.boss.scale
        ix, iy = to_world(lerp(self.ift[0],self.mft[0],bl), lerp(self.ift[1],self.mft[1],bl), bx, by, ang, self.spec["scale_w"], S)
        ix += vx*8.5*S; iy += vy*8.5*S
        if mv and self.st>=1 and math.hypot(ix-self.cp[0], iy-self.cp[1])>26*S and self.gid==grp: self.sp, self.tp, self.st = list(self.cp), [ix,iy], 0.0
        if self.st < 1:
            self.st += 0.17*max(1.0,spd*0.45)*dt60
            if self.st >= 1: self.st, self.cp, self.lift = 1.0, list(self.tp), 0.0; emit_particles(self.cp[0],self.cp[1],self.spec["c_spark"],2,0.5)
            else: t = self.st; ez = t*t*(3-2*t); self.cp[0], self.cp[1], self.lift = lerp(self.sp[0],self.tp[0],ez), lerp(self.sp[1],self.tp[1],ez), math.sin(t*math.pi)*22*S
        self.comp = lerp(self.comp, 1.15 if self.lift>2 else 0.72, damp(0.22, dt60))
    def draw_low(self, surf, bx, by, ang, hix, hiy, sh=False):
        S = self.boss.scale; hx, hy = to_world(self.ml[0], self.ml[1], bx, by, ang, self.spec["scale_w"], S)
        if sh:
            ox, oy = 14*S, 16*S; fx, fy = self.cp[0]+ox+self.lift*0.25, self.cp[1]+oy+self.lift*0.35; hx += ox; hy += oy
            kx, ky = solve_ik(hx, hy, fx, fy, 54*S, 66*S, self.side)
            pygame.draw.line(surf,C_GROUND_SHADOW,_pt(hx,hy),_pt(kx,ky),_lw(8*S)); pygame.draw.line(surf,C_GROUND_SHADOW,_pt(kx,ky),_pt(fx,fy),_lw(6*S)); return
        fx, fy = self.cp[0], self.cp[1]-self.lift; kx, ky = solve_ik(hx, hy, fx, fy, 54*S, 66*S, self.side)
        sa = math.atan2(fy-ky, fx-kx); dx1, dy1 = kx-hx, ky-hy; l1 = max(1e-4,math.hypot(dx1,dy1)); n1x, n1y = -dy1/l1*5.8*S, dx1/l1*5.8*S
        fp = _pts(((hx-n1x*0.9,hy-n1y*0.9),(hx+n1x*1.15,hy+n1y*1.15),(kx+n1x*0.72,ky+n1y*0.72),(kx-n1x*0.65,ky-n1y*0.65)))
        pygame.draw.polygon(surf,self.spec["c_chassis"],fp); pygame.draw.polygon(surf,self.spec["c_dark"],fp,1)
        ph, pk, pf = _pt(hx,hy), _pt(kx,ky), _pt(fx,fy); pygame.draw.line(surf,self.spec["c_main"],ph,pk,_lw(2.2*S))
        pygame.draw.circle(surf,self.spec["c_chassis"],pk,_lr(8.5*S)); pygame.draw.circle(surf,self.spec["c_metal"],pk,_lr(5.5*S)); pygame.draw.circle(surf,self.spec["c_main"],pk,_lr(2.8*S))
        draw_spring_low(surf,(kx,ky),(kx+(fx-kx)*0.88,ky+(fy-ky)*0.88),self.comp,self.spec["c_spring"],S=S)
        draw_hose_low(surf,(hx,hy),(kx,ky),6*S,hix*0.4,hiy*0.4,self.spec["c_chassis"],self.spec["c_main"],S=S)
        ft = self.spec["foot"]
        if ft == "blade":
            bd = sa+0.45*self.side; b1, b2 = _pt(fx-math.cos(bd)*12*S,fy-math.sin(bd)*12*S), _pt(fx+math.cos(sa)*10*S,fy+math.sin(sa)*10*S)
            pygame.draw.polygon(surf,self.spec["c_chassis"],[pf,b1,b2]); pygame.draw.line(surf,self.spec["c_main"],b1,b2,_lw(2.4*S))
        elif ft == "heavy_pad": pygame.draw.circle(surf,self.spec["c_metal"],pf,_lr(6*S)); pygame.draw.line(surf,self.spec["c_main"],(pf[0]-_lr(4*S),pf[1]),(pf[0]+_lr(4*S),pf[1]),_lw(2.8*S))
        elif ft == "stilt": tp = _pt(fx+math.cos(sa)*7*S,fy+math.sin(sa)*7*S); pygame.draw.line(surf,self.spec["c_main"],pf,tp,_lw(2.5*S)); pygame.draw.circle(surf,self.spec["c_core"],tp,max(1,_lr(2*S)))
        elif ft == "talon":
            for ao in (-0.42,0.42): pygame.draw.line(surf,self.spec["c_main"],pf,_pt(fx+math.cos(sa+ao)*10*S,fy+math.sin(sa+ao)*10*S),_lw(2.2*S))
        elif ft == "strider":
            for ao in (-0.52,0,0.52):
                tp = _pt(fx+math.cos(sa+ao)*(10 if ao==0 else 7)*S,fy+math.sin(sa+ao)*(10 if ao==0 else 7)*S)
                pygame.draw.line(surf,self.spec["c_main"],pf,tp,_lw(2.4*S)); pygame.draw.circle(surf,self.spec["c_core"],tp,max(1,_lr(1.8*S)))
        else: pygame.draw.circle(surf,self.spec["c_core"],pf,_lr(4*S)); pygame.draw.circle(surf,self.spec["c_main"],pf,max(1,_lr(2*S)))

BOSS_SPECIES = [
    {"id":0,"name":"CRIMSON","c_main":(218,58,76),"c_dark":(122,32,42),"c_glow":(238,108,122),"c_core":(252,242,240),"c_chassis":(30,28,36),"c_metal":(96,102,114),"c_spring":(204,162,74),"c_spark":(232,76,92),"base_speed":4.4,"claw":"mantis","head":"v_visor","tail":"whip_fork","body":"aero_flaps","foot":"blade","scale_w":1.0},
    {"id":1,"name":"TITAN","c_main":(228,166,46),"c_dark":(136,88,24),"c_glow":(240,142,54),"c_core":(252,242,208),"c_chassis":(36,34,38),"c_metal":(108,112,122),"c_spring":(86,90,102),"c_spark":(242,174,64),"base_speed":3.5,"claw":"crusher","head":"bunker","tail":"pile_driver","body":"exhaust_stacks","foot":"heavy_pad","scale_w":1.35},
    {"id":2,"name":"PHANTOM","c_main":(74,198,226),"c_dark":(36,102,134),"c_glow":(118,186,238),"c_core":(228,246,252),"c_chassis":(26,28,38),"c_metal":(82,98,118),"c_spring":(68,176,204),"c_spark":(92,216,238),"base_speed":4.8,"claw":"needle","head":"tri_eye","tail":"emp_orb","body":"stealth_fins","foot":"stilt","scale_w":0.88},
    {"id":3,"name":"CORRUPTOR","c_main":(96,214,108),"c_dark":(42,114,54),"c_glow":(166,226,86),"c_core":(234,248,228),"c_chassis":(32,36,30),"c_metal":(88,108,92),"c_spring":(136,184,74),"c_spark":(112,226,122),"base_speed":4.0,"claw":"xeno_jaw","head":"crest","tail":"tri_syringe","body":"acid_vials","foot":"talon","scale_w":1.05},
    {"id":4,"name":"SOLARIS","c_main":(242,204,68),"c_dark":(148,114,34),"c_glow":(242,158,64),"c_core":(254,252,238),"c_chassis":(40,36,34),"c_metal":(196,188,174),"c_spring":(222,178,64),"c_spark":(248,222,102),"base_speed":4.3,"claw":"solar_glaive","head":"halo_star","tail":"solar_lance","body":"solar_wings","foot":"strider","scale_w":1.1},
]

class CyberBossScorpion:
    EAT_DURATION = 90.0; TELEGRAPH_DURATION = 38.0
    is_golden_queen = is_taragoliath = is_mantis = is_vespa = False
    def __init__(self, x, y, species_idx=0):
        self.spec, self.species_idx = BOSS_SPECIES[species_idx % len(BOSS_SPECIES)], species_idx % len(BOSS_SPECIES)
        self.tier = CYBER_BOSS_REWARDS[self.species_idx]; self.x, self.y, self.angle = float(x), float(y), math.pi/2
        self.base_scale, self.growth_factor = 0.72*(1.05**self.species_idx), 1.0
        self.scale, self.ants_eaten, self.state, self.target_y = self.base_scale, 0, "entering", MIN_Y+120
        self.threat_radius = 299.0*self.scale; self.max_hp = self.hp = float(self.tier["boss_hp"])
        self.speed = self.vel_x = self.vel_y = self.turn_rate = self.body_bend = self.rear_bend = self.head_turn = self.tail_inertia = 0.0
        self.max_speed = self.spec["base_speed"]; self.stance_blend = self.hose_ix = self.hose_iy = self.aero_flap_open = self.gait_timer = 0.0
        self.anim_tick, self.active_tripod = random.uniform(0,10), 0
        self.attack_timer = self.contact_cooldown = self.stun_timer = self.eat_timer = self.ant_lunge_timer = self.ant_lunge_cd = self.ant_lunge_ang = 0.0
        self.seg_dist, self.eat_ant_ref, self.eat_ant_palette = 28.0, None, None
        self.eat_ant_scale, self.eat_ant_gold, self.eat_claw_clamp, self.eat_pulse, self._eat_marks = 0.65, False, 0.0, -1.0, set()
        self.telegraph_timer = self.dash_timer = self.dash_ang = self.telegraph_ang = 0.0
        self.ant_eat_cd = 6.0; self.ai_mode = "patrol"; self.patrol_target = self._pick_patrol_point(); self.patrol_timer = random.uniform(3.5,6.0)
        self.scan_timer = 0.0; self.scan_cd = random.uniform(4.8,7.6); self.scan_pulse_done = False
        self.last_seen_pos = None; self.player_unseen_time = 0.0; self.siege_hill = None; self.siege_cd = 12.0
        self.legs = [ModularLeg(self,1,(18,-26),(36,-110),(48,-94),0,0,self.spec), ModularLeg(self,1,(0,-32),(-6,-122),(0,-108),1,1,self.spec), ModularLeg(self,1,(-14,-28),(-54,-112),(-46,-96),0,2,self.spec),
                     ModularLeg(self,-1,(18,26),(36,110),(48,94),1,0,self.spec), ModularLeg(self,-1,(0,32),(-6,122),(0,108),0,1,self.spec), ModularLeg(self,-1,(-14,28),(-54,112),(-46,96),1,2,self.spec)]
        for leg in self.legs: leg.init_pos(self.x, self.y, self.angle)
    def get_hit_circles(self):
        S = self.scale; p0, p1, p2 = self._seg_tf(0), self._seg_tf(1), self._seg_tf(2)
        return ((p0[0], p0[1], 34.0*S), (p1[0], p1[1], 30.0*S), (p2[0], p2[1], 24.0*S))
    def _pick_patrol_point(self):
        bid = self.spec["id"]
        if bid == 1: return clamp_x(CAM_X+random.uniform(-160,160),75), clamp_y(CAM_Y+random.uniform(-190,190),75)
        elif bid == 3:
            side = random.randint(0,3)
            if side == 0: return random.uniform(MIN_X+85,MIN_X+175), random.uniform(MIN_Y+120,MAX_Y-120)
            if side == 1: return random.uniform(MAX_X-175,MAX_X-85), random.uniform(MIN_Y+120,MAX_Y-120)
            if side == 2: return random.uniform(MIN_X+110,MAX_X-110), random.uniform(MIN_Y+105,MIN_Y+195)
            return random.uniform(MIN_X+110,MAX_X-110), random.uniform(MAX_Y-195,MAX_Y-105)
        elif bid == 4: return clamp_x(CAM_X+random.uniform(-220,220),80), clamp_y(CAM_Y+random.uniform(-240,240),80)
        return random.uniform(MIN_X+95,MAX_X-95), random.uniform(MIN_Y+115,MAX_Y-95)
    def _emit_scan_radar(self):
        shockwaves.append([self.x, self.y, 12.0, (175.0 if self.spec["id"]!=4 else 220.0)*self.scale, self.spec["c_main"]]); play_snd(snd_spark, 220)
    def start_eating_ant(self, ant):
        if self.eat_timer>0 or self.telegraph_timer>0 or not ant.is_visible(): return
        ant.drop_heavy(); ant.captured_by_boss = True
        self.eat_timer, self.eat_ant_ref, self.eat_ant_palette, self.eat_ant_scale, self.eat_ant_gold = self.EAT_DURATION, ant, ant.p, ant.s, ant.is_gold
        self._eat_marks, self.eat_pulse, self.speed, self.vel_x, self.vel_y = set(), -1.0, 0.0, 0.0, 0.0
        play_snd(snd_catch); haptic(45,140); spill_blood(ant.x, ant.y, ant.blood_col, 8, 4.2)
    def finish_eating_ant(self):
        global queen_cooldown_sec
        if self.eat_ant_ref is not None:
            self.ants_eaten += 1; heal = 24.0 if self.eat_ant_gold else (7.0+self.species_idx*1.5)
            self.hp = min(self.max_hp, self.hp+heal); spawn_float_text(self.x, self.y-52*self.scale, f"BOSS +{int(heal)} HP", self.spec["c_glow"], 0.85)
            if self.eat_ant_gold: queen_cooldown_sec = 35.0
            if self.ants_eaten % 2 == 0:
                self.growth_factor *= 1.05; self.scale = self.base_scale*self.growth_factor; self.threat_radius = 299.0*self.scale
                emit_particles(self.x,self.y,self.spec["c_main"],18); play_snd(snd_evolve); add_shake(10)
            self.eat_ant_ref.captured_by_boss = False; self.eat_ant_ref.respawn(); self.eat_ant_ref = None
        self.ant_eat_cd = (6.5 if self.spec["id"]==3 else 7.5) if (self.hp < self.max_hp*0.60) else 14.0
        self.eat_timer = self.eat_claw_clamp = 0.0; self.eat_pulse = -1.0
    def release_eaten_ant(self):
        if self.eat_ant_ref is not None: self.eat_ant_ref.captured_by_boss = False; self.eat_ant_ref.respawn(); self.eat_ant_ref = None
        self.eat_timer = self.eat_claw_clamp = 0.0; self.eat_pulse = -1.0
    def _start_telegraph(self, px, py):
        bid = self.spec["id"]; self.telegraph_timer, self.telegraph_ang = self.TELEGRAPH_DURATION, math.atan2(py-self.y, px-self.x)
        spawn_float_text(self.x, self.y-96*self.scale, {0:"DASH!",1:"SLAM!",2:"EMP!",3:"ACID!",4:"SOLAR!"}.get(bid,"ATTACK!"), self.spec["c_main"], 1.02, 36)
        play_snd(snd_charge if bid in (1,4) else snd_sting)
    def _exec_attack(self, px, py, player):
        bid = self.spec["id"]; sp_dmg = self.tier["special"]
        if bid == 0: self.dash_timer, self.dash_ang, self.angle = 18.0, self.telegraph_ang, self.telegraph_ang; emit_particles(self.x,self.y,self.spec["c_main"],14,1.2); play_snd(snd_sting); add_shake(12)
        elif bid == 1:
            shockwaves.append([self.x,self.y,0,175*self.scale,self.spec["c_main"]]); add_shake(18); play_snd(snd_slam)
            for h in anthills:
                if h.active and math.hypot(h.x-self.x, h.y-self.y)<120: h.take_damage(2)
            if not player.is_burrowed and player.hits_circle(self.x, self.y, 175*self.scale): player.take_damage(sp_dmg, True, self.spec["name"])
        elif bid == 2:
            shockwaves.append([self.x,self.y,0,155*self.scale,(86,214,238)]); play_snd(snd_sting)
            if not player.is_burrowed and player.hits_circle(self.x, self.y, 155*self.scale): player.take_damage(sp_dmg, True, self.spec["name"])
        elif bid == 3:
            for off in (-0.22,0,0.22): a = self.telegraph_ang+off; boss_projectiles.append([self.x,self.y,math.cos(a)*6.5,math.sin(a)*6.5,125,self.spec["name"],(96,226,114),sp_dmg])
            play_snd(snd_sting)
        else:
            shockwaves.append([self.x,self.y,0,190*self.scale,(248,220,86)]); emit_magma_embers(self.x,self.y,14); play_snd(snd_charge)
            if not player.is_burrowed and player.hits_circle(self.x, self.y, 190*self.scale): player.take_damage(sp_dmg, True, self.spec["name"])
    def update(self, px, py, ants_list, player, dt60=1.0):
        dt = dt60/60.0; self.anim_tick += 0.11*dt60
        if self.contact_cooldown > 0: self.contact_cooldown = max(0.0, self.contact_cooldown-dt60)
        if self.ant_lunge_cd > 0: self.ant_lunge_cd = max(0.0, self.ant_lunge_cd-dt60)
        if self.ant_eat_cd > 0: self.ant_eat_cd = max(0.0, self.ant_eat_cd-dt)
        if self.siege_cd > 0: self.siege_cd = max(0.0, self.siege_cd-dt)
        if self.state == "entering":
            self.y += 2.6*dt60
            if self.y >= self.target_y: self.state = "active"; add_shake(18); haptic(200); play_snd(snd_slam); spawn_float_text(self.x, self.y-92*self.scale, f"BOSS: {self.spec['name']}!", self.spec["c_main"], 1.15, 70)
            return
        if self.state == "captured": return
        if self.stun_timer > 0: self.stun_timer = max(0.0, self.stun_timer-dt60); self.aero_flap_open *= 0.85**dt60; return
        if self.dash_timer > 0:
            self.dash_timer = max(0.0, self.dash_timer-dt60); ds = 13.5*self.scale; self.vel_x, self.vel_y = math.cos(self.dash_ang)*ds, math.sin(self.dash_ang)*ds
            self.x, self.y = clamp_x(self.x+self.vel_x*dt60,32), clamp_y(self.y+self.vel_y*dt60,32)
            if random.random()<0.6*dt60: emit_particles(self.x,self.y,self.spec["c_spark"],1,0.7)
            if self.contact_cooldown<=0 and not player.is_burrowed and player.hits_circles(self.get_hit_circles(), 6.0): player.take_damage(self.tier["special"], True, self.spec["name"]); self.contact_cooldown = 46.0; add_shake(16); haptic(210)
            for leg in self.legs: sx,sy,sa = self._seg_tf(leg.pseg); leg.update(sx,sy,sa,True,ds,self.vel_x,self.vel_y,self.active_tripod,1.0,dt60)
            return
        if self.telegraph_timer > 0:
            self.telegraph_timer -= dt60; self.speed = self.vel_x = self.vel_y = 0.0; self.aero_flap_open = lerp(self.aero_flap_open,1.0,damp(0.2,dt60))
            if self.spec["id"] in (0,3): self.telegraph_ang = math.atan2(py-self.y,px-self.x); self.angle = norm_angle(self.angle+norm_angle(self.telegraph_ang-self.angle)*damp(0.18,dt60))
            if self.telegraph_timer <= 0: self.telegraph_timer = 0.0; self._exec_attack(px, py, player)
            return
        if self.eat_timer > 0:
            self.eat_timer -= dt60; prog = 1.0-max(0.0,self.eat_timer)/self.EAT_DURATION
            self.stance_blend = lerp(self.stance_blend,0.25,damp(0.18,dt60)); dr = 0.82**dt60; self.hose_ix *= dr; self.hose_iy *= dr
            if prog < 0.20: self.eat_claw_clamp, self.aero_flap_open = lerp(0,1,prog/0.20), lerp(self.aero_flap_open,0.45,damp(0.18,dt60))
            elif prog < 0.60:
                self.eat_claw_clamp, self.head_turn, self.tail_inertia, self.aero_flap_open = 0.86+math.sin(prog*52)*0.14, math.sin(prog*44)*0.16, math.sin(prog*30)*0.10, 0.85
                for mk in (66,52,40):
                    if self.eat_timer<=mk and mk not in self._eat_marks and self.eat_ant_palette:
                        self._eat_marks.add(mk); ex,ey = to_world(78,0,self.x,self.y,self.angle,self.spec["scale_w"],self.scale)
                        spill_blood(ex,ey,self.eat_ant_palette["blood"],6,4.2); emit_particles(ex,ey,self.spec["c_spark"],3,0.7); play_snd(snd_chew if mk!=52 else snd_tear)
            elif prog < 0.83:
                self.eat_claw_clamp = 1.0
                if self.eat_timer<=35 and 35 not in self._eat_marks:
                    self._eat_marks.add(35); ex,ey = to_world(74,0,self.x,self.y,self.angle,self.spec["scale_w"],self.scale)
                    shockwaves.append([ex,ey,2,50*self.scale,self.spec["c_main"]]); emit_particles(ex,ey,self.spec["c_spark"],12,1.0); play_snd(snd_tear)
            else:
                sub = (prog-0.83)/0.17; self.eat_claw_clamp, self.eat_pulse, self.head_turn, self.aero_flap_open = lerp(1,0,sub), sub, self.head_turn*0.80, lerp(self.aero_flap_open,0.15,damp(0.15,dt60))
            if self.eat_timer <= 0: self.finish_eating_ant()
            return
        if self.ant_lunge_timer > 0:
            self.ant_lunge_timer = max(0.0, self.ant_lunge_timer-dt60); ls = self.max_speed*1.85; self.angle = self.ant_lunge_ang
            self.vel_x, self.vel_y = math.cos(self.angle)*ls, math.sin(self.angle)*ls; self.x, self.y = clamp_x(self.x+self.vel_x*dt60,30), clamp_y(self.y+self.vel_y*dt60,30)
            for a in ants_list:
                if a.is_visible() and circles_overlap(self.get_hit_circles(), a.get_hit_circles(), 10.0): self.ant_lunge_timer = 0.0; self.start_eating_ant(a); return
            for leg in self.legs: sx,sy,sa = self._seg_tf(leg.pseg); leg.update(sx,sy,sa,True,ls,self.vel_x,self.vel_y,self.active_tripod,1.0,dt60)
            return
        dp = math.hypot(px-self.x, py-self.y); tgt, is_tp, spd_mul = None, False, 0.72
        if dp < self.threat_radius and not player.is_burrowed and player.cocoon_timer <= 0:
            self.last_seen_pos = (px, py); self.player_unseen_time = self.scan_timer = 0.0; self.ai_mode = "chase"; tgt, is_tp, spd_mul = (px, py), True, 1.0
        else:
            self.player_unseen_time += dt
            if self.scan_timer > 0:
                self.scan_timer -= dt; self.speed = self.vel_x = self.vel_y = 0.0
                self.aero_flap_open = lerp(self.aero_flap_open, 0.92, damp(0.18, dt60)); self.head_turn = math.sin(self.anim_tick*2.1)*0.65
                if not self.scan_pulse_done and self.scan_timer < 1.1: self.scan_pulse_done = True; self._emit_scan_radar()
                for leg in self.legs: sx,sy,sa = self._seg_tf(leg.pseg); leg.update(sx,sy,sa,False,0,0,0,self.active_tripod,self.stance_blend,dt60)
                return
            av = [a for a in ants_list if a.is_visible()]
            if self.ant_eat_cd <= 0 and av:
                ca = min(av, key=lambda a: math.hypot(a.x-self.x, a.y-self.y)); da = math.hypot(self.x-ca.x, self.y-ca.y)
                if da < 68*self.scale: self.start_eating_ant(ca); return
                if da < 125*self.scale and self.ant_lunge_cd <= 0:
                    self.ant_lunge_timer, self.ant_lunge_cd, self.ant_lunge_ang = 13.0, 95.0, math.atan2(ca.y-self.y,ca.x-self.x); emit_particles(self.x,self.y,self.spec["c_spark"],6,0.9); return
                tgt, spd_mul = (ca.x, ca.y), 0.92
            elif self.player_unseen_time > 12.0 and self.siege_cd <= 0 and any(h.active for h in anthills):
                if self.siege_hill is None or not self.siege_hill.active: self.siege_hill = min([h for h in anthills if h.active], key=lambda h: math.hypot(h.x-self.x, h.y-self.y))
                tgt, spd_mul = (self.siege_hill.x, self.siege_hill.y), 0.80
                if math.hypot(self.siege_hill.x-self.x, self.siege_hill.y-self.y) < 75*self.scale:
                    self.siege_hill.take_damage(2); shockwaves.append([self.siege_hill.x, self.siege_hill.y, 6, 120, self.spec["c_main"]])
                    play_snd(snd_slam); add_shake(12); spawn_float_text(self.siege_hill.x, self.siege_hill.y-28, "SIEGE!", self.spec["c_main"], 0.96, 44)
                    if self.siege_hill.theme["species"] in ("red","orange"):
                        for b in ants_list:
                            if b.p["agresivan"] and b.is_visible() and math.hypot(b.x-self.siege_hill.x, b.y-self.siege_hill.y)<240: b.enrage_timer = 260.0
                    self.siege_hill = None; self.siege_cd = (9.0 if self.spec["id"]==1 else 15.0); self.scan_timer = 1.6; self.scan_pulse_done = False; return
            elif self.last_seen_pos is not None:
                tgt, spd_mul = self.last_seen_pos, 0.78
                if math.hypot(tgt[0]-self.x, tgt[1]-self.y) < 42: self.last_seen_pos = None; self.scan_timer = (2.5 if self.spec["id"]==2 else 1.8); self.scan_pulse_done = False; return
            else:
                self.scan_cd -= dt; self.patrol_timer -= dt
                if self.scan_cd <= 0:
                    self.scan_timer = 2.4 if self.spec["id"]==2 else (1.2 if self.spec["id"]==0 else 1.8); self.scan_pulse_done = False
                    self.scan_cd = random.uniform(4.5,7.2) if self.spec["id"]==2 else random.uniform(5.5,8.8); return
                if self.patrol_timer <= 0 or math.hypot(self.patrol_target[0]-self.x, self.patrol_target[1]-self.y) < 45:
                    self.patrol_target = self._pick_patrol_point(); self.patrol_timer = random.uniform(2.6,4.5) if self.spec["id"]==0 else random.uniform(4.0,6.8)
                tgt, spd_mul = self.patrol_target, (0.85 if self.spec["id"]==0 else 0.64)
        mv = False
        if tgt:
            dx, dy = tgt[0]-self.x, tgt[1]-self.y; d = math.hypot(dx, dy)
            if d > 18*self.scale:
                mv = True; self.turn_rate = max(-0.15,min(0.15,norm_angle(math.atan2(dy,dx)-self.angle)*0.30)); self.angle += self.turn_rate*dt60
                self.speed = min(self.max_speed*spd_mul, d*0.11); self.vel_x, self.vel_y = math.cos(self.angle)*self.speed, math.sin(self.angle)*self.speed
                self.x += self.vel_x*dt60; self.y += self.vel_y*dt60; tb = self.turn_rate*4.6
                self.body_bend += (tb-self.body_bend)*damp(0.19,dt60); self.rear_bend += (tb*1.9-self.rear_bend)*damp(0.15,dt60)
                self.head_turn += (self.turn_rate*3-self.head_turn)*damp(0.29,dt60); self.tail_inertia += (-self.turn_rate*4-self.tail_inertia)*damp(0.13,dt60)
                self.aero_flap_open += (min(1.0,(self.speed/self.max_speed)*0.9+abs(self.turn_rate)*4)-self.aero_flap_open)*damp(0.22,dt60)
                self.gait_timer += self.speed*(0.08/self.scale)*dt60
                if self.gait_timer >= 1: self.gait_timer, self.active_tripod = 0.0, 1-self.active_tripod
            else: self.speed = self.turn_rate = 0.0
        else: self.speed = self.turn_rate = 0.0
        self.stance_blend += ((1.0 if mv else 0.0)-self.stance_blend)*damp(0.07,dt60)
        self.hose_ix += (-self.vel_x*2.2-self.hose_ix)*damp(0.16,dt60); self.hose_iy += (-self.vel_y*2.2-self.hose_iy)*damp(0.16,dt60)
        if not mv: d85 = 0.85**dt60; self.body_bend *= d85; self.rear_bend *= d85; self.head_turn *= d85; self.tail_inertia *= 0.88**dt60; self.aero_flap_open *= d85
        if is_tp and self.contact_cooldown <= 0 and player.hits_circles(self.get_hit_circles()):
            player.take_damage(self.tier["contact"], True, self.spec["name"]); self.contact_cooldown = 46.0; add_shake(16); haptic(210)
        self.attack_timer += dt60
        if is_tp and self.attack_timer >= 115: self.attack_timer = 0.0; self._start_telegraph(px, py)
        for leg in self.legs: sx,sy,sa = self._seg_tf(leg.pseg); leg.update(sx,sy,sa,mv,self.speed,self.vel_x,self.vel_y,self.active_tripod,self.stance_blend,dt60)
        self.x, self.y = clamp_x(self.x,30), clamp_y(self.y,30)
    def _seg_tf(self, idx):
        S = self.scale
        if idx == 0: return self.x, self.y, self.angle
        a1 = self.angle-self.body_bend; p1x, p1y = self.x-math.cos(a1)*self.seg_dist*S, self.y-math.sin(a1)*self.seg_dist*S
        if idx == 1: return p1x, p1y, a1
        a2 = a1-self.rear_bend; return p1x-math.cos(a2)*self.seg_dist*S, p1y-math.sin(a2)*self.seg_dist*S, a2
    def take_stinger_hit(self, damage=4):
        if self.state == "captured": return
        self.hp = max(0.0, self.hp-damage); add_shake(14); haptic(150); spill_blood(self.x,self.y,self.spec["c_main"],10)
        spawn_float_text(self.x, self.y-92*self.scale, f"-{int(damage)}", (248,224,116), 0.9, 34)
        if self.hp <= 0: self.release_eaten_ant(); self.state = "captured"; scorpion.trigger_boss_feast(self)
    def take_slam_hit(self, is_magma=False, dmg_mult=1.0):
        if self.state == "captured": return
        dmg, inter = int(round((14 if is_magma else 10)*dmg_mult)), False
        if self.eat_timer > 0: dmg += 4; inter = True; self.release_eaten_ant(); emit_particles(self.x,self.y,(248,228,102),16,1.2)
        elif self.telegraph_timer > 0: dmg += 4; inter = True; self.telegraph_timer = 0.0; emit_particles(self.x,self.y,(248,228,102),16,1.2)
        self.hp = max(0.0, self.hp-dmg); self.stun_timer = max(self.stun_timer,68.0); add_shake(20); haptic(200); spill_blood(self.x,self.y,self.spec["c_main"],16)
        spawn_float_text(self.x, self.y-96*self.scale, f"INTERRUPT! -{dmg}" if inter else f"-{dmg} STUN!", UI_GOLD if inter else (244,186,92), 1.02, 50)
        if self.hp <= 0: self.release_eaten_ant(); self.state = "captured"; scorpion.trigger_boss_feast(self)
    def take_leap_hit(self, is_magma=False, dmg_mult=1.0):
        if self.state == "captured": return
        dmg = int(round((24 if is_magma else 18)*dmg_mult))
        if self.eat_timer > 0: self.release_eaten_ant(); dmg += 5
        if self.telegraph_timer > 0: self.telegraph_timer = 0.0; dmg += 5
        self.hp = max(0.0, self.hp-dmg); self.stun_timer = max(self.stun_timer, 84.0)
        spill_blood(self.x,self.y,self.spec["c_main"],20,6.2); spawn_float_text(self.x,self.y-102*self.scale,f"AMBUSH! -{dmg} STUN!",(248,86,98),1.12,56)
        if self.hp <= 0: self.release_eaten_ant(); self.state = "captured"; scorpion.trigger_boss_feast(self)
    def draw_low(self, surf):
        S = self.scale; cp_l = _pt(self.x, self.y)
        if self.telegraph_timer > 0:
            prog, bid, c = 1.0-max(0.0,self.telegraph_timer/self.TELEGRAPH_DURATION), self.spec["id"], self.spec["c_main"]
            bk = 255 if int(prog*14)%2==0 else 155; col = (min(255,c[0]*bk//255),min(255,c[1]*bk//255),min(255,c[2]*bk//255))
            if bid == 0: ex, ey = clamp_x(self.x+math.cos(self.telegraph_ang)*230*S,16), clamp_y(self.y+math.sin(self.telegraph_ang)*230*S,16); draw_dashed_line_low(surf,col,(self.x,self.y),(ex,ey),3,14,8); pygame.draw.circle(surf,col,_pt(ex,ey),_lr(max(6,14*(1.1-prog*0.4))),1)
            elif bid == 3:
                for off in (-0.22,0,0.22): a = self.telegraph_ang+off; draw_dashed_line_low(surf,col,(self.x,self.y),(clamp_x(self.x+math.cos(a)*210*S,14),clamp_y(self.y+math.sin(a)*210*S,14)),2,10,8)
            else: rad = (175 if bid==1 else (155 if bid==2 else 190))*S; pygame.draw.circle(surf,col,cp_l,_lr(rad),1); pygame.draw.circle(surf,self.spec["c_glow"],cp_l,_lr(max(6,rad*prog)),1)
        if get_border_rim_tint(self.x, self.y) > 0: pygame.draw.circle(surf, get_border_tuple(), cp_l, _lr(50*S), 1)
        if self.spec["id"]==2 and self.telegraph_timer>0 and int(self.telegraph_timer*0.7)%2==0: self._render_low(surf, True); pygame.draw.circle(surf,(86,214,238),cp_l,_lr(38*S),1)
        else: self._render_low(surf, True); self._render_low(surf, False)
        if self.state != "captured":
            bw = _lr(126*min(1.5, S)); bx, by = cp_l[0]-bw//2, cp_l[1]-_lr(88*S); pygame.draw.rect(surf,(30,24,34),(bx,by,bw,3))
            hr = max(0.0, self.hp/float(self.max_hp))
            if hr > 0: pygame.draw.rect(surf,self.spec["c_main"],(bx+1,by+1,max(1,int((bw-2)*hr)),1))
            pygame.draw.rect(surf,UI_BORDER,(bx,by,bw,3),1)
    def _render_low(self, surf, sh):
        S, sw = self.scale, self.spec["scale_w"]; ox, oy = (14*S, 16*S) if sh else (0, 0)
        s0x,s0y,s0a = self._seg_tf(0); s0x+=ox; s0y+=oy; s1x,s1y,s1a = self._seg_tf(1); s1x+=ox; s1y+=oy; s2x,s2y,s2a = self._seg_tf(2); s2x+=ox; s2y+=oy
        for leg in self.legs: sx,sy,sa = (s0x,s0y,s0a) if leg.pseg==0 else ((s1x,s1y,s1a) if leg.pseg==1 else (s2x,s2y,s2a)); leg.draw_low(surf,sx,sy,sa,self.hose_ix,self.hose_iy,sh)
        if not sh and self.eat_timer>0 and self.eat_ant_palette:
            prog = 1.0-max(0.0,self.eat_timer)/self.EAT_DURATION
            if prog<=0.82:
                p, sc = self.eat_ant_palette, self.eat_ant_scale*(1-max(0,(prog-0.58)/0.24)*0.72)
                ax, ay = to_world(lerp(108,62,min(1,prog/0.25)), math.sin(prog*55)*(5 if prog<0.65 else 2), s0x,s0y,s0a,sw,S); aa = s0a+math.pi+math.sin(prog*38)*0.28; ap = _pt(ax, ay)
                for side in (-1,1):
                    for idx in range(3): ka = aa+side*(0.65+idx*0.72+math.sin(prog*62+idx+side)*0.25); pygame.draw.line(surf,p["potkoljenica"],ap,_pt(ax+math.cos(ka)*18*sc,ay+math.sin(ka)*18*sc),1)
                pygame.draw.polygon(surf,p["zadak"],_pts(rot_oval_pts(ax-math.cos(aa)*15*sc,ay-math.sin(aa)*15*sc,15*sc,10*sc,aa,p["zadak_vrh"],8)))
                pygame.draw.polygon(surf,p["prsa"],_pts(rot_oval_pts(ax,ay,11*sc,6*sc,aa,n=6))); pygame.draw.polygon(surf,p["glava"],_pts(rot_oval_pts(ax+math.cos(aa)*14*sc,ay+math.sin(aa)*14*sc,8*sc,6.5*sc,aa,n=6)))
        sp = lerp(-0.34, lerp(0.06,0.52,self.stance_blend)+math.sin(self.anim_tick*1.5)*0.04, 1.0-self.eat_claw_clamp) if self.eat_timer>0 else lerp(0.06,0.52,self.stance_blend)+math.sin(self.anim_tick*1.5)*0.04
        cs = self.spec["claw"]
        for side in (-1,1):
            sh0,el,wr = _pt(*to_world(24,side*18,s0x,s0y,s0a,sw,S)),_pt(*to_world(52,side*(38+sp*26),s0x,s0y,s0a,sw,S)),_pt(*to_world(90,side*(26+sp*36),s0x,s0y,s0a,sw,S))
            if sh: pygame.draw.line(surf,C_GROUND_SHADOW,sh0,el,_lw(12*S)); pygame.draw.line(surf,C_GROUND_SHADOW,el,wr,_lw(9*S))
            else:
                pygame.draw.line(surf,self.spec["c_chassis"],sh0,el,_lw(13*S)); pygame.draw.line(surf,self.spec["c_dark"],sh0,el,_lw(8*S)); pygame.draw.line(surf,self.spec["c_main"],sh0,el,_lw(2.5*S))
                pygame.draw.line(surf,self.spec["c_chassis"],el,wr,_lw(10*S)); pygame.draw.circle(surf,self.spec["c_metal"],el,_lr(6*S))
            if cs=="mantis":
                t1,m1 = _pt(*to_world(140,side*(18+sp*22),s0x,s0y,s0a,sw,S)),_pt(*to_world(122,side*(42+sp*40),s0x,s0y,s0a,sw,S))
                if sh: pygame.draw.polygon(surf,C_GROUND_SHADOW,[wr,m1,t1])
                else: pygame.draw.polygon(surf,self.spec["c_chassis"],[wr,m1,t1]); pygame.draw.line(surf,self.spec["c_dark"],wr,m1,_lw(5*S)); pygame.draw.line(surf,self.spec["c_main"],m1,t1,_lw(3.5*S)); pygame.draw.line(surf,self.spec["c_core"],wr,t1,1)
            elif cs=="crusher":
                b1,b2 = _pt(*to_world(116,side*(40+sp*24),s0x,s0y,s0a,sw,S)),_pt(*to_world(134,side*(12+sp*14),s0x,s0y,s0a,sw,S))
                if sh: pygame.draw.polygon(surf,C_GROUND_SHADOW,[wr,b1,b2])
                else: pygame.draw.polygon(surf,self.spec["c_chassis"],[wr,b1,b2]); pygame.draw.polygon(surf,self.spec["c_main"],[wr,b1,b2],1)
            elif cs=="needle":
                t1 = _pt(*to_world(152,side*(12+sp*16),s0x,s0y,s0a,sw,S))
                if sh: pygame.draw.line(surf,C_GROUND_SHADOW,wr,t1,_lw(5*S))
                else: pygame.draw.line(surf,self.spec["c_main"],wr,t1,_lw(3*S)); pygame.draw.circle(surf,self.spec["c_core"],t1,max(1,_lr(2*S)))
            elif cs=="solar_glaive":
                t1,t2 = _pt(*to_world(154,side*(18+sp*20),s0x,s0y,s0a,sw,S)),_pt(*to_world(126,side*(40+sp*28),s0x,s0y,s0a,sw,S))
                if sh: pygame.draw.polygon(surf,C_GROUND_SHADOW,[wr,t2,t1])
                else: pygame.draw.polygon(surf,self.spec["c_dark"],[wr,t2,t1]); pygame.draw.line(surf,self.spec["c_main"],wr,t1,_lw(4.5*S)); pygame.draw.line(surf,self.spec["c_core"],wr,t1,1)
            else:
                t1 = _pt(*to_world(138,side*(24+sp*20),s0x,s0y,s0a,sw,S))
                if sh: pygame.draw.line(surf,C_GROUND_SHADOW,wr,t1,_lw(7*S))
                else: pygame.draw.line(surf,self.spec["c_dark"],wr,t1,_lw(7*S)); pygame.draw.line(surf,self.spec["c_main"],wr,t1,_lw(3*S))
        mp = _pts((to_world(14,-24,s2x,s2y,s2a,sw,S),to_world(14,24,s2x,s2y,s2a,sw,S),to_world(-22,16,s2x,s2y,s2a,sw,S),to_world(-22,-16,s2x,s2y,s2a,sw,S)))
        if sh: pygame.draw.polygon(surf,C_GROUND_SHADOW,mp)
        else: pygame.draw.polygon(surf,self.spec["c_chassis"],mp); pygame.draw.polygon(surf,self.spec["c_main"],mp,1)
        mep = _pts((to_world(16,-26,s1x,s1y,s1a,sw,S),to_world(16,26,s1x,s1y,s1a,sw,S),to_world(-16,28,s1x,s1y,s1a,sw,S),to_world(-16,-28,s1x,s1y,s1a,sw,S)))
        if sh: pygame.draw.polygon(surf,C_GROUND_SHADOW,mep)
        else:
            pygame.draw.polygon(surf,self.spec["c_chassis"],mep); pygame.draw.polygon(surf,self.spec["c_dark"],mep,1); bs = self.spec["body"]
            if bs=="aero_flaps":
                for side in (-1,1): f1,f2,f3 = _pt(*to_world(10,side*18,s1x,s1y,s1a,sw,S)),_pt(*to_world(-12,side*(26+self.aero_flap_open*10),s1x,s1y,s1a,sw,S)),_pt(*to_world(-16,side*16,s1x,s1y,s1a,sw,S)); pygame.draw.polygon(surf,self.spec["c_metal"],[f1,f2,f3]); pygame.draw.line(surf,self.spec["c_main"],f1,f2,1)
            elif bs=="exhaust_stacks":
                for side in (-1,1): p = _pt(*to_world(-8,side*22,s1x,s1y,s1a,sw,S)); pygame.draw.circle(surf,self.spec["c_metal"],p,_lr(5*S)); pygame.draw.circle(surf,self.spec["c_glow"],p,max(1,_lr(2.5*S)))
            elif bs=="stealth_fins":
                spn = 30+self.aero_flap_open*14
                for side in (-1,1): p = _pts((to_world(14,side*18,s1x,s1y,s1a,sw,S),to_world(-6,side*spn,s1x,s1y,s1a,sw,S),to_world(-24,side*(spn-8),s1x,s1y,s1a,sw,S),to_world(-14,side*14,s1x,s1y,s1a,sw,S))); pygame.draw.polygon(surf,self.spec["c_dark"],p); pygame.draw.lines(surf,self.spec["c_main"],True,p,1)
            elif bs=="acid_vials":
                for side in (-1,1): pygame.draw.line(surf,self.spec["c_glow"],_pt(*to_world(-6,side*16,s1x,s1y,s1a,sw,S)),_pt(*to_world(10,side*16,s1x,s1y,s1a,sw,S)),_lw(4*S))
            elif bs=="solar_wings":
                for side in (-1,1): w1,w2,w3 = _pt(*to_world(4,side*18,s1x,s1y,s1a,sw,S)),_pt(*to_world(-20,side*36,s1x,s1y,s1a,sw,S)),_pt(*to_world(-14,side*20,s1x,s1y,s1a,sw,S)); pygame.draw.polygon(surf,self.spec["c_dark"],[w1,w2,w3]); pygame.draw.line(surf,self.spec["c_main"],w1,w2,1)
            br = _lr((7+math.sin(self.anim_tick*(3 if self.eat_timer>0 else 1.5))*(2.8 if self.eat_timer>0 else 1.2))*S); p1 = _pt(s1x,s1y)
            pygame.draw.circle(surf,self.spec["c_dark"],p1,_lr(9*S)); pygame.draw.circle(surf,self.spec["c_main"],p1,br); pygame.draw.circle(surf,self.spec["c_core"],p1,max(1,int(br*0.4)))
        ha = s0a+self.head_turn*0.45
        pp = _pts((to_world(38,0,s0x,s0y,ha,sw,S),to_world(24,25,s0x,s0y,ha,sw,S),to_world(-10,28,s0x,s0y,ha,sw,S),to_world(-16,0,s0x,s0y,ha,sw,S),to_world(-10,-28,s0x,s0y,ha,sw,S),to_world(24,-25,s0x,s0y,ha,sw,S)))
        if sh: pygame.draw.polygon(surf,C_GROUND_SHADOW,pp)
        else:
            pygame.draw.polygon(surf,self.spec["c_chassis"],pp); pygame.draw.polygon(surf,self.spec["c_main"],pp,1); hs = self.spec["head"]
            if hs=="v_visor":
                for side in (-1,1): v1,v2 = _pt(*to_world(36,side*3,s0x,s0y,ha,sw,S)),_pt(*to_world(26,side*16,s0x,s0y,ha,sw,S)); pygame.draw.line(surf,self.spec["c_main"],v1,v2,_lw(4*S)); pygame.draw.line(surf,self.spec["c_core"],v1,v2,1)
            elif hs=="bunker": s1,s2 = _pt(*to_world(32,-14,s0x,s0y,ha,sw,S)),_pt(*to_world(32,14,s0x,s0y,ha,sw,S)); pygame.draw.line(surf,self.spec["c_main"],s1,s2,_lw(5*S)); pygame.draw.line(surf,self.spec["c_core"],s1,s2,_lw(2.5*S))
            elif hs=="tri_eye":
                for dy in (-10,0,10): ep = _pt(*to_world(30 if dy==0 else 24,dy,s0x,s0y,ha,sw,S)); pygame.draw.circle(surf,self.spec["c_main"],ep,_lr(3*S)); safe_set_at(surf,ep[0],ep[1],self.spec["c_core"])
            elif hs=="crest": tp = _pt(*to_world(44,0,s0x,s0y,ha,sw,S)); pygame.draw.line(surf,self.spec["c_main"],_pt(*to_world(22,0,s0x,s0y,ha,sw,S)),tp,_lw(4*S)); pygame.draw.circle(surf,self.spec["c_glow"],tp,_lr(3*S))
            elif hs=="halo_star":
                cp, hr = _pt(*to_world(16,0,s0x,s0y,ha,sw,S)), _lr(20*S); pygame.draw.circle(surf,self.spec["c_main"],cp,hr,1)
                for i in range(6): ra = self.anim_tick*1.1+i*1.0472; pygame.draw.line(surf,self.spec["c_core"],(int(cp[0]+math.cos(ra)*(hr-1)),int(cp[1]+math.sin(ra)*(hr-1))),(int(cp[0]+math.cos(ra)*(hr+_lr(7*S))),int(cp[1]+math.sin(ra)*(hr+_lr(7*S)))),1)
        cx, cy = to_world(-24,0,s2x,s2y,s2a,sw,S); ta = lerp(s2a+math.pi+math.sin(self.anim_tick*0.8)*0.12, s2a+math.pi+self.tail_inertia, self.stance_blend); vp = [(cx,cy)]
        for vi in range(7):
            vl, vw = (19-vi*1.4)*S, _lw(max(4,14-vi*1.5)*S); ta += self.tail_inertia*0.22+math.sin(self.anim_tick*1.2+vi)*0.04+lerp(0.03,0.09,self.stance_blend)
            nx, ny = cx+math.cos(ta)*vl, cy+math.sin(ta)*vl
            if sh: pygame.draw.line(surf,C_GROUND_SHADOW,_pt(cx,cy),_pt(nx,ny),vw+1)
            else:
                pygame.draw.line(surf,self.spec["c_chassis"],_pt(cx,cy),_pt(nx,ny),vw); pygame.draw.line(surf,self.spec["c_main"],_pt(cx,cy),_pt(nx,ny),max(1,vw//2))
                if self.eat_pulse>=0 and abs(vi/6.0-self.eat_pulse)<0.24: pygame.draw.circle(surf,self.spec["c_core"],_pt(nx,ny),max(1,vw//2))
            cx, cy = nx, ny; vp.append((cx,cy))
        sd, sl = ta+1.25, 22*S; tip = (cx+math.cos(sd)*sl, cy+math.sin(sd)*sl); pc, ptip = _pt(cx,cy), _pt(*tip)
        if sh: pygame.draw.line(surf,C_GROUND_SHADOW,pc,ptip,_lw(6*S)); return
        ts = self.spec["tail"]
        if ts=="whip_fork":
            h1, h2 = (tip[0]+math.cos(sd+0.6)*9*S, tip[1]+math.sin(sd+0.6)*9*S), (tip[0]+math.cos(sd-0.6)*9*S, tip[1]+math.sin(sd-0.6)*9*S)
            pygame.draw.line(surf,C_CHROME,pc,ptip,_lw(3*S)); pygame.draw.line(surf,self.spec["c_main"],ptip,_pt(*h1),1); pygame.draw.line(surf,self.spec["c_main"],ptip,_pt(*h2),1); draw_arc_low(surf,h1,h2,self.spec["c_main"],segs=2,jit=3,S=S)
        elif ts=="pile_driver": pygame.draw.line(surf,self.spec["c_metal"],pc,ptip,_lw(6*S)); pygame.draw.circle(surf,self.spec["c_main"],ptip,_lr(5*S))
        elif ts=="emp_orb":
            pygame.draw.circle(surf,self.spec["c_dark"],ptip,_lr(7*S)); pygame.draw.circle(surf,self.spec["c_core"],ptip,_lr(4*S))
            if random.random()<0.22 and len(vp)>=2: draw_arc_low(surf,vp[-2],tip,self.spec["c_main"],segs=3,jit=4,S=S)
        elif ts=="tri_syringe":
            for off in (-0.3,0,0.3): st = _pt(cx+math.cos(sd+off)*sl, cy+math.sin(sd+off)*sl); pygame.draw.line(surf,self.spec["c_main"],pc,st,1); pygame.draw.circle(surf,self.spec["c_glow"],st,max(1,_lr(2*S)))
        elif ts=="solar_lance":
            tf = _pt(cx+math.cos(sd)*(sl+8*S), cy+math.sin(sd)*(sl+8*S)); pygame.draw.line(surf,self.spec["c_main"],pc,tf,_lw(5*S)); pygame.draw.line(surf,self.spec["c_core"],pc,tf,1)
            for rs in (0.35,0.65,0.90): pygame.draw.circle(surf,self.spec["c_core"],(int(lerp(pc[0],tf[0],rs)),int(lerp(pc[1],tf[1],rs))),max(1,_lr((5-rs*2)*S)),1)
        if self.eat_pulse>=0: pygame.draw.circle(surf,self.spec["c_core"],_pt(lerp(s0x,s2x,self.eat_pulse),lerp(s0y,s2y,self.eat_pulse)),_lr(9*S*(1-self.eat_pulse*0.4)))

# ==================== SECRET BOSS: GOLDEN QUEEN ====================
class GoldenQueenBoss:
    TELEGRAPH_DURATION = 42.0
    is_golden_queen = True; is_taragoliath = is_mantis = is_vespa = False
    def __init__(self, x, y, phase=1, loop_tier=0):
        self.spec = {"id":99,"name":"GOLDEN QUEEN","c_main":(244,204,68),"c_dark":(132,92,22),"c_glow":(254,232,128),"c_core":(254,250,228),"c_chassis":(62,42,18),"c_metal":(212,168,56),"c_spring":(236,196,72),"c_spark":(252,226,102),"scale_w":1.15}
        self.x, self.y, self.angle = float(x), float(y), math.pi/2; self.scale, self.growth_factor, self.phase = 1.24, 1.0, int(phase)
        self.loop_tier = max(0, int(loop_tier)); self.hp_mult = 1.0+0.60*self.loop_tier; self.dmg_mult = 1.0+0.40*self.loop_tier
        self.state, self.target_y = "entering", MIN_Y+145; self.max_hp = self.hp = float(round((315.0 if self.phase>=2 else 263.0)*self.hp_mult))
        self.eat_timer = self.stun_timer = self.contact_cooldown = self.attack_timer = self.telegraph_timer = self.dash_timer = self.dash_ang = self.telegraph_ang = self.retreat_timer = 0.0
        self.attack_kind, self.anim_tick, self.march_phase = 0, 0.0, 0.0
        self.last_seen_pos = self.patrol_target = None; self.patrol_timer = self.search_rally_cd = 0.0; self.legs = []; self._init_legs()
    def get_hit_circles(self):
        S = self.scale; ck, sk = math.cos(self.angle), math.sin(self.angle)
        return ((self.x+ck*44*S,self.y+sk*44*S,26.0*S),(self.x,self.y,32.0*S),(self.x-ck*56*S,self.y-sk*56*S,42.0*S))
    def _init_legs(self):
        self.legs, S = [], self.scale
        for side,idx,koff,l1,l2,rasp,grp in ((-1,0,-0.62,48,58,82,0),(1,0,0.62,48,58,82,1),(-1,1,-1.52,46,60,86,1),(1,1,1.52,46,60,86,0),(-1,2,-2.42,54,68,96,0),(1,2,2.42,54,68,96,1)):
            hx, hy = self._get_hip(idx, side); ix, iy = hx+math.cos(self.angle+koff)*rasp*S, hy+math.sin(self.angle+koff)*rasp*S
            self.legs.append({"side":side,"idx":idx,"koff":koff,"l1":l1*S,"l2":l2*S,"rasp":rasp*S,"grp":grp,"fx":ix,"fy":iy,"sx":ix,"sy":iy,"tx":ix,"ty":iy,"air":False,"t":0.0,"lift":0.0})
    def _get_hip(self, idx, side):
        S = self.scale; of, ol = [22,2,-18][idx]*S, [14,18,14][idx]*side*S; ck, sk = math.cos(self.angle), math.sin(self.angle); return self.x+ck*of-sk*ol, self.y+sk*of+ck*ol
    def _update_legs(self, spd, dt60):
        dt = dt60/60.0; self.march_phase = (self.march_phase+(6.5 if spd>0.4 else 2.2)*dt)%2.0; grp = int(self.march_phase)%2
        for leg in self.legs:
            hx, hy = self._get_hip(leg["idx"], leg["side"]); ix, iy = hx+math.cos(self.angle+leg["koff"])*leg["rasp"]+math.cos(self.angle)*spd*4.5, hy+math.sin(self.angle+leg["koff"])*leg["rasp"]+math.sin(self.angle)*spd*4.5
            di, st = math.hypot(ix-leg["fx"],iy-leg["fy"]), math.hypot(leg["fx"]-hx,leg["fy"]-hy); mr = leg["l1"]+leg["l2"]-4
            if st > mr*1.45: leg["fx"], leg["fy"], leg["air"], leg["lift"] = ix, iy, False, 0.0; continue
            if not leg["air"] and ((leg["grp"]==grp and di>24) or st>mr): leg["air"], leg["t"], leg["sx"], leg["sy"], leg["tx"], leg["ty"] = True, 0.0, leg["fx"], leg["fy"], ix, iy
            if leg["air"]:
                leg["tx"], leg["ty"], leg["t"] = ix, iy, leg["t"]+7.5*dt
                if leg["t"]>=1: leg["t"], leg["fx"], leg["fy"], leg["air"], leg["lift"] = 1.0, ix, iy, False, 0.0; emit_particles(ix,iy,UI_GOLD,2,0.4)
                else: t = leg["t"]; ez = t*t*(3-2*t); leg["fx"], leg["fy"], leg["lift"] = lerp(leg["sx"],leg["tx"],ez), lerp(leg["sy"],leg["ty"],ez), math.sin(t*math.pi)*18
    def _start_attack(self, px, py):
        self.attack_kind = random.choice([0,1,2,3] if self.phase>=2 else [0,1,2])
        self.telegraph_timer = self.TELEGRAPH_DURATION*(0.84 if self.phase>=2 else 1.0); self.telegraph_ang = math.atan2(py-self.y, px-self.x)
        spawn_float_text(self.x, self.y-152, ("ROYAL LUNGE!","ROYAL RALLY!","VENOM BURST!","CROWN SLAM!")[self.attack_kind], UI_GOLD, 1.08, 42)
        play_snd(snd_queen if self.attack_kind==1 else snd_charge)
    def _exec_attack(self, px, py, ants_list, player):
        if self.attack_kind == 0: self.dash_timer, self.dash_ang, self.angle = 20.0, self.telegraph_ang, self.telegraph_ang; emit_particles(self.x,self.y,UI_GOLD,18,1.3); play_snd(snd_sting); add_shake(14)
        elif self.attack_kind == 1:
            shockwaves.append([self.x,self.y,10,260,UI_GOLD]); play_snd(snd_queen); add_shake(12)
            for a in ants_list:
                if a.in_tunnel_timer>0: a.in_tunnel_timer = 1.0
                a.enrage_timer = 380.0
        elif self.attack_kind == 2:
            pdmg = 26.2*self.dmg_mult
            for off in ((-0.34,-0.17,0,0.17,0.34) if self.phase>=2 else (-0.28,0,0.28)): a = self.telegraph_ang+off; boss_projectiles.append([self.x,self.y,math.cos(a)*6.8,math.sin(a)*6.8,135,"GOLDEN QUEEN",UI_GOLD,pdmg])
            play_snd(snd_sting)
        else:
            shockwaves.append([self.x,self.y,8,225,UI_GOLD]); emit_particles(self.x,self.y,UI_GOLD,24,1.4); add_shake(24); play_snd(snd_slam); haptic(240,255)
            if not player.is_burrowed and player.hits_circle(self.x, self.y, 225): player.take_damage(34.9*self.dmg_mult, True, "GOLDEN QUEEN")
    def update(self, px, py, ants_list, player, dt60=1.0):
        self.anim_tick += (0.18 if self.phase>=2 else 0.11)*dt60
        if self.contact_cooldown > 0: self.contact_cooldown = max(0.0, self.contact_cooldown-dt60)
        if self.search_rally_cd > 0: self.search_rally_cd = max(0.0, self.search_rally_cd-dt60)
        if self.state == "entering":
            self.y += 2.2*dt60; self._update_legs(2.2, dt60)
            if self.y >= self.target_y:
                self.state = "active"; add_shake(24); haptic(300,255); play_snd(snd_queen); play_snd(snd_slam); shockwaves.append([self.x,self.y,10,240,UI_GOLD])
                spawn_float_text(self.x,self.y-148,f"GOLDEN QUEEN (LOOP {self.loop_tier})!" if self.loop_tier>0 else "GOLDEN QUEEN!",UI_GOLD,1.25,80)
            return
        if self.state == "captured": return
        if mercy_timer > 0:
            ta = math.atan2(py-self.y, px-self.x); self.angle = norm_angle(self.angle+norm_angle(ta-self.angle)*damp(0.10,dt60)); dp, spd = math.hypot(px-self.x, py-self.y), 0.0
            if dp > 135: spd = 1.4; self.x, self.y = clamp_x(self.x+math.cos(ta)*spd*dt60,52), clamp_y(self.y+math.sin(ta)*spd*dt60,52)
            elif dp < 95: spd = 1.2; self.x, self.y = clamp_x(self.x-math.cos(ta)*spd*dt60,52), clamp_y(self.y-math.sin(ta)*spd*dt60,52)
            if random.random()<0.25*dt60: emit_particles(self.x+random.uniform(-24,24),self.y+random.uniform(-24,24),UI_GOLD,1,0.35)
            self._update_legs(spd, dt60); return
        if self.retreat_timer > 0:
            self.retreat_timer = max(0.0, self.retreat_timer-dt60); ra = math.atan2(self.y-py, self.x-px); spd = 4.2
            self.angle = norm_angle(self.angle+norm_angle(math.atan2(py-self.y,px-self.x)-self.angle)*damp(0.16,dt60)); self.x, self.y = clamp_x(self.x+math.cos(ra)*spd*dt60,58), clamp_y(self.y+math.sin(ra)*spd*dt60,58); self._update_legs(spd, dt60); return
        if self.stun_timer > 0: self.stun_timer = max(0.0, self.stun_timer-dt60); return
        if self.dash_timer > 0:
            self.dash_timer = max(0.0, self.dash_timer-dt60); ds = 15.6 if self.phase>=2 else 14.2
            self.x, self.y = clamp_x(self.x+math.cos(self.dash_ang)*ds*dt60,48), clamp_y(self.y+math.sin(self.dash_ang)*ds*dt60,48)
            if random.random()<0.7*dt60: emit_particles(self.x,self.y,UI_GOLD,2,0.8)
            if self.contact_cooldown<=0 and not player.is_burrowed and player.hits_circles(self.get_hit_circles(), 6.0): player.take_damage(32.0*self.dmg_mult, True, "GOLDEN QUEEN"); self.contact_cooldown = 46.0; add_shake(18); haptic(220)
            self._update_legs(ds, dt60); return
        if self.telegraph_timer > 0:
            self.telegraph_timer -= dt60
            if self.attack_kind in (0,2): self.telegraph_ang = math.atan2(py-self.y, px-self.x); self.angle = norm_angle(self.angle+norm_angle(self.telegraph_ang-self.angle)*damp(0.18,dt60))
            if self.telegraph_timer <= 0: self.telegraph_timer = 0.0; self._exec_attack(px, py, ants_list, player)
            return
        if self.phase == 1 and self.hp <= self.max_hp*0.50:
            self.phase = 2; bonus = float(round(52.0*self.hp_mult)); self.max_hp = float(round(315.0*self.hp_mult)); self.hp = min(self.max_hp, self.hp+bonus)
            shockwaves.append([self.x,self.y,12,280,UI_GOLD]); emit_particles(self.x,self.y,UI_GOLD,28,1.4); play_snd(snd_queen); play_snd(snd_charge); add_shake(22); haptic(280,255); spawn_float_text(self.x,self.y-156,"PHASE 2: ROYAL WRATH!",UI_GOLD,1.18,72)
        if player.is_burrowed:
            if self.last_seen_pos is not None:
                tgt = self.last_seen_pos
                if math.hypot(tgt[0]-self.x, tgt[1]-self.y) < 42: self.last_seen_pos = None; self.patrol_timer = 0.0; shockwaves.append([self.x,self.y,8,145,(232,192,78)])
            else:
                self.patrol_timer -= dt60
                if self.patrol_target is None or self.patrol_timer<=0 or math.hypot(self.patrol_target[0]-self.x, self.patrol_target[1]-self.y)<48:
                    ah = [h for h in anthills if h.active]
                    if ah and random.random()<0.72: hl = random.choice(ah); self.patrol_target = (clamp_x(hl.x+random.uniform(-65,65),60), clamp_y(hl.y+random.uniform(-55,55),60))
                    else: self.patrol_target = (random.uniform(MIN_X+90,MAX_X-90), random.uniform(MIN_Y+110,MAX_Y-90))
                    self.patrol_timer = random.uniform(130, 220)
                tgt = self.patrol_target
            dx, dy = tgt[0]-self.x, tgt[1]-self.y; dtgt = math.hypot(dx, dy); spd = 0.0
            if dtgt > 18: self.angle = norm_angle(self.angle+norm_angle(math.atan2(dy,dx)-self.angle)*damp(0.10,dt60)); spd = 2.4 if self.phase>=2 else 1.95; self.x, self.y = clamp_x(self.x+math.cos(self.angle)*spd*dt60,48), clamp_y(self.y+math.sin(self.angle)*spd*dt60,48)
            if self.search_rally_cd <= 0: self.search_rally_cd = 260.0; shockwaves.append([self.x,self.y,10,175,(238,202,88)])
            self._update_legs(spd, dt60); return
        self.last_seen_pos = (px, py); self.patrol_target = None; dx, dy = px-self.x, py-self.y; dp = math.hypot(dx, dy); spd = 0.0
        if dp > 62: self.angle = norm_angle(self.angle+norm_angle(math.atan2(dy,dx)-self.angle)*damp(0.14,dt60)); spd = 3.85 if self.phase>=2 else 2.85; self.x, self.y = clamp_x(self.x+math.cos(self.angle)*spd*dt60,48), clamp_y(self.y+math.sin(self.angle)*spd*dt60,48)
        if self.contact_cooldown <= 0 and player.hits_circles(self.get_hit_circles()): player.take_damage((29.2 if self.phase>=2 else 23.3)*self.dmg_mult, True, "GOLDEN QUEEN"); self.contact_cooldown = 48.0
        self.attack_timer += dt60
        if self.attack_timer >= (92 if self.phase>=2 else 118): self.attack_timer = 0.0; self._start_attack(px, py)
        self._update_legs(spd, dt60)
    def take_stinger_hit(self, damage=4):
        if self.state == "captured": return
        self.hp = max(0.0, self.hp-damage); add_shake(12); haptic(140); spill_blood(self.x,self.y,UI_GOLD,10); spawn_float_text(self.x, self.y-152, f"-{int(damage)}", (252,234,132), 0.92, 34)
        if self.hp <= 0: self.state = "captured"; scorpion.trigger_boss_feast(self)
    def take_slam_hit(self, is_magma=False, dmg_mult=1.0):
        if self.state == "captured": return
        dmg, inter = int(round((15 if is_magma else 11)*dmg_mult)), False
        if self.telegraph_timer > 0: dmg += 5; inter = True; self.telegraph_timer = 0.0; emit_particles(self.x,self.y,UI_GOLD,18,1.2)
        self.hp = max(0.0, self.hp-dmg); self.stun_timer = max(self.stun_timer,62.0); add_shake(20); haptic(210); spill_blood(self.x,self.y,UI_GOLD,16)
        spawn_float_text(self.x, self.y-156, f"INTERRUPT! -{dmg}" if inter else f"-{dmg} STUN!", UI_GOLD, 1.04, 52)
        if self.hp <= 0: self.state = "captured"; scorpion.trigger_boss_feast(self)
    def take_leap_hit(self, is_magma=False, dmg_mult=1.0):
        if self.state == "captured": return
        dmg = int(round((28 if is_magma else 20)*dmg_mult))
        if self.telegraph_timer > 0: self.telegraph_timer = 0.0; dmg += 6
        self.hp = max(0.0, self.hp-dmg); self.stun_timer = max(self.stun_timer, 78.0); spill_blood(self.x,self.y,UI_GOLD,22,6.2); spawn_float_text(self.x,self.y-162,f"AMBUSH! -{dmg} STUN!",(248,86,98),1.14,58)
        if self.hp <= 0: self.state = "captured"; scorpion.trigger_boss_feast(self)
    def draw_low(self, surf):
        S, a = self.scale, self.angle; ck, sk = math.cos(a), math.sin(a); cp_l = _pt(self.x, self.y)
        if self.telegraph_timer > 0:
            prog = 1.0-max(0.0, self.telegraph_timer/self.TELEGRAPH_DURATION); col = UI_GOLD if int(prog*14)%2==0 else (186,138,38)
            if self.attack_kind == 0: draw_dashed_line_low(surf,col,(self.x,self.y),(clamp_x(self.x+math.cos(self.telegraph_ang)*260,16),clamp_y(self.y+math.sin(self.telegraph_ang)*260,16)),4,14,8)
            elif self.attack_kind == 2:
                for off in (-0.28,0,0.28): aa = self.telegraph_ang+off; draw_dashed_line_low(surf,col,(self.x,self.y),(clamp_x(self.x+math.cos(aa)*230,14),clamp_y(self.y+math.sin(aa)*230,14)),3,10,8)
            else: rad = 225 if self.attack_kind==3 else 185; pygame.draw.circle(surf,col,cp_l,_lr(rad),1); pygame.draw.circle(surf,(254,240,162),cp_l,_lr(max(8,rad*prog)),1)
        for leg in self.legs:
            hx, hy = self._get_hip(leg["idx"], leg["side"]); vis = leg["lift"]
            fx, fy = clamp_reach(hx, hy, leg["fx"]-vis*0.4, leg["fy"]-vis*0.7, leg["l1"]+leg["l2"]-2); jx, jy = solve_ik(hx, hy, fx, fy, leg["l1"], leg["l2"], -leg["side"] if leg["idx"]==2 else leg["side"])
            pygame.draw.lines(surf,C_GROUND_SHADOW,False,[_pt(hx+8,hy+10),_pt(jx+8,jy+10),_pt(fx+8,fy+10)],_lw(8))
            ph, pj, pf = _pt(hx,hy), _pt(jx,jy), _pt(fx,fy)
            pygame.draw.line(surf,(86,56,16),ph,pj,_lw(10)); pygame.draw.line(surf,(196,148,36),ph,pj,_lw(6)); pygame.draw.line(surf,(86,56,16),pj,pf,_lw(7)); pygame.draw.line(surf,UI_GOLD,pj,pf,_lw(4)); pygame.draw.circle(surf,(254,242,168),pj,_lr(5))
        gx, gy = self.x+ck*44*S, self.y+sk*44*S; zx, zy = self.x-ck*56*S, self.y-sk*56*S
        for ox,oy,rx,ry,tp,n in ((zx,zy,46,32,0.30,10),(self.x,self.y,30,20,0,8),(gx,gy,24,20,0,8)): pygame.draw.polygon(surf,C_GROUND_SHADOW,_pts(rot_oval_pts(ox+10,oy+12,rx*S,ry*S,a,tp,n)))
        gp = _pts(rot_oval_pts(zx,zy,46*S,32*S,a,0.30,10)); pygame.draw.polygon(surf,(176,126,26),gp); pygame.draw.polygon(surf,(84,54,14),gp,1)
        for lx, hw in ((22*S,26*S),(2*S,30*S),(-18*S,24*S)): pygame.draw.lines(surf,(252,224,98),False,_pts(curved_stripe_pts(zx,zy,lx,hw,6*S,a)),_lw(5))
        pygame.draw.polygon(surf,(254,246,192),_pts(rot_oval_pts(zx-4,zy-6,20*S,10*S,a,0,8)))
        wa_b = (0.45 if self.phase>=2 else 0.30)+math.sin(self.anim_tick*(5.2 if self.phase>=2 else 2.8))*0.14
        for side in (-1,1):
            wa = a+math.pi+side*wa_b; wp = _pts(((self.x,self.y),(self.x+math.cos(wa+side*0.24)*56*S,self.y+math.sin(wa+side*0.24)*56*S),(self.x+math.cos(wa)*84*S,self.y+math.sin(wa)*84*S),(self.x+math.cos(wa-side*0.16)*52*S,self.y+math.sin(wa-side*0.16)*52*S)))
            pygame.draw.polygon(surf,(238,224,166),wp); pygame.draw.polygon(surf,(152,114,34),wp,1)
        tp = _pts(rot_oval_pts(self.x,self.y,30*S,20*S,a,0,8)); pygame.draw.polygon(surf,(216,166,36),tp); pygame.draw.polygon(surf,(88,56,14),tp,1); pygame.draw.polygon(surf,(254,244,184),_pts(rot_oval_pts(self.x-2,self.y-4,14*S,7*S,a,0,6)))
        oa = math.sin(self.anim_tick*2.2)*0.16
        for side in (-1,1):
            bx,by = gx+math.cos(a+side*0.42)*18*S, gy+math.sin(a+side*0.42)*18*S; mx,my = bx+math.cos(a+side*(0.45+oa))*22*S, by+math.sin(a+side*(0.45+oa))*22*S; tx,ty = bx+math.cos(a+side*(0.08+oa*0.7))*38*S, by+math.sin(a+side*(0.08+oa*0.7))*38*S
            pygame.draw.lines(surf,(78,48,12),False,[_pt(bx,by),_pt(mx,my),_pt(tx,ty)],_lw(8)); pygame.draw.lines(surf,(252,238,178),False,[_pt(bx,by),_pt(mx,my),_pt(tx,ty)],_lw(4))
            ak = a+side*0.58+math.sin(self.anim_tick+side)*0.15; ax1,ay1 = gx+math.cos(ak)*32*S, gy+math.sin(ak)*32*S
            pygame.draw.lines(surf,UI_GOLD,False,[_pt(gx,gy),_pt(ax1,ay1),_pt(ax1+math.cos(ak-side*0.45)*30*S,ay1+math.sin(ak-side*0.45)*30*S)],_lw(3))
        hp = _pts(rot_oval_pts(gx,gy,24*S,20*S,a,0,8)); pygame.draw.polygon(surf,(228,178,42),hp); pygame.draw.polygon(surf,(88,56,14),hp,1)
        for side in (-1,1): ex,ey = _pt(gx+math.cos(a+side*0.95)*14*S, gy+math.sin(a+side*0.95)*14*S); pygame.draw.rect(surf,(224,48,56) if (self.phase>=2 or self.loop_tier>0) else (42,20,12),(ex-2,ey-2,4,4)); safe_set_at(surf,ex-1,ey-1,(254,246,224))
        perp = a+1.5708
        for sc_p, fc_p in ((-14,-4),(0,6),(14,-4)): cxp,cyp = _pt(gx+math.cos(perp)*sc_p*S+ck*fc_p*S, gy+math.sin(perp)*sc_p*S+sk*fc_p*S); pygame.draw.rect(surf,(254,240,128),(cxp-2,cyp-2,4,4)); safe_set_at(surf,cxp,cyp,(218,54,62))
        if self.state != "captured":
            bw = _lr(166); bx, by = cp_l[0]-bw//2, cp_l[1]-_lr(132); pygame.draw.rect(surf,(34,24,16),(bx,by,bw,3))
            hr = max(0.0, self.hp/float(self.max_hp))
            if hr > 0: pygame.draw.rect(surf,UI_GOLD,(bx+1,by+1,max(1,int((bw-2)*hr)),1))
            pygame.draw.rect(surf,(254,244,186),(bx,by,bw,3),1)

# ==================== POST-QUEEN TEASER SPIDER & SILK TRAP ====================
SPIDER_CORNERS = [(MIN_X+4,MIN_Y+4,1,1),(MAX_X-4,MIN_Y+4,-1,1),(MIN_X+4,MAX_Y-4,1,-1),(MAX_X-4,MAX_Y-4,-1,-1)]
_MINI_SP_LEGS = [(-1,0,6.5,-5.5,-0.58,17,23,30,0),(1,0,6.5,5.5,0.58,17,23,30,1),(-1,1,2.5,-6.5,-1.18,16,22,29,1),(1,1,2.5,6.5,1.18,16,22,29,0),
                 (-1,2,-2.0,-6.5,-1.85,16,22,29,0),(1,2,-2.0,6.5,1.85,16,22,29,1),(-1,3,-6.0,-5.5,-2.48,19,26,34,1),(1,3,-6.0,5.5,2.48,19,26,34,0)]
G_OUT, G_VOID, G_SHD = (12,9,12),(22,15,12),(34,22,16)
G_DARK, G_MID, G_LIT, G_HI = (54,36,24),(88,60,40),(126,86,56),(162,118,76)
G_COPPER, G_RUST, G_PATCH, G_URT = (154,84,44),(112,68,40),(68,44,28),(108,62,36)
G_LEG_S, G_LEG_D, G_LEG_M, G_LEG_H = (24,16,12),(44,30,20),(78,54,36),(120,84,54)
G_RING, G_RING_S, G_SCOP = (192,158,112),(128,96,66),(18,12,14)
G_CHEL_D, G_CHEL_M, G_FANG, G_FANG_E = (32,22,16),(62,42,30),(14,10,14),(88,76,84)
G_EYE_D, G_EYE_W, G_EYE_R = (6,4,8),(250,244,236),(242,48,60)

class TeaserSpider:
    def __init__(self, corner_idx=None, instant_hidden=False):
        self.base_scale = 1.06; self.scale = self.base_scale if instant_hidden else 0.42
        self.corner_idx = random.randint(0, 3) if corner_idx is None else (corner_idx % 4)
        cx, cy, dx_c, dy_c = SPIDER_CORNERS[self.corner_idx]
        self.cx, self.cy, self.dir_x, self.dir_y = float(cx), float(cy), dx_c, dy_c; self.mid_ang = math.atan2(dy_c, dx_c)
        self.land_x = clamp_x(lerp(CAM_X, cx+dx_c*140, 0.38), 115); self.land_y = clamp_y(lerp(CAM_Y, cy+dy_c*140, 0.34), 125)
        rx_c, ry_c = self.land_x-CAM_X, self.land_y-CAM_Y; rd_c = max(1.0, math.hypot(rx_c, ry_c))
        self.ceil_x, self.ceil_y = clamp_x(self.land_x+(rx_c/rd_c)*86.0, 20), clamp_y(self.land_y+(ry_c/rd_c)*86.0-24.0, 20)
        self.descent_t, self.descent_dur, self.x, self.y = 0.0, 3.0, self.ceil_x, self.ceil_y
        self.angle, self.state, self.time_acc, self.state_timer = self.mid_ang+math.pi, "descending", 0.0, 0.0
        self.thread_alpha, self.hide_blend, self.eye_blink_timer, self.eye_glint = 1.0, 0.0, random.uniform(1.4,2.6), 0.0
        self.march_phase = self.bob_x = self.bob_y = self.sway_x = self.sway_y = 0.0; self.web_radius = 96.0
        self.spoke_angs = [self.mid_ang+(k/5.0-0.5)*(math.pi*0.5) for k in range(6)]
        self.spokes = [[(self.cx,self.cy),(clamp_x(self.cx+math.cos(a)*self.web_radius,3),clamp_y(self.cy+math.sin(a)*self.web_radius,3)),False] for a in self.spoke_angs]
        self.ring_fracs = (0.26,0.44,0.62,0.80,0.97); self.arc_strands, self.weave_steps = [], []
        for si, sp in enumerate(self.spokes):
            self.weave_steps.append((sp[1][0],sp[1][1],"spoke",si))
            if si < len(self.spokes)-1: ma = self.spoke_angs[si+1]; self.weave_steps.append((self.cx+math.cos(ma)*self.web_radius*0.36,self.cy+math.sin(ma)*self.web_radius*0.36,None,-1))
        sidx = 0
        for ri, rf in enumerate(self.ring_fracs):
            r = self.web_radius*rf; order = range(5) if (ri%2==0) else range(4,-1,-1)
            for k in order:
                a1, a2 = self.spoke_angs[k], self.spoke_angs[k+1]
                if ri%2==1: a1, a2 = a2, a1
                p1, p2 = (self.cx+math.cos(a1)*r, self.cy+math.sin(a1)*r), (self.cx+math.cos(a2)*r, self.cy+math.sin(a2)*r); am = (a1+a2)*0.5
                self.arc_strands.append([(p1,(self.cx+math.cos(am)*(r*0.90),self.cy+math.sin(am)*(r*0.90)),p2),False]); self.weave_steps.append((p2[0],p2[1],"arc",sidx)); sidx += 1
        self.weave_idx = 0; self.sh_rect, self.sh_tiers = self._bake_cropped_shadows(); self.legs = []; self._init_legs()
        if instant_hidden:
            for sp in self.spokes: sp[2] = True
            for ar in self.arc_strands: ar[1] = True
            self.x, self.y, self.angle = self.cx+math.cos(self.mid_ang)*20.0, self.cy+math.sin(self.mid_ang)*20.0, self.mid_ang
            self.thread_alpha, self.hide_blend, self.state, self.eye_glint = 0.0, 1.0, "hidden", 0.8
            for leg in self.legs: ix, iy = self._get_ideal_foot(leg,0.0,0.58); leg["fx"]=leg["sx"]=leg["tx"]=ix; leg["fy"]=leg["sy"]=leg["ty"]=iy
        else: play_snd(snd_sp_descend, 300)
    def _bake_cropped_shadows(self):
        rl = _lr(self.web_radius)+4; cxl, cyl = _pt(self.cx, self.cy); bx0, by0 = _pt(MIN_X+2,MIN_Y+2); bx1, by1 = _pt(MAX_X-2,MAX_Y-2)
        rect = pygame.Rect(max(bx0,cxl-rl), max(by0,cyl-rl), max(4,min(bx1,cxl+rl)-max(bx0,cxl-rl)), max(4,min(by1,cyl+rl)-max(by0,cyl-rl))); tiers = []
        for mult in (0.35, 0.68, 1.0):
            s = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
            for rf, al in ((1.02,26),(0.84,34),(0.66,46),(0.48,60),(0.32,86),(0.19,134)):
                r = self.web_radius*rf; pts = [(cxl-rect.x, cyl-rect.y)]
                for k in range(len(self.spoke_angs)):
                    a = self.spoke_angs[k]; px, py = _pt(self.cx+math.cos(a)*r, self.cy+math.sin(a)*r); pts.append((px-rect.x, py-rect.y))
                    if k < len(self.spoke_angs)-1: am = (a+self.spoke_angs[k+1])*0.5; pmx, pmy = _pt(self.cx+math.cos(am)*(r*0.91), self.cy+math.sin(am)*(r*0.91)); pts.append((pmx-rect.x, pmy-rect.y))
                pygame.draw.polygon(s, (10,8,16,int(al*mult)), pts)
            tiers.append(s)
        return rect, tiers
    def _get_hip(self, leg): s = self.scale; ck, sk = math.cos(self.angle), math.sin(self.angle); return self.x+ck*leg["hf"]*s-sk*leg["hl"]*s, self.y+sk*leg["hf"]*s+ck*leg["hl"]*s
    def _get_ideal_foot(self, leg, lead=0.0, tuck=1.0): hx, hy = self._get_hip(leg); a = self.angle+leg["ra"]; r = leg["reach"]*self.scale*tuck; return hx+math.cos(a)*r+math.cos(self.angle)*lead, hy+math.sin(a)*r+math.sin(self.angle)*lead
    def _init_legs(self):
        self.legs = []
        for side,idx,hf,hl,ra,l1,l2,reach,grp in _MINI_SP_LEGS:
            leg = {"side":side,"idx":idx,"hf":hf,"hl":hl,"ra":ra,"bl1":l1,"bl2":l2,"reach":reach,"grp":grp,"fx":0.,"fy":0.,"sx":0.,"sy":0.,"tx":0.,"ty":0.,"air":False,"t":0.,"lift":0.}
            ix, iy = self._get_ideal_foot(leg,0.0,0.72); leg["fx"]=leg["sx"]=leg["tx"]=ix; leg["fy"]=leg["sy"]=leg["ty"]=iy; self.legs.append(leg)
    def _update_legs(self, dt, spd, tuck=1.0):
        pspd = min(16.0,(spd/24.0)+3.0) if spd>8.0 else 3.2; lead = min(10.0*self.scale,(spd/pspd)*0.42) if spd>8.0 else 0.0
        self.march_phase = (self.march_phase+pspd*dt)%2.0; grp = int(self.march_phase)%2; sway = math.sin(self.march_phase*math.pi)*(1.2 if spd>12.0 else 0.0)
        self.bob_x, self.bob_y = -math.sin(self.angle)*sway, math.cos(self.angle)*sway
        for leg in self.legs:
            hx, hy = self._get_hip(leg); l1, l2 = leg["bl1"]*self.scale, leg["bl2"]*self.scale; ix, iy = self._get_ideal_foot(leg, lead, tuck)
            di, st, mr = math.hypot(ix-leg["fx"],iy-leg["fy"]), math.hypot(leg["fx"]-hx,leg["fy"]-hy), l1+l2-1.5
            if st > mr*1.45: leg["fx"], leg["fy"], leg["air"], leg["lift"] = ix, iy, False, 0.0; continue
            if not leg["air"] and ((leg["grp"]==grp and di>6.5*self.scale) or st>mr): leg["air"], leg["t"], leg["sx"], leg["sy"], leg["tx"], leg["ty"] = True, 0.0, leg["fx"], leg["fy"], ix, iy
            if leg["air"]:
                leg["tx"], leg["ty"], leg["t"] = ix, iy, leg["t"]+pspd*1.45*dt
                if leg["t"]>=1.0: leg["t"], leg["fx"], leg["fy"], leg["air"], leg["lift"] = 1.0, ix, iy, False, 0.0
                else: t = leg["t"]; ez = t*t*(3-2*t); leg["fx"], leg["fy"], leg["lift"] = lerp(leg["sx"],leg["tx"],ez), lerp(leg["sy"],leg["ty"],ez), math.sin(t*math.pi)*6.5*self.scale
    def _move_toward(self, tx, ty, spd_s, dt, dt60):
        dx, dy = tx-self.x, ty-self.y; d = math.hypot(dx, dy)
        if d < 1e-3: return 0.0
        self.angle = norm_angle(self.angle+norm_angle(math.atan2(dy,dx)-self.angle)*damp(0.24,dt60)); step = min(d, spd_s*dt); self.x += (dx/d)*step; self.y += (dy/d)*step; return step/max(dt,0.001)
    def update(self, dt):
        global autosave_needed
        dt60 = dt*60.0; self.time_acc += dt
        if self.state == "descending":
            self.descent_t = min(1.0, self.descent_t+dt/self.descent_dur); ez = self.descent_t*self.descent_t*(3.0-2.0*self.descent_t); alt = 1.0-ez
            self.scale = lerp(0.42, self.base_scale, ez); amp = math.sin(self.descent_t*math.pi)*0.65+alt*0.55
            self.sway_x, self.sway_y = math.sin(self.time_acc*3.1)*32.0*amp, math.cos(self.time_acc*2.2)*16.0*amp
            self.x, self.y = lerp(self.ceil_x,self.land_x,ez)+self.sway_x, lerp(self.ceil_y,self.land_y,ez)+self.sway_y
            self.angle = norm_angle(self.mid_ang+math.pi+math.sin(self.time_acc*2.5)*0.55*alt)
            for leg in self.legs: ix, iy = self._get_ideal_foot(leg,0.0,0.70+0.14*math.sin(self.time_acc*6.2+leg["idx"])); leg["fx"], leg["fy"], leg["lift"] = ix, iy, 3.0*alt
            if self.descent_t >= 1.0:
                self.scale, self.x, self.y, self.sway_x, self.sway_y, self.state, self.state_timer = self.base_scale, self.land_x, self.land_y, 0.0, 0.0, "landing", 0.95
                play_snd(snd_sp_step, 120); emit_particles(self.x, self.y+4, (148,128,102), 12, 1.0)
                for leg in self.legs: leg["lift"] = 0.0
        elif self.state == "landing":
            self.state_timer -= dt; self.thread_alpha = max(0.0, self.thread_alpha-dt*1.8)
            self.angle = norm_angle(self.angle+norm_angle(math.atan2(self.cy-self.y,self.cx-self.x)+(math.sin(self.time_acc*6.5)*0.25 if self.state_timer>0.40 else 0.0)-self.angle)*damp(0.14,dt60)); self._update_legs(dt,0.0,1.0)
            if self.state_timer <= 0: self.state, self.thread_alpha = "walking", 0.0
        elif self.state == "walking":
            wx, wy = self.cx+math.cos(self.mid_ang)*self.web_radius*0.72, self.cy+math.sin(self.mid_ang)*self.web_radius*0.72
            self._update_legs(dt, self._move_toward(wx,wy,128.0,dt,dt60), 1.0)
            if math.hypot(wx-self.x, wy-self.y) < 12.0: self.state, self.weave_idx = "weaving", 0
        elif self.state == "weaving":
            if self.weave_idx < len(self.weave_steps):
                tx, ty, act, idx = self.weave_steps[self.weave_idx]; self._update_legs(dt, self._move_toward(tx,ty,152.0,dt,dt60), 0.94)
                if math.hypot(tx-self.x, ty-self.y) < 9.0:
                    if act == "spoke": self.spokes[idx][2] = True; play_snd(snd_sp_web, 260)
                    elif act == "arc": self.arc_strands[idx][1] = True
                    self.weave_idx += 1
            else: self.state = "hiding"
        elif self.state == "hiding":
            hx_t, hy_t = self.cx+math.cos(self.mid_ang)*20.0, self.cy+math.sin(self.mid_ang)*20.0
            if math.hypot(hx_t-self.x, hy_t-self.y) > 5.0: self._update_legs(dt, self._move_toward(hx_t,hy_t,88.0,dt,dt60), 0.82)
            else:
                self.angle = norm_angle(self.angle+norm_angle(self.mid_ang-self.angle)*damp(0.18,dt60)); self.hide_blend = min(1.0, self.hide_blend+dt*1.4)
                self._update_legs(dt, 0.0, lerp(0.82, 0.58, self.hide_blend))
                if self.hide_blend >= 1.0 and abs(norm_angle(self.mid_ang-self.angle)) < 0.08: self.state, self.eye_glint, autosave_needed = "hidden", 1.0, True
        elif self.state == "hidden":
            self.eye_blink_timer -= dt
            if self.eye_blink_timer <= 0: self.eye_glint, self.eye_blink_timer = 1.0, random.uniform(1.8,3.6)
            if self.eye_glint > 0: self.eye_glint = max(0.0, self.eye_glint-dt*1.15)
            for leg in self.legs: ix, iy = self._get_ideal_foot(leg,0.0,0.58); leg["fx"]+=(ix-leg["fx"])*0.15; leg["fy"]+=(iy-leg["fy"])*0.15; leg["lift"]=0.0
    def draw_web_shadow_low(self, surf):
        bn = sum(1 for sp in self.spokes if sp[2]) + sum(1 for ar in self.arc_strands if ar[1])
        if bn <= 0: return
        prog = bn/float(max(1, len(self.spokes)+len(self.arc_strands))); surf.blit(self.sh_tiers[2 if prog>=0.72 else (1 if prog>=0.34 else 0)], self.sh_rect.topleft)
    def draw_web_low(self, surf, soil_tint=DAY_TINT):
        sm = tint_rgb((214,212,224),(lerp(1,soil_tint[0],0.4),lerp(1,soil_tint[1],0.4),lerp(1,soil_tint[2],0.4)))
        sd = tint_rgb((152,148,168),(lerp(1,soil_tint[0],0.5),lerp(1,soil_tint[1],0.5),lerp(1,soil_tint[2],0.5)))
        for p0, p1, built in self.spokes:
            if built: pygame.draw.line(surf, sm, _pt(*p0), _pt(*p1), 1)
        for pts, built in self.arc_strands:
            if built: pygame.draw.lines(surf, sd, False, _pts(pts), 1)
        if self.state == "weaving" and self.weave_idx < len(self.weave_steps):
            sp_x, sp_y = self.x-math.cos(self.angle)*(14*self.scale), self.y-math.sin(self.angle)*(14*self.scale)
            anchor = (self.cx,self.cy) if self.weave_idx<12 else self.weave_steps[max(0,self.weave_idx-1)][:2]
            pygame.draw.line(surf,(236,234,244),_pt(*anchor),_pt(sp_x,sp_y),1)
    def draw_overhead_thread_low(self, surf, soil_tint=DAY_TINT):
        if self.thread_alpha <= 0.02: return
        s = self.scale; ck, sk = math.cos(self.angle), math.sin(self.angle); sp_x, sp_y = self.x-ck*(12.0*s), self.y-sk*(12.0*s); tx, ty = self.ceil_x, self.ceil_y
        mx, my = (sp_x+tx)*0.5-self.sway_x*0.16, (sp_y+ty)*0.5-self.sway_y*0.16; bg = tint_rgb((66,54,46), soil_tint)
        for i in range(8):
            t0, t1 = i/8.0, (i+1)/8.0
            p0 = ((1-t0)**2*sp_x+2*(1-t0)*t0*mx+t0**2*tx,(1-t0)**2*sp_y+2*(1-t0)*t0*my+t0**2*ty)
            p1 = ((1-t1)**2*sp_x+2*(1-t1)*t1*mx+t1**2*tx,(1-t1)**2*sp_y+2*(1-t1)*t1*my+t1**2*ty); fd = (1.0-t0*0.78)*self.thread_alpha
            pygame.draw.line(surf,(int(lerp(bg[0],244,fd)),int(lerp(bg[1],242,fd)),int(lerp(bg[2],252,fd))),_pt(*p0),_pt(*p1),1)
    def draw_spider_low(self, surf):
        s, a = self.scale, self.angle; ck, sk = math.cos(a), math.sin(a); cx, cy = self.x+self.bob_x, self.y+self.bob_y
        if self.state == "descending":
            alt = 1.0-(self.descent_t*self.descent_t*(3.0-2.0*self.descent_t)); sh_r = _lr(lerp(5.5,14.5,self.descent_t)); sp_sh = _pt(self.land_x+self.sway_x*0.45, self.land_y+self.sway_y*0.45+6.0*alt)
            pygame.draw.ellipse(surf, C_GROUND_SHADOW, (sp_sh[0]-sh_r, sp_sh[1]-max(1,int(sh_r*0.65)), sh_r*2, max(2,int(sh_r*1.3))))
        dim = 1.0-0.56*self.hide_blend
        def D(c): return (max(8,int(c[0]*dim)), max(6,int(c[1]*dim)), max(5,int(c[2]*dim)))
        c_out, c_l1, c_l2, c_rg, c_cp, c_ab, c_urt, c_hi = G_OUT, D(G_LEG_M), D(G_LEG_D), D(G_RING), D(G_MID), D(G_DARK), D(G_COPPER), D(G_HI)
        if self.state != "descending" and self.hide_blend < 0.85:
            pygame.draw.polygon(surf,C_GROUND_SHADOW,_pts(rot_oval_pts(cx-ck*11*s+4,cy-sk*11*s+6,13*s,10*s,a,n=8))); pygame.draw.polygon(surf,C_GROUND_SHADOW,_pts(rot_oval_pts(cx+ck*5*s+4,cy+sk*5*s+6,8.5*s,7.5*s,a,n=8)))
        for leg in self.legs:
            hx, hy = self._get_hip(leg); hx+=self.bob_x; hy+=self.bob_y; vis = leg["lift"]; fx, fy = leg["fx"]-vis*0.35, leg["fy"]-vis*0.75
            jx, jy = solve_ik(hx,hy,fx,fy,leg["bl1"]*s,leg["bl2"]*s,-leg["side"] if leg["idx"]>=2 else leg["side"]); ph, pj, pf = _pt(hx,hy), _pt(jx,jy), _pt(fx,fy)
            pygame.draw.line(surf,c_out,ph,pj,_lw(4.4*s)); pygame.draw.line(surf,c_l1,ph,pj,_lw(2.5*s)); pygame.draw.line(surf,c_out,pj,pf,_lw(3.4*s)); pygame.draw.line(surf,c_l2,pj,pf,1)
            if s > 0.55: safe_set_at(surf, pj[0], pj[1], c_rg)
        ax, ay = cx-ck*12.5*s, cy-sk*12.5*s; ab = _pts(rot_oval_pts(ax,ay,13.0*s,10.5*s,a,n=10)); pygame.draw.polygon(surf,c_ab,ab); pygame.draw.polygon(surf,c_out,ab,1)
        pygame.draw.polygon(surf,c_urt,_pts(rot_oval_pts(ax-ck*3.2*s,ay-sk*3.2*s,6.2*s,5.2*s,a,n=8))); safe_set_at(surf,(ax-2.0*s)*_SI,(ay-3.0*s)*_SI,c_hi)
        hx_c, hy_c = cx+ck*5.5*s, cy+sk*5.5*s; ch = _pts(rot_oval_pts(hx_c,hy_c,8.8*s,7.6*s,a,n=8)); pygame.draw.polygon(surf,c_cp,ch); pygame.draw.polygon(surf,c_out,ch,1)
        tw = math.sin(self.time_acc*11.0)*0.14
        for side in (-1, 1): pa = a+side*(0.42+tw); pygame.draw.line(surf,c_l1,_pt(hx_c+ck*5*s-sk*side*3.5*s,hy_c+sk*5*s+ck*side*3.5*s),_pt(hx_c+math.cos(pa)*14*s,hy_c+math.sin(pa)*14*s),_lw(2.6*s))
        if self.hide_blend < 0.5:
            for side in (-1, 1): e1 = _pt(hx_c+ck*6.8*s-sk*side*2.4*s, hy_c+sk*6.8*s+ck*side*2.4*s); safe_set_at(surf,e1[0],e1[1],(255,42,54))
    def draw_hidden_eyes_low(self, surf):
        if self.hide_blend < 0.5: return
        s, a = self.scale, self.angle; ck, sk = math.cos(a), math.sin(a); hx_c, hy_c = self.x+ck*5.5*s, self.y+sk*5.5*s; fl = max(0.32, self.eye_glint)
        if self.eye_glint > 0.20: em = _pt(hx_c+ck*6.2*s, hy_c+sk*6.2*s); surf.blit(_eye_glow_surf, (em[0]-9,em[1]-9), special_flags=pygame.BLEND_RGB_ADD)
        cb = (255,int(24+44*fl),int(34+42*fl)) if fl>0.55 else (int(255*fl),int(22*fl),int(32*fl)); co = (int(235*fl),int(18*fl),int(30*fl))
        for side in (-1, 1):
            e1 = _pt(hx_c+ck*6.8*s-sk*side*2.6*s, hy_c+sk*6.8*s+ck*side*2.6*s); e2 = _pt(hx_c+ck*5.0*s-sk*side*5.2*s, hy_c+sk*5.0*s+ck*side*5.2*s)
            if fl > 0.65: pygame.draw.rect(surf,cb,(max(0,min(PW-2,e1[0])),max(0,min(PH-2,e1[1])),2,2)); safe_set_at(surf,e1[0],e1[1],(255,210,210))
            else: safe_set_at(surf,e1[0],e1[1],cb)
            safe_set_at(surf,e2[0],e2[1],co)

class SilkTrap:
    def __init__(self, x, y, rad=44.0):
        self.x, self.y, self.rad, self.life, self.max_life, self.ang0 = clamp_x(x,28), clamp_y(y,28), float(rad), 14.0, 14.0, random.uniform(0,6.28)
    def update(self, dt_sec): self.life -= dt_sec; return self.life > 0
    def draw_low(self, surf):
        f = max(0.0, min(1.0, self.life/2.5)); cx, cy = _pt(self.x, self.y); r = _lr(self.rad)
        c1 = (int(lerp(92,228,f)),int(lerp(88,228,f)),int(lerp(104,242,f))); c2 = (int(lerp(72,172,f)),int(lerp(68,170,f)),int(lerp(86,192,f)))
        for k in range(6): a = self.ang0+k*1.0472; pygame.draw.line(surf,c1,(cx,cy),(int(cx+math.cos(a)*r),int(cy+math.sin(a)*r)),1)
        pygame.draw.lines(surf,c2,True,[(int(cx+math.cos(self.ang0+k*1.0472)*r*0.72),int(cy+math.sin(self.ang0+k*1.0472)*r*0.72)) for k in range(6)],1)
        pygame.draw.lines(surf,c1,True,[(int(cx+math.cos(self.ang0+k*1.0472)*r*0.38),int(cy+math.sin(self.ang0+k*1.0472)*r*0.38)) for k in range(6)],1)

# ==================== GOLIATH SPRITES, BROODLINGS & DYNAMICALLY SCALED TARAGOLIATH ====================
def _g_rot_ell(surf, cx, cy, rx, ry, ang, col, n=14):
    ca, sa = math.cos(ang), math.sin(ang)
    pygame.draw.polygon(surf, col, [(int(round(cx+ux*rx*ca-uy*ry*sa)),int(round(cy+ux*rx*sa+uy*ry*ca))) for ux, uy in _get_unit_oval(n)])
def _g_sh_seg(surf, p1, p2, w1, w2, col):
    dx, dy = p2[0]-p1[0], p2[1]-p1[1]; ln = math.hypot(dx, dy)
    if ln < 0.4: return
    nx, ny = -dy/ln, dx/ln; h1, h2 = max(1.0,w1*0.5), max(1.0,w2*0.5)
    pygame.draw.polygon(surf, col, ((int(p1[0]+nx*h1),int(p1[1]+ny*h1)),(int(p2[0]+nx*h2),int(p2[1]+ny*h2)),(int(p2[0]-nx*h2),int(p2[1]-ny*h2)),(int(p1[0]-nx*h1),int(p1[1]-ny*h1))))
def _g_tap_seg(surf, p1, p2, w1, w2, bc, rc=None, sc=None):
    x1, y1 = p1; x2, y2 = p2; dx, dy = x2-x1, y2-y1; ln = math.hypot(dx, dy)
    if ln < 0.8: return
    ux, uy = dx/ln, dy/ln; nx, ny = -uy, ux; ls = 1.0 if ny < 0.0 else -1.0
    def poly(pad=0.0):
        h1, h2 = (w1+pad)*0.5, (w2+pad)*0.5
        return [(int(x1+nx*h1),int(y1+ny*h1)),(int(x2+nx*h2),int(y2+ny*h2)),(int(x2-nx*h2),int(y2-ny*h2)),(int(x1-nx*h1),int(y1-ny*h1))]
    pygame.draw.polygon(surf, G_OUT, poly(2.2)); pygame.draw.polygon(surf, bc, poly(0.0))
    if sc: os_ = -ls*max(1.0,min(w1,w2)*0.26); pygame.draw.line(surf,sc,(int(x1+nx*os_),int(y1+ny*os_)),(int(x2+nx*os_),int(y2+ny*os_)),max(1,int(min(w1,w2)*0.36)))
    if rc: oh = ls*max(0.8,min(w1,w2)*0.24); pygame.draw.line(surf,rc,(int(x1+nx*oh),int(y1+ny*oh)),(int(x2+nx*oh),int(y2+ny*oh)),max(1,int(min(w1,w2)*0.28)))

def _build_goliath_sprites(sc=0.85):
    def _car(rx, ry):
        pad = 6; w, h = int(math.ceil((rx+pad)*2)), int(math.ceil((ry+pad)*2)); cx, cy = w*0.5, h*0.5; s = pygame.Surface((w,h),pygame.SRCALPHA); rng = random.Random(101); irx, iry = 1.0/rx, 1.0/ry
        for py in range(h):
            dy, by = py-cy, py&3
            for px in range(w):
                nu, nv = (px-cx)*irx, dy*iry; ang = math.atan2(nv, nu); sm = 1.0+0.06*math.cos(ang*4.0)-(0.05 if nu>0.35 else 0.0); r2 = (nu*nu+nv*nv)/(sm*sm)
                if r2 > 1.18: continue
                if r2 > 1.0: s.set_at((px,py), G_OUT); continue
                val = clamp(math.sqrt(max(0.0,1.0-r2))*0.78+(nu*-0.45+nv*-0.82)*0.36+0.14,0.0,1.0)+(BAYER_4X4[by][px&3]/16.0-0.5)*0.18
                if 0.07<r2<0.88 and abs(math.sin((ang+0.12)*3.0))<0.085 and nu<0.55: val -= 0.28
                if r2>0.82 and rng.random()<0.45: s.set_at((px,py), G_COPPER if val>0.38 else G_RUST); continue
                s.set_at((px,py), G_VOID if val<0.18 else (G_SHD if val<0.34 else (G_DARK if val<0.50 else (G_MID if val<0.68 else (G_LIT if val<0.84 else G_HI)))))
        for ao in (-1.28,-0.68,0.68,1.28,-2.12,2.12,-2.65,2.65):
            p0, p1 = (cx+math.cos(ao)*2.6,cy+math.sin(ao)*2.2), (cx+math.cos(ao)*rx*0.74,cy+math.sin(ao)*ry*0.74)
            pygame.draw.line(s,G_OUT,(int(p0[0]),int(p0[1])),(int(p1[0]),int(p1[1])),2); pygame.draw.line(s,G_HI,(int(p0[0]),int(p0[1]-1)),(int(p1[0]*0.72+p0[0]*0.28),int(p1[1]*0.72+p0[1]*0.28-1)),1)
        pygame.draw.ellipse(s,G_OUT,(int(cx-3),int(cy-3),3,6)); return s
    def _abd(rx, ry):
        pad = 6; w, h = int(math.ceil((rx+pad)*2)), int(math.ceil((ry+pad)*2)); cx, cy = w*0.5, h*0.5; s = pygame.Surface((w,h),pygame.SRCALPHA); rng = random.Random(202); irx, iry = 1.0/rx, 1.0/ry
        for py in range(h):
            dy, by = py-cy, py&3
            for px in range(w):
                nu, nv = (px-cx)*irx, dy*iry; r2 = nu*nu+nv*nv
                if r2 > 1.18: continue
                if r2 > 1.0: s.set_at((px,py), G_OUT); continue
                d = (BAYER_4X4[by][px&3]/16.0-0.5)*0.20; val = clamp(math.sqrt(max(0.0,1.0-r2))*0.80+(nu*-0.45+nv*-0.82)*0.38+0.14,0.0,1.0)+d
                if nu<-0.14 and abs(nv)<0.72 and ((nu+0.38)/0.44)**2+(nv/0.48)**2<1.0+d*0.7: s.set_at((px,py), G_URT if val>0.48 else G_PATCH); continue
                if rng.random()<0.12: val -= 0.10
                s.set_at((px,py), G_VOID if val<0.19 else (G_SHD if val<0.36 else (G_DARK if val<0.52 else (G_MID if val<0.70 else (G_LIT if val<0.85 else G_HI)))))
        return s
    return _car(20.0*sc, 17.2*sc), _abd(24.0*sc, 19.2*sc)

TG_CARAPACE, TG_ABDOMEN = _build_goliath_sprites(0.85)

class GoliathBroodling:
    def __init__(self, side_idx):
        self.side = -1 if side_idx==0 else 1; self.state = "ride"; self.wx = self.wy = self.angle = 0.0
        self.phase = random.uniform(0,6.28); self.target = self.target_kind = self.carrying = None; self.flee_ang = 0.0
    def _pick_prey(self, avoid_obj=None):
        cands = [("cat",c) for c in caterpillars if not c.eaten and c is not avoid_obj] + [("fly",fl) for fl in fireflies if not fl.caught and fl is not avoid_obj]
        return (None, None) if not cands else min(cands, key=lambda it: math.hypot(it[1].x-self.wx, it[1].y-self.wy))
    def deploy(self, boss, avoid_obj=None):
        self.wx, self.wy = boss.get_abdomen_world_pos(self.side); self.angle = norm_angle(boss.abdomen_angle+self.side*1.1); self.carrying = None
        tk, to = self._pick_prey(avoid_obj)
        if to is not None: self.target_kind, self.target, self.state = tk, to, "forage"; return to
        return None
    def update(self, dt, boss, loop_elapsed, other_target=None):
        self.phase += dt*(18.0 if self.state!="ride" else 4.0)
        if boss.state == "captured":
            if self.state != "flee": self.state, self.carrying, self.target = "flee", None, None; self.flee_ang = math.atan2(self.wy-boss.y, self.wx-boss.x)+self.side*0.45
            self.angle = self.flee_ang; self.wx += math.cos(self.angle)*210.0*dt; self.wy += math.sin(self.angle)*210.0*dt; return
        abx, aby = boss.get_abdomen_world_pos(self.side)
        if self.state == "ride": self.wx, self.wy, self.angle = abx, aby, norm_angle(boss.abdomen_angle+self.side*0.35+math.sin(self.phase*0.6)*0.12); return
        if boss.state == "fall" or weather.mode == "SAND": self.target, self.state = None, "return"
        if self.state == "forage":
            if loop_elapsed >= 15.5: self.target, self.state = None, "return"
            else:
                alive_t = (self.target is not None and ((self.target_kind=="fly" and not self.target.caught and self.target in fireflies) or (self.target_kind=="cat" and not self.target.eaten and self.target in caterpillars)))
                if not alive_t:
                    self.target_kind, self.target = self._pick_prey(other_target)
                    if self.target is None: self.state = "return"; return
                dx, dy = self.target.x-self.wx, self.target.y-self.wy
                if math.hypot(dx, dy) < 22.0:
                    if self.target_kind == "fly": self.target.caught = True; col = self.target.color; play_snd(snd_fly, 180)
                    else: self.target.eaten = True; col = self.target.c_body; play_snd(snd_chew, 180)
                    emit_particles(self.target.x,self.target.y,col,6,0.7); self.carrying, self.target, self.state = (self.target_kind,col), None, "return"
                else:
                    self.angle = norm_angle(self.angle+norm_angle(math.atan2(dy,dx)-self.angle)*min(1.0,dt*14.0))
                    self.wx, self.wy = clamp_x(self.wx+math.cos(self.angle)*235.0*dt,18), clamp_y(self.wy+math.sin(self.angle)*235.0*dt,18)
        elif self.state == "return":
            dx, dy = abx-self.wx, aby-self.wy
            if math.hypot(dx, dy) < 28.0:
                if self.carrying is not None and boss.hp > 0: boss.hp = min(boss.max_hp, boss.hp+15.0); emit_particles(abx,aby,(132,236,146),8,0.85); spawn_float_text(boss.x+self.side*26,boss.y-68,"+15 BROOD",(146,242,158),0.84,36)
                self.carrying = self.target = None; self.state, self.wx, self.wy = "ride", abx, aby
            else:
                self.angle = norm_angle(self.angle+norm_angle(math.atan2(dy,dx)-self.angle)*min(1.0,dt*14.0))
                self.wx, self.wy = clamp_x(self.wx+math.cos(self.angle)*295.0*dt,14), clamp_y(self.wy+math.sin(self.angle)*295.0*dt,14)
    def draw_at_low(self, surf, lx, ly, ang, riding=False):
        ck, sk = math.cos(ang), math.sin(ang); nx, ny = -sk, ck
        if not riding: pygame.draw.circle(surf, C_GROUND_SHADOW, (int(lx+1), int(ly+2)), 4)
        for side in (-1, 1):
            for idx, (fo, lo) in enumerate(((2.0,4.8),(0.6,5.8),(-0.8,5.8),(-2.2,4.8))):
                wob = math.sin(self.phase+idx*1.6+side*1.5)*(1.8 if not riding else 0.4)
                p0, p1 = (int(lx+ck*fo+nx*side*1.5),int(ly+sk*fo+ny*side*1.5)), (int(lx+ck*(fo+wob)+nx*side*lo),int(ly+sk*(fo+wob)+ny*side*lo))
                pygame.draw.line(surf,G_OUT,p0,p1,2); pygame.draw.line(surf,G_LEG_H if riding else G_COPPER,p0,p1,1)
        ax, ay = int(lx-ck*2.6), int(ly-sk*2.6); pygame.draw.circle(surf,G_OUT,(ax,ay),3); pygame.draw.circle(surf,G_MID,(ax,ay),2); safe_set_at(surf,ax,ay-1,G_COPPER)
        hx, hy = int(lx+ck*2.0), int(ly+sk*2.0); pygame.draw.circle(surf,G_OUT,(hx,hy),2); pygame.draw.circle(surf,G_LIT,(hx,hy),1); safe_set_at(surf,hx+ck*1.2,hy+sk*1.2,(255,62,74))
        if self.carrying is not None and not riding:
            ckind, ccol = self.carrying; px, py = int(lx+ck*5.0), int(ly+sk*5.0); pygame.draw.circle(surf,G_OUT,(px,py),2 if ckind=="cat" else 1); pygame.draw.rect(surf,ccol,(px-1,py-1,2,2))

class GoliathLeg:
    def __init__(self, index, pair, side, local_root, rest_local, group, max_sector=0.30, sc=0.85):
        self.index, self.pair, self.side, self.group, self.max_sector, self.sc = index, pair, side, group, max_sector, sc
        self.local_root, self.rest_local = (local_root[0]*sc, local_root[1]*sc), (rest_local[0]*sc, rest_local[1]*sc)
        dx, dy = self.rest_local[0]-self.local_root[0], self.rest_local[1]-self.local_root[1]
        self.rest_angle, self.rest_dist = math.atan2(dy, dx), math.hypot(dx, dy); tl = self.rest_dist*1.28; self.l1, self.l2, self.l3 = tl*0.38, tl*0.34, tl*0.28
        self.foot_x = self.foot_y = self.foot_z = self.start_x = self.start_y = self.target_x = self.target_y = 0.0
        self.stepping, self.pending_delay, self.step_progress, self.lift_height = False, -1.0, 0.0, 0.0
    def l2w(self, sp, lx, ly): c, s = math.cos(sp.angle), math.sin(sp.angle); return sp._lx+lx*c-ly*s, sp._ly+lx*s+ly*c
    def w2l(self, sp, wx, wy): dx, dy = wx-sp._lx, wy-sp._ly; c, s = math.cos(-sp.angle), math.sin(-sp.angle); return dx*c-dy*s, dx*s+dy*c
    def reset(self, sp):
        wx, wy = self.l2w(sp, *self.rest_local); self.foot_x=self.target_x=self.start_x=wx; self.foot_y=self.target_y=self.start_y=wy
        self.foot_z=self.lift_height=self.step_progress=0.0; self.stepping, self.pending_delay = False, -1.0
    def clamp_s(self, sp, wx, wy):
        lx, ly = self.w2l(sp, wx, wy); dx, dy = lx-self.local_root[0], ly-self.local_root[1]
        ca = self.rest_angle+clamp(angle_diff(self.rest_angle,math.atan2(dy,dx)),-self.max_sector,self.max_sector); cd = clamp(math.hypot(dx,dy),self.rest_dist*0.66,self.rest_dist*1.15)
        return self.l2w(sp, self.local_root[0]+math.cos(ca)*cd, self.local_root[1]+math.sin(ca)*cd)
    def desired(self, sp, lead=0.14):
        rl = sp.angular_vel*(lead*1.15); cr, sr = math.cos(rl), math.sin(rl); lx, ly = self.rest_local
        wx, wy = self.clamp_s(sp, *self.l2w(sp, lx*cr-ly*sr, lx*sr+ly*cr)); wx, wy = self.clamp_s(sp, wx+sp.vx*lead, wy+sp.vy*lead)
        for o in sp.legs:
            if o is self or o.side!=self.side or abs(o.pair-self.pair)!=1: continue
            dx, dy = wx-o.foot_x, wy-o.foot_y; d = math.hypot(dx, dy)
            if 0.001 < d < 20.0: wx += (dx/d)*(20.0-d)*0.6; wy += (dy/d)*(20.0-d)*0.6
        return self.clamp_s(sp, wx, wy)
    def update(self, dt, sp, step_speed=7.8):
        if (sp.state=='eat' or sp.state=='threat_pose') and self.pair==1: self.stepping, self.pending_delay, self.lift_height = False, -1.0, 0.0; return
        if self.pending_delay >= 0.0 and not self.stepping:
            self.pending_delay -= dt
            if self.pending_delay <= 0.0:
                if sp.can_leg_lift(self): self.start_x, self.start_y, self.stepping, self.pending_delay, self.step_progress = self.foot_x, self.foot_y, True, -1.0, 0.0
                else: self.pending_delay = 0.015
        if self.stepping:
            self.step_progress += dt*step_speed
            if self.step_progress >= 1.0:
                self.step_progress, self.stepping, self.foot_x, self.foot_y, self.foot_z, self.lift_height = 1.0, False, self.target_x, self.target_y, 0.0, 0.0
                if self.pair==1: play_snd(snd_sp_step, 140)
            else: st = ease_in_out_quint(self.step_progress); self.foot_x, self.foot_y = lerp(self.start_x,self.target_x,st), lerp(self.start_y,self.target_y,st); self.lift_height = (math.sin(self.step_progress*math.pi)**0.85)*(16.0*self.sc); self.foot_z = self.lift_height
        else:
            cx, cy = self.clamp_s(sp, self.foot_x, self.foot_y)
            if math.hypot(cx-self.foot_x, cy-self.foot_y) > 1.4: self.foot_x, self.foot_y = lerp(self.foot_x,cx,min(1.0,dt*8.0)), lerp(self.foot_y,cy,min(1.0,dt*8.0))
            self.foot_z = self.lift_height = 0.0
    def pose_3d(self, sp, body_z, pitch, roll):
        c, s = math.cos(sp.angle), math.sin(sp.angle); lx, ly = self.local_root; sc = self.sc
        root3d = (sp._lx+(lx*c-ly*s)*sp.leg_spread_scale, sp._ly+(lx*s+ly*c)*sp.leg_spread_scale, max(4.0, body_z+lx*0.14*pitch+ly*0.18*roll)); fx, fy, fz = self.foot_x, self.foot_y, self.foot_z
        if sp.state == 'jump':
            lrx, lry = self.rest_local; fz = max(0, body_z-((22 if self.pair>=3 else 8) if sp.vz>90 else ((28 if self.pair<=2 else 10) if sp.vz<-50 else 14)))
            fx, fy = self.l2w(sp, lrx*sp.air_leg_pose, lry*sp.air_leg_pose)
        elif sp.state == 'fall':
            br = clamp((sp.fall_u-0.65)/0.35,0,1); be = br*br*(3-2*br); fl = math.sin(sp.fall_t*26+self.index*1.35)*(1-be)*9.5; fs = lerp(0.76,1.09,be)
            fx, fy = self.l2w(sp, self.rest_local[0]*fs+fl*0.4, self.rest_local[1]*fs+self.side*fl); fz = lerp(14,0,be)
        fb = sp.breath_phase*0.035+(0.36 if sp.state=='crouch' else (0.52 if sp.state=='rear_up' and self.pair==1 else (0.28 if sp.state=='land' else (-0.14 if sp.state=='jump' else (0.25*(self.lift_height/14.0) if self.stepping else 0.0)))))
        foot3d = (fx, fy, fz); j1, j2 = solve_3seg_ik_25d(root3d, foot3d, self.l1, self.l2, self.l3, fb)
        if sp.state=='rear_up' and self.pair==1: j1=(j1[0],j1[1],j1[2]+18*sc); j2=(j2[0],j2[1],j2[2]+28*sc); foot3d=(foot3d[0],foot3d[1],foot3d[2]+34*sc)
        elif sp.state=='threat_pose' and self.pair==1:
            tp = sp.threat_pose_val; trm = math.sin(sp.time_acc*18.0+self.side*1.4)*2.2*tp
            def lw(a,b,d,tl): sx,sy,sz = scale_vec_to_len(a,b,d,tl); return sx*c-sy*s, sx*s+sy*c, sz
            d1 = lw(20.0,self.side*(24.0+trm*0.4),26.0,self.l1); tj1=(root3d[0]+d1[0],root3d[1]+d1[1],root3d[2]+d1[2])
            d2 = lw(26.0,self.side*(14.0+trm),22.0,self.l2); tj2=(tj1[0]+d2[0],tj1[1]+d2[1],tj1[2]+d2[2])
            d3 = lw(18.0,self.side*(6.0-trm*0.8),16.0,self.l3); tf=(tj2[0]+d3[0],tj2[1]+d3[1],tj2[2]+d3[2])
            j1, j2, foot3d = lerp_3d(j1,tj1,tp), lerp_3d(j2,tj2,tp), lerp_3d(foot3d,tf,tp)
        elif sp.state=='cocoon_climb':
            wv = math.sin(sp.time_acc*14.0+self.side*1.5)*6.0
            if self.pair in (3,4): foot3d=(sp.cocoon_wx*_SI+wv,sp.cocoon_wy*_SI-28.0,26.0); j1=(root3d[0],root3d[1],root3d[2]+18.0); j2=((root3d[0]+foot3d[0])*0.5,(root3d[1]+foot3d[1])*0.5,28.0)
        elif sp.state=='eat' and self.pair==1:
            ph = sp.eat_phase*1.45+(0 if self.side<0 else math.pi); gr, lf = math.sin(ph), max(0,math.cos(ph))
            def lw(a,b,d,tl): sx,sy,sz = scale_vec_to_len(a,b,d,tl); return sx*c-sy*s, sx*s+sy*c, sz
            d1 = lw(23+gr*3.5,self.side*(26+gr*2),6+lf*2,self.l1); ej1=(root3d[0]+d1[0],root3d[1]+d1[1],max(5,root3d[2]+d1[2]))
            d2 = lw(26+gr*3,self.side*(-10+gr*3),-11+lf*1.5,self.l2); ej2=(ej1[0]+d2[0],ej1[1]+d2[1],max(4,ej1[2]+d2[2]))
            d3 = lw(-19-gr*2.5,self.side*(-10-gr*3.5),-6.5-lf,self.l3); ef=(ej2[0]+d3[0],ej2[1]+d3[1],max(2,ej2[2]+d3[2]))
            b = ease_in_out_quint(sp.eat_blend); j1, j2, foot3d = lerp_3d(j1,ej1,b), lerp_3d(j2,ej2,b), lerp_3d(foot3d,ef,b)
        return root3d, j1, j2, foot3d

class TaraGoliathBoss:
    is_golden_queen = is_mantis = is_vespa = False; is_taragoliath = True
    def __init__(self, wx, wy):
        hp_m, dmg_m = get_taragoliath_mults(scorpion)
        self.spec = {"id":100,"name":"TARAGOLIATH","c_main":(214,108,58),"c_dark":(104,52,32),"c_glow":(248,176,92),"c_core":(254,238,196),"c_chassis":(36,24,18),"c_metal":(168,128,88),"c_spring":(192,158,112),"c_spark":(242,168,92),"scale_w":1.0}
        self.sc = self.scale = 0.85; self.growth_factor = 1.0; self.dmg_m = dmg_m
        self._lx, self._ly, self.z, self.base_z = float(wx)*_SI, float(wy)*_SI, 0.0, 14.0*self.sc
        self.vx = self.vy = self.vz = 0.0; self.angle = self.abdomen_angle = math.pi*0.5; self.angular_vel = 0.0
        self.abdomen_pulse = self.breath_t = self.breath_phase = self.body_pitch = self.body_roll = self.body_sway_z = self.time_acc = self.death_t = 0.0
        self.max_hp = self.hp = float(round(768.0 * hp_m)); self.phase = 1; self.phase2_drop_done = False; self.state = 'fall'; self.state_timer = 0.0
        self.land_from_fall = False; self.land_duration = 0.36; self.leg_spread_scale = self.air_leg_pose = 1.0; self.eat_blend = self.telegraph_timer = 0.0
        self.fall_t = self.fall_u = 0.0; self.fall_lead_duration, self.fall_air_duration = 0.24, 0.58
        self.jump_cd, self.web_shot_cd, self.bite_cd, self.ant_eat_cd, self.rear_cd, self.silk_drop_cd = 3.8, 4.6, 0.0, random.uniform(22.0,30.0), 9.0, 2.6
        self.stun_timer = self.eat_timer = self.eat_phase = self.p3_burrow_timer = 0.0; self.eat_ant = None; self.sniff_warned = False
        self.threat_cd, self.threat_t, self.threat_dur, self.threat_pose_val, self.threat_base_ang = random.uniform(5.0,9.0), 0.0, 1.85, 0.0, self.angle
        self.stalk_pause_timer, self.stalk_pause_cd = 0.0, random.uniform(4.5,8.5); self.cocoon_wx, self.cocoon_wy, self.cocoon_feed_burst = wx, wy, 0
        self.jump_target = (self._lx, self._ly); self.target_x, self.target_y = self._lx, self._ly; self.last_seen_pos = None; self.flank_dir = random.choice((-1,1)); self.flank_flip_cd = 3.5
        self.shockwave_t, self.shockwave_dur, self.shockwave_x, self.shockwave_y = -1.0, 0.44, self._lx, self._ly
        self.carapace_base, self.abdomen_base = TG_CARAPACE, TG_ABDOMEN; self.broodlings = [GoliathBroodling(0), GoliathBroodling(1)]; self.brood_loop_timer = 17.5
        specs = ((1,10.,-9.,80.,-29.,0,.26),(1,10.,9.,80.,29.,1,.26),(2,4.4,-11.,50.,-64.,1,.34),(2,4.4,11.,50.,64.,0,.34),(3,-2.,-11.,-8.,-70.,0,.34),(3,-2.,11.,-8.,70.,1,.34),(4,-8.,-9.5,-54.,-56.,1,.30),(4,-8.,9.5,-54.,56.,0,.30))
        self.legs = [GoliathLeg(i,p,1 if ry>0 else -1,(rx,ry),(tx,ty),g,ma,self.sc) for i,(p,rx,ry,tx,ty,g,ma) in enumerate(specs)]
        for lg in self.legs: lg.reset(self)
        self.active_group = 0; self.fall_buf_size = 210; self.fall_buffer = pygame.Surface((210,210),pygame.SRCALPHA)
        self.ring_surf = pygame.Surface((200,180),pygame.SRCALPHA); self.wind_surf = pygame.Surface((240,240),pygame.SRCALPHA)
        self.shadow_hi_size, self.shadow_lo_size, self.shadow_ck = 216, 108, (1,0,1)
        self.shadow_lo = pygame.Surface((108,108)).convert(); self.shadow_hi = pygame.Surface((216,216)).convert(); self.shadow_hi.set_colorkey(self.shadow_ck)
        rng_w = random.Random(77); self.wind_streaks = [(rng_w.uniform(0,math.tau), rng_w.uniform(18,48), rng_w.uniform(14,34)) for _ in range(12)]
        play_snd(snd_sp_descend); play_snd(snd_sp_hiss)
    @property
    def x(self): return self._lx * PX
    @property
    def y(self): return self._ly * PX
    def get_abdomen_world_pos(self, side=0):
        ac, as_ = math.cos(self.abdomen_angle), math.sin(self.abdomen_angle)
        return (self._lx-ac*28.0*self.sc-as_*(side*7.5*self.sc))*PX, (self._ly-as_*28.0*self.sc+ac*(side*7.5*self.sc))*PX
    def get_hit_circles(self): abx, aby = self.get_abdomen_world_pos(0); return ((self.x,self.y,48.0),(abx,aby,52.0))
    def can_leg_lift(self, leg):
        if sum(1 for l in self.legs if not l.stepping) <= 4: return False
        for o in self.legs:
            if o is leg or not o.stepping: continue
            if o.pair==leg.pair or (o.side==leg.side and abs(o.pair-leg.pair)==1): return False
        return True
    def _fall_pose_at_u(self, u): u = clamp(u,0.0,1.0); z = 250.0*(1.0-(0.25*u+0.75*u*u)); return z, 400.0/max(1.0,400.0-z), -20.0*(z/250.0), -148.0*(z/250.0)
    def _release_ant(self):
        if self.eat_ant is not None: self.eat_ant.captured_by_boss = False; self.eat_ant.respawn(); self.eat_ant = None
        self.eat_blend = self.eat_timer = 0.0
    def take_stinger_hit(self, damage=4):
        if self.state in ('fall','captured','cocoon_climb'): return
        if self.state=='threat_pose': self.state, self.threat_pose_val = 'idle', 0.0
        self.hp = max(0.0, self.hp-damage); add_shake(10); haptic(120); spill_blood(self.x,self.y,self.spec["c_main"],8); spawn_float_text(self.x,self.y-78,f"-{int(damage)}",(248,224,128),0.9,34)
        if self.hp <= 0: self._release_ant(); self.state, self.death_t = "captured", 0.0; scorpion.trigger_boss_feast(self)
    def take_slam_hit(self, is_magma=False, dmg_mult=1.0):
        if self.state in ('fall','captured','cocoon_climb'): return
        dmg, inter = int(round((16 if is_magma else 12)*dmg_mult)), (self.state in ('crouch','eat','rear_up','unearth','threat_pose'))
        if inter: dmg += 6; self._release_ant(); self.state, self.threat_pose_val, self.telegraph_timer = 'idle', 0.0, 0.0; emit_particles(self.x,self.y,UI_GOLD,16,1.2)
        self.hp = max(0.0, self.hp-dmg); self.stun_timer = max(self.stun_timer,1.15); add_shake(20); haptic(210); spill_blood(self.x,self.y,self.spec["c_main"],16)
        spawn_float_text(self.x,self.y-84,f"INTERRUPT! -{dmg}" if inter else f"-{dmg} STUN!",UI_GOLD if inter else (244,186,92),1.02,50)
        if self.hp <= 0: self._release_ant(); self.state, self.death_t = "captured", 0.0; scorpion.trigger_boss_feast(self)
    def take_leap_hit(self, is_magma=False, dmg_mult=1.0):
        if self.state in ('fall','captured','cocoon_climb'): return
        dmg = int(round((30 if is_magma else 22)*dmg_mult))
        if self.state in ('crouch','eat','rear_up','unearth','threat_pose'): dmg += 8; self._release_ant(); self.state, self.threat_pose_val, self.telegraph_timer = 'idle', 0.0, 0.0
        self.hp = max(0.0, self.hp-dmg); self.stun_timer = max(self.stun_timer,1.45); spill_blood(self.x,self.y,self.spec["c_main"],22,6.2); spawn_float_text(self.x,self.y-90,f"AMBUSH! -{dmg} STUN!",(248,86,98),1.14,58)
        if self.hp <= 0: self._release_ant(); self.state, self.death_t = "captured", 0.0; scorpion.trigger_boss_feast(self)
    def _fire_web_shot(self, px, py):
        ang = math.atan2(py-self.y, px-self.x)
        for off in ((-0.24,0.0,0.24) if self.phase>=2 else (0.0,)): a = ang+off; spider_projectiles.append([self.x,self.y,math.cos(a)*7.6,math.sin(a)*7.6,110.0])
        play_snd(snd_sp_web)
    def _check_phases(self):
        if self.phase==1 and self.hp<=self.max_hp*0.65:
            self.phase, self.brood_loop_timer, self.threat_pose_val = 2, 17.5, 0.0; play_snd(snd_sp_hiss); add_shake(20); haptic(250,240)
            shockwaves.append([self.x,self.y,10,260,(242,138,64)]); spawn_float_text(self.x,self.y-92,"PHASE 2: BROOD WRATH!",(248,168,82),1.16,72); self.state, self.state_timer = 'rear_up', 1.15
        elif self.phase==2 and self.hp<=self.max_hp*0.30:
            self.phase, self.threat_pose_val = 3, 0.0; play_snd(snd_sp_hiss); play_snd(snd_charge); add_shake(26); haptic(320,255)
            shockwaves.append([self.x,self.y,12,310,(238,56,72)]); spawn_float_text(self.x,self.y-96,"PHASE 3: NIGHTMARE!",(248,72,82),1.22,78); self.state, self.state_timer = 'rear_up', 1.25
    def _update_broodlings(self, dt):
        if self.phase>=2 and self.state!="captured":
            self.brood_loop_timer += dt
            if self.brood_loop_timer >= 20.0:
                if weather.mode!="SAND" and self.state not in ('fall','jump','cocoon_climb') and (any(not f.caught for f in fireflies) or any(not c.eaten for c in caterpillars)):
                    self.brood_loop_timer = 0.0; taken = None
                    for br in self.broodlings:
                        if br.state=="ride":
                            res = br.deploy(self, avoid_obj=taken)
                            if res is not None: taken = res
                    play_snd(snd_sp_step, 160)
                else: self.brood_loop_timer = 18.8
        t0, t1 = (self.broodlings[0].target if len(self.broodlings)>0 else None), (self.broodlings[1].target if len(self.broodlings)>1 else None)
        for idx, br in enumerate(self.broodlings): br.update(dt, self, self.brood_loop_timer, t1 if idx==0 else t0)
    def update(self, px, py, ants_list, player, dt60=1.0):
        dt = max(0.001, min(0.05, dt60/60.0))
        if self.state=="captured" or self.hp<=0: self.death_t += dt; self._update_broodlings(dt); return
        prev_a = self.angle; self.time_acc += dt; self.eat_phase += dt*9.5; self.breath_t += dt*2.4; self.breath_phase = math.sin(self.breath_t); self._update_broodlings(dt)
        for attr in ("bite_cd","jump_cd","web_shot_cd","ant_eat_cd","rear_cd","silk_drop_cd","flank_flip_cd","threat_cd","stalk_pause_cd"):
            v = getattr(self, attr)
            if v > 0: setattr(self, attr, max(0.0, v-dt))
        if self.telegraph_timer > 0: self.telegraph_timer = max(0.0, self.telegraph_timer-dt60)
        if self.shockwave_t >= 0.0:
            self.shockwave_t += dt
            if self.shockwave_t >= self.shockwave_dur: self.shockwave_t = -1.0
        min_lx, max_lx, min_ly, max_ly, px_l, py_l = (MIN_X+68)*_SI, (MAX_X-68)*_SI, (MIN_Y+68)*_SI, (MAX_Y-68)*_SI, px*_SI, py*_SI
        if self.phase>=3 and player.is_burrowed and player.cocoon_timer<=0:
            self.p3_burrow_timer += dt
            if self.p3_burrow_timer>=12.0 and not self.sniff_warned: self.sniff_warned = True; play_snd(snd_sp_hiss,200); spawn_float_text(self.x,self.y-84,"SNIFFING...",(248,162,86),0.92,40)
        else:
            self.p3_burrow_timer = 0.0; self.sniff_warned = False
            if self.state=='unearth': self.state = 'idle'
        if self.state=='fall':
            self.fall_t += dt; self.fall_u = 0.0 if self.fall_t<self.fall_lead_duration else clamp((self.fall_t-self.fall_lead_duration)/self.fall_air_duration,0,1)
            if self.fall_u >= 1.0:
                self.state, self.land_from_fall, self.land_duration, self.state_timer = 'land', True, 0.36, 0.36
                self.leg_spread_scale, self.body_sway_z, self.abdomen_angle = 0.80, -10.0, self.angle; self.shockwave_t, self.shockwave_x, self.shockwave_y = 0.0, self._lx, self._ly
                add_shake(28); haptic(340,255); play_snd(snd_sp_drop); emit_particles(self.x,self.y,(164,138,104),28,1.55); spawn_float_text(self.x,self.y-88,"TARAGOLIATH!",(242,138,68),1.26,84)
                for lg in self.legs: lg.reset(self)
                if not player.is_burrowed and player.leap_state!="leaping" and player.cocoon_timer<=0 and player.hits_circle(self.x,self.y,130): player.take_damage(46.8*self.dmg_m,True,"TARAGOLIATH")
            elif self.fall_u > 0.0: self.angle += math.sin(self.fall_u*5.0)*dt*0.55; self.abdomen_angle = self.angle+math.sin(self.fall_u*9.0)*0.14*(1.0-self.fall_u)
            return
        if self.stun_timer > 0: self.stun_timer = max(0.0, self.stun_timer-dt); self.vx *= 0.80; self.vy *= 0.80; return
        self._check_phases()
        if self.state=='threat_pose':
            if not player.is_burrowed: self.threat_pose_val = 0.0; self.state, self.state_timer, self.land_from_fall = 'land', 0.16, False; return
            self.vx *= 0.72; self.vy *= 0.72; self.threat_t += dt; u = clamp(self.threat_t/self.threat_dur,0.0,1.0)
            pose = ease_in_out_quint(u/0.24) if u<0.24 else (1.0 if u<0.78 else 1.0-ease_in_out_quint((u-0.78)/0.22))
            if 0.24<=u<0.78: self.angle = norm_angle(self.threat_base_ang+math.sin(((u-0.24)/0.54)*math.tau)*0.34)
            self.threat_pose_val, self.body_pitch, self.body_sway_z, self.leg_spread_scale = pose, -2.2*pose, 9.5*pose, lerp(1.0,0.88,pose)
            self.abdomen_angle += angle_diff(self.abdomen_angle,self.angle)*min(1.0,dt*4.5)
            for lg in self.legs: lg.update(dt, self, 5.0)
            if u >= 1.0: self.threat_pose_val = self.body_pitch = self.body_sway_z = 0.0; self.leg_spread_scale = 1.0; play_snd(snd_sp_step,100); add_shake(5); emit_particles(self.x+math.cos(self.angle)*34,self.y+math.sin(self.angle)*34,(132,112,86),8,0.75); self.state = 'idle'
            return
        if self.state=='rear_up':
            self.state_timer -= dt; self.vx *= 0.78; self.vy *= 0.78; self.telegraph_timer = 15.0; self.angle = norm_angle(self.angle+norm_angle(math.atan2(py_l-self._ly,px_l-self._lx)-self.angle)*min(1.0,dt*8.0))
            if self.state_timer <= 0:
                play_snd(snd_slam); add_shake(20); haptic(220,240); shockwaves.append([self.x,self.y,10,195,(238,118,62)])
                if not player.is_burrowed and player.hits_circle(self.x,self.y,180): player.take_damage(28.6*self.dmg_m,True,"TARAGOLIATH")
                self.rear_cd, self.telegraph_timer = 9.0, 0.0
                if self.phase==2 and not self.phase2_drop_done: self.phase2_drop_done, self.state, self.fall_t, self.fall_u = True, 'fall', 0.0, 0.0; self._lx, self._ly = clamp(px_l,min_lx,max_lx), clamp(py_l,min_ly,max_ly); play_snd(snd_sp_descend)
                else: self.state = 'idle'
            return
        if self.state=='cocoon_climb':
            self.state_timer -= dt; emit_particles(self.cocoon_wx+random.uniform(-22,22),self.cocoon_wy+random.uniform(-22,22),(242,240,252),2,0.7)
            if self.state_timer <= 0:
                self.state, self.cocoon_feed_burst, self.ant_eat_cd = 'idle', 2, 0.0; play_snd(snd_sp_drop); add_shake(14)
                for lg in self.legs: lg.reset(self)
            return
        if self.state=='unearth':
            dx, dy = px_l-self._lx, py_l-self._ly; self.angle += angle_diff(self.angle, math.atan2(dy,dx))*min(1.0,dt*8.5)
            self.vx, self.vy = lerp(self.vx,math.cos(self.angle)*136.0,dt*8.0), lerp(self.vy,math.sin(self.angle)*136.0,dt*8.0); self._lx += self.vx*dt; self._ly += self.vy*dt
            if math.hypot(dx, dy) < 46.0:
                player.unburrow(); player.leap_state = None; player.leap_charge = 0.0; player.take_damage(24.0*self.dmg_m,True,"TARAGOLIATH")
                play_snd(snd_sp_hiss); play_snd(snd_burrow); play_snd(snd_slam); add_shake(24); haptic(260,255); emit_particles(px,py,(148,124,96),26,1.6); shockwaves.append([px,py,8,165,(238,72,78)])
                spawn_float_text(px,py-46,"UNEARTHED!",(248,72,82),1.18,56); self.p3_burrow_timer, self.sniff_warned, self.state, self.state_timer, self.land_from_fall = 0.0, False, 'land', 0.36, False; self.vx *= 0.2; self.vy *= 0.2
            self.angular_vel = lerp(self.angular_vel, angle_diff(prev_a,self.angle)/dt, min(1.0,dt*10.0)); self._lx, self._ly = clamp(self._lx,min_lx,max_lx), clamp(self._ly,min_ly,max_ly)
            self.abdomen_angle += angle_diff(self.abdomen_angle,self.angle)*min(1.0,dt*3.8)
            for lg in self.legs: lg.update(dt, self, 9.6)
            if not any(l.stepping or l.pending_delay>=0.0 for l in self.legs):
                for lg in self.legs:
                    if lg.group==self.active_group: lg.pending_delay = max(0.0,(4-lg.pair)*0.036); lg.target_x, lg.target_y = lg.desired(self,0.14)
                self.active_group = 1-self.active_group
            return
        if self.state=='crouch':
            self.state_timer -= dt; self.vx *= 0.80; self.vy *= 0.80; self.telegraph_timer = max(1.0, self.state_timer*60.0)
            self.angle += angle_diff(self.angle,math.atan2(self.jump_target[1]-self._ly,self.jump_target[0]-self._lx))*min(1.0,dt*11.0); self.leg_spread_scale, self.body_sway_z = lerp(self.leg_spread_scale,0.78,dt*10.0), lerp(self.body_sway_z,-7.2,dt*12.0)
            if self.state_timer <= 0.0:
                self.state, self.telegraph_timer = 'jump', 0.0; play_snd(snd_sp_pounce); dx, dy = self.jump_target[0]-self._lx, self.jump_target[1]-self._ly; dist = clamp(math.hypot(dx,dy),50.0,180.0); ang = math.atan2(dy,dx)
                self.vx, self.vy, self.vz, self.leg_spread_scale, self.air_leg_pose = (math.cos(ang)*dist)/0.48, (math.sin(ang)*dist)/0.48, 305.0, 1.0, 0.96
                for lg in self.legs: lg.stepping, lg.pending_delay = False, -1.0
        elif self.state=='jump':
            self._lx += self.vx*dt; self._ly += self.vy*dt; self.z += self.vz*dt; self.vz -= 1240.0*dt; self.body_sway_z = 0.0; self.air_leg_pose = lerp(self.air_leg_pose,0.90 if self.vz>0 else 1.05,dt*5.5)
            for lg in self.legs: lg.foot_x, lg.foot_y = lg.l2w(self, *lg.rest_local)
            if self.z <= 0.0:
                self.z = self.vz = 0.0; self.vx *= 0.18; self.vy *= 0.18; self.shockwave_t, self.shockwave_x, self.shockwave_y = 0.0, self._lx, self._ly
                add_shake(20); haptic(230,245); play_snd(snd_slam); emit_particles(self.x,self.y,(148,128,102),18,1.35)
                if not player.is_burrowed and player.leap_state!="leaping" and player.cocoon_timer<=0 and player.hits_circle(self.x,self.y,108):
                    if self.phase>=3:
                        self.cocoon_wx, self.cocoon_wy = player.segments[0].x, player.segments[0].y; player.start_cocoon(3.0)
                        self.state, self.state_timer = 'cocoon_climb', 0.75; return
                    player.take_damage((44.2 if self.phase>=2 else 39.0)*self.dmg_m, True, "TARAGOLIATH")
                self.state, self.land_from_fall, self.land_duration, self.state_timer = 'land', False, 0.24, 0.24; self.leg_spread_scale, self.body_sway_z, self.air_leg_pose = 0.84, -7.8, 1.0
        elif self.state=='land':
            self.state_timer -= dt; self.vx *= 0.82; self.vy *= 0.82; self._lx += self.vx*dt; self._ly += self.vy*dt
            if self.land_from_fall: p = 1.0-clamp(self.state_timer/max(0.001,self.land_duration),0,1); self.body_sway_z = -10.0*math.exp(-5.0*p)*math.cos(p*math.pi*2.1); self.leg_spread_scale = 1.0-0.20*math.exp(-4.5*p)*math.cos(p*math.pi*2.0)
            else: self.leg_spread_scale, self.body_sway_z = lerp(self.leg_spread_scale,1.0,dt*9.0), lerp(self.body_sway_z,0.0,dt*8.0)
            if self.state_timer <= 0: self.state, self.land_from_fall, self.leg_spread_scale, self.body_sway_z = 'idle', False, 1.0, 0.0
        elif self.state=='eat':
            self.vx *= 0.75; self.vy *= 0.75; self.eat_blend = min(1.0,self.eat_blend+dt*4.8); self.eat_timer -= dt; self.abdomen_pulse = math.sin(self.eat_phase*0.85)*0.07; self.body_sway_z = math.sin(self.eat_phase*0.85)*1.2
            if self.eat_ant is not None:
                self.eat_ant.x, self.eat_ant.y = (self._lx+math.cos(self.angle)*28.0)*PX, (self._ly+math.sin(self.angle)*28.0)*PX
                if random.random()<0.08*dt60: play_snd(snd_chew); emit_particles(self.eat_ant.x,self.eat_ant.y,self.eat_ant.blood_col,3,0.6)
            if self.eat_timer <= 0:
                heal = 44.2 if self.cocoon_feed_burst>0 else 28.6; self.hp = min(self.max_hp,self.hp+heal); spawn_float_text(self.x,self.y-76,f"GOLIATH +{int(round(heal))} HP",(238,174,86),0.90,42); self._release_ant()
                if self.cocoon_feed_burst>0: self.cocoon_feed_burst -= 1; self.ant_eat_cd = 0.6
                else: self.ant_eat_cd = random.uniform(24.0,32.0)
                self.abdomen_pulse, self.state = 0.0, 'idle'
        else:
            if self.phase>=3 and player.is_burrowed and self.p3_burrow_timer>=15.0: self.state = 'unearth'; play_snd(snd_sp_hiss); spawn_float_text(self.x,self.y-88,"FOUND YOU!",(248,72,82),1.06,40); return
            if player.is_burrowed and player.cocoon_timer<=0 and self.threat_cd<=0 and (self.phase<3 or self.p3_burrow_timer<12.5):
                self.state, self.threat_t, self.threat_pose_val, self.threat_base_ang, self.threat_cd = 'threat_pose', 0.0, 0.0, self.angle, random.uniform(10.0,16.0); play_snd(snd_sp_hiss,200); return
            if self.flank_flip_cd <= 0: self.flank_dir = -self.flank_dir; self.flank_flip_cd = random.uniform(2.8,5.2)
            if self.state=='walk' and self.silk_drop_cd<=0 and len(silk_traps)<(10 if self.phase>=2 else 6):
                silk_traps.append(SilkTrap(self.x-math.cos(self.angle)*38,self.y-math.sin(self.angle)*38,46.0 if self.phase>=2 else 42.0)); play_snd(snd_sp_web,260); self.silk_drop_cd = random.uniform(1.9,3.0) if self.phase>=2 else random.uniform(2.8,4.4)
            pv = (not player.is_burrowed and player.cocoon_timer<=0 and (player.poison_timer>0 or player.webbed_timer>0)); dp_n = math.hypot(px_l-self._lx, py_l-self._ly)
            wants_ant = True if (self.cocoon_feed_burst>0 and player.cocoon_timer>0) else (False if pv else (self.ant_eat_cd<=0 and self.hp<self.max_hp*(0.52 if self.phase>=3 else 0.64) and (player.is_burrowed or dp_n>150.0)))
            av = [a for a in ants_list if a.is_visible()]
            if wants_ant and av:
                ca = min(av, key=lambda a: math.hypot(a.x-self.x, a.y-self.y)); self.target_x, self.target_y = ca.x*_SI, ca.y*_SI
                if math.hypot(self.target_x-self._lx, self.target_y-self._ly)<36.0: ca.drop_heavy(); ca.captured_by_boss = True; self.eat_ant, self.eat_timer, self.eat_blend, self.state = ca, (1.65 if self.cocoon_feed_burst>0 else 2.4), 0.0, 'eat'; play_snd(snd_tear); return
            elif not player.is_burrowed and player.cocoon_timer<=0:
                self.last_seen_pos = (px_l, py_l); dp = dp_n
                if self.stalk_pause_timer>0 and not pv and dp>72.0:
                    self.stalk_pause_timer -= dt; self.state = 'idle'; self.vx *= 0.72; self.vy *= 0.72; self.angle += angle_diff(self.angle,math.atan2(py_l-self._ly,px_l-self._lx))*min(1.0,dt*6.5); self.abdomen_angle += angle_diff(self.abdomen_angle,self.angle)*min(1.0,dt*3.8)
                    for lg in self.legs: lg.update(dt, self, 5.5)
                    return
                if not pv and 92.0<dp<225.0 and self.stalk_pause_cd<=0: self.stalk_pause_timer, self.stalk_pause_cd = random.uniform(0.60,1.15), random.uniform(5.5,9.5); return
                if self.phase>=3 and pv:
                    self.target_x, self.target_y = px_l, py_l
                    if self.jump_cd>0.55: self.jump_cd = 0.55
                elif dp>95.0: to_p = math.atan2(py_l-self._ly,px_l-self._lx)+self.flank_dir*0.42; self.target_x, self.target_y = clamp(px_l-math.cos(to_p)*36.0,min_lx,max_lx), clamp(py_l-math.sin(to_p)*36.0,min_ly,max_ly)
                else: self.target_x, self.target_y = px_l, py_l
                if self.phase>=2 and dp<68.0 and self.rear_cd<=0 and not (self.phase>=3 and pv): self.state, self.state_timer = 'rear_up', 0.95; play_snd(snd_sp_hiss); spawn_float_text(self.x,self.y-88,"TREMOR!",(248,148,68),1.0,36)
                elif (48.0 if (self.phase>=3 and pv) else 62.0)<dp<185.0 and self.jump_cd<=0:
                    lf = 6.0 if pv else 16.0; self.state, self.state_timer = 'crouch', (0.44 if (self.phase>=3 and pv) else (0.48 if self.phase>=3 else (0.54 if self.phase==2 else 0.62)))
                    self.jump_target = (clamp(px_l+math.cos(player.segments[0].angle)*lf,min_lx,max_lx), clamp(py_l+math.sin(player.segments[0].angle)*lf,min_ly,max_ly))
                    self.jump_cd = random.uniform(3.0,4.2) if self.phase>=3 else (random.uniform(3.9,5.2) if self.phase==2 else random.uniform(4.8,6.4)); play_snd(snd_sp_hiss); spawn_float_text(self.x,self.y-86,"COCOON POUNCE!" if self.phase>=3 else "POUNCE!",(248,72,82),1.04,38)
                    for lg in self.legs: lg.pending_delay = -1.0
                elif 90.0<dp<250.0 and self.web_shot_cd<=0: self._fire_web_shot(px,py); self.web_shot_cd = random.uniform(3.6,5.2) if self.phase>=2 else random.uniform(5.2,7.2)
                elif player.hits_circles(self.get_hit_circles(),4.0) and self.bite_cd<=0 and player.leap_state!="leaping": self.bite_cd = 1.25; player.take_damage((36.4 if self.phase>=2 else 31.2)*self.dmg_m,True,"TARAGOLIATH"); play_snd(snd_sp_bite); spawn_float_text(px,py-34,"FANG BITE!",(248,92,92),0.94,34)
            else:
                if self.last_seen_pos is not None:
                    self.target_x, self.target_y = self.last_seen_pos
                    if math.hypot(self.target_x-self._lx, self.target_y-self._ly)<28.0:
                        self.last_seen_pos = None
                        if len(silk_traps)<9: silk_traps.append(SilkTrap(self.x,self.y,48.0)); play_snd(snd_sp_web)
                elif math.hypot(self.target_x-self._lx, self.target_y-self._ly)<28.0: self.target_x, self.target_y = random.uniform(min_lx,max_lx), random.uniform(min_ly,max_ly)
            if self.state not in ('crouch','eat','rear_up'):
                dx, dy = self.target_x-self._lx, self.target_y-self._ly; dist = math.hypot(dx, dy)
                if dist>15.0:
                    self.state = 'walk'; diff = angle_diff(self.angle,math.atan2(dy,dx)); self.angle += diff*min(1.0,dt*(7.0 if (self.phase>=3 and pv) else (6.2 if self.phase>=2 else 5.2)))
                    spd = min(126.0 if (self.phase>=3 and pv) else (112.0 if self.phase>=3 else (98.0 if self.phase==2 else 86.0)), dist*2.0)*max(0.20,math.cos(diff))
                    self.vx, self.vy = lerp(self.vx,math.cos(self.angle)*spd,dt*6.0), lerp(self.vy,math.sin(self.angle)*spd,dt*6.0)
                else: self.state = 'idle'; self.vx *= 0.80; self.vy *= 0.80
                self._lx += self.vx*dt; self._ly += self.vy*dt; self.leg_spread_scale = lerp(self.leg_spread_scale,1.0,dt*8.0)
        self.angular_vel = lerp(self.angular_vel, angle_diff(prev_a,self.angle)/dt, min(1.0,dt*10.0)); self._lx, self._ly = clamp(self._lx,min_lx,max_lx), clamp(self._ly,min_ly,max_ly); self.abdomen_angle += angle_diff(self.abdomen_angle,self.angle)*min(1.0,dt*3.8)
        if self.state!='jump':
            it = abs(self.angular_vel)>0.35
            for lg in self.legs: lg.update(dt, self, 8.2 if (self.state=='walk' or it) else 6.0)
            if not any(l.stepping or l.pending_delay>=0.0 for l in self.legs):
                st = 9.2 if it else (11.2 if self.state=='walk' else 17.5); gn = [False,False]
                for lg in self.legs:
                    if self.state=='eat' and lg.pair==1: continue
                    dx, dy = lg.desired(self,0.14)
                    if math.hypot(dx-lg.foot_x, dy-lg.foot_y)>st: gn[lg.group] = True
                ch = self.active_group if (gn[0] and gn[1]) else (0 if gn[0] else (1 if gn[1] else None))
                if gn[0] and gn[1]: self.active_group = 1-self.active_group
                if ch is not None:
                    for lg in self.legs:
                        if lg.group==ch and not (self.state=='eat' and lg.pair==1): lg.pending_delay = max(0.0,(4-lg.pair)*0.042); lg.target_x, lg.target_y = lg.desired(self,0.14)
        tp = tr = 0.0; lf = 0
        for lg in self.legs:
            if lg.stepping: lf += 1; tr -= lg.side*0.55; tp -= (2.5-lg.pair)*0.25
        if self.state not in ('crouch','land','eat','rear_up','threat_pose'): self.body_sway_z = lerp(self.body_sway_z, self.breath_phase*1.6 if self.state=='idle' else (math.sin(self.breath_t*2.5)*1.0+(1.0 if lf>0 else -0.7)), dt*8.0)
        self.body_roll, self.body_pitch = lerp(self.body_roll,tr,dt*8.0), lerp(self.body_pitch,tp,dt*8.0)
    def _draw_flipped_dead(self, surf):
        sc, dx, dy = self.sc, self._lx, self._ly; c, s = math.cos(self.angle), math.sin(self.angle); ac, as_ = math.cos(self.abdomen_angle), math.sin(self.abdomen_angle); nx, ny = -s, c
        curl = lerp(0.35, 1.0, min(1.0, self.death_t/0.28)); tw_all = math.sin(self.death_t*22.0)*1.4
        _g_rot_ell(surf,dx-ac*27*sc+2,dy-as_*27*sc+4,24*sc,19*sc,self.abdomen_angle,C_GROUND_SHADOW,12); _g_rot_ell(surf,dx+2,dy+4,20*sc,17*sc,self.angle,C_GROUND_SHADOW,12)
        ax, ay = dx-ac*27*sc, dy-as_*27*sc; _g_rot_ell(surf,ax,ay,23*sc,18.5*sc,self.abdomen_angle,G_OUT,12); _g_rot_ell(surf,ax,ay,21*sc,16.5*sc,self.abdomen_angle,(96,66,44),12); _g_rot_ell(surf,ax+ac*3*sc,ay+as_*3*sc,14*sc,10*sc,self.abdomen_angle,(148,112,74),10)
        for sd in (-1,1): pygame.draw.ellipse(surf,(192,152,104),(int(ax+ac*8*sc-as_*sd*6*sc-3),int(ay+as_*8*sc+ac*sd*6*sc-2),6,4))
        _g_rot_ell(surf,dx,dy,19.5*sc,16.5*sc,self.angle,G_OUT,12); _g_rot_ell(surf,dx,dy,17.5*sc,14.5*sc,self.angle,(108,74,48),12); _g_rot_ell(surf,dx,dy,11.5*sc,9.5*sc,self.angle,(164,122,80),10)
        for sd in (-1,1):
            p0, p1 = (int(dx+c*15*sc+nx*sd*5*sc),int(dy+s*15*sc+ny*sd*5*sc)), (int(dx+c*24*sc+nx*sd*(2.5+math.sin(self.death_t*18+sd)*1.2)*sc),int(dy+s*24*sc+ny*sd*2.5*sc-3))
            pygame.draw.line(surf,G_OUT,p0,p1,4); pygame.draw.line(surf,G_RING,p0,p1,2)
        for lg in self.legs:
            sd, pr = lg.side, lg.pair; tw = math.sin(self.death_t*(16.0+pr*2.8)+lg.index*1.9)*2.6; fo = (10.0-(pr-1)*6.0)*sc
            p0 = (dx+c*fo+nx*sd*11.0*sc, dy+s*fo+ny*sd*11.0*sc); p1 = (dx+c*(fo+(2.5-pr)*3.0*sc)+nx*sd*(32.0-9.0*curl)*sc+tw*0.4, dy+s*(fo+(2.5-pr)*3.0*sc)+ny*sd*(32.0-9.0*curl)*sc-7.0*curl+tw*0.3)
            p2 = (dx+c*(fo+(2.5-pr)*4.5*sc)+nx*sd*(22.0-15.0*curl)*sc+tw, dy+s*(fo+(2.5-pr)*4.5*sc)+ny*sd*(22.0-15.0*curl)*sc-12.0*curl+tw*0.6); p3 = (dx+c*(fo+(2.5-pr)*2.5*sc)+nx*sd*(6.0-3.5*curl)*sc+tw_all*0.4, dy+s*(fo+(2.5-pr)*2.5*sc)+ny*sd*(6.0-3.5*curl)*sc-5.0*curl+tw*0.4)
            _g_tap_seg(surf,p0,p1,8.2*sc,6.4*sc,G_LEG_D,G_LEG_M,G_LEG_S); _g_tap_seg(surf,p1,p2,6.2*sc,4.6*sc,G_LEG_M,G_LEG_H,G_LEG_S); _g_tap_seg(surf,p2,p3,4.4*sc,2.8*sc,G_LEG_D,G_RING,G_LEG_S)
            pygame.draw.circle(surf,G_RING,(int(p1[0]),int(p1[1])),2); pygame.draw.circle(surf,G_SCOP,(int(p3[0]),int(p3[1])),2)
    def _draw_shadow_fast(self, surf, dx, dy, bz, lp, pd, ac, as_, pu):
        self.shadow_lo.fill(self.shadow_ck); sh = (8,6,8); gx, gy = (int(round(dx))//2)*2, (int(round(dy))//2)*2; hlo, sc = 54.0, 0.5
        def ts(wx, wy, wz): return (wx+wz*0.20-gx)*sc+hlo, (wy+wz*0.27-gy)*sc+hlo
        for _, (r3, j1, j2, f3) in lp: sr, s1, s2, sf = ts(*r3), ts(*j1), ts(*j2), ts(*f3); _g_sh_seg(self.shadow_lo,sr,s1,9.6*self.sc*sc,7.8*self.sc*sc,sh); _g_sh_seg(self.shadow_lo,s1,s2,7.4*self.sc*sc,5.6*self.sc*sc,sh); _g_sh_seg(self.shadow_lo,s2,sf,5.2*self.sc*sc,3.2*self.sc*sc,sh)
        for _, pb, pm, pt in pd: _g_sh_seg(self.shadow_lo,ts(*pb),ts(*pm),7.0*self.sc*sc,5.4*self.sc*sc,sh); _g_sh_seg(self.shadow_lo,ts(*pm),ts(*pt),5.2*self.sc*sc,3.4*self.sc*sc,sh)
        sa = ts(dx-ac*29.0*self.sc,dy-as_*29.0*self.sc,max(2.0,bz-1.5)); _g_rot_ell(self.shadow_lo,sa[0],sa[1],24.5*self.sc*pu*sc,19.5*self.sc*pu*sc,self.abdomen_angle,sh,12)
        sb = ts(dx,dy,bz); _g_rot_ell(self.shadow_lo,sb[0],sb[1],20.5*self.sc*sc,17.5*self.sc*sc,self.angle,sh,12)
        pygame.transform.scale(self.shadow_lo,(216,216),self.shadow_hi); self.shadow_hi.set_alpha(int(lerp(136,68,clamp(self.z/42.0,0,1)))); surf.blit(self.shadow_hi,self.shadow_hi.get_rect(center=(gx,gy)))
    def _draw_body(self, surf, dx, dy, inc_shadow=True):
        ox, oy = dx-self._lx, dy-self._ly; sc = self.sc; tp_v = self.threat_pose_val if self.state=='threat_pose' else 0.0
        c, s = math.cos(self.angle), math.sin(self.angle); ac, as_ = math.cos(self.abdomen_angle), math.sin(self.abdomen_angle)
        bz = max(3.6, self.base_z+self.z+self.body_sway_z); bx, by = dx-c*3.0*tp_v, dy-bz*0.65-3.5*tp_v; pu = 1.0+self.abdomen_pulse+(self.breath_phase*0.02 if self.state=='idle' else 0.0)
        lp = [(lg, tuple((p[0]+ox,p[1]+oy,p[2]) for p in lg.pose_3d(self,bz,self.body_pitch,self.body_roll))) for lg in self.legs]
        ch = math.sin(self.eat_phase*1.9)*3.2 if self.state=='eat' else math.sin(self.eat_phase*0.28)*0.7; tr_p = math.sin(self.time_acc*16.0)*1.8*tp_v
        pd = [(sd,(dx+c*15*sc-s*(sd*8*sc),dy+s*15*sc+c*(sd*8*sc),bz+3.0*tp_v),(dx+c*(29+ch*0.4-4*tp_v)*sc-s*(sd*(13.5+6.0*tp_v)*sc),dy+s*(29+ch*0.4-4*tp_v)*sc+c*(sd*(13.5+6.0*tp_v)*sc),bz-1+16.0*tp_v),(dx+c*(43+ch*sd-7*tp_v)*sc-s*(sd*(9.0+9.5*tp_v+tr_p)*sc),dy+s*(43+ch*sd-7*tp_v)*sc+c*(sd*(9.0+9.5*tp_v+tr_p)*sc),max(2,bz-3+28.0*tp_v))) for sd in (-1,1)]
        if inc_shadow: self._draw_shadow_fast(surf,dx,dy,bz,lp,pd,ac,as_,pu)
        lp.sort(key=lambda it: it[1][1][1])
        def p3(p): return (p[0], p[1]-p[2]*0.65)
        for lg, (r3,j1,j2,f3) in lp:
            pr, p1, p2, pf = p3(r3), p3(j1), p3(j2), p3(f3)
            _g_tap_seg(surf,pr,p1,9.8*sc,7.8*sc,G_LEG_M,G_LEG_H,G_LEG_S); _g_tap_seg(surf,p1,p2,7.5*sc,5.6*sc,G_LEG_D,G_LEG_M,G_LEG_S); _g_tap_seg(surf,p2,pf,5.2*sc,3.2*sc,G_LEG_D,G_LEG_H,G_LEG_S)
            for jp, jr in ((p1,4),(p2,3)): pygame.draw.circle(surf,G_OUT,(int(jp[0]),int(jp[1])),jr+1); pygame.draw.circle(surf,G_RING_S,(int(jp[0]),int(jp[1])),jr); pygame.draw.arc(surf,G_RING,(int(jp[0]-jr),int(jp[1]-jr),jr*2,jr*2),0.7,3.0,1)
            pygame.draw.circle(surf,G_SCOP,(int(pf[0]),int(pf[1])),2)
        for sd, pb, pm, pt in pd: p0,p1,p2 = p3(pb),p3(pm),p3(pt); _g_tap_seg(surf,p0,p1,7.0*sc,5.4*sc,G_LEG_M,G_LIT,G_LEG_S); _g_tap_seg(surf,p1,p2,5.2*sc,3.4*sc,G_LEG_D,G_COPPER,G_LEG_S); pygame.draw.circle(surf,G_RING,(int(p1[0]),int(p1[1])),2)
        sp_f = (2.2+math.sin(self.eat_phase*2.1)*2.8) if self.state=='eat' else (0.5+math.sin(self.breath_t*1.3)*0.6+4.4*tp_v)
        for sd in (-1,1):
            cc = p3((dx+c*18*sc-s*(sd*(4.4+sp_f*0.35)*sc),dy+s*18*sc+c*(sd*(4.4+sp_f*0.35)*sc),bz+3.0*tp_v)); _g_rot_ell(surf,cc[0],cc[1],5.4*sc,3.6*sc,self.angle+sd*0.14,G_OUT,8); _g_rot_ell(surf,cc[0],cc[1],4.4*sc,2.7*sc,self.angle+sd*0.14,G_CHEL_D,8)
            rt = p3((dx+c*(29+3*tp_v)*sc-s*(sd*(1.4+sp_f*0.42)*sc),dy+s*(29+3*tp_v)*sc+c*(sd*(1.4+sp_f*0.42)*sc),max(1.5,bz-2+5.0*tp_v)))
            pygame.draw.line(surf,G_OUT,(int(cc[0]),int(cc[1])),(int(rt[0]),int(rt[1])),4 if tp_v>0.3 else 3); pygame.draw.line(surf,G_EYE_W if tp_v>0.45 else G_FANG_E,(int(cc[0]),int(cc[1])),(int(rt[0]),int(rt[1])),1); safe_set_at(surf,rt[0],rt[1],(255,86,94) if tp_v>0.5 else G_EYE_W)
        ax, ay = p3((dx-ac*(29.0+3.0*tp_v)*sc, dy-as_*(29.0+3.0*tp_v)*sc, max(2.0,bz-1.5-6.5*tp_v)))
        ra = pygame.transform.rotate(self.abdomen_base, -math.degrees(self.abdomen_angle)); surf.blit(ra, ra.get_rect(center=(int(ax),int(ay))))
        for br in self.broodlings:
            if br.state=="ride": br.draw_at_low(surf, ax-as_*(br.side*7.0*sc)+ac*2.0*sc, ay+ac*(br.side*7.0*sc)+as_*2.0*sc-2.0, br.angle, True)
        spw = math.sin(self.breath_t*1.4)*0.7
        for sd in (-1,1): sb = (ax-ac*20*sc-as_*(sd*4*sc), ay-as_*20*sc+ac*(sd*4*sc)); st = (sb[0]-ac*6.8*sc-as_*(sd*(2+spw)*sc), sb[1]-as_*6.8*sc+ac*(sd*(2+spw)*sc)); pygame.draw.line(surf,G_OUT,(int(sb[0]),int(sb[1])),(int(st[0]),int(st[1])),3); pygame.draw.line(surf,G_RUST,(int(sb[0]),int(sb[1])),(int(st[0]),int(st[1])),1)
        rc = pygame.transform.rotate(self.carapace_base, -math.degrees(self.angle)); surf.blit(rc, rc.get_rect(center=(int(bx),int(by))))
        ec_r = (255,36,48) if (self.phase>=2 or tp_v>0.3) else G_EYE_R
        for ex, ey, gl in ((13.8,-1.6,G_EYE_W),(13.8,1.6,G_EYE_W),(13.2,-4.2,ec_r),(13.2,4.2,ec_r),(11.4,-2.0,ec_r),(11.4,2.0,ec_r)): safe_set_at(surf, bx+c*ex*sc-s*ey*sc, by+s*ex*sc+c*ey*sc, gl)
    def draw_low(self, surf):
        if self.state=="captured" or self.hp<=0:
            self._draw_flipped_dead(surf)
            for br in self.broodlings:
                if br.state=="flee":
                    bx_l, by_l = _pt(br.wx, br.wy)
                    if -12<=bx_l<=PW+12 and -12<=by_l<=PH+12: br.draw_at_low(surf,bx_l,by_l,br.angle,False)
            return
        if self.state=='crouch':
            prog = 1.0-clamp(self.state_timer/0.54,0,1); col = (248,68,76) if int(prog*14)%2==0 else (168,42,48); tx, ty = int(self.jump_target[0]), int(self.jump_target[1])
            pygame.draw.circle(surf,col,(tx,ty),36,1); pygame.draw.circle(surf,(254,152,128),(tx,ty),max(4,int(36*prog)),1)
        if self.state=='fall':
            self.fall_buffer.fill((0,0,0,0)); half = self.fall_buf_size*0.5; self._draw_body(self.fall_buffer,half,half,False); u = self.fall_u
            if u<=0.0: lp_ = clamp(self.fall_t/self.fall_lead_duration,0,1); ss,sox,soy,sal = lerp(2.05,1.75,lp_),lerp(48,30,lp_),lerp(68,44,lp_),int(lerp(0,62,lp_))
            else: z,_,_,_ = self._fall_pose_at_u(u); zn = z/250.0; ss,sox,soy,sal = lerp(1.0,1.75,zn),lerp(3,30,zn),lerp(4,44,zn),int(lerp(168,62,zn))
            if sal>4: sw, sh = max(12,int(self.fall_buf_size*ss)), max(12,int(self.fall_buf_size*ss)); si = pygame.transform.scale(self.fall_buffer,(sw,sh)); si.fill((0,0,0,sal),special_flags=pygame.BLEND_RGBA_MULT); surf.blit(si,si.get_rect(center=(int(self._lx+sox),int(self._ly+soy))))
            if u>0.0:
                self.wind_surf.fill((0,0,0,0)); wa = int(math.sin(u*math.pi)*68)
                if wa>4:
                    for ang, r0, sl in self.wind_streaks: ri = r0+(1-u)*46; ro = ri+sl*(0.65+u*0.6); pygame.draw.line(self.wind_surf,(190,182,170,wa),(int(120+math.cos(ang)*ri),int(120+math.sin(ang)*ri)),(int(120+math.cos(ang)*ro),int(120+math.sin(ang)*ro)),1)
                    surf.blit(self.wind_surf, self.wind_surf.get_rect(center=(int(self._lx),int(self._ly))))
                _, sc, dx, dy = self._fall_pose_at_u(u); sw, sh = max(12,int(self.fall_buf_size*sc)), max(12,int(self.fall_buf_size*sc)); surf.blit(pygame.transform.scale(self.fall_buffer,(sw,sh)),(int(self._lx+dx-sw//2),int(self._ly+dy-sh//2)))
            return
        if self.shockwave_t >= 0.0:
            p = clamp(self.shockwave_t/self.shockwave_dur,0,1); r = lerp(16,84,1-(1-p)**2); al = int(((1-p)**1.6)*115)
            if al>4: self.ring_surf.fill((0,0,0,0)); pygame.draw.ellipse(self.ring_surf,(186,134,82,al),(int(100-r),int(90-r*0.88),int(r*2),int(r*1.76)),max(1,int(lerp(4,1,p)))); surf.blit(self.ring_surf,self.ring_surf.get_rect(center=(int(self.shockwave_x),int(self.shockwave_y))))
        for br in self.broodlings:
            if br.state in ("forage","return"): bx_l, by_l = _pt(br.wx, br.wy); br.draw_at_low(surf,bx_l,by_l,br.angle,False)
        self._draw_body(surf, self._lx, self._ly, True); bw = 54; bx, by = int(self._lx)-bw//2, int(self._ly)-46; pygame.draw.rect(surf,(30,22,24),(bx,by,bw,4))
        hr = clamp(self.hp/self.max_hp,0.0,1.0)
        if hr>0: pygame.draw.rect(surf,(238,66,72) if self.phase>=3 else (224,108,52),(bx+1,by+1,max(1,int((bw-2)*hr)),2))
        pygame.draw.rect(surf,(232,186,124),(bx,by,bw,4),1)# ==================== BOSS: VESPA SOVEREIGN (1.90x, 60 FPS RGB BUFFERS, +2 NEW ATTACKS) ====================
class VespaSovereign:
    VS = 1.90
    is_golden_queen = is_taragoliath = is_mantis = False; is_vespa = True
    def __init__(self, x, y):
        hp_m, dmg_m = get_mantis_vespa_mults(scorpion, is_vespa=True)
        self.spec = {"id":102,"name":"VESPA SOVEREIGN","c_main":(244,196,52),"c_dark":(148,86,18),"c_glow":(254,218,96),"c_core":(255,248,204),"c_chassis":(32,22,18),"c_metal":(218,158,44),"c_spring":(238,186,58),"c_spark":(252,208,76),"scale_w":1.0}
        self.dmg_m = dmg_m; self.scale = self.VS; self.growth_factor = 1.0
        self.max_hp = self.hp = float(round(520.0 * hp_m)); self.phase = 1
        self.x, self.y, self.z = float(x), float(y), 125.0; self.hover_z = 98.0
        self.angle = math.pi * 0.5; self.head_angle_rel = 0.0
        self.strafe_dir = random.choice((-1, 1)); self.strafe_t = 1.6
        self.time_acc = self.wing_ph = self.stun_t = self.hit_flash = self.eat_timer = self.telegraph_timer = 0.0
        self.state = "hover"; self.state_t = 0.0; self.hover_lock_t = 0.0
        self.dive_cd = 3.8; self.rain_cd = 5.2; self.swarm_cd = 8.4; self.burrow_call_cd = 3.2; self.nectar_cd = 5.0
        self.strafe_atk_cd = 5.5; self.barrage_cd = 7.5; self.barrage_waves = 0; self.barrage_wave_t = 0.0
        self.strafe_s = self.strafe_e = (x, y); self.strafe_drop_n = 0; self.strafe_dur = 0.95
        self.perch_cd = 11.5; self.gale_cd = 0.0; self.juke_cd = 0.0; self.burrow_watch_t = 0.0
        self.dive_tx, self.dive_ty = x, y; self.dive_s = (x, y); self.dive_chain = 0; self.nectar_fly = None
        self.prev_x, self.prev_y = self.x, self.y; self.lag_x = self.lag_y = 0.0
        self.ab_nodes = []; lx, ly = self.x * _SI, self.y * _SI
        for d in (4.5, 5.0, 5.2, 4.6, 4.0):
            lx -= math.cos(self.angle)*d*self.VS; ly -= math.sin(self.angle)*d*self.VS
            self.ab_nodes.append([lx, ly])
        # Mali izrezani RGB bufferi umjesto full-screen SRCALPHA (drastično brži FPS & hladan mobitel!)
        self._ck = (1, 0, 1)
        self._sh_lo = pygame.Surface((112, 112)).convert(); self._sh_lo.set_colorkey(self._ck)
        self._sh_hi = pygame.Surface((224, 224)).convert(); self._sh_hi.set_colorkey(self._ck); self._sh_hi.set_alpha(126)
        self._wing_buf = pygame.Surface((164, 164)).convert(); self._wing_buf.set_colorkey(self._ck); self._wing_buf.set_alpha(142)
        play_snd(snd_vespa_buzz); play_snd(snd_roar); add_shake(16)
        spawn_float_text(clamp_x(x, 80), clamp_y(y + 40, 80), "VESPA SOVEREIGN!", (252, 204, 68), 1.24, 78)

    def get_hit_circles(self, air_ok=False):
        if self.state == "captured" or (self.z > 44.0 and not air_ok and self.stun_t <= 0): return ()
        ck, sk = math.cos(self.angle), math.sin(self.angle)
        return ((self.x, self.y, 44.0 * (self.VS / 1.5)), (self.x - ck*48.0*(self.VS/1.5), self.y - sk*48.0*(self.VS/1.5), 36.0 * (self.VS / 1.5)))

    def _check_p2(self):
        if self.phase == 1 and self.hp <= self.max_hp * 0.50:
            self.phase = 2; self.spec["c_main"] = (248, 118, 48)
            play_snd(snd_vespa_swarm); play_snd(snd_roar); add_shake(22); haptic(260, 245)
            shockwaves.append([self.x, self.y, 10, 290, UI_GOLD])
            spawn_float_text(self.x, self.y - 96, "PHASE 2: EMPRESS SWARM!", (252, 188, 68), 1.18, 68)

    def _knock_down(self, dur=2.6):
        self.z = 0.0; self.stun_t = max(self.stun_t, dur); self.state = "grounded"; self.dive_chain = 0; self.telegraph_timer = 0.0
        play_snd(snd_slam); add_shake(20); haptic(200, 230); emit_particles(self.x, self.y, (162,138,94), 22, 1.4)
        spawn_float_text(self.x, self.y - 72, "GROUNDED! PUNISH!", UI_GOLD, 1.12, 54)

    def _trigger_wing_gale(self, player):
        self.gale_cd = 9.0; play_snd(snd_vespa_gale); add_shake(16); haptic(180, 220)
        shockwaves.append([self.x, self.y, 12.0, 220.0, (252, 222, 124)])
        emit_particles(self.x, self.y, (214, 188, 134), 20, 1.55)
        spawn_float_text(self.x, self.y - 82, "WING GALE!", (252, 226, 124), 1.04, 42)
        h = player.segments[0]; dx, dy = h.x - self.x, h.y - self.y; d = max(1.0, math.hypot(dx, dy))
        if d < 220.0 and not player.is_burrowed and player.leap_state != "leaping":
            push = (1.0 - d / 220.0) * 72.0; player.nudge_head((dx/d)*push, (dy/d)*push)

    def _check_defeat(self):
        if self.hp <= 0 and self.state != "captured":
            self.hp = 0.0; self.z = 0.0; self.state = "captured"; self.telegraph_timer = 0.0
            clear_boss_side_effects(); scorpion.trigger_boss_feast(self)

    def take_stinger_hit(self, dmg):
        if self.state == "captured" or (self.z > 44.0 and self.stun_t <= 0): return
        self.hp = max(0.0, self.hp - dmg); self.hit_flash = 0.09; emit_particles(self.x, self.y, self.spec["c_main"], 8, 0.9)
        spawn_float_text(self.x, self.y - 68, f"-{int(dmg)}", UI_GOLD, 0.9, 30); self._check_p2(); self._check_defeat()

    def take_slam_hit(self, is_magma=False, dmg_mult=1.0):
        if self.state == "captured" or (self.z > 44.0 and self.stun_t <= 0): return
        dmg = int(round((24 if is_magma else 18) * dmg_mult)); self.hit_flash = 0.12
        self.hp = max(0.0, self.hp - dmg); self.stun_t = max(self.stun_t, 1.5); self.telegraph_timer = 0.0
        emit_particles(self.x, self.y, self.spec["c_main"], 18, 1.3); spawn_float_text(self.x, self.y - 72, f"-{dmg} STUN!", (248,186,86), 1.05, 44)
        self._check_p2(); self._check_defeat()

    def take_leap_hit(self, is_magma=False, dmg_mult=1.0):
        if self.state == "captured": return
        dmg = int(round((38 if is_magma else 30) * dmg_mult)); was_air = (self.z > 42.0); self.hit_flash = 0.14
        if self.state in ("barrage_wind", "venom_strafe"): dmg += 10
        self.hp = max(0.0, self.hp - dmg); self._knock_down(2.8 if was_air else 1.8)
        spawn_float_text(self.x, self.y - 86, f"{'INTERCEPT!' if self.state=='barrage_wind' else ('SKY SNIPED!' if was_air else 'AMBUSH!')} -{dmg}", (248,86,98), 1.16, 56)
        self._check_p2(); self._check_defeat()

    def _update_visuals(self, dt, px, py):
        vx = (self.x - self.prev_x) / max(0.001, dt); vy = (self.y - self.prev_y) / max(0.001, dt)
        self.prev_x, self.prev_y = self.x, self.y; ca, sa = math.cos(self.angle), math.sin(self.angle)
        lvx, lvy = (vx*ca + vy*sa)*_SI, (-vx*sa + vy*ca)*_SI
        self.lag_x = lerp(self.lag_x, clamp(-lvx*0.04, -7.5, 3.2), min(1.0, dt*8.0))
        self.lag_y = lerp(self.lag_y, clamp(-lvy*0.035, -4.5, 4.5), min(1.0, dt*8.0))
        des_h = math.atan2(py - self.y, px - self.x)
        self.head_angle_rel = lerp(self.head_angle_rel, clamp(angle_diff(self.angle, des_h), -0.65, 0.65), min(1.0, dt*9.0))
        cur_x, cur_y = self.x*_SI - ca*3.5*self.VS, self.y*_SI - sa*3.5*self.VS; t_ang = self.angle + math.pi
        dists = (4.5*self.VS, 5.0*self.VS, 5.2*self.VS, 4.6*self.VS, 4.0*self.VS); sway = math.sin(self.time_acc*6.5)*0.035
        for i, node in enumerate(self.ab_nodes):
            sd = dists[i]; ix = cur_x + math.cos(t_ang + sway*(i+1)*0.3)*sd; iy = cur_y + math.sin(t_ang + sway*(i+1)*0.3)*sd
            node[0] = lerp(node[0], ix, min(1.0, dt*15.0)); node[1] = lerp(node[1], iy, min(1.0, dt*15.0))
            dx, dy = node[0] - cur_x, node[1] - cur_y; d = math.hypot(dx, dy) + 1e-5
            node[0], node[1] = cur_x + (dx/d)*sd, cur_y + (dy/d)*sd; t_ang = math.atan2(dy, dx); cur_x, cur_y = node[0], node[1]

    def update(self, px, py, ants_list, player, dt60=1.0):
        dt = max(0.001, min(0.05, dt60 / 60.0))
        if self.state == "captured" or self.hp <= 0:
            self.z = lerp(self.z, 0.0, min(1.0, dt*10.0)); self.wing_ph += dt*8.0; self._update_visuals(dt, px, py); return
        self.time_acc += dt; self.wing_ph += dt * (58.0 if (self.stun_t <= 0 and self.state != "perch") else 10.0)
        head = player.segments[0]; pvx, pvy = player.vx_l * PX, player.vy_l * PX
        for attr in ("dive_cd","rain_cd","swarm_cd","burrow_call_cd","nectar_cd","stun_t","strafe_t","hover_lock_t","hit_flash","perch_cd","gale_cd","juke_cd","strafe_atk_cd","barrage_cd"):
            v = getattr(self, attr)
            if v > 0: setattr(self, attr, max(0.0, v - dt))
        self.telegraph_timer = 15.0 if self.state in ("dive_wind", "barrage_wind") else 0.0

        if self.stun_t > 0:
            self.z = lerp(self.z, 0.0, min(1.0, dt*10.0))
            if self.stun_t <= 0.06:
                if self.hp < self.max_hp * 0.32 and self.gale_cd <= 0: self._trigger_wing_gale(player)
                self.state = "takeoff"; self.state_t = 0.62
            self._update_visuals(dt, px, py); return
        if self.state == "takeoff":
            self.state_t -= dt; self.z = lerp(self.z, self.hover_z, min(1.0, dt*6.0))
            if self.state_t <= 0: self.state = "hover"; self.dive_cd = 3.0 if self.phase>=2 else 4.5
            self._update_visuals(dt, px, py); return
        if self.state == "perch":
            self.state_t -= dt; self.z = lerp(self.z, 0.0, min(1.0, dt*7.0)); self.head_angle_rel = math.sin(self.time_acc*5.0)*0.45
            if not player.is_burrowed or self.state_t <= 0: self.state = "takeoff"; self.state_t = 0.55; self.perch_cd = 14.0
            self._update_visuals(dt, px, py); return
        if self.state == "nectar_dive":
            if self.nectar_fly is None or self.nectar_fly not in fireflies or self.nectar_fly.caught:
                self.state = "takeoff"; self.state_t = 0.5; self._update_visuals(dt, px, py); return
            dx, dy = self.nectar_fly.x - self.x, self.nectar_fly.y - self.y; d = math.hypot(dx, dy)
            self.angle = norm_angle(self.angle + norm_angle(math.atan2(dy, dx) - self.angle)*min(1.0, dt*10.0))
            self.x = clamp_x(self.x + math.cos(self.angle)*290*dt, 58); self.y = clamp_y(self.y + math.sin(self.angle)*290*dt, 58)
            self.z = lerp(self.z, 18.0, min(1.0, dt*6.0))
            if d < 40.0:
                heal = 35.0 if self.phase >= 2 else 25.0; self.hp = min(self.max_hp, self.hp + heal); self.rain_cd = 0.4
                emit_particles(self.nectar_fly.x, self.nectar_fly.y, self.nectar_fly.color, 12, 1.0); play_snd(snd_catch)
                spawn_float_text(self.x, self.y - 74, f"NECTAR +{int(heal)} HP!", (148,242,162), 0.94, 40)
                self.nectar_fly.respawn(); self.nectar_fly = None; self.nectar_cd = 6.5; self.state = "takeoff"; self.state_t = 0.55
            self._update_visuals(dt, px, py); return

        # NOVI NAPAD 1: VENOM STRAFE (Faza 1 i 2) — niski prelet s otrovnim rafalom (prilika za Leap!)
        if self.state == "venom_strafe":
            self.state_t -= dt; u = 1.0 - clamp(self.state_t / self.strafe_dur, 0.0, 1.0)
            arc = math.sin(u * math.pi) * 42.0 * self.strafe_dir
            ang_s = math.atan2(self.strafe_e[1]-self.strafe_s[1], self.strafe_e[0]-self.strafe_s[0])
            nx_p, ny_p = -math.sin(ang_s), math.cos(ang_s)
            self.x = lerp(self.strafe_s[0], self.strafe_e[0], u) + nx_p * arc
            self.y = lerp(self.strafe_s[1], self.strafe_e[1], u) + ny_p * arc
            self.z = lerp(self.z, 34.0, min(1.0, dt * 8.0))
            self.angle = norm_angle(ang_s + math.cos(u * math.pi) * 0.25 * self.strafe_dir)
            total_drops = 5 if self.phase >= 2 else 3
            if int(u * (total_drops + 0.2)) > self.strafe_drop_n and self.strafe_drop_n < total_drops:
                self.strafe_drop_n += 1
                enemy_projs.append(["stinger_drop", clamp_x(self.x, 34), clamp_y(self.y, 34), 0.72, 0.72, (18.0 if self.phase>=2 else 14.0) * self.dmg_m])
                play_snd(snd_sting, 100)
            if self.state_t <= 0:
                self.state = "takeoff"; self.state_t = 0.55; self.strafe_atk_cd = 6.2 if self.phase >= 2 else 8.4
            self._update_visuals(dt, px, py); return

        # NOVI NAPAD 2: ROYAL BARRAGE (Faza 2) — zlatni charge + 2 vala po 5 brzih žalaca!
        if self.state == "barrage_wind":
            self.state_t -= dt; self.z = lerp(self.z, 76.0, min(1.0, dt * 5.0))
            self.angle = norm_angle(self.angle + norm_angle(math.atan2(py-self.y, px-self.x) - self.angle)*min(1.0, dt*10.0))
            if random.random() < 0.35*(dt*60): emit_particles(self.x + random.uniform(-24,24), self.y + random.uniform(-24,24), UI_GOLD, 1, 0.6)
            if self.state_t <= 0:
                self.state = "barrage_fire"; self.barrage_waves = 2; self.barrage_wave_t = 0.0
            self._update_visuals(dt, px, py); return
        if self.state == "barrage_fire":
            self.barrage_wave_t -= dt
            self.angle = norm_angle(self.angle + norm_angle(math.atan2(py-self.y, px-self.x) - self.angle)*min(1.0, dt*8.0))
            if self.barrage_wave_t <= 0 and self.barrage_waves > 0:
                base_a = math.atan2(py - self.y, px - self.x) + (0.0 if self.barrage_waves == 2 else 0.14)
                for off in (-0.42, -0.21, 0.0, 0.21, 0.42):
                    a = base_a + off
                    enemy_projs.append(["venom_bolt", self.x, self.y, math.cos(a)*340.0, math.sin(a)*340.0, 1.9, 18.0 * self.dmg_m])
                play_snd(snd_vespa_barrage, 120); add_shake(10); self.barrage_waves -= 1; self.barrage_wave_t = 0.42
                if self.barrage_waves <= 0: self.state = "hover"; self.barrage_cd = 9.0
            self._update_visuals(dt, px, py); return

        if self.state == "dive_wind":
            self.state_t -= dt
            lead_tx, lead_ty = clamp_x(px + pvx*0.24, 56), clamp_y(py + pvy*0.24, 56)
            self.dive_tx = lerp(self.dive_tx, lead_tx, min(1.0, dt*5.4)); self.dive_ty = lerp(self.dive_ty, lead_ty, min(1.0, dt*5.4))
            self.angle = norm_angle(self.angle + norm_angle(math.atan2(self.dive_ty - self.y, self.dive_tx - self.x) - self.angle)*min(1.0, dt*10.0))
            if self.state_t <= 0:
                self.state = "dive_exec"; self.state_t = 0.36 if self.dive_chain > 0 else 0.42
                self.dive_s = (self.x, self.y); play_snd(snd_vespa_dive)
            self._update_visuals(dt, px, py); return
        if self.state == "dive_exec":
            dur = 0.36 if self.dive_chain > 0 else 0.42; self.state_t -= dt; u = 1.0 - clamp(self.state_t / dur, 0.0, 1.0); ez = u*u
            self.x = lerp(self.dive_s[0], self.dive_tx, ez); self.y = lerp(self.dive_s[1], self.dive_ty, ez); self.z = self.hover_z * (1.0 - ez)
            if self.state_t <= 0:
                self.z = 0.0; play_snd(snd_slam); add_shake(18 if self.dive_chain == 0 else 12)
                shockwaves.append([self.x, self.y, 8, 146, self.spec["c_main"]]); emit_particles(self.x, self.y, (148,122,86), 16, 1.2)
                if not player.is_burrowed and player.leap_state != "leaping" and player.hits_circle(self.x, self.y, 102):
                    player.apply_poison((30.0 if self.phase >= 2 else 22.0) * self.dmg_m, 3.0, from_boss=True, killer="VESPA SOVEREIGN")
                if self.dive_chain > 0:
                    self.dive_chain -= 1; self.z = 66.0; side_a = math.atan2(py - self.y, px - self.x) + random.choice((-1.1, 1.1))
                    self.x = clamp_x(px + math.cos(side_a)*175, 62); self.y = clamp_y(py + math.sin(side_a)*175, 62)
                    self.dive_tx, self.dive_ty = px, py; self.state = "dive_wind"; self.state_t = 0.44; play_snd(snd_vespa_buzz)
                else: self.state = "stuck_low"; self.state_t = 1.60 if self.phase >= 2 else 2.20
            self._update_visuals(dt, px, py); return
        if self.state == "stuck_low":
            self.state_t -= dt; self.z = 0.0
            if self.state_t <= 0:
                if self.hp < self.max_hp * 0.32 and self.gale_cd <= 0: self._trigger_wing_gale(player)
                self.state = "takeoff"; self.state_t = 0.62
            self._update_visuals(dt, px, py); return

        magma_evade = (player.is_magma and not player.is_burrowed)
        target_z = 114.0 if magma_evade else self.hover_z
        if self.strafe_t <= 0:
            self.strafe_dir = -self.strafe_dir; self.strafe_t = random.uniform(1.3, 2.5)
            if not magma_evade and random.random() < 0.42: self.hover_lock_t = random.uniform(0.55, 0.95)
        if player.is_burrowed:
            self.burrow_watch_t += dt
            if player.leap_state == "charging" and player.leap_charge > 0.65 and self.juke_cd <= 0 and math.hypot(px - self.x, py - self.y) < 165.0:
                self.juke_cd = 4.2; ja = math.atan2(self.y - py, self.x - px) + self.strafe_dir * 1.1
                self.x = clamp_x(self.x + math.cos(ja)*110, 68); self.y = clamp_y(self.y + math.sin(ja)*110, 68)
                play_snd(snd_vespa_buzz); emit_particles(self.x, self.y, (248,218,128), 8, 1.0)
            pat_x = clamp_x(CAM_X + math.sin(self.time_acc*0.72)*(MAX_X-MIN_X)*0.30, 68)
            pat_y = clamp_y(CAM_Y + math.sin(self.time_acc*1.44)*(MAX_Y-MIN_Y)*0.24, 68)
            self.x = lerp(self.x, pat_x, min(1.0, dt*2.2)); self.y = lerp(self.y, pat_y, min(1.0, dt*2.2))
            self.angle = norm_angle(self.angle + norm_angle(math.atan2(pat_y-self.y, pat_x-self.x) - self.angle)*min(1.0, dt*5.0))
            self.z = lerp(self.z, self.hover_z + math.sin(self.time_acc*4.5)*10.0, min(1.0, dt*5.0))
            if self.burrow_watch_t > 6.0 and self.perch_cd <= 0 and random.random() < 0.03:
                self.state = "perch"; self.state_t = 2.6; self.burrow_watch_t = 0.0; self._update_visuals(dt, px, py); return
            if self.burrow_call_cd <= 0 and len(mini_wasps) < 4:
                self.burrow_call_cd = 4.6; play_snd(snd_vespa_swarm)
                for _ in range(2): a = random.uniform(0, 6.28); mini_wasps.append([self.x+math.cos(a)*46, self.y+math.sin(a)*46, a, 9.0, random.uniform(0,6.28), 0.0])
                if len(dust_clouds) >= 3: dust_clouds.pop(0)
                dust_clouds.append([px, py, 64.0, 4.2, (238,196,72)])
                spawn_float_text(self.x, self.y - 88, "BROOD CALL!", (252,196,72), 0.96, 44); self._update_visuals(dt, px, py); return
            if self.nectar_cd <= 0 and self.hp < self.max_hp * 0.92 and fireflies:
                self.nectar_fly = min(fireflies, key=lambda f: math.hypot(f.x-self.x, f.y-self.y))
                self.state = "nectar_dive"; spawn_float_text(self.x, self.y - 82, "FEEDING ON FLY!", (148,242,162), 0.92, 36); self._update_visuals(dt, px, py); return
            self._update_visuals(dt, px, py); return

        self.burrow_watch_t = 0.0
        if self.hover_lock_t <= 0:
            flank_a = norm_angle(head.angle + math.pi + self.strafe_dir * 0.92)
            rad = 245.0 if magma_evade else (200.0 if self.phase == 1 else 175.0)
            tx = clamp_x(px + math.cos(flank_a)*rad, 68); ty = clamp_y(py + math.sin(flank_a)*rad, 68)
            spd_k = 4.6 if self.phase >= 2 else 3.6
            self.x = lerp(self.x, tx, min(1.0, dt * spd_k)); self.y = lerp(self.y, ty, min(1.0, dt * spd_k))
        self.z = lerp(self.z, target_z + math.sin(self.time_acc*5.0)*12.0 - (16.0 if self.hover_lock_t > 0 else 0.0), min(1.0, dt*6.0))
        self.angle = norm_angle(self.angle + norm_angle(math.atan2(py - self.y, px - self.x) - self.angle)*min(1.0, dt*8.5))
        if random.random() < 0.03: play_snd(snd_vespa_buzz, 700)

        if self.phase >= 2 and self.barrage_cd <= 0:
            self.state = "barrage_wind"; self.state_t = 0.78; play_snd(snd_vespa_barrage)
            spawn_float_text(self.x, self.y - 92, "ROYAL BARRAGE!", UI_GOLD, 1.08, 44); self._update_visuals(dt, px, py); return
        if not magma_evade and self.strafe_atk_cd <= 0:
            self.state = "venom_strafe"; self.strafe_dur = 0.85 if self.phase >= 2 else 1.02; self.state_t = self.strafe_dur
            self.strafe_drop_n = 0; self.strafe_s = (self.x, self.y)
            ang_p = math.atan2(py - self.y, px - self.x)
            self.strafe_e = (clamp_x(px + math.cos(ang_p)*170, 62), clamp_y(py + math.sin(ang_p)*170, 62))
            play_snd(snd_vespa_strafe); spawn_float_text(self.x, self.y - 88, "VENOM STRAFE!", (148, 242, 134), 1.04, 42)
            self._update_visuals(dt, px, py); return
        if not magma_evade and self.dive_cd <= 0:
            self.state = "dive_wind"; self.state_t = 0.62 if self.phase >= 2 else 0.76
            self.dive_chain = 2 if self.phase >= 2 else 0; self.dive_tx, self.dive_ty = clamp_x(px + pvx*0.24, 56), clamp_y(py + pvy*0.24, 56)
            play_snd(snd_vespa_dive); spawn_float_text(self.x, self.y - 92, "TRIPLE DIVE!" if self.phase >= 2 else "DIVE STING!", (252,188,68), 1.04, 42); self._update_visuals(dt, px, py); return
        if self.rain_cd <= 0:
            self.rain_cd = (3.4 if magma_evade else 4.5) if self.phase >= 2 else (4.4 if magma_evade else 5.8)
            ltx, lty = clamp_x(px + pvx*0.30, 36), clamp_y(py + pvy*0.30, 36)
            if self.phase >= 2:
                la = math.atan2(lty - self.y, ltx - self.x) + 1.5708
                for k in range(-3, 4): enemy_projs.append(["stinger_drop", clamp_x(ltx+math.cos(la)*k*60, 30), clamp_y(lty+math.sin(la)*k*60, 30), 0.90 + abs(k)*0.08, 0.98, 22.0 * self.dmg_m])
                spawn_float_text(self.x, self.y - 88, "STINGER CARPET!", UI_GOLD, 1.02, 42)
            else:
                for k in range(3): enemy_projs.append(["stinger_drop", clamp_x(ltx+random.uniform(-110,110), 30), clamp_y(lty+random.uniform(-110,110), 30), 0.95, 0.95, 16.0 * self.dmg_m])
                spawn_float_text(self.x, self.y - 88, "STINGER RAIN!", UI_GOLD, 0.98, 38)
            play_snd(snd_sting)
        if self.phase >= 2 and self.swarm_cd <= 0 and len(mini_wasps) < 3:
            self.swarm_cd = 9.0
            for k in range(2): a = self.angle + (-0.8 if k == 0 else 0.8); mini_wasps.append([self.x+math.cos(a)*46, self.y+math.sin(a)*46, a, 8.5, random.uniform(0,6.28), 0.0])
            play_snd(snd_vespa_swarm); spawn_float_text(self.x, self.y - 88, "SWARM!", (248,158,64), 1.0, 38)
        self._update_visuals(dt, px, py)

    def draw_low(self, surf):
        S = self.VS; lx, ly = self.x * _SI, self.y * _SI; z = self.z * _SI; a = self.angle
        sh_sc = clamp(1.12 - self.z / 240.0, 0.50, 1.08); sh_dx, sh_dy = z * 0.34, z * 0.28 + 5.0
        if self.state == "dive_wind":
            tp = _pt(self.dive_tx, self.dive_ty); prog = 1.0 - clamp(self.state_t / 0.72, 0.0, 1.0)
            pygame.draw.circle(surf, (252,72,82) if int(prog*14)%2==0 else UI_GOLD, tp, _lr(102), 1)
            pygame.draw.circle(surf, UI_GOLD, tp, max(4, _lr(102*prog)), 1)
        elif self.state == "barrage_wind":
            prog = 1.0 - clamp(self.state_t / 0.78, 0.0, 1.0); bp = (int(lx), int(ly - z*0.65))
            pygame.draw.circle(surf, UI_GOLD, bp, int(38*(1.2 - prog*0.5)), 2)
        if self.z > 44.0 and self.stun_t <= 0 and self.state != "captured":
            by_tmp = ly - z * 0.65
            for k in range(5): pygame.draw.rect(surf, (244,196,52), (int(lx)-1, int(lerp(by_tmp+6, ly+4, k/5.0)), 1, 2))
            pygame.draw.circle(surf, (244,196,52), (int(lx), int(ly+4)), int(18*S*0.80), 1)

        # 1. Brza croppana RGB sjena na pola rezolucije (ZERO SRCALPHA!)
        self._sh_lo.fill(self._ck); gx, gy = (int(round(lx))//2)*2, (int(round(ly))//2)*2; sc_s = 0.5; hlo = 56.0
        def ts(wx, wy): return (wx + sh_dx - gx)*sc_s + hlo, (wy + sh_dy - gy)*sc_s + hlo
        sh_c = (10, 6, 12)
        for i, node in enumerate(self.ab_nodes):
            rx, ry = (4.6, 6.6, 7.0, 5.8, 3.6)[i]*S*sh_sc*sc_s, (3.8, 5.6, 6.0, 5.0, 3.0)[i]*S*sh_sc*sc_s
            px_s, py_s = ts(node[0], node[1]); draw_px_oval(self._sh_lo, sh_c, px_s, py_s, rx, ry, a, 8)
        px_s, py_s = ts(lx, ly); draw_px_oval(self._sh_lo, sh_c, px_s, py_s, 8.6*S*sh_sc*sc_s, 6.6*S*sh_sc*sc_s, a, 8)
        hx_w, hy_w = local_to_world(lx, ly, a, 12.2*S, 0.0)
        px_s, py_s = ts(hx_w, hy_w); draw_px_oval(self._sh_lo, sh_c, px_s, py_s, 6.0*S*sh_sc*sc_s, 6.8*S*sh_sc*sc_s, a, 8)
        stroke = math.sin(self.wing_ph); stroke2 = math.sin(self.wing_ph + 0.7); bx, by = proj25(lx, ly, z)

        # 2. Brzi croppani RGB buffer za krila (1 blit samo 164x164 umjesto cijelog ekrana!)
        self._wing_buf.fill(self._ck); hw_b = 82.0
        w_mem = (242, 212, 152) if self.phase == 1 else (252, 178, 118)
        w_vein = (112, 74, 34)
        for sd in (-1, 1):
            bw = local_to_world(lx, ly, a, 2.5*S, sd*4.2*S)
            fa = a + sd*(1.58 + stroke*0.46); fmx, fmy = bw[0]+math.cos(fa)*15.5*S, bw[1]+math.sin(fa)*15.5*S; ftx, fty = bw[0]+math.cos(fa)*29.0*S, bw[1]+math.sin(fa)*29.0*S
            pb, pm, pt = proj25(bw[0], bw[1], z+2.0), proj25(fmx, fmy, z+2.0+stroke*2.5), proj25(ftx, fty, z+2.0+stroke*4.2)
            draw_px_oval(self._wing_buf, w_mem, pm[0]-bx+hw_b, pm[1]-by+hw_b, 14.5*S, 4.4*S, fa, 8)
            draw_px_line(self._wing_buf, w_vein, (pb[0]-bx+hw_b, pb[1]-by+hw_b), (pt[0]-bx+hw_b, pt[1]-by+hw_b), 1)
            ha = a + sd*(2.12 + stroke2*0.36); hmx, hmy = bw[0]+math.cos(ha)*10.5*S, bw[1]+math.sin(ha)*10.5*S
            pmh = proj25(hmx, hmy, z+1.5+stroke2*2.2)
            draw_px_oval(self._wing_buf, w_mem, pmh[0]-bx+hw_b, pmh[1]-by+hw_b, 9.6*S, 3.0*S, ha, 8)
            sf_x, sf_y = ts(fmx, fmy); draw_px_oval(self._sh_lo, sh_c, sf_x, sf_y, 13.5*S*sh_sc*sc_s, 3.8*S*sh_sc*sc_s, fa, 6)
        pygame.transform.scale(self._sh_lo, (224, 224), self._sh_hi)
        surf.blit(self._sh_hi, (gx - 112, gy - 112))

        def draw_legs():
            curl = 1.0 if self.state in ("dive_wind", "dive_exec") else 0.0
            for sd in (-1, 1):
                for hlx, rlx, rly, dz in ((4.2,6.2,10.8,6.5),(0.2,-3.5,13.0,8.2),(-3.5,-12.0,12.0,9.8)):
                    hip = local_to_world(lx, ly, a, hlx*S, sd*3.8*S)
                    kx, ky = local_to_world(lx, ly, a, (hlx+(rlx-hlx)*0.55)*S+self.lag_x*0.5, sd*rly*0.72*S+self.lag_y*0.4)
                    fx, fy = local_to_world(lx, ly, a, (rlx+curl*4.2)*S+self.lag_x, sd*rly*(1.0-curl*0.25)*S+self.lag_y*0.7)
                    ph, pk, pf = proj25(hip[0],hip[1],z-1.5), proj25(kx,ky,z-dz*0.45), proj25(fx,fy,max(0.0,z-dz))
                    draw_px_line(surf,(16,10,10),ph,pk,4); draw_px_line(surf,(16,10,10),pk,pf,3)
                    draw_px_line(surf,(158,76,14),ph,pk,2); draw_px_line(surf,(224,128,24),pk,pf,1); safe_px(surf,pk[0],pk[1],(255,196,64))

        def draw_abdomen():
            radii = ((4.6,3.8),(6.6,5.6),(7.0,6.0),(5.8,5.0),(3.6,3.0))
            curl_d = -6.0 if self.state == "dive_exec" else 0.0
            for i in range(len(self.ab_nodes)-1, -1, -1):
                node = self.ab_nodes[i]; rx, ry = radii[i][0]*S, radii[i][1]*S; nz = z - 0.8 + curl_d*(i/4.0)
                ang_n = math.atan2(ly-node[1], lx-node[0]) if i==0 else math.atan2(self.ab_nodes[i-1][1]-node[1], self.ab_nodes[i-1][0]-node[0])
                p = proj25(node[0], node[1], nz); draw_px_oval(surf,(16,10,10),p[0],p[1],rx+1.2,ry+1.2,ang_n,10)
                if i % 2 == 0:
                    draw_px_oval(surf,(24,18,18),p[0],p[1],rx,ry,ang_n,10)
                    draw_px_oval(surf,(224,128,24) if self.phase==1 else (238,84,32),p[0],p[1]-0.4,rx*0.32,ry*0.86,ang_n,8)
                    draw_px_oval(surf,(88,68,60),p[0],p[1]-1.0,rx*0.42,ry*0.32,ang_n,6)
                else:
                    draw_px_oval(surf,(158,76,14) if self.phase==1 else (168,42,20),p[0],p[1],rx,ry,ang_n,10)
                    draw_px_oval(surf,(255,188,56) if self.phase==1 else (255,132,46),p[0],p[1]-0.5,rx*0.78,ry*0.72,ang_n,8)
                    safe_px(surf,p[0],p[1]-1.2,(255,232,140))
            tail, prev = self.ab_nodes[-1], self.ab_nodes[-2]; t_ang = math.atan2(tail[1]-prev[1], tail[0]-prev[0])
            t_len = (9.5 if self.state == "dive_exec" else 6.8)*S
            tp0, tp1 = proj25(tail[0],tail[1],z-0.8+curl_d), proj25(tail[0]+math.cos(t_ang)*t_len,tail[1]+math.sin(t_ang)*t_len,z-1.8+curl_d)
            draw_px_line(surf,(16,10,10),tp0,tp1,4); draw_px_line(surf,(218,210,198),tp0,tp1,2)
            safe_px(surf,tp1[0],tp1[1],(255,244,180) if int(self.time_acc*12)%2==0 else (255,88,32))

        def draw_thorax():
            draw_px_oval(surf,(16,10,10),bx,by,8.6*S,7.0*S,a,10); draw_px_oval(surf,(24,18,18),bx,by,7.5*S,6.0*S,a,10); draw_px_oval(surf,(48,36,34),bx,by-0.5,6.0*S,4.8*S,a,8)
            fx, fy = local_to_world(lx, ly, a, 5.2*S, 0.0); pf = proj25(fx, fy, z+0.8)
            c_hi = (255,248,224) if self.hit_flash > 0 else ((184,88,24) if self.phase==1 else (218,62,36))
            draw_px_oval(surf,c_hi,pf[0],pf[1]-0.4,3.2*S,4.2*S,a,8); draw_px_oval(surf,(88,68,60),bx,by-1.6,3.4*S,2.4*S,a,6)

        def draw_head():
            h_ang = a + self.head_angle_rel; hp = proj25(hx_w, hy_w, z+2.2)
            j_op = 2.0 if self.state in ("dive_wind","dive_exec","nectar_dive") else 0.3
            for sd in (-1, 1):
                jb = proj25(*local_to_world(hx_w,hy_w,h_ang,3.4*S,sd*(1.5+j_op*0.4)*S), z+1.2)
                jm = proj25(*local_to_world(hx_w,hy_w,h_ang,6.8*S,sd*(2.2+j_op)*S), z+0.8)
                jt = proj25(*local_to_world(hx_w,hy_w,h_ang,8.0*S,sd*(0.3+j_op*0.6)*S), z+0.6)
                draw_px_line(surf,(16,10,10),jb,jm,4); draw_px_line(surf,(16,10,10),jm,jt,3); draw_px_line(surf,(224,128,24),jb,jm,2); draw_px_line(surf,(228,220,206),jm,jt,1)
            draw_px_oval(surf,(16,10,10),hp[0],hp[1],6.4*S,7.2*S,h_ang,10)
            draw_px_oval(surf,(158,76,14) if self.phase==1 else (176,48,22),hp[0],hp[1],5.5*S,6.3*S,h_ang,10)
            c_skull = (255,248,224) if self.hit_flash > 0 else ((228,132,26) if self.phase==1 else (242,88,36))
            draw_px_oval(surf,c_skull,hp[0],hp[1]-0.4,4.7*S,5.5*S,h_ang,8); draw_px_oval(surf,(255,196,68),hp[0],hp[1]-1.0,3.0*S,3.8*S,h_ang,6)
            for ox_l, oy_l in ((0.4,-1.4),(1.4,0.0),(0.4,1.4)): op = proj25(*local_to_world(hx_w,hy_w,h_ang,ox_l*S,oy_l*S), z+3.0); safe_px(surf,op[0],op[1],(255,58,28))
            for sd in (-1, 1):
                ew = local_to_world(hx_w, hy_w, h_ang, 0.8*S, sd*5.2*S); ep = proj25(ew[0], ew[1], z+2.6)
                if game_settings["lighting"]:
                    gr = VESPA_EYE_GLOW.get_width() // 2; surf.blit(VESPA_EYE_GLOW, (int(ep[0])-gr, int(ep[1])-gr), special_flags=pygame.BLEND_RGB_ADD)
                draw_px_oval(surf,(16,10,10),ep[0],ep[1],3.3*S,2.5*S,h_ang+sd*0.25,8); draw_px_oval(surf,(38,10,10),ep[0],ep[1],2.4*S,1.8*S,h_ang+sd*0.25,6)
                safe_px(surf,ep[0],ep[1]-0.5,(255,58,28)); safe_px(surf,ep[0]-0.8,ep[1]-0.8,(255,232,196))
            for sd in (-1, 1):
                wig = math.sin(self.time_acc*14.0+sd*2.1)*0.14; ab = local_to_world(hx_w,hy_w,h_ang,3.2*S,sd*2.0*S)
                ma = h_ang+sd*0.50+wig; am = (ab[0]+math.cos(ma)*5.5*S, ab[1]+math.sin(ma)*5.5*S)
                ta = h_ang+sd*0.88+wig*1.5; at = (am[0]+math.cos(ta)*6.5*S, am[1]+math.sin(ta)*6.5*S)
                draw_px_line(surf,(24,18,18),proj25(*ab,z+2.8),proj25(*am,z+4.2),2); draw_px_line(surf,(224,128,24),proj25(*am,z+4.2),proj25(*at,z+5.2),1)

        draw_legs()
        wing_pos = (int(bx - hw_b), int(by - hw_b))
        if math.sin(a) < -0.25: draw_head(); draw_thorax(); surf.blit(self._wing_buf, wing_pos); draw_abdomen()
        else: draw_abdomen(); draw_thorax(); surf.blit(self._wing_buf, wing_pos); draw_head()
        if self.hit_flash > 0: pygame.draw.circle(surf, (255,250,232), (int(bx), int(by)), int(22*S), 2)
        if self.stun_t > 0:
            for k in range(3): sa = self.time_acc*6.0 + k*2.094; pygame.draw.rect(surf, UI_GOLD, (int(bx+math.cos(sa)*28)-2, int(by-28+math.sin(sa)*8)-2, 4, 4))
        if self.state != "captured":
            bw = 58; hbx, hby = int(bx) - bw//2, int(by) - int(32*S); pygame.draw.rect(surf,(30,22,16),(hbx,hby,bw,4))
            hr = clamp(self.hp/self.max_hp, 0.0, 1.0)
            if hr > 0: pygame.draw.rect(surf, self.spec["c_main"], (hbx+1, hby+1, max(1, int((bw-2)*hr)), 2))
            pygame.draw.rect(surf, UI_GOLD, (hbx, hby, bw, 4), 1)

# ==================== BOSS: EMPEROR MANTIS (3.00x = 2x VEĆA, RICOCHET GUARD, +2 MELEE, 60 FPS!) ====================
class EmperorMantis:
    MS = 3.00
    is_golden_queen = is_taragoliath = is_vespa = False; is_mantis = True
    def __init__(self, x, y):
        hp_m, dmg_m = get_mantis_vespa_mults(scorpion, is_vespa=False)
        self.spec = {"id":101,"name":"EMPEROR MANTIS","c_main":(102,224,118),"c_dark":(48,96,56),"c_glow":(168,248,148),"c_core":(244,255,232),"c_chassis":(32,18,22),"c_metal":(186,170,148),"c_spring":(198,26,40),"c_spark":(242,84,96),"scale_w":1.0}
        self.dmg_m = dmg_m; self.scale = self.MS; self.growth_factor = 1.0
        self.max_hp = self.hp = float(round(480.0 * hp_m)); self.phase = 1
        self.x, self.y, self.z = float(x), float(y), 140.0; self.angle = self.head_ang = math.pi * 0.5
        self.time_acc = self.stun_t = self.contact_cd = self.wing_ph = self.hit_flash = self.eat_timer = self.telegraph_timer = 0.0
        self.state = "fly_in"; self.state_t = 1.15; self.parry_cd = 6.2; self.guard_cd = 5.4; self.slash_cd = 3.4; self.flutter_cd = 5.8
        self.combo_cd = 4.0; self.combo_step = 0; self.scissors_cd = 6.4; self.scissors_stuck_t = 0.0
        self.slash_ang = self.angle; self.flut_s = self.flut_e = (x, y); self.flut_t = 0.0
        self.focus_buff = 0.0; self.snatch_cd = 4.0; self.feint_done = False; self.hit_pressure = self.slash_fx_t = 0.0
        self.slash_fx_mode = "x"
        self.burrow_stalk_t = 0.0; self.last_seen_pos = None; self.stalk_freeze_t = 0.0; self.stalk_freeze_cd = 5.0
        self.backstep_t = 0.0; self.wing_threat_t = 0.0; self.prev_x, self.prev_y = self.x, self.y

        S = self.MS; lx, ly = self.x * _SI, self.y * _SI; self.ab_nodes = []
        for d in (4.6, 4.9, 4.9, 4.4, 4.0):
            lx -= math.cos(self.angle)*d*S; ly -= math.sin(self.angle)*d*S; self.ab_nodes.append([lx, ly])
        self.walk_legs = [
            {"sd":-1,"grp":0,"hx":2.0*S,"hy":-3.2*S,"rx":6.5*S,"ry":-19.0*S,"l1":13.0*S,"l2":14.5*S,"fx":0.,"fy":0.,"fz":0.,"st":False,"t":0.,"sx":0.,"sy":0.,"tx":0.,"ty":0.},
            {"sd": 1,"grp":0,"hx":-3.0*S,"hy":3.4*S,"rx":-14.0*S,"ry":17.5*S,"l1":14.5*S,"l2":16.0*S,"fx":0.,"fy":0.,"fz":0.,"st":False,"t":0.,"sx":0.,"sy":0.,"tx":0.,"ty":0.},
            {"sd": 1,"grp":1,"hx":2.0*S,"hy":3.2*S,"rx":6.5*S,"ry":19.0*S,"l1":13.0*S,"l2":14.5*S,"fx":0.,"fy":0.,"fz":0.,"st":False,"t":0.,"sx":0.,"sy":0.,"tx":0.,"ty":0.},
            {"sd":-1,"grp":1,"hx":-3.0*S,"hy":-3.4*S,"rx":-14.0*S,"ry":-17.5*S,"l1":14.5*S,"l2":16.0*S,"fx":0.,"fy":0.,"fz":0.,"st":False,"t":0.,"sx":0.,"sy":0.,"tx":0.,"ty":0.},
        ]
        # Mali izrezani RGB buffer za sjenu (pola rezolucije = 60 FPS & hladan mobitel!)
        self._ck = (1, 0, 1)
        self._sh_lo = pygame.Surface((164, 164)).convert(); self._sh_lo.set_colorkey(self._ck)
        self._sh_hi = pygame.Surface((328, 328)).convert(); self._sh_hi.set_colorkey(self._ck); self._sh_hi.set_alpha(124)
        self._snap_walk_legs(); play_snd(snd_mantis_flutter); play_snd(snd_sp_hiss)

    def _snap_walk_legs(self):
        lx, ly = self.x * _SI, self.y * _SI
        for lg in self.walk_legs: fx, fy = local_to_world(lx, ly, self.angle, lg["rx"], lg["ry"]); lg["fx"], lg["fy"], lg["fz"], lg["st"] = fx, fy, 0.0, False

    def get_hit_circles(self, air_ok=False):
        if self.state in ("fly_in", "captured") or (self.state == "flutter_dash" and self.z > 24 and not air_ok): return ()
        ck, sk = math.cos(self.angle), math.sin(self.angle)
        return ((self.x, self.y, 72.0), (self.x - ck*86.0, self.y - sk*86.0, 58.0), (self.x + ck*70.0, self.y + sk*70.0, 48.0))

    def _check_p2(self):
        if self.phase == 1 and self.hp <= self.max_hp * 0.50:
            self.phase = 2; self.spec["c_main"] = (232, 74, 86); self.wing_threat_t = 1.6
            play_snd(snd_roar); play_snd(snd_sp_hiss); add_shake(22); haptic(260, 245)
            shockwaves.append([self.x, self.y, 10, 310, (238, 68, 78)])
            spawn_float_text(self.x, self.y - 96, "PHASE 2: BLOOD MANTIS!", (248, 86, 94), 1.18, 68)

    def _check_defeat(self):
        if self.hp <= 0 and self.state != "captured":
            self.hp = 0.0; self.z = 0.0; self.state = "captured"; self.telegraph_timer = 0.0
            clear_boss_side_effects(); scorpion.trigger_boss_feast(self)

    def _ricochet_fx(self, power=1.0):
        """Crossed Guard: pravi RICOCHET! Odbija škorpiona unatrag + povratna šteta (jasno različito od Parryja!)."""
        play_snd(snd_ricochet); add_shake(14); haptic(190, 240, low=0.55, high=0.95)
        h = scorpion.segments[0]; dx, dy = h.x - self.x, h.y - self.y; d = max(1.0, math.hypot(dx, dy))
        push = 68.0 * power
        scorpion.nudge_head((dx/d) * push, (dy/d) * push)
        ix, iy = self.x + (dx/d)*56.0, self.y + (dy/d)*56.0
        emit_particles(ix, iy, (236, 246, 255), 18, 1.45)
        shockwaves.append([ix, iy, 6.0, 96.0, (212, 234, 255)])
        rdmg = round(14.0 * power * self.dmg_m)
        scorpion.take_damage(rdmg, True, "MANTIS RICOCHET")
        spawn_float_text(self.x, self.y - 92, f"RICOCHET! -{int(rdmg)}", (212, 238, 255), 1.08, 40)

    def take_stinger_hit(self, dmg):
        if self.state == "captured": return
        if self.state == "crossed_guard": self._ricochet_fx(1.0); return
        self.hit_pressure += 1.0
        if self.state == "parry":
            play_snd(snd_parry); add_shake(16); emit_particles(self.x+math.cos(self.angle)*62, self.y+math.sin(self.angle)*62, (254,248,186), 16, 1.3)
            spawn_float_text(self.x, self.y - 92, "PARRIED! COUNTER!", UI_GOLD, 1.08, 44)
            scorpion.take_damage((34.0 if self.phase >= 2 else 26.0)*self.dmg_m*(1.4 if self.focus_buff>0 else 1.0), True, "MANTIS PARRY")
            self.focus_buff = 0.0; self.state = "stalk"; self.parry_cd = 6.5; return
        self.hp = max(0.0, self.hp - dmg); self.hit_flash = 0.09; emit_particles(self.x, self.y, self.spec["c_main"], 8, 0.9)
        spawn_float_text(self.x, self.y - 78, f"-{int(dmg)}", UI_GOLD, 0.9, 30); self._check_p2(); self._check_defeat()
        if self.hp > 0 and self.hit_pressure >= 2.0 and self.parry_cd <= 2.2:
            self.hit_pressure = 0.0; self.state = "parry"; self.state_t = 1.9; play_snd(snd_parry)
            spawn_float_text(self.x, self.y - 92, "REFLEX PARRY!", UI_GOLD, 0.94, 34)

    def take_slam_hit(self, is_magma=False, dmg_mult=1.0):
        if self.state == "captured": return
        if self.state == "crossed_guard": self._ricochet_fx(1.25); return
        dmg = int(round((20 if is_magma else 14) * dmg_mult)); self.hit_flash = 0.12
        if self.state == "parry":
            dmg += 14; self.state = "stalk"; self.stun_t = 2.5; play_snd(snd_crack); add_shake(24)
            spawn_float_text(self.x, self.y - 94, f"GUARD BROKEN! -{dmg}", UI_GOLD, 1.15, 56)
        else: self.stun_t = max(self.stun_t, 1.1); spawn_float_text(self.x, self.y - 84, f"-{dmg} STUN!", (248,186,86), 1.0, 42)
        self.hp = max(0.0, self.hp - dmg); emit_particles(self.x, self.y, self.spec["c_main"], 16, 1.2); self._check_p2(); self._check_defeat()

    def take_leap_hit(self, is_magma=False, dmg_mult=1.0):
        if self.state == "captured": return
        if self.state == "crossed_guard": self._ricochet_fx(1.45); return
        dmg = int(round((34 if is_magma else 26) * dmg_mult)); self.hit_flash = 0.14
        if self.state == "parry": dmg += 16; self.state = "stalk"; self.stun_t = 2.6; spawn_float_text(self.x, self.y - 96, f"SHATTER PARRY! -{dmg}", (248,86,98), 1.15, 56)
        else: self.stun_t = max(self.stun_t, 1.5); spawn_float_text(self.x, self.y - 88, f"AMBUSH! -{dmg}", (248,86,98), 1.1, 48)
        self.hp = max(0.0, self.hp - dmg); emit_particles(self.x, self.y, self.spec["c_main"], 20, 1.3); self._check_p2(); self._check_defeat()

    def _update_visuals(self, dt):
        S = self.MS; lx, ly = self.x * _SI, self.y * _SI
        vx = (self.x - self.prev_x)*_SI / max(0.001, dt); vy = (self.y - self.prev_y)*_SI / max(0.001, dt)
        self.prev_x, self.prev_y = self.x, self.y; spd = math.hypot(vx, vy); ca, sa = math.cos(self.angle), math.sin(self.angle)
        cur_x, cur_y = lx - ca*2.5*S, ly - sa*2.5*S; t_ang = self.angle + math.pi
        dists = (4.6*S, 4.9*S, 4.9*S, 4.4*S, 4.0*S); sway = math.sin(self.time_acc * 2.8) * 0.05
        for i, node in enumerate(self.ab_nodes):
            sd = dists[i]; ix = cur_x + math.cos(t_ang + sway*(i+1)*0.35)*sd; iy = cur_y + math.sin(t_ang + sway*(i+1)*0.35)*sd
            node[0] = lerp(node[0], ix, min(1.0, dt*13.0)); node[1] = lerp(node[1], iy, min(1.0, dt*13.0))
            dx, dy = node[0] - cur_x, node[1] - cur_y; d = math.hypot(dx, dy) + 1e-5
            node[0], node[1] = cur_x + (dx/d)*sd, cur_y + (dy/d)*sd; t_ang = math.atan2(dy, dx); cur_x, cur_y = node[0], node[1]
        if self.state in ("fly_in", "flutter_dash", "captured"):
            if self.state != "captured": self._snap_walk_legs()
            return
        lead = 0.12 if spd > 6.0 else 0.0
        g_step = {0: any(l["st"] for l in self.walk_legs if l["grp"]==0), 1: any(l["st"] for l in self.walk_legs if l["grp"]==1)}
        cands = []
        for lg in self.walk_legs:
            rx, ry = local_to_world(lx, ly, self.angle, lg["rx"], lg["ry"]); ix, iy = rx + vx*lead, ry + vy*lead
            if not lg["st"]:
                err = math.hypot(lg["fx"] - ix, lg["fy"] - iy)
                if err > 8.0 * S: cands.append((err, lg, ix, iy))
        cands.sort(key=lambda it: it[0], reverse=True)
        for err, lg, ix, iy in cands:
            if not g_step[1 - lg["grp"]] or err > 16.0 * S:
                lg["st"], lg["t"], lg["sx"], lg["sy"], lg["tx"], lg["ty"] = True, 0.0, lg["fx"], lg["fy"], ix, iy; g_step[lg["grp"]] = True
        dur = clamp(0.16 - spd*0.0006, 0.09, 0.16)
        for lg in self.walk_legs:
            if not lg["st"]: lg["fz"] = 0.0; continue
            rx, ry = local_to_world(lx, ly, self.angle, lg["rx"], lg["ry"])
            lg["tx"] = lerp(lg["tx"], rx + vx*lead, min(1.0, dt*8.0)); lg["ty"] = lerp(lg["ty"], ry + vy*lead, min(1.0, dt*8.0))
            lg["t"] += dt / dur
            if lg["t"] >= 1.0: lg["fx"], lg["fy"], lg["fz"], lg["st"] = lg["tx"], lg["ty"], 0.0, False
            else: u = smoothstep(lg["t"]); lg["fx"], lg["fy"] = lerp(lg["sx"], lg["tx"], u), lerp(lg["sy"], lg["ty"], u); lg["fz"] = math.sin(lg["t"]*math.pi)*5.8*S

    def update(self, px, py, ants_list, player, dt60=1.0):
        dt = max(0.001, min(0.05, dt60 / 60.0))
        if self.state == "captured" or self.hp <= 0: self.z = 0.0; self._update_visuals(dt); return
        self.time_acc += dt
        self.wing_ph += dt * (48.0 if (self.state in ("fly_in","flutter_dash") or self.phase >= 2 or self.wing_threat_t > 0) else 0.0)
        self.hit_pressure = max(0.0, self.hit_pressure - dt * 0.45)
        for attr in ("contact_cd","parry_cd","guard_cd","slash_cd","flutter_cd","stun_t","snatch_cd","hit_flash","slash_fx_t","stalk_freeze_t","stalk_freeze_cd","backstep_t","wing_threat_t","combo_cd","scissors_cd"):
            v = getattr(self, attr)
            if v > 0: setattr(self, attr, max(0.0, v - dt))
        self.telegraph_timer = 15.0 if self.state in ("slash_wind", "parry", "ground_cleave", "combo_wind", "scissors_wind") else 0.0
        self.head_ang = norm_angle(self.head_ang + norm_angle(math.atan2(py - self.y, px - self.x) - self.head_ang) * min(1.0, dt * 12.0))
        if self.stun_t > 0: self._update_visuals(dt); return

        if self.state == "fly_in":
            self.state_t -= dt; u = clamp(self.state_t / 1.15, 0.0, 1.0); self.z = 140.0 * (u * u)
            if self.state_t <= 0:
                self.z = 0.0; self.state = "stalk"; play_snd(snd_slam); add_shake(22); emit_particles(self.x, self.y, (142,120,88), 26, 1.4)
                spawn_float_text(self.x, self.y - 96, "EMPEROR MANTIS!", self.spec["c_main"], 1.24, 65)
            self._update_visuals(dt); return
        if self.state == "crossed_guard":
            self.state_t -= dt; self.angle = norm_angle(self.angle + norm_angle(math.atan2(py-self.y, px-self.x) - self.angle)*min(1.0, dt*5.0))
            if player.is_magma and math.hypot(px - self.x, py - self.y) < 220.0:
                ba = math.atan2(self.y - py, self.x - px); self.x = clamp_x(self.x + math.cos(ba)*95*dt, 76); self.y = clamp_y(self.y + math.sin(ba)*95*dt, 76)
            if self.state_t <= 0:
                self.guard_cd = 6.2 if self.phase >= 2 else 8.6
                if self.phase >= 2 and not player.is_magma:
                    self.slash_ang = math.atan2(py - self.y, px - self.x); self.feint_done = False; self.state = "slash_wind"; self.state_t = 0.42; play_snd(snd_mantis_snik)
                else: self.state = "stalk"
            self._update_visuals(dt); return
        if self.state == "parry":
            self.state_t -= dt; self.angle = norm_angle(self.angle + norm_angle(math.atan2(py-self.y, px-self.x) - self.angle)*min(1.0, dt*7.5))
            if self.state_t <= 0: self.state = "stalk"; self.parry_cd = 6.5 if self.phase >= 2 else 8.5
            self._update_visuals(dt); return

        # NOVI MELEE NAPAD 1: SCYTHE COMBO (Faza 1 i 2) — lijevi pa desni zamah srpovima!
        if self.state == "combo_wind":
            self.state_t -= dt; self.angle = norm_angle(self.angle + norm_angle(math.atan2(py-self.y, px-self.x) - self.angle)*min(1.0, dt*9.0))
            self.slash_ang = self.angle
            if self.state_t <= 0:
                play_snd(snd_mantis_snik); add_shake(10); self.slash_fx_t = 0.20; self.slash_fx_mode = "L" if self.combo_step == 0 else "R"
                self.x = clamp_x(self.x + math.cos(self.angle)*42.0, 72); self.y = clamp_y(self.y + math.sin(self.angle)*42.0, 72)
                sx, sy = self.x + math.cos(self.angle)*120.0, self.y + math.sin(self.angle)*120.0
                emit_particles(sx, sy, (248, 224, 168) if self.phase == 1 else (248, 86, 94), 12, 1.15)
                dmg = (20.0 if self.phase >= 2 else 16.0) * self.dmg_m
                if not player.is_burrowed and player.hits_circle(sx, sy, 118): player.take_damage(dmg, True, "SCYTHE COMBO")
                if self.combo_step == 0:
                    self.combo_step = 1; self.state_t = 0.28 if self.phase >= 2 else 0.36
                else:
                    self.combo_step = 0; self.state = "combo_recover"; self.state_t = 0.55; self.combo_cd = 4.6 if self.phase >= 2 else 6.4
            self._update_visuals(dt); return
        if self.state == "combo_recover":
            self.state_t -= dt
            if self.state_t <= 0: self.state = "stalk"
            self._update_visuals(dt); return

        # NOVI MELEE NAPAD 2: REAPER SCISSORS (Faza 2 Blood Mantis) — V-najava, juriš i zaklapanje škara!
        if self.state == "scissors_wind":
            self.state_t -= dt; self.slash_ang = norm_angle(self.slash_ang + norm_angle(math.atan2(py-self.y, px-self.x) - self.slash_ang)*min(1.0, dt*6.0)); self.angle = self.slash_ang
            if self.state_t <= 0:
                play_snd(snd_scissors); add_shake(20); haptic(240, 245); self.slash_fx_t = 0.26; self.slash_fx_mode = "scissors"
                self.x = clamp_x(self.x + math.cos(self.slash_ang)*96.0, 72); self.y = clamp_y(self.y + math.sin(self.slash_ang)*96.0, 72)
                sx, sy = self.x + math.cos(self.slash_ang)*132.0, self.y + math.sin(self.slash_ang)*132.0
                emit_particles(sx, sy, (255, 68, 78), 22, 1.45); shockwaves.append([sx, sy, 8.0, 128.0, (248, 56, 72)])
                hit = (not player.is_burrowed and player.hits_circle(sx, sy, 118))
                if hit:
                    player.take_damage(32.0 * self.dmg_m, True, "REAPER SCISSORS")
                    player.nudge_head(math.cos(self.slash_ang)*52.0, math.sin(self.slash_ang)*52.0)
                    self.state = "stalk"; self.scissors_cd = 6.8
                else:
                    # Promašaj -> srpovi zabijeni u pijesak (0.9s prozor za kaznu!)
                    self.state = "scissors_stuck"; self.state_t = 0.90; self.scissors_cd = 7.4
                    spawn_float_text(self.x, self.y - 92, "STUCK! PUNISH!", UI_GOLD, 1.04, 42)
            self._update_visuals(dt); return
        if self.state == "scissors_stuck":
            self.state_t -= dt
            if self.state_t <= 0: self.state = "stalk"
            self._update_visuals(dt); return

        if self.state == "ground_cleave":
            self.state_t -= dt; self.angle = norm_angle(self.angle + norm_angle(math.atan2(py-self.y, px-self.x) - self.angle)*min(1.0, dt*8.0))
            if self.state_t <= 0:
                play_snd(snd_mantis_snik); play_snd(snd_burrow); add_shake(18); haptic(220, 240); self.slash_fx_t = 0.24; self.slash_fx_mode = "x"; self.slash_ang = self.angle
                sx, sy = self.x + math.cos(self.angle)*115, self.y + math.sin(self.angle)*115
                emit_particles(sx, sy, (148,124,96), 24, 1.5); shockwaves.append([sx, sy, 8.0, 155.0, (242,72,82)])
                if player.is_burrowed and math.hypot(px - sx, py - sy) < 138.0:
                    player.unburrow(); player.take_damage(26.0 * self.dmg_m, True, "GROUND CLEAVE")
                    spawn_float_text(px, py - 46, "CLEAVED OUT!", (248, 86, 94), 1.12, 48)
                self.burrow_stalk_t = 0.0; self.state = "stalk"
            self._update_visuals(dt); return
        if self.state == "slash_wind":
            self.state_t -= dt; self.slash_ang = norm_angle(self.slash_ang + norm_angle(math.atan2(py-self.y, px-self.x) - self.slash_ang)*min(1.0, dt*6.5)); self.angle = self.slash_ang
            if self.phase >= 2 and not self.feint_done and self.state_t < 0.28:
                self.feint_done = True; cross = (player.vx_l*math.sin(self.slash_ang) - player.vy_l*math.cos(self.slash_ang))
                side_a = self.slash_ang + (-1.57 if cross >= 0 else 1.57)
                self.x = clamp_x(self.x + math.cos(side_a)*78, 72); self.y = clamp_y(self.y + math.sin(side_a)*78, 72)
                self.slash_ang = math.atan2(py - self.y, px - self.x); emit_particles(self.x, self.y, (248,96,104), 10, 1.0); play_snd(snd_mantis_flutter); self._snap_walk_legs()
            if self.state_t <= 0:
                self.state = "slash_exec"; self.state_t = 0.24; self.slash_fx_t = 0.22; self.slash_fx_mode = "x"; play_snd(snd_mantis_snik); add_shake(14)
                sx, sy = self.x + math.cos(self.slash_ang)*126, self.y + math.sin(self.slash_ang)*126
                emit_particles(sx, sy, (254,242,172) if self.phase==1 else (248,72,82), 16, 1.3)
                dmg = (34.0 if self.phase >= 2 else 26.0)*self.dmg_m*(1.40 if self.focus_buff > 0 else 1.0); self.focus_buff = 0.0
                if not player.is_burrowed and player.hits_circle(sx, sy, 126): player.take_damage(dmg, True, "CROSS-SLASH")
            self._update_visuals(dt); return
        if self.state == "slash_exec":
            self.state_t -= dt; self.x = clamp_x(self.x + math.cos(self.slash_ang)*340*dt, 68); self.y = clamp_y(self.y + math.sin(self.slash_ang)*340*dt, 68)
            if self.state_t <= 0: self.state = "stalk"; self.backstep_t = 0.26; self.slash_cd = (2.4 if self.hp < self.max_hp*0.25 else 3.2) if self.phase >= 2 else 4.4
            self._update_visuals(dt); return
        if self.state == "flutter_dash":
            self.flut_t = min(1.0, self.flut_t + dt / 0.50); ez = self.flut_t*(2.0 - self.flut_t)
            self.x = lerp(self.flut_s[0], self.flut_e[0], ez); self.y = lerp(self.flut_s[1], self.flut_e[1], ez); self.z = math.sin(self.flut_t*math.pi)*82.0
            if self.phase >= 2 and 0.46 < self.flut_t < 0.54:
                ba = math.atan2(py - self.y, px - self.x); enemy_projs.append(["blade", self.x, self.y, math.cos(ba)*430.0, math.sin(ba)*430.0, 1.8, 24.0 * self.dmg_m]); play_snd(snd_mantis_snik)
            if self.flut_t >= 1.0:
                self.z = 0.0; play_snd(snd_step); emit_particles(self.x, self.y, (132,112,86), 14, 1.0)
                self.angle = math.atan2(py - self.y, px - self.x); self.slash_ang = self.angle; self.feint_done = False
                self.state = "slash_wind"; self.state_t = 0.36 if self.phase >= 2 else 0.48; self.flutter_cd = 5.4 if self.phase >= 2 else 7.6; self._snap_walk_legs()
            self._update_visuals(dt); return

        if player.is_burrowed:
            self.burrow_stalk_t += dt
            if self.focus_buff <= 0:
                self.focus_buff = 1.0; play_snd(snd_mantis_cross); spawn_float_text(self.x, self.y - 96, "FOCUS +40% DMG!", UI_GOLD, 0.98, 48)
            if self.snatch_cd <= 0:
                prey = [a for a in ants_list if a.is_visible() and math.hypot(a.x - self.x, a.y - self.y) < 220]
                if prey:
                    tgt = min(prey, key=lambda a: math.hypot(a.x-self.x, a.y-self.y))
                    self.snatch_cd = 3.8; self.hp = min(self.max_hp, self.hp + 24.0); self.flutter_cd = 0.0
                    emit_particles(tgt.x, tgt.y, tgt.blood_col, 10, 0.9); play_snd(snd_catch)
                    spawn_float_text(self.x, self.y - 82, "SNATCH +24 HP!", (148,242,162), 0.90, 36); tgt.respawn()
            if self.last_seen_pos is not None:
                dx_s, dy_s = self.last_seen_pos[0] - self.x, self.last_seen_pos[1] - self.y; ds = math.hypot(dx_s, dy_s)
                if ds > 105.0:
                    self.angle = norm_angle(self.angle + norm_angle(math.atan2(dy_s, dx_s) - self.angle)*min(1.0, dt*4.5))
                    self.x = clamp_x(self.x + math.cos(self.angle)*74.0*dt, 76); self.y = clamp_y(self.y + math.sin(self.angle)*74.0*dt, 76)
                elif self.burrow_stalk_t > 5.5 and math.hypot(px - self.x, py - self.y) < 175.0:
                    self.state = "ground_cleave"; self.state_t = 0.62; play_snd(snd_charge)
                    spawn_float_text(self.x, self.y - 96, "GROUND CLEAVE!", (248, 86, 94), 1.02, 40)
            self._update_visuals(dt); return

        self.burrow_stalk_t = 0.0; self.last_seen_pos = (px, py); dp = math.hypot(px - self.x, py - self.y)
        if self.backstep_t > 0:
            ba = math.atan2(self.y - py, self.x - px); self.x = clamp_x(self.x + math.cos(ba)*195*dt, 76); self.y = clamp_y(self.y + math.sin(ba)*195*dt, 76)
            self._update_visuals(dt); return
        if self.stalk_freeze_t > 0 and dp > 145.0:
            self.angle = norm_angle(self.angle + norm_angle(math.atan2(py-self.y, px-self.x) - self.angle)*min(1.0, dt*8.0))
            self._update_visuals(dt); return
        if 175.0 < dp < 290.0 and self.stalk_freeze_cd <= 0 and not player.is_magma:
            self.stalk_freeze_t = random.uniform(0.45, 0.85); self.stalk_freeze_cd = random.uniform(5.5, 9.0); self._update_visuals(dt); return

        if player.is_magma and self.guard_cd <= 2.5 and dp < 250:
            self.state = "crossed_guard"; self.state_t = 2.35; play_snd(snd_mantis_cross)
            spawn_float_text(self.x, self.y - 96, "RICOCHET GUARD!", (212,238,255), 0.98, 44); self._update_visuals(dt); return
        if self.guard_cd <= 0 and dp < 250:
            self.state = "crossed_guard"; self.state_t = 2.15 if self.phase == 1 else 2.35
            play_snd(snd_mantis_cross); spawn_float_text(self.x, self.y - 96, "RICOCHET GUARD!", (212,238,255), 0.98, 44); self._update_visuals(dt); return
        if self.parry_cd <= 0 and dp < 210:
            self.state = "parry"; self.state_t = 2.0; play_snd(snd_parry); spawn_float_text(self.x, self.y - 96, "BLADE PARRY! SLAM!", UI_GOLD, 0.98, 46); self._update_visuals(dt); return
        if self.phase >= 2 and self.scissors_cd <= 0 and 120 < dp < 290:
            self.state = "scissors_wind"; self.state_t = 0.68; self.slash_ang = math.atan2(py - self.y, px - self.x); play_snd(snd_charge)
            spawn_float_text(self.x, self.y - 98, "REAPER SCISSORS!", (255, 68, 78), 1.08, 42); self._update_visuals(dt); return
        if self.combo_cd <= 0 and dp < 225:
            self.state = "combo_wind"; self.combo_step = 0; self.state_t = 0.42 if self.phase >= 2 else 0.50; play_snd(snd_charge)
            spawn_float_text(self.x, self.y - 94, "SCYTHE COMBO!", (248, 198, 92), 1.02, 38); self._update_visuals(dt); return
        if self.flutter_cd <= 0 and 155 < dp < 460:
            ang = math.atan2(py - self.y, px - self.x)
            self.flut_s = (self.x, self.y); self.flut_e = (clamp_x(px + math.cos(ang)*145, 76), clamp_y(py + math.sin(ang)*145, 76))
            self.flut_t = 0.0; self.state = "flutter_dash"; self.angle = ang; play_snd(snd_mantis_flutter)
            spawn_float_text(self.x, self.y - 92, "WING BURST!", self.spec["c_main"], 0.96, 36); self._update_visuals(dt); return
        if self.slash_cd <= 0 and dp < 225:
            self.state = "slash_wind"; self.feint_done = False; self.state_t = 0.56 if self.phase >= 2 else 0.62
            self.slash_ang = math.atan2(py - self.y, px - self.x); play_snd(snd_charge)
            spawn_float_text(self.x, self.y - 92, "FEINT X-SLASH!" if self.phase >= 2 else "CROSS-SLASH!", (248, 86, 94), 1.0, 38); self._update_visuals(dt); return

        ta = math.atan2(py - self.y, px - self.x); self.angle = norm_angle(self.angle + norm_angle(ta - self.angle)*min(1.0, dt*6.5))
        if dp < 120: self.x = clamp_x(self.x - math.cos(self.angle)*140.0*dt, 76); self.y = clamp_y(self.y - math.sin(self.angle)*140.0*dt, 76)
        elif dp > 165:
            spd = (188.0 if self.phase >= 2 else 146.0) * (0.62 + 0.38*abs(math.sin(self.time_acc*3.8)))
            self.x = clamp_x(self.x + math.cos(self.angle)*spd*dt, 76); self.y = clamp_y(self.y + math.sin(self.angle)*spd*dt, 76)
        if self.contact_cd <= 0 and player.hits_circles(self.get_hit_circles()):
            self.contact_cd = 1.0; player.take_damage((20.0 if self.phase >= 2 else 15.0) * self.dmg_m, True, "EMPEROR MANTIS")
        self._update_visuals(dt)

    def draw_low(self, surf):
        S = self.MS; a = self.angle; ck, sk = math.cos(a), math.sin(a)
        sway_lat = math.sin(self.time_acc * 2.4) * (3.6 if self.state == "stalk" else 0.4)
        lx, ly = self.x*_SI - sk*sway_lat, self.y*_SI + ck*sway_lat
        base_z = (2.0 if self.state == "captured" else (self.z*_SI + 9.5*(S*0.72) + math.sin(self.time_acc*3.0)*0.6))
        sh_dx, sh_dy = 0.42, 0.32
        c_out = (72,46,52) if self.phase == 1 else (96,36,44)
        c_ch_d = (254,248,224) if self.hit_flash > 0 else ((32,18,22) if self.phase == 1 else (52,16,22))
        c_ch_m = (254,248,224) if self.hit_flash > 0 else ((62,34,40) if self.phase == 1 else (98,26,34))
        c_bone_d, c_bone_m, c_bone_h = (128,110,96), (186,170,148), (236,226,206)
        c_blood = (198,26,40) if self.phase == 1 else (255,52,66); c_blood_hi = (255,56,70)

        # Telegraphs za sve napade (X-Slash, Reaper Scissors V, Scythe Combo)
        if self.state == "slash_wind":
            sx, sy = _pt(self.x + math.cos(self.slash_ang)*126, self.y + math.sin(self.slash_ang)*126)
            col = (252,72,82) if int(self.time_acc*16)%2==0 else (186,44,54)
            pygame.draw.circle(surf, col, (sx, sy), _lr(122), 1)
            pygame.draw.line(surf, col, (sx-22,sy-22), (sx+22,sy+22), 2); pygame.draw.line(surf, col, (sx+22,sy-22), (sx-22,sy+22), 2)
        elif self.state == "scissors_wind":
            p0 = _pt(self.x, self.y); col = (255, 56, 70) if int(self.time_acc*18)%2==0 else (176, 36, 48)
            for off in (-0.42, 0.42):
                aa = self.slash_ang + off; p1 = _pt(self.x + math.cos(aa)*210, self.y + math.sin(aa)*210)
                pygame.draw.line(surf, col, p0, p1, 2)
        if self.slash_fx_t > 0:
            sx, sy = _pt(self.x + math.cos(self.slash_ang)*104, self.y + math.sin(self.slash_ang)*104); sr = int(52 * (self.slash_fx_t / 0.24))
            if self.slash_fx_mode == "L": pygame.draw.line(surf,(255,244,230),(sx-sr,sy-sr),(sx+sr,sy+sr),5); pygame.draw.line(surf,c_blood_hi,(sx-sr,sy-sr),(sx+sr,sy+sr),2)
            elif self.slash_fx_mode == "R": pygame.draw.line(surf,(255,244,230),(sx+sr,sy-sr),(sx-sr,sy+sr),5); pygame.draw.line(surf,c_blood_hi,(sx+sr,sy-sr),(sx-sr,sy+sr),2)
            else:
                pygame.draw.line(surf,(255,244,230),(sx-sr,sy-sr),(sx+sr,sy+sr),6); pygame.draw.line(surf,c_blood_hi,(sx-sr,sy-sr),(sx+sr,sy+sr),2)
                pygame.draw.line(surf,(255,244,230),(sx+sr,sy-sr),(sx-sr,sy+sr),6); pygame.draw.line(surf,c_blood_hi,(sx+sr,sy-sr),(sx-sr,sy+sr),2)

        # 1. Brza croppana RGB sjena (pola rezolucije — ZERO full-screen SRCALPHA!)
        self._sh_lo.fill(self._ck); c_sh = (10, 6, 12); gx, gy = (int(round(lx))//2)*2, (int(round(ly))//2)*2; sc_s = 0.5; hlo = 82.0
        def ts(wx, wy, wz=0.0): return (wx + wz*sh_dx - gx)*sc_s + hlo, (wy + wz*sh_dy - gy)*sc_s + hlo

        leg_items = []
        for lg in self.walk_legs:
            hx, hy = local_to_world(lx, ly, a, lg["hx"], lg["hy"]); hip = (hx, hy, base_z - 0.6)
            foot = (lg["fx"], lg["fy"], self.z*_SI + lg["fz"])
            ox, oy = local_to_world(0.0, 0.0, a, -0.18 if lg["rx"] < 0 else 0.18, lg["sd"]); ol = math.hypot(ox, oy) + 1e-5
            knee = solve_knee_3d(hip, foot, lg["l1"], lg["l2"], ox/ol, oy/ol)
            draw_px_line(self._sh_lo, c_sh, ts(*hip), ts(*knee), 3); draw_px_line(self._sh_lo, c_sh, ts(*knee), ts(*foot), 2)
            leg_items.append((lg, hip, knee, foot))

        fore_items = []; grooming = (self.state == "stalk" and self.burrow_stalk_t > 0.5)
        for sd in (-1, 1):
            if self.state == "captured":
                s_lx, s_ly, s_z, c_lx, c_ly, c_z, f_lx, f_ly, f_z, t_lx, t_ly, t_z = 11.2, sd*3.4, 2.0, 16.0, sd*11.5, 1.0, 22.5, sd*14.0, 0.5, 26.0, sd*9.5, 0.2
            elif self.state == "crossed_guard":
                s_lx, s_ly, s_z, c_lx, c_ly, c_z, f_lx, f_ly, f_z, t_lx, t_ly, t_z = 11.2, sd*3.4, base_z+0.6, 15.5, sd*8.2, base_z+0.8, 20.8, sd*6.4, base_z+3.4, 19.0, -sd*7.6, base_z+4.8
            elif self.state == "parry":
                s_lx, s_ly, s_z, c_lx, c_ly, c_z, f_lx, f_ly, f_z, t_lx, t_ly, t_z = 11.2, sd*3.4, base_z+0.6, 16.8, sd*7.4, base_z+1.5, 23.8, sd*5.6, base_z+4.2, 27.2, sd*2.0, base_z+3.0
            elif self.state in ("slash_wind", "ground_cleave", "scissors_wind"):
                s_lx, s_ly, s_z, c_lx, c_ly, c_z, f_lx, f_ly, f_z, t_lx, t_ly, t_z = 11.2, sd*3.4, base_z+0.6, 13.8, sd*12.2, base_z+0.5, 20.2, sd*15.2, base_z+3.2, 27.2, sd*16.2, base_z+1.5
            elif self.state in ("slash_exec", "scissors_stuck"):
                s_lx, s_ly, s_z, c_lx, c_ly, c_z, f_lx, f_ly, f_z, t_lx, t_ly, t_z = 11.2, sd*3.4, base_z+0.6, 19.5, sd*6.0, base_z+0.5, 30.2, sd*2.4, (0.5 if self.state=="scissors_stuck" else base_z+1.5), 36.2, -sd*2.6, 0.2
            elif self.state == "combo_wind":
                sw = -1 if ((self.combo_step == 0 and sd == -1) or (self.combo_step == 1 and sd == 1)) else 1
                s_lx, s_ly, s_z, c_lx, c_ly, c_z, f_lx, f_ly, f_z, t_lx, t_ly, t_z = 11.2, sd*3.4, base_z+0.6, 14.5 + (4.0 if sw==-1 else 0), sd*(12.0 if sw==-1 else 8.0), base_z+0.8, 22.0+(5.0 if sw==-1 else 0), sd*(10.5 if sw==-1 else 13.5), base_z+2.8, 28.0 if sw==-1 else 21.0, sd*(2.0 if sw==-1 else 8.0), base_z+1.5
            elif grooming:
                gw = math.sin(self.time_acc*9.0 + sd*1.6)*2.0
                s_lx, s_ly, s_z, c_lx, c_ly, c_z, f_lx, f_ly, f_z, t_lx, t_ly, t_z = 11.2, sd*3.4, base_z+0.6, 15.5, sd*8.0, base_z+0.5, 20.0+gw, sd*4.8, base_z+3.2, 17.5+gw, sd*1.6, base_z+2.2
            else:
                s_lx, s_ly, s_z, c_lx, c_ly, c_z, f_lx, f_ly, f_z, t_lx, t_ly, t_z = 11.2, sd*3.4, base_z+0.6, 16.0, sd*9.2, base_z-1.0, 22.8, sd*10.4, base_z+2.2, 19.6, sd*5.2, base_z-0.8
            sh = (*local_to_world(lx,ly,a,s_lx*S,s_ly*S), s_z); co = (*local_to_world(lx,ly,a,c_lx*S,c_ly*S), c_z)
            fe = (*local_to_world(lx,ly,a,f_lx*S,f_ly*S), f_z); ti = (*local_to_world(lx,ly,a,t_lx*S,t_ly*S), t_z)
            draw_px_line(self._sh_lo, c_sh, ts(*sh), ts(*co), 3); draw_px_line(self._sh_lo, c_sh, ts(*co), ts(*fe), 4); draw_px_line(self._sh_lo, c_sh, ts(*fe), ts(*ti), 3)
            fore_items.append((sd, sh, co, fe, ti))

        for i, node in enumerate(self.ab_nodes):
            rx, ry = (4.6,6.0,6.5,5.3,3.4)[i]*S*sc_s, (3.3,4.6,5.2,4.2,2.4)[i]*S*sc_s
            p_s = ts(node[0], node[1], base_z); draw_px_oval(self._sh_lo, c_sh, p_s[0], p_s[1], rx, ry, a, 8)
        nx_w, ny_w = local_to_world(lx, ly, a, 12.8*S, 0.0)
        draw_px_line(self._sh_lo, c_sh, ts(lx, ly, base_z), ts(nx_w, ny_w, base_z), 7)
        pygame.transform.scale(self._sh_lo, (328, 328), self._sh_hi)

        def draw_leg(hip, knee, foot):
            ph, pk, pf = proj25(*hip), proj25(*knee), proj25(*foot)
            draw_px_line(surf,c_out,ph,pk,7); draw_px_line(surf,c_out,pk,pf,5)
            draw_tapered_seg(surf,c_ch_d,ph,pk,3.4,2.4); draw_px_line(surf,c_bone_d,(ph[0],ph[1]-1.0),(pk[0],pk[1]-1.0),1)
            draw_tapered_seg(surf,c_ch_m,pk,pf,2.4,1.3); draw_px_line(surf,c_bone_m,pk,pf,1)
            ki = ip(pk); pygame.draw.circle(surf,c_bone_m,ki,3); safe_px(surf,ki[0],ki[1]-3,c_bone_h); safe_px(surf,ki[0],ki[1]-4,c_blood)
            safe_px(surf,pf[0],pf[1],c_blood_hi if foot[2]>self.z*_SI+0.5 else c_bone_h)

        def draw_spines(ps, pe, cnt, length, inv):
            dx, dy = pe[0]-ps[0], pe[1]-ps[1]; d = math.hypot(dx, dy)
            if d < 2.0: return
            nx, ny = -dy/d*inv, dx/d*inv
            for i in range(1, cnt+1):
                u = i/(cnt+1); bx, by = ps[0]+dx*u, ps[1]+dy*u; tx, ty = bx+nx*length*S, by+ny*length*S
                pygame.draw.line(surf, c_bone_m, ip((bx,by)), ip((tx,ty)), 2); safe_px(surf, tx, ty, c_blood_hi)

        def draw_fore(sd, sh, co, fe, ti):
            p0, p1, p2, p3 = proj25(*sh), proj25(*co), proj25(*fe), proj25(*ti)
            c_blade = (242,248,255) if self.state == "crossed_guard" else (UI_GOLD if (self.state == "parry" or self.focus_buff > 0) else c_bone_m)
            draw_px_line(surf,c_out,p0,p1,8); draw_tapered_seg(surf,c_ch_m,p0,p1,3.6,3.0)
            draw_px_line(surf,c_out,p1,p2,12); draw_tapered_seg(surf,c_ch_d,p1,p2,5.6,4.6); draw_px_line(surf,c_bone_d,(p1[0],p1[1]-1.0),(p2[0],p2[1]-1.0),2)
            draw_spines(p1,p2,4,2.8,sd); draw_px_line(surf,c_out,p2,p3,8); draw_tapered_seg(surf,c_blade,p2,p3,3.2,1.5); draw_spines(p2,p3,3,2.2,-sd)
            ki = ip(p2); pygame.draw.circle(surf,c_bone_h,ki,3); safe_px(surf,ki[0],ki[1]-3,c_blood); pygame.draw.circle(surf,c_blood_hi,ip(p3),2)
            if self.focus_buff > 0 and self.state != "captured":
                sr = 5 + (2 if int(self.time_acc*10)%2==0 else 0); gp = ip(p3)
                pygame.draw.line(surf,UI_GOLD,(gp[0]-sr,gp[1]),(gp[0]+sr,gp[1]),1); pygame.draw.line(surf,UI_GOLD,(gp[0],gp[1]-sr),(gp[0],gp[1]+sr),1)

        def draw_abdomen():
            radii = ((4.6,3.3),(6.0,4.6),(6.5,5.2),(5.3,4.2),(3.4,2.4))
            pulse = 0.55 + 0.45*math.sin(self.time_acc*3.8); slit_col = (int(120+125*pulse), int(16+18*pulse), int(26+18*pulse))
            for i in range(len(self.ab_nodes)-1, -1, -1):
                node = self.ab_nodes[i]; rx, ry = radii[i][0]*S, radii[i][1]*S; z_n = base_z - 0.5 + math.sin(i*0.65)*0.9
                an = math.atan2(ly-node[1], lx-node[0]) if i==0 else math.atan2(self.ab_nodes[i-1][1]-node[1], self.ab_nodes[i-1][0]-node[0])
                p = proj25(node[0], node[1], z_n); draw_px_oval(surf,c_out,p[0],p[1],rx+1.3,ry+1.3,an,10); draw_px_oval(surf,c_ch_d,p[0],p[1],rx,ry,an,10); draw_px_oval(surf,c_ch_m,p[0],p[1]-0.6,rx*0.82,ry*0.76,an,8)
                if i in (1,2,3):
                    draw_px_oval(surf,slit_col,p[0],p[1]-1.0,rx*0.26,ry*0.72,an,8)
                    for s in (-1, 1):
                        sb = proj25(*local_to_world(node[0],node[1],an,0.0,s*(ry-0.6)), z_n); st = proj25(*local_to_world(node[0],node[1],an,-2.2,s*(ry+3.8)), z_n+0.5)
                        pygame.draw.line(surf,c_bone_m,ip(sb),ip(st),2); safe_px(surf,st[0],st[1],c_blood)
            tl, pr = self.ab_nodes[-1], self.ab_nodes[-2]; ta = math.atan2(tl[1]-pr[1], tl[0]-pr[0]); tp = proj25(tl[0], tl[1], base_z)
            for s in (-1, 1): ca = ta + s*0.46; ep = proj25(tl[0]+math.cos(ca)*5.4*S, tl[1]+math.sin(ca)*5.4*S, base_z+0.8); pygame.draw.line(surf,c_bone_m,ip(tp),ip(ep),2); safe_px(surf,ep[0],ep[1],c_blood_hi)

        def draw_thorax():
            nx, ny = local_to_world(lx, ly, a, 12.8*S, 0.0); mx, my = local_to_world(lx, ly, a, 9.2*S, 0.0)
            pb, pm, pn = proj25(lx,ly,base_z), proj25(mx,my,base_z+1.2), proj25(nx,ny,base_z+2.2)
            draw_px_line(surf,c_out,pb,pn,13); draw_tapered_seg(surf,c_ch_d,pb,pm,5.6,7.4); draw_tapered_seg(surf,c_ch_m,pb,pn,4.2,5.8)
            for s in (-1, 1):
                sb = proj25(*local_to_world(lx,ly,a,9.8*S,s*2.6*S), base_z+1.4); st = proj25(*local_to_world(lx,ly,a,8.2*S,s*5.8*S), base_z+2.2)
                pygame.draw.line(surf,c_out,ip(sb),ip(st),4); pygame.draw.line(surf,c_bone_m,ip(sb),ip(st),2); safe_px(surf,st[0],st[1],c_blood)
            for u in (0.20,0.45,0.70,0.88): pygame.draw.circle(surf,c_bone_m,ip((lerp(pb[0],pn[0],u),lerp(pb[1],pn[1],u)-1.2)),2)
            if self.state in ("fly_in","flutter_dash") or self.phase >= 2 or self.wing_threat_t > 0:
                wo = 0.95 if (self.state in ("fly_in","flutter_dash") or self.wing_threat_t > 0) else 0.48; fl = math.sin(self.wing_ph)*0.36
                for s in (-1, 1):
                    wa = a + math.pi + s*(0.95*wo + fl)
                    wp = rot_oval_pts(pb[0]+math.cos(wa)*15*S*wo, pb[1]+math.sin(wa)*15*S*wo - 6, 18*S*wo, 6.0*S*wo, wa, 0.0, 8)
                    pygame.draw.polygon(surf,(138,52,62) if self.phase >= 2 else (112,138,108),wp); pygame.draw.polygon(surf,c_out,wp,1)

        def draw_head():
            hx, hy = local_to_world(lx, ly, a, 14.5*S, 0.0); hz = base_z + (5.2 if self.state == "crossed_guard" else 4.2); ha = self.head_ang
            snout = proj25(*local_to_world(hx,hy,ha,4.2*S,0.0), hz-0.6); lc = proj25(*local_to_world(hx,hy,ha,-2.0*S,-4.8*S), hz+0.7); rc = proj25(*local_to_world(hx,hy,ha,-2.0*S,4.8*S), hz+0.7)
            jo = 1.8 if self.state in ("slash_wind","slash_exec","ground_cleave","scissors_wind") else 0.0
            for s in (-1, 1):
                jb = proj25(*local_to_world(hx,hy,ha,2.5*S,s*(1.4+jo*0.4)*S), hz-0.6); jt = proj25(*local_to_world(hx,hy,ha,5.8*S,s*(1.2+jo)*S), hz-1.0)
                pygame.draw.line(surf,c_out,ip(jb),ip(jt),4); pygame.draw.line(surf,c_bone_h,ip(jb),ip(jt),2); safe_px(surf,jt[0],jt[1],c_blood_hi)
            draw_px_line(surf,c_out,lc,snout,6); draw_px_line(surf,c_out,rc,snout,6); draw_px_line(surf,c_out,lc,rc,6)
            pygame.draw.polygon(surf,c_ch_d,[ip(snout),ip(lc),ip(rc)])
            br = proj25(*local_to_world(hx,hy,ha,0.7*S,0.0), hz+0.6); draw_px_oval(surf,c_bone_d,br[0],br[1],2.0*S,2.6*S,ha,8); safe_px(surf,br[0],br[1],c_bone_h)
            for s in (-1, 1): hb = proj25(*local_to_world(hx,hy,ha,-1.8*S,s*3.4*S), hz+1.4); ht = proj25(*local_to_world(hx,hy,ha,-4.8*S,s*5.8*S), hz+3.8); pygame.draw.line(surf,c_bone_m,ip(hb),ip(ht),2); safe_px(surf,ht[0],ht[1],c_blood_hi)
            for ox_l, oy_l in ((1.0,-1.1),(1.7,0.0),(1.0,1.1)): op = proj25(*local_to_world(hx,hy,ha,ox_l*S,oy_l*S), hz+1.0); safe_px(surf,op[0],op[1],c_blood_hi)
            for s in (-1, 1):
                ex, ey = local_to_world(hx, hy, ha, -1.0*S, s*4.8*S); ep = proj25(ex, ey, hz+0.8)
                if game_settings["lighting"]:
                    gr = MANTIS_EYE_GLOW.get_width() // 2; surf.blit(MANTIS_EYE_GLOW, (int(ep[0])-gr, int(ep[1])-gr), special_flags=pygame.BLEND_RGB_ADD)
                pygame.draw.circle(surf,c_out,ip(ep),6); pygame.draw.circle(surf,c_blood,ip(ep),4); safe_px(surf,ep[0],ep[1]-1,c_blood_hi); safe_px(surf,ep[0]-1,ep[1]-1,(255,224,210))
                ab = proj25(*local_to_world(hx,hy,ha,1.8*S,s*1.6*S), hz+1.0); wig = math.sin(self.time_acc*10.5+s*2.0)*0.16
                ma = ha + s*0.54 + wig; am = local_to_world(hx,hy,ha,1.8*S,s*1.6*S); am = (am[0]+math.cos(ma)*6.8*S, am[1]+math.sin(ma)*6.8*S)
                at = (am[0]+math.cos(ma+s*0.32)*7.0*S, am[1]+math.sin(ma+s*0.32)*7.0*S)
                pygame.draw.line(surf,c_bone_d,ip(ab),ip(proj25(*am,hz+2.8)),2); pygame.draw.line(surf,c_blood,ip(proj25(*am,hz+2.8)),ip(proj25(*at,hz+4.4)),1)

        facing_down = math.sin(a); hx_sort, hy_sort = local_to_world(lx, ly, a, 14.5*S, 0.0)
        items = [((hip[1]+foot[1])*0.5, "leg", (hip, knee, foot)) for _, hip, knee, foot in leg_items]
        items += [((sh[1]+co[1])*0.5, "fore", (sd, sh, co, fe, ti)) for sd, sh, co, fe, ti in fore_items]
        items.extend([(self.ab_nodes[2][1], "abd", None), (ly + facing_down*8.0, "tho", None), (hy_sort + (24.0 if facing_down > -0.15 else 0.0), "head", None)])
        items.sort(key=lambda it: it[0])
        surf.blit(self._sh_hi, (gx - 164, gy - 164))
        for _, kind, data in items:
            if kind == "leg": draw_leg(*data)
            elif kind == "fore": draw_fore(*data)
            elif kind == "abd": draw_abdomen()
            elif kind == "tho": draw_thorax()
            elif kind == "head": draw_head()

        hx_s, hy_s = proj25(*local_to_world(lx, ly, a, 14.5*S, 0.0), base_z + 4.2)
        if self.state == "crossed_guard":
            # Ricochet štit: dvostruki srebrno-cijan dijamantni prsten (jasna razlika od zlatnog Parryja!)
            rr = 38 + (2 if int(self.time_acc*14)%2==0 else 0)
            pygame.draw.circle(surf, (164, 218, 255), (int(hx_s+ck*6), int(hy_s+sk*6-2)), rr, 2)
            pygame.draw.circle(surf, (244, 250, 255), (int(hx_s+ck*6), int(hy_s+sk*6-2)), rr-5, 1)
        elif self.state == "parry":
            p_pts = [(int(hx_s + math.cos(a+k*0.24)*42), int(hy_s + math.sin(a+k*0.24)*42)) for k in range(-4, 5)]
            pygame.draw.lines(surf, UI_GOLD, False, p_pts, 4); pygame.draw.lines(surf, (255,252,240), False, p_pts, 1)
        if self.stun_t > 0:
            for k in range(3): sa = self.time_acc*6.0 + k*2.094; pygame.draw.rect(surf, UI_GOLD, (int(hx_s+math.cos(sa)*28)-2, int(hy_s-28+math.sin(sa)*8)-2, 4, 4))
        if self.state != "captured":
            bw = 62; bx_h, by_h = int(lx) - bw//2, int(ly - base_z*0.65) - int(22*S); pygame.draw.rect(surf,(24,18,22),(bx_h,by_h,bw,4))
            hr = clamp(self.hp/self.max_hp, 0.0, 1.0)
            if hr > 0: pygame.draw.rect(surf, self.spec["c_main"], (bx_h+1, by_h+1, max(1, int((bw-2)*hr)), 2))
            pygame.draw.rect(surf, (186,226,255) if self.state == "crossed_guard" else self.spec["c_glow"], (bx_h, by_h, bw, 4), 1)

# ==================== SWARM MINI-WASPS, PHEROMONE DUST & BOSS HAZARDS ====================
def update_extra_boss_hazards(dt, player, can_act):
    head = player.segments[0]; marked = False; surv_dc = []
    for dc in dust_clouds:
        dc[3] -= dt
        if dc[3] > 0:
            if math.hypot(head.x - dc[0], head.y - dc[1]) < dc[2] + 22.0: marked = True
            surv_dc.append(dc)
    dust_clouds[:] = surv_dc

    surv_mw = []
    for mw in mini_wasps:
        mw[3] -= dt; mw[4] += dt * 46.0; mw[5] = max(0.0, mw[5] - dt)
        if mw[3] <= 0: continue
        if not player.is_burrowed and player.cocoon_timer <= 0:
            ta = math.atan2(head.y - mw[1], head.x - mw[0]) + math.sin(mw[4]*0.12)*(0.20 if marked else 0.48)
            spd = 235.0 if marked else 178.0
        else: ta = mw[2] + math.sin(mw[4]*0.08)*1.4*dt; spd = 125.0
        mw[2] = norm_angle(mw[2] + norm_angle(ta - mw[2])*min(1.0, dt*8.0))
        mw[0] = clamp_x(mw[0] + math.cos(mw[2])*spd*dt, 24); mw[1] = clamp_y(mw[1] + math.sin(mw[2])*spd*dt, 24)
        if can_act and player.hits_circle(mw[0], mw[1], 16.0):
            if player.is_magma: emit_magma_embers(mw[0], mw[1], 6); play_snd(snd_crack, 150); continue
            if mw[5] <= 0: mw[5] = 1.25; player.take_damage(9.0, True, "HORNET SWARM"); play_snd(snd_sting, 180)
        surv_mw.append(mw)
    mini_wasps[:] = surv_mw

    surv_ep = []
    for ep in enemy_projs:
        if ep[0] == "stinger_drop":
            ep[3] -= dt
            if ep[3] <= 0:
                play_snd(snd_sting, 120); emit_particles(ep[1], ep[2], (248,198,62), 10, 1.0); shockwaves.append([ep[1], ep[2], 4.0, 56.0, (248,198,62)])
                if can_act and player.hits_circle(ep[1], ep[2], 48.0): player.apply_poison(ep[5], 2.2, from_boss=True, killer="VESPA STINGER")
                continue
            surv_ep.append(ep)
        elif ep[0] == "blade":
            ep[1] += ep[3]*dt; ep[2] += ep[4]*dt; ep[5] -= dt
            if can_act and player.hits_circle(ep[1], ep[2], 22.0):
                player.take_damage(ep[6], True, "MANTIS BLADE"); emit_particles(ep[1], ep[2], (248,72,82), 12, 1.1); continue
            if ep[5] > 0 and MIN_X < ep[1] < MAX_X and MIN_Y < ep[2] < MAX_Y: surv_ep.append(ep)
        elif ep[0] == "venom_bolt":
            ep[1] += ep[3]*dt; ep[2] += ep[4]*dt; ep[5] -= dt
            if can_act and player.hits_circle(ep[1], ep[2], 18.0):
                player.apply_poison(ep[6], 1.8, from_boss=True, killer="ROYAL BARRAGE"); emit_particles(ep[1], ep[2], (248,198,62), 10, 1.0); continue
            if ep[5] > 0 and MIN_X < ep[1] < MAX_X and MIN_Y < ep[2] < MAX_Y: surv_ep.append(ep)
    enemy_projs[:] = surv_ep

def draw_extra_boss_hazards_low(surf):
    for dc in dust_clouds:
        cx, cy = _pt(dc[0], dc[1]); r = _lr(dc[2])
        pygame.draw.circle(surf, dc[4], (cx, cy), r, 1); pygame.draw.circle(surf, (186,142,46), (cx, cy), max(2, int(r*0.62)), 1)
    for ep in enemy_projs:
        if ep[0] == "stinger_drop":
            cx, cy = _pt(ep[1], ep[2]); prog = 1.0 - clamp(ep[3] / max(0.01, ep[4]), 0.0, 1.0); r = _lr(48)
            pygame.draw.circle(surf, (248,72,82) if prog > 0.72 else UI_GOLD, (cx, cy), r, 1)
            pygame.draw.circle(surf, (254,232,128), (cx, cy), max(2, int(r * prog)), 1)
            if prog > 0.55:
                dy = int((1.0 - prog) * 90); pygame.draw.line(surf, (252,232,134), (cx, cy - dy - 8), (cx, cy - dy), 2)
        elif ep[0] == "blade":
            cx, cy = _pt(ep[1], ep[2]); ang = math.atan2(ep[4], ep[3]); nx, ny = -math.sin(ang), math.cos(ang)
            p1, p2 = (int(cx + nx*10), int(cy + ny*10)), (int(cx - nx*10), int(cy - ny*10))
            pygame.draw.line(surf, (255,242,232), p1, p2, 3); pygame.draw.line(surf, (248,62,76), p1, p2, 1)
        elif ep[0] == "venom_bolt":
            cx, cy = _pt(ep[1], ep[2]); ang = math.atan2(ep[4], ep[3]); tx, ty = int(cx - math.cos(ang)*6), int(cy - math.sin(ang)*6)
            pygame.draw.line(surf, (132, 242, 112), (tx, ty), (cx, cy), 3); pygame.draw.circle(surf, UI_GOLD, (cx, cy), 2)
    for mw in mini_wasps:
        lx, ly = _pt(mw[0], mw[1]); a = mw[2]; ck, sk = math.cos(a), math.sin(a); fl = math.sin(mw[4]) * 0.45
        pygame.draw.circle(surf, C_GROUND_SHADOW, (lx + 2, ly + 4), 3)
        for sd in (-1, 1):
            wa = a + sd*(1.5 + fl); pygame.draw.line(surf, (242,232,196), (lx, ly), (int(lx + math.cos(wa)*5), int(ly + math.sin(wa)*5)), 1)
        pygame.draw.line(surf, (18,12,14), (int(lx - ck*3), int(ly - sk*3)), (int(lx + ck*3), int(ly + sk*3)), 3)
        pygame.draw.line(surf, (248,196,46), (int(lx - ck*2), int(ly - sk*2)), (int(lx + ck*2), int(ly + sk*2)), 2)
        safe_px(surf, lx + ck*3, ly + sk*3, (255,58,36))
# ==================== REAL SCREENSHOT TO ANDROID GALLERY ====================
shot_toast_msg = "SAVED TO GALLERY!"
pending_screenshot = False

def capture_screenshot_to_gallery(surf):
    global shot_counter, shot_toast_msg
    ts = time.strftime("%Y%m%d_%H%M%S")
    fname = f"ApexTitan_{ts}_{shot_counter:02d}.png"
    shot_counter += 1
    tmp_path = _data_path("_shot_tmp.png")
    try:
        pygame.image.save(surf, tmp_path)
        with open(tmp_path, "rb") as f:
            png_bytes = f.read()
    except Exception:
        shot_toast_msg = "SCREENSHOT FAILED"
        return False

    saved_ok = False
    try:
        from jnius import autoclass
        sdk_int = autoclass('android.os.Build$VERSION').SDK_INT
        act = autoclass('org.kivy.android.PythonActivity').mActivity
        if act is not None and sdk_int >= 29:
            CV = autoclass('android.content.ContentValues')
            MediaImages = autoclass('android.provider.MediaStore$Images$Media')
            Env = autoclass('android.os.Environment')
            resolver = act.getContentResolver()
            vals = CV()
            vals.put("_display_name", fname)
            vals.put("mime_type", "image/png")
            vals.put("relative_path", f"{Env.DIRECTORY_PICTURES}/ApexTitan")
            vals.put("is_pending", 1)
            uri = resolver.insert(MediaImages.EXTERNAL_CONTENT_URI, vals)
            if uri is not None:
                out_s = resolver.openOutputStream(uri)
                if out_s is not None:
                    chunk = 32768
                    for i in range(0, len(png_bytes), chunk):
                        out_s.write(png_bytes[i:i + chunk])
                    out_s.flush()
                    out_s.close()
                    upd = CV()
                    upd.put("is_pending", 0)
                    resolver.update(uri, upd, None, None)
                    saved_ok = True
                    shot_toast_msg = "SAVED TO GALLERY!"
    except Exception:
        saved_ok = False

    if not saved_ok:
        for base_dir in ("/storage/emulated/0/Pictures/ApexTitan", "/storage/emulated/0/DCIM/ApexTitan", "/sdcard/Pictures/ApexTitan"):
            try:
                os.makedirs(base_dir, exist_ok=True)
                dest = os.path.join(base_dir, fname)
                with open(dest, "wb") as f:
                    f.write(png_bytes)
                try:
                    from jnius import autoclass
                    act = autoclass('org.kivy.android.PythonActivity').mActivity
                    MSC = autoclass('android.media.MediaScannerConnection')
                    if act is not None:
                        MSC.scanFile(act, [dest], ["image/png"], None)
                except Exception:
                    pass
                saved_ok = True
                shot_toast_msg = "SAVED TO GALLERY!"
                break
            except Exception:
                continue

    if not saved_ok:
        try:
            sdir = _data_path("screenshots")
            os.makedirs(sdir, exist_ok=True)
            with open(os.path.join(sdir, fname), "wb") as f:
                f.write(png_bytes)
            saved_ok = True
            shot_toast_msg = "SCREENSHOT SAVED!"
        except Exception:
            shot_toast_msg = "SCREENSHOT FAILED"

    try:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
    except Exception:
        pass
    return saved_ok

# ==================== DARK COZY PIXEL UI HELPERS ====================
def draw_gloss_bar(surf, x, y, w, h, ratio, col_bg, col_fill, col_border, col_shine, label_left, text_right, label_color=UI_TEXT, ticks=None, icon=None):
    p = max(2, UI_P // 2); ratio = max(0.0, min(1.0, ratio)); rect = pygame.Rect(int(x), int(y), int(w), int(h))
    draw_pixel_box(surf, rect, p, col_bg, border=col_border, notch=1); fw = int((w - p*4) * ratio)
    if fw > 0:
        pygame.draw.rect(surf, col_fill, (rect.x+p*2, rect.y+p*2, fw, h-p*4))
        pygame.draw.rect(surf, col_shine, (rect.x+p*2, rect.y+p*2, fw, max(p, (h-p*4)//3)))
    if ticks:
        nh = max(4, p * 2)
        for thr in ticks: pygame.draw.rect(surf, UI_TEXT, (int(rect.x + p*2 + (w - p*4)*thr), rect.bottom - p*2 - nh, max(2, p), nh))
    ty = rect.y + (h - font_label.get_height())//2; lx_txt = rect.x + p*3
    if icon:
        isc = max(1, (h - p*4)//8); iw, _ = blit_pixel_icon(surf, icon, lx_txt, rect.y + (h - 8*isc)//2, scale=isc); lx_txt += iw + p*2
    draw_text_shadow(surf, font_label, label_left, (lx_txt, ty), label_color, UI_SH, off=max(1, p))
    draw_text_shadow(surf, font_value, text_right, (rect.right-p*3, ty), UI_TEXT, UI_SH, align_right=True, off=max(1, p))

def draw_cycle_icon(surf, cx, cy, r, mode):
    blit_pixel_icon(surf, "sun" if mode=="DAY" else ("sunset" if mode=="DUSK" else "moon"), cx, cy, scale=max(1, int(round((r*2.2)/7.0))), center=True)

def draw_menu_button(surf, rect, label, sublabel=None, bg=UI_SAGE, border=UI_BORDER, text_col=UI_TEXT, enabled=True, shimmer_t=None, icon=None, big_text=False, focused=False):
    p = UI_P
    if not enabled: bg, border, text_col = (34, 30, 42), (56, 50, 66), (92, 86, 104)
    hi_c = (min(255,bg[0]+28), min(255,bg[1]+28), min(255,bg[2]+26)); sh_c = (max(0,bg[0]-28), max(0,bg[1]-28), max(0,bg[2]-24))
    draw_pixel_box(surf, rect.move(p, p), p, UI_SH, border=None, notch=1); draw_pixel_box(surf, rect, p, bg, border=border, hi=hi_c, sh=sh_c, notch=1)
    if shimmer_t is not None and enabled:
        pos = int(((shimmer_t*120)%(rect.width+110))-55); sx0 = max(rect.x+p*2, ((rect.x+pos)//p)*p); sx1 = min(rect.right-p*2, sx0+p*5)
        if sx1 > sx0: pygame.draw.rect(surf, hi_c, (sx0, rect.y+p*2, sx1-sx0, rect.height-p*4))
    max_tw = max(40, rect.width - (p*14 if icon else p*6))
    f_main = fit_font(label, max_tw, max(19 if big_text else 14, int((25 if big_text else 17)*UI_S)), 9, True)
    if icon: blit_pixel_icon(surf, icon, rect.x+p*6, rect.centery, scale=max(2, int((2.6 if big_text else 2.0)*UI_S)), center=True)
    if sublabel:
        f_sub = fit_font(sublabel, max_tw, max(12, int(15*UI_S)), 9, False); th = f_main.get_height()+f_sub.get_height()+p; y0 = rect.y+(rect.height-th)//2
        draw_text_shadow(surf, f_main, label, (rect.centerx, y0), text_col, UI_SH, align_center=True, off=max(2, p//2))
        draw_text_shadow(surf, f_sub, sublabel, (rect.centerx, y0+f_main.get_height()+p), (238,224,174) if enabled else (88,82,98), UI_SH, align_center=True, off=max(1, p//2))
    else: draw_text_shadow(surf, f_main, label, (rect.centerx, rect.y+(rect.height-f_main.get_height())//2), text_col, UI_SH, align_center=True, off=max(2, p//2))
    if focused and enabled: draw_controller_focus_glow(surf, rect, menu_clock_sec)

def draw_card_header(surf, rect, title, max_sz=26, rib_bg=UI_RIBBON):
    p = UI_P; pw_c = rect.width; tf = fit_font(title, pw_c-p*14, max(18, int(max_sz*UI_S)), 12, True)
    rib_h = tf.get_height()+p*5; rib_r = pygame.Rect(rect.x+p*5, rect.y+p*5, pw_c-p*10, rib_h)
    draw_pixel_ribbon(surf, rib_r, max(2, p//2), bg=rib_bg); draw_text_shadow(surf, tf, title, (rib_r.centerx, rib_r.y+(rib_h-tf.get_height())//2), UI_TEXT, UI_SH, align_center=True)
    return rib_r.bottom + p*4

# ==================== SAVE / LOAD / RESET / DEV PRESETS ====================
target_x, target_y = WIDTH // 2, (MIN_Y + MAX_Y) // 2
scorpion = Scorpion(target_x, target_y)
ants = []
for _ in range(6): ants.append(Ant())
fireflies = [Firefly(rare=(i == 0)) for i in range(12)]
caterpillars = [Caterpillar() for _ in range(2)]
ladybugs = [ArmoredLadybug()]
centipedes, scarab_rollers, scarab_balls, silk_traps, spider_projectiles = [], [], [], [], []
next_nugget_timer, next_fly_timer, next_cat_timer = 7.0, 2.0, 11.0
next_ladybug_timer, next_centipede_timer, next_scarab_timer = 26.0, 22.0, 14.0
is_user_touching, door_open_progress = False, 0.0
active_buttons, haptic_bar_rect, ctrl_rumble_bar_rect, pause_btn_rect = [], pygame.Rect(0,0,0,0), pygame.Rect(0,0,0,0), pygame.Rect(0,0,0,0)
dragging_haptic = dragging_ctrl_rumble = ctrl_leap_held = False
ctrl_preview_act = None

def reset_new_game():
    global anthills, scorpion, ants, fireflies, caterpillars, ladybugs, centipedes, scarab_rollers, scarab_balls
    global silk_traps, spider_projectiles, dna_collected, dna_pickups, big_nuggets, blood_drops, footprints
    global ground_cracks, shockwaves, alarm_rings, pheromone_trails, particles, boss_projectiles, floating_texts
    global active_boss, boss_schedule_idx, bosses_defeated, flies_eaten, slams_used, leaps_used
    global queen_cooldown_sec, play_time_ms, autosave_timer, autosave_needed, selected_trophy
    global next_nugget_timer, next_fly_timer, next_cat_timer, next_ladybug_timer, next_centipede_timer, next_scarab_timer
    global target_x, target_y, is_user_touching, door_open_progress, flash_alpha, screen_shake, hitstop_timer
    global queen_ritual_pts, queen_omen50_done, queen_omen80_done, queen_spawned, queen_defeated
    global queen_event_mode, queen_event_timer, queen_dread_beat_idx, queen_death_count, queen_rematch_kills, queen_rematch_wait_days, last_day_index
    global mercy_timer, mercy_outcome, mercy_beat_idx, teaser_spider, teaser_spawn_delay
    global mantis_defeated, vespa_defeated, taragoliath_defeated, taragoliath_summon_timer
    global mantis_leaf_omen, mantis_omen_cd, scout_wasp, vespa_omen_day_done, show_live_stats, ctrl_leap_held
    dna_collected = 45; dna_pickups, big_nuggets, blood_drops, footprints = [], [], [], []
    ground_cracks, shockwaves, alarm_rings, pheromone_trails = [], [], [], []
    particles, boss_projectiles, floating_texts, silk_traps, spider_projectiles = [], [], [], [], []
    clear_boss_side_effects()
    active_boss, boss_schedule_idx, bosses_defeated = None, 0, 0; flies_eaten = slams_used = leaps_used = 0; selected_trophy = None
    queen_cooldown_sec = play_time_ms = autosave_timer = door_open_progress = flash_alpha = screen_shake = hitstop_timer = 0.0
    autosave_needed = is_user_touching = show_live_stats = ctrl_leap_held = False
    next_nugget_timer, next_fly_timer, next_cat_timer = 7.0, 2.0, 11.0; next_ladybug_timer, next_centipede_timer, next_scarab_timer = 26.0, 22.0, 14.0
    queen_ritual_pts = 0; queen_omen50_done = queen_omen80_done = queen_spawned = queen_defeated = False
    queen_event_mode = None; queen_event_timer = 0.0; queen_dread_beat_idx = queen_death_count = queen_rematch_kills = queen_rematch_wait_days = last_day_index = 0
    mercy_timer = 0.0; mercy_outcome = False; mercy_beat_idx = 0; teaser_spider = None; teaser_spawn_delay = 0.0
    mantis_defeated = vespa_defeated = taragoliath_defeated = False; taragoliath_summon_timer = 0.0
    mantis_leaf_omen = None; mantis_omen_cd = 6.0; scout_wasp = None; vespa_omen_day_done = -1
    weather.set_weather("CLEAR", 0.0); anthills = create_initial_anthills(); target_x, target_y = WIDTH//2, (MIN_Y+MAX_Y)//2
    scorpion = Scorpion(target_x, target_y); ants = []
    for _ in range(6): ants.append(Ant())
    fireflies = [Firefly(rare=(i == 0)) for i in range(12)]; caterpillars = [Caterpillar() for _ in range(2)]
    ladybugs = [ArmoredLadybug()]; centipedes, scarab_rollers, scarab_balls = [], [], []

def save_game(show_toast=False):
    global save_toast_timer
    try:
        h = scorpion.segments[0]
        data = {
            "dna_collected": int(dna_collected), "boss_schedule_idx": int(boss_schedule_idx), "bosses_defeated": int(bosses_defeated),
            "queen_cooldown_sec": float(queen_cooldown_sec), "play_time_ms": float(play_time_ms), "queen_ritual_pts": int(queen_ritual_pts),
            "queen_omen50_done": bool(queen_omen50_done), "queen_omen80_done": bool(queen_omen80_done), "queen_spawned": bool(queen_spawned),
            "queen_defeated": bool(queen_defeated), "queen_death_count": int(queen_death_count), "queen_rematch_kills": int(queen_rematch_kills),
            "queen_rematch_wait_days": int(queen_rematch_wait_days), "last_day_index": int(last_day_index),
            "mantis_defeated": bool(mantis_defeated), "vespa_defeated": bool(vespa_defeated), "taragoliath_defeated": bool(taragoliath_defeated),
            "teaser_corner": int(teaser_spider.corner_idx) if teaser_spider is not None else -1,
            "flies_eaten": int(flies_eaten), "slams_used": int(slams_used), "leaps_used": int(leaps_used),
            "scorpion": {"evo_level": int(scorpion.evo_level), "evo_xp": float(scorpion.evo_xp), "total_xp": float(scorpion.total_xp),
                         "bugs_eaten": int(scorpion.bugs_eaten), "hp": float(scorpion.hp), "hunger": float(scorpion.hunger), "heat": float(scorpion.heat),
                         "frenzy": float(scorpion.frenzy), "frenzy_hold": float(scorpion.frenzy_hold_timer), "is_magma": bool(scorpion.is_magma),
                         "magma_timer": float(scorpion.magma_timer), "is_crowned": bool(scorpion.is_crowned),
                         "has_mantis_buff": bool(scorpion.has_mantis_buff), "has_vespa_buff": bool(scorpion.has_vespa_buff),
                         "is_overlord": bool(scorpion.is_overlord), "x": float(h.x), "y": float(h.y), "angle": float(h.angle)},
            "anthills": [{"x": float(x.x), "y": float(x.y), "active": bool(x.active), "grains": int(x.grains)} for x in anthills],
            "dna_pickups": [{"x": float(d.x), "y": float(d.y)} for d in dna_pickups],
            "big_nuggets": [{"x": float(n.x), "y": float(n.y)} for n in big_nuggets], "active_boss": None,
        }
        if active_boss is not None and active_boss.state != "captured":
            if getattr(active_boss, "is_taragoliath", False):
                data["active_boss"] = {"kind": "taragoliath", "x": float(active_boss.x), "y": float(active_boss.y), "hp": float(active_boss.hp), "phase": int(active_boss.phase)}
            elif getattr(active_boss, "is_mantis", False):
                data["active_boss"] = {"kind": "mantis", "x": float(active_boss.x), "y": float(active_boss.y), "hp": float(active_boss.hp), "phase": int(active_boss.phase)}
            elif getattr(active_boss, "is_vespa", False):
                data["active_boss"] = {"kind": "vespa", "x": float(active_boss.x), "y": float(active_boss.y), "hp": float(active_boss.hp), "phase": int(active_boss.phase)}
            elif getattr(active_boss, "is_golden_queen", False):
                data["active_boss"] = {"kind": "queen", "x": float(active_boss.x), "y": float(active_boss.y), "angle": float(active_boss.angle),
                                       "hp": float(active_boss.hp), "phase": int(active_boss.phase), "loop_tier": int(active_boss.loop_tier), "state": active_boss.state}
            else:
                data["active_boss"] = {"kind": "cyber", "species_idx": int(active_boss.species_idx), "x": float(active_boss.x), "y": float(active_boss.y),
                                       "angle": float(active_boss.angle), "hp": float(active_boss.hp), "ants_eaten": int(active_boss.ants_eaten),
                                       "growth_factor": float(active_boss.growth_factor), "state": active_boss.state}
        with open(SAVE_FILE, "w", encoding="utf-8") as f: json.dump(data, f)
        if show_toast: save_toast_timer = 1.8
        return True
    except Exception: return False

def load_game():
    global dna_collected, boss_schedule_idx, bosses_defeated, queen_cooldown_sec, play_time_ms
    global flies_eaten, slams_used, leaps_used, active_boss, scorpion, anthills, ants, fireflies, caterpillars
    global ladybugs, centipedes, scarab_rollers, scarab_balls, dna_pickups, big_nuggets
    global target_x, target_y, is_user_touching, door_open_progress, autosave_timer
    global queen_ritual_pts, queen_omen50_done, queen_omen80_done, queen_spawned, queen_defeated, queen_death_count
    global queen_rematch_kills, queen_rematch_wait_days, last_day_index, teaser_spider, teaser_spawn_delay
    global mantis_defeated, vespa_defeated, taragoliath_defeated
    try:
        with open(SAVE_FILE, "r", encoding="utf-8") as f: data = json.load(f)
        sc, hd_l = data["scorpion"], data["anthills"]
        if len(hd_l) != 8: return False
        reset_new_game()
        dna_collected = max(0, min(100, int(data.get("dna_collected", 45))))
        boss_schedule_idx = max(0, min(len(boss_schedule), int(data.get("boss_schedule_idx", 0))))
        queen_cooldown_sec = max(0.0, float(data.get("queen_cooldown_sec", 0.0)))
        play_time_ms = max(0.0, float(data.get("play_time_ms", 0.0)))
        flies_eaten = max(0, int(data.get("flies_eaten", 0))); slams_used = max(0, int(data.get("slams_used", 0)))
        leaps_used = max(0, int(data.get("leaps_used", 0)))
        queen_defeated = bool(data.get("queen_defeated", False)); mantis_defeated = bool(data.get("mantis_defeated", False))
        vespa_defeated = bool(data.get("vespa_defeated", False)); taragoliath_defeated = bool(data.get("taragoliath_defeated", False))
        max_rit = QUEEN_REMATCH_TARGET if queen_defeated else QUEEN_RITUAL_TARGET
        queen_ritual_pts = max(0, min(max_rit, int(data.get("queen_ritual_pts", 0))))
        queen_omen50_done = bool(data.get("queen_omen50_done", False)); queen_omen80_done = bool(data.get("queen_omen80_done", False))
        queen_spawned = bool(data.get("queen_spawned", queen_defeated)); queen_death_count = max(0, int(data.get("queen_death_count", 0)))
        queen_rematch_kills = max(0, int(data.get("queen_rematch_kills", 0)))
        queen_rematch_wait_days = max(0, int(data.get("queen_rematch_wait_days", 0)))
        last_day_index = int(data.get("last_day_index", int((play_time_ms * 0.001) // 96.0)))
        tc = int(data.get("teaser_corner", -1))
        if tc >= 0: teaser_spider = TeaserSpider(corner_idx=tc % 4, instant_hidden=True)
        elif queen_defeated: teaser_spawn_delay = 2.0
        for i, hd in enumerate(hd_l):
            anthills[i].x, anthills[i].y = clamp_x(float(hd["x"]), 65), clamp_y(float(hd["y"]), 65)
            anthills[i].active = bool(hd["active"]); anthills[i].grains = max(0, min(anthills[i].grains_needed, int(hd["grains"])))
            anthills[i].radius = 14 + int(17*(anthills[i].grains/float(anthills[i].grains_needed)))
        bosses_defeated = max(0, min(5, int(data.get("bosses_defeated", boss_schedule_idx))))
        sx, sy = clamp_x(float(sc["x"]), 35), clamp_y(float(sc["y"]), 35); ang = float(sc.get("angle", -math.pi*0.5))
        scorpion.evo_level = max(1, int(sc["evo_level"])); scorpion.bugs_eaten = max(0, int(sc["bugs_eaten"]))
        scorpion.evo_xp = max(0.0, float(sc.get("evo_xp", (scorpion.bugs_eaten%5)*20.0)))
        scorpion.total_xp = float(sc.get("total_xp", (scorpion.evo_level - 1)*100.0 + scorpion.evo_xp))
        if bool(sc.get("is_crowned", False)) or queen_defeated: scorpion.is_crowned = True
        if bool(sc.get("has_mantis_buff", False)) or mantis_defeated: scorpion.has_mantis_buff = True
        if bool(sc.get("has_vespa_buff", False)) or vespa_defeated: scorpion.has_vespa_buff = True
        if bool(sc.get("is_overlord", False)) or taragoliath_defeated: scorpion.is_overlord = True
        scorpion.recalc_stats(False); scorpion.rebuild_skeleton(sx, sy); scorpion.set_pose(sx, sy, ang)
        scorpion.hp = max(1.0, min(scorpion.max_hp, float(sc["hp"]))); scorpion.hunger = max(0.0, min(scorpion.max_hunger, float(sc["hunger"])))
        scorpion.heat = max(0.0, min(scorpion.max_heat, float(sc["heat"]))); scorpion.frenzy = max(0.0, min(100.0, float(sc.get("frenzy",0.0))))
        scorpion.frenzy_hold_timer = max(0.0, float(sc.get("frenzy_hold",0.0))); scorpion.frenzy_tier = scorpion.get_frenzy_tier()
        scorpion.is_magma, scorpion.magma_timer = bool(sc.get("is_magma",False)), max(0.0, float(sc.get("magma_timer",0.0)))
        scorpion._slam_was_ready = (dna_collected >= SLAM_COST); scorpion.ctrl_sprint = False; target_x, target_y = sx, sy

        bd = data.get("active_boss")
        if isinstance(bd, dict):
            kind = bd.get("kind")
            if kind == "taragoliath" or bd.get("is_taragoliath", False):
                b = TaraGoliathBoss(clamp_x(float(bd["x"]), 70), clamp_y(float(bd["y"]), 70))
                b.hp = max(1.0, min(b.max_hp, float(bd.get("hp", b.max_hp)))); b.phase = max(1, min(3, int(bd.get("phase", 1))))
            elif kind == "mantis":
                b = EmperorMantis(clamp_x(float(bd["x"]), 76), clamp_y(float(bd["y"]), 76))
                b.hp = max(1.0, min(b.max_hp, float(bd.get("hp", b.max_hp)))); b.phase = max(1, min(2, int(bd.get("phase", 1))))
                if b.phase >= 2: b.spec["c_main"] = (232, 74, 86)
                b.state = "stalk"; b.z = 0.0
            elif kind == "vespa":
                b = VespaSovereign(clamp_x(float(bd["x"]), 72), clamp_y(float(bd["y"]), 72))
                b.hp = max(1.0, min(b.max_hp, float(bd.get("hp", b.max_hp)))); b.phase = max(1, min(2, int(bd.get("phase", 1))))
                if b.phase >= 2: b.spec["c_main"] = (248, 118, 48)
            elif kind == "queen" or bd.get("is_golden_queen", False):
                b = GoldenQueenBoss(clamp_x(float(bd["x"]),48), clamp_y(float(bd["y"]),48), int(bd.get("phase",1)), int(bd.get("loop_tier",0)))
                b.angle = float(bd.get("angle", math.pi/2)); b.hp = max(1.0, min(b.max_hp, float(bd.get("hp", b.max_hp))))
                b.state = "active" if bd.get("state")=="active" else "entering"; b._init_legs(); queen_spawned = True
            else:
                b = CyberBossScorpion(clamp_x(float(bd["x"]),35), clamp_y(float(bd["y"]),35), int(bd.get("species_idx", 0)))
                b.angle, b.growth_factor = float(bd.get("angle",math.pi/2)), max(1.0, float(bd.get("growth_factor",1.0)))
                b.scale, b.threat_radius = b.base_scale*b.growth_factor, 299.0*b.base_scale*b.growth_factor
                b.hp, b.ants_eaten = max(1.0, min(b.max_hp, float(bd.get("hp",b.max_hp)))), max(0, int(bd.get("ants_eaten",0)))
                b.state = "active" if bd.get("state")=="active" else "entering"
                for leg in b.legs: leg.init_pos(b.x, b.y, b.angle)
            active_boss = b

        dna_pickups = [DNAPickup(float(d["x"]), float(d["y"])) for d in data.get("dna_pickups",[])[:12]]
        big_nuggets = [BigNugget(float(n["x"]), float(n["y"])) for n in data.get("big_nuggets",[])[:2]]
        ah = sum(1 for h in anthills if h.active); ants = []
        for _ in range(min(8, 6 + max(0, (ah-4)//2))): ants.append(Ant())
        fireflies = [Firefly(rare=(i == 0)) for i in range(12)]; caterpillars = [Caterpillar() for _ in range(2)]
        ladybugs = [ArmoredLadybug(instant=True)]; centipedes, scarab_rollers, scarab_balls, silk_traps, spider_projectiles = [], [], [], [], []
        is_user_touching, door_open_progress, autosave_timer = False, 0.0, 0.0
        return True
    except Exception: return False

def apply_dev_preset(boss_num):
    global bosses_defeated, boss_schedule_idx, queen_defeated, queen_spawned, queen_ritual_pts
    global teaser_spider, teaser_spawn_delay, mantis_defeated, vespa_defeated, taragoliath_defeated
    global dna_collected, ants, active_boss, silk_traps, spider_projectiles, game_state, last_day_index
    reset_new_game()
    if boss_num <= 5:
        bosses_defeated = boss_num; boss_schedule_idx = boss_num; scorpion.evo_level = min(100, boss_schedule[boss_num - 1] + 2)
        for i in range(min(8, 3 + boss_num)): anthills[i].active = True; anthills[i].grains = anthills[i].grains_needed; anthills[i].radius = 30
    elif boss_num == 6:
        bosses_defeated = 5; boss_schedule_idx = 5; queen_defeated = True; queen_spawned = True; queen_ritual_pts = 0
        scorpion.evo_level = 100; scorpion.is_crowned = True
        for h in anthills: h.active = True; h.grains = h.grains_needed; h.radius = 30
        teaser_spider = TeaserSpider(corner_idx=random.randint(0, 3), instant_hidden=True)
    else:
        bosses_defeated = 5; boss_schedule_idx = 5; queen_defeated = True; queen_spawned = True
        mantis_defeated = True; vespa_defeated = True; taragoliath_defeated = True
        queen_ritual_pts = 0; last_day_index = 0; scorpion.evo_level = 100
        scorpion.is_crowned = True; scorpion.has_mantis_buff = True; scorpion.has_vespa_buff = True; scorpion.is_overlord = True
        for h in anthills: h.active = True; h.grains = h.grains_needed; h.radius = 30
        teaser_spider = TeaserSpider(corner_idx=random.randint(0, 3), instant_hidden=True)
    scorpion.recalc_stats(False); scorpion.hp = scorpion.max_hp; scorpion.hunger = scorpion.max_hunger
    scorpion.rebuild_skeleton(WIDTH//2, (MIN_Y+MAX_Y)//2); scorpion.set_pose(WIDTH//2, (MIN_Y+MAX_Y)//2, -math.pi*0.5)
    dna_collected = 100; active_boss = None; silk_traps = []; spider_projectiles = []
    ah = sum(1 for h in anthills if h.active); ants = []
    for _ in range(min(8, 6 + max(0, (ah-4)//2))): ants.append(Ant())
    save_game(False); _set_state("PLAYING")

# ==================== MENUS, PIN 2001, TRUE PS5 DUALSENSE BLUEPRINT & SPOILER-FREE UI ====================
def _is_focused(idx):
    return ctrl_mgr.is_connected() and ctrl_mgr.input_mode == "CONTROLLER" and menu_focus == idx

def draw_terrarium_menu_backdrop(dt):
    screen.blit(menu_bg_surf, (0, 0))
    if game_settings["lighting"]:
        for m in menu_motes:
            m[0] = (m[0]+m[2]*dt)%WIDTH; m[1] = (m[1]+m[3]*dt)%HEIGHT; m[5] += dt*3.1
            tw = 0.5+0.5*math.sin(m[5]); mx, my = (int(m[0])//PX)*PX, (int(m[1])//PX)*PX
            if tw > 0.65: blit_hud_banded_glow(screen, mx, my, int(m[6]*1.5), m[4], strength=0.34 if tw>0.85 else 0.20)
            pygame.draw.rect(screen, m[4], (mx, my, PX, PX))
    screen.blit(menu_scrim, (0, 0)); p = UI_P
    pygame.draw.rect(screen, UI_BORDER, (p*2, p*2, WIDTH-p*4, HEIGHT-p*4), p)
    pygame.draw.rect(screen, UI_SH, (p*3, p*3, WIDTH-p*6, HEIGHT-p*6), max(2, p//2))

def draw_main_menu(t_sec):
    btns, cx, p = [], WIDTH//2, UI_P
    pw_c = min(WIDTH-p*6, int(680*UI_S)); save_info = get_save_summary() if has_save_file() else None
    bh_big, bh, gap = max(68, int(84*UI_S)), max(58, int(70*UI_S)), max(12, int(15*UI_S))
    px_c, py_c = max(22, int(28*UI_S)), max(20, int(24*UI_S))
    f_t = fit_font("APEX TITAN", pw_c-p*16, max(36, int(50*UI_S)), 22, True); rib_h = f_t.get_height()+p*7
    f_s = fit_font("16-BIT TERRARIUM", pw_c-p*22, max(15, int(20*UI_S)), 11, True); strip_h = max(48, int(56*UI_S))
    card_h = py_c*2 + rib_h + p*4 + f_s.get_height() + p*4 + strip_h + p*5 + (bh_big+gap if save_info else 0) + bh*4 + gap*3
    card = pygame.Rect(cx-pw_c//2, max(int(HEIGHT*0.24), (HEIGHT-card_h)//2), pw_c, card_h)
    draw_dark_card(screen, card)
    y = card.y+py_c; rib_r = pygame.Rect(card.x+px_c//2, y, pw_c-px_c, rib_h)
    draw_pixel_ribbon(screen, rib_r, max(2, p//2))
    draw_text_shadow(screen, f_t, "APEX TITAN", (rib_r.centerx, rib_r.y+(rib_h-f_t.get_height())//2), UI_TEXT, UI_SH, align_center=True, off=max(2, p//2))
    y += rib_h+p*4; sw = f_s.size("16-BIT TERRARIUM")[0]
    draw_text_shadow(screen, f_s, "16-BIT TERRARIUM", (cx, y), UI_ACCENT, UI_SH, align_center=True, off=max(1, p//2))
    wp = max(2, p//2); wy = y+f_s.get_height()//2-wp
    draw_pixel_wave(screen, cx-sw//2-wp*15, wy, 3, wp); draw_pixel_wave(screen, cx+sw//2+wp*3, wy, 3, wp)
    y += f_s.get_height()+p*4; sr = pygame.Rect(card.x+px_c, y, pw_c-px_c*2, strip_h)
    draw_pixel_box(screen, sr, max(2, p//2), UI_PANEL, border=UI_RIBBON, notch=1)
    labels = [("EVO", UI_PLUM), ("BOSS", UI_CRIMSON), ("2.5D", UI_ACCENT)]
    if ctrl_mgr.is_connected(): labels.append(("PAD", UI_SAGE))
    tot_w = sum(font_badge.size(l)[0]+max(2, p//2)*5 for l, _ in labels) + p*3*(len(labels)-1)
    bx_b, by_b = sr.centerx-tot_w//2, sr.centery-max(10, int(11*UI_S))
    for lbl, col in labels: bw_i, _ = draw_pixel_badge(screen, bx_b, by_b, lbl, max(2, p//2), col); bx_b += bw_i+p*3
    y += strip_h+p*5; bw, bx = pw_c-px_c*2, card.x+px_c
    if save_info:
        r = pygame.Rect(bx, y, bw, bh_big); draw_menu_button(screen, r, "CONTINUE", save_info, bg=UI_SAGE, shimmer_t=t_sec, icon="play", big_text=True, focused=_is_focused(len(btns))); btns.append((r, "LOAD")); y += bh_big+gap
    for lbl, act, col, ic, sh in (("START" if not save_info else "NEW GAME", "START", UI_ACCENT, "scorpion", None if save_info else t_sec),
                                  ("HOW TO PLAY", "INSTRUCTIONS", UI_SLATE, "book", None),
                                  ("OPTIONS", "OPTIONS", UI_PLUM, "gear", None),
                                  ("EXIT", "QUIT", UI_CRIMSON, "door", None)):
        r = pygame.Rect(bx, y, bw, bh); draw_menu_button(screen, r, lbl, bg=col, shimmer_t=sh, icon=ic, big_text=True, focused=_is_focused(len(btns))); btns.append((r, act)); y += bh+gap
    return btns

def draw_instructions_screen():
    """Čisti, atmosferični vodič bez brojeva, bez pokvarenih znakova i bez spoilera!"""
    btns, p = [], UI_P; pw_c = min(WIDTH-p*6, int(620*UI_S)); iw = pw_c-p*14
    tips = [("HUNT & MOVE:", "Guide your Titan across the sands by dragging a finger. Double-tap the dunes to unleash a heavy shockwave slam."),
            ("AMBUSH & LEAP:", "Stand still in silence to sink beneath the sand and strike from below. While buried, hold, drag to aim, and release to leap out."),
            ("CONTROLLER:", "Steer with the stick, press the stick to burst into a faster sprint, view live status with the left trigger, capture moments with Share, and pause with Menu."),
            ("WILDLIFE & DANGER:", "Armored beetles must have their shells cracked before feeding. Venomous crawlers bring dangerous poison unless faced in fiery form or taken by surprise."),
            ("GROWTH & SURVIVAL:", "Feed to grow stronger and recover health. Build heat to awaken your fiery meltdown, and watch over the colony as day, dusk, night, rain and sandstorms shift.")]
    blocks, body_h = [], 0
    for h_t, d_t in tips:
        fh = fit_font(h_t, iw, max(13, int(15*UI_S)), 10); ls = wrap_text(d_t, font_menu_body, iw)
        blocks.append((fh, h_t, ls)); body_h += fh.get_height()+len(ls)*(font_menu_body.get_height()+p)+p*3
    bh = max(50, int(58*UI_S)); ph = min(HEIGHT-p*10, p*14+44+body_h+bh+p*6)
    rect = pygame.Rect((WIDTH-pw_c)//2, (HEIGHT-ph)//2, pw_c, ph); draw_dark_card(screen, rect)
    y = draw_card_header(screen, rect, "HOW TO PLAY"); lim = rect.bottom-bh-p*7
    for fh, h_t, ls in blocks:
        if y+fh.get_height()>lim: break
        draw_text_shadow(screen, fh, h_t, (rect.x+p*7, y), UI_ACCENT, UI_SH, off=1); y += fh.get_height()+p//2
        for ln in ls:
            if y+font_menu_body.get_height()>lim: break
            draw_text_shadow(screen, font_menu_body, ln, (rect.x+p*7, y), UI_TEXT, UI_SH, off=1); y += font_menu_body.get_height()+p
        y += p*2
    rb = pygame.Rect(rect.x+p*7, rect.bottom-bh-p*5, pw_c-p*14, bh)
    draw_menu_button(screen, rb, "BACK", bg=UI_SLATE, icon="home", big_text=True, focused=_is_focused(0)); btns.append((rb, "BACK_TO_MENU")); return btns

def draw_options_screen():
    global haptic_bar_rect
    btns, p = [], UI_P; pw_c = min(WIDTH-p*8, int(580*UI_S))
    bh = max(40, min(int(48*UI_S), (HEIGHT - 220) // 11)); slider_h = max(32, int(38*UI_S)); gap = max(6, int(8*UI_S))
    lbl_h = font_menu_small.get_height() + 4; ph = min(HEIGHT - p*6, p*14 + 44 + bh*9 + lbl_h + slider_h + gap*9)
    rect = pygame.Rect((WIDTH-pw_c)//2, max(10, (HEIGHT-ph)//2), pw_c, ph)
    draw_dark_card(screen, rect); y = draw_card_header(screen, rect, "OPTIONS", 26); bx, bw = rect.x+p*7, pw_c-p*14
    ctrl_conn = ctrl_mgr.is_connected()
    def _btn(act, txt, bg, enabled=True, ic=None):
        nonlocal y
        r = pygame.Rect(bx, y, bw, bh); foc = enabled and _is_focused(len(btns))
        draw_menu_button(screen, r, txt, bg=bg, enabled=enabled, icon=ic, big_text=False, focused=foc)
        if enabled: btns.append((r, act))
        y += bh + gap
    _btn("TOGGLE_SOUND", f"SOUND: {'ON' if game_settings['sound'] else 'OFF'}", UI_SAGE if game_settings["sound"] else UI_CRIMSON)
    if ctrl_conn:
        _btn("TOGGLE_HAPTICS", "PHONE HAPTICS: OFF (CONTROLLER)", (34, 30, 42), enabled=False)
        draw_text_shadow(screen, font_menu_small, "PHONE STRENGTH: DISABLED · USE CTRL MAPPING", (bx + 2, y), (92, 86, 104), UI_SH, off=1); y += lbl_h
        haptic_bar_rect = pygame.Rect(0, 0, 0, 0); dim_r = pygame.Rect(bx, y, bw, slider_h)
        draw_pixel_box(screen, dim_r, max(2, p//2), (24, 21, 30), border=(48, 44, 58), notch=1); seg_w = (bw - p*4) // 3
        for idx, name in enumerate(("LOW", "MED", "HIGH"), start=1):
            sr = pygame.Rect(bx + p*2 + (idx-1)*seg_w, y + p, seg_w - p//2, slider_h - p*2); pygame.draw.rect(screen, (30, 26, 38), sr)
            draw_text_shadow(screen, font_badge, name, (sr.centerx, sr.y+(sr.height-font_badge.get_height())//2), (76, 70, 88), UI_SH, align_center=True, off=1)
        y += slider_h + gap
    else:
        _btn("TOGGLE_HAPTICS", f"HAPTICS: {'ON' if game_settings['haptics'] else 'OFF'}", UI_SAGE if game_settings["haptics"] else UI_CRIMSON)
        hlvl = int(game_settings.get("haptic_lvl", 2)); hon = bool(game_settings["haptics"])
        draw_text_shadow(screen, font_menu_small, f"HAPTICS STRENGTH: {('LOW','MED','HIGH')[hlvl-1]}", (bx + 2, y), UI_TEXT if hon else UI_TEXT_SOFT, UI_SH, off=1); y += lbl_h
        haptic_bar_rect = pygame.Rect(bx, y, bw, slider_h)
        draw_pixel_box(screen, haptic_bar_rect, max(2, p//2), UI_PANEL, border=UI_BORDER if hon else UI_RIBBON, notch=1); seg_w = (bw - p*4) // 3
        for idx, name in enumerate(("LOW", "MED", "HIGH"), start=1):
            sr = pygame.Rect(bx + p*2 + (idx-1)*seg_w, y + p, seg_w - p//2, slider_h - p*2); active = (idx == hlvl)
            scol = (UI_GOLD if idx==3 else (UI_ACCENT if idx==2 else UI_SAGE)) if (active and hon) else ((72,66,82) if active else UI_BG)
            pygame.draw.rect(screen, scol, sr)
            if active and hon: pygame.draw.rect(screen, (min(255,scol[0]+35),min(255,scol[1]+35),min(255,scol[2]+30)), (sr.x, sr.y, sr.width, max(2, sr.height//3)))
            draw_text_shadow(screen, font_badge, name, (sr.centerx, sr.y+(sr.height-font_badge.get_height())//2), UI_SH if (active and hon and idx==3) else (UI_TEXT if hon else UI_TEXT_SOFT), UI_HI if (active and hon and idx==3) else UI_SH, align_center=True, off=1)
            btns.append((sr, f"SET_HAPTIC_{idx}"))
        y += slider_h + gap
    _btn("TOGGLE_SHAKE",    f"SCREEN SHAKE: {'ON' if game_settings['shake'] else 'OFF'}", UI_SAGE if game_settings["shake"] else UI_CRIMSON)
    _btn("TOGGLE_LIGHTING", f"LIGHTING: {'ON' if game_settings['lighting'] else 'OFF'}", UI_SLATE if game_settings["lighting"] else UI_CRIMSON)
    _btn("TOGGLE_FPS",      f"TARGET FPS: {game_settings['fps']}", UI_PLUM if game_settings["fps"]==60 else UI_ACCENT)
    _btn("OPEN_CTRL_MAP",   "CONTROLLER MAPPING" + (" · PAD" if ctrl_conn else ""), (48, 108, 148) if ctrl_conn else UI_SLATE, ic="gamepad")
    _btn("OPEN_DEV_PIN",    "DEV EDIT", (134, 92, 42), ic="lock")
    _btn("DELETE_SAVE",     "DELETE SAVE", (138, 46, 54), enabled=has_save_file())
    _btn("BACK_FROM_OPTIONS", "BACK", UI_PLUM)
    if save_toast_timer > 0: draw_text_shadow(screen, font_menu_small, "SETTINGS SAVED!", (rect.centerx, min(HEIGHT - font_menu_small.get_height() - p*2, rect.bottom + p*2)), UI_GOLD, UI_SH, align_center=True)
    return btns

def draw_dev_pin_screen():
    btns, p = [], UI_P; pw_c = min(WIDTH - p*10, int(440 * UI_S)); bw = pw_c - p*12; bx = (WIDTH - bw)//2
    key_h = max(48, int(58 * UI_S)); gap = max(8, int(10 * UI_S)); cw = (bw - gap*2) // 3
    ph = p*14 + 44 + int(54*UI_S) + gap*2 + key_h*4 + gap*3 + p*6
    rect = pygame.Rect((WIDTH - pw_c)//2, (HEIGHT - ph)//2, pw_c, ph)
    draw_dark_card(screen, rect, border=UI_CRIMSON if dev_pin_err_t > 0 else UI_GOLD)
    y = draw_card_header(screen, rect, "DEV ACCESS PIN", 22, (108, 72, 34))
    # 4 PIN polja
    disp = pygame.Rect(bx, y, bw, int(48*UI_S))
    draw_pixel_box(screen, disp, max(2, p//2), (24, 18, 22) if dev_pin_err_t > 0 else UI_PANEL, border=UI_CRIMSON if dev_pin_err_t > 0 else UI_GOLD, notch=1)
    if dev_pin_err_t > 0:
        draw_text_shadow(screen, font_badge, "ACCESS DENIED", (disp.centerx, disp.y+(disp.height-font_badge.get_height())//2), (248, 92, 98), UI_SH, align_center=True, off=1)
    else:
        shown = " ".join(["*" if i < len(dev_pin_buf) else "_" for i in range(4)])
        f_pin = fit_font(shown, bw - p*8, max(22, int(28*UI_S)), 14, True)
        draw_text_shadow(screen, f_pin, shown, (disp.centerx, disp.y+(disp.height-f_pin.get_height())//2), UI_GOLD, UI_SH, align_center=True, off=2)
    y = disp.bottom + gap*2
    rows = (("1","2","3"), ("4","5","6"), ("7","8","9"), ("CLR","0","BACK"))
    for r_i, row in enumerate(rows):
        for c_i, lbl in enumerate(row):
            kr = pygame.Rect(bx + c_i*(cw + gap), y + r_i*(key_h + gap), cw, key_h)
            col = UI_CRIMSON if lbl == "CLR" else (UI_PLUM if lbl == "BACK" else UI_SLATE)
            act = "PIN_CLR" if lbl == "CLR" else ("BACK_FROM_PIN" if lbl == "BACK" else f"PIN_{lbl}")
            draw_menu_button(screen, kr, lbl, bg=col, focused=_is_focused(len(btns))); btns.append((kr, act))
    return btns

def _binding_to_bp_keys(b):
    if not isinstance(b, dict): return set()
    t, bid = b.get("type"), b.get("id", 0)
    if t == "btn":
        k = {0:"CROSS",1:"CIRCLE",2:"SQUARE",3:"TRIANGLE",4:"SHARE",6:"OPTIONS",7:"L3",8:"R3",9:"L1",10:"R1",
             11:"DPAD_U",12:"DPAD_D",13:"DPAD_L",14:"DPAD_R"}.get(bid)
        return {k} if k else set()
    if t == "axis": return {"L2"} if bid in (2, 4) else ({"R2"} if bid == 5 else set())
    if t == "hat":
        vx, vy = b.get("val", (0, 0))
        return {"DPAD_U"} if vy>0 else ({"DPAD_D"} if vy<0 else ({"DPAD_L"} if vx<0 else ({"DPAD_R"} if vx>0 else {"DPAD"})))
    return set()

def _get_blueprint_highlights():
    hi, label, act = set(), None, None
    if ctrl_listening_action is not None: act = f"REBIND_{ctrl_listening_action}"
    elif ctrl_mgr.is_connected() and ctrl_mgr.input_mode == "CONTROLLER" and active_buttons and 0 <= menu_focus < len(active_buttons):
        act = active_buttons[menu_focus][1]
    elif ctrl_preview_act is not None: act = ctrl_preview_act
    if not act: return hi, label
    if act == "CTRL_TOGGLE_STICK":
        k = "L3" if game_settings["ctrl_move_stick"] == "LEFT" else "R3"; hi.add(k); label = f"MOVE STICK: {game_settings['ctrl_move_stick']}"
    elif act == "CTRL_TOGGLE_DPAD": hi.update({"DPAD_U","DPAD_D","DPAD_L","DPAD_R"}); label = "D-PAD PLAY"
    elif act == "PREVIEW_OPTIONS": hi.add("OPTIONS"); label = "F · PAUSE / RESUME (LOCKED)"
    elif act == "PREVIEW_SHARE": hi.add("SHARE"); label = "B · GALLERY SCREENSHOT (LOCKED)"
    elif act == "PREVIEW_SPEED_TOG":
        k = "L3" if game_settings["ctrl_move_stick"] == "LEFT" else "R3"; hi.add(k); label = f"{k} · +50% SPRINT (LOCKED)"
    elif act.startswith("REBIND_"):
        ak = act[7:]; hi.update(_binding_to_bp_keys(game_settings["ctrl_bindings"].get(ak)))
        label = f"{ak} -> {format_ctrl_binding(game_settings['ctrl_bindings'].get(ak))}"
    return hi, label

def _draw_dualsense_blueprint(surf, rect, t_sec):
    """Vjeran PS5 DualSense Blueprint prema FIG. 1/2 referentnoj slici + reaktivno svijetljenje tipki!"""
    p = max(2, UI_P // 2); listening = (ctrl_listening_action is not None)
    hi_keys, hi_label = _get_blueprint_highlights(); live_keys = ctrl_mgr.live_pressed
    pulse = 0.5 + 0.5 * math.sin(t_sec * 10.0)
    bp_bg, bp_grid, bp_line = (12, 34, 72), (22, 54, 102), (96, 178, 242)
    draw_pixel_box(surf, rect, p, bp_bg, border=UI_GOLD if listening else bp_line, hi=(52, 104, 168), sh=(6, 16, 36), notch=1)
    step = max(12, int(18 * UI_S))
    for gx in range(rect.x + step, rect.right - p*2, step): pygame.draw.line(surf, bp_grid, (gx, rect.y + p*2), (gx, rect.bottom - p*2), 1)
    for gy in range(rect.y + step, rect.bottom - p*2, step): pygame.draw.line(surf, bp_grid, (rect.x + p*2, gy), (rect.right - p*2, gy), 1)

    cx, cy = rect.centerx, rect.centery + int(4 * UI_S)
    sc = min((rect.width - p*10) / 260.0, (rect.height - p*12) / 160.0)
    def P(ox, oy): return (int(cx + ox * sc), int(cy + oy * sc))
    def S(v): return max(1, int(round(v * sc)))
    def is_hi(k): return k in hi_keys
    def is_live(k): return k in live_keys
    def glow_ring(pos, rad, col):
        pygame.draw.circle(surf, col, pos, max(4, int(rad + 3 + pulse*3)), max(2, p))
        pygame.draw.circle(surf, (255, 252, 232), pos, max(2, rad + 1), 1)

    # 1. Zaobljeni L2/R2 i L1/R1 priljubljeni uz ramena
    for sd, tk, bk in ((-1, "L2", "L1"), (1, "R2", "R1")):
        t_lit = is_hi(tk) or is_live(tk); b_lit = is_hi(bk) or is_live(bk)
        t_r = pygame.Rect(P(sd*64, -52)[0] - S(16), P(0, -52)[1], S(32), S(9))
        pygame.draw.rect(surf, (255,232,102) if is_live(tk) else (UI_GOLD if is_hi(tk) else (28,32,42)), t_r, border_radius=S(3))
        pygame.draw.rect(surf, (255,252,232) if t_lit else (142,162,188), t_r, 1, border_radius=S(3))
        if t_lit: draw_text_shadow(surf, font_tiny, tk, (t_r.centerx, t_r.top - font_tiny.get_height()), UI_GOLD, UI_SH, align_center=True, off=1)
        b_pts = [P(sd*42,-44), P(sd*78,-44), P(sd*86,-36), P(sd*38,-36)]
        pygame.draw.polygon(surf, (255,232,102) if is_live(bk) else (UI_GOLD if is_hi(bk) else (36,42,54)), b_pts)
        pygame.draw.polygon(surf, (255,252,232) if b_lit else (178,198,224), b_pts, 1)

    # 2. Jedinstvena, zaobljena bijela PS5 DualSense školjka (kao FIG. 1!)
    white_hi, white_mid, white_sh, black_m, black_d = (242,246,252), (218,226,238), (178,190,208), (28,32,42), (16,18,26)
    shell = [
        P(-76,-37), P(-44,-39), P(-34,-36), P(34,-36), P(44,-39), P(76,-37),
        P(92,-28),  P(102,-8),  P(108,24),  P(106,52), P(96,65),  P(84,65),
        P(74,52),   P(58,28),   P(42,22),   P(-42,22), P(-58,28), P(-74,52),
        P(-84,65),  P(-96,65),  P(-106,52), P(-108,24),P(-102,-8),P(-92,-28)
    ]
    # Lagana sjena iza školjke
    pygame.draw.polygon(surf, (6, 16, 36), [(x, y + S(3)) for x, y in shell])
    pygame.draw.polygon(surf, white_mid, shell)
    # Gornje svjetlije rameno sjenčanje
    pygame.draw.polygon(surf, white_hi, [P(-72,-35), P(-44,-37), P(44,-37), P(72,-35), P(86,-26), P(70,-10), P(-70,-10), P(-86,-26)])
    # Prepoznatljive crne unutarnje trake niz obje ručke!
    for sd in (-1, 1):
        stripe = [P(sd*54,22), P(sd*64,28), P(sd*82,58), P(sd*88,65), P(sd*81,64), P(sd*69,48), P(sd*52,25)]
        pygame.draw.polygon(surf, black_m, stripe)
    # Zakrivljena crna središnja maska oko analognih gljiva (identično FIG. 1!)
    fascia = [P(-52,-12), P(-38,-14), P(38,-14), P(52,-12), P(56,12), P(46,24), P(22,22), P(0,24), P(-22,22), P(-46,24), P(-56,12)]
    pygame.draw.polygon(surf, black_m, fascia)
    pygame.draw.polygon(surf, (58, 66, 82), fascia, 1)
    # Tamna vanjska kontura
    pygame.draw.polygon(surf, (44, 72, 112), shell, max(2, p))

    # 3. Svijetli trapezoidni Touchpad + tanka LED traka uvučena u procjep!
    tp_pts = [P(-33,-36), P(33,-36), P(29,-6), P(-29,-6)]
    led_c = scorpion.active_led_rgb if ctrl_mgr.is_connected() else (84, 178, 255)
    pygame.draw.line(surf, led_c, P(-34,-34), P(-30,-7), max(2, S(2.6)))
    pygame.draw.line(surf, led_c, P(34,-34), P(30,-7), max(2, S(2.6)))
    pygame.draw.polygon(surf, (232,238,246), tp_pts); pygame.draw.polygon(surf, (132,146,168), tp_pts, 1)
    # Zvučnik (2 reda mini točkica), PS logo i Mute crtica
    for rx in (-8, -4, 0, 4, 8):
        pygame.draw.rect(surf, (10,12,18), (P(rx, 1)[0]-1, P(0, 1)[1], 2, 2))
        if abs(rx) <= 4: pygame.draw.rect(surf, (10,12,18), (P(rx, 4)[0]-1, P(0, 4)[1], 2, 2))
    pygame.draw.circle(surf, (158,172,196), P(0, 13), S(4), 1)
    pygame.draw.line(surf, (158,172,196), P(-5, 20), P(5, 20), max(1, S(1.6)))

    # 4. B (Share) i F (Options) vertikalne pilule točno uz ramena touchpada!
    for ox, k_id, lbl in ((-42, "SHARE", "B"), (42, "OPTIONS", "F")):
        lit = is_hi(k_id) or is_live(k_id)
        pr = pygame.Rect(P(ox, -29)[0] - S(4.2), P(0, -29)[1], S(8.4), S(12))
        if lit: pygame.draw.rect(surf, UI_GOLD, pr.inflate(S(5), S(5)), max(1, p), border_radius=S(3))
        pygame.draw.rect(surf, (255,232,102) if is_live(k_id) else (UI_GOLD if is_hi(k_id) else white_sh), pr, border_radius=S(3))
        pygame.draw.rect(surf, (48,58,76) if not lit else (255,252,232), pr, 1, border_radius=S(3))
        draw_text_shadow(surf, font_tiny, lbl, (pr.centerx, pr.y + max(0, (pr.height-font_tiny.get_height())//2)), UI_SH, white_hi, align_center=True, off=0)

    # 5. Razdvojeni 4-smjerni DualSense D-Pad (lijevo)
    dpx, dpy = P(-68, -11)
    if any(is_hi(k) or is_live(k) for k in ("DPAD","DPAD_U","DPAD_D","DPAD_L","DPAD_R")):
        glow_ring((dpx, dpy), S(17), (255,232,102) if any(is_live(k) for k in ("DPAD_U","DPAD_D","DPAD_L","DPAD_R")) else UI_GOLD)
    for k_d, pts_l in (
        ("DPAD_U", [(-4,-16),(4,-16),(4,-6),(0,-2),(-4,-6)]),
        ("DPAD_D", [(-4,16),(4,16),(4,6),(0,2),(-4,6)]),
        ("DPAD_L", [(-16,-4),(-6,-4),(-2,0),(-6,4),(-16,4)]),
        ("DPAD_R", [(16,-4),(6,-4),(2,0),(6,4),(16,4)]),
    ):
        dl = is_hi(k_d) or is_hi("DPAD") or is_live(k_d)
        pg = [(dpx + S(x), dpy + S(y)) for x, y in pts_l]
        pygame.draw.polygon(surf, (255,236,120) if is_live(k_d) else (UI_GOLD if dl else white_sh), pg)
        pygame.draw.polygon(surf, (255,252,238) if dl else (88,100,122), pg, 1)

    # 6. DualSense Face Tipke (desno: △ ○ ✕ □) s reaktivnim sjajem!
    fbx, fby = P(68, -11); br_f = S(6.4)
    for k_b, ox, oy, col in (("TRIANGLE",0,-13,(62,192,132)),("CIRCLE",13,0,(226,72,88)),("CROSS",0,13,(74,154,232)),("SQUARE",-13,0,(198,104,206))):
        pos = (fbx + S(ox), fby + S(oy)); lit = is_hi(k_b) or is_live(k_b)
        if lit: glow_ring(pos, br_f, (255,244,152) if is_live(k_b) else UI_GOLD)
        pygame.draw.circle(surf, col if is_live(k_b) else (UI_GOLD if is_hi(k_b) else white_sh), pos, br_f)
        pygame.draw.circle(surf, (255,252,240) if lit else (88,100,122), pos, br_f, max(1, p if lit else 1))
        ic = UI_SH if lit else col; rr = max(2, S(3.0))
        if k_b == "TRIANGLE": pygame.draw.polygon(surf, ic, [(pos[0],pos[1]-rr),(pos[0]+rr,pos[1]+rr),(pos[0]-rr,pos[1]+rr)], 1)
        elif k_b == "CIRCLE": pygame.draw.circle(surf, ic, pos, rr, 1)
        elif k_b == "CROSS":
            pygame.draw.line(surf, ic, (pos[0]-rr,pos[1]-rr), (pos[0]+rr,pos[1]+rr), max(1, p//2))
            pygame.draw.line(surf, ic, (pos[0]+rr,pos[1]-rr), (pos[0]-rr,pos[1]+rr), max(1, p//2))
        else: pygame.draw.rect(surf, ic, (pos[0]-rr, pos[1]-rr, rr*2, rr*2), 1)

    # 7. Simetrične L3 / R3 analogne gljive s gumenim prstenom i živim pomakom!
    for sd, sk_id, stick_v, is_move in ((-1,"L3",ctrl_mgr.live_lstick,game_settings["ctrl_move_stick"]=="LEFT"),
                                        (1,"R3",ctrl_mgr.live_rstick,game_settings["ctrl_move_stick"]=="RIGHT")):
        st_p = P(sd * 32, 9); lit = is_hi(sk_id) or is_live(sk_id) or (math.hypot(*stick_v) > 0.25)
        if lit: glow_ring(st_p, S(12), (255,238,136) if (is_live(sk_id) or math.hypot(*stick_v)>0.25) else UI_GOLD)
        pygame.draw.circle(surf, black_d, st_p, S(12.2))
        pygame.draw.circle(surf, UI_GOLD if (lit or is_move) else (64,74,94), st_p, S(12.2), max(1, p if (lit or is_move) else 1))
        cap_p = (int(st_p[0] + clamp(stick_v[0],-1,1)*S(4.5)), int(st_p[1] + clamp(stick_v[1],-1,1)*S(4.5)))
        pygame.draw.circle(surf, (158,122,38) if lit else (52,58,74), cap_p, S(8.4))
        pygame.draw.circle(surf, (255,248,200) if lit else (112,124,148), cap_p, S(8.4), 1)
        draw_text_shadow(surf, font_tiny, sk_id, (cap_p[0], cap_p[1] - font_tiny.get_height()//2), UI_TEXT, UI_SH, align_center=True, off=1)

    # 8. Čisti status/callout tekst bez preklapanja
    f_bp = fit_font("MOVE: LEFT (+50% L3/R3)", max(60, rect.width // 2 - p*4), max(10, int(11*UI_S)), 8, False)
    draw_text_shadow(surf, f_bp, "DUALSENSE READY" if ctrl_mgr.is_connected() else "NO GAMEPAD", (rect.x + p*3, rect.y + p*2), (128,238,152) if ctrl_mgr.is_connected() else UI_TEXT_SOFT, UI_SH, off=1)
    draw_text_shadow(surf, f_bp, "F: PAUSE · B: SHOT", (rect.right - p*3, rect.y + p*2), UI_GOLD, UI_SH, align_right=True, off=1)
    if hi_label:
        fl_h = fit_font(hi_label, rect.width - p*8, max(11, int(12*UI_S)), 8, True)
        draw_text_shadow(surf, fl_h, hi_label, (rect.centerx, rect.bottom - fl_h.get_height() - p*2), UI_GOLD, UI_SH, align_center=True, off=1)
    else:
        draw_text_shadow(surf, f_bp, f"MOVE: {game_settings['ctrl_move_stick']} (+50% L3/R3)", (rect.x + p*3, rect.bottom - f_bp.get_height() - p*2), UI_GOLD, UI_SH, off=1)
        draw_text_shadow(surf, f_bp, "TAP ROW TO HIGHLIGHT", (rect.right - p*3, rect.bottom - f_bp.get_height() - p*2), (186,226,255), UI_SH, align_right=True, off=1)

    if listening:
        msg = f"PRESS BUTTON / TRIGGER FOR {ctrl_listening_action}..."
        fm = fit_font(msg, rect.width - p*8, max(12, int(14*UI_S)), 9, True)
        bar = pygame.Rect(rect.x + p*3, rect.y + p*6, rect.width - p*6, fm.get_height() + p*4)
        draw_pixel_box(surf, bar, p, (44, 34, 18), border=UI_GOLD, notch=1)
        draw_text_shadow(surf, fm, msg, (bar.centerx, bar.y + p*2), UI_GOLD, UI_SH, align_center=True, off=1)

def draw_ctrl_mapping_screen(t_sec):
    global ctrl_rumble_bar_rect
    btns, p = [], UI_P; pw_c = min(WIDTH - p*6, int(640 * UI_S)); bw = pw_c - p*10; hw = (bw - p*3) // 2
    bp_h = max(148, min(int(208 * UI_S), int(HEIGHT * 0.22)))
    ctrl_h = max(36, int(42 * UI_S)); gap = max(5, int(7 * UI_S))
    row_h = max(28, min(int(35 * UI_S), (HEIGHT - bp_h - ctrl_h*3 - 150) // 10)); bot_h = max(42, int(48 * UI_S))
    ph = min(HEIGHT - p*6, p*12 + 44 + bp_h + p*3 + ctrl_h*2 + gap*2 + p*2 + len(CTRL_ACTIONS_UI)*(row_h + max(3, p)) + p*3 + bot_h + p*4)
    rect = pygame.Rect((WIDTH - pw_c)//2, max(p*3, (HEIGHT - ph)//2), pw_c, ph)
    draw_dark_card(screen, rect, border=(82, 162, 224) if ctrl_mgr.is_connected() else UI_BORDER)
    y = draw_card_header(screen, rect, "CONTROLLER MAPPING", 24, (38, 62, 92))
    bx = rect.x + p*5; bx2 = bx + hw + p*3

    bp_rect = pygame.Rect(bx, y, bw, bp_h); _draw_dualsense_blueprint(screen, bp_rect, t_sec); y = bp_rect.bottom + p*3
    r_st = pygame.Rect(bx, y, hw, ctrl_h); draw_menu_button(screen, r_st, f"STICK: {game_settings['ctrl_move_stick']}", bg=UI_SLATE, focused=_is_focused(len(btns))); btns.append((r_st, "CTRL_TOGGLE_STICK"))
    r_dp = pygame.Rect(bx2, y, hw, ctrl_h); draw_menu_button(screen, r_dp, f"D-PAD PLAY: {'ON' if game_settings['ctrl_dpad_play'] else 'OFF'}", bg=UI_SAGE if game_settings["ctrl_dpad_play"] else UI_PANEL, focused=_is_focused(len(btns))); btns.append((r_dp, "CTRL_TOGGLE_DPAD"))
    y += ctrl_h + gap

    r_rb = pygame.Rect(bx, y, hw, ctrl_h); ron = bool(game_settings.get("ctrl_rumble", True))
    draw_menu_button(screen, r_rb, f"RUMBLE: {'ON' if ron else 'OFF'}", bg=UI_SAGE if ron else UI_CRIMSON, focused=_is_focused(len(btns))); btns.append((r_rb, "CTRL_TOGGLE_RUMBLE"))
    ctrl_rumble_bar_rect = pygame.Rect(bx2, y, hw, ctrl_h)
    draw_pixel_box(screen, ctrl_rumble_bar_rect, max(2, p//2), UI_PANEL, border=UI_BORDER if ron else UI_RIBBON, notch=1)
    rlvl = int(game_settings.get("ctrl_rumble_lvl", 2)); seg_w = (hw - p*4) // 3
    for idx, name in enumerate(("LOW", "MED", "HIGH"), start=1):
        sr = pygame.Rect(bx2 + p*2 + (idx-1)*seg_w, y + p, seg_w - p//2, ctrl_h - p*2); active = (idx == rlvl)
        scol = (UI_GOLD if idx==3 else (UI_ACCENT if idx==2 else UI_SAGE)) if (active and ron) else ((64, 58, 76) if active else UI_BG)
        pygame.draw.rect(screen, scol, sr)
        if active and ron: pygame.draw.rect(screen, (min(255,scol[0]+35),min(255,scol[1]+35),min(255,scol[2]+30)), (sr.x, sr.y, sr.width, max(2, sr.height//3)))
        draw_text_shadow(screen, font_badge, name, (sr.centerx, sr.y+(sr.height-font_badge.get_height())//2), UI_SH if (active and ron and idx==3) else (UI_TEXT if ron else UI_TEXT_SOFT), UI_HI if (active and ron and idx==3) else UI_SH, align_center=True, off=1)
        if _is_focused(len(btns)): draw_controller_focus_glow(screen, sr, t_sec)
        btns.append((sr, f"SET_CTRL_RUMBLE_{idx}"))
    y += ctrl_h + p*2

    row_gap = max(3, p)
    for act_key, lbl, locked, lock_txt in CTRL_ACTIONS_UI:
        rr = pygame.Rect(bx, y, bw, row_h)
        is_list = (ctrl_listening_action == act_key); act_id = f"PREVIEW_{act_key}" if locked else f"REBIND_{act_key}"
        is_sel = (ctrl_preview_act == act_id) or _is_focused(len(btns))
        bg = (68, 52, 24) if is_list else ((44, 38, 56) if (locked and is_sel) else ((28, 24, 36) if locked else (48, 44, 62) if is_sel else UI_PANEL))
        bd = UI_GOLD if (is_list or is_sel) else ((62, 56, 74) if locked else UI_BORDER)
        draw_pixel_box(screen, rr, max(2, p//2), bg, border=bd, notch=1)
        val_txt = "PRESS BUTTON..." if is_list else (lock_txt if locked else format_ctrl_binding(game_settings["ctrl_bindings"].get(act_key)))
        fl = fit_font(lbl, int(bw * 0.52), max(11, int(13*UI_S)), 9, True)
        fv = fit_font(val_txt, int(bw * 0.42), max(11, int(13*UI_S)), 9, True)
        draw_text_shadow(screen, fl, lbl, (rr.x + p*3, rr.y + (row_h - fl.get_height())//2), UI_TEXT if is_sel else (UI_TEXT_SOFT if locked else UI_TEXT), UI_SH, off=1)
        draw_text_shadow(screen, fv, val_txt, (rr.right - p*3, rr.y + (row_h - fv.get_height())//2), UI_GOLD if (is_list or is_sel) else ((136, 128, 148) if locked else (136, 224, 248)), UI_SH, align_right=True, off=1)
        if _is_focused(len(btns)): draw_controller_focus_glow(screen, rr, t_sec)
        btns.append((rr, act_id)); y += row_h + row_gap

    y = min(y + p*2, rect.bottom - bot_h - p*4)
    r_rst = pygame.Rect(bx, y, hw, bot_h); draw_menu_button(screen, r_rst, "RESET DEFAULTS", bg=UI_ACCENT, focused=_is_focused(len(btns))); btns.append((r_rst, "CTRL_RESET"))
    r_bk = pygame.Rect(bx2, y, hw, bot_h); draw_menu_button(screen, r_bk, "BACK", bg=UI_PLUM, focused=_is_focused(len(btns))); btns.append((r_bk, "BACK_FROM_CTRL"))
    return btns

def draw_live_stats_overlay(is_night, day_blend, active_hill_count):
    p = max(2, UI_P // 2); pw_c = min(WIDTH - p*10, int(520 * UI_S))
    fm = scorpion.get_frenzy_mults(); pb = scorpion.get_paragon_bonuses()
    tot_s = int(play_time_ms // 1000); t_str = f"{tot_s//60:02d}:{tot_s%60:02d}"
    form_str = "POISONED" if (scorpion.poison_timer > 0 and not scorpion.is_magma) else scorpion.active_form_key
    pace_str = "CTRL +50% SPRINT" if (ctrl_mgr.is_connected() and scorpion.ctrl_sprint) else "100% NORMAL"
    phase_str = "NIGHT" if is_night else ("DAY" if day_blend > 0.65 else "DUSK")
    rows = [
        ("FORM", form_str, "PACE", pace_str),
        ("LEVEL", f"{scorpion.evo_level} ({int(scorpion.evo_xp)}/{int(scorpion.xp_for_next_level())})", "TOTAL XP", str(int(scorpion.total_xp))),
        ("HP", f"{int(scorpion.hp)}/{int(scorpion.max_hp)}", "HUNGER", f"{int(scorpion.hunger/scorpion.max_hunger*100)}% (x{scorpion.hunger_drain_mult:.2f})"),
        ("FRENZY", f"{fm['label']} {fm['tag']}", "DMG / SPD", f"x{fm['dmg']:.2f} / +{int((fm['speed']-1)*100)}%"),
        ("ANTS", str(scorpion.bugs_eaten), "FLIES", str(flies_eaten)),
        ("SLAMS", str(slams_used), "LEAPS", str(leaps_used)),
        ("TIME", t_str, "ANTHILLS", f"{active_hill_count}/8"),
        ("DNA / HEAT", f"{dna_collected}/100 · {int(scorpion.heat)}%", "WORLD", f"{phase_str} · {weather.mode}"),
    ]
    if pb["t5"] > 0: rows.append(("PARAGON", f"+{int(pb['hp'])} HP · +{int((pb['dmg']-1)*100)}% DMG", "RAD / HEAT", f"+{int((pb['rad']-1)*100)}% / +{int((pb['hf']-1)*100)}%"))
    rh = font_menu_small.get_height() + p*3; hh = font_badge.get_height() + p*5; card_h = hh + len(rows)*rh + p*6
    card = pygame.Rect((WIDTH - pw_c)//2, MIN_Y + int(14 * UI_S), pw_c, card_h)
    scrim = pygame.Surface((card.width, card.height)).convert(); scrim.fill((18, 16, 26)); scrim.set_alpha(216); screen.blit(scrim, card.topleft)
    pygame.draw.rect(screen, UI_GOLD if ctrl_mgr.is_connected() else UI_BORDER, card, p)
    pygame.draw.rect(screen, UI_RIBBON, (card.x + p, card.y + p, card.width - p*2, hh - p))
    draw_text_shadow(screen, font_badge, "LIVE TITAN STATS · NO PAUSE", (card.centerx, card.y + p*2), UI_GOLD, UI_SH, align_center=True, off=1)
    y = card.y + hh + p*2; mid = card.centerx; lx0, lx1 = card.x + p*4, mid - p*3; rx0, rx1 = mid + p*3, card.right - p*4
    pygame.draw.line(screen, UI_RIBBON, (mid, y), (mid, card.bottom - p*4), max(1, p//2))
    for k1, v1, k2, v2 in rows:
        draw_text_shadow(screen, font_menu_small, k1, (lx0, y), UI_TEXT_SOFT, UI_SH, off=1)
        draw_text_shadow(screen, fit_font(v1, lx1 - lx0 - font_menu_small.size(k1)[0] - p*2, max(10, int(12*UI_S)), 8), v1, (lx1, y), UI_TEXT, UI_SH, align_right=True, off=1)
        draw_text_shadow(screen, font_menu_small, k2, (rx0, y), UI_TEXT_SOFT, UI_SH, off=1)
        draw_text_shadow(screen, fit_font(v2, rx1 - rx0 - font_menu_small.size(k2)[0] - p*2, max(10, int(12*UI_S)), 8), v2, (rx1, y), UI_GOLD if k2 == "PACE" else UI_TEXT, UI_SH, align_right=True, off=1)
        y += rh

def draw_dev_edit_screen():
    btns, p = [], UI_P; pw_c = min(WIDTH - p*6, int(620 * UI_S)); bw = pw_c - p*12; hw = (bw - p*3) // 2
    bh = max(36, min(int(44 * UI_S), (HEIGHT - 160) // 13)); gap = max(5, int(7 * UI_S))
    ph = min(HEIGHT - p*6, p*14 + 44 + bh*11 + gap*10 + font_menu_small.get_height()*2 + p*6)
    rect = pygame.Rect((WIDTH-pw_c)//2, max(10, (HEIGHT-ph)//2), pw_c, ph); draw_dark_card(screen, rect, border=UI_GOLD)
    y = draw_card_header(screen, rect, "DEV EDIT", 24, (108, 72, 34)); bx = rect.x + p*6; bx2 = bx + hw + p*3
    def _pair(lbl1, act1, col1, lbl2, act2, col2, en1=True, en2=True):
        nonlocal y
        r1 = pygame.Rect(bx, y, hw, bh); draw_menu_button(screen, r1, lbl1, bg=col1, enabled=en1, focused=en1 and _is_focused(len(btns)))
        if en1: btns.append((r1, act1))
        r2 = pygame.Rect(bx2, y, hw, bh); draw_menu_button(screen, r2, lbl2, bg=col2, enabled=en2, focused=en2 and _is_focused(len(btns)))
        if en2: btns.append((r2, act2))
        y += bh + gap
    draw_text_shadow(screen, font_menu_small, "POST-BOSS PRESETS:", (bx, y), UI_GOLD, UI_SH, off=1); y += font_menu_small.get_height() + p
    _pair("POST 1: CRIMSON", "DEV_PB_1", (138,44,56), "POST 2: TITAN", "DEV_PB_2", (142,102,38))
    _pair("POST 3: PHANTOM", "DEV_PB_3", (48,112,138), "POST 4: CORRUPT", "DEV_PB_4", (52,122,64))
    _pair("POST 5: SOLARIS", "DEV_PB_5", (152,124,42), "POST ANT QUEEN", "DEV_PB_6", (166,132,36))
    _pair("POST ALL BOSSES", "DEV_PB_7", (148,72,42), "QUEEN LOOP BOSS", "DEV_QUEEN_LOOP", (176,134,36))
    y += p; draw_text_shadow(screen, font_menu_small, "BOSSES, OMENS & TOOLS:", (bx, y), UI_ACCENT, UI_SH, off=1); y += font_menu_small.get_height() + p
    _pair("SPAWN MANTIS", "DEV_SPAWN_MANTIS", (56,136,68), "SPAWN VESPA", "DEV_SPAWN_VESPA", (176,126,34))
    _pair("LEAF OMEN (DAY)", "DEV_OMEN_MANTIS", (46,112,58), "WASP OMEN (DUSK)", "DEV_OMEN_VESPA", (146,102,36))
    _pair("NIGHT + RAIN", "DEV_NIGHT_RAIN", UI_SLATE, "DAY + SAND GUST", "DEV_DAY_SAND", UI_ACCENT)
    _pair("RESET SPIDER", "DEV_RESET_TG", UI_CRIMSON, "DROP TARAGOLIATH", "DEV_DROP_TG", (128,58,42), en1=(teaser_spider is not None))
    _pair("SPAWN CENTIPEDE", "DEV_SPAWN_CP", (76,128,68), "SPAWN SCARAB", "DEV_SPAWN_SCARAB", (128,88,44))
    _pair("HEAL + 100 DNA", "DEV_HEAL_DNA", UI_SAGE, "TRIGGER MAGMA", "DEV_MAGMA", (178,94,38))
    _pair(f"GOD MODE: {'ON' if god_mode else 'OFF'}", "DEV_GOD", UI_SAGE if god_mode else UI_PANEL, "BACK", "BACK_FROM_DEV", UI_PLUM)
    return btns

def draw_pause_popup(active_hill_count):
    btns, p = [], UI_P; screen.blit(menu_scrim, (0, 0))
    pw_c = min(WIDTH-p*6, int(560*UI_S)); bw = pw_c - p*14
    bh = max(48, min(int(56*UI_S), (HEIGHT - 380) // 6)); gap = max(9, int(11*UI_S))
    trophy_box_h = max(62, int(74*UI_S)); stat_row_h = font_menu_small.get_height() + max(6, p*2)
    pb = scorpion.get_paragon_bonuses(); has_pg = (pb["t5"] > 0)
    stats_box_h = font_badge.get_height() + p*4 + stat_row_h*4 + (stat_row_h + p*2 if has_pg else 0) + p*4
    ph = min(HEIGHT - p*10, p*16 + 46 + trophy_box_h + p*4 + stats_box_h + p*5 + bh*4 + gap*3 + (p*6 if save_toast_timer>0 else 0))
    rect = pygame.Rect((WIDTH-pw_c)//2, max(p*5, (HEIGHT-ph)//2 + int(16*UI_S)), pw_c, ph); bx = rect.x + p*7
    draw_dark_card(screen, rect); y = draw_card_header(screen, rect, "PAUSED", 26)

    tr_rect = pygame.Rect(bx, y, bw, trophy_box_h); draw_pixel_box(screen, tr_rect, max(2, p//2), UI_PANEL, border=UI_RIBBON, notch=1)
    unlocked_secret = []
    if queen_defeated: unlocked_secret.append(("q", "trophy_q", (52, 38, 20), (68, 50, 24), UI_GOLD))
    if mantis_defeated: unlocked_secret.append(("m", "trophy_m", (28, 48, 34), (42, 68, 48), (102, 224, 118)))
    if vespa_defeated: unlocked_secret.append(("v", "trophy_v", (54, 40, 20), (74, 54, 24), (248, 176, 56)))
    if taragoliath_defeated: unlocked_secret.append(("t", "trophy_t", (48, 24, 20), (66, 34, 26), (224, 112, 62)))
    t_count = 5 + len(unlocked_secret)
    slot_gap = max(4, p); slot_w = min(int(62*UI_S), (bw - p*5 - slot_gap*(t_count-1)) // t_count); slot_h = trophy_box_h - p*4
    sx0 = tr_rect.centerx - (slot_w*t_count + slot_gap*(t_count-1)) // 2; sy0 = tr_rect.y + p*2
    isc = max(2, min(4, int((min(slot_w, slot_h) - p*4) / 10))); slot_rects = {}; cur_slot = 0; trophy_btns = []
    for i in range(5):
        sr = pygame.Rect(sx0 + cur_slot*(slot_w + slot_gap), sy0, slot_w, slot_h); cur_slot += 1
        defeated = (i < bosses_defeated); bcol = BOSS_SPECIES[i]["c_main"]; is_sel = (selected_trophy == i)
        draw_pixel_box(screen, sr, max(2, p//2), (48, 42, 62) if is_sel else ((34, 30, 44) if defeated else (22, 19, 28)), border=UI_TEXT if is_sel else (bcol if defeated else (52, 46, 62)), notch=1)
        blit_pixel_icon(screen, f"trophy_{i}", sr.centerx, sr.centery, scale=isc, tint=bcol if defeated else None, center=True, silhouette=(not defeated))
        if defeated: trophy_btns.append((sr, f"TROPHY_{i}")); slot_rects[i] = sr
    for tk, icon_k, bg_n, bg_s, b_col in unlocked_secret:
        sr = pygame.Rect(sx0 + cur_slot*(slot_w + slot_gap), sy0, slot_w, slot_h); cur_slot += 1; is_sel = (selected_trophy == tk)
        draw_pixel_box(screen, sr, max(2, p//2), bg_s if is_sel else bg_n, border=UI_TEXT if is_sel else b_col, notch=1)
        if game_settings["lighting"]: blit_hud_banded_glow(screen, sr.centerx, sr.centery, slot_w//2, b_col, strength=0.34)
        blit_pixel_icon(screen, icon_k, sr.centerx, sr.centery, scale=isc, center=True)
        trophy_btns.append((sr, f"TROPHY_{tk}")); slot_rects[tk] = sr
    y = tr_rect.bottom + p*4

    st_rect = pygame.Rect(bx, y, bw, stats_box_h); draw_pixel_box(screen, st_rect, max(2, p//2), UI_PANEL, border=UI_RIBBON, notch=1)
    sy_t = st_rect.y + p*2; draw_text_shadow(screen, font_badge, "~~ STATISTICS ~~", (st_rect.centerx, sy_t), UI_ACCENT, UI_SH, align_center=True, off=1); sy_t += font_badge.get_height() + p*2
    tot_s = int(play_time_ms // 1000); time_str = f"{tot_s // 60:02d}:{tot_s % 60:02d}"
    left_stats = (("TIME", time_str, UI_TEXT), ("ANTS", str(scorpion.bugs_eaten), UI_TEXT), ("LEAPS", str(leaps_used), (244, 118, 124)), ("HILLS", f"{active_hill_count}/8", UI_SAGE if active_hill_count >= 8 else UI_TEXT))
    right_stats = (("FLIES", str(flies_eaten), (132, 232, 182)), ("SLAMS", str(slams_used), (156, 232, 172)), ("MAX HP", str(int(scorpion.max_hp)), (238, 128, 134)), ("XP", str(int(scorpion.total_xp)), UI_GOLD))
    col_mid = st_rect.centerx; l_x0, l_x1 = st_rect.x + p*4, col_mid - p*3; r_x0, r_x1 = col_mid + p*3, st_rect.right - p*4
    pygame.draw.line(screen, UI_RIBBON, (col_mid, sy_t), (col_mid, sy_t + stat_row_h*4 - p), max(1, p//2))
    for row_i in range(4):
        ry = sy_t + row_i * stat_row_h; lk, lv, lc = left_stats[row_i]; rk, rv, rc = right_stats[row_i]
        draw_text_shadow(screen, font_menu_small, lk, (l_x0, ry), UI_TEXT_SOFT, UI_SH, off=1); draw_text_shadow(screen, font_menu_small, lv, (l_x1, ry), lc, UI_SH, align_right=True, off=1)
        draw_text_shadow(screen, font_menu_small, rk, (r_x0, ry), UI_TEXT_SOFT, UI_SH, off=1); draw_text_shadow(screen, font_menu_small, rv, (r_x1, ry), rc, UI_SH, align_right=True, off=1)
    if has_pg:
        py_pg = sy_t + stat_row_h*4 + p
        pg_txt = f"PARAGON: +{int(pb['hp'])} HP · +{int(round((pb['dmg']-1)*100))}% DMG · +{int(round((pb['spd']-1)*100))}% SPD"
        draw_text_shadow(screen, fit_font(pg_txt, bw - p*8, max(11, int(13*UI_S)), 9, True), pg_txt, (st_rect.centerx, py_pg), UI_GOLD, UI_SH, align_center=True, off=1)
    y = st_rect.bottom + p*5

    for act, lbl, bg, ic in (("RESUME","RESUME",UI_SAGE,"play"),("SAVE","SAVE GAME",UI_SLATE,"disk"),("OPTIONS_FROM_PAUSE","SETTINGS",UI_PLUM,"gear"),("MENU_FROM_PAUSE","MAIN MENU",UI_CRIMSON,"home")):
        r = pygame.Rect(bx, y, bw, bh); draw_menu_button(screen, r, lbl, bg=bg, icon=ic, big_text=True, focused=_is_focused(len(btns))); btns.append((r, act)); y += bh+gap
    for sr, tact in trophy_btns:
        if _is_focused(len(btns)): draw_controller_focus_glow(screen, sr, menu_clock_sec)
        btns.append((sr, tact))
    if save_toast_timer>0: draw_text_shadow(screen, font_menu_small, "GAME SAVED!", (rect.centerx, y+p), (132,232,148), UI_SH, align_center=True)

    if selected_trophy is not None and selected_trophy in slot_rects:
        info = TROPHY_INFO[selected_trophy]; sr_sel = slot_rects[selected_trophy]; b_col = info["color"]; pad_b = p*5; inner_w = pw_c - pad_b*2
        f_title = fit_font(info["title"], inner_w, max(14, int(17*UI_S)), 10, True)
        lore_lines = wrap_text(info["lore"], font_menu_small, inner_w); buff_lines = wrap_text("REWARD: " + info["buffs"], font_menu_small, inner_w)
        extra_lines = [f"REMATCH LOOPS SLAIN: {queen_rematch_kills}"] if (selected_trophy == "q" and queen_rematch_kills > 0) else []
        lh_s = font_menu_small.get_height() + p
        tip_h = pad_b*2 + f_title.get_height() + p*3 + len(lore_lines)*lh_s + p*2 + len(buff_lines)*lh_s + (len(extra_lines)*lh_s + p if extra_lines else 0)
        tip_rect = pygame.Rect(rect.x, max(p*4, tr_rect.y - tip_h - p*5), pw_c, tip_h)
        draw_pixel_box(screen, tip_rect.move(p*2, p*2), p, (8,6,12), border=None, notch=2)
        draw_pixel_box(screen, tip_rect, p, (30, 26, 40), border=b_col, hi=UI_HI, sh=UI_SH, notch=2)
        px_c = clamp(sr_sel.centerx, tip_rect.x + p*8, tip_rect.right - p*8)
        for step_i, half_w in enumerate((p*4, p*3, p*2, p)):
            pygame.draw.rect(screen, b_col if step_i == 3 else (30, 26, 40), (px_c - half_w, tip_rect.bottom + step_i*p - p, half_w*2, p))
            if step_i < 3: pygame.draw.rect(screen, b_col, (px_c - half_w, tip_rect.bottom + step_i*p - p, p, p)); pygame.draw.rect(screen, b_col, (px_c + half_w - p, tip_rect.bottom + step_i*p - p, p, p))
        ty_b = tip_rect.y + pad_b; draw_text_shadow(screen, f_title, info["title"], (tip_rect.centerx, ty_b), b_col, UI_SH, align_center=True, off=1)
        ty_b += f_title.get_height() + p*2; pygame.draw.line(screen, UI_RIBBON, (tip_rect.x + pad_b, ty_b), (tip_rect.right - pad_b, ty_b), max(1, p//2)); ty_b += p*2
        for ln in lore_lines: draw_text_shadow(screen, font_menu_small, ln, (tip_rect.x + pad_b, ty_b), UI_TEXT, UI_SH, off=1); ty_b += lh_s
        ty_b += p*2
        for ln in buff_lines: draw_text_shadow(screen, font_menu_small, ln, (tip_rect.x + pad_b, ty_b), (148, 236, 162), UI_SH, off=1); ty_b += lh_s
        for ln in extra_lines: ty_b += p; draw_text_shadow(screen, font_menu_small, ln, (tip_rect.x + pad_b, ty_b), UI_GOLD, UI_SH, off=1)
    return btns

def draw_game_over_screen():
    btns, p = [], UI_P; screen.blit(menu_scrim, (0, 0))
    pw_c = min(WIDTH-p*8, int(540*UI_S)); bh, gap = max(52, int(60*UI_S)), max(12, int(14*UI_S))
    st = last_death_stats or {"lvl":1,"bugs":0,"hills":3,"boss":"BOSS"}; wrapped = []
    for ln in (f"Slain by: {st['boss']}", f"Reached: LVL {st['lvl']} | APEX TITAN", f"Ants Eaten: {st['bugs']}  |  Anthills: {st['hills']}/8"):
        wrapped.extend(wrap_text(ln, font_menu_body, pw_c-p*16))
    ph = p*18+46+len(wrapped)*(font_menu_body.get_height()+p*2)+p*6+bh*2+gap
    rect = pygame.Rect((WIDTH-pw_c)//2, (HEIGHT-ph)//2, pw_c, ph); draw_dark_card(screen, rect, border=UI_CRIMSON)
    y = draw_card_header(screen, rect, "DEFEATED BY BOSS", 26, UI_CRIMSON)
    for ln in wrapped: draw_text_shadow(screen, font_menu_body, ln, (rect.centerx, y), UI_TEXT, UI_SH, align_center=True, off=1); y += font_menu_body.get_height()+p*2
    y += p*4; rm = pygame.Rect(rect.x+p*7, y, pw_c-p*14, bh); draw_menu_button(screen, rm, "MAIN MENU", bg=UI_PLUM, icon="home", big_text=True, focused=_is_focused(0)); btns.append((rm, "BACK_TO_MENU"))
    y += bh+gap; rn = pygame.Rect(rect.x+p*7, y, pw_c-p*14, bh); draw_menu_button(screen, rn, "NEW GAME", bg=UI_ACCENT, icon="scorpion", big_text=True, focused=_is_focused(1)); btns.append((rn, "START"))
    return btns

def _apply_haptic_lvl_from_x(mx):
    if haptic_bar_rect.width <= 0 or ctrl_mgr.is_connected(): return
    rel = max(0.0, min(0.999, (mx - haptic_bar_rect.x) / float(haptic_bar_rect.width))); lvl = int(rel * 3) + 1
    if lvl != game_settings.get("haptic_lvl", 2): game_settings["haptic_lvl"] = lvl; save_settings(); haptic(60, 255, force=True)

def _apply_ctrl_rumble_lvl_from_x(mx):
    if ctrl_rumble_bar_rect.width <= 0: return
    rel = max(0.0, min(0.999, (mx - ctrl_rumble_bar_rect.x) / float(ctrl_rumble_bar_rect.width))); lvl = int(rel * 3) + 1
    if lvl != game_settings.get("ctrl_rumble_lvl", 2):
        game_settings["ctrl_rumble_lvl"] = lvl; game_settings["ctrl_rumble"] = True; save_settings()
        ctrl_mgr.rumble(0.75, 0.75, 110, force=True)

def _set_state(new_state):
    global game_state, menu_focus, ctrl_listening_action, selected_trophy, ctrl_preview_act, dev_pin_buf, dev_pin_err_t
    game_state = new_state; menu_focus = 0; ctrl_listening_action = None; selected_trophy = None; ctrl_preview_act = None
    if new_state == "DEV_PIN": dev_pin_buf = ""; dev_pin_err_t = 0.0

def handle_ui_action(action):
    global game_state, options_return_state, save_toast_timer, play_time_ms, selected_trophy
    global active_boss, taragoliath_defeated, taragoliath_summon_timer, teaser_spider
    global mantis_leaf_omen, scout_wasp, dna_collected, god_mode, silk_traps, spider_projectiles
    global door_open_progress, ctrl_listening_action, ctrl_preview_act, dev_pin_buf, dev_pin_err_t
    if action.startswith("TROPHY_"):
        raw = action[7:]; tid = int(raw) if raw.isdigit() else raw
        selected_trophy = None if selected_trophy == tid else tid; play_snd(snd_spark, 90); return True
    if action.startswith("PREVIEW_"):
        ctrl_preview_act = None if ctrl_preview_act == action else action; ctrl_listening_action = None; play_snd(snd_step, 80); return True
    if action == "PIN_CLR": dev_pin_buf = ""; play_snd(snd_step, 70); return True
    if action == "BACK_FROM_PIN": _set_state("OPTIONS"); return True
    if action.startswith("PIN_"):
        if dev_pin_err_t > 0: return True
        dev_pin_buf += action[-1]; play_snd(snd_spark, 60)
        if len(dev_pin_buf) >= 4:
            if dev_pin_buf == "2001": play_snd(snd_evolve); haptic(80, 180); _set_state("DEV_EDIT")
            else: dev_pin_buf = ""; dev_pin_err_t = 0.95; play_snd(snd_hurt); haptic(120, 200)
        return True
    selected_trophy = None
    if action == "START": reset_new_game(); _set_state("PLAYING")
    elif action == "LOAD":
        if load_game(): _set_state("PLAYING")
    elif action == "INSTRUCTIONS": _set_state("INSTRUCTIONS")
    elif action == "OPTIONS": options_return_state = "MENU"; _set_state("OPTIONS")
    elif action == "OPTIONS_FROM_PAUSE": options_return_state = "PAUSED"; _set_state("OPTIONS")
    elif action == "OPEN_CTRL_MAP": _set_state("CTRL_MAPPING")
    elif action == "BACK_FROM_CTRL": _set_state("OPTIONS")
    elif action == "OPEN_DEV_PIN": _set_state("DEV_PIN")
    elif action == "BACK_FROM_DEV": _set_state("OPTIONS")
    elif action == "BACK_FROM_OPTIONS": _set_state(options_return_state)
    elif action == "BACK_TO_MENU": _set_state("MENU")
    elif action == "RESUME": _set_state("PLAYING")
    elif action == "SAVE": save_game(True)
    elif action == "MENU_FROM_PAUSE": save_game(False); _set_state("MENU")
    elif action == "TOGGLE_SOUND": game_settings["sound"] = not game_settings["sound"]; save_settings(); save_toast_timer = 1.2
    elif action == "TOGGLE_HAPTICS":
        if not ctrl_mgr.is_connected(): game_settings["haptics"] = not game_settings["haptics"]; save_settings(); save_toast_timer = 1.2
    elif action == "TOGGLE_SHAKE": game_settings["shake"] = not game_settings["shake"]; save_settings(); save_toast_timer = 1.2
    elif action == "TOGGLE_LIGHTING": game_settings["lighting"] = not game_settings["lighting"]; save_settings(); save_toast_timer = 1.2
    elif action == "TOGGLE_FPS": game_settings["fps"] = 30 if game_settings["fps"]==60 else 60; save_settings(); save_toast_timer = 1.2
    elif action.startswith("SET_HAPTIC_"):
        if not ctrl_mgr.is_connected(): game_settings["haptic_lvl"] = int(action[-1]); game_settings["haptics"] = True; save_settings(); save_toast_timer = 1.2; haptic(70, 255, force=True)
    elif action == "CTRL_TOGGLE_STICK":
        game_settings["ctrl_move_stick"] = "RIGHT" if game_settings["ctrl_move_stick"] == "LEFT" else "LEFT"; ctrl_preview_act = action; save_settings(); play_snd(snd_spark, 80)
    elif action == "CTRL_TOGGLE_DPAD":
        game_settings["ctrl_dpad_play"] = not game_settings["ctrl_dpad_play"]; ctrl_preview_act = action; save_settings(); play_snd(snd_spark, 80)
    elif action == "CTRL_TOGGLE_RUMBLE":
        game_settings["ctrl_rumble"] = not game_settings.get("ctrl_rumble", True); save_settings(); play_snd(snd_spark, 80)
        if game_settings["ctrl_rumble"]: ctrl_mgr.rumble(0.65, 0.65, 110, force=True)
    elif action.startswith("SET_CTRL_RUMBLE_"):
        game_settings["ctrl_rumble_lvl"] = int(action[-1]); game_settings["ctrl_rumble"] = True; save_settings(); ctrl_mgr.rumble(0.75, 0.75, 120, force=True)
    elif action.startswith("REBIND_"):
        act_k = action[7:]; ctrl_preview_act = action; ctrl_listening_action = None if ctrl_listening_action == act_k else act_k; play_snd(snd_spark, 80)
    elif action == "CTRL_RESET":
        game_settings["ctrl_move_stick"] = "LEFT"; game_settings["ctrl_dpad_play"] = False
        game_settings["ctrl_rumble"] = True; game_settings["ctrl_rumble_lvl"] = 2
        game_settings["ctrl_bindings"] = {k: dict(v) for k, v in DEFAULT_CTRL_BINDINGS.items()}
        ctrl_listening_action = None; ctrl_preview_act = None; save_settings(); play_snd(snd_spark, 80); ctrl_mgr.rumble(0.45, 0.75, 110)
    elif action == "DELETE_SAVE": delete_save_file(); save_toast_timer = 1.2
    elif action.startswith("DEV_PB_"): apply_dev_preset(int(action[-1]))
    elif action == "DEV_QUEEN_LOOP":
        clear_boss_side_effects(); door_open_progress = 1.0; play_snd(snd_door)
        active_boss = GoldenQueenBoss((MIN_X+MAX_X)//2, MIN_Y-70, phase=1, loop_tier=queen_rematch_kills + 1); _set_state("PLAYING")
    elif action == "DEV_SPAWN_MANTIS":
        clear_boss_side_effects(); mantis_leaf_omen = None; scout_wasp = None
        active_boss = EmperorMantis(CAM_X, CAM_Y); _set_state("PLAYING")
    elif action == "DEV_SPAWN_VESPA":
        clear_boss_side_effects(); mantis_leaf_omen = None; scout_wasp = None
        active_boss = VespaSovereign(CAM_X, MIN_Y + 115); _set_state("PLAYING")
    elif action == "DEV_OMEN_MANTIS":
        play_time_ms = 12000.0; weather.set_weather("CLEAR", 0.0); active_boss = None; scout_wasp = None
        mantis_leaf_omen = CanopyLeafOmen(22.0); _set_state("PLAYING")
    elif action == "DEV_OMEN_VESPA":
        play_time_ms = 56000.0; weather.set_weather("CLEAR", 0.0); active_boss = None; mantis_leaf_omen = None
        scout_wasp = ScoutWasp(); _set_state("PLAYING")
    elif action == "DEV_NIGHT_RAIN": play_time_ms = 72000.0; weather.set_weather("RAIN", 45.0); _set_state("PLAYING")
    elif action == "DEV_DAY_SAND": play_time_ms = 12000.0; weather.set_weather("SAND", 35.0); _set_state("PLAYING")
    elif action == "DEV_RESET_TG":
        taragoliath_defeated = False; taragoliath_summon_timer = 0.0
        if active_boss is not None and getattr(active_boss, "is_taragoliath", False): active_boss = None
        silk_traps = []; spider_projectiles = []; scorpion.cocoon_timer = 0.0; scorpion.webbed_timer = 0.0
        scorpion.hp = scorpion.max_hp; play_time_ms = 72000.0; weather.set_weather("RAIN", 45.0); _set_state("PLAYING")
    elif action == "DEV_DROP_TG":
        if teaser_spider is None: teaser_spider = TeaserSpider(corner_idx=random.randint(0,3), instant_hidden=True)
        silk_traps = []; spider_projectiles = []; scorpion.cocoon_timer = 0.0
        active_boss = TaraGoliathBoss(WIDTH*0.5, MIN_Y + (MAX_Y - MIN_Y)*0.44); _set_state("PLAYING")
    elif action == "DEV_SPAWN_CP": centipedes[:] = [Centipede(scorpion.segments[0].x, scorpion.segments[0].y)]; _set_state("PLAYING")
    elif action == "DEV_SPAWN_SCARAB": scarab_rollers.append(ScarabRoller()); _set_state("PLAYING")
    elif action == "DEV_HEAL_DNA":
        scorpion.hp = scorpion.max_hp; scorpion.hunger = scorpion.max_hunger; scorpion.poison_timer = scorpion.webbed_timer = scorpion.cocoon_timer = 0.0; dna_collected = 100; _set_state("PLAYING")
    elif action == "DEV_MAGMA": scorpion.is_magma = True; scorpion.magma_timer = 600.0; scorpion.heat = scorpion.max_heat; _set_state("PLAYING")
    elif action == "DEV_GOD": god_mode = not god_mode
    elif action == "QUIT": return False
    return True

def handle_back_action():
    global is_user_touching, ctrl_listening_action, show_live_stats, ctrl_leap_held
    if ctrl_listening_action is not None:
        ctrl_listening_action = None; play_snd(snd_catch, 80); return
    if game_state == "PLAYING":
        is_user_touching = False; show_live_stats = False; ctrl_leap_held = False
        if scorpion.leap_state in ("charging", "aiming"): scorpion.leap_state = None; scorpion.leap_charge = 0.0
        _set_state("PAUSED")
    elif game_state == "PAUSED": _set_state("PLAYING")
    elif game_state in ("CTRL_MAPPING", "DEV_EDIT", "DEV_PIN"): _set_state("OPTIONS")
    elif game_state == "OPTIONS": _set_state(options_return_state)
    elif game_state in ("INSTRUCTIONS", "GAME_OVER"): _set_state("MENU")

def _dispatch_ctrl_gameplay_action(act, pressed):
    global show_live_stats, ctrl_leap_held, pending_screenshot
    if act == "SHARE" and pressed: pending_screenshot = True; return True
    if act == "OPTIONS" and pressed: handle_back_action(); return True
    if game_state != "PLAYING":
        if pressed:
            if act == "UI_CONFIRM" and active_buttons: return handle_ui_action(active_buttons[clamp(menu_focus, 0, len(active_buttons) - 1)][1])
            elif act == "UI_BACK": handle_back_action()
        return True
    if act == "STATS": show_live_stats = bool(pressed); return True
    if mercy_timer > 0 or scorpion.cocoon_timer > 0: return True
    head = scorpion.segments[0]
    if act == "SPEED_TOG" and pressed:
        scorpion.ctrl_sprint = not scorpion.ctrl_sprint; play_snd(snd_spark, 90); haptic(50, 130, low=0.28, high=0.58)
        spawn_float_text(head.x, head.y - 34, "CTRL: +50% SPRINT!" if scorpion.ctrl_sprint else "CTRL: 100% NORMAL", UI_GOLD if scorpion.ctrl_sprint else (168, 226, 255), 0.90, 38)
    elif act == "SLAM" and pressed: scorpion.trigger_slam(ants)
    elif act == "BURROW" and pressed:
        if scorpion.leap_state is None and not scorpion.is_feasting:
            if scorpion.is_burrowed: scorpion.unburrow()
            elif scorpion.hunger / scorpion.max_hunger > 0.45 and not scorpion.auto_hunting and scorpion.webbed_timer <= 0:
                scorpion.is_burrowed = True; play_snd(snd_burrow); emit_particles(head.x, head.y, (118,98,78), 14)
                haptic(80, 120, low=0.45, high=0.25); spawn_float_text(head.x, head.y - 26, "AMBUSH", (232,208,162), 0.82, 40)
            else: play_snd(snd_catch, 100); spawn_float_text(head.x, head.y - 26, "HUNGRY!", (242,128,102), 0.82, 34)
    elif act == "LEAP":
        if pressed:
            if scorpion.is_burrowed and scorpion.leap_state is None:
                scorpion.leap_state = "charging"; scorpion.leap_charge = 0.0; scorpion.leap_touch_start = (head.x, head.y); ctrl_leap_held = True
        elif ctrl_leap_held:
            ctrl_leap_held = False
            if scorpion.leap_state == "charging": scorpion.leap_state = None; scorpion.leap_charge = 0.0
            elif scorpion.leap_state == "aiming":
                ax, ay = scorpion.leap_aim_pos
                if math.hypot(ax - head.x, ay - head.y) < 35.0: ax, ay = clamp_x(head.x + math.cos(head.angle)*200.0, 28), clamp_y(head.y + math.sin(head.angle)*200.0, 28)
                scorpion.start_burrow_leap(ax, ay)
    return True

def _try_bind_listening(ev_type, ev_id, ev_val=None):
    global ctrl_listening_action
    if ctrl_listening_action is None: return False
    new_b = {"type": ev_type, "id": ev_id}
    if ev_type == "axis": new_b["dir"] = 1 if (ev_val is None or ev_val >= 0) else -1
    elif ev_type == "hat": new_b["val"] = tuple(ev_val)
    game_settings["ctrl_bindings"][ctrl_listening_action] = new_b
    ctrl_listening_action = None; save_settings(); play_snd(snd_spark, 80); ctrl_mgr.rumble(0.35, 0.70, 95, force=True); return True

# ==================== DIRECT LOW-RES WORLD RENDER & HUD ====================
def render_world_low(surf, is_night, day_blend, b_col, b_glow):
    cur_terr, soil_tint = (terrain_night, NIGHT_TINT) if is_night else ((terrain_dusk, DUSK_TINT) if day_blend < 0.65 else (terrain_day, DAY_TINT))
    surf.blit(cur_terr, (0, 0))
    if teaser_spider is not None: teaser_spider.draw_web_shadow_low(surf)
    for f in pheromone_trails:
        fade = max(0.0, f[2]/float(f[3])); px, py = _pt(f[0], f[1])
        surf.set_at((max(0,min(PW-1,px)), max(0,min(PH-1,py))), (int(52+(f[4][0]-52)*fade), int(42+(f[4][1]-42)*fade), int(38+(f[4][2]-38)*fade)))
    omen_hills = (queen_event_mode == "omen80")
    for h in anthills: h.draw_low(surf, soil_tint=soil_tint, golden_omen=omen_hills)
    bx0, by0 = _pt(MIN_X, MIN_Y); bx1, by1 = _pt(MAX_X, MAX_Y); bw, bh = bx1 - bx0, by1 - by0
    pygame.draw.rect(surf, UI_SH, (bx0-1, by0-1, bw+2, bh+2), 1); pygame.draw.rect(surf, b_col, (bx0, by0, bw, bh), 1)
    for cx, cy, sx, sy in ((bx0,by0,1,1),(bx1-1,by0,-1,1),(bx0,by1-1,1,-1),(bx1-1,by1-1,-1,-1)):
        pygame.draw.line(surf, UI_BORDER, (cx, cy), (cx + sx*7, cy), 2); pygame.draw.line(surf, UI_BORDER, (cx, cy), (cx, cy + sy*7), 2)
        safe_set_at(surf, cx+sx, cy+sy, UI_GOLD if (queen_defeated or taragoliath_defeated) else b_glow)
    dx, ds = (MIN_X+MAX_X)//2 - 85, int(85*door_open_progress)
    gate_gold = (queen_event_mode in ("omen50","omen80") or (queen_event_mode=="dread5s" and queen_event_timer>5.0))
    gc = UI_GOLD if gate_gold else b_glow
    pygame.draw.line(surf, gc, _pt(dx,MIN_Y), _pt(dx+85-ds,MIN_Y), 2); pygame.draw.line(surf, gc, _pt(dx+85+ds,MIN_Y), _pt(dx+170,MIN_Y), 2)
    if gate_gold and ds > 4: pygame.draw.rect(surf, (252,232,128), _lrc(dx+85-ds, MIN_Y-PX, ds*2, PX*3))
    for gc_e in ground_cracks: gc_e.draw_low(surf, soil_tint=soil_tint)
    for st in silk_traps: st.draw_low(surf)
    for al in alarm_rings:
        fade = max(0.0, 1.0-al[2]/float(al[3]))
        pygame.draw.circle(surf, (int(52+(al[4][0]-52)*fade), int(42+(al[4][1]-42)*fade), int(38+(al[4][2]-38)*fade)), _pt(al[0],al[1]), _lr(al[2]), 1)
    for fp in footprints: fp.draw_low(surf)
    for dr in blood_drops: dr.draw_low(surf)
    for w in shockwaves: pygame.draw.circle(surf, w[4], _pt(w[0],w[1]), _lr(w[2]), 1)
    for d in dna_pickups: d.draw_low(surf)
    for nug in big_nuggets: nug.draw_low(surf)
    for bl in scarab_balls: bl.draw_low(surf)
    for cat in caterpillars: cat.draw_low(surf)
    for lb in ladybugs:
        if lb.flight_state != "flying": lb.draw_low(surf)
    for cp in centipedes: cp.draw_low(surf)
    for ant in ants: ant.draw_shadow_low(surf)
    for ant in ants: ant.draw_legs_low(surf)
    for ant in sorted(ants, key=lambda a: a.y): ant.draw_body_low(surf)
    if teaser_spider is not None:
        if teaser_spider.state in ("hiding", "hidden"): teaser_spider.draw_spider_low(surf); teaser_spider.draw_web_low(surf, soil_tint); teaser_spider.draw_hidden_eyes_low(surf)
        else: teaser_spider.draw_web_low(surf, soil_tint); teaser_spider.draw_spider_low(surf); teaser_spider.draw_overhead_thread_low(surf, soil_tint)

    boss_is_air = (active_boss is not None and getattr(active_boss, "is_vespa", False) and active_boss.z > 20.0)
    big_q = [(sc_r.y, sc_r) for sc_r in scarab_rollers]
    if active_boss and not boss_is_air: big_q.append((active_boss.y, active_boss))
    if scorpion.leap_state != "leaping" and scorpion.cocoon_timer <= 0: big_q.append((scorpion.segments[0].y, scorpion))
    big_q.sort(key=lambda it: it[0])
    for _, ent in big_q:
        if ent is scorpion: ent.draw_low(surf, soil_tint=soil_tint)
        else: ent.draw_low(surf)
    if scorpion.cocoon_timer > 0: scorpion.draw_cocoon_low(surf)
    elif scorpion.leap_state == "leaping": scorpion.draw_low(surf, soil_tint=soil_tint)
    elif scorpion.leap_state in ("charging", "aiming"): scorpion.draw_leap_aim_low(surf)
    if boss_is_air: active_boss.draw_low(surf)
    draw_extra_boss_hazards_low(surf)
    if scout_wasp is not None: scout_wasp.draw_low(surf)
    if mantis_leaf_omen is not None: mantis_leaf_omen.draw_low(surf)
    for lb in ladybugs:
        if lb.flight_state == "flying": lb.draw_low(surf)
    for fl in fireflies: fl.draw_low(surf)
    for prj in boss_projectiles:
        px_l, py_l = _pt(prj[0], prj[1]); pygame.draw.rect(surf, prj[6], (px_l-2, py_l-2, 4, 4)); pygame.draw.rect(surf, (254,250,236), (px_l-1, py_l-1, 2, 2))
    for spj in spider_projectiles:
        sx_l, sy_l = _pt(spj[0], spj[1]); pygame.draw.circle(surf, (176, 172, 196), (sx_l, sy_l), 3); pygame.draw.circle(surf, (248, 246, 254), (sx_l, sy_l), 2)
    for pt in particles:
        sz = max(1, int(1.8*(pt[4]/pt[5]))); px_l, py_l = _pt(clamp_x(pt[0]), clamp_y(pt[1])); pygame.draw.rect(surf, pt[6], (px_l-sz//2, py_l-sz//2, sz, sz))
    if not is_night and weather.mode == "CLEAR":
        for dm in day_motes: px_l, py_l = _pt(dm[0], dm[1]); safe_set_at(surf, px_l, py_l, (192,178,152))
    weather.draw_low(surf)
    if game_settings["lighting"]:
        gate_cx = (MIN_X + MAX_X) // 2
        if queen_event_mode == "omen50": stamp_gate_golden_light(surf, gate_cx, MIN_Y, 134, 0.9 + 0.35*math.sin(pygame.time.get_ticks()*0.01))
        elif queen_event_mode == "omen80":
            stamp_gate_golden_light(surf, gate_cx, MIN_Y, 182, 1.3)
            for h in anthills:
                if h.active: stamp_glow(surf, h.x, h.y, 70, UI_GOLD, 0.30)
        elif queen_event_mode == "dread5s" and queen_event_timer > 5.0: stamp_gate_golden_light(surf, gate_cx, MIN_Y, 220, 1.35)
        if is_night:
            for fl in fireflies: stamp_glow(surf, fl.x, fl.y, 34 if fl.is_rare else 24, fl.color, 0.32 if fl.is_rare else 0.24)
        else:
            for fl in fireflies:
                if fl.is_rare: stamp_glow(surf, fl.x, fl.y, 34, fl.color, 0.22)
        for d in dna_pickups: stamp_glow(surf, d.x, d.y, 34, (82,224,128), 0.24)
        for prj in boss_projectiles: stamp_glow(surf, prj[0], prj[1], 30, prj[6], 0.28)
        for sc_r in scarab_rollers:
            if sc_r.is_gold: stamp_glow(surf, sc_r.x, sc_r.y, 62, UI_GOLD, 0.24)
        for bl in scarab_balls:
            if bl.is_gold: stamp_glow(surf, bl.x, bl.y, 44, UI_GOLD, 0.24)
        if scorpion.poison_timer > 0 and not scorpion.is_magma and mercy_timer <= 0: h0 = scorpion.segments[0]; stamp_glow(surf, h0.x, h0.y, 64, UI_VENOM, 0.22)
        if active_boss:
            if getattr(active_boss, "is_golden_queen", False): stamp_glow(surf, active_boss.x, active_boss.y, 148 if active_boss.phase>=2 else 124, UI_GOLD, 0.26)
            elif getattr(active_boss, "is_taragoliath", False): stamp_glow(surf, active_boss.x, active_boss.y, 118 if active_boss.phase>=3 else 96, (218, 92, 54), 0.24)
            elif getattr(active_boss, "is_vespa", False): stamp_glow(surf, active_boss.x, active_boss.y - active_boss.z*0.65, 96, active_boss.spec["c_main"], 0.24)
            elif getattr(active_boss, "is_mantis", False): stamp_glow(surf, active_boss.x, active_boss.y, 108, active_boss.spec["c_main"], 0.22)
            else: stamp_glow(surf, active_boss.x, active_boss.y, int(round(74*active_boss.scale/8))*8, active_boss.spec["c_main"], 0.22)
    if mercy_timer > 0: surf.blit(low_mercy_overlay, (0, 0))

def render_hud(is_night, day_blend, active_hill_count):
    global pause_btn_rect
    p = max(2, UI_P//2)
    pygame.draw.rect(screen, UI_BG, (0,0,WIDTH,HUD_BAR_HEIGHT)); pygame.draw.rect(screen, UI_RIBBON, (0,0,WIDTH,HUD_ROW2_Y-p*2))
    pygame.draw.rect(screen, UI_SH, (0,HUD_ROW2_Y-p*2,WIDTH,p)); pygame.draw.rect(screen, UI_SH, (0,HUD_BAR_HEIGHT-p*2,WIDTH,p*2)); pygame.draw.rect(screen, get_border_tuple(), (0,HUD_BAR_HEIGHT-p,WIDTH,p))
    poisoned = (scorpion.poison_timer > 0 and not scorpion.is_magma)
    if scorpion.cocoon_timer > 0: badge_txt, badge_bg = "SILK", (152, 148, 172)
    elif scorpion.is_magma: badge_txt, badge_bg = "MAGMA", UI_ACCENT
    elif scorpion.webbed_timer > 0: badge_txt, badge_bg = "WEB", (128, 128, 152)
    elif poisoned: badge_txt, badge_bg = "POISON", (44, 152, 62)
    elif scorpion.frenzy_tier >= 3: badge_txt, badge_bg = "APEX", UI_GOLD
    elif scorpion.is_overdrive: badge_txt, badge_bg = "OD", UI_CRIMSON
    else: badge_txt, badge_bg = "EVO", UI_PLUM
    bh_r1 = HUD_ROW1_H; bw, bh = draw_pixel_badge(screen, HUD_PAD_X, HUD_ROW1_Y, badge_txt, p, badge_bg, fixed_h=bh_r1)
    pw_btn = max(46, min(56, int(50*UI_S))); px_btn = WIDTH - HUD_PAD_X - pw_btn
    pause_btn_rect = pygame.Rect(px_btn, HUD_ROW1_Y, pw_btn, bh_r1); draw_pixel_box(screen, pause_btn_rect, p, UI_PANEL, border=UI_BORDER, hi=UI_HI, notch=1)
    bhp_i = max(12, bh_r1 - p*6); py_p = HUD_ROW1_Y + (bh_r1 - bhp_i)//2; bar_w = max(4, p + 2)
    pygame.draw.rect(screen, UI_TEXT, (px_btn + pw_btn//2 - bar_w - max(2, p), py_p, bar_w, bhp_i)); pygame.draw.rect(screen, UI_TEXT, (px_btn + pw_btn//2 + max(2, p), py_p, bar_w, bhp_i))
    phase_name = "NIGHT" if is_night else ("DAY" if day_blend>0.65 else "DUSK")
    cycle_col = (132,186,236) if is_night else (UI_GOLD if day_blend>0.65 else (238,152,118))
    cp_w = font_badge.size(phase_name)[0]+int(28*UI_S); cp_x = px_btn-p*3-cp_w
    draw_pixel_box(screen, pygame.Rect(cp_x, HUD_ROW1_Y, cp_w, bh_r1), p, UI_PANEL, border=UI_BORDER, notch=1)
    draw_cycle_icon(screen, cp_x+int(12*UI_S), HUD_ROW1_Y+bh_r1//2, max(5, int(6*UI_S)), phase_name)
    draw_text_shadow(screen, font_badge, phase_name, (cp_x+int(23*UI_S), HUD_ROW1_Y+(bh_r1-font_badge.get_height())//2), cycle_col, UI_SH, off=1)
    w_mode = weather.mode
    w_lbl, w_icon, w_col = (("RAIN", "w_rain", (118, 204, 246)) if w_mode=="RAIN" else (("GUST", "w_sand", (236, 188, 96)) if w_mode=="SAND" else ("CLEAR", "w_clear", (184, 188, 204))))
    wp_w = font_badge.size(w_lbl)[0] + int(27*UI_S); wp_x = cp_x - p*3 - wp_w
    draw_pixel_box(screen, pygame.Rect(wp_x, HUD_ROW1_Y, wp_w, bh_r1), p, UI_PANEL, border=w_col if w_mode!="CLEAR" else UI_BORDER, notch=1)
    blit_pixel_icon(screen, w_icon, wp_x + int(12*UI_S), HUD_ROW1_Y + bh_r1//2, scale=max(1, int(round(2.0*UI_S))), center=True)
    draw_text_shadow(screen, font_badge, w_lbl, (wp_x + int(23*UI_S), HUD_ROW1_Y+(bh_r1-font_badge.get_height())//2), w_col, UI_SH, off=1)
    title_x = HUD_PAD_X+bw+p*4
    if scorpion.is_crowned:
        csc = max(2, int(bh_r1/10.5))
        if game_settings["lighting"]: blit_hud_banded_glow(screen, title_x+4*csc, HUD_ROW1_Y+bh_r1//2, 18, UI_GOLD, strength=0.36 if ((pygame.time.get_ticks()//320)%2==0) else 0.24)
        cw_i, _ = blit_pixel_icon(screen, "crown", title_x, HUD_ROW1_Y+(bh_r1-8*csc)//2, scale=csc); title_x += cw_i+p*4
    lvl_tag = f"{scorpion.evo_level}★" if scorpion.evo_level > 100 else str(scorpion.evo_level)
    title_str = f"LVL {lvl_tag} · APEX TITAN"
    ft = fit_font(title_str, max(48, wp_x-title_x-p*3), font_title_size, 9, True)
    t_col = UI_VENOM if poisoned else (UI_GOLD if scorpion.is_crowned else (UI_ACCENT if scorpion.is_magma else (UI_CRIMSON if scorpion.is_overdrive else UI_TEXT)))
    draw_text_shadow(screen, ft, title_str, (title_x, HUD_ROW1_Y+(bh_r1-ft.get_height())//2), t_col, UI_SH, off=1)
    gap_col = max(10, int(14*UI_S)); col_w = (WIDTH-HUD_PAD_X*2-gap_col)//2; full_w = WIDTH-HUD_PAD_X*2; lx, rx = HUD_PAD_X, HUD_PAD_X+col_w+gap_col
    hp_pct = max(0.0, scorpion.hp/scorpion.max_hp); hp_low = hp_pct<0.35 and (pygame.time.get_ticks()//180)%2==0
    draw_gloss_bar(screen, lx, HUD_ROW2_Y, col_w, HUD_BAR_H, hp_pct, (24,46,28) if poisoned else (46,26,32), (68,192,82) if poisoned else ((218,86,94) if hp_low else UI_CRIMSON), UI_VENOM if poisoned else UI_BORDER, (148,242,138) if poisoned else (212,112,118), "HP", f"{int(scorpion.hp)}/{int(scorpion.max_hp)}" + (" ★" if god_mode else ""), icon="heart")
    hung_pct = scorpion.hunger/scorpion.max_hunger
    st_txt = f"SILK {int(math.ceil(scorpion.cocoon_timer))}s" if scorpion.cocoon_timer > 0 else (f"WEB {int(math.ceil(scorpion.webbed_timer))}s" if scorpion.webbed_timer > 0 else (f"PSN {int(math.ceil(scorpion.poison_timer))}s" if poisoned else ("BURROW" if scorpion.is_burrowed else ("HUNT" if scorpion.auto_hunting else ("FAST" if (ctrl_mgr.is_connected() and scorpion.ctrl_sprint and not is_user_touching) else ("OD" if scorpion.is_overdrive else "ACT"))))))
    draw_gloss_bar(screen, lx, HUD_ROW3_Y, col_w, HUD_BAR_H, hung_pct, (46,36,26), UI_ACCENT if scorpion.is_overdrive else (188,138,48), UI_BORDER, (226,184,96), "HUNGER", f"{int(hung_pct*100)}% {st_txt}")
    heat_pct = min(1.0, scorpion.heat/scorpion.max_heat)
    draw_gloss_bar(screen, rx, HUD_ROW2_Y, col_w, HUD_BAR_H, heat_pct, (46,30,24), UI_GOLD if scorpion.is_magma else UI_ACCENT, UI_BORDER, (242,198,108), "MAGMA" if scorpion.is_magma else "HEAT", "MELTDOWN!" if scorpion.is_magma else f"{int(heat_pct*100)}%", icon="flame")
    slam_r = pygame.Rect(rx, HUD_ROW3_Y, col_w, HUD_BAR_H); draw_pixel_box(screen, slam_r, p, (28,42,34), border=UI_CRIMSON if scorpion.dna_fail_timer>0 else UI_BORDER, notch=1)
    slams_avail = dna_collected // SLAM_COST; lbl_sw = max(56, int(62*UI_S)); sa_x, sa_w = rx+lbl_sw, max(36, col_w-lbl_sw-max(38, int(42*UI_S))); seg_w = max(4, (sa_w-p*8)//5)
    for si in range(5):
        sx_i, sy_i, sh_i = sa_x+si*(seg_w+p*2), HUD_ROW3_Y+p*2, HUD_BAR_H-p*4
        if si < slams_avail: pygame.draw.rect(screen,(78,178,102),(sx_i,sy_i,seg_w,sh_i)); pygame.draw.rect(screen,(148,224,164),(sx_i,sy_i,seg_w,max(2,sh_i//3)))
        elif si == slams_avail:
            pygame.draw.rect(screen,(22,34,28),(sx_i,sy_i,seg_w,sh_i)); pt = (dna_collected%SLAM_COST)/float(SLAM_COST)
            if pt > 0.05: pygame.draw.rect(screen,UI_SAGE,(sx_i,sy_i,max(2,int(seg_w*pt)),sh_i))
        else: pygame.draw.rect(screen,(20,30,24),(sx_i,sy_i,seg_w,sh_i))
    tys = HUD_ROW3_Y+(HUD_BAR_H-font_label.get_height())//2
    draw_text_shadow(screen, font_label, "SLAM", (rx+p*3, tys), (244,118,118) if scorpion.dna_fail_timer>0 else (196,236,202), UI_SH, off=1)
    draw_text_shadow(screen, font_value, f"{dna_collected}", (rx+col_w-p*3, tys), (156,232,172), UI_SH, align_right=True, off=1)
    fm = scorpion.get_frenzy_mults(); ft_i = fm["tier"]
    ff, fsh = ((UI_PLUM,(162,118,182)) if ft_i==0 else (((196,134,48),(232,184,98)) if ft_i==1 else (((184,74,166),(224,138,208)) if ft_i==2 else ((UI_GOLD if (pygame.time.get_ticks()//120)%2==0 else UI_ACCENT),(248,230,152)))))
    draw_gloss_bar(screen, lx, HUD_ROW4_Y, full_w, HUD_BAR_H, max(0.0,min(1.0,scorpion.frenzy/100)), (42,30,50), ff, UI_BORDER, fsh, f"FRENZY · {fm['label']}", f"{fm['tag']} · {int(scorpion.frenzy)}% · SPD+{int((fm['speed']-1)*100)}%", ticks=(0.25,0.60,0.90), icon="bolt")
    row5_r = pygame.Rect(lx, HUD_ROW5_Y, full_w, HUD_ROW5_H)
    if active_boss:
        bc = active_boss.spec["c_main"]
        is_gq = getattr(active_boss, "is_golden_queen", False); is_tg = getattr(active_boss, "is_taragoliath", False)
        is_m = getattr(active_boss, "is_mantis", False); is_v = getattr(active_boss, "is_vespa", False)
        bg5 = (48,36,20) if (is_gq or is_v) else ((28,44,32) if is_m else ((46,24,20) if is_tg else (48,26,34)))
        draw_pixel_box(screen, row5_r, p, bg5, border=bc, notch=1)
        if is_tg: bl = f"TARAGOLIATH{('', ' · BROOD WRATH!', ' · NIGHTMARE!')[max(0, min(2, active_boss.phase - 1))]}"
        elif is_m: bl = f"EMPEROR MANTIS{' · BLOOD!' if active_boss.phase>=2 else ''}{' · RICOCHET!' if active_boss.state=='crossed_guard' else ''}"
        elif is_v: bl = f"VESPA SOVEREIGN{' · SWARM!' if active_boss.phase>=2 else ''}{' · GROUNDED!' if active_boss.stun_t>0 else ''}"
        elif is_gq: bl = f"GOLDEN QUEEN{f' L{active_boss.loop_tier}' if active_boss.loop_tier > 0 else ''}{' · WRATH!' if active_boss.phase>=2 else ''}"
        else: bl = f"BOSS: {active_boss.spec['name']} (x{active_boss.growth_factor:.2f}){' · FEEDING!' if active_boss.eat_timer>0 else (' · ATTACK!' if active_boss.telegraph_timer>0 else '')}"
        bw2 = max(90, int(WIDTH*0.28)); fb = fit_font(bl, max(80, full_w-bw2-int(34*UI_S)), max(12, int(14*UI_S)), 9, True)
        isc5 = max(1, (HUD_ROW5_H-p*4)//8)
        ic5 = "crown" if is_gq else ("trophy_m" if is_m else ("trophy_v" if is_v else ("trophy_t" if is_tg else "boss")))
        blit_pixel_icon(screen, ic5, lx+p*3, row5_r.y+(HUD_ROW5_H-8*isc5)//2, scale=isc5)
        draw_text_shadow(screen, fb, bl, (lx+int(28*UI_S), HUD_ROW5_Y+(HUD_ROW5_H-fb.get_height())//2), bc, UI_SH, off=1)
        bx2, by2, bh2 = WIDTH-HUD_PAD_X-bw2-p*3, HUD_ROW5_Y+p*2, HUD_ROW5_H-p*4; pygame.draw.rect(screen, (24,16,22), (bx2,by2,bw2,bh2))
        br = max(0.0, active_boss.hp/float(active_boss.max_hp))
        if br > 0: pygame.draw.rect(screen, (238, 62, 72) if (is_tg and active_boss.phase>=3) else bc, (bx2+p, by2+p, max(p, int((bw2-p*2)*br)), bh2-p*2))
    else:
        draw_pixel_box(screen, row5_r, p, UI_PANEL, border=UI_RIBBON, notch=1)
        lw = draw_text_shadow(screen, font_label, f"ANTHILLS {active_hill_count}/8", (lx+p*3, HUD_ROW5_Y+(HUD_ROW5_H-font_label.get_height())//2), UI_TEXT, UI_SH, off=1)
        dsx, dyd, dst, sq = lx+p*12+lw, HUD_ROW5_Y+HUD_ROW5_H//2, max(14, int(19*UI_S)), max(8, p*4)
        for hi, hill in enumerate(anthills):
            dxh = dsx+hi*dst
            if hill.active:
                pygame.draw.rect(screen, UI_SH, (dxh-sq//2-1, dyd-sq//2-1, sq+2, sq+2)); pygame.draw.rect(screen, hill.theme["dot"], (dxh-sq//2, dyd-sq//2, sq, sq))
                pygame.draw.rect(screen, UI_TEXT, (dxh-sq//2, dyd-sq//2, max(2,sq//3), max(2,sq//3)))
                if hill.needs_repair and (pygame.time.get_ticks()//220)%2==0: pygame.draw.rect(screen, UI_ACCENT, (dxh-sq//2-3, dyd-sq//2-3, sq+6, sq+6), 2)
            else: pygame.draw.rect(screen, UI_BG, (dxh-sq//2, dyd-sq//2, sq, sq)); pygame.draw.rect(screen, hill.theme["dot"], (dxh-sq//2, dyd-sq//2, sq, sq), 2)
        if bosses_defeated >= 5:
            draw_text_shadow(screen, font_label, "APEX OVERLORD" if taragoliath_defeated else "GOLDEN AGE", (WIDTH-HUD_PAD_X-p*3, HUD_ROW5_Y+(HUD_ROW5_H-font_label.get_height())//2), UI_GOLD, UI_SH, align_right=True, off=1)

# ==================== MAIN LOOP (ANDROID TOUCH + DUALSENSE, ZERO PC COMMANDS!) ====================
BACK_KEY = getattr(pygame, "K_AC_BACK", None)
running, menu_clock_sec = True, 0.0

while running:
    target_fps = game_settings["fps"] if game_state == "PLAYING" else 30
    dt_sec = min(0.05, max(0.001, clock.tick(target_fps) / 1000.0))
    dt60 = dt_sec * 60.0; menu_clock_sec += dt_sec
    if save_toast_timer > 0: save_toast_timer = max(0.0, save_toast_timer - dt_sec)
    if shot_flash > 0: shot_flash = max(0.0, shot_flash - dt_sec * 3.8)
    if shot_toast > 0: shot_toast = max(0.0, shot_toast - dt_sec)
    if dev_pin_err_t > 0: dev_pin_err_t = max(0.0, dev_pin_err_t - dt_sec)

    if game_state == "LOADING":
        for event in pygame.event.get():
            if event.type == pygame.QUIT: running = False
            elif event.type == pygame.JOYDEVICEADDED: ctrl_mgr.on_device_added(event.device_index)
            elif event.type == pygame.JOYDEVICEREMOVED: ctrl_mgr.on_device_removed(event.instance_id)
        if not running: break
        loading_timer -= dt_sec; screen.blit(loading_bg_surf, (0, 0)); pygame.display.flip()
        if loading_timer <= 0.0: _set_state("MENU")
        continue

    ctrl_mgr.poll(dt_sec)
    update_border_color(menu_clock_sec, active_boss if game_state in ("PLAYING","PAUSED") else None, dt_sec)

    if ctrl_mgr.is_connected():
        if game_state in ("PLAYING", "PAUSED"): ctrl_mgr.set_led(scorpion.active_led_rgb)
        elif game_state == "GAME_OVER": ctrl_mgr.set_led((180, 22, 32))
        else: ctrl_mgr.set_led((110, 170, 255))

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            if game_state in ("PLAYING","PAUSED"): save_game(False)
            running = False
        elif event.type == pygame.JOYDEVICEADDED: ctrl_mgr.on_device_added(event.device_index)
        elif event.type == pygame.JOYDEVICEREMOVED:
            ctrl_mgr.on_device_removed(event.instance_id)
            if not ctrl_mgr.is_connected():
                show_live_stats = False; ctrl_leap_held = False
                if scorpion.leap_state in ("charging", "aiming") and not is_user_touching:
                    scorpion.leap_state = None; scorpion.leap_charge = 0.0
        elif BACK_KEY and event.type == pygame.KEYDOWN and event.key == BACK_KEY:
            handle_back_action()
        elif event.type == pygame.JOYBUTTONDOWN:
            iid, btn = event.instance_id, event.button
            if iid not in ctrl_mgr.joys: continue
            ctrl_mgr.input_mode = "CONTROLLER"; role = ctrl_mgr.special_button_role(iid, btn)
            if ctrl_listening_action is not None:
                if role in ("OPTIONS", "SHARE", "L3", "R3") or ctrl_mgr.is_dpad_button(iid, btn): play_snd(snd_catch, 100)
                else: _try_bind_listening("btn", btn)
                continue
            if role == "OPTIONS": _dispatch_ctrl_gameplay_action("OPTIONS", True); continue
            if role == "SHARE": _dispatch_ctrl_gameplay_action("SHARE", True); continue
            if ctrl_mgr.is_active_sprint_button(iid, btn): _dispatch_ctrl_gameplay_action("SPEED_TOG", True); continue
            if ctrl_mgr.is_dpad_button(iid, btn): continue
            if game_state == "PLAYING":
                for act in ("SLAM", "BURROW", "LEAP", "STATS"):
                    if ctrl_mgr.matches_binding(act, "btn", btn): _dispatch_ctrl_gameplay_action(act, True)
            else:
                if ctrl_mgr.matches_binding("UI_CONFIRM", "btn", btn):
                    if not _dispatch_ctrl_gameplay_action("UI_CONFIRM", True): running = False
                elif ctrl_mgr.matches_binding("UI_BACK", "btn", btn): _dispatch_ctrl_gameplay_action("UI_BACK", True)
        elif event.type == pygame.JOYBUTTONUP:
            iid, btn = event.instance_id, event.button
            if iid not in ctrl_mgr.joys: continue
            for act in ("LEAP", "STATS"):
                if ctrl_mgr.matches_binding(act, "btn", btn): _dispatch_ctrl_gameplay_action(act, False)
        elif event.type == pygame.JOYAXISMOTION:
            iid, ax, val = event.instance_id, event.axis, event.value
            if iid not in ctrl_mgr.joys or ax not in (2, 4, 5): continue
            key = (iid, ax); was_rested = ctrl_mgr.axis_rested.get(key, False)
            if val < 0.25: ctrl_mgr.axis_rested[key] = True
            was_act = ctrl_mgr.axis_active.get(key, False); is_act = (val > 0.52) if not was_act else (val > 0.28)
            if is_act != was_act:
                ctrl_mgr.axis_active[key] = is_act
                if is_act and was_rested:
                    ctrl_mgr.input_mode = "CONTROLLER"
                    if ctrl_listening_action is not None: _try_bind_listening("axis", ax, 1); continue
                    if game_state == "PLAYING":
                        for act in ("STATS", "SLAM", "BURROW", "LEAP"):
                            if ctrl_mgr.matches_binding(act, "axis", ax, 1): _dispatch_ctrl_gameplay_action(act, True)
                    else:
                        if ctrl_mgr.matches_binding("UI_CONFIRM", "axis", ax, 1):
                            if not _dispatch_ctrl_gameplay_action("UI_CONFIRM", True): running = False
                        elif ctrl_mgr.matches_binding("UI_BACK", "axis", ax, 1): _dispatch_ctrl_gameplay_action("UI_BACK", True)
                elif not is_act:
                    for act in ("STATS", "LEAP"):
                        if ctrl_mgr.matches_binding(act, "axis", ax, 1): _dispatch_ctrl_gameplay_action(act, False)
        elif event.type == pygame.JOYHATMOTION:
            iid, val = event.instance_id, event.value
            if iid not in ctrl_mgr.joys: continue
            ctrl_mgr.input_mode = "CONTROLLER"
            if val != (0, 0) and ctrl_listening_action is not None: _try_bind_listening("hat", 0, val); continue
            if game_state == "PLAYING":
                for act in ("SLAM", "BURROW", "LEAP", "STATS"):
                    if val != (0, 0) and ctrl_mgr.matches_binding(act, "hat", 0, val): _dispatch_ctrl_gameplay_action(act, True)
                    elif val == (0, 0) and act in ("LEAP", "STATS"):
                        b = game_settings["ctrl_bindings"].get(act)
                        if b and b.get("type") == "hat": _dispatch_ctrl_gameplay_action(act, False)
        elif event.type == pygame.MOUSEBUTTONDOWN:
            ctrl_mgr.input_mode = "TOUCH"
            if game_state == "PLAYING":
                if pause_btn_rect.inflate(16, 16).collidepoint(event.pos):
                    is_user_touching = False; show_live_stats = False; ctrl_leap_held = False
                    if scorpion.leap_state in ("charging", "aiming"): scorpion.leap_state = None; scorpion.leap_charge = 0.0
                    _set_state("PAUSED")
                elif mercy_timer <= 0 and scorpion.leap_state != "leaping" and scorpion.cocoon_timer <= 0:
                    is_user_touching = True; scorpion.ambush_timer = 0.0; scorpion.auto_hunt_target = None
                    if scorpion.is_burrowed and scorpion.leap_state is None:
                        scorpion.leap_state = "charging"; scorpion.leap_charge = 0.0; scorpion.leap_touch_start = event.pos
                    else:
                        now_ms = pygame.time.get_ticks()
                        if now_ms-last_click_time < DOUBLE_CLICK_THRESH: scorpion.trigger_slam(ants)
                        last_click_time = now_ms; target_x, target_y = clamp_x(event.pos[0]), clamp_y(event.pos[1])
            else:
                if game_state == "OPTIONS" and not ctrl_mgr.is_connected() and haptic_bar_rect.collidepoint(event.pos):
                    dragging_haptic = True; game_settings["haptics"] = True; _apply_haptic_lvl_from_x(event.pos[0])
                elif game_state == "CTRL_MAPPING" and ctrl_rumble_bar_rect.collidepoint(event.pos):
                    dragging_ctrl_rumble = True; game_settings["ctrl_rumble"] = True; _apply_ctrl_rumble_lvl_from_x(event.pos[0])
                else:
                    hit_btn = False
                    for rect, act in active_buttons:
                        if rect.collidepoint(event.pos):
                            hit_btn = True
                            if not handle_ui_action(act): running = False
                            break
                    if not hit_btn:
                        if game_state == "PAUSED" and selected_trophy is not None: selected_trophy = None
                        elif game_state == "CTRL_MAPPING": ctrl_listening_action = None; ctrl_preview_act = None
        elif event.type == pygame.MOUSEMOTION:
            if game_state == "PLAYING" and is_user_touching and mercy_timer <= 0 and scorpion.cocoon_timer <= 0:
                if scorpion.leap_state == "charging":
                    if math.hypot(event.pos[0]-scorpion.leap_touch_start[0], event.pos[1]-scorpion.leap_touch_start[1]) > 24.0:
                        scorpion.leap_state = None; scorpion.leap_charge = 0.0; scorpion.unburrow(); target_x, target_y = clamp_x(event.pos[0]), clamp_y(event.pos[1])
                elif scorpion.leap_state == "aiming": scorpion._set_leap_aim(event.pos[0], event.pos[1])
                elif scorpion.leap_state is None: target_x, target_y = clamp_x(event.pos[0]), clamp_y(event.pos[1]); scorpion.ambush_timer = 0.0
            elif game_state == "OPTIONS" and dragging_haptic: _apply_haptic_lvl_from_x(event.pos[0])
            elif game_state == "CTRL_MAPPING" and dragging_ctrl_rumble: _apply_ctrl_rumble_lvl_from_x(event.pos[0])
        elif event.type == pygame.MOUSEBUTTONUP:
            if game_state == "PLAYING" and not ctrl_leap_held:
                if scorpion.leap_state == "charging": scorpion.leap_state = None; scorpion.leap_charge = 0.0
                elif scorpion.leap_state == "aiming":
                    h0 = scorpion.segments[0]
                    if math.hypot(scorpion.leap_aim_pos[0]-h0.x, scorpion.leap_aim_pos[1]-h0.y) >= 35.0: scorpion.start_burrow_leap(*scorpion.leap_aim_pos)
                    else: scorpion.leap_state = None; scorpion.leap_charge = 0.0
            is_user_touching = False; dragging_haptic = False; dragging_ctrl_rumble = False

    if not running: break

    if game_state != "PLAYING" and ctrl_mgr.is_connected() and ctrl_listening_action is None and active_buttons:
        ndx, ndy = ctrl_mgr.get_menu_nav_dir()
        if ndy != 0 or ndx != 0:
            menu_focus = (menu_focus + (ndy if ndy != 0 else ndx)) % len(active_buttons); play_snd(snd_step, 70)

    day_blend = get_day_blend(play_time_ms); is_night = (day_blend < 0.35); active_hill_count = sum(1 for h in anthills if h.active)

    if game_state in ("MENU","INSTRUCTIONS","OPTIONS","CTRL_MAPPING","DEV_PIN","DEV_EDIT"):
        draw_terrarium_menu_backdrop(dt_sec)
        if game_state == "MENU": active_buttons = draw_main_menu(menu_clock_sec)
        elif game_state == "INSTRUCTIONS": active_buttons = draw_instructions_screen()
        elif game_state == "OPTIONS": active_buttons = draw_options_screen()
        elif game_state == "CTRL_MAPPING": active_buttons = draw_ctrl_mapping_screen(menu_clock_sec)
        elif game_state == "DEV_PIN": active_buttons = draw_dev_pin_screen()
        else: active_buttons = draw_dev_edit_screen()
        if active_buttons: menu_focus = clamp(menu_focus, 0, len(active_buttons) - 1)
        if pending_screenshot:
            pending_screenshot = False; capture_screenshot_to_gallery(screen.copy())
            shot_flash = 1.0; shot_toast = 2.4; play_snd(snd_spark, 80); haptic(45, 110, low=0.20, high=0.55)
        if shot_flash > 0: flash_surf.fill((255, 255, 255)); flash_surf.set_alpha(int(210 * shot_flash)); screen.blit(flash_surf, (0, 0))
        if shot_toast > 0: draw_pixel_badge(screen, (WIDTH - font_badge.size(shot_toast_msg)[0] - UI_P*5)//2, int(HEIGHT*0.04), shot_toast_msg, max(2, UI_P//2), UI_SAGE, UI_TEXT, UI_GOLD)
        pygame.display.flip(); continue

    if game_state == "PLAYING":
        if hitstop_timer > 0:
            hitstop_timer = max(0.0, hitstop_timer - dt_sec)
        else:
            play_time_ms += dt_sec*1000.0; autosave_timer += dt_sec
            if (autosave_needed or autosave_timer>=25.0) and mercy_timer<=0: save_game(False); autosave_timer = 0.0; autosave_needed = False
            if queen_cooldown_sec > 0: queen_cooldown_sec = max(0.0, queen_cooldown_sec-dt_sec)

            cur_day_idx = int((play_time_ms * 0.001) // 96.0)
            if cur_day_idx > last_day_index:
                last_day_index = cur_day_idx
                if (queen_defeated and queen_ritual_pts >= QUEEN_REMATCH_TARGET
                        and active_boss is None and taragoliath_summon_timer <= 0 and mercy_timer <= 0
                        and queen_event_mode is None and mantis_leaf_omen is None and scout_wasp is None):
                    queen_rematch_wait_days += 1; chance = min(1.0, 0.30 + 0.25 * (queen_rematch_wait_days - 1))
                    if random.random() < chance:
                        queen_rematch_wait_days = 0; door_open_progress = 1.0; play_snd(snd_door)
                        active_boss = GoldenQueenBoss((MIN_X+MAX_X)//2, MIN_Y-70, phase=1, loop_tier=queen_rematch_kills + 1); save_game(False)
                    else: autosave_needed = True

            weather.update(dt_sec, is_night, day_blend, scorpion)
            if queen_defeated and teaser_spider is None:
                teaser_spawn_delay -= dt_sec
                if teaser_spawn_delay <= 0: teaser_spider = TeaserSpider()
            if teaser_spider is not None: teaser_spider.update(dt_sec)

            is_clear_day = (day_blend > 0.65 and weather.mode == "CLEAR")
            if (queen_defeated and not mantis_defeated and active_boss is None and mantis_leaf_omen is None
                    and scout_wasp is None and taragoliath_summon_timer <= 0 and mercy_timer <= 0 and queen_event_mode is None):
                if is_clear_day:
                    mantis_omen_cd -= dt_sec
                    if mantis_omen_cd <= 0.0: mantis_leaf_omen = CanopyLeafOmen(21.0); mantis_omen_cd = 28.0
            if mantis_leaf_omen is not None:
                m_res = mantis_leaf_omen.update(dt_sec, is_clear_day)
                if m_res == "SPAWN_MANTIS":
                    mx_s, my_s = mantis_leaf_omen.vortex_x, mantis_leaf_omen.vortex_y
                    mantis_leaf_omen = None; clear_boss_side_effects(); active_boss = EmperorMantis(mx_s, my_s); save_game(False)
                elif m_res == "DONE": mantis_leaf_omen = None

            is_dusk = (0.35 <= day_blend <= 0.68)
            if (queen_defeated and not vespa_defeated and is_dusk and vespa_omen_day_done != cur_day_idx
                    and active_boss is None and scout_wasp is None and mantis_leaf_omen is None
                    and taragoliath_summon_timer <= 0 and mercy_timer <= 0 and queen_event_mode is None):
                vespa_omen_day_done = cur_day_idx; scout_wasp = ScoutWasp()
            if scout_wasp is not None:
                w_res = scout_wasp.update(dt_sec, scorpion)
                if w_res == "SPAWN_VESPA":
                    scout_wasp = None; clear_boss_side_effects(); active_boss = VespaSovereign(CAM_X, MIN_Y + 115); save_game(False)
                elif w_res == "DONE": scout_wasp = None

            if taragoliath_summon_timer > 0:
                taragoliath_summon_timer -= dt_sec; add_shake(6)
                if taragoliath_summon_timer <= 0:
                    taragoliath_summon_timer = 0.0; active_boss = TaraGoliathBoss(WIDTH*0.5, MIN_Y + (MAX_Y - MIN_Y)*0.44); save_game(False)
            for dm in day_motes:
                dm[0] += dm[2]*dt_sec; dm[1] += dm[3]*dt_sec
                if dm[0]<MIN_X: dm[0] = MAX_X
                elif dm[0]>MAX_X: dm[0] = MIN_X
                if dm[1]<MIN_Y: dm[1] = MAX_Y
            if queen_event_mode is not None:
                queen_event_timer -= dt_sec; gcx = (MIN_X+MAX_X)//2
                if queen_event_mode == "omen50":
                    if random.random()<0.4*dt60: emit_particles(gcx+random.uniform(-75,75), MIN_Y+8, UI_GOLD, 1, 0.55)
                    if queen_event_timer <= 0: queen_event_mode = None
                elif queen_event_mode == "omen80":
                    door_open_progress = 0.52; add_shake(9)
                    if random.random()<0.55*dt60: emit_particles(gcx+random.uniform(-65,65), MIN_Y+10, UI_GOLD, 2, 0.75)
                    if queen_event_timer <= 0: queen_event_mode = None
                elif queen_event_mode == "dread5s":
                    door_open_progress = 1.0
                    if queen_event_timer <= 5.0:
                        beat = int(5.0-max(0.0, queen_event_timer))
                        if beat > queen_dread_beat_idx and beat <= 5: queen_dread_beat_idx = beat; play_snd(snd_step); haptic(40,100)
                    if queen_event_timer <= 0:
                        queen_event_mode = None; queen_spawned = True; queen_death_count = 0
                        active_boss = GoldenQueenBoss(gcx, MIN_Y-70, 1, loop_tier=0); play_snd(snd_queen); add_shake(22); haptic(300,255); save_game(False)
            if mercy_timer > 0:
                mercy_timer -= dt_sec; mbeat = int(5.0-max(0.0, mercy_timer))
                if mbeat > mercy_beat_idx and mbeat <= 4: mercy_beat_idx = mbeat; play_snd(snd_step); haptic(45,115)
                if mercy_timer <= 0:
                    mercy_timer = 0.0
                    if mercy_outcome and active_boss is not None:
                        scorpion.hp, scorpion.invulnerable_timer = scorpion.max_hp, 100.0
                        active_boss.hp, active_boss.retreat_timer = active_boss.max_hp, 72.0; active_boss.attack_timer = active_boss.telegraph_timer = active_boss.dash_timer = 0.0
                        flash_alpha, flash_color = 190.0, UI_GOLD; h0 = scorpion.segments[0]
                        shockwaves.append([h0.x,h0.y,6,240,UI_GOLD]); emit_particles(h0.x,h0.y,UI_GOLD,28,1.3); play_snd(snd_queen); play_snd(snd_evolve); haptic(260,245)
                        spawn_float_text(h0.x,h0.y-46,"QUEEN'S MERCY!",UI_GOLD,1.2,75); spawn_float_text(h0.x,h0.y-18,"REVIVED!",(252,242,184),1.0,75)
                    else:
                        clear_boss_side_effects()
                        last_death_stats = {"lvl":scorpion.evo_level,"bugs":scorpion.bugs_eaten,"hills":active_hill_count,"boss":"GOLDEN QUEEN"}
                        delete_save_file(); _set_state("GAME_OVER"); play_snd(snd_slam); add_shake(26); haptic(450,255)

            stick_vec = (ctrl_mgr.move_x, ctrl_mgr.move_y) if (ctrl_mgr.is_connected() and (abs(ctrl_mgr.move_x) > 0.01 or abs(ctrl_mgr.move_y) > 0.01)) else None
            ctrl_moving = (stick_vec is not None); is_controlled = (is_user_touching or ctrl_moving)
            if is_user_touching and mercy_timer<=0 and scorpion.leap_state is None and scorpion.cocoon_timer <= 0:
                mp = pygame.mouse.get_pos(); target_x, target_y = clamp_x(mp[0]), clamp_y(mp[1]); scorpion.ambush_timer = 0.0
            elif ctrl_moving and mercy_timer<=0 and scorpion.leap_state is None and scorpion.cocoon_timer <= 0:
                scorpion.ambush_timer = 0.0; scorpion.auto_hunt_target = None

            head, fm, hb = scorpion.segments[0], scorpion.get_frenzy_mults(), scorpion.get_hitbox_bonus()
            can_act = (mercy_timer<=0 and not scorpion.is_burrowed and scorpion.leap_state != "leaping" and scorpion.cocoon_timer <= 0)

            surv_dna = []
            for d in dna_pickups:
                if not d.update(dt60): continue
                if can_act and dna_collected<100 and scorpion.front_hits_circles(((d.x, d.y, 26.0),), hb*0.5):
                    gain = scorpion.dna_bonus(int(round(4*fm["dna"]))); dna_collected = min(100,dna_collected+gain)
                    play_snd(snd_dna); haptic(50,150); emit_particles(d.x,d.y,(92,224,126),12); spawn_float_text(d.x,d.y-16,f"+{gain} DNA",(112,238,142),0.86); continue
                surv_dna.append(d)
            dna_pickups = surv_dna

            for h in anthills: h.update(dt60)
            if weather.mode == "SAND": fireflies.clear(); caterpillars.clear()
            else:
                desired_flies = (24 if is_night else 18) if weather.mode == "RAIN" else (16 if is_night else 11)
                next_fly_timer -= dt_sec
                if len(fireflies)<desired_flies and next_fly_timer<=0:
                    fireflies.append(Firefly(rare=(random.random()<0.09))); next_fly_timer = random.uniform(0.45, 1.0) if weather.mode=="RAIN" else random.uniform(1.0, 2.2)
                surv_flies = []
                for fl in fireflies:
                    if not fl.update(dt60, head.x, head.y, scorpion.is_burrowed or mercy_timer>0): continue
                    if can_act and (is_controlled or scorpion.auto_hunting) and scorpion.front_hits_circles(((fl.x, fl.y, 18.0),), hb*0.5):
                        flies_eaten += 1; gain = scorpion.dna_bonus(int(round((4 if fl.is_rare else 1)*fm["dna"]))); dna_collected = min(100,dna_collected+gain)
                        scorpion.add_frenzy(6.0 if fl.is_rare else 3.0); play_snd(snd_fly); emit_particles(fl.x,fl.y,fl.color,9,0.8)
                        spawn_float_text(fl.x,fl.y-14,f"+{gain} DNA" if fl.is_rare else f"+{gain}",fl.color,0.78); continue
                    surv_flies.append(fl)
                fireflies = surv_flies
                max_cats = 6 if weather.mode == "RAIN" else 3; next_cat_timer -= dt_sec
                if len(caterpillars)<max_cats and next_cat_timer<=0:
                    caterpillars.append(Caterpillar()); next_cat_timer = random.uniform(3.8, 6.2) if weather.mode=="RAIN" else random.uniform(10.0, 15.0)
                caterpillars = [c for c in caterpillars if c.update(dt60)]

            surv_traps = []
            for st in silk_traps:
                if not st.update(dt_sec): continue
                if can_act and scorpion.hits_circle(st.x, st.y, st.rad*0.72):
                    if scorpion.is_magma: emit_magma_embers(st.x, st.y, 10); play_snd(snd_crack, 200); spawn_float_text(st.x, st.y - 16, "BURNED!", (248, 186, 82), 0.78, 30); continue
                    else: scorpion.apply_webbed(3.0); continue
                surv_traps.append(st)
            silk_traps = surv_traps

            if len(ladybugs) < 2:
                next_ladybug_timer -= dt_sec
                if next_ladybug_timer <= 0: ladybugs.append(ArmoredLadybug()); next_ladybug_timer = random.uniform(25.0, 35.0)
            surv_lb = []
            for lb in ladybugs:
                if not lb.update(dt60, caterpillars): continue
                if lb.flight_state == "ground" and can_act and not scorpion.is_feasting and scorpion.front_hits_circles(lb.get_hit_circles(), hb*0.5):
                    if lb.armor_hp == 0: lb.consume(scorpion); continue
                    elif lb.clank_cd <= 0 and (is_controlled or scorpion.auto_hunting):
                        lb.clank_cd = 0.65; play_snd(snd_clank); haptic(35, 110)
                        emit_particles((head.x+lb.x)*0.5, (head.y+lb.y)*0.5, (250, 232, 168), 7, 0.9); spawn_float_text(lb.x, lb.y - 34, "ARMORED!", (236, 112, 112), 0.84, 30)
                surv_lb.append(lb)
            ladybugs = surv_lb

            if len(centipedes) == 0:
                next_centipede_timer -= dt_sec
                if next_centipede_timer <= 0: centipedes.append(Centipede(head.x, head.y))
            surv_cp = []
            for cp in centipedes:
                if not cp.update(dt60, scorpion, ants, fireflies, caterpillars, active_boss): continue
                if can_act and not scorpion.is_feasting and not cp.captured_by_player and scorpion.hits_circles(cp.get_hit_circles(), 6.0):
                    if scorpion.is_magma: scorpion.trigger_centipede_feast(cp)
                    elif cp.bite_cd <= 0: cp.bite_cd = 1.4; cp.coil_timer = 0.0; cp.release_eaten_ant(); scorpion.apply_poison()
                surv_cp.append(cp)
            centipedes = surv_cp

            if bosses_defeated >= 5 and active_boss is None and queen_event_mode != "dread5s" and mercy_timer <= 0:
                if len(scarab_rollers) == 0 and len(scarab_balls) == 0:
                    next_scarab_timer -= dt_sec
                    if next_scarab_timer <= 0: scarab_rollers.append(ScarabRoller()); next_scarab_timer = random.uniform(14.0, 22.0)
            scarab_rollers = [sr for sr in scarab_rollers if sr.update(dt60, ants, scorpion)]
            scarab_balls = [bl for bl in scarab_balls if bl.update(ants, dt60)]

            next_nugget_timer -= dt_sec
            if next_nugget_timer<=0 and len(big_nuggets)<2 and (any(not h.active or h.needs_repair for h in anthills) or is_queen_feeding_active()):
                big_nuggets.append(BigNugget(random.uniform(MIN_X+75,MAX_X-75), random.uniform(MIN_Y+75,MAX_Y-75))); next_nugget_timer = random.uniform(10.0,16.0)
            surv_nug = []
            for nug in big_nuggets:
                if can_act and (is_controlled or scorpion.auto_hunting) and scorpion.front_hits_circles(((nug.x, nug.y, 24.0),), hb*0.5):
                    gain = scorpion.dna_bonus(int(round(6*fm["dna"]))); dna_collected = min(100,dna_collected+gain)
                    scorpion.add_frenzy(6.0); play_snd(snd_dna); haptic(60,170); emit_particles(nug.x,nug.y,(238,196,92),14)
                    spawn_float_text(nug.x,nug.y-18,f"+{gain} DNA",(248,218,108),0.9); nug.release_all_carriers(); continue
                if nug.update(ants, dt60): surv_nug.append(nug)
            big_nuggets = surv_nug

            if boss_schedule_idx<len(boss_schedule) and scorpion.evo_level>=boss_schedule[boss_schedule_idx] and not active_boss:
                door_open_progress = 1.0; play_snd(snd_door); active_boss = CyberBossScorpion((MIN_X+MAX_X)//2, MIN_Y-50, boss_schedule_idx); boss_schedule_idx += 1
            if door_open_progress>0 and queen_event_mode not in ("omen80","dread5s"): door_open_progress = max(0.0, door_open_progress-0.015*dt60)
            while len(ants) < min(8, 6+max(0,(active_hill_count-4)//2)): ants.append(Ant())

            should_hunt = scorpion.auto_hunting and scorpion.ambush_timer<=0 and can_act
            if not is_controlled and not scorpion.is_feasting and scorpion.leap_state is None and scorpion.cocoon_timer <= 0:
                if active_boss and active_boss.state != "captured" and active_boss.get_hit_circles() and should_hunt: scorpion.auto_hunt_target = None; target_x, target_y = active_boss.x, active_boss.y
                elif should_hunt:
                    va = [b for b in ants if b.is_visible()]
                    if va:
                        nr = min(va, key=lambda b: math.hypot(head.x-b.x,head.y-b.y)); cur = scorpion.auto_hunt_target
                        if cur is None or cur not in va or math.hypot(head.x-nr.x,head.y-nr.y)+90 < math.hypot(head.x-cur.x,head.y-cur.y): scorpion.auto_hunt_target = nr
                        target_x, target_y = scorpion.auto_hunt_target.x, scorpion.auto_hunt_target.y
                    else: scorpion.auto_hunt_target = None; target_x, target_y = head.x, head.y
                else: scorpion.auto_hunt_target = None; target_x, target_y = head.x, head.y
            elif ctrl_moving and not is_user_touching: target_x, target_y = head.x, head.y

            if active_boss:
                active_boss.update(head.x, head.y, ants, scorpion, dt60)
                if active_boss and can_act and not scorpion.is_feasting and active_boss.state != "captured" and scorpion.boss_hit_cooldown <= 0:
                    hc_b = active_boss.get_hit_circles()
                    if hc_b and scorpion.front_hits_circles(hc_b, hb*0.4):
                        is_rico = (getattr(active_boss, "is_mantis", False) and active_boss.state == "crossed_guard")
                        if not is_rico: scorpion.add_frenzy(4.0)
                        active_boss.take_stinger_hit(int(round((6 if scorpion.is_magma else 4)*fm["dmg"]))); scorpion.boss_hit_cooldown = 34.0

            update_extra_boss_hazards(dt_sec, scorpion, can_act)

            surv_proj = []
            for prj in boss_projectiles:
                prj[0] += prj[2]*dt60; prj[1] += prj[3]*dt60; prj[4] -= dt60
                if can_act and scorpion.hits_circle(prj[0], prj[1], 10.0):
                    pdmg = prj[7] if len(prj) > 7 else (26.2 if prj[5]=="GOLDEN QUEEN" else 19.8)
                    scorpion.take_damage(pdmg, True, prj[5]); scorpion.hunger = max(0.0, scorpion.hunger-100); spill_blood(prj[0],prj[1],prj[6],6); continue
                if prj[4]>0 and MIN_X<prj[0]<MAX_X and MIN_Y<prj[1]<MAX_Y: surv_proj.append(prj)
            boss_projectiles = surv_proj

            surv_spj = []
            for spj in spider_projectiles:
                spj[0] += spj[2]*dt60; spj[1] += spj[3]*dt60; spj[4] -= dt60
                if can_act and scorpion.hits_circle(spj[0], spj[1], 12.0):
                    if scorpion.is_magma: emit_magma_embers(spj[0], spj[1], 8); continue
                    scorpion.take_damage(13.0, True, "TARAGOLIATH"); scorpion.apply_webbed(3.0); continue
                if spj[4]>0 and MIN_X<spj[0]<MAX_X and MIN_Y<spj[1]<MAX_Y: surv_spj.append(spj)
            spider_projectiles = surv_spj

            for ant in list(ants):
                ant.update(head.x, head.y, scorpion.is_burrowed or mercy_timer>0, ants, dt60, day_blend, fireflies, scorpion, active_boss)
                if can_act and ant.is_visible() and not scorpion.is_feasting and (is_controlled or scorpion.auto_hunting) and scorpion.front_hits_circles(ant.get_hit_circles(), hb*0.5):
                    if random.random()<0.16 or ant.is_gold: dna_pickups.append(DNAPickup(ant.x, ant.y))
                    scorpion.trigger_feast(ant.x, ant.y, ant.blood_col, ant.is_gold); ant.respawn(is_night)

            scorpion.update(target_x, target_y, is_user_touching, ants, dt60, stick_vec=stick_vec)

            pheromone_trails = [f for f in pheromone_trails if (f.__setitem__(2, f[2]-dt60) or f[2]>0)]
            ground_cracks = [gc for gc in ground_cracks if gc.update(dt60)]
            alarm_rings = [al for al in alarm_rings if (al.__setitem__(2, al[2]+4.5*dt60) or al[2]<al[3])]
            footprints = [fp for fp in footprints if fp.update(dt60)]
            blood_drops = [dr for dr in blood_drops if dr.update(dt60)]
            shockwaves = [w for w in shockwaves if (w.__setitem__(2, w[2]+5.0*dt60) or w[2]<w[3])]
            floating_texts = [ft for ft in floating_texts if ft.update(dt60)]
            surv_p, pd = [], 0.90**dt60
            for pt in particles:
                pt[0] += pt[2]*dt60; pt[1] += pt[3]*dt60; pt[2] *= pd; pt[3] *= pd; pt[4] -= dt60
                if pt[4]>0: surv_p.append(pt)
            particles = surv_p[-55:]

    render_world_low(low_world_surf, is_night, day_blend, get_border_tuple(), get_border_glow_tuple())
    if game_state=="PLAYING" and screen_shake>0.5:
        sm_p = max(1, int(min(screen_shake,12.0)/PX))
        sx, sy = random.randint(-sm_p,sm_p)*PX, random.randint(-sm_p,sm_p)*PX; screen_shake *= 0.85**dt60
        scaled = pygame.transform.scale(low_world_surf, (WIDTH, HEIGHT)); screen.fill(UI_SH); screen.blit(scaled, (sx, sy))
    else:
        if game_state=="PLAYING": screen_shake = 0.0
        pygame.transform.scale(low_world_surf, (WIDTH, HEIGHT), screen)

    for ft in floating_texts: ft.draw(screen)
    if flash_alpha>0 and game_state=="PLAYING":
        flash_surf.fill(flash_color); flash_surf.set_alpha(int(flash_alpha)); screen.blit(flash_surf, (0,0))
        flash_alpha = max(0.0, flash_alpha-12.0*dt60)
    render_hud(is_night, day_blend, active_hill_count)
    if game_state == "PLAYING" and show_live_stats: draw_live_stats_overlay(is_night, day_blend, active_hill_count)
    active_buttons = draw_pause_popup(active_hill_count) if game_state=="PAUSED" else (draw_game_over_screen() if game_state=="GAME_OVER" else [])
    if active_buttons: menu_focus = clamp(menu_focus, 0, len(active_buttons) - 1)

    if pending_screenshot:
        pending_screenshot = False; capture_screenshot_to_gallery(screen.copy())
        shot_flash = 1.0; shot_toast = 2.4; play_snd(snd_spark, 80); haptic(45, 110, low=0.20, high=0.55)
    if shot_flash > 0: flash_surf.fill((255, 255, 255)); flash_surf.set_alpha(int(210 * shot_flash)); screen.blit(flash_surf, (0, 0))
    if shot_toast > 0: draw_pixel_badge(screen, (WIDTH - font_badge.size(shot_toast_msg)[0] - UI_P*5)//2, MIN_Y + int(10*UI_S), shot_toast_msg, max(2, UI_P//2), UI_SAGE, UI_TEXT, UI_GOLD)

    pygame.display.flip()

ctrl_mgr.close()
pygame.quit()
sys.exit()
