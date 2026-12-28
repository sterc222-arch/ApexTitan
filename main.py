import pygame
import math
import sys
import os
import json
import random
import array
import colorsys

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
game_settings = {"sound": True, "haptics": True, "haptic_lvl": 2, "shake": True, "lighting": True, "fps": 60}

def load_settings():
    try:
        if os.path.exists(SETTINGS_FILE):
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f: data = json.load(f)
            if isinstance(data, dict):
                for k in ("sound", "haptics", "shake", "lighting"):
                    if k in data: game_settings[k] = bool(data[k])
                if "haptic_lvl" in data: game_settings["haptic_lvl"] = max(1, min(3, int(data["haptic_lvl"])))
                if "fps" in data: game_settings["fps"] = 30 if int(data["fps"]) <= 30 else 60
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

# ==================== HAPTICS (3-LEVEL INTENSITY!) ====================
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
def haptic(ms, strength=255, force=False):
    if (force or game_settings["haptics"]) and vibrate_fn:
        try:
            mult = _HAPTIC_MULT.get(int(game_settings.get("haptic_lvl", 2)), 0.65)
            vibrate_fn(ms, max(1, min(255, int(round(strength * mult)))))
        except Exception: pass

# ==================== FULL PROCEDURAL 16-BIT AUDIO (SFX + SPIDER + AMBIENT!) ====================
audio_enabled = False
snd_step = snd_catch = snd_tear = snd_chew = snd_sting = None
snd_evolve = snd_burrow = snd_breath = snd_slam = snd_door = None
snd_charge = snd_dna = snd_hurt = snd_queen = snd_build = None
snd_frenzy = snd_fly = snd_clank = snd_crack = snd_poison = None
snd_leap = snd_spark = None
snd_sp_descend = snd_sp_drop = snd_sp_step = snd_sp_hiss = None
snd_sp_web = snd_webbed = snd_sp_pounce = snd_sp_bite = snd_sp_death = None
snd_amb_cricket = snd_amb_sand = snd_amb_rain = snd_amb_wind = None
try:
    pygame.mixer.pre_init(22050, -16, 1, 512)
    pygame.init(); pygame.mixer.init()
    def make_snd(fn, dur, vol=0.7):
        sr = 22050; buf = array.array('h')
        for i in range(int(sr * dur)):
            buf.append(int(max(-1.0, min(1.0, fn(i / sr, dur))) * vol * 32767))
        return pygame.mixer.Sound(buffer=buf.tobytes())
    pi2 = 2 * math.pi
    snd_step   = make_snd(lambda t, d: (math.sin(pi2*(140-t*2000)*t)*0.6+random.uniform(-0.3,0.3))*(1-t/d)**2, 0.05, 0.42)
    snd_catch  = make_snd(lambda t, d: (random.uniform(-0.9,0.9) if t<0.015 else math.sin(pi2*320*t)*(1-t/d)), 0.08, 0.68)
    snd_tear   = make_snd(lambda t, d: (random.uniform(-0.7,0.7)*math.sin(pi2*60*t))*(1-(t/d)**0.5), 0.14, 0.74)
    snd_chew   = make_snd(lambda t, d: math.sin(pi2*(260-t*800)*t)*(1-t/d)+random.uniform(-0.25,0.25)*(1-t/d), 0.09, 0.56)
    snd_sting  = make_snd(lambda t, d: (math.sin(pi2*(180+t*900)*t)*0.7+(random.uniform(-0.8,0.8) if t>0.1 else 0))*(1-t/d), 0.22, 0.88)
    snd_evolve = make_snd(lambda t, d: math.sin(pi2*(110+t*650)*t)*math.sin(pi2*12*t)*(1-(t/d)**2), 0.45, 0.85)
    snd_burrow = make_snd(lambda t, d: (random.uniform(-0.8,0.8)*math.sin(pi2*45*t))*(1-t/d), 0.25, 0.68)
    snd_breath = make_snd(lambda t, d: (random.uniform(-0.4,0.4)*(1-math.cos(pi2*t/d)))*0.5, 0.40, 0.26)
    snd_slam   = make_snd(lambda t, d: (math.sin(pi2*(80-t*250)*t)*0.8+random.uniform(-0.5,0.5))*(1-t/d), 0.30, 0.90)
    snd_door   = make_snd(lambda t, d: (math.sin(pi2*78*t)+random.uniform(-0.3,0.3))*(1-math.cos(pi2*t/d)), 0.55, 0.70)
    snd_charge = make_snd(lambda t, d: math.sin(pi2*(70+t*400)*t)*(1-t/d), 0.35, 0.84)
    snd_dna    = make_snd(lambda t, d: math.sin(pi2*(520+t*950)*t)*(1-t/d), 0.18, 0.74)
    snd_hurt   = make_snd(lambda t, d: (math.sin(pi2*(160-t*300)*t)+random.uniform(-0.4,0.4))*(1-t/d), 0.22, 0.82)
    snd_queen  = make_snd(lambda t, d: (math.sin(pi2*(440+t*520)*t)*0.5+math.sin(pi2*(660+t*780)*t)*0.35)*math.sin(math.pi*t/d), 0.48, 0.60)
    snd_build  = make_snd(lambda t, d: (math.sin(pi2*(180+t*280)*t)*0.65+math.sin(pi2*390*t)*0.25)*(1-t/d)**1.3, 0.26, 0.52)
    snd_frenzy = make_snd(lambda t, d: (math.sin(pi2*(300+t*900)*t)*0.6+math.sin(pi2*(450+t*1100)*t)*0.3)*(1-t/d)**0.8, 0.24, 0.68)
    snd_fly    = make_snd(lambda t, d: math.sin(pi2*(760+t*480)*t)*(1-t/d)**1.6, 0.08, 0.32)
    snd_clank  = make_snd(lambda t, d: (math.sin(pi2*880*t)*0.55+math.sin(pi2*1340*t)*0.35)*(1-t/d)**2.2, 0.10, 0.58)
    snd_crack  = make_snd(lambda t, d: (random.uniform(-0.9,0.9)*0.7+math.sin(pi2*(420-t*1600)*t)*0.4)*(1-t/d)**1.5, 0.16, 0.78)
    snd_poison = make_snd(lambda t, d: (random.uniform(-0.5,0.5)*math.sin(pi2*24*t)+math.sin(pi2*(280-t*420)*t)*0.55)*(1-t/d), 0.28, 0.78)
    snd_leap   = make_snd(lambda t, d: (math.sin(pi2*(150+t*820)*t)*0.55+random.uniform(-0.35,0.35))*(1-t/d)**0.9, 0.20, 0.76)
    snd_spark  = make_snd(lambda t, d: (math.sin(pi2*(1180+t*920)*t)*0.6+math.sin(pi2*1760*t)*0.3)*(1-t/d)**2.0, 0.09, 0.44)
    # TaraGoliath & Spider Audio Suite
    snd_sp_descend = make_snd(lambda t, d: (random.uniform(-0.4,0.4)*0.6+math.sin(pi2*(420-t*280)*t)*0.4)*math.sin(math.pi*t/d), 0.45, 0.58)
    snd_sp_drop    = make_snd(lambda t, d: (math.sin(pi2*(52-t*110)*t)*0.9+random.uniform(-0.65,0.65))*(1-t/d)**0.75, 0.44, 0.94)
    snd_sp_step    = make_snd(lambda t, d: (math.sin(pi2*(190-t*2400)*t)*0.55+random.uniform(-0.4,0.4))*(1-t/d)**2.4, 0.04, 0.36)
    snd_sp_hiss    = make_snd(lambda t, d: (random.uniform(-0.7,0.7)*(0.5+0.5*math.sin(pi2*32*t))+math.sin(pi2*(620-t*400)*t)*0.3)*math.sin(math.pi*t/d), 0.38, 0.72)
    snd_sp_web     = make_snd(lambda t, d: (math.sin(pi2*(680-t*1900)*t)*0.65+random.uniform(-0.35,0.35))*(1-t/d)**1.4, 0.14, 0.66)
    snd_webbed     = make_snd(lambda t, d: (math.sin(pi2*(340+t*480)*t)*0.55+random.uniform(-0.4,0.4)*math.sin(pi2*18*t))*(1-t/d), 0.26, 0.72)
    snd_sp_pounce  = make_snd(lambda t, d: (math.sin(pi2*(110+t*620)*t)*0.65+random.uniform(-0.45,0.45))*(1-t/d)**0.85, 0.24, 0.80)
    snd_sp_bite    = make_snd(lambda t, d: (random.uniform(-0.95,0.95) if t<0.02 else math.sin(pi2*(220-t*600)*t)*0.75)*(1-t/d)**1.1, 0.18, 0.86)
    snd_sp_death   = make_snd(lambda t, d: (math.sin(pi2*(130-t*180)*t)*0.6+random.uniform(-0.6,0.6)*math.sin(pi2*16*t))*(1-t/d)**0.8, 0.62, 0.88)
    # 16-bit Procedural Terrarium Ambience (subtle, low volume!)
    snd_amb_cricket = make_snd(lambda t, d: math.sin(pi2*3600*t)*(0.5+0.5*math.sin(pi2*26*t))*math.sin(math.pi*t/d), 0.22, 0.11)
    snd_amb_sand    = make_snd(lambda t, d: random.uniform(-0.3,0.3)*math.sin(math.pi*t/d)*0.45, 0.55, 0.08)
    snd_amb_rain    = make_snd(lambda t, d: (random.uniform(-0.45,0.45)+math.sin(pi2*(900+t*500)*t)*0.12)*math.sin(math.pi*t/d), 0.45, 0.14)
    snd_amb_wind    = make_snd(lambda t, d: (random.uniform(-0.5,0.5)*(0.6+0.4*math.sin(pi2*3*t)))*math.sin(math.pi*t/d), 0.65, 0.16)
    audio_enabled = True
except Exception:
    pygame.init()

_snd_last_ms = {}
def play_snd(snd, cd_ms=80):
    if game_settings["sound"] and audio_enabled and snd:
        try:
            now = pygame.time.get_ticks(); sid = id(snd)
            if now - _snd_last_ms.get(sid, -999) >= cd_ms:
                _snd_last_ms[sid] = now; snd.play()
        except Exception: pass

# ==================== SCREEN, DIRECT LOW-RES RENDERING & PALETTE ====================
info = pygame.display.Info()
WIDTH = info.current_w if info.current_w > 0 else 1080
HEIGHT = info.current_h if info.current_h > 0 else 1920
screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.FULLSCREEN if hasattr(pygame, 'FULLSCREEN') else 0)
WIDTH, HEIGHT = screen.get_size()
pygame.display.set_caption("Apex Titan · 16-Bit Pixel Edition")
clock = pygame.time.Clock()

PX = max(2, min(3, int(round(min(WIDTH, HEIGHT) / 360.0))))
PW = max(220, WIDTH // PX)
PH = max(220, HEIGHT // PX)
_SI = 1.0 / float(PX)
UI_P = max(2, min(4, int(round(min(WIDTH, HEIGHT) / 300.0))))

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

DAY_TINT   = (1.00, 1.00, 1.00)
DUSK_TINT  = (0.74, 0.59, 0.65)
NIGHT_TINT = (0.37, 0.39, 0.58)
def tint_rgb(c, t): return (max(0, min(255, int(c[0]*t[0]))), max(0, min(255, int(c[1]*t[1]))), max(0, min(255, int(c[2]*t[2]))))

# ==================== EMBEDDED 5x7 PIXEL BITMAP FONT ====================
_PIXEL_GLYPHS = {
    ' ': ("   ",)*9,
    'A': ("     ","     "," ### ","#   #","#####","#   #","#   #","#   #","     "),
    'B': ("     ","     ","#### ","#   #","#### ","#   #","#   #","#### ","     "),
    'C': ("     ","     "," ####","#    ","#    ","#    ","#    "," ####","     "),
    'D': ("     ","     ","#### ","#   #","#   #","#   #","#   #","#### ","     "),
    'E': ("     ","     ","#####","#    ","#### ","#    ","#    ","#####","     "),
    'F': ("     ","     ","#####","#    ","#### ","#    ","#    ","#    ","     "),
    'G': ("     ","     "," ####","#    ","# ###","#   #","#   #"," ####","     "),
    'H': ("     ","     ","#   #","#   #","#####","#   #","#   #","#   #","     "),
    'I': ("   ","   ","###"," # "," # "," # "," # ","###","   "),
    'J': ("     ","     ","  ###","   # ","   # ","   # ","#  # "," ##  ","     "),
    'K': ("     ","     ","#   #","#  # ","###  ","#  # ","#   #","#   #","     "),
    'L': ("     ","     ","#    ","#    ","#    ","#    ","#    ","#####","     "),
    'M': ("     ","     ","#   #","## ##","# # #","#   #","#   #","#   #","     "),
    'N': ("     ","     ","#   #","##  #","# # #","#  ##","#   #","#   #","     "),
    'O': ("     ","     "," ### ","#   #","#   #","#   #","#   #"," ### ","     "),
    'P': ("     ","     ","#### ","#   #","#### ","#    ","#    ","#    ","     "),
    'Q': ("     ","     "," ### ","#   #","#   #","# # #","#  # "," ## #","     "),
    'R': ("     ","     ","#### ","#   #","#### ","#  # ","#   #","#   #","     "),
    'S': ("     ","     "," ####","#    "," ### ","    #","    #","#### ","     "),
    'T': ("     ","     ","#####","  #  ","  #  ","  #  ","  #  ","  #  ","     "),
    'U': ("     ","     ","#   #","#   #","#   #","#   #","#   #"," ### ","     "),
    'V': ("     ","     ","#   #","#   #","#   #","#   #"," # # ","  #  ","     "),
    'W': ("     ","     ","#   #","#   #","#   #","# # #","## ##","#   #","     "),
    'X': ("     ","     ","#   #"," # # ","  #  "," # # ","#   #","#   #","     "),
    'Y': ("     ","     ","#   #"," # # ","  #  ","  #  ","  #  ","  #  ","     "),
    'Z': ("     ","     ","#####","   # ","  #  "," #  ","#    ","#####","     "),
    'a': ("    ","    ","    "," ## ","   #"," ###","#  #"," ###","    "),
    'b': ("    ","    ","#   ","#   ","### ","#  #","#  #","### ","    "),
    'c': ("    ","    ","    "," ###","#   ","#   ","#   "," ###","    "),
    'd': ("    ","    ","   #","   #"," ###","#  #","#  #"," ###","    "),
    'e': ("    ","    ","    "," ## ","#  #","####","#   "," ###","    "),
    'f': ("   ","   "," ##","#  ","###","#  ","#  ","#  ","   "),
    'g': ("    ","    ","    "," ###","#  #","#  #"," ###","   #"," ## "),
    'h': ("    ","    ","#   ","#   ","### ","#  #","#  #","#  #","    "),
    'i': ("  ","  ","# ","  ","# ","# ","# ","# ","  "),
    'j': ("   ","   ","  #","   ","  #","  #","  #","# #"," # "),
    'k': ("    ","    ","#   ","#  #","### ","#  #","#  #","#  #","    "),
    'l': ("  ","  ","# ","# ","# ","# ","# "," #","  "),
    'm': ("     ","     ","     ","## # ","# # #","# # #","# # #","#   #","     "),
    'n': ("    ","    ","    ","### ","#  #","#  #","#  #","#  #","    "),
    'o': ("    ","    ","    "," ## ","#  #","#  #","#  #"," ## ","    "),
    'p': ("    ","    ","    ","### ","#  #","#  #","### ","#   ","#   "),
    'q': ("    ","    ","    "," ###","#  #","#  #"," ###","   #","   #"),
    'r': ("    ","    ","    ","# ##","##  ","#   ","#   ","#   ","    "),
    's': ("    ","    ","    "," ###","#   "," ## ","   #","### ","    "),
    't': ("   ","   "," # ","###"," # "," # "," # ","  #","   "),
    'u': ("    ","    ","    ","#  #","#  #","#  #","#  #"," ###","    "),
    'v': ("    ","    ","    ","#  #","#  #","#  #"," ## "," ## ","    "),
    'w': ("     ","     ","     ","#   #","#   #","# # #","# # #"," # # ","     "),
    'x': ("    ","    ","    ","#  #"," ## "," ## ","#  #","#  #","    "),
    'y': ("    ","    ","    ","#  #","#  #","#  #"," ###","   #"," ## "),
    'z': ("    ","    ","    ","####","  # "," #  ","#   ","####","    "),
    '0': ("    ","    "," ## ","#  #","# ##","## #","#  #"," ## ","    "),
    '1': ("   ","   "," # ","## "," # "," # "," # ","###","   "),
    '2': ("    ","    "," ## ","#  #","  # "," #  ","#   ","####","    "),
    '3': ("    ","    ","### ","   #"," ## ","   #","   #","### ","    "),
    '4': ("    ","    ","#  #","#  #","####","   #","   #","   #","    "),
    '5': ("    ","    ","####","#   ","### ","   #","   #","### ","    "),
    '6': ("    ","    "," ## ","#   ","### ","#  #","#  #"," ## ","    "),
    '7': ("    ","    ","####","   #","  # "," #  "," #  "," #  ","    "),
    '8': ("    ","    "," ## ","#  #"," ## ","#  #","#  #"," ## ","    "),
    '9': ("    ","    "," ## ","#  #"," ###","   #","   #"," ## ","    "),
    '.': ("  ","  ","  ","  ","  ","  ","  ","# ","  "),
    ',': ("  ","  ","  ","  ","  ","  ","  "," #","# "),
    ':': ("  ","  ","  ","  ","# ","  ","  ","# ","  "),
    '!': ("  ","  ","# ","# ","# ","# ","  ","# ","  "),
    '?': ("    ","    "," ## ","#  #","  # "," #  ","    "," #  ","    "),
    '+': ("    ","    ","    "," #  ","### "," #  ","    ","    ","    "),
    '-': ("    ","    ","    ","    ","### ","    ","    ","    ","    "),
    '~': ("     ","     ","     "," ## #","#  # ","     ","     ","     ","     "),
    '/': ("    ","    ","   #","  # ","  # "," #  ","#   ","#   ","    "),
    '%': ("     ","     ","#   #","   # ","  #  "," #   ","#   #","     ","     "),
    '|': ("  ","  ","# ","# ","# ","# ","# ","# ","  "),
    '(': ("  ","  "," #","# ","# ","# ","# "," #","  "),
    ')': ("  ","  ","# "," #"," #"," #"," #","# ","  "),
    '·': ("  ","  ","  ","  ","  ","# ","  ","  ","  "),
    '★': ("     ","     ","  #  "," ### ","#####"," ### "," # # ","     ","     "),
    '\'':("  ","  ","# ","# ","  ","  ","  ","  ","  "),
    '&': ("     ","     "," ##  ","#  # "," ## #","#  # ","#  # "," ## #","     "),
}

_px_text_cache = {}
class PixelFont:
    def __init__(self, scale=2):
        self.scale = max(1, int(scale)); self._h = 9 * self.scale
    def get_height(self): return self._h
    def size(self, text):
        if not text: return (0, self._h)
        w = sum(len((_PIXEL_GLYPHS.get(c) or _PIXEL_GLYPHS.get(c.upper(), _PIXEL_GLYPHS[' ']))[0]) + 1 for c in str(text))
        return (max(0, w - 1) * self.scale, self._h)
    def render(self, text, aa, color):
        s_txt, col = str(text), (int(color[0]), int(color[1]), int(color[2]))
        key = (s_txt, self.scale, col)
        cached = _px_text_cache.get(key)
        if cached is not None: return cached
        glyphs = [_PIXEL_GLYPHS.get(c) or _PIXEL_GLYPHS.get(c.upper(), _PIXEL_GLYPHS[' ']) for c in s_txt]
        lw = max(1, sum(len(g[0]) + 1 for g in glyphs) - 1); CK = (1, 0, 1)
        if col == CK: col = (2, 0, 2)
        base = pygame.Surface((lw, 9)); base.fill(CK); cx = 0
        for g in glyphs:
            for ry, row in enumerate(g):
                for rx, ch in enumerate(row):
                    if ch == '#': base.set_at((cx + rx, ry), col)
            cx += len(g[0]) + 1
        surf = pygame.transform.scale(base, (lw * self.scale, 9 * self.scale)) if self.scale > 1 else base
        surf.set_colorkey(CK)
        if len(_px_text_cache) > 450: _px_text_cache.clear()
        _px_text_cache[key] = surf
        return surf

_font_cache, _fit_cache = {}, {}
def load_ui_font(size, bold=False):
    sc = max(1, int(round(size / 8.5)))
    if sc not in _font_cache: _font_cache[sc] = PixelFont(sc)
    return _font_cache[sc]

def fit_font(text, max_w, start_size, min_size=9, bold=True):
    key = (text, int(max_w), int(start_size), int(min_size))
    if key in _fit_cache: return _fit_cache[key]
    sc, min_sc = max(1, int(round(start_size / 8.5))), max(1, int(round(min_size / 8.5)))
    while sc > min_sc:
        f = PixelFont(sc)
        if f.size(text)[0] <= max_w: res = f; break
        sc -= 1
    else: res = PixelFont(min_sc)
    if len(_fit_cache) > 180: _fit_cache.clear()
    _fit_cache[key] = res
    return res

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
    s_txt, f_txt = font.render(text, False, shadow), font.render(text, False, color)
    x, y = int(pos[0]), int(pos[1])
    if align_right: x -= f_txt.get_width()
    elif align_center: x -= f_txt.get_width() // 2
    surf.blit(s_txt, (x + off, y + off)); surf.blit(f_txt, (x, y))
    return f_txt.get_width()

# ==================== PIXEL-ART ICONS, WEATHER SYMBOLS & 7 BOSS TROPHIES ====================
PIXEL_ICONS = {
    "crown":      ["........",".Y....Y.",".YY..YY.",".YYYYYY.",".YRYRYR.",".YYYYYY.",".DDDDDD.","........"],
    "heart":      ["........",".RR..RR.","RWRRRR.R","RRRRRRRR",".RRRRRR.","..RRRR..","...RR...","........"],
    "flame":      ["....O...","...OO...","..OYOO..",".OOYYOO.",".OYYYYO.",".OYYWYO.","..OOOO..","........"],
    "bolt":       ["....YY..","...YY...","..YYYY..",".YYYY...","...YY...","..YY....",".Y......","........"],
    "hill":       ["........","...DD...","..DBBD..",".DBKKBD.",".DBBBBD.","DBBBBBBD","DDDDDDDD","........"],
    "scorpion":   ["....OO..O.","...O..OO..",".R..OO....","R.ROOOR.R.",".ROOOOOR..","..OOOOO...",".O.OOO.O..","O..OOO..O.","...O.O...."],
    "boss":       [".R......R.","RR.DDDD.RR",".RDDDDRRD.","..DRWWDD..","..DDDDDD..",".D.DRRD.D.","D...DD...D"],
    "sun":        ["...Y....",".Y.Y.Y..","..YYY...","YYYYYYY.","..YYY...",".Y.Y.Y..","...Y...."],
    "sunset":     ["...O....",".O.Y.O..","..YYY...",".OYWYO..","DDDDDDDD","..O..O..","........"],
    "moon":       ["...CCC..","..CC....",".CC.....",".CC.....",".CC.....","..CC....","...CCC.."],
    "w_clear":    ["........","..WWW...",".WWWWW..","........","...CC...","..CCCC..","........"],
    "w_rain":     ["..WWWW..",".WWWWWW.",".CCCCCC.","..C..C..",".C..C...","..C..C..","........"],
    "w_sand":     ["........",".OOOOO..","....OO..","..YYYYY.",".OO.....",".YYYYO..","........"],
    "dna_0":      ["..D..D..",".DGDDCD.",".DGGGGD.","..DGGD..",".DCCGGD.",".DCWWCD.","..D..D.."],
    "dna_1":      ["..D..D..",".DCDDGD.",".DCCCCD.","..DCCD..",".DGGCCD.",".DGWWGD.","..D..D.."],
    "nugget":     ["...DDDD...","..DYYYYD..",".DYWYYYYD.","DYYOOYYYYD","DYOYYYYOOD",".DOOYYOOD.","..DDDDDD.."],
    "trophy_0":   [".C......C.","CC.DDDD.CC",".CDDCCDDC.",".CDWDDWDC.","..DDDDDD..",".D.DCCD.D.","..D....D..",".........."],
    "trophy_1":   ["..CCCCCC..",".CDDDDDDC.","CDWWCCWWDC","CDDDDDDDDC",".CDCCCCDC.","..DDDDDD..",".CC....CC.",".........."],
    "trophy_2":   ["...CCCC...",".CCDDDDCC.","CDWCDWCDWC",".CDDDDDDC.","..CDCCDC..",".C.DDDD.C.","C..C..C..C",".........."],
    "trophy_3":   ["....CC....",".C.CDDC.C.","CCDDDDDDCC",".CDWDDWDC.","..CDCCDC..",".C.DDDD.C.","..C....C..",".........."],
    "trophy_4":   ["..C.CC.C..",".CCWWWWCC.","CCDDDDDDCC",".CDWCCWDC.","..CDDDDC..",".CC.CC.CC.","...C..C...",".........."],
    "trophy_q":   [".Y..YY..Y.",".YY.YY.YY.",".YYYYYYYY.",".YRYWWRYY.",".YYYYYYYY.","..YDDDDY..",".YYDDDDYY.","..DDDDDD.."],
    "trophy_t":   ["B........B",".B.BBBB.B.","B.BBOOBB.B",".BBRBBRBB.","B.BBBBBB.B",".B.B..B.B.","B..B..B..B",".........."],
}
_ICON_PAL = {'Y':(242,202,74),'O':(204,132,52),'R':(224,52,64),'W':(244,244,240),'D':(34,26,42),'B':(142,88,54),'K':(22,18,26),'G':(82,216,118),'C':(104,204,244)}
_icon_cache = {}
def blit_pixel_icon(surf, name, x, y, scale=2, tint=None, center=False, silhouette=False):
    key = (name, int(scale), tint, bool(silhouette))
    spr = _icon_cache.get(key)
    if spr is None:
        grid = PIXEL_ICONS[name]; CK = (1, 0, 1)
        base = pygame.Surface((len(grid[0]), len(grid))); base.fill(CK)
        for ry, row in enumerate(grid):
            for rx, ch in enumerate(row):
                if ch != '.':
                    if silhouette: base.set_at((rx, ry), (14, 12, 20))
                    elif tint and ch not in ('D','K','W'): base.set_at((rx, ry), tint)
                    else: base.set_at((rx, ry), _ICON_PAL.get(ch, (230,230,230)))
        spr = pygame.transform.scale(base, (len(grid[0])*scale, len(grid)*scale))
        spr.set_colorkey(CK); _icon_cache[key] = spr
    px, py = int(x), int(y)
    if center: px -= spr.get_width()//2; py -= spr.get_height()//2
    surf.blit(spr, (px, py))
    return spr.get_width(), spr.get_height()

# ==================== ULTRA-FAST STEPPED 2D ADDITIVE LIGHTING ====================
_BAYER2 = ((0, 2), (3, 1))
BAYER_4X4 = ((0,8,2,10),(12,4,14,6),(3,11,1,9),(15,7,13,5))
_band_add_cache, _hud_glow_cache, _gate_bloom_cache = {}, {}, {}

def _get_banded_circle(cache, rb, col, bands):
    key = (rb, col, bands)
    spr = cache.get(key)
    if spr is None:
        sz = rb*2 + 1; spr = pygame.Surface((sz, sz)).convert(); spr.fill((0, 0, 0))
        for frac, mult in bands:
            rc = (min(255, int(col[0]*mult)), min(255, int(col[1]*mult)), min(255, int(col[2]*mult)))
            pygame.draw.circle(spr, rc, (rb, rb), max(1, int(round(rb * frac))))
        if len(cache) > 100: cache.clear()
        cache[key] = spr
    return spr

def stamp_glow(low_surf, wx, wy, rad_px, color, add_strength=0.30):
    rb = max(4, (int(round(rad_px * _SI)) // 4) * 4)
    ast = 0.42 if add_strength >= 0.36 else (0.28 if add_strength >= 0.24 else 0.18)
    bands = ((1.0, 0.22*ast), (0.70, 0.44*ast), (0.40, 0.74*ast))
    spr = _get_banded_circle(_band_add_cache, rb, (int(color[0]), int(color[1]), int(color[2])), bands)
    low_surf.blit(spr, (int(wx * _SI) - rb, int(wy * _SI) - rb), special_flags=pygame.BLEND_RGB_ADD)

def stamp_gate_golden_light(low_surf, gx, gy, rad_px, intensity=1.0):
    rw = max(14, int(round(rad_px * _SI))); rh = max(10, int(round(rw * 0.78)))
    tier = 2 if intensity >= 1.25 else (1 if intensity >= 0.9 else 0)
    key = (rw, rh, tier)
    spr = _gate_bloom_cache.get(key)
    if spr is None:
        spr = pygame.Surface((rw*2+2, rh+4)).convert(); spr.fill((0, 0, 0))
        steps = ((1.00, 0.08), (0.86, 0.15), (0.72, 0.24), (0.58, 0.36), (0.44, 0.50), (0.30, 0.68), (0.16, 0.88))
        mul = (0.72, 0.92, 1.15)[tier]
        for f, a in steps:
            ew, eh = max(2, int(rw*f*2)), max(2, int(rh*f*2)); v = min(1.0, a * mul)
            col = (int(252*v), int(lerp(168, 238, v)*v), int(lerp(48, 138, v)*v))
            pygame.draw.ellipse(spr, col, (rw+1 - ew//2, -eh//2, ew, eh))
        if len(_gate_bloom_cache) > 12: _gate_bloom_cache.clear()
        _gate_bloom_cache[key] = spr
    low_surf.blit(spr, (int(gx * _SI) - rw - 1, int(gy * _SI)), special_flags=pygame.BLEND_RGB_ADD)

def blit_hud_banded_glow(surf, x, y, radius, color, strength=0.36):
    rb = max(4, (int(round(radius * _SI)) // 2) * 2)
    st = 0.40 if strength >= 0.32 else 0.24
    col = (int(color[0]), int(color[1]), int(color[2]))
    key = (rb, col, st)
    spr = _hud_glow_cache.get(key)
    if spr is None:
        low = _get_banded_circle(_band_add_cache, rb, col, ((1.0, 0.22*st), (0.65, 0.48*st), (0.34, 0.80*st)))
        spr = pygame.transform.scale(low, (low.get_width()*PX, low.get_height()*PX)).convert()
        if len(_hud_glow_cache) > 36: _hud_glow_cache.clear()
        _hud_glow_cache[key] = spr
    surf.blit(spr, (int(x) - spr.get_width()//2, int(y) - spr.get_height()//2), special_flags=pygame.BLEND_RGB_ADD)

# ==================== STEPPED PIXEL UI PRIMITIVES ====================
def draw_pixel_box(surf, rect, p, bg, border=UI_BORDER, hi=None, sh=None, notch=1):
    x, y, w, h = rect.x, rect.y, rect.width, rect.height; n = notch * p
    if w <= n*2 or h <= n*2:
        pygame.draw.rect(surf, bg, rect)
        if border: pygame.draw.rect(surf, border, rect, p)
        return
    pygame.draw.rect(surf, bg, (x+n, y, w-2*n, h)); pygame.draw.rect(surf, bg, (x, y+n, w, h-2*n))
    if hi: pygame.draw.rect(surf, hi, (x+n, y+p, w-2*n, p)); pygame.draw.rect(surf, hi, (x+p, y+n, p, h-2*n))
    if sh: pygame.draw.rect(surf, sh, (x+n, y+h-2*p, w-2*n, p)); pygame.draw.rect(surf, sh, (x+w-2*p, y+n, p, h-2*n))
    if border:
        pygame.draw.rect(surf, border, (x+n, y, w-2*n, p)); pygame.draw.rect(surf, border, (x+n, y+h-p, w-2*n, p))
        pygame.draw.rect(surf, border, (x, y+n, p, h-2*n)); pygame.draw.rect(surf, border, (x+w-p, y+n, p, h-2*n))
        for i in range(notch):
            off = (i+1)*p
            for cx, cy in ((x+n-off,y+off),(x+w-n+off-p,y+off),(x+n-off,y+h-off-p),(x+w-n+off-p,y+h-off-p)):
                pygame.draw.rect(surf, border, (cx, cy, p, p))

def draw_pixel_ribbon(surf, rect, p, bg=UI_RIBBON):
    x, y, w, h = rect.x, rect.y, rect.width, rect.height; st = p*2
    pygame.draw.rect(surf, bg, (x+st*2, y, w-st*4, h))
    pygame.draw.rect(surf, bg, (x+st, y+p*2, w-st*2, h-p*4))
    pygame.draw.rect(surf, bg, (x, y+p*4, w, max(p*2, h-p*8)))
    pygame.draw.rect(surf, UI_HI, (x+st*2, y, w-st*4, p)); pygame.draw.rect(surf, UI_SH, (x+st*2, y+h-p, w-st*4, p))

def draw_pixel_wave(surf, x, y, count, p, color=UI_ACCENT):
    for i in range(count):
        wx = x + i*p*4; pygame.draw.rect(surf, color, (wx, y+p, p*2, p)); pygame.draw.rect(surf, color, (wx+p*2, y, p*2, p))

def draw_pixel_badge(surf, x, y, text, p, bg, fg=UI_TEXT, border=None, fixed_h=None):
    tw, th = font_badge.size(text); bw = tw + p*5
    bh = fixed_h if fixed_h is not None else max(th + p*3, int(20*UI_S))
    r = pygame.Rect(int(x), int(y), bw, bh)
    draw_pixel_box(surf, r, p, bg, border=border or UI_BORDER, notch=1)
    draw_text_shadow(surf, font_badge, text, (r.centerx, r.y+(bh-th)//2), fg, UI_SH, align_center=True, off=max(1, p//2))
    return bw, bh

def draw_dark_card(surf, rect, bg=UI_BG, border=UI_BORDER):
    p = UI_P
    draw_pixel_box(surf, rect.move(p*2, p*2), p, (10,8,14), border=None, notch=2)
    draw_pixel_box(surf, rect, p, bg, border=border, hi=UI_HI, sh=UI_SH, notch=2)
    inner = rect.inflate(-p*4, -p*4)
    if inner.width > p*8 and inner.height > p*8: pygame.draw.rect(surf, UI_RIBBON, inner, max(1, p//2))

UI_S = max(0.88, min(1.28, WIDTH / 900.0))
font_title_size = max(16, int(20*UI_S))
font_badge = load_ui_font(max(12, int(14*UI_S)))
font_label = load_ui_font(max(12, int(14*UI_S)))
font_value = load_ui_font(max(12, int(14*UI_S)))
font_float_base = max(13, int(16*UI_S))
font_menu_body = load_ui_font(max(12, int(15*UI_S)))
font_menu_small = load_ui_font(max(11, int(13*UI_S)))

HUD_PAD_X = max(12, int(16*UI_S)); HUD_ROW1_Y = int(8*UI_S)
HUD_ROW1_H = max(font_badge.get_height()+UI_P*5, int(36*UI_S))
HUD_ROW2_Y = HUD_ROW1_Y+HUD_ROW1_H+int(8*UI_S)
HUD_BAR_H = max(font_label.get_height()+UI_P*3, int(23*UI_S))
HUD_ROW3_Y = HUD_ROW2_Y+HUD_BAR_H+int(6*UI_S)
HUD_ROW4_Y = HUD_ROW3_Y+HUD_BAR_H+int(6*UI_S)
HUD_ROW5_Y = HUD_ROW4_Y+HUD_BAR_H+int(7*UI_S)
HUD_ROW5_H = max(font_label.get_height()+UI_P*4, int(26*UI_S))
HUD_BAR_HEIGHT = HUD_ROW5_Y+HUD_ROW5_H+int(9*UI_S)

SAFE_PAD_X = max(12, int(WIDTH*0.022)); SAFE_PAD_BOTTOM = max(16, int(HEIGHT*0.020))
MIN_X, MAX_X = (SAFE_PAD_X//PX)*PX, ((WIDTH-SAFE_PAD_X)//PX)*PX
MIN_Y, MAX_Y = ((HUD_BAR_HEIGHT+PX)//PX)*PX, ((HEIGHT-SAFE_PAD_BOTTOM)//PX)*PX
CAM_X, CAM_Y = (MIN_X + MAX_X) * 0.5, MIN_Y + (MAX_Y - MIN_Y) * 0.46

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

# ==================== PRE-BAKED DAY / DUSK / NIGHT TERRARIUM (CLEAN — NO EYE RINGS!) ====================
def generate_terrarium_variants():
    low = pygame.Surface((PW, PH)).convert(); rng = random.Random(77)
    c_deep, c_base, c_mid, c_warm, c_sand = (38,30,32),(52,42,38),(66,54,46),(82,68,54),(96,80,64)
    c_moss_d, c_moss, c_moss_hi, c_out = (42,62,44),(62,92,56),(94,132,74),(24,18,28)
    strata = (c_base, c_mid, c_warm, c_mid, c_deep, c_base, c_mid)
    for y in range(PH):
        for x in range(PW):
            wave = math.sin(x*0.025+y*0.008)*18.0 + math.cos(x*0.06-y*0.015)*7.0
            tf = max(0.0, min(len(strata)-1.001, ((y+wave)/float(PH))*(len(strata)-1)))
            idx = int(tf); low.set_at((x, y), strata[idx+1] if (tf-idx)>((_BAYER2[y&1][x&1]+0.5)/4.0) else strata[idx])
    for _ in range(30):
        cx, cy, rx, ry = rng.randint(0,PW), rng.randint(0,PH), rng.randint(20,52), rng.randint(14,34)
        p1, p2, col = rng.uniform(0,6.28), rng.uniform(0,6.28), rng.choice((c_deep,c_mid,c_warm,c_sand))
        for py in range(max(0,cy-int(ry*1.4)), min(PH,cy+int(ry*1.4))):
            dy = (py-cy)/float(ry)
            for px in range(max(0,cx-int(rx*1.4)), min(PW,cx+int(rx*1.4))):
                dx = (px-cx)/float(rx); ang = math.atan2(dy, dx)
                d = math.hypot(dx, dy) / (1.0+math.sin(ang*3+p1)*0.24+math.cos(ang*5+p2)*0.14)
                if d<1.0 and ((1-d)>0.48 or (1-d)>((_BAYER2[py&1][px&1]+0.5)/4.0)*0.68): low.set_at((px, py), col)
    specks = (c_deep, c_mid, c_warm, c_sand, (32,24,28), (114,96,76))
    for _ in range(int(PW*PH*0.015)): low.set_at((rng.randint(0,PW-1), rng.randint(0,PH-1)), rng.choice(specks))
    for side in (-1, 1):
        for r_i in range(4):
            rx = 0 if side==-1 else PW-1; ry = int(PH*(0.20+r_i*0.20))+rng.randint(-18,18)
            ang = rng.uniform(-0.35,0.35) if side==-1 else math.pi+rng.uniform(-0.35,0.35); pts = [(rx, ry)]
            for _ in range(7):
                ang += rng.uniform(-0.32,0.32); rx += int(math.cos(ang)*rng.randint(6,11)); ry += int(math.sin(ang)*rng.randint(5,9)); pts.append((rx, ry))
            pygame.draw.lines(low, c_out, False, pts, 4); pygame.draw.lines(low, (72,50,38), False, pts, 2)
            pygame.draw.lines(low, (112,82,58), False, [(p[0],p[1]-1) for p in pts[:-2]], 1)
    for _ in range(14):
        fx, fy = rng.randint(24,PW-24), rng.randint(int(PH*0.14),PH-24)
        for _ in range(3): nx, ny = fx+rng.randint(-6,6), fy+rng.randint(-5,5); pygame.draw.line(low,(34,26,30),(fx,fy),(nx,ny),1); fx, fy = nx, ny
    for _ in range(28):
        kx, ky, kw, kh = rng.randint(12,PW-16), rng.randint(int(PH*0.12),PH-16), rng.randint(5,11), rng.randint(3,6)
        pygame.draw.ellipse(low,(20,14,24),(kx+1,ky+1,kw+2,kh+2)); pygame.draw.ellipse(low,c_out,(kx-1,ky-1,kw+2,kh+2))
        pygame.draw.ellipse(low,(88,76,74),(kx,ky,kw,kh)); pygame.draw.ellipse(low,(116,102,94),(kx+1,ky,max(2,kw-3),max(2,kh-2)))
        low.set_at((kx+2,ky+1),(154,140,126))
        if rng.random()<0.35: mx,my = kx+kw, ky+kh-1; low.set_at((mx,my),c_moss_d); low.set_at((mx+1,my-1),c_moss); low.set_at((mx,my-1),c_moss_hi)
        if rng.random()<0.22: mx,my = kx-2, ky+kh-2; low.set_at((mx,my+1),(212,198,174)); pygame.draw.rect(low,(186,68,62),(mx-1,my-1,3,2)); low.set_at((mx,my-1),(242,224,206))
    for _ in range(52):
        kx, ky, kw, kh = rng.randint(6,PW-8), rng.randint(10,PH-8), rng.randint(2,4), rng.randint(1,2)
        pygame.draw.rect(low,c_out,(kx-1,ky,kw+2,kh+2)); pygame.draw.rect(low,(98,86,78),(kx,ky,kw,kh)); low.set_at((kx,ky),(138,124,110))
    for _ in range(44):
        mx, my = rng.randint(10,PW-10), rng.randint(int(PH*0.12),PH-10)
        low.set_at((mx,my),c_moss_d); low.set_at((mx+1,my),c_moss_d); low.set_at((mx-1,my-1),c_moss); low.set_at((mx+1,my-1),c_moss); low.set_at((mx+2,my-1),c_moss_hi); low.set_at((mx,my-2),c_moss_hi)
    def _bake(tint):
        s = low.copy(); tmp = pygame.Surface((PW, PH)).convert()
        tmp.fill(tint_rgb((255, 255, 255), tint))
        s.blit(tmp, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        return s
    return low, _bake(DUSK_TINT), _bake(NIGHT_TINT)

def _draw_desert_dome(surf, cx, cy, r, c_dark, c_mid, c_lit, c_rim):
    pygame.draw.ellipse(surf,(92,62,40),(cx-r-2,cy-r//3+3,r*2+6,r))
    pts = [(cx-r,cy+r//4),(cx-int(r*0.86),cy-int(r*0.32)),(cx-int(r*0.42),cy-int(r*0.72)),(cx,cy-int(r*0.80)),(cx+int(r*0.42),cy-int(r*0.72)),(cx+int(r*0.86),cy-int(r*0.32)),(cx+r,cy+r//4)]
    pygame.draw.polygon(surf,c_dark,pts); pygame.draw.polygon(surf,(38,24,20),pts,2)
    pygame.draw.polygon(surf,c_mid,[(cx-int(r*0.78),cy+r//5),(cx-int(r*0.56),cy-int(r*0.52)),(cx,cy-int(r*0.72)),(cx+int(r*0.52),cy-int(r*0.42)),(cx+int(r*0.64),cy+r//5)])
    pygame.draw.ellipse(surf,c_lit,(cx-r//2,cy-int(r*0.68),r,r//2)); pygame.draw.line(surf,c_rim,(cx-r//3,cy-int(r*0.66)),(cx+r//6,cy-int(r*0.66)),1)
    tw, th = max(5,r//4), max(6,r//3); pygame.draw.ellipse(surf,(24,16,18),(cx-tw,cy-th//2+2,tw*2,th*2)); pygame.draw.rect(surf,(24,16,18),(cx-tw,cy+th//2,tw*2,th//2))

def _draw_crystal_cluster(surf, x, y, sc, cd, cm, chi):
    for ox,oy,w,h in ((-6,2,4,11),(0,0,5,16),(6,3,4,9)):
        cx,cy,sw,sh = x+int(ox*sc), y+int(oy*sc), max(2,int(w*sc)), max(4,int(h*sc))
        poly = [(cx,cy-sh),(cx+sw,cy-sh//4),(cx+sw-1,cy+2),(cx-sw+1,cy+2),(cx-sw,cy-sh//4)]
        pygame.draw.polygon(surf,cd,poly); pygame.draw.polygon(surf,(22,18,28),poly,1)
        pygame.draw.polygon(surf,cm,[(cx,cy-sh),(cx+sw//2,cy-sh//4),(cx,cy+1),(cx-sw+1,cy-sh//4)])
        pygame.draw.line(surf,chi,(cx,cy-sh+1),(cx-sw//2,cy-sh//3),1)

def generate_terrarium_menu_bg():
    for path in (_data_path("menu_bg.png"), os.path.join(os.getcwd(), "menu_bg.png")):
        if os.path.exists(path):
            try: return pygame.transform.scale(pygame.image.load(path).convert(), (WIDTH, HEIGHT)).convert()
            except Exception: pass
    low = pygame.Surface((PW, PH)).convert(); rng = random.Random(2026); sc = PW/270.0
    def S(v): return max(1, int(round(v*sc)))
    sb = ((156,118,78),(176,136,88),(194,152,98),(182,140,90),(162,122,78),(142,104,68)); cy0 = int(PH*0.30)
    for y in range(PH):
        if y < cy0: pygame.draw.line(low,(56,36,30) if y<cy0*0.55 else (82,54,40),(0,y),(PW,y))
        else:
            tf = ((y-cy0)/float(max(1,PH-cy0)))*(len(sb)-1); idx = min(len(sb)-2,int(tf))
            for x in range(PW): low.set_at((x,y),sb[idx+1] if (tf-idx)>((_BAYER2[y&1][x&1]+0.5)/4.0) else sb[idx])
    for po,wp in ((0.50,44),(0.34,18),(0.68,18)):
        pts = [(int(PW*po+math.sin(y*0.025+po*5)*S(22)),y) for y in range(cy0-S(6),PH,S(8))]
        pygame.draw.lines(low,(214,178,118),False,pts,S(wp)); pygame.draw.lines(low,(192,152,98),False,pts,max(1,S(wp*0.65)))
    for _ in range(int(PW*PH*0.015)): low.set_at((rng.randint(0,PW-1),rng.randint(cy0,PH-1)),rng.choice(((142,104,68),(216,184,126),(122,86,56),(176,136,88))))
    cp = [(0,0),(PW,0),(PW,int(PH*0.26)),(int(PW*0.82),int(PH*0.18)),(int(PW*0.74),int(PH*0.06)),(int(PW*0.50),int(PH*0.03)),(int(PW*0.26),int(PH*0.06)),(int(PW*0.18),int(PH*0.18)),(0,int(PH*0.26))]
    pygame.draw.polygon(low,(42,26,26),cp); pygame.draw.lines(low,(98,66,48),False,cp[2:-1],S(2))
    for tx,th in ((0.08,28),(0.16,22),(0.24,14),(0.76,16),(0.84,24),(0.92,30)): cx=int(PW*tx); pygame.draw.polygon(low,(58,36,30),[(cx-S(8),0),(cx+S(8),0),(cx,S(th))])
    gx0,gy0,gw,gh = int(PW*0.22),int(PH*0.07),int(PW*0.56),int(PH*0.21)
    pygame.draw.rect(low,(28,24,34),(gx0-S(4),gy0-S(4),gw+S(8),gh+S(6))); pygame.draw.rect(low,(78,72,86),(gx0-S(4),gy0-S(4),gw+S(8),gh+S(6)),S(2))
    ix,iw = gx0+int(gw*0.20),int(gw*0.60); pygame.draw.rect(low,(34,14,24),(ix,gy0,iw,gh))
    for rf,cg in ((0.96,(56,16,28)),(0.80,(88,20,34)),(0.64,(126,26,38)),(0.48,(168,36,44)),(0.32,(214,52,52)),(0.18,(246,88,72))):
        ew,eh = int(iw*rf),int(gh*rf); pygame.draw.ellipse(low,cg,(PW//2-ew//2,gy0+int(gh*0.52)-eh//2,ew,eh))
    dw = int(gw*0.21)
    for sdx in (gx0,gx0+gw-dw):
        pygame.draw.rect(low,(62,58,70),(sdx,gy0,dw,gh)); pygame.draw.rect(low,(94,88,102),(sdx+S(3),gy0+S(3),dw-S(6),gh-S(6)),S(2)); pygame.draw.rect(low,(32,28,38),(sdx,gy0,dw,gh),S(2))
        for ly in (0.28,0.42,0.56): pygame.draw.rect(low,(238,66,62),(sdx+dw//2-S(3),gy0+int(gh*ly),S(6),S(3)))
    for side in (-1,1):
        cc = int(PW*(0.12 if side==-1 else 0.88)); cl = [(0 if side==-1 else PW,int(PH*0.36)),(cc+side*S(22),int(PH*0.34)),(cc+side*S(26),int(PH*0.26)),(0 if side==-1 else PW,int(PH*0.25))]
        pygame.draw.polygon(low,(118,78,48),cl); pygame.draw.polygon(low,(48,30,24),cl,S(2)); pygame.draw.line(low,(196,148,92),cl[2],cl[3],S(3))
        if side==-1: _draw_crystal_cluster(low,int(PW*0.09),int(PH*0.29),sc*1.15,(38,118,176),(86,192,238),(212,248,255))
        else: _draw_crystal_cluster(low,int(PW*0.91),int(PH*0.29),sc*1.15,(166,76,26),(236,144,48),(254,232,162))
    bx,by = PW//2, int(PH*0.255); pygame.draw.ellipse(low,(98,66,46),(bx-S(42),by+S(18),S(84),S(16)))
    for side in (-1,1):
        for ly,rx,ry in ((-6,38,10),(2,54,18),(10,44,28)):
            p0,p1,p2 = (bx+side*S(14),by+S(ly)),(bx+side*S(rx*0.64),by+S(ly-10)),(bx+side*S(rx),by+S(ly+ry))
            pygame.draw.line(low,(20,16,26),p0,p1,S(7)); pygame.draw.line(low,(20,16,26),p1,p2,S(5)); pygame.draw.line(low,(78,72,90),p0,p1,S(4)); pygame.draw.line(low,(62,56,74),p1,p2,S(3))
            pygame.draw.line(low,(218,58,74),p0,p1,S(1)); pygame.draw.rect(low,(142,138,154),(p1[0]-S(2),p1[1]-S(2),S(4),S(4)))
        sx_p,sy_p = bx+side*S(22),by-S(16); pygame.draw.rect(low,(254,228,118),(sx_p,sy_p,S(2),S(2))); pygame.draw.line(low,(248,188,68),(sx_p-S(4),sy_p),(sx_p+S(4),sy_p),1)
    bo = [(bx,by-S(22)),(bx+S(22),by-S(9)),(bx+S(18),by+S(12)),(bx,by+S(19)),(bx-S(18),by+S(12)),(bx-S(22),by-S(9))]
    pygame.draw.polygon(low,(24,20,30),bo); pygame.draw.polygon(low,(98,42,54),bo,S(2))
    bi = [(bx,by-S(17)),(bx+S(15),by-S(7)),(bx+S(12),by+S(9)),(bx,by+S(14)),(bx-S(12),by+S(9)),(bx-S(15),by-S(7))]
    pygame.draw.polygon(low,(54,48,66),bi); pygame.draw.line(low,(154,148,168),(bx-S(10),by-S(7)),(bx+S(10),by-S(7)),S(2))
    for side in (-1,1): pygame.draw.line(low,(238,58,72),(bx+side*S(3),by+S(6)),(bx+side*S(13),by+S(1)),S(3)); pygame.draw.line(low,(254,236,232),(bx+side*S(4),by+S(6)),(bx+side*S(11),by+S(2)),S(1))
    pygame.draw.rect(low,(238,62,74),(bx-S(3),by-S(7),S(6),S(6))); pygame.draw.rect(low,(254,242,240),(bx-S(1),by-S(6),S(2),S(2)))
    _draw_desert_dome(low,int(PW*0.16),int(PH*0.74),S(20),(146,104,58),(182,138,82),(218,176,112),(242,212,148))
    _draw_desert_dome(low,int(PW*0.84),int(PH*0.74),S(22),(146,104,58),(182,138,82),(218,176,112),(242,212,148))
    _draw_desert_dome(low,int(PW*0.26),int(PH*0.84),S(11),(132,92,52),(168,124,72),(204,162,102),(232,198,136))
    _draw_crystal_cluster(low,int(PW*0.92),int(PH*0.79),sc*1.2,(38,118,176),(86,192,238),(212,248,255))
    fx,fy = int(PW*0.79),int(PH*0.89); pygame.draw.line(low,(218,202,168),(fx-S(12),fy+S(3)),(fx+S(12),fy-S(3)),S(3))
    for rx in (-8,-3,2,7): pygame.draw.line(low,(238,224,192),(fx+S(rx),fy-S(5)),(fx+S(rx+2),fy+S(4)),S(2))
    for ax,ay,ac in ((0.23,0.77,(182,92,48)),(0.75,0.77,(168,122,42)),(0.60,0.75,(122,68,42)),(0.28,0.88,(162,82,42)),(0.74,0.84,(148,78,42))):
        axp,ayp = int(PW*ax),int(PH*ay); pygame.draw.rect(low,(34,24,20),(axp-S(4),ayp,S(8),S(3))); pygame.draw.rect(low,ac,(axp-S(3),ayp,S(6),S(2)))
    for side in (-1,1):
        cxl = 0 if side==-1 else PW; crp = [(cxl,PH),(cxl,int(PH*0.85)),(cxl-side*S(48),int(PH*0.92)),(cxl-side*S(72),PH)]
        pygame.draw.polygon(low,(68,44,34),crp); pygame.draw.polygon(low,(34,22,22),crp,S(2))
    _draw_crystal_cluster(low,int(PW*0.18),int(PH*0.96),sc*1.25,(38,118,176),(86,192,238),(212,248,255))
    sx,sy = PW//2, int(PH*0.89); pygame.draw.ellipse(low,(112,78,48),(sx-S(36),sy-S(2),S(72),S(22)))
    for side in (-1,1):
        for dy,rx,ry in ((-2,36,-3),(4,44,4),(11,40,12),(17,30,19)):
            p0,p1,p2 = (sx+side*S(12),sy+S(dy)),(sx+side*S(rx*0.62),sy+S(dy+ry-9)),(sx+side*S(rx),sy+S(dy+ry+2))
            pygame.draw.line(low,(18,14,22),p0,p1,S(5)); pygame.draw.line(low,(18,14,22),p1,p2,S(3)); pygame.draw.line(low,(78,72,92),p0,p1,S(2)); pygame.draw.rect(low,(238,128,48),(p1[0]-S(1),p1[1]-S(1),S(3),S(3)))
        c0,c1,c2,c3,c4 = (sx+side*S(13),sy-S(4)),(sx+side*S(30),sy-S(15)),(sx+side*S(22),sy-S(34)),(sx+side*S(12),sy-S(26)),(sx+side*S(18),sy-S(15))
        pygame.draw.line(low,(20,16,26),c0,c1,S(6)); pygame.draw.line(low,(74,66,86),c0,c1,S(3)); pygame.draw.polygon(low,(32,26,40),[c1,c2,c3,c4]); pygame.draw.lines(low,(226,132,58),True,[c1,c2,c3,c4],S(1))
    for i in range(6):
        w,yy = S(18-i*2), sy-S(6)+S(i*5); pts = [(sx-w,yy),(sx,yy-S(5)),(sx+w,yy),(sx,yy+S(6))]
        pygame.draw.polygon(low,(32,26,40),pts); pygame.draw.polygon(low,(78,66,88),pts,S(1)); pygame.draw.line(low,(194,186,208),(sx-w//2,yy-S(2)),(sx+w//2,yy-S(2)),S(1)); pygame.draw.rect(low,(238,128,48),(sx-S(1),yy-S(1),S(2),S(2)))
    pygame.draw.polygon(low,(42,34,50),[(sx,sy-S(14)),(sx+S(10),sy-S(8)),(sx+S(7),sy-S(2)),(sx-S(7),sy-S(2)),(sx-S(10),sy-S(8))])
    pygame.draw.rect(low,(248,212,72),(sx-S(4),sy-S(10),S(2),S(2))); pygame.draw.rect(low,(248,212,72),(sx+S(2),sy-S(10),S(2),S(2)))
    tp = [(sx,sy+S(18)),(sx+S(5),sy+S(9)),(sx+S(6),sy-S(3)),(sx+S(2),sy-S(16)),(sx,sy-S(29))]
    pygame.draw.lines(low,(18,14,22),False,tp,S(6)); pygame.draw.lines(low,(86,42,36),False,tp,S(4)); pygame.draw.lines(low,(238,136,52),False,tp,S(2))
    pygame.draw.rect(low,(242,198,72),(sx-S(3),sy-S(34),S(6),S(6))); pygame.draw.rect(low,(254,246,214),(sx-S(1),sy-S(33),S(2),S(3))); pygame.draw.line(low,(246,238,218),(sx,sy-S(34)),(sx,sy-S(40)),S(1))
    return pygame.transform.scale(low, (WIDTH, HEIGHT)).convert()

terrain_day, terrain_dusk, terrain_night = generate_terrarium_variants()
menu_bg_surf = generate_terrarium_menu_bg()
menu_motes = [[random.uniform(0,WIDTH), random.uniform(0,HEIGHT), random.uniform(-12,12), random.uniform(-20,-6),
               random.choice(((242,206,86),(238,162,92),(118,204,232),(252,232,164))),
               random.uniform(0,6.28), random.uniform(3.5,6.5)] for _ in range(12)]
day_motes = [[random.uniform(MIN_X,MAX_X), random.uniform(MIN_Y,MAX_Y), random.uniform(-6,8), random.uniform(-9,-3)] for _ in range(14)]

low_world_surf = pygame.Surface((PW, PH)).convert()
low_leap_surf = pygame.Surface((PW, PH)).convert(); low_leap_surf.set_colorkey((1, 0, 1))
low_mercy_overlay = pygame.Surface((PW, PH)).convert(); low_mercy_overlay.fill((8, 6, 14)); low_mercy_overlay.set_alpha(118)
menu_scrim = pygame.Surface((WIDTH, HEIGHT)).convert(); menu_scrim.fill((14, 10, 18)); menu_scrim.set_alpha(48)
flash_surf = pygame.Surface((WIDTH, HEIGHT)).convert()
_eye_glow_surf = pygame.Surface((19, 19)).convert(); _eye_glow_surf.fill((0, 0, 0))
pygame.draw.circle(_eye_glow_surf, (48, 6, 10), (9, 9), 9)
pygame.draw.circle(_eye_glow_surf, (112, 12, 20), (9, 9), 5)
pygame.draw.circle(_eye_glow_surf, (195, 24, 34), (9, 9), 2)

C_GROUND_SHADOW, C_CHROME = (22, 16, 28), (224, 228, 236)
NORM_PAL   = {'dark':(26,22,34),'plate':(48,40,58),'mid':(76,64,88),'spec':(184,174,198),'edge':(212,208,224),'shadow_edge':(16,12,20),'neon':(220,68,88),'core':(232,144,68),'fissure':(182,58,66)}
OD_PAL     = {'dark':(48,18,24),'plate':(88,32,40),'mid':(130,44,52),'spec':(240,194,134),'edge':(234,132,58),'shadow_edge':(24,10,14),'neon':(240,208,74),'core':(250,238,172),'fissure':(222,110,44)}
MAGMA_PAL  = {'dark':(28,14,18),'plate':(58,26,22),'mid':(114,40,24),'spec':(244,168,64),'edge':(238,114,40),'shadow_edge':(16,8,10),'neon':(248,218,78),'core':(252,246,198),'fissure':(234,132,38)}
POISON_PAL = {'dark':(20,38,24),'plate':(34,76,42),'mid':(56,124,62),'spec':(164,244,142),'edge':(112,232,108),'shadow_edge':(12,24,16),'neon':(146,252,112),'core':(198,254,154),'fissure':(86,212,92)}
DOWNED_PAL = {'dark':(24,20,26),'plate':(40,34,44),'mid':(54,48,58),'spec':(108,102,114),'edge':(122,116,128),'shadow_edge':(14,12,18),'neon':(116,54,62),'core':(112,74,46),'fissure':(84,44,48)}

# ==================== MATH & 2.5D IK HELPERS ====================
def damp(k, dt60): return 1.0 - (1.0 - max(0.0, min(0.999, k))) ** max(0.01, dt60)
def lerp(a, b, t): return a + (b - a) * t
def lerp_3d(p1, p2, t): return (lerp(p1[0], p2[0], t), lerp(p1[1], p2[1], t), lerp(p1[2], p2[2], t))
def ease_in_out_quint(t): t = clamp(t, 0.0, 1.0); return t*t*t*(t*(t*6.0 - 15.0) + 10.0)
def norm_angle(a): return (a + math.pi) % (2.0 * math.pi) - math.pi
def angle_diff(a, b): return (b - a + math.pi) % (2.0 * math.pi) - math.pi
def safe_set_at(surf, x, y, col):
    ix, iy = int(round(x)), int(round(y))
    if 0 <= ix < surf.get_width() and 0 <= iy < surf.get_height(): surf.set_at((ix, iy), col)

def scale_vec_to_len(vx, vy, vz, tl):
    ln = math.sqrt(vx*vx + vy*vy + vz*vz)
    if ln < 0.0001: return tl, 0.0, 0.0
    inv = tl / ln; return vx*inv, vy*inv, vz*inv

def steer_inward(x, y, ang, margin=56.0, k=0.22):
    ix = (1.0 if x < MIN_X + margin else (-1.0 if x > MAX_X - margin else 0.0))
    iy = (1.0 if y < MIN_Y + margin else (-1.0 if y > MAX_Y - margin else 0.0))
    if ix != 0.0 or iy != 0.0: return norm_angle(ang + norm_angle(math.atan2(iy, ix) - ang) * k)
    return ang

def solve_ik(p0x, p0y, p2x, p2y, l1, l2, flip=1):
    dx, dy = p2x - p0x, p2y - p0y; rd = math.hypot(dx, dy)
    md = max(0.5, abs(l1 - l2) + 0.5); d = max(md, min(rd, max(md + 0.1, l1 + l2 - 0.15)))
    ja = math.atan2(dy, dx) + math.acos(max(-1.0, min(1.0, (l1*l1 + d*d - l2*l2)/(2.0*l1*d)))) * flip
    return p0x + math.cos(ja)*l1, p0y + math.sin(ja)*l1

def solve_3seg_ik_25d(root3d, foot3d, l1, l2, l3, femur_lift_bias=0.0):
    rx, ry, rz = root3d; fx, fy, fz = foot3d; hx, hy = fx - rx, fy - ry; horiz = math.hypot(hx, hy)
    ux, uy = (hx/horiz, hy/horiz) if horiz >= 0.001 else (1.0, 0.0)
    horiz = max(0.001, horiz); dz_total = fz - rz; dist_3d = math.hypot(horiz, dz_total)
    ext = clamp(dist_3d / max(0.01, l1+l2+l3), 0.12, 0.995)
    alpha1 = clamp(lerp(1.14, 0.22, ext**0.85) + femur_lift_bias, 0.05, 1.42)
    r1, z1 = math.cos(alpha1)*l1, rz + math.sin(alpha1)*l1
    max_23, min_23 = max(0.05, l2+l3-0.05), abs(l2-l3)+0.05
    dr, dz = horiz - r1, fz - z1; dist_23 = math.hypot(dr, dz)
    if dist_23 > max_23:
        blend = clamp((dist_23 - max_23) / max(0.5, l1*0.65), 0.0, 1.0)
        alpha1 = lerp(alpha1, clamp(math.atan2(dz_total, horiz) + 0.18, -0.3, 1.2), blend)
        r1, z1 = math.cos(alpha1)*l1, rz + math.sin(alpha1)*l1
        dr, dz = horiz - r1, fz - z1; dist_23 = math.hypot(dr, dz)
    dist_23 = clamp(dist_23, min_23, max_23)
    ang2 = math.atan2(dz, dr) + math.acos(clamp((l2*l2 + dist_23*dist_23 - l3*l3)/max(0.001, 2.0*l2*dist_23), -1.0, 1.0))
    return (rx + ux*r1, ry + uy*r1, z1), (rx + ux*(r1 + math.cos(ang2)*l2), ry + uy*(r1 + math.cos(ang2)*l2), max(fz + 0.6, z1 + math.sin(ang2)*l2))

def clamp_reach(hx, hy, fx, fy, mr):
    dx, dy = fx - hx, fy - hy; d = math.hypot(dx, dy)
    return (hx + dx/d*mr, hy + dy/d*mr) if (d > mr and d > 1e-4) else (fx, fy)

def to_world(lx, ly, bx, by, ang, sw=1.0, S=1.0):
    c, s = math.cos(ang), math.sin(ang); ly *= sw
    return int(bx + (lx*c - ly*s)*S), int(by + (lx*s + ly*c)*S)

def rot_oval_pts(cx, cy, rx, ry, ang, taper=0.0, n=10):
    ck, sk = math.cos(ang), math.sin(ang); pts = []
    for i in range(n):
        fi = 6.28318*i/n; lx, ly = math.cos(fi)*rx, math.sin(fi)*ry
        if taper and lx < 0.0: ly *= max(0.26, 1.0 + (lx/rx)*taper)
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
        end = min(dist, cur + dash)
        pygame.draw.line(surf, color, _pt(p1[0]+ux*cur, p1[1]+uy*cur), _pt(p1[0]+ux*end, p1[1]+uy*end), w)
        cur += dash + gap

def draw_arc_low(surf, p1, p2, cm, cc=C_CHROME, segs=3, jit=4, S=1.0):
    pts = [p1]; dx, dy = (p2[0]-p1[0])/float(segs), (p2[1]-p1[1])/float(segs)
    for i in range(1, segs): pts.append((p1[0]+dx*i+random.uniform(-jit,jit)*S, p1[1]+dy*i+random.uniform(-jit,jit)*S))
    pts.append(p2); lp = _pts(pts)
    pygame.draw.lines(surf, cm, False, lp, _lw(2.6*S)); pygame.draw.lines(surf, cc, False, lp, _lw(1.2*S))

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
    lp = _pts(pts); pygame.draw.lines(surf, (22,18,26), False, lp, _lw(3.6*S)); pygame.draw.lines(surf, cs, False, lp, _lw(1.8*S))# ==================== FLOATING TEXT, PICKUPS & TERRARIUM CREATURES ====================
class FloatingText:
    def __init__(self, x, y, text, color, scale=1.0, life=48.0):
        self.x, self.y = clamp_x(x, 28), clamp_y(y, 24)
        self.vy = -1.15 * max(0.75, scale); self.life = self.max_life = float(life)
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
        for side in (-1, 1):
            pygame.draw.line(surf, (232,238,246), (ix,iy), (int(ix+math.cos(perp)*side*(1.4+wx)), int(iy+math.sin(perp)*side*(1.4+wx))), 1)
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
            wob = math.sin(self.phase-i*0.85)*1.0
            sx = int(self.x*_SI - ca*i*2.1 + nx*wob); sy = int(self.y*_SI - sa*i*2.1 + ny*wob)
            rad = 2 if i < 4 else 1
            pygame.draw.circle(surf, C_GROUND_SHADOW, (sx+1, sy+1), rad)
            pygame.draw.circle(surf, self.c_out, (sx, sy), rad+1)
            pygame.draw.circle(surf, self.c_body if i>0 else self.c_hi, (sx, sy), rad)
            if i < 3: surf.set_at((max(0,min(PW-1,sx)), max(0,min(PH-1,sy-1))), self.c_hi)
            if i == 0: surf.set_at((max(0,min(PW-1,int(sx+ca))), max(0,min(PH-1,int(sy+sa)))), (24,18,22))

# ==================== ARMORED LADYBUG (2.25x + NATURALLY EATS CATERPILLARS EVERY ~30s!) ====================
class ArmoredLadybug:
    def __init__(self):
        self.x, self.y = random.uniform(MIN_X+90, MAX_X-90), random.uniform(MIN_Y+90, MAX_Y-90)
        self.angle, self.speed = random.uniform(-math.pi, math.pi), random.uniform(0.68, 0.94)
        self.turn_timer, self.phase = random.uniform(55, 145), random.uniform(0, 6.28)
        self.armor_hp, self.exposed_timer, self.clank_cd, self.alive = 2, 0.0, 0.0, True
        self.rx, self.ry = 40.0, 34.0
        self.cat_eat_cd = random.uniform(14.0, 26.0)
        self.munch_timer = 0.0; self.munch_col = (154, 212, 96)

    def hit_by_slam(self, is_magma=False):
        if not self.alive or self.armor_hp <= 0: return
        self.munch_timer = 0.0
        self.armor_hp = max(0, self.armor_hp - (2 if is_magma else 1))
        if self.armor_hp == 1:
            play_snd(snd_crack); haptic(90, 180)
            emit_particles(self.x, self.y, (214, 52, 58), 12, 1.05)
            spawn_float_text(self.x, self.y - 38, "CRACKED!", (248, 196, 98), 0.92, 42)
        else: self.shatter_shell()

    def shatter_shell(self):
        if not self.alive: return
        self.armor_hp = 0; self.exposed_timer = 11.0; self.munch_timer = 0.0
        play_snd(snd_crack); haptic(130, 220)
        emit_particles(self.x, self.y, (196, 38, 46), 20, 1.35)
        emit_particles(self.x, self.y, (242, 208, 128), 10, 0.95)
        spawn_float_text(self.x, self.y - 40, "SHATTERED!", (250, 222, 108), 0.98, 46)

    def consume(self, player):
        if not self.alive: return
        self.alive = False
        for _ in range(random.randint(2, 3)):
            ang = random.uniform(0, 6.28); r = random.uniform(18, 42)
            dna_pickups.append(DNAPickup(self.x + math.cos(ang)*r, self.y + math.sin(ang)*r))
        player.add_xp(50.0); player.add_heat(20.0)
        player.hp = min(player.max_hp, player.hp + 12.0)
        player.hunger = min(player.max_hunger, player.hunger + 360.0)
        player.add_frenzy(14.0)
        play_snd(snd_tear); play_snd(snd_chew); haptic(85, 190)
        spill_blood(self.x, self.y, (218, 72, 68), 16, 5.4)
        spawn_float_text(self.x, self.y - 36, "+50 XP · +20 HEAT", (252, 218, 96), 0.98, 56)

    def update(self, dt60, cats_list=None):
        if not self.alive: return False
        dt_sec = dt60 / 60.0
        if self.clank_cd > 0: self.clank_cd = max(0.0, self.clank_cd - dt_sec)
        if self.cat_eat_cd > 0: self.cat_eat_cd = max(0.0, self.cat_eat_cd - dt_sec)
        self.phase += (0.24 if self.armor_hp > 0 else 0.55) * dt60
        if self.armor_hp == 0:
            self.exposed_timer -= dt_sec; return self.exposed_timer > 0
        # Brief 1.5s natural caterpillar munching animation!
        if self.munch_timer > 0:
            self.munch_timer -= dt_sec
            self.angle = norm_angle(self.angle + math.sin(self.phase * 1.4) * 0.04)
            if random.random() < 0.14 * dt60:
                fx = self.x + math.cos(self.angle)*self.rx; fy = self.y + math.sin(self.angle)*self.rx
                emit_particles(fx, fy, self.munch_col, 2, 0.55)
            return True
        spd = self.speed
        # Naturally hunts a nearby small caterpillar every ~30s!
        chased_cat = None
        if self.cat_eat_cd <= 0 and cats_list:
            near = [c for c in cats_list if not c.eaten and math.hypot(c.x - self.x, c.y - self.y) < 195]
            if near:
                chased_cat = min(near, key=lambda c: math.hypot(c.x - self.x, c.y - self.y))
                ta = math.atan2(chased_cat.y - self.y, chased_cat.x - self.x)
                self.angle = norm_angle(self.angle + norm_angle(ta - self.angle) * damp(0.14, dt60))
                spd = self.speed * 1.32
                if math.hypot(chased_cat.x - self.x, chased_cat.y - self.y) < 42:
                    chased_cat.eaten = True; self.munch_col = chased_cat.c_body
                    self.munch_timer = 1.5; self.cat_eat_cd = random.uniform(28.0, 34.0)
                    play_snd(snd_chew); emit_particles(chased_cat.x, chased_cat.y, chased_cat.c_body, 9, 0.7)
                    return True
        if chased_cat is None:
            self.turn_timer -= dt60
            if self.turn_timer <= 0:
                self.turn_timer = random.uniform(55, 140)
                self.angle = norm_angle(self.angle + random.uniform(-1.15, 1.15))
        self.angle = steer_inward(self.x, self.y, self.angle, margin=86.0, k=damp(0.22, dt60))
        vx, vy = math.cos(self.angle) * spd, math.sin(self.angle) * spd
        nx_p, ny_p = self.x + vx * dt60, self.y + vy * dt60; pad, bounced = 48.0, False
        if nx_p < MIN_X + pad: nx_p = MIN_X + pad; vx = abs(vx); bounced = True
        elif nx_p > MAX_X - pad: nx_p = MAX_X - pad; vx = -abs(vx); bounced = True
        if ny_p < MIN_Y + pad: ny_p = MIN_Y + pad; vy = abs(vy); bounced = True
        elif ny_p > MAX_Y - pad: ny_p = MAX_Y - pad; vy = -abs(vy); bounced = True
        if bounced: self.angle = norm_angle(math.atan2(vy, vx) + random.uniform(-0.35, 0.35))
        self.x, self.y = nx_p, ny_p
        return True

    def draw_low(self, surf):
        a, ck, sk = self.angle, math.cos(self.angle), math.sin(self.angle); nx, ny = -sk, ck
        pygame.draw.polygon(surf, C_GROUND_SHADOW, _pts(rot_oval_pts(self.x+7, self.y+9, self.rx*1.05, self.ry*1.03, a, n=12)))
        for side in (-1, 1):
            for idx, (fx_o, fy_o) in enumerate(((15, 22), (0, 26), (-15, 22))):
                wob = math.sin(self.phase + idx*1.9 + side*1.5) * 6.0
                bx, by = self.x + ck*fx_o + nx*(side*fy_o*0.76), self.y + sk*fx_o + ny*(side*fy_o*0.76)
                tx, ty = self.x + ck*(fx_o + wob) + nx*(side*(fy_o + 12.0)), self.y + sk*(fx_o + wob) + ny*(side*(fy_o + 12.0))
                pygame.draw.line(surf, (22, 16, 24), _pt(bx, by), _pt(tx, ty), _lw(3.4))
                pygame.draw.line(surf, (58, 46, 58), _pt(bx, by), _pt(tx, ty), 1)
        if self.armor_hp == 0:
            bp = _pts(rot_oval_pts(self.x, self.y, self.rx*0.80, self.ry*0.78, a, n=12))
            pygame.draw.polygon(surf, (226, 188, 108), bp); pygame.draw.polygon(surf, (132, 74, 38), bp, 1)
            pygame.draw.polygon(surf, (252, 232, 168), _pts(rot_oval_pts(self.x-4, self.y-4, self.rx*0.42, self.ry*0.36, a, n=8)))
            if (pygame.time.get_ticks() // 160) % 2 == 0: pygame.draw.circle(surf, (252, 234, 128), _pt(self.x, self.y), _lr(self.rx*1.12), 1)
            return
        hx, hy = self.x + ck*(self.rx*0.84), self.y + sk*(self.rx*0.84)
        hp = _pts(rot_oval_pts(hx, hy, 15.0, 20.0, a, n=10))
        pygame.draw.polygon(surf, (26, 22, 30), hp); pygame.draw.polygon(surf, (62, 54, 70), hp, 1)
        for side in (-1, 1):
            px_w, py_w = _pt(hx + ck*3.5 + nx*side*9.5, hy + sk*3.5 + ny*side*9.5)
            pygame.draw.rect(surf, (238, 232, 220), (max(0,min(PW-2,px_w-1)), max(0,min(PH-2,py_w-1)), 2, 2))
        outer = _pts(rot_oval_pts(self.x, self.y, self.rx, self.ry, a, n=14))
        pygame.draw.polygon(surf, (124, 20, 30), outer)
        pygame.draw.polygon(surf, (186, 36, 44), _pts(rot_oval_pts(self.x - ck*2.5, self.y - sk*2.5, self.rx*0.84, self.ry*0.82, a, n=12)))
        pygame.draw.polygon(surf, (244, 152, 146), _pts(rot_oval_pts(self.x - 5.5, self.y - 7.5, self.rx*0.44, self.ry*0.32, a, n=10)))
        pygame.draw.polygon(surf, (20, 14, 24), outer, _lw(3.0))
        pygame.draw.line(surf, (22, 14, 24), _pt(self.x + ck*self.rx*0.74, self.y + sk*self.rx*0.74), _pt(self.x - ck*self.rx*0.92, self.y - sk*self.rx*0.92), _lw(2.6))
        for lx, ly, sr in ((10, 13.5, 6.0), (-8, 17.0, 6.6), (-21, 9.0, 5.2)):
            for side in (-1, 1):
                pygame.draw.circle(surf, (20, 14, 24), _pt(self.x + ck*lx + nx*(side*ly), self.y + sk*lx + ny*(side*ly)), max(2, _lr(sr)))
        gx, gy = _pt(self.x - 7.0, self.y - 9.0)
        pygame.draw.rect(surf, (254, 240, 234), (max(0,min(PW-2,gx)), max(0,min(PH-2,gy)), 2, 2))
        if self.armor_hp == 1:
            c0, c1, c2 = _pt(self.x+ck*7, self.y+sk*7), _pt(self.x-ck*9+nx*12, self.y-sk*9+ny*12), _pt(self.x-ck*24-nx*5, self.y-sk*24-ny*5)
            c3, c4 = _pt(self.x+ck*2-nx*19, self.y+sk*2-ny*19), _pt(self.x-ck*14+nx*21, self.y-sk*14+ny*21)
            pygame.draw.lines(surf, (22, 14, 20), False, [c3, c0, c1, c2], 3); pygame.draw.lines(surf, (248, 224, 156), False, [c3, c0, c1, c2], 1)
            pygame.draw.line(surf, (22, 14, 20), c1, c4, 2); pygame.draw.line(surf, (248, 224, 156), c1, c4, 1)

# ==================== CENTIPEDE (-30% SIZE, SAND-BURROW EMERGE, FULL-BODY POISON, 50% COIL, NATURAL AI!) ====================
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
        pidx = random.choice([i for i in range(len(CENTIPEDE_PALETTES)) if i != last_centipede_pal_idx])
        last_centipede_pal_idx = pidx; self.pal = CENTIPEDE_PALETTES[pidx]
        # Spawn at a natural interior spot (not right on top of player) & emerge from sand burrow!
        for _ in range(12):
            sx, sy = random.uniform(MIN_X+95, MAX_X-95), random.uniform(MIN_Y+110, MAX_Y-95)
            if avoid_x is None or math.hypot(sx - avoid_x, sy - avoid_y) > 190: break
        ang = math.atan2(CAM_Y - sy, CAM_X - sx) + random.uniform(-0.85, 0.85)
        self.hole_x, self.hole_y = sx, sy
        self.emerge_tremble = 0.85  # 0.85s trembling sand mound before head pokes out!
        self.emerge_dist = 0.0      # Distance crawled out of hole (controls visible segments!)
        self.hole_fade = 1.0
        self.x, self.y, self.angle = float(sx), float(sy), float(ang)
        self.vx = self.vy = 0.0; self.growth = 1.0
        self.base_spacing = 15.4    # -30% initial size (22.0 * 0.70)!
        self.segs = [{"x": sx, "y": sy, "angle": ang, "angular_vel": 0.0, "phase": (i*0.55) % 6.2832} for i in range(self.START_SEGS)]
        self.antennas = {-1: [ang, ang, ang], 1: [ang, ang, ang]}
        self.alive = True; self.captured_by_player = False
        self.alive_time = 0.0; self.time_acc = random.uniform(0, 10.0); self.dust_timer = 0.0
        self.base_speed = 136.0
        self.wander_tx, self.wander_ty = self._pick_natural_waypoint()
        self.wander_timer = random.uniform(2.5, 5.2)
        self.scent_pause = 0.0; self.scent_cd = random.uniform(4.5, 8.5)
        self.tempo_mult = 1.0; self.hunt_burst_timer = 0.0; self.hunt_cd = random.uniform(3.5, 7.0)
        self.ant_eat_cd = 0.0; self.eat_timer = 0.0; self.eat_ant_ref = None; self.eat_marks = set()
        self.coil_timer = 0.0; self.coil_cx, self.coil_cy, self.coil_dir = sx, sy, 1
        self.bolt_timer = 0.0; self.bolt_tx, self.bolt_ty = WIDTH//2, HEIGHT//2; self.bite_cd = 0.0
        play_snd(snd_burrow, 160)

    @property
    def seg_spacing(self): return self.base_spacing * self.growth
    @property
    def visible_count(self):
        if self.emerge_tremble > 0: return 0
        return min(len(self.segs), max(1, int(self.emerge_dist / max(4.0, self.seg_spacing)) + 1))

    def _pick_natural_waypoint(self):
        # Centipedes naturally hug perimeter/dark edges 65% of the time & dart across open soil 35%!
        if random.random() < 0.65:
            side = random.randint(0, 3)
            if side == 0: return random.uniform(MIN_X+68, MIN_X+145), random.uniform(MIN_Y+85, MAX_Y-85)
            if side == 1: return random.uniform(MAX_X-145, MAX_X-68), random.uniform(MIN_Y+85, MAX_Y-85)
            if side == 2: return random.uniform(MIN_X+85, MAX_X-85), random.uniform(MIN_Y+75, MIN_Y+155)
            return random.uniform(MIN_X+85, MAX_X-85), random.uniform(MAX_Y-155, MAX_Y-75)
        return random.uniform(MIN_X+110, MAX_X-110), random.uniform(MIN_Y+110, MAX_Y-110)

    def release_eaten_ant(self):
        if self.eat_ant_ref is not None:
            self.eat_ant_ref.captured_by_centipede = False
            self.eat_ant_ref.respawn(get_day_blend(play_time_ms) < 0.35)
            self.eat_ant_ref = None
        self.eat_timer = 0.0; self.eat_marks.clear()

    def trigger_slam_bolt(self, sx, sy):
        if self.captured_by_player or self.emerge_tremble > 0: return
        self.release_eaten_ant(); self.coil_timer = 0.0; self.scent_pause = 0.0
        cx_m, cy_m = (MIN_X + MAX_X)*0.5, (MIN_Y + MAX_Y)*0.5
        tx = random.uniform(cx_m+45, MAX_X-70) if sx < cx_m else random.uniform(MIN_X+70, cx_m-45)
        ty = random.uniform(cy_m+45, MAX_Y-70) if sy < cy_m else random.uniform(MIN_Y+70, cy_m-45)
        self.bolt_tx, self.bolt_ty = clamp_x(tx, 52), clamp_y(ty, 52)
        self.bolt_timer = 1.9; self.angle = math.atan2(self.bolt_ty - self.y, self.bolt_tx - self.x); self.segs[0]["angle"] = self.angle
        emit_particles(self.x, self.y, self.pal["hi"], 12, 1.15); spawn_float_text(self.x, self.y - 24, "SCATTERED!", self.pal["hi"], 0.88, 38)

    def kill_and_reward(self, player, via_leap=False):
        global dna_collected, next_centipede_timer
        if not self.alive: return
        self.release_eaten_ant(); self.alive = False
        next_centipede_timer = random.uniform(35.0, 50.0)
        player.add_frenzy(30.0); player.hp = min(player.max_hp, player.hp + 25.0); player.add_xp(45.0)
        dg = player.dna_bonus(10); dna_collected = min(100, dna_collected + dg)
        player.hunger = min(player.max_hunger, player.hunger + 420.0)
        play_snd(snd_tear); play_snd(snd_frenzy); haptic(150, 230)
        for seg in self.segs[:max(1, self.visible_count):3]: spill_blood(seg["x"], seg["y"], self.pal["main"], 4, 4.8)
        spawn_float_text(self.x, self.y - 34, "AMBUSH KILL!" if via_leap else "CENTIPEDE!", self.pal["hi"], 1.04, 52)
        spawn_float_text(self.x, self.y - 12, f"+45 XP · +{dg} DNA · +30% FRZ", (142, 242, 168), 0.86, 56)

    def _grow_from_ant(self):
        self.growth = min(1.36, self.growth * 1.04)
        for _ in range(2):
            if len(self.segs) < self.MAX_SEGS:
                last = self.segs[-1]
                self.segs.append({"x": clamp_x(last["x"]-math.cos(last["angle"])*self.seg_spacing, 14),
                                  "y": clamp_y(last["y"]-math.sin(last["angle"])*self.seg_spacing, 14),
                                  "angle": last["angle"], "angular_vel": 0.0, "phase": (last["phase"]+0.55) % 6.2832})
        emit_particles(self.x, self.y, self.pal["hi"], 12, 1.0); spawn_float_text(self.x, self.y - 24, "CENTIPEDE GREW!", self.pal["hi"], 0.86, 44)

    def _update_antennas(self, dt, cur_spd_l, scenting=False):
        head = self.segs[0]; sr = min(cur_spd_l / 130.0, 1.0); tb = max(-0.55, min(0.55, head["angular_vel"]*0.08))
        wmul = 2.2 if scenting else 1.0
        for side in (-1, 1):
            bs = side*(0.42 + sr*0.35); iw = math.sin(self.time_acc*5.2*wmul + side*1.4)*(0.22*wmul - sr*0.08)
            t0 = norm_angle(head["angle"] + bs + iw - tb*0.5)
            self.antennas[side][0] = norm_angle(self.antennas[side][0] + norm_angle(t0 - self.antennas[side][0])*min(1.0, 14.0*dt))
            t1 = norm_angle(self.antennas[side][0] + side*0.22 + math.sin(self.time_acc*6.8*wmul + side)*0.16 - tb*0.7)
            self.antennas[side][1] = norm_angle(self.antennas[side][1] + norm_angle(t1 - self.antennas[side][1])*min(1.0, 10.0*dt))
            t2 = norm_angle(self.antennas[side][1] + side*0.25 + math.cos(self.time_acc*8.2*wmul + side)*0.20 - tb)
            self.antennas[side][2] = norm_angle(self.antennas[side][2] + norm_angle(t2 - self.antennas[side][2])*min(1.0, 7.5*dt))

    def update(self, dt60, player, ants_list, flies_list, cats_list, boss):
        if not self.alive: return False
        dt = max(0.001, min(0.05, dt60 / 60.0)); self.time_acc += dt; self.alive_time += dt
        if self.bite_cd > 0: self.bite_cd = max(0.0, self.bite_cd - dt)
        if self.ant_eat_cd > 0: self.ant_eat_cd = max(0.0, self.ant_eat_cd - dt)
        head = self.segs[0]

        # Phase 0: Sand burrow trembling before head pokes out!
        if self.emerge_tremble > 0:
            self.emerge_tremble -= dt
            if random.random() < 0.45 * dt60: emit_particles(self.hole_x + random.uniform(-10,10), self.hole_y + random.uniform(-8,8), (124, 102, 76), 1, 0.7)
            return True
        if self.visible_count >= len(self.segs) and self.hole_fade > 0:
            self.hole_fade = max(0.0, self.hole_fade - dt * 0.7)

        if self.captured_by_player:
            self.release_eaten_ant(); self.coil_timer = 0.0
            for i, seg in enumerate(self.segs):
                seg["phase"] = (seg["phase"] + 14.0*dt) % 6.2832
                if i > 0: seg["x"] += math.sin(self.time_acc*26 + i)*1.1; seg["y"] += math.cos(self.time_acc*24 + i)*1.1
            self._update_antennas(dt, 45.0); return True

        head_p = player.segments[0]
        flee_boss = (boss is not None and boss.state in ("active", "entering", "walk", "crouch") and math.hypot(self.x - boss.x, self.y - boss.y) < 250)
        flee_magma = (player.is_magma and not player.is_burrowed and mercy_timer <= 0 and math.hypot(self.x - head_p.x, self.y - head_p.y) < 280)
        if flee_boss or flee_magma:
            if self.eat_timer > 0: self.release_eaten_ant()
            self.coil_timer = 0.0; self.scent_pause = 0.0

        # 3.0s ant-eating animation
        if self.eat_timer > 0:
            self.eat_timer -= dt
            head["angle"] = norm_angle(head["angle"] + math.sin(self.time_acc*26.0)*0.05); self.angle = head["angle"]
            if self.eat_ant_ref is not None:
                jx, jy = head["x"] + math.cos(head["angle"])*(17.0*self.growth), head["y"] + math.sin(head["angle"])*(17.0*self.growth)
                self.eat_ant_ref.x, self.eat_ant_ref.y = jx + random.uniform(-2,2), jy + random.uniform(-2,2)
                self.eat_ant_ref.angle = norm_angle(head["angle"] + math.pi + math.sin(self.time_acc*32)*0.35)
                for mk in (2.3, 1.5, 0.7):
                    if self.eat_timer <= mk and mk not in self.eat_marks:
                        self.eat_marks.add(mk); spill_blood(jx, jy, self.eat_ant_ref.blood_col, 6, 3.6); play_snd(snd_chew if mk != 1.5 else snd_tear)
            for seg in self.segs: seg["phase"] = (seg["phase"] + 3.2*dt) % 6.2832
            self._update_antennas(dt, 18.0)
            if self.eat_timer <= 0:
                self.release_eaten_ant(); self.ant_eat_cd = 20.0; self._grow_from_ant()
                # 50% chance (+20% increase!) to coil into a spiral for 10.0s!
                if random.random() < 0.50:
                    self.coil_timer = 10.0; self.coil_cx, self.coil_cy = clamp_x(self.x, 70), clamp_y(self.y, 70)
                    self.coil_dir = random.choice((-1, 1))
            return True

        # 10.0s Coiled Spiral state
        if self.coil_timer > 0:
            self.coil_timer = max(0.0, self.coil_timer - dt); sp = self.seg_spacing * 0.92
            arc_r = 15.0 * self.growth; theta = self.time_acc * 0.08 * self.coil_dir; kc = min(1.0, 5.2*dt)
            for seg in self.segs:
                tx_c, ty_c = self.coil_cx + math.cos(theta)*arc_r, self.coil_cy + math.sin(theta)*arc_r
                tang = norm_angle(theta - self.coil_dir*1.5708)
                seg["x"], seg["y"] = clamp_x(lerp(seg["x"], tx_c, kc), 16), clamp_y(lerp(seg["y"], ty_c, kc), 16)
                seg["angle"] = norm_angle(seg["angle"] + norm_angle(tang - seg["angle"])*kc)
                seg["angular_vel"] = 0.0; seg["phase"] = (seg["phase"] + 1.0*dt) % 6.2832
                theta += (sp / max(14.0, arc_r)) * self.coil_dir; arc_r += sp * 0.145
            self.x, self.y, self.angle = head["x"], head["y"], head["angle"]
            self._update_antennas(dt, 6.0); return True

        # Natural scent-check pause (0.8-1.6s waving antennae scanning surroundings!)
        if self.scent_pause > 0 and self.bolt_timer <= 0:
            self.scent_pause -= dt; head["angular_vel"] = math.sin(self.time_acc*4.0)*0.8
            for seg in self.segs: seg["phase"] = (seg["phase"] + 1.4*dt) % 6.2832
            self._update_antennas(dt, 10.0, scenting=True); return True

        spd = self.base_speed * self.tempo_mult; desired_angle = head["angle"]
        if self.bolt_timer > 0:
            self.bolt_timer = max(0.0, self.bolt_timer - dt); spd = 395.0
            dx, dy = self.bolt_tx - self.x, self.bolt_ty - self.y
            if math.hypot(dx, dy) < 52: self.bolt_timer = 0.0
            else: desired_angle = math.atan2(dy, dx)
        elif flee_boss: desired_angle = math.atan2(self.y - boss.y, self.x - boss.x); spd = 235.0
        elif flee_magma: desired_angle = math.atan2(self.y - head_p.y, self.x - head_p.x) + math.sin(self.time_acc*4.5)*0.25; spd = 230.0
        else:
            prey = None
            if self.visible_count >= len(self.segs):
                if self.alive_time >= 30.0 and self.ant_eat_cd <= 0:
                    va = [a for a in ants_list if a.is_visible()]
                    if va:
                        ca = min(va, key=lambda a: math.hypot(a.x - self.x, a.y - self.y))
                        if math.hypot(ca.x - self.x, ca.y - self.y) < 250: prey = ("ant", ca)
                if prey is None:
                    if self.hunt_burst_timer > 0:
                        self.hunt_burst_timer -= dt; cands = []
                        for c in cats_list:
                            if not c.eaten and math.hypot(c.x - self.x, c.y - self.y) < 210: cands.append(("cat", c))
                        for fl in flies_list:
                            if not fl.caught and math.hypot(fl.x - self.x, fl.y - self.y) < 185: cands.append(("fly", fl))
                        if cands: prey = min(cands, key=lambda it: math.hypot(it[1].x - self.x, it[1].y - self.y))
                    else:
                        self.hunt_cd -= dt
                        if self.hunt_cd <= 0:
                            if random.random() < 0.65: self.hunt_burst_timer = random.uniform(3.0, 5.5)
                            self.hunt_cd = random.uniform(4.5, 9.0)
            if prey is not None:
                kind, obj = prey; desired_angle = math.atan2(obj.y - self.y, obj.x - self.x)
                spd = 178.0 if kind == "ant" else 160.0
                if math.hypot(obj.x - self.x, obj.y - self.y) < 26.0 * self.growth:
                    if kind == "cat": obj.eaten = True; emit_particles(obj.x, obj.y, obj.c_body, 8, 0.7); play_snd(snd_chew); self.hunt_burst_timer = 0.0
                    elif kind == "fly": obj.caught = True; emit_particles(obj.x, obj.y, obj.color, 6, 0.6); play_snd(snd_fly); self.hunt_burst_timer = 0.0
                    elif kind == "ant":
                        obj.captured_by_centipede = True
                        if obj.carrying_nugget and obj in obj.carrying_nugget.carriers: obj.carrying_nugget.carriers.remove(obj); obj.carrying_nugget = None
                        if obj.carrying_ball and obj in obj.carrying_ball.carriers: obj.carrying_ball.carriers.remove(obj); obj.carrying_ball = None
                        self.eat_ant_ref = obj; self.eat_timer = 3.0; self.eat_marks.clear()
                        play_snd(snd_catch); spill_blood(obj.x, obj.y, obj.blood_col, 7, 3.8); return True
            else:
                self.wander_timer -= dt; self.scent_cd -= dt
                if self.scent_cd <= 0 and self.visible_count >= len(self.segs):
                    self.scent_pause = random.uniform(0.8, 1.6); self.scent_cd = random.uniform(5.5, 10.5)
                    self.tempo_mult = random.choice((0.78, 1.0, 1.22))
                if self.wander_timer <= 0 or math.hypot(self.wander_tx - self.x, self.wander_ty - self.y) < 58:
                    self.wander_tx, self.wander_ty = self._pick_natural_waypoint()
                    self.wander_timer = random.uniform(2.8, 5.5); self.tempo_mult = random.choice((0.82, 1.0, 1.18))
                desired_angle = math.atan2(self.wander_ty - self.y, self.wander_tx - self.x)

        desired_angle = steer_inward(self.x, self.y, desired_angle, margin=68.0, k=0.45)
        prev_h = head["angle"]; diff = norm_angle(desired_angle - head["angle"])
        mt = (10.5 if self.bolt_timer > 0 else 6.0) * dt
        head["angle"] = norm_angle(head["angle"] + max(-mt, min(mt, diff*9.5*dt)))
        wob = math.sin(self.time_acc*9.5)*0.055*min(spd/150.0, 1.0)
        self.vx, self.vy = math.cos(head["angle"]+wob)*spd, math.sin(head["angle"]+wob)*spd
        old_x, old_y = head["x"], head["y"]
        head["x"], head["y"] = clamp_x(head["x"] + self.vx*dt, 24), clamp_y(head["y"] + self.vy*dt, 24)
        self.emerge_dist += math.hypot(head["x"] - old_x, head["y"] - old_y)
        self.x, self.y, self.angle = head["x"], head["y"], head["angle"]
        head["angular_vel"] = norm_angle(head["angle"] - prev_h) / max(dt, 0.001)
        cur_spd_l = math.hypot(self.vx, self.vy) * _SI

        sp = self.seg_spacing; vis_n = self.visible_count
        for i in range(1, len(self.segs)):
            prev, curr = self.segs[i - 1], self.segs[i]; old_a = curr["angle"]
            if i >= vis_n:
                # Still underground inside the sand hole!
                curr["x"], curr["y"], curr["angle"] = self.hole_x, self.hole_y, prev["angle"]
                continue
            sdx, sdy = prev["x"] - curr["x"], prev["y"] - curr["y"]
            if math.hypot(sdx, sdy) > 0.001:
                fa = math.atan2(sdy, sdx); bd = norm_angle(fa - prev["angle"])
                if bd > 0.42: fa = norm_angle(prev["angle"] + 0.42)
                elif bd < -0.42: fa = norm_angle(prev["angle"] - 0.42)
                curr["angle"] = fa
                curr["x"], curr["y"] = clamp_x(prev["x"] - math.cos(fa)*sp, 14), clamp_y(prev["y"] - math.sin(fa)*sp, 14)
            curr["angular_vel"] = norm_angle(curr["angle"] - old_a) / max(dt, 0.001)
            curr["phase"] = (curr["phase"] + ((cur_spd_l*0.11) + min(abs(curr["angular_vel"])*0.8, 4.0))*dt) % 6.2832

        self._update_antennas(dt, cur_spd_l)
        self.dust_timer += dt
        if cur_spd_l > 20.0 and self.dust_timer > 0.09 and vis_n >= len(self.segs):
            self.dust_timer = 0.0; tail = self.segs[-1]
            particles.append([clamp_x(tail["x"]+random.uniform(-5,5)), clamp_y(tail["y"]+random.uniform(-5,5)), random.uniform(-0.4,0.4), random.uniform(-0.4,0.4), 15.0, 15.0, (76, 68, 86)])
        return True

    def draw_low(self, surf):
        # Sand burrow emerge hole (trembles then collapses after tail clears!)
        if self.hole_fade > 0.02:
            hp = _pt(self.hole_x, self.hole_y); hr = max(2, int(round(_lr(16) * self.hole_fade)))
            pygame.draw.ellipse(surf, (84, 66, 48), (hp[0]-hr-1, hp[1]-max(1,int(hr*0.7))-1, (hr+1)*2, max(2,int((hr+1)*1.4))))
            pygame.draw.ellipse(surf, (18, 12, 20), (hp[0]-hr, hp[1]-max(1,int(hr*0.65)), hr*2, max(2,int(hr*1.3))))
        vis_n = self.visible_count
        if vis_n <= 0: return
        p = self.pal; n = len(self.segs); g = self.growth
        sc = (0.78 * g) * (3.0 / float(PX))  # -30% sleeker initial size!
        tucked = 0.45 if self.coil_timer > 0 else 1.0
        def px_c(col, x, y, r): pygame.draw.circle(surf, col, (int(round(x)), int(round(y))), max(1, int(round(r))))
        def px_l(col, p1, p2, w=1): pygame.draw.line(surf, col, (int(round(p1[0])), int(round(p1[1]))), (int(round(p2[0])), int(round(p2[1]))), w)

        for i in range(vis_n - 1, -1, -1):
            seg = self.segs[i]; sx, sy, ang = seg["x"]*_SI, seg["y"]*_SI, seg["angle"]
            base_r = 5.2 if i <= 1 else (max(3.0, 6.2 - (i - (n - 5))*0.9) if i >= n - 4 else 6.2)
            rad = base_r * sc
            if i > 0:
                lc = norm_angle(self.segs[i - 1]["angle"] - ang)
                for side in (-1, 1):
                    ts = max(0.25, min(1.35, 1.0 + lc*side*0.65))
                    lp = seg["phase"] + (0.0 if side == -1 else math.pi)
                    sw = math.sin(lp)*0.52*ts*tucked; lf = math.cos(lp)
                    fa = ang + (math.pi*0.52*side) + sw; fl = (rad + (3.6 + (0.7 if lf > 0 else 0.0))*sc)*(0.78 if self.coil_timer>0 else 1.0)
                    kx, ky = sx + math.cos(fa)*fl, sy + math.sin(fa)*fl
                    ta = fa + (0.40*side) - (sw*0.30); ax, ay = kx + math.cos(ta)*4.6*sc*tucked, ky + math.sin(ta)*4.6*sc*tucked
                    fx, fy = ax + math.cos(ta + 0.26*side)*2.5*sc*tucked, ay + math.sin(ta + 0.26*side)*2.5*sc*tucked
                    px_l(C_GROUND_SHADOW, (sx, sy+2), (kx, ky+2), 1); px_l(p["leg_b"], (sx, sy), (kx, ky), 1)
                    px_l(p["leg_m"], (kx, ky), (ax, ay), 1); px_l(p["leg_t"], (ax, ay), (fx, fy), 1)
            if i == n - 1:
                for side in (-1, 1):
                    ca = ang + math.pi + (0.32*side) + math.sin(self.time_acc*4.5 + side)*0.12
                    cx1, cy1 = sx + math.cos(ca)*6.5*sc, sy + math.sin(ca)*6.5*sc
                    px_l(p["ant1"], (sx, sy), (cx1, cy1), 1); px_l(p["ant2"], (cx1, cy1), (cx1+math.cos(ca+side*0.2)*5.5*sc, cy1+math.sin(ca+side*0.2)*5.5*sc), 1)
            px_c(C_GROUND_SHADOW, sx, sy+2, rad+1); px_c(p["rim"], sx, sy, rad+1); px_c(p["dark"], sx, sy+2, rad+1); px_c(p["main"], sx, sy, rad)
            if i > 0 and i % 2 == 0: px_c(p["stripe"], sx, sy, max(1, rad-2))
            px_c(p["light"], sx - math.cos(ang)*1.2*sc, sy - math.sin(ang)*1.2*sc - 1, max(1, rad-3))
            if i == 0:
                if self.eat_timer > 0 and self.eat_ant_ref is not None:
                    ea = self.eat_ant_ref; ep = ea.p; ex, ey, ea_a, es = ea.x, ea.y, ea.angle, ea.s
                    pygame.draw.polygon(surf, ep["zadak"], _pts(rot_oval_pts(ex-math.cos(ea_a)*14*es, ey-math.sin(ea_a)*14*es, 14*es, 9*es, ea_a, ep["zadak_vrh"], 8)))
                    pygame.draw.polygon(surf, ep["prsa"], _pts(rot_oval_pts(ex, ey, 10*es, 5.5*es, ea_a, n=6)))
                    pygame.draw.polygon(surf, ep["glava"], _pts(rot_oval_pts(ex+math.cos(ea_a)*13*es, ey+math.sin(ea_a)*13*es, 7.5*es, 6*es, ea_a, n=6)))
                jspd, jamp = (22.0, 0.22) if self.eat_timer > 0 else (9.0, 0.08)
                for side in (-1, 1):
                    ja = ang + (0.35*side) + math.sin(self.time_acc*jspd)*jamp
                    px_l(p["leg_t"], (sx, sy), (sx+math.cos(ja)*7.2*sc, sy+math.sin(ja)*7.2*sc), 1)
                    a0, a1, a2 = self.antennas[side]
                    p0 = (sx + math.cos(ang+side*0.3)*3.2*sc, sy + math.sin(ang+side*0.3)*3.2*sc)
                    p1 = (p0[0] + math.cos(a0)*6.0*sc, p0[1] + math.sin(a0)*6.0*sc)
                    p2 = (p1[0] + math.cos(a1)*5.4*sc, p1[1] + math.sin(a1)*5.4*sc)
                    p3 = (p2[0] + math.cos(a2)*4.8*sc, p2[1] + math.sin(a2)*4.8*sc)
                    px_l(p["ant1"], p0, p1, 1); px_l(p["ant2"], p1, p2, 1); px_l(p["ant3"], p2, p3, 1)
                    ea_e = ang + 0.72*side
                    safe_set_at(surf, sx + math.cos(ea_e)*4.0*sc, sy + math.sin(ea_e)*4.0*sc, (255, 255, 255))

# ==================== SCARAB ROLLER & BALL (POST-5-BOSSES, 100% IMMUNE!) ====================
class ScarabBall:
    def __init__(self, x, y, is_gold=False):
        self.x, self.y, self.is_gold, self.radius = clamp_x(x, 28), clamp_y(y, 28), is_gold, 20.0
        self.spin_phase, self.carriers, self.target_hill, self.life, self.cur_speed = random.uniform(0, 6.28), [], None, 2400.0, 0.0
        self.spots = [(random.uniform(0, 6.28), random.uniform(0.22, 0.72), random.randint(2, 4)) for _ in range(7)]
    def update(self, active_ants, dt60=1.0):
        self.life -= dt60; self.cur_speed = 0.0
        self.carriers = [a for a in self.carriers if a in active_ants and a.is_visible() and not a.is_fleeing and a.paralyzed_timer <= 0 and math.hypot(a.x-self.x, a.y-self.y) < 72]
        feeding = is_queen_feeding_active()
        if self.target_hill and not feeding and self.target_hill.active and self.target_hill.grains >= self.target_hill.grains_needed:
            inc = [h for h in anthills if not h.active or h.needs_repair]
            self.target_hill = random.choice(inc) if inc else random.choice(anthills)
        if self.carriers and self.target_hill is None:
            inc = [h for h in anthills if not h.active or h.needs_repair]
            self.target_hill = min(inc or anthills, key=lambda h: math.hypot(h.x-self.x, h.y-self.y))
        if self.carriers and self.target_hill:
            dx, dy = self.target_hill.x - self.x, self.target_hill.y - self.y; d = math.hypot(dx, dy)
            if d < 32:
                val = 8 if self.is_gold else 4
                if feeding and self.target_hill.active and self.target_hill.grains >= self.target_hill.grains_needed: add_queen_ritual(val)
                else:
                    for _ in range(val): self.target_hill.add_grain()
                if self.is_gold:
                    emit_particles(self.target_hill.x, self.target_hill.y, UI_GOLD, 26, 1.35)
                    shockwaves.append([self.target_hill.x, self.target_hill.y, 6.0, 96.0, UI_GOLD])
                    spawn_float_text(self.target_hill.x, self.target_hill.y - 28, "+8 GOLDEN GRAINS!", UI_GOLD, 1.02, 58)
                else:
                    emit_particles(self.target_hill.x, self.target_hill.y, (196, 152, 74), 10, 0.65)
                    spawn_float_text(self.target_hill.x, self.target_hill.y - 24, "+4 GRAINS!", (244, 210, 114), 0.92, 48)
                for ca in self.carriers: ca.carrying_ball = None
                return False
            spd = 0.42 if len(self.carriers) == 1 else 1.30; self.cur_speed = spd
            self.x, self.y = clamp_x(self.x + dx/d*spd*dt60, 26), clamp_y(self.y + dy/d*spd*dt60, 26)
            self.spin_phase += spd * 0.14 * dt60
        if self.is_gold and random.random() < 0.18*dt60: emit_particles(self.x+random.uniform(-14,14), self.y+random.uniform(-14,14), UI_GOLD, 1, 0.3)
        return self.life > 0
    def draw_low(self, surf):
        cx, cy = _pt(self.x, self.y); r = _lr(self.radius)
        pygame.draw.ellipse(surf, C_GROUND_SHADOW, (cx-r+2, cy-int(r*0.55)+3, r*2+2, int(r*1.45)))
        c_out, c_d, c_m, c_h, c_sp = ((78,52,14),(168,120,26),(234,192,58),(254,244,168),(138,94,20)) if self.is_gold else ((28,20,22),(76,56,38),(108,82,54),(146,114,76),(54,38,26))
        pygame.draw.circle(surf, c_out, (cx, cy), r+1); pygame.draw.circle(surf, c_d, (cx, cy), r)
        pygame.draw.circle(surf, c_m, (cx-1, cy-1), max(1, int(r*0.82)))
        pygame.draw.circle(surf, c_h, (cx-max(1,r//3), cy-max(1,r//3)), max(1, int(r*0.34)))
        for sa, rf, sz in self.spots:
            ang = sa + self.spin_phase
            pygame.draw.rect(surf, c_sp, (cx + int(math.cos(ang)*r*rf), cy + int(math.sin(ang)*r*rf), max(1, sz//PX), max(1, sz//PX)))
        if len(self.carriers) == 1: pygame.draw.circle(surf, UI_GOLD if self.is_gold else (226,186,102), (cx, cy), _lr(self.radius+9+math.sin(self.spin_phase*3)*3), 1)

class ScarabRoller:
    def __init__(self):
        self.is_gold = (random.random() < 0.07); self.rx, self.ry, self.ball_rad = 36.0, 26.0, 20.0
        edge = random.randint(0, 3)
        if edge == 0: self.x, self.y, tx, ty = MIN_X-42.0, random.uniform(MIN_Y+95,MAX_Y-95), random.uniform(MIN_X+160,MAX_X-110), random.uniform(MIN_Y+95,MAX_Y-95)
        elif edge == 1: self.x, self.y, tx, ty = MAX_X+42.0, random.uniform(MIN_Y+95,MAX_Y-95), random.uniform(MIN_X+110,MAX_X-160), random.uniform(MIN_Y+95,MAX_Y-95)
        elif edge == 2: self.x, self.y, tx, ty = random.uniform(MIN_X+95,MAX_X-95), MIN_Y-42.0, random.uniform(MIN_X+95,MAX_X-95), random.uniform(MIN_Y+160,MAX_Y-110)
        else: self.x, self.y, tx, ty = random.uniform(MIN_X+95,MAX_X-95), MAX_Y+42.0, random.uniform(MIN_X+95,MAX_X-95), random.uniform(MIN_Y+110,MAX_Y-160)
        self.move_ang = math.atan2(ty-self.y, tx-self.x); self.body_ang = norm_angle(self.move_ang + math.pi)
        self.dest_x, self.dest_y, self.state, self.entered_arena = tx, ty, "rolling", False
        self.protect_timer, self.claim_roll_cd, self.phase, self.ball_spin = 10.0, 0.6, 0.0, 0.0
        self.ball_spots = [(random.uniform(0, 6.28), random.uniform(0.22, 0.72), random.randint(2, 4)) for _ in range(7)]
        self.bump_cd, self.leave_ang, self.roam_timer = 0.0, self.move_ang, 45.0
        if self.is_gold: play_snd(snd_queen); spawn_float_text(clamp_x(self.x, 70), clamp_y(self.y, 40), "★ GOLDEN SCARAB!", UI_GOLD, 1.02, 68)
    def get_ball_pos(self): off = self.rx + self.ball_rad - 4.0; return self.x + math.cos(self.move_ang)*off, self.y + math.sin(self.move_ang)*off
    def release_ball_to_ants(self, first_ant):
        bx, by = self.get_ball_pos(); ball = ScarabBall(bx, by, is_gold=self.is_gold)
        ball.spots, ball.spin_phase = list(self.ball_spots), self.ball_spin
        ball.carriers.append(first_ant); first_ant.carrying_ball = ball; scarab_balls.append(ball)
        self.state = "leaving"; a = random.uniform(-math.pi, math.pi)
        self.leave_ang = math.atan2(((MIN_Y-70) if math.sin(a)<0 else (MAX_Y+70)) - self.y, ((MIN_X-70) if math.cos(a)<0 else (MAX_X+70)) - self.x)
    def update(self, dt60, ants_list, player):
        dt_sec = dt60 / 60.0
        if self.bump_cd > 0: self.bump_cd = max(0.0, self.bump_cd - dt_sec)
        hp = player.segments[0]
        if not player.is_burrowed and player.leap_state != "leaping" and player.cocoon_timer <= 0 and mercy_timer <= 0:
            dxp, dyp = hp.x - self.x, hp.y - self.y; dp = math.hypot(dxp, dyp)
            if 0.1 < dp < self.rx + 18.0:
                pu = (self.rx + 18.0 - dp)*0.45; hp.x, hp.y = clamp_x(hp.x + (dxp/dp)*pu, 25), clamp_y(hp.y + (dyp/dp)*pu, 25)
                if self.bump_cd <= 0: self.bump_cd = 0.65; play_snd(snd_clank); emit_particles((hp.x+self.x)*0.5, (hp.y+self.y)*0.5, UI_GOLD if self.is_gold else (218,192,148), 5, 0.7)
        if self.state == "rolling":
            spd = 0.78; self.phase += 0.16*dt60; self.ball_spin += spd*0.12*dt60; dx, dy = self.dest_x - self.x, self.dest_y - self.y
            if math.hypot(dx, dy) < 42: self.dest_x, self.dest_y = random.uniform(MIN_X+110,MAX_X-110), random.uniform(MIN_Y+110,MAX_Y-110)
            else: self.move_ang = norm_angle(self.move_ang + norm_angle(math.atan2(dy, dx) - self.move_ang)*damp(0.06, dt60))
            self.body_ang = norm_angle(self.move_ang + math.pi); self.x += math.cos(self.move_ang)*spd*dt60; self.y += math.sin(self.move_ang)*spd*dt60
            if self.entered_arena: self.x, self.y = clamp_x(self.x, 38), clamp_y(self.y, 38); self.protect_timer = max(0.0, self.protect_timer - dt_sec); self.roam_timer -= dt_sec
            elif (MIN_X+44 <= self.x <= MAX_X-44) and (MIN_Y+44 <= self.y <= MAX_Y-44): self.entered_arena = True
            if self.is_gold and random.random() < 0.22*dt60: emit_particles(self.x+random.uniform(-24,24), self.y+random.uniform(-18,18), UI_GOLD, 1, 0.35)
            if self.entered_arena and self.protect_timer <= 0:
                self.claim_roll_cd -= dt_sec
                if self.claim_roll_cd <= 0:
                    self.claim_roll_cd = 0.55
                    free = [a for a in ants_list if a.is_visible() and not a.is_fleeing and a.paralyzed_timer <= 0 and not a.has_sand and not a.has_residue and a.carrying_nugget is None and a.carrying_ball is None and a.seeking_scarab is None and a.enrage_timer <= 0]
                    if free and random.random() < 0.55: random.choice(free).seeking_scarab = self
                bx, by = self.get_ball_pos()
                for a in ants_list:
                    if a.seeking_scarab is self and a.is_visible() and math.hypot(a.x-bx, a.y-by) < 34:
                        for o in ants_list:
                            if o.seeking_scarab is self: o.seeking_scarab = None
                        self.release_ball_to_ants(a); return True
                if self.roam_timer <= 0:
                    bx, by = self.get_ball_pos(); scarab_balls.append(ScarabBall(bx, by, is_gold=self.is_gold)); self.state = "leaving"; self.leave_ang = norm_angle(self.body_ang)
            return True
        self.phase += 0.14*dt60; self.body_ang = norm_angle(self.body_ang + norm_angle(self.leave_ang - self.body_ang)*damp(0.10, dt60))
        self.x += math.cos(self.body_ang)*1.15*dt60; self.y += math.sin(self.body_ang)*1.15*dt60
        return not (self.x < MIN_X-75 or self.x > MAX_X+75 or self.y < MIN_Y-75 or self.y > MAX_Y+75)
    def draw_low(self, surf):
        a, ck, sk = self.body_ang, math.cos(self.body_ang), math.sin(self.body_ang); nx, ny = -sk, ck
        if self.state == "rolling":
            bx, by = self.get_ball_pos(); bcx, bcy = _pt(bx, by); br = _lr(self.ball_rad)
            pygame.draw.ellipse(surf, C_GROUND_SHADOW, (bcx-br+2, bcy-int(br*0.55)+3, br*2+2, int(br*1.45)))
            c_out, c_d, c_m, c_h, c_sp = ((78,52,14),(168,120,26),(234,192,58),(254,244,168),(138,94,20)) if self.is_gold else ((28,20,22),(76,56,38),(108,82,54),(146,114,76),(54,38,26))
            pygame.draw.circle(surf, c_out, (bcx, bcy), br+1); pygame.draw.circle(surf, c_d, (bcx, bcy), br)
            pygame.draw.circle(surf, c_m, (bcx-1, bcy-1), max(1, int(br*0.82))); pygame.draw.circle(surf, c_h, (bcx-max(1,br//3), bcy-max(1,br//3)), max(1, int(br*0.34)))
            for sa, rf, sz in self.ball_spots: ang = sa+self.ball_spin; pygame.draw.rect(surf, c_sp, (bcx+int(math.cos(ang)*br*rf), bcy+int(math.sin(ang)*br*rf), max(1,sz//PX), max(1,sz//PX)))
        pygame.draw.polygon(surf, C_GROUND_SHADOW, _pts(rot_oval_pts(self.x+6, self.y+8, self.rx*1.04, self.ry*1.04, a, n=12)))
        c_out, c_base, c_mid, c_hi, c_spec, c_leg = ((74,48,12),(166,118,24),(224,178,44),(248,224,104),(254,248,198),(142,98,22)) if self.is_gold else ((20,14,22),(62,36,28),(102,58,38),(154,96,58),(224,172,116),(48,30,24))
        for side in (-1, 1):
            for idx, (fx_o, fy_o) in enumerate(((16,18),(0,22),(-18,17))):
                wob = math.sin(self.phase+idx*1.8+side*1.6)*5.0; hx, hy = self.x+ck*fx_o+nx*(side*fy_o*0.85), self.y+sk*fx_o+ny*(side*fy_o*0.85)
                if self.state == "rolling" and idx == 2: bx_b, by_b = self.get_ball_pos(); tx, ty = lerp(hx, bx_b+nx*side*13, 0.85)+ck*wob*0.5, lerp(hy, by_b+ny*side*13, 0.85)+sk*wob*0.5
                else: tx, ty = self.x+ck*(fx_o+wob)+nx*(side*(fy_o+14)), self.y+sk*(fx_o+wob)+ny*(side*(fy_o+14))
                mx, my = (hx+tx)*0.5+nx*side*4, (hy+ty)*0.5+ny*side*4
                pygame.draw.lines(surf, c_out, False, [_pt(hx,hy),_pt(mx,my),_pt(tx,ty)], _lw(6)); pygame.draw.lines(surf, c_leg, False, [_pt(hx,hy),_pt(mx,my),_pt(tx,ty)], _lw(3))
        ex, ey = self.x-ck*6, self.y-sk*6; op = _pts(rot_oval_pts(ex, ey, self.rx*0.84, self.ry*0.96, a, n=12))
        pygame.draw.polygon(surf, c_base, op); pygame.draw.polygon(surf, c_mid, _pts(rot_oval_pts(ex-ck*1.5, ey-sk*1.5, self.rx*0.68, self.ry*0.78, a, n=10)))
        pygame.draw.polygon(surf, c_hi, _pts(rot_oval_pts(ex-3, ey-4, self.rx*0.38, self.ry*0.32, a, n=8))); pygame.draw.polygon(surf, c_out, op, 1)
        pygame.draw.line(surf, c_out, _pt(ex+ck*self.rx*0.72, ey+sk*self.rx*0.72), _pt(ex-ck*self.rx*0.80, ey-sk*self.rx*0.80), 1)
        prp = _pts(rot_oval_pts(self.x+ck*16, self.y+sk*16, 15, 21, a, n=10)); pygame.draw.polygon(surf, c_mid, prp); pygame.draw.polygon(surf, c_out, prp, 1)
        hdx, hdy = self.x+ck*29, self.y+sk*29; hdp = _pts(rot_oval_pts(hdx, hdy, 9.5, 12, a, n=8)); pygame.draw.polygon(surf, c_base, hdp); pygame.draw.polygon(surf, c_out, hdp, 1)
        for side in (-1, 1):
            h0, h1, h2 = _pt(hdx+ck*4+nx*side*6, hdy+sk*4+ny*side*6), _pt(hdx+ck*15+nx*side*9, hdy+sk*15+ny*side*9), _pt(hdx+ck*21+nx*side*3, hdy+sk*21+ny*side*3)
            pygame.draw.lines(surf, c_out, False, [h0,h1,h2], _lw(4)); pygame.draw.lines(surf, c_hi, False, [h0,h1,h2], _lw(2))
        sp = _pt(ex-5, ey-6); pygame.draw.rect(surf, c_spec, (max(0,min(PW-2,sp[0])), max(0,min(PH-2,sp[1])), 2, 1))

class DNAPickup:
    def __init__(self, x, y):
        self.x, self.y, self.life, self.pulse = clamp_x(x,15), clamp_y(y,15), 720.0, random.uniform(0,6.28)
    def update(self, dt60=1.0): self.pulse += 0.08*dt60; self.life -= dt60; return self.life > 0
    def draw_low(self, surf):
        ix, iy = _pt(self.x, self.y); pygame.draw.ellipse(surf, C_GROUND_SHADOW, (ix-3, iy+3, 6, 2))
        blit_pixel_icon(surf, "dna_0" if (int(self.pulse*1.6)%2==0) else "dna_1", ix, iy+int(math.sin(self.pulse*1.5)), scale=1, center=True)

class BigNugget:
    def __init__(self, x, y):
        self.x, self.y, self.life, self.carriers, self.target_hill, self.pulse, self.cur_speed = clamp_x(x,60), clamp_y(y,60), 1400.0, [], None, random.uniform(0,6.28), 0.0
    def update(self, active_ants, dt60=1.0):
        self.life -= dt60; self.pulse += 0.06*dt60; self.cur_speed = 0.0
        self.carriers = [a for a in self.carriers if a in active_ants and a.is_visible() and not a.is_fleeing and a.paralyzed_timer<=0 and math.hypot(a.x-self.x,a.y-self.y)<48]
        feeding = is_queen_feeding_active()
        if self.target_hill and not feeding and self.target_hill.active and self.target_hill.grains >= self.target_hill.grains_needed:
            inc = [h for h in anthills if not h.active or h.needs_repair]; self.target_hill = random.choice(inc) if inc else None
        if self.carriers and self.target_hill is None:
            inc = [h for h in anthills if not h.active or h.needs_repair]
            self.target_hill = min(inc, key=lambda h: math.hypot(h.x-self.x,h.y-self.y)) if inc else (min(anthills, key=lambda h: math.hypot(h.x-self.x,h.y-self.y)) if feeding else None)
        if self.carriers and self.target_hill:
            dx, dy = self.target_hill.x-self.x, self.target_hill.y-self.y; d = math.hypot(dx, dy)
            if d < 28:
                if feeding and self.target_hill.active and self.target_hill.grains >= self.target_hill.grains_needed:
                    add_queen_ritual(3); emit_particles(self.target_hill.x,self.target_hill.y,(196,152,74),6,0.5)
                else:
                    for _ in range(3): self.target_hill.add_grain()
                    spawn_float_text(self.target_hill.x,self.target_hill.y-22,"+3 GRAINS!",(244,210,114),0.9)
                for ca in self.carriers: ca.carrying_nugget = None
                return False
            spd = 0.28 if len(self.carriers)==1 else 1.15; self.cur_speed = spd
            self.x, self.y = clamp_x(self.x+dx/d*spd*dt60,24), clamp_y(self.y+dy/d*spd*dt60,24)
        return self.life > 0
    def draw_low(self, surf):
        ix, iy = _pt(self.x, self.y); pygame.draw.ellipse(surf, C_GROUND_SHADOW, (ix-3, iy+2, 8, 3))
        blit_pixel_icon(surf, "nugget", ix, iy, scale=1, center=True)
        if len(self.carriers)==1: pygame.draw.circle(surf, (226,186,102), (ix, iy), _lr(16+math.sin(self.pulse)*4), 1)

class ParticleDot:
    def __init__(self, x, y, vx, vy, color, size, life, molten=False):
        self.x, self.y, self.vx, self.vy, self.color, self.size, self.life, self.max_life, self.molten = x, y, vx, vy, color, size, float(life), float(life), molten
    def update(self, dt60=1.0):
        if abs(self.vx)>0.08 or abs(self.vy)>0.08:
            self.x, self.y = clamp_x(self.x+self.vx*dt60), clamp_y(self.y+self.vy*dt60); dr = 0.84**dt60; self.vx *= dr; self.vy *= dr
        self.life -= dt60; return self.life > 0
    def draw_low(self, surf):
        f = max(0.0, min(1.0, self.life / (40.0 if not self.molten else self.max_life))); ix, iy = _pt(self.x, self.y)
        if self.molten:
            r = _lr(self.size*f); pygame.draw.rect(surf,(int(240*f),int(84*f),int(34*f)),(ix-r,iy-r,r*2,r*2)); pygame.draw.rect(surf,(int(252*f),int(218*f),int(96*f)),(ix-r//2,iy-r//2,max(1,r),max(1,r)))
        else:
            sz = _lr(self.size*(0.8+0.2*f)); pygame.draw.rect(surf,(int(self.color[0]*f),int(self.color[1]*f),int(self.color[2]*f)),(ix-sz//2,iy-sz//2,sz,sz))

class GroundCrackEffect:
    def __init__(self, x, y, max_radius=145, is_magma=False, is_royal=False, is_red=False):
        self.x, self.y, self.duration, self.timer, self.is_magma, self.is_royal, self.is_red, self.branches = clamp_x(x,15), clamp_y(y,15), 140.0, 140.0, is_magma, is_royal, is_red, []
        nm = random.randint(5, 7)
        for i in range(nm):
            ba, bl, cx, cy = i*(6.28/nm)+random.uniform(-0.35,0.35), max_radius*random.uniform(0.7,1.15), self.x, self.y
            for s in range(random.randint(4,5)):
                a = ba+random.uniform(-0.4,0.4); nx, ny = clamp_x(cx+math.cos(a)*(bl/5),4), clamp_y(cy+math.sin(a)*(bl/5),4)
                self.branches.append((cx,cy,nx,ny,max(1,4-s//2))); cx, cy = nx, ny
    def update(self, dt60=1.0):
        self.timer -= dt60
        if self.is_magma and random.random()<0.16*dt60: emit_magma_embers(self.x+random.uniform(-24,24), self.y+random.uniform(-24,24), 1)
        return self.timer > 0
    def draw_low(self, surf):
        am = max(0.0, min(1.0, (self.timer/self.duration)*1.4))
        co = (int(90*am),int(26*am),int(18*am)) if (self.is_magma or self.is_red) else (int(50*am),int(22*am),int(26*am))
        ch = (int(238*am),int(66*am),int(78*am)) if self.is_red else ((int(248*am),int(212*am),int(78*am)) if self.is_royal else ((int(248*am),int(146*am),int(48*am)) if self.is_magma else (int(242*am),int(196*am),int(96*am))))
        for x1,y1,x2,y2,th in self.branches:
            pygame.draw.line(surf,co,_pt(x1,y1),_pt(x2,y2),_lw(th+3)); pygame.draw.line(surf,ch,_pt(x1,y1),_pt(x2,y2),_lw(th+1))

# ==================== RANDOM TERRARIUM WEATHER + 16-BIT PROCEDURAL AMBIENCE ====================
class WeatherSystem:
    def __init__(self):
        self.mode = "CLEAR"   # "CLEAR" | "RAIN" | "SAND"
        self.timer = 0.0
        self.check_cd = random.uniform(22.0, 42.0)
        self.amb_cd = random.uniform(1.8, 3.6)
        self.drops = []    # [x_l, y_l, spd]
        self.ripples = []  # [x_l, y_l, r, max_r]
        self.gusts = []    # [x_l, y_l, spd, ln]

    def set_weather(self, mode, dur=28.0):
        self.mode = mode; self.timer = float(dur) if mode != "CLEAR" else 0.0
        self.drops.clear(); self.ripples.clear(); self.gusts.clear()
        bx0, by0 = _pt(MIN_X, MIN_Y); bx1, by1 = _pt(MAX_X, MAX_Y)
        if mode == "RAIN":
            for _ in range(38): self.drops.append([random.uniform(bx0, bx1), random.uniform(by0, by1), random.uniform(155, 225)])
        elif mode == "SAND":
            for _ in range(32): self.gusts.append([random.uniform(bx0, bx1), random.uniform(by0, by1), random.uniform(115, 185), random.randint(4, 9)])

    def update(self, dt, is_night, day_blend, player):
        bx0, by0 = _pt(MIN_X, MIN_Y); bx1, by1 = _pt(MAX_X, MAX_Y)
        if self.mode == "CLEAR":
            self.check_cd -= dt
            if self.check_cd <= 0:
                self.check_cd = random.uniform(26.0, 46.0)
                r = random.random()
                if is_night:
                    if r < 0.38: self.set_weather("RAIN", random.uniform(22.0, 32.0))
                elif day_blend > 0.65:
                    if r < 0.15: self.set_weather("SAND", random.uniform(20.0, 28.0))
                    elif r < 0.25: self.set_weather("RAIN", random.uniform(20.0, 28.0))
                else:
                    if r < 0.14: self.set_weather("RAIN", random.uniform(20.0, 28.0))
        else:
            self.timer -= dt
            if self.mode == "SAND" and day_blend < 0.50: self.timer = min(self.timer, 2.0)
            if self.timer <= 0: self.set_weather("CLEAR", 0.0); self.check_cd = random.uniform(32.0, 56.0)

        # Weather particles & MAGMA rain steam!
        if self.mode == "RAIN":
            for d in self.drops:
                d[0] -= d[2]*0.18*dt; d[1] += d[2]*dt
                if d[1] > by1 or d[0] < bx0:
                    if len(self.ripples) < 16 and random.random() < 0.45:
                        self.ripples.append([clamp(d[0], bx0+4, bx1-4), random.uniform(by0+6, by1-6), 1.0, random.uniform(3.5, 5.5)])
                    d[0] = random.uniform(bx0, bx1 + 20); d[1] = by0 + random.uniform(-12, 4)
            self.ripples = [[rp[0], rp[1], rp[2]+11.0*dt, rp[3]] for rp in self.ripples if rp[2] < rp[3]]
            if player.is_magma and not player.is_burrowed and random.random() < 0.45*(dt*60):
                rs = random.choice(player.segments[:14])
                particles.append([rs.x+random.uniform(-12,12), rs.y+random.uniform(-10,10), random.uniform(-0.4,0.4), random.uniform(-1.8,-0.7), 18.0, 18.0, (226, 234, 240)])
        elif self.mode == "SAND":
            for g in self.gusts:
                g[0] += g[2]*dt; g[1] += g[2]*0.26*dt
                if g[0] > bx1 or g[1] > by1: g[0] = bx0 - random.uniform(2, 16); g[1] = random.uniform(by0 - 15, by1)

        # Subtle procedural 16-bit ambient audio (respects SOUND ON/OFF!)
        self.amb_cd -= dt
        if self.amb_cd <= 0:
            if self.mode == "RAIN": play_snd(snd_amb_rain, 420); self.amb_cd = random.uniform(0.55, 0.95)
            elif self.mode == "SAND": play_snd(snd_amb_wind, 580); self.amb_cd = random.uniform(0.75, 1.35)
            elif is_night: play_snd(snd_amb_cricket, 900); self.amb_cd = random.uniform(2.2, 4.8)
            else: play_snd(snd_amb_sand, 1500); self.amb_cd = random.uniform(3.8, 7.2)

    def draw_low(self, surf):
        if self.mode == "RAIN":
            for rp in self.ripples: pygame.draw.circle(surf, (108, 138, 164), (int(rp[0]), int(rp[1])), max(1, int(rp[2])), 1)
            for d in self.drops: pygame.draw.line(surf, (132, 186, 224), (int(d[0]), int(d[1])), (int(d[0]-1), int(d[1]+4)), 1)
        elif self.mode == "SAND":
            for g in self.gusts: pygame.draw.line(surf, (196, 162, 108), (int(g[0]), int(g[1])), (int(g[0]+g[3]), int(g[1]+2)), 1)

# ==================== GLOBAL STATE ====================
dna_collected = 45
dna_pickups, big_nuggets, fireflies, caterpillars = [], [], [], []
ladybugs, centipedes, scarab_rollers, scarab_balls = [], [], [], []
silk_traps, spider_projectiles = [], []
blood_drops, footprints = [], []
ground_cracks, shockwaves, alarm_rings, pheromone_trails = [], [], [], []
particles, boss_projectiles = [], []
screen_shake = flash_alpha = hitstop_timer = 0.0; flash_color = (240, 232, 214)
last_click_time = 0; DOUBLE_CLICK_THRESH = 280
active_boss = None; boss_schedule = [25, 45, 65, 85, 100]
boss_schedule_idx = bosses_defeated = 0
flies_eaten = slams_used = 0
queen_cooldown_sec = play_time_ms = autosave_timer = save_toast_timer = 0.0
autosave_needed = False; god_mode = False
game_state = "MENU"; options_return_state = "MENU"; last_death_stats = None

QUEEN_RITUAL_TARGET = 100
queen_ritual_pts = 0; queen_omen50_done = queen_omen80_done = queen_spawned = queen_defeated = False
queen_event_mode = None; queen_event_timer = 0.0; queen_dread_beat_idx = queen_death_count = 0
mercy_timer = 0.0; mercy_outcome = False; mercy_beat_idx = 0

teaser_spider = None; teaser_spawn_delay = 0.0
taragoliath_defeated = False; taragoliath_summon_timer = 0.0
weather = WeatherSystem()

def is_queen_feeding_active():
    return (not queen_defeated and not queen_spawned and active_boss is None and queen_event_mode != "dread5s"
            and queen_ritual_pts < QUEEN_RITUAL_TARGET and boss_schedule_idx >= len(boss_schedule)
            and all(h.active for h in anthills))

def add_queen_ritual(pts):
    global queen_ritual_pts, queen_omen50_done, queen_omen80_done
    global queen_event_mode, queen_event_timer, queen_dread_beat_idx, door_open_progress, autosave_needed
    if not is_queen_feeding_active(): return
    queen_ritual_pts = min(QUEEN_RITUAL_TARGET, queen_ritual_pts+int(pts)); autosave_needed = True
    if queen_ritual_pts >= 50 and not queen_omen50_done:
        queen_omen50_done = True; queen_event_mode, queen_event_timer = "omen50", 3.0; play_snd(snd_door); haptic(90,120)
    elif queen_ritual_pts >= 80 and not queen_omen80_done:
        queen_omen80_done = True; queen_event_mode, queen_event_timer = "omen80", 2.0
        door_open_progress = 0.52; play_snd(snd_door); play_snd(snd_slam); add_shake(14); haptic(220,200)
    elif queen_ritual_pts >= QUEEN_RITUAL_TARGET:
        queen_event_mode, queen_event_timer, queen_dread_beat_idx = "dread5s", 5.45, 0
        door_open_progress = 1.0; play_snd(snd_door); add_shake(12); haptic(180,190)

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
        a, spd = random.uniform(0,6.28), random.uniform(1.2,spread)
        blood_drops.append(ParticleDot(x, y, math.cos(a)*spd, math.sin(a)*spd, color, random.randint(max(3,PX),max(5,PX+2)), 190))
    if len(blood_drops) > 90: del blood_drops[:len(blood_drops)-90]
def emit_particles(x, y, color, count=10, speed_mult=1.0):
    for _ in range(count):
        a, spd, lf = random.uniform(0,6.28), random.uniform(2.0,5.2)*speed_mult, float(random.randint(12,20))
        particles.append([clamp_x(x), clamp_y(y), math.cos(a)*spd, math.sin(a)*spd, lf, lf, color])
def emit_magma_embers(x, y, count=6):
    for _ in range(count):
        a, spd, lf = random.uniform(-2.5,-0.6), random.uniform(1.5,4.0), float(random.randint(14,26))
        particles.append([clamp_x(x), clamp_y(y), math.cos(a)*spd, math.sin(a)*spd, lf, lf, random.choice(((242,84,42),(248,166,54),(252,226,102)))])# ==================== 8 UNIQUE ANTHILLS (DYNAMICALLY TINTED WITH SAND!) ====================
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
        self.x, self.y = clamp_x(x, 65), clamp_y(y, 65)
        self.theme = ANTHILL_THEMES[theme_idx % len(ANTHILL_THEMES)]
        self.grains_needed, self.active = 9, active
        self.grains = 9 if active else 0; self.radius = 30 if active else 14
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
        if self.active and self.grains > 4:
            self.grains = max(4, self.grains - amount); self.damage_flash = 45.0; emit_particles(self.x, self.y, self.theme["lit"], 10, 0.9)
    def add_grain(self):
        global autosave_needed
        was_dmg = self.needs_repair
        if self.grains < self.grains_needed:
            self.grains += 1; emit_particles(self.x, self.y, self.theme["accent"], 4, 0.5)
            if not self.active and self.grains >= self.grains_needed:
                self.active, self.flash_timer, autosave_needed = True, 65.0, True
                play_snd(snd_build); emit_particles(self.x, self.y, self.theme["accent"], 26, 1.3)
                shockwaves.append([self.x, self.y, 6.0, 95.0, self.theme["accent"]])
                spawn_float_text(self.x, self.y-28, "ANTHILL ACTIVE!", self.theme["accent"], 0.92, 65); add_shake(7)
            elif was_dmg and self.grains >= self.grains_needed:
                self.flash_timer = 28.0; emit_particles(self.x, self.y, self.theme["accent"], 10, 0.8)
        self.radius = 14 + int(17 * (self.grains / float(self.grains_needed)))
    def update(self, dt60):
        self.pulse += 0.045 * dt60
        if self.flash_timer > 0: self.flash_timer = max(0.0, self.flash_timer - dt60)
        if self.damage_flash > 0: self.damage_flash = max(0.0, self.damage_flash - dt60)
        if self.active and self.theme["style"] in ("tower","bastion") and random.random() < 0.03*dt60:
            emit_particles(self.x+random.uniform(-10,10), self.y+random.uniform(-6,6), self.theme["accent"], 1, 0.25)
    def _poly(self, rx, ry, factors, ox=0.0, oy=0.0):
        n = len(factors)
        return [_pt(self.x+ox+math.cos(6.2832*i/n)*rx*f, self.y+oy+math.sin(6.2832*i/n)*ry*f) for i, f in enumerate(factors)]
    def _t(self, c, d, st):
        bc = (max(0,min(255,int(c[0]+d*255))), max(0,min(255,int(c[1]+d*255))), max(0,min(255,int(c[2]+d*255))))
        return tint_rgb(bc, st)
    def draw_low(self, surf, soil_tint=DAY_TINT, golden_omen=False):
        th, prog, style = self.theme, min(1.0, self.grains/float(self.grains_needed)), self.theme["style"]
        c_base  = tint_rgb(th["base"],  soil_tint)
        c_mid   = tint_rgb(th["mid"],   soil_tint)
        c_lit   = tint_rgb(th["lit"],   soil_tint)
        c_shade = tint_rgb(th["shade"], soil_tint)
        c_rim   = tint_rgb(th["rim"],   soil_tint)
        c_acc   = tint_rgb(th["accent"], (lerp(1,soil_tint[0],0.45), lerp(1,soil_tint[1],0.45), lerp(1,soil_tint[2],0.45)))
        c_shd   = tint_rgb(C_GROUND_SHADOW, soil_tint)
        c_out   = tint_rgb((28,20,32), soil_tint)

        r = 14 + 17*prog + ((2 if style=="tower" else (5 if style=="bastion" else 0)) if self.active else 0); ry = r*0.72
        pygame.draw.polygon(surf, self._t(th["base"], -0.08, soil_tint), self._poly(r*1.48, ry*1.48, self.outer_shape, 0, PX))
        sh = PX + 3*prog + (PX if style in ("tower","bastion") else 0)
        pygame.draw.polygon(surf, c_shd, self._poly(r*1.12, ry*1.06, self.outer_shape, sh, sh+PX))
        for ang, df, sz, sd in self.granules:
            if not self.active and df > 1.0 + prog*0.65: continue
            pygame.draw.rect(surf, self._t(th["mid"], sd, soil_tint), _lrc(self.x+math.cos(ang)*r*df, self.y+math.sin(ang)*ry*df, sz, sz))
        if prog >= 0.33:
            for ang, lf in self.paths:
                pygame.draw.line(surf, c_shade, _pt(self.x+math.cos(ang)*r*0.32, self.y+math.sin(ang)*ry*0.32), _pt(self.x+math.cos(ang)*r*lf, self.y+math.sin(ang)*ry*lf), _lw(3))
        pygame.draw.polygon(surf, c_shade, self._poly(r*1.04, ry*1.02, self.mid_shape, PX, PX))
        mp = self._poly(r*0.96, ry*0.94, self.mid_shape)
        pygame.draw.polygon(surf, c_mid, mp)
        pygame.draw.polygon(surf, UI_GOLD if golden_omen else c_out, mp, 1)
        if prog >= 0.33:
            tp = self._poly(r*0.72, ry*0.70, self.top_shape, -PX, -PX)
            pygame.draw.polygon(surf, c_lit, tp); pygame.draw.lines(surf, c_rim, False, tp[len(tp)//2:], 1)
        if self.active:
            if style == "moss":
                cm1, cm2 = tint_rgb((58,112,54), soil_tint), tint_rgb((112,178,86), soil_tint)
                for ang, df, sz in self.pebbles[:6]:
                    mx, my = _pt(self.x+math.cos(ang)*r*(0.55+df*0.35), self.y+math.sin(ang)*ry*(0.55+df*0.35))
                    lsz = _lr(sz); pygame.draw.rect(surf, cm1, (mx-lsz,my-lsz,lsz*2,lsz*2)); pygame.draw.rect(surf, cm2, (mx-lsz,my-lsz,lsz,lsz))
            elif style == "tower":
                pygame.draw.polygon(surf, c_rim, self._poly(r*0.56, ry*0.54, self.top_shape, -1, -2), 1)
                pygame.draw.polygon(surf, c_mid, self._poly(r*0.44, ry*0.42, self.top_shape, 0, -3))
            elif style == "crystal":
                pygame.draw.polygon(surf, c_rim, self._poly(r*0.80, ry*0.78, self.outer_shape), 1)
                for ang, df, sz in self.pebbles[:6]:
                    kx, ky = _pt(self.x+math.cos(ang)*r*(0.50+df*0.35), self.y+math.sin(ang)*ry*(0.50+df*0.35))
                    lsz = _lr(sz); pygame.draw.polygon(surf, c_acc, [(kx,ky-lsz-1),(kx+lsz,ky),(kx,ky+lsz),(kx-lsz,ky)])
                    surf.set_at((max(0,min(PW-1,kx)), max(0,min(PH-1,ky-lsz))), tint_rgb((214,244,255), soil_tint))
            elif style == "fissure":
                for ang, lf in self.cracks:
                    pygame.draw.line(surf, c_acc, _pt(self.x+math.cos(ang)*r*0.24, self.y+math.sin(ang)*ry*0.24), _pt(self.x+math.cos(ang+0.15)*r*lf, self.y+math.sin(ang+0.15)*ry*lf), 1)
            elif style == "fortress":
                for i in range(8):
                    a = 6.2832*i/8.0; bx, by = _pt(self.x+math.cos(a)*r*0.84, self.y+math.sin(a)*ry*0.84)
                    pygame.draw.rect(surf, tint_rgb((38,28,28),soil_tint), (bx-2,by-1,4,2))
                    pygame.draw.rect(surf, tint_rgb((124,102,82),soil_tint), (bx-1,by-2,3,2))
            elif style == "bastion":
                pygame.draw.polygon(surf, c_rim, self._poly(r*0.86, ry*0.84, self.outer_shape), 1)
                pygame.draw.polygon(surf, c_acc, self._poly(r*0.62, ry*0.60, self.mid_shape), 1)
        for ang, df, sz in self.pebbles:
            if not self.active and df > 0.95: continue
            kx, ky = _pt(self.x+math.cos(ang)*r*df, self.y+math.sin(ang)*ry*df); lsz = _lr(sz)
            pygame.draw.rect(surf, c_out, (kx-lsz+1, ky-lsz//2+1, lsz*2, max(1,lsz)))
            pygame.draw.rect(surf, self._t(th["rim"], -0.10, soil_tint), (kx-lsz, ky-lsz//2, lsz*2, max(1,lsz)))
        if self.active:
            hx, hy = max(2, _lr(r*0.27)), max(2, _lr(ry*0.28)); cx, cy = _pt(self.x, self.y)
            pygame.draw.ellipse(surf, UI_GOLD if golden_omen else c_rim, (cx-hx-1, cy-hy-1, (hx+1)*2, (hy+1)*2))
            pygame.draw.ellipse(surf, tint_rgb((28,18,22), soil_tint), (cx-hx, cy-hy, hx*2, hy*2))
            pygame.draw.ellipse(surf, (248,214,82) if golden_omen else (12,9,16), (cx-int(hx*0.78), cy-int(hy*0.60)+1, max(1,int(hx*1.56)), max(1,int(hy*1.32))))
        else:
            cx, cy = _pt(self.x, self.y)
            pygame.draw.ellipse(surf, tint_rgb((44,32,26), soil_tint), (cx-3, cy-2, 6, 4))
            pygame.draw.rect(surf, c_acc, (cx-1, cy-1, 2, 2))
            bw, bx, by = _lr(36), cx - _lr(18), cy - _lr(ry+14)
            pygame.draw.rect(surf, (24,18,24), (bx,by,bw,2))
            if prog > 0: pygame.draw.rect(surf, c_acc, (bx+1, by, max(1,int((bw-2)*prog)), 2))
        if self.needs_repair or self.damage_flash > 0:
            cx, cy = _pt(self.x, self.y); bw, bx, by = _lr(34), cx - _lr(17), cy - _lr(ry+14)
            pygame.draw.rect(surf, (36,18,18), (bx,by,bw,2)); pygame.draw.rect(surf, (242,172,72), (bx,by,int(bw*prog),2))
        if self.flash_timer > 0:
            pygame.draw.circle(surf, c_acc, _pt(self.x, self.y), _lr(r*(1.2+(65.0-self.flash_timer)*0.02)), 1)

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

# ==================== ANTS (-10% SCALE, SMOOTH BALL PUSHING, NO ★ QUEEN TEXT!) ====================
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

    def get_spawn_anthill(self):
        ah = [h for h in anthills if h.active]; return random.choice(ah) if ah else anthills[0]
    def _get_hip(self, idx, side):
        of, ol = [9,1,-8][idx]*self.s*self.p["prsa_rx"], [3.6,4.8,3.6][idx]*side*self.s*self.p["prsa_ry"]
        ck, sk = math.cos(self.angle), math.sin(self.angle)
        return self.x+ck*of-sk*ol, self.y+sk*of+ck*ol
    def _get_ideal_foot(self, side, idx, koff, rasp, lead, trs):
        hx, hy = self._get_hip(idx, side); ang = self.angle+koff+max(-0.14, min(0.14, trs*0.022))
        sl = lead*max(0.80, min(1.20, 1.0-side*trs*0.035))
        return hx+math.cos(ang)*rasp+math.cos(self.angle)*sl, hy+math.sin(ang)*rasp+math.sin(self.angle)*sl
    def _reset_legs(self):
        self.legs = []
        for side, idx, koff, l1, l2, rasp, grp in _ANT_LEG_TEMPLATE:
            l1s, l2s, rs = l1*self.s*self.ns, l2*self.s*self.ns, rasp*self.s*self.ns
            ix, iy = self._get_ideal_foot(side, idx, koff, rs, 0.0, 0.0)
            self.legs.append({"side":side,"idx":idx,"kut_off":koff,"l1":l1s,"l2":l2s,"raspon":rs,"group":grp,"fx":ix,"fy":iy,"sx":ix,"sy":iy,"tx":ix,"ty":iy,"air":False,"t":0.0,"lift":0.0})
    def _can_spawn_gold(self, is_night=False):
        if queen_cooldown_sec > 0 or any(a is not self and a.is_gold for a in ants): return False
        ac = sum(1 for h in anthills if h.active)
        return random.random() < (0.022 + (0.022 if ac>=8 else ac*0.002))*(0.45 if is_night else 1.0)
    def respawn(self, is_night=False):
        sh = self.get_spawn_anthill(); self.home_anthill = sh
        self.x, self.y = sh.x+random.uniform(-4,4), sh.y+random.uniform(-4,4)
        self.angle = self.head_angle = self.gaster_angle = random.uniform(-math.pi, math.pi)
        self.vx, self.vy = math.cos(self.angle)*0.6, math.sin(self.angle)*0.6
        self.has_sand = self.has_residue = self.captured_by_boss = self.captured_by_centipede = self.is_fleeing = False
        self.carrying_nugget = self.carrying_ball = self.seeking_scarab = self.target_anthill = self.greet_partner = None
        self.pause_timer = self.greet_timer = self.paralyzed_timer = self.in_tunnel_timer = self.enrage_timer = self.bite_cooldown = self.fly_buff_timer = self.queen_heal_cd = 0.0
        self.carry_grains = 1; self.greet_cooldown, self.pheromone_timer = float(random.randint(60,160)), float(random.randint(15,45))
        self._bob_x = self._bob_y = 0.0
        if self._can_spawn_gold(is_night):
            chosen = ANT_GOLD_SPECIES; play_snd(snd_queen); emit_particles(sh.x, sh.y, (248,218,96), 22, 1.1)
            shockwaves.append([sh.x, sh.y, 4.0, 72.0, (248,218,96)])
        else:
            sk = sh.theme["species"]
            chosen = random.choice(list(ANT_SPECIES_MAP.values())) if (sk=="bastion" or sk not in ANT_SPECIES_MAP or random.random()>=0.78) else ANT_SPECIES_MAP[sk]
        self.p, self.s, self.ns, self.blood_col, self.max_spd, self.is_gold = chosen, chosen["skala"], chosen["noge_skala"], chosen["blood"], chosen["max_spd"], chosen["is_gold"]
        self.role = random.choice(["guard","builder"] if self.p["key"] in ("orange","red") else (["scout","builder"] if self.p["key"] in ("yellow","green") else ["builder","cleaner","scout"]))
        self.choose_new_target(is_night); self._reset_legs()
    def choose_new_target(self, is_night=False):
        dmg = [h for h in anthills if h.needs_repair]
        if dmg and not self.has_sand and random.random() < 0.72:
            self.target_anthill, self.target_wx, self.target_wy, self.target_timer = random.choice(dmg), random.randint(MIN_X+75,MAX_X-75), random.randint(MIN_Y+75,MAX_Y-75), 190.0; return
        inc = [h for h in anthills if not h.active]; feeding = is_queen_feeding_active()
        if (self.has_sand or self.has_residue) and self.target_anthill:
            if not feeding and self.target_anthill.grains >= self.target_anthill.grains_needed and inc: self.target_anthill = random.choice(inc)
            if feeding or self.target_anthill.grains < self.target_anthill.grains_needed:
                self.target_wx, self.target_wy, self.target_timer = self.target_anthill.x, self.target_anthill.y, 260.0; return
            self.has_sand = self.has_residue = False; self.target_anthill = None
        if not self.has_sand and inc and (self.role=="builder" or random.random()<0.50):
            self.target_anthill, self.target_wx, self.target_wy, self.target_timer = random.choice(inc), random.randint(MIN_X+80,MAX_X-80), random.randint(MIN_Y+80,MAX_Y-80), 200.0; return
        if not self.has_sand and not self.has_residue and feeding and random.random()<0.76:
            self.target_anthill, self.target_wx, self.target_wy, self.target_timer = random.choice(anthills), random.randint(MIN_X+80,MAX_X-80), random.randint(MIN_Y+80,MAX_Y-80), 190.0; return
        if self.role=="cleaner" and blood_drops and not self.has_residue and random.random()<0.65:
            dr = random.choice(blood_drops); self.target_anthill, self.target_wx, self.target_wy, self.target_timer = self.home_anthill, dr.x, dr.y, 170.0; return
        if self.role=="guard" and self.home_anthill and self.home_anthill.active and random.random()<0.68:
            self.guard_angle += random.uniform(0.9,1.8); rad = random.uniform(34,65) if is_night else random.uniform(46,95)
            self.target_wx, self.target_wy, self.target_timer = clamp_x(self.home_anthill.x+math.cos(self.guard_angle)*rad,55), clamp_y(self.home_anthill.y+math.sin(self.guard_angle)*rad,55), 120.0; return
        if pheromone_trails and random.random()<0.35:
            cand = [f for f in pheromone_trails if math.hypot(f[0]-self.x, f[1]-self.y)<120]
            if cand: best = max(cand, key=lambda f: f[2]); self.target_wx, self.target_wy, self.target_timer = clamp_x(best[5],60), clamp_y(best[6],60), 140.0; return
        self.target_anthill = None
        if is_night and self.home_anthill:
            a, r = random.uniform(0,6.28), random.uniform(60,175); self.target_wx, self.target_wy = clamp_x(self.home_anthill.x+math.cos(a)*r,70), clamp_y(self.home_anthill.y+math.sin(a)*r,70)
        else: self.target_wx, self.target_wy = random.randint(MIN_X+95,MAX_X-95), random.randint(MIN_Y+95,MAX_Y-95)
        self.target_timer = float(random.randint(85,200))

    def update(self, pred_x, pred_y, is_pred_burrowed, other_ants=None, dt60=1.0, day_blend=0.5, flies=None, player=None, boss=None):
        if self.captured_by_boss or self.captured_by_centipede: return
        is_night, is_twilight = day_blend < 0.35, 0.35 <= day_blend <= 0.65
        dt = max(0.001, min(0.05, dt60 / 60.0)); self.anim_time += dt
        for attr in ("greet_cooldown","enrage_timer","bite_cooldown","fly_buff_timer","queen_heal_cd"):
            v = getattr(self, attr)
            if v > 0: setattr(self, attr, max(0.0, v - dt60))
        if self.in_tunnel_timer > 0:
            self.in_tunnel_timer -= dt60
            if self.in_tunnel_timer <= 0:
                self._reset_legs(); emit_particles(self.x, self.y, self.home_anthill.theme["accent"], 4, 0.35); self.choose_new_target(is_night)
            return
        if self.paralyzed_timer > 0:
            self.paralyzed_timer -= dt60; dr = 0.86**dt60; self.vx *= dr; self.vy *= dr
            self.x, self.y = clamp_x(self.x+self.vx*dt60,12), clamp_y(self.y+self.vy*dt60,12)
            self.head_angle = norm_angle(self.angle+math.sin(self.anim_time*36+self.scan_phase)*0.2)
            for leg in self.legs:
                ix, iy = self._get_ideal_foot(leg["side"], leg["idx"], leg["kut_off"], leg["raspon"]*0.92, 0, 0)
                leg["fx"] += (ix-leg["fx"])*damp(0.25,dt60)+math.sin(self.anim_time*30+leg["idx"])*0.6
                leg["fy"] += (iy-leg["fy"])*damp(0.25,dt60)+math.cos(self.anim_time*28+leg["side"])*0.6
                leg["lift"] = abs(math.sin(self.anim_time*24+leg["idx"]))*1.6*self.s
            return
        if queen_event_mode == "dread5s" or mercy_timer > 0:
            self.enrage_timer = 0.0; dr = 0.82**dt60; self.vx *= dr; self.vy *= dr
            self.head_angle = norm_angle(self.angle+math.sin(self.anim_time*8+self.scan_phase)*0.18); return

        boss_is_queen = (boss is not None and getattr(boss, "is_golden_queen", False))
        boss_is_spider = (boss is not None and getattr(boss, "is_taragoliath", False))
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
        if boss is not None and not boss_is_queen and (boss.state in ("active","entering","walk","idle","crouch") or boss_is_spider):
            bf = max(flee_lim*0.82, 155*(boss.scale if not boss_is_spider else 1.15))
            db = math.hypot(self.x-boss.x, self.y-boss.y)
            if 0 < db < bf and db < td: tx, ty, td, t_boss = boss.x, boss.y, db, True

        feeding = is_queen_feeding_active()
        if self.target_anthill and not feeding and self.target_anthill.grains >= self.target_anthill.grains_needed:
            inc = [h for h in anthills if not h.active or h.needs_repair]
            if (self.has_sand or self.has_residue) and inc: self.target_anthill = random.choice(inc); self.target_wx, self.target_wy = self.target_anthill.x, self.target_anthill.y
            else: self.has_sand = self.has_residue = False; self.target_anthill = None
        if self.carrying_nugget and (self.carrying_nugget not in big_nuggets or self.carrying_nugget.life <= 0): self.carrying_nugget = None
        if self.carrying_ball and (self.carrying_ball not in scarab_balls or self.carrying_ball.life <= 0): self.carrying_ball = None
        if self.seeking_scarab and (self.seeking_scarab not in scarab_rollers or self.seeking_scarab.state != "rolling"): self.seeking_scarab = None

        trs = 0.0; pushing_heavy = False; push_anim_spd = 0.0
        if self.enrage_timer > 0 and (self.p["agresivan"] or boss_is_queen) and not is_pred_burrowed and player is not None and not player.is_feasting and player.cocoon_timer <= 0 and not (t_boss and td < 110):
            self.is_fleeing = False; self.pause_timer = self.greet_timer = 0.0
            ca = math.atan2(pred_y-self.y, pred_x-self.x); cs = self.max_spd*1.24*boost
            self.vx += (math.cos(ca)*cs-self.vx)*damp(0.24,dt60); self.vy += (math.sin(ca)*cs-self.vy)*damp(0.24,dt60)
            if player.hits_circle(self.x, self.y, 20.0) and self.bite_cooldown <= 0:
                self.bite_cooldown = 95.0; player.take_damage(3.0, False, "SOLDIER"); spawn_float_text(pred_x, pred_y-26, "-3 BITE!", (242,118,86), 0.86)
        elif boss_is_queen and boss.state=="active" and boss.hp < boss.max_hp and self.queen_heal_cd <= 0 and math.hypot(self.x-pred_x,self.y-pred_y) > 95 and random.random()<0.85:
            self.is_fleeing = False; dq = math.hypot(boss.x-self.x, boss.y-self.y)
            qa = math.atan2(boss.y-self.y, boss.x-self.x); qs = self.max_spd*1.05*boost
            self.vx += (math.cos(qa)*qs-self.vx)*damp(0.18,dt60); self.vy += (math.sin(qa)*qs-self.vy)*damp(0.18,dt60)
            if dq < 72: boss.hp = min(boss.max_hp, boss.hp+2.0); self.queen_heal_cd = 220.0; emit_particles(boss.x, boss.y, UI_GOLD, 5, 0.6)
        elif tx is not None:
            self.is_fleeing = True; self.pause_timer = self.greet_timer = 0.0; self.greet_partner = None; self.seeking_scarab = None
            if self.carrying_nugget:
                if self in self.carrying_nugget.carriers: self.carrying_nugget.carriers.remove(self)
                self.carrying_nugget = None
            if self.carrying_ball:
                if self in self.carrying_ball.carriers: self.carrying_ball.carriers.remove(self)
                self.carrying_ball = None
            ah = [h for h in anthills if h.active]; th = None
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
            self.is_fleeing = False; pushing_heavy = True
            obj = self.carrying_ball if self.carrying_ball else self.carrying_nugget
            nc = len(obj.carriers); idx_c = obj.carriers.index(self) if self in obj.carriers else 0
            ah_b = math.atan2(obj.target_hill.y-obj.y, obj.target_hill.x-obj.x) if obj.target_hill else self.angle
            rad_back = (obj.radius + 14.0*self.s) if self.carrying_ball else (12.0 + 12.0*self.s)
            lat_off = 0.0 if nc == 1 else ((-1.0 if idx_c == 0 else 1.0) * (13.0 if self.carrying_ball else 9.0))
            des_x = clamp_x(obj.x - math.cos(ah_b)*rad_back + math.cos(ah_b+1.5708)*lat_off, 14)
            des_y = clamp_y(obj.y - math.sin(ah_b)*rad_back + math.sin(ah_b+1.5708)*lat_off, 14)
            kp = damp(0.28, dt60)
            self.x += (des_x - self.x) * kp; self.y += (des_y - self.y) * kp
            self.vx = math.cos(ah_b) * obj.cur_speed; self.vy = math.sin(ah_b) * obj.cur_speed
            self.angle = norm_angle(self.angle + norm_angle(ah_b - self.angle) * damp(0.24, dt60))
            push_anim_spd = max(1.15, obj.cur_speed * 1.45)
        elif self.seeking_scarab is not None:
            self.is_fleeing = False; bx, by = self.seeking_scarab.get_ball_pos()
            dx_s, dy_s = bx - self.x, by - self.y; ds_s = math.hypot(dx_s, dy_s)
            if ds_s > 1:
                ws = self.max_spd * 0.92 * boost
                self.vx += (dx_s/ds_s*ws - self.vx)*damp(0.16, dt60); self.vy += (dy_s/ds_s*ws - self.vy)*damp(0.16, dt60)
        elif self.greet_timer > 0:
            self.is_fleeing = False; self.greet_timer -= dt60; dr = 0.72**dt60; self.vx *= dr; self.vy *= dr
            if self.greet_partner: trs = max(-4,min(4,norm_angle(math.atan2(self.greet_partner.y-self.y,self.greet_partner.x-self.x)-self.angle)*4)); self.angle = norm_angle(self.angle+trs*dt)
            if self.greet_timer <= 0: self.greet_partner = None
        elif self.pause_timer > 0:
            self.is_fleeing = False; self.pause_timer -= dt60; dr = 0.74**dt60; self.vx *= dr; self.vy *= dr
        else:
            self.is_fleeing = False; chased = None
            if not self.has_sand and not self.has_residue and scarab_balls:
                for bl in scarab_balls:
                    if len(bl.carriers) < 2 and math.hypot(bl.x - self.x, bl.y - self.y) < 185:
                        self.target_wx, self.target_wy = bl.x, bl.y
                        if math.hypot(bl.x - self.x, bl.y - self.y) < 38: bl.carriers.append(self); self.carrying_ball = bl
                        chased = bl; break
            if chased is None and not self.has_sand and not self.has_residue:
                near_cat = [c for c in caterpillars if not c.eaten and math.hypot(c.x-self.x, c.y-self.y) < 190]
                if near_cat:
                    chased = min(near_cat, key=lambda c: math.hypot(c.x-self.x, c.y-self.y)); self.target_wx, self.target_wy = chased.x, chased.y
                    if math.hypot(chased.x-self.x, chased.y-self.y) < 24:
                        chased.eaten = True; self.fly_buff_timer = 520.0; self.fly_buff_col = chased.c_body; self.pause_timer = 45.0
                        emit_particles(chased.x, chased.y, chased.c_body, 10, 0.75); play_snd(snd_chew)
                        inc = [h for h in anthills if not h.active or h.needs_repair]
                        if inc: self.has_sand, self.carry_grains, self.target_anthill = True, 2, min(inc, key=lambda h: math.hypot(h.x-self.x, h.y-self.y)); self.target_wx, self.target_wy, self.target_timer = self.target_anthill.x, self.target_anthill.y, 260.0
                        elif feeding: self.has_sand, self.carry_grains, self.target_anthill = True, 2, min(anthills, key=lambda h: math.hypot(h.x-self.x, h.y-self.y)); self.target_wx, self.target_wy, self.target_timer = self.target_anthill.x, self.target_anthill.y, 260.0
                        spawn_float_text(self.x, self.y-16, "FEAST!", chased.c_body, 0.76, 36)
                elif flies:
                    cf = [fl for fl in flies if not fl.caught and math.hypot(fl.x-self.x, fl.y-self.y) < 165]
                    if cf:
                        chased = min(cf, key=lambda fl: math.hypot(fl.x-self.x, fl.y-self.y)); self.target_wx, self.target_wy = chased.x, chased.y
                        if math.hypot(chased.x-self.x, chased.y-self.y) < 24:
                            chased.caught = True; self.fly_buff_timer = 480.0; self.fly_buff_col = chased.color; self.pause_timer = 16.0
                            emit_particles(chased.x, chased.y, chased.color, 8, 0.7); play_snd(snd_fly)
                            inc = [h for h in anthills if not h.active or h.needs_repair]
                            if inc: self.has_sand, self.carry_grains, self.target_anthill = True, 1, min(inc, key=lambda h: math.hypot(h.x-self.x, h.y-self.y)); self.target_wx, self.target_wy, self.target_timer = self.target_anthill.x, self.target_anthill.y, 260.0
                            elif feeding: self.has_sand, self.carry_grains, self.target_anthill = True, 2, min(anthills, key=lambda h: math.hypot(h.x-self.x, h.y-self.y)); self.target_wx, self.target_wy, self.target_timer = self.target_anthill.x, self.target_anthill.y, 260.0
                            spawn_float_text(self.x, self.y-16, "YUM!", chased.color, 0.72, 32)
            if chased is None and not self.has_sand and not self.has_residue and big_nuggets and (any(not h.active or h.needs_repair for h in anthills) or feeding):
                for nug in big_nuggets:
                    if len(nug.carriers)<2 and math.hypot(nug.x-self.x, nug.y-self.y)<115:
                        self.target_wx, self.target_wy = nug.x, nug.y
                        if math.hypot(nug.x-self.x, nug.y-self.y)<26: nug.carriers.append(self); self.carrying_nugget = nug
                        break
            if chased is None:
                self.target_timer -= dt60
                if self.target_timer <= 0: self.choose_new_target(is_night)
            dx_t, dy_t = self.target_wx-self.x, self.target_wy-self.y; dist_t = math.hypot(dx_t, dy_t)
            if (self.has_sand or self.has_residue) and self.target_anthill:
                self.target_wx, self.target_wy = self.target_anthill.x, self.target_anthill.y
                if dist_t < 28:
                    if feeding and self.target_anthill.active and self.target_anthill.grains >= self.target_anthill.grains_needed:
                        add_queen_ritual(self.carry_grains); emit_particles(self.target_anthill.x, self.target_anthill.y, (196,158,86), 3, 0.35)
                    else:
                        for _ in range(self.carry_grains): self.target_anthill.add_grain()
                        if (self.p["key"]=="blue" or self.fly_buff_timer>0) and self.has_sand and random.random()<0.35: self.target_anthill.add_grain()
                    self.has_sand = self.has_residue = False; self.carry_grains = 1; self.target_anthill = None
                    self.pause_timer = float(random.randint(10,22)); self.choose_new_target(is_night)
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
                    if o is self or o.paralyzed_timer>0 or o.is_fleeing or o.greet_timer>0 or o.greet_cooldown>0 or not o.is_visible(): continue
                    if 22 < math.hypot(o.x-self.x, o.y-self.y) < 46*max(self.s,o.s)/0.68:
                        self.greet_timer = o.greet_timer = float(random.randint(24,42)); self.greet_cooldown = o.greet_cooldown = float(random.randint(220,360))
                        self.greet_partner, o.greet_partner = o, self; break
            if dist_t > 1:
                ws = self.max_spd*(0.94 if chased else (0.74 if (self.has_sand or self.has_residue) else 0.78))*boost*(0.86 if (is_night and not self.is_gold) else 1.0)
                acc = damp(0.18 if chased else (0.15 if self.p["sprinter"] else 0.09), dt60)
                self.vx += (dx_t/dist_t*ws-self.vx)*acc; self.vy += (dy_t/dist_t*ws-self.vy)*acc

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
            if spd_f > 0.22 and self.greet_timer<=0:
                step = norm_angle(math.atan2(self.vy, self.vx)-self.angle)*damp(0.24,dt60); self.angle = norm_angle(self.angle+step); trs = max(-8,min(8,step/dt))
            self.x, self.y = clamp_x(self.x+self.vx*dt60,14), clamp_y(self.y+self.vy*dt60,14)
        else:
            spd_f = push_anim_spd

        scan = math.sin(self.anim_time*4.5+self.scan_phase)*0.28 if self.pause_timer>0 else (math.sin(self.anim_time*10+self.scan_phase)*0.12 if self.greet_timer>0 else (0 if (self.is_fleeing or pushing_heavy) else math.sin(self.anim_time*4.8+self.scan_phase)*0.07))
        self.head_angle = norm_angle(self.head_angle+norm_angle(self.angle+trs*0.055+scan-self.head_angle)*min(1.0,13*dt))
        self.gaster_angle = norm_angle(self.gaster_angle+norm_angle(self.angle-math.sin(self.march_phase*math.pi)*(0.052 if spd_f>0.35 else 0.008)-self.gaster_angle)*min(1.0,9*dt))
        spd_s, eff_s = spd_f*60, self.s*self.ns; pspd = min(18,(spd_s/(20*eff_s))+2) if spd_s>6 else 4.2
        lead = min(8.8*eff_s,(spd_s/pspd)*0.48) if spd_s>6 else 0; self.march_phase = (self.march_phase+pspd*dt)%2.0; grp, sw_spd = int(self.march_phase)%2, pspd*1.38
        sway = math.sin(self.march_phase*math.pi)*(self.s if spd_s>10 else 0); self._bob_x, self._bob_y = -math.sin(self.angle)*sway, math.cos(self.angle)*sway
        for leg in self.legs:
            hx, hy = self._get_hip(leg["idx"], leg["side"]); ix, iy = self._get_ideal_foot(leg["side"], leg["idx"], leg["kut_off"], leg["raspon"], lead, trs)
            di, st = math.hypot(ix-leg["fx"], iy-leg["fy"]), math.hypot(leg["fx"]-hx, leg["fy"]-hy); mr = leg["l1"]+leg["l2"]-self.s
            if st > mr*1.4: leg["fx"], leg["fy"], leg["air"], leg["lift"] = ix, iy, False, 0.0; continue
            if not leg["air"] and ((leg["group"]==grp and di>(4.6 if spd_s>10 else 5.8)*eff_s) or st>mr):
                leg["air"], leg["t"], leg["sx"], leg["sy"], leg["tx"], leg["ty"] = True, 0.0, leg["fx"], leg["fy"], ix, iy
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
            surf.set_at((max(0,min(PW-1,ox)), max(0,min(PH-1,oy))), ec)# ==================== APEX TITAN SCORPION ====================
class Segment:
    def __init__(self, x, y, length, radius, angle=0.0):
        self.x, self.y, self.length, self.radius, self.angle = clamp_x(x), clamp_y(y), length, radius, angle
    def follow(self, tx, ty):
        self.angle = math.atan2(ty-self.y, tx-self.x)
        self.x, self.y = clamp_x(tx-math.cos(self.angle)*self.length, self.radius*0.4), clamp_y(ty-math.sin(self.angle)*self.length, self.radius*0.4)

class Limb:
    def __init__(self, creature, seg_idx, side, l1, l2, reach, is_heavy=False, is_od=False):
        self.creature, self.seg_idx, self.side, self.l1, self.l2, self.reach, self.is_heavy, self.is_od = creature, seg_idx, side, l1, l2, reach, is_heavy, is_od
        self.step_progress, self.blood_timer, self.blood_col = 1.0, 0.0, (220,60,60)
        hx, hy, ang = self.get_hip(); ia = ang+((math.pi/3.0) if is_heavy else (math.pi/2.2))*side
        self.foot_x = self.target_x = self.sx = clamp_x(hx+math.cos(ia)*reach)
        self.foot_y = self.target_y = self.sy = clamp_y(hy+math.sin(ia)*reach)
    def get_hip(self):
        seg = self.creature.segments[min(self.seg_idx, len(self.creature.segments)-1)]; perp = seg.angle+1.5708*self.side; hd = seg.radius*(1.28 if self.is_heavy else 1.05)
        return clamp_x(seg.x+math.cos(perp)*hd), clamp_y(seg.y+math.sin(perp)*hd), seg.angle
    def update(self, dt60=1.0):
        if mercy_timer > 0 or (self.is_od and not self.creature.is_overdrive) or self.creature.cocoon_timer > 0: return
        hx, hy, ang = self.get_hip()
        if self.creature.leap_state == "leaping":
            z = math.sin(self.creature.leap_t * math.pi)
            sa = ang + ((0.42 if self.is_heavy else 1.75) * self.side)
            sr = self.reach * (1.18 if self.is_heavy else (0.72 + 0.35*(1.0-z)))
            self.foot_x, self.foot_y = clamp_x(hx + math.cos(sa)*sr), clamp_y(hy + math.sin(sa)*sr); return
        if self.creature.webbed_timer > 0:
            t = pygame.time.get_ticks() * 0.018
            sa = ang + (0.65 if self.is_heavy else 1.55)*self.side + math.sin(t + self.seg_idx)*0.05
            self.foot_x, self.foot_y = clamp_x(hx + math.cos(sa)*self.reach*0.72), clamp_y(hy + math.sin(sa)*self.reach*0.72); return
        if self.creature.is_burrowed and not self.is_heavy: return
        if self.blood_timer > 0: self.blood_timer -= dt60
        if not self.is_heavy and self.creature.idle_stretch_timer > 0:
            st = math.sin((self.creature.idle_stretch_timer/60.0)*math.pi); sa = ang+(1.57+st*0.4)*self.side
            self.foot_x, self.foot_y = clamp_x(hx+math.cos(sa)*self.reach*(1+st*0.3)), clamp_y(hy+math.sin(sa)*self.reach*(1+st*0.3)); return
        if self.is_heavy and (self.creature.is_burrowed or self.creature.is_idle):
            t = pygame.time.get_ticks()*0.003
            sa = ang+((0.55+math.sin(t+self.side)*0.14) if self.creature.is_burrowed else (math.pi/2.6+math.sin(t+self.side)*0.28))*self.side
            rp = self.reach*((0.65 if self.creature.is_burrowed else 1.1)+math.cos(t*1.5)*(0.08 if self.creature.is_burrowed else 0.15))
            self.foot_x, self.foot_y = clamp_x(hx+math.cos(sa)*rp), clamp_y(hy+math.sin(sa)*rp); return
        if self.is_heavy and self.creature.slam_timer > 0:
            st = (25.0-self.creature.slam_timer)/25.0; sa, sr = ang+0.35*self.side, self.reach*(0.8+math.sin(st*math.pi)*0.4)
            self.foot_x, self.foot_y = clamp_x(hx+math.cos(sa)*sr), clamp_y(hy+math.sin(sa)*sr); return
        if (self.is_heavy or self.is_od) and self.creature.is_feasting:
            pt = self.creature.feast_target
            self.foot_x, self.foot_y = clamp_x(pt[0]+self.side*18+math.sin(pygame.time.get_ticks()*0.035+self.side*math.pi)*16), clamp_y(pt[1]+math.cos(pygame.time.get_ticks()*0.025)*8); return
        if hx < MIN_X+95 and self.side==-1: self.foot_x, self.foot_y = MIN_X+2, clamp_y(hy+math.sin(pygame.time.get_ticks()*0.003)*15); return
        if hx > MAX_X-95 and self.side==1: self.foot_x, self.foot_y = MAX_X-2, clamp_y(hy+math.sin(pygame.time.get_ticks()*0.003)*15); return
        ra = ang+((math.pi/3.2) if self.is_heavy else ((math.pi/2.8) if self.is_od else (math.pi/2.25)))*self.side
        ix, iy = clamp_x(hx+math.cos(ra)*self.reach), clamp_y(hy+math.sin(ra)*self.reach)
        if math.hypot(self.foot_x-ix, self.foot_y-iy) > self.reach*(0.75 if self.is_heavy else 0.85) and self.step_progress >= 1:
            self.sx, self.sy, stride = self.foot_x, self.foot_y, (28 if self.is_heavy else 20)
            self.target_x, self.target_y, self.step_progress = clamp_x(ix+math.cos(ang)*stride), clamp_y(iy+math.sin(ang)*stride), 0.0
        if self.step_progress < 1:
            psn_m = 0.72 if self.creature.poison_timer > 0 else 1.0
            self.step_progress += (0.30 if (self.creature.is_overdrive or self.is_heavy) else 0.24)*(1+0.12*self.creature.get_frenzy_tier())*psn_m*dt60
            t = min(1.0, self.step_progress); self.foot_x, self.foot_y = clamp_x(lerp(self.sx,self.target_x,t)), clamp_y(lerp(self.sy,self.target_y,t))
            if self.step_progress >= 1 and not self.creature.is_burrowed:
                if self.creature.is_magma: footprints.append(ParticleDot(self.foot_x,self.foot_y,0,0,(240,84,34),7 if self.is_heavy else 4,80,True))
                else:
                    for dr in blood_drops:
                        if math.hypot(self.foot_x-dr.x, self.foot_y-dr.y)<18: self.blood_timer, self.blood_col = 100.0, dr.color; break
                    if self.blood_timer>0 and len(footprints)<50: footprints.append(ParticleDot(self.foot_x,self.foot_y,0,0,self.blood_col,6 if self.is_heavy else 3,100))
                if self.is_heavy: play_snd(snd_step); haptic(14,70)
    def draw_low(self, surf, pal, gold=False, skip_shadow=False):
        if (self.is_od and not self.creature.is_overdrive) or (self.creature.is_burrowed and not self.is_heavy): return
        hx, hy, _ = self.get_hip(); jx, jy = solve_ik(hx, hy, self.foot_x, self.foot_y, self.l1, self.l2, self.side)
        evo, im = self.creature.evo_level, self.creature.is_magma
        fx, fy = _pt(self.foot_x, self.foot_y)
        if not skip_shadow: pygame.draw.ellipse(surf, C_GROUND_SHADOW, (fx-_lr(11), fy-_lr(5), _lr(22), _lr(10)))
        jc = GOLD_MAIN if gold else (pal['core'] if im else pal['neon'])
        if self.is_heavy:
            v1x,v1y = jx-hx, jy-hy; l1 = max(1e-4,math.hypot(v1x,v1y)); n1x,n1y = -v1y/l1*(10+min(9,evo*0.1)), v1x/l1*(10+min(9,evo*0.1))
            pf = _pts([(hx-n1x*0.7,hy-n1y*0.7),(hx+n1x*1.4,hy+n1y*1.4),(jx+n1x,jy+n1y),(jx-n1x*0.5,jy-n1y*0.5)])
            pygame.draw.polygon(surf,pal['dark'],pf); pygame.draw.polygon(surf,pal['plate'],pf,1); pygame.draw.lines(surf,pal['edge'],True,pf,1)
            if gold: pygame.draw.line(surf,GOLD_MAIN,pf[1],pf[2],1)
            v2x,v2y = self.foot_x-jx, self.foot_y-jy; l2 = max(1e-4,math.hypot(v2x,v2y)); n2x,n2y = -v2y/l2*(9+min(8,evo*0.09)), v2x/l2*(9+min(8,evo*0.09))
            ps = _pts([(jx-n2x*self.side*0.5,jy-n2y*self.side*0.5),(jx+n2x*self.side*1.5,jy+n2y*self.side*1.5),(self.foot_x+n2x*self.side*1.1,self.foot_y+n2y*self.side*1.1),(self.foot_x,self.foot_y)])
            pygame.draw.polygon(surf,pal['dark'],ps); pygame.draw.lines(surf,GOLD_DARK if gold else pal['edge'],True,ps,1)
            if gold: pygame.draw.line(surf,GOLD_MAIN,ps[1],ps[2],1)
            pj = _pt(jx, jy)
            pygame.draw.circle(surf,GOLD_DARK if gold else pal['plate'],pj,_lr(10+min(5,evo//16)))
            if gold: pygame.draw.circle(surf,pal['dark'],pj,_lr(7+min(3,evo//25)))
            pygame.draw.circle(surf,jc,pj,_lr(5))
            if gold: safe_set_at(surf, pj[0], pj[1], GOLD_HI)
            ca,tl = math.atan2(v2y,v2x), 28+min(20,evo*0.22); pn = math.sin(pygame.time.get_ticks()*0.015)*0.14 if mercy_timer<=0 else 0
            oa,ia = ca+(0.28+pn)*self.side, ca-(0.36-pn)*self.side
            t1,t2 = (clamp_x(self.foot_x+math.cos(oa)*tl),clamp_y(self.foot_y+math.sin(oa)*tl)), (clamp_x(self.foot_x+math.cos(ia)*tl*0.75),clamp_y(self.foot_y+math.sin(ia)*tl*0.75))
            cp = _pts([(self.foot_x-n2x*self.side*0.6,self.foot_y-n2y*self.side*0.6),t1,(self.foot_x+math.cos(ca)*8,self.foot_y+math.sin(ca)*8),t2])
            pygame.draw.polygon(surf,pal['dark'],cp); pygame.draw.lines(surf,GOLD_MAIN if gold else pal['edge'],True,cp,1)
            for ts in (1,2,3):
                tx1,ty1 = lerp(self.foot_x,t1[0],ts/4), lerp(self.foot_y,t1[1],ts/4)
                pygame.draw.line(surf,GOLD_HI if gold else ((252,226,96) if im else pal['spec']),_pt(tx1,ty1),_pt(tx1-math.sin(oa)*5*self.side,ty1+math.cos(oa)*5*self.side),1)
            pt1 = _pt(*t1); pygame.draw.circle(surf,GOLD_HI if gold else pal['edge'],pt1,_lr(3)); pygame.draw.circle(surf,GOLD_MAIN if gold else pal['edge'],_pt(*t2),_lr(2))
            if self.creature.claw_spark_timer > 0:
                sf = self.creature.claw_spark_timer / 16.0; sr = max(2, int(round(6.0*sf))); sr2 = max(1, sr//2)
                pygame.draw.line(surf,(238,66,78),(pt1[0]-sr,pt1[1]),(pt1[0]+sr,pt1[1]),1); pygame.draw.line(surf,(238,66,78),(pt1[0],pt1[1]-sr),(pt1[0],pt1[1]+sr),1)
                pygame.draw.line(surf,(254,250,244),(pt1[0]-sr2,pt1[1]-sr2),(pt1[0]+sr2,pt1[1]+sr2),1); pygame.draw.line(surf,(254,250,244),(pt1[0]-sr2,pt1[1]+sr2),(pt1[0]+sr2,pt1[1]-sr2),1)
                safe_set_at(surf, pt1[0], pt1[1], (255,255,255))
        else:
            v1x,v1y = jx-hx, jy-hy; l1 = max(1e-4,math.hypot(v1x,v1y)); n1x,n1y = -v1y/l1*3.8, v1x/l1*3.8
            fp = _pts([(hx-n1x,hy-n1y),(hx+n1x,hy+n1y),(jx+n1x*0.7,jy+n1y*0.7),(jx-n1x*0.7,jy-n1y*0.7)])
            pygame.draw.polygon(surf,pal['dark'],fp); pygame.draw.lines(surf,pal['edge'],True,fp,1)
            v2x,v2y = self.foot_x-jx, self.foot_y-jy; l2 = max(1e-4,math.hypot(v2x,v2y)); n2x,n2y = -v2y/l2*3, v2x/l2*3
            tp = _pts([(jx-n2x,jy-n2y),(jx+n2x,jy+n2y),(self.foot_x+n2x*0.4,self.foot_y+n2y*0.4),(self.foot_x-n2x*0.4,self.foot_y-n2y*0.4)])
            pygame.draw.polygon(surf,pal['plate'],tp); pygame.draw.lines(surf,GOLD_DARK if gold else pal['edge'],True,tp,1)
            pj = _pt(jx, jy); pygame.draw.line(surf,GOLD_MAIN if gold else pal['edge'],pj,_pt(jx+n1x*self.side*2.1,jy+n1y*self.side*2.1),1)
            pygame.draw.circle(surf,jc,pj,_lr(3.5 if gold else 3))
            if gold: safe_set_at(surf, pj[0], pj[1], GOLD_HI)
            ta = math.atan2(v2y,v2x); pygame.draw.line(surf,GOLD_MAIN if gold else (238,236,232),(fx,fy),_pt(self.foot_x+math.cos(ta)*7,self.foot_y+math.sin(ta)*7),1)

class Scorpion:
    def __init__(self, x, y):
        self.evo_level, self.bugs_eaten, self.evo_xp, self.total_xp, self.pulse_phase = 1, 0, 0.0, 0.0, 0.0
        self.is_crowned = False; self.max_hp = self.hp = 100.0
        self.hunger_drain_mult = self.xp_mult = 1.0
        self.invulnerable_timer = self.boss_hit_cooldown = self.dna_fail_timer = self.slam_cooldown = 0.0
        self.poison_timer = self.claw_spark_timer = self.webbed_timer = 0.0
        # Phase 3 TaraGoliath Cocoon Suspension state
        self.cocoon_timer = 0.0; self.cocoon_max = 10.0; self.cocoon_tick_acc = 0.0
        self.cocoon_pos = (x, y); self.cocoon_wrap_prog = 0.0; self.cocoon_sway_t = 0.0
        self._slam_was_ready = True
        self.leap_state = None; self.leap_charge = 0.0
        self.leap_touch_start = self.leap_aim_pos = self.leap_start_pos = self.leap_end_pos = (x, y)
        self.leap_t = 0.0; self.leap_dur = 0.42
        self.max_hunger = self.hunger = 1800.0; self.auto_hunting = False; self.auto_hunt_target = None
        self.ambush_timer = self.heat = 0.0; self.max_heat = 100.0; self.is_magma, self.magma_timer = False, 0.0
        self.frenzy, self.frenzy_tier, self.frenzy_hold_timer = 0.0, 0, 0.0
        self.is_idle = self.is_burrowed = self.is_overdrive = self.is_feasting = self.feasting_gold = self.is_stinging = False
        self.idle_stand_ticks = self.idle_stretch_timer = self.tail_whip_timer = self.feast_timer = self.ambush_cooldown = self.slam_timer = 0.0
        self.feast_target = self.sting_target = (0,0); self.feast_bug_color = (240,234,224)
        self.feasting_boss = self.feasting_centipede = self.ambush_target = None
        self.sting_progress, self._sting_hit_done, self._feast_ticks_done = 0.0, False, set()
        self.breath_timer, self.breath_anim, self.segments, self.limbs = random.uniform(6.5,10), 0.0, [], []
        self.rebuild_skeleton(x, y)

    def hits_circle(self, cx, cy, hit_radius):
        """Full-body hitbox across HEAD + ENTIRE TORSO (segments 0..14), EXCLUDING the tail!"""
        n = min(15, len(self.segments))
        for idx in range(0, n, 2):
            s = self.segments[idx]
            if math.hypot(cx - s.x, cy - s.y) < hit_radius + s.radius: return True
        if n > 1:
            s = self.segments[n - 1]
            if math.hypot(cx - s.x, cy - s.y) < hit_radius + s.radius: return True
        return False

    def recalc_stats(self, add_hp_delta=False):
        old_max = self.max_hp
        self.max_hp = 100.0 + 15.0*bosses_defeated + (50.0 if self.is_crowned else 0.0)
        self.hunger_drain_mult = max(0.25, 1.0 - 0.10*bosses_defeated - (0.25 if self.is_crowned else 0.0))
        self.xp_mult = 1.0 + 0.05*bosses_defeated
        if add_hp_delta and self.max_hp > old_max: self.hp = min(self.max_hp, self.hp + (self.max_hp - old_max))

    def add_xp(self, pts):
        pts = max(0.0, float(pts)); self.total_xp += pts; self.evo_xp += pts
        while self.evo_xp >= 100.0:
            self.evo_xp -= 100.0
            if self.evo_level < 100: self.evolve_by(1)

    def gain_ant_xp(self): self.bugs_eaten += 1; self.add_xp(20.0 * self.xp_mult)
    def apply_royal_crown(self, refill=False):
        self.is_crowned = True; self.recalc_stats(False)
        if refill: self.hp = self.max_hp; self.hunger = self.max_hunger

    def dna_bonus(self, base): return int(math.ceil(base*(1.10 if self.is_crowned else 1.0)))
    def get_hitbox_bonus(self): return min(14.0, self.evo_level*0.14)
    def get_frenzy_tier(self): return 3 if self.frenzy>=90 else (2 if self.frenzy>=60 else (1 if self.frenzy>=25 else 0))
    def get_frenzy_mults(self):
        t = self.get_frenzy_tier()
        return {"tier":t,"label":("CALM","HUNT","FRENZY","APEX!")[t],"tag":("x1.0","x1.5","x2.0","x3.0")[t],
                "dna":(1.0,1.5,2.0,3.0)[t],"speed":(1.0,1.12,1.24,1.36)[t]*(1.05 if self.is_crowned else 1.0),
                "heat":(1.0,1.25,1.50,1.85)[t],"dmg":(1.0,1.15,1.30,1.50)[t],"heal":(1.0,1.15,1.30,1.50)[t]}

    def add_frenzy(self, amt):
        ot = self.get_frenzy_tier(); self.frenzy = min(100.0, self.frenzy+amt); self.frenzy_hold_timer = 2.2
        nt = self.get_frenzy_tier(); self.frenzy_tier = nt
        if nt > ot:
            h = self.segments[0]; col = ((244,196,86),(228,122,216),(248,224,92))[nt-1]
            spawn_float_text(h.x,h.y-42,("HUNT x1.5!","FRENZY x2.0!","APEX x3.0!")[nt-1],col,1.12,60)
            shockwaves.append([h.x,h.y,6,95+nt*25,col]); play_snd(snd_frenzy); haptic(85,180)

    def apply_webbed(self, dur=3.0):
        if self.is_magma or self.leap_state == "leaping" or self.cocoon_timer > 0 or mercy_timer > 0: return
        self.webbed_timer = max(self.webbed_timer, float(dur))
        play_snd(snd_webbed, 200); haptic(65, 150)
        h = self.segments[0]; emit_particles(h.x, h.y, (232, 232, 244), 10, 0.9)
        spawn_float_text(h.x, h.y - 34, "WEBBED!", (238, 238, 250), 0.96, 44)

    def start_cocoon(self, dur=10.0):
        if self.cocoon_timer > 0 or mercy_timer > 0: return
        if self.feasting_centipede is not None: self.feasting_centipede.captured_by_player = False; self.feasting_centipede = None
        self.is_feasting = self.is_stinging = self.is_burrowed = False; self.feasting_boss = None; self.leap_state = None
        self.webbed_timer = 0.0
        self.cocoon_timer = self.cocoon_max = float(dur)
        self.cocoon_tick_acc = 0.0; self.cocoon_wrap_prog = 0.0; self.cocoon_sway_t = 0.0
        h = self.segments[0]; self.cocoon_pos = (clamp_x(h.x, 48), clamp_y(h.y, 48))
        play_snd(snd_webbed); play_snd(snd_sp_hiss); add_shake(18); haptic(220, 240)
        spawn_float_text(h.x, h.y - 44, "WRAPPED IN SILK!", (248, 244, 252), 1.12, 68)

    def apply_poison(self):
        if mercy_timer > 0 or self.invulnerable_timer > 0 or self.leap_state == "leaping" or self.cocoon_timer > 0: return
        self.frenzy = 0.0; self.frenzy_tier = 0; self.frenzy_hold_timer = 0.0; self.poison_timer = 5.0
        self.take_damage(15.0, False, "CENTIPEDE"); play_snd(snd_poison)
        h = self.segments[0]; emit_particles(h.x, h.y, UI_VENOM, 16, 1.15)
        spawn_float_text(h.x, h.y - 36, "POISONED! -15 HP", UI_VENOM, 1.04, 56)

    def rebuild_skeleton(self, x, y):
        nn = 30+min(7,int(self.evo_level*0.07)); self.seg_len = 10+min(4,int(self.evo_level*0.04))
        old, ns, br, tr = getattr(self,'segments',[]), [], 16+min(14,self.evo_level*0.15), 15; tt = max(1,nn-tr)
        for i in range(nn):
            r = (math.sin((i/float(tr))*math.pi)*br+8) if i<tr else ((br*0.65)*(1-((i-tr)/float(tt-1) if tt>1 else 1)*0.65)+3.2)
            if i < len(old): ns.append(Segment(old[i].x,old[i].y,self.seg_len,r,old[i].angle))
            elif ns: p = ns[-1]; ns.append(Segment(p.x-math.cos(p.angle)*self.seg_len,p.y-math.sin(p.angle)*self.seg_len,self.seg_len,r,p.angle))
            else: ns.append(Segment(x,y,self.seg_len,r,0.0))
        self.num_segments, self.segments = nn, ns; e = self.evo_level
        self.limbs = [Limb(self,1,-1,52+min(22,e*0.22),56+min(24,e*0.24),84+min(32,e*0.32),True), Limb(self,1,1,52+min(22,e*0.22),56+min(24,e*0.24),84+min(32,e*0.32),True),
                      Limb(self,2,-1,40+min(12,e*0.13),44+min(13,e*0.14),70+min(18,e*0.19),False,True), Limb(self,2,1,40+min(12,e*0.13),44+min(13,e*0.14),70+min(18,e*0.19),False,True),
                      Limb(self,4,-1,36+min(11,e*0.12),40+min(12,e*0.14),62+min(16,e*0.17),False,True), Limb(self,4,1,36+min(11,e*0.12),40+min(12,e*0.14),62+min(16,e*0.17),False,True)]
        for si in (6,9,12,14): self.limbs.extend([Limb(self,si,-1,32+min(11,e*0.12),36+min(12,e*0.14),56+min(16,e*0.17)), Limb(self,si,1,32+min(11,e*0.12),36+min(12,e*0.14),56+min(16,e*0.17))])

    def add_heat(self, amt):
        if not self.is_magma:
            w_mul = 1.20 if weather.mode == "SAND" else 1.0  # +20% HEAT during SAND GUST!
            self.heat = min(self.max_heat, self.heat + amt * 0.75 * w_mul * self.get_frenzy_mults()["heat"])
            if self.heat >= self.max_heat:
                self.is_magma, self.magma_timer, self.heat = True, 600.0, self.max_heat
                self.webbed_timer = 0.0
                play_snd(snd_charge); add_shake(25); haptic(450,255); h = self.segments[0]
                shockwaves.append([h.x,h.y,0,320,(242,136,52)]); emit_magma_embers(h.x,h.y,28); spawn_float_text(h.x,h.y-36,"MELTDOWN!",(248,224,86),1.22,68)

    def start_burrow_leap(self, tx, ty):
        h = self.segments[0]; dist = math.hypot(tx - h.x, ty - h.y)
        self.leap_state = "leaping"; self.is_burrowed = False; self.is_idle = False; self.is_stinging = False
        self.leap_start_pos = (h.x, h.y); self.leap_end_pos = (clamp_x(tx, 28), clamp_y(ty, 28))
        self.leap_t = 0.0; self.leap_dur = max(0.32, min(0.54, 0.24 + dist / 1800.0))
        h.angle = math.atan2(ty - h.y, tx - h.x)
        play_snd(snd_leap); play_snd(snd_burrow); haptic(95, 210); add_shake(8)
        emit_particles(h.x, h.y, (132, 112, 88), 22, 1.5); shockwaves.append([h.x, h.y, 6.0, 95.0, (226, 62, 74)])

    def _finish_burrow_leap(self, bugs_list):
        global dna_collected, hitstop_timer, queen_cooldown_sec
        lx, ly = self.leap_end_pos; self.leap_state = None; self.leap_charge = 0.0
        self.segments[0].x, self.segments[0].y = lx, ly; hitstop_timer = 0.05
        play_snd(snd_slam); add_shake(24); haptic(260, 255)
        emit_particles(lx, ly, (146, 122, 94), 26, 1.55); emit_particles(lx, ly, (232, 62, 74), 16, 1.3)
        shockwaves.append([lx, ly, 8.0, 175.0, (232, 62, 74)])
        if len(ground_cracks) < 6: ground_cracks.append(GroundCrackEffect(lx, ly, 150, is_magma=self.is_magma, is_red=True))
        fm = self.get_frenzy_mults(); cs = 1.15 if self.is_crowned else 1.0; blast_r = 128.0
        for lb in list(ladybugs):
            if lb.alive and math.hypot(lb.x - lx, lb.y - ly) < blast_r + 42: lb.shatter_shell(); lb.consume(self)
        for cp in list(centipedes):
            if cp.alive and cp.visible_count > 0 and any(math.hypot(s["x"] - lx, s["y"] - ly) < blast_r + 24 for s in cp.segs[:cp.visible_count:2]):
                cp.kill_and_reward(self, via_leap=True)
        ants_hit = 0
        for b in bugs_list:
            if b.is_visible() and math.hypot(b.x - lx, b.y - ly) < blast_r:
                ants_hit += 1; spill_blood(b.x, b.y, b.blood_col, 10, 4.8)
                if random.random() < 0.20 or b.is_gold: dna_pickups.append(DNAPickup(b.x, b.y))
                self.add_frenzy(26.0 if b.is_gold else 10.0); fm2 = self.get_frenzy_mults()
                if b.is_gold:
                    self.bugs_eaten += 1; dg = self.dna_bonus(int(round(14*fm2["dna"])))
                    dna_collected = min(100, dna_collected + dg); self.hp = min(self.max_hp, self.hp + 35*fm2["heal"])
                    self.hunger = self.max_hunger; queen_cooldown_sec = 35.0; self.evolve_by(1)
                else:
                    dg = self.dna_bonus(int(round(3*fm2["dna"])))
                    dna_collected = min(100, dna_collected + dg); self.hp = min(self.max_hp, self.hp + 8*fm2["heal"])
                    self.hunger = min(self.max_hunger, self.hunger + 300); self.gain_ant_xp()
                self.add_heat(8); b.respawn(get_day_blend(play_time_ms) < 0.35)
        if ants_hit > 0: spawn_float_text(lx, ly - 32, f"CRUSHED x{ants_hit}!", (244, 98, 108), 1.02, 46)
        if active_boss and active_boss.state in ("active", "walk", "idle", "crouch", "eat"):
            boss_r = blast_r + (74 if (getattr(active_boss,"is_golden_queen",False) or getattr(active_boss,"is_taragoliath",False)) else 50*active_boss.scale)
            if math.hypot(active_boss.x - lx, active_boss.y - ly) < boss_r:
                self.add_frenzy(14.0); self.add_heat(18); active_boss.take_leap_hit(self.is_magma, fm["dmg"]*cs)

    def trigger_slam(self, bugs_list):
        global dna_collected, slams_used, taragoliath_summon_timer
        if mercy_timer > 0 or self.slam_cooldown > 0 or self.leap_state is not None or self.cocoon_timer > 0: return
        head = self.segments[0]
        if dna_collected < SLAM_COST:
            self.dna_fail_timer = 30.0; spawn_float_text(head.x,head.y-28,"NO DNA!",(242,102,102),0.9,40); play_snd(snd_catch); haptic(40,90); return
        dna_collected -= SLAM_COST; slams_used += 1; self.slam_timer, self.slam_cooldown = 25.0, 1.5
        # SLAM breaks free of silk web trap early!
        if self.webbed_timer > 0:
            self.webbed_timer = 0.0; emit_particles(head.x, head.y, (238, 238, 250), 14, 1.1)
            spawn_float_text(head.x, head.y - 44, "BROKE FREE!", (238, 238, 250), 0.90, 38)
        fm, cs = self.get_frenzy_mults(), (1.15 if self.is_crowned else 1.0)
        play_snd(snd_slam); haptic(220); add_shake(24 if self.is_magma else 20)
        ix, iy = clamp_x(head.x+math.cos(head.angle)*60), clamp_y(head.y+math.sin(head.angle)*60)
        if len(ground_cracks) < 6: ground_cracks.append(GroundCrackEffect(ix,iy,int(155*cs),self.is_magma,self.is_crowned))
        if self.is_crowned: emit_particles(ix,iy,UI_GOLD,12,1.1)
        spawn_float_text(ix,iy-16,"SLAM!",UI_GOLD if (self.is_magma or self.is_crowned) else (138,236,158),1.05,42)
        self.add_heat(15); emit_alarm(ix,iy)
        # Clear nearby ground silk traps on slam!
        silk_traps[:] = [st for st in silk_traps if math.hypot(st.x - ix, st.y - iy) > 150]
        # SECRET TARAGOLIATH SUMMON: Teaser spider in corner + NIGHT + RAIN + SLAM!
        if (teaser_spider is not None and teaser_spider.state == "hidden" and not taragoliath_defeated
                and active_boss is None and taragoliath_summon_timer <= 0
                and get_day_blend(play_time_ms) < 0.35 and weather.mode == "RAIN"):
            taragoliath_summon_timer = 2.1
            play_snd(snd_sp_hiss); add_shake(16); haptic(200, 220)
            shockwaves.append([teaser_spider.cx, teaser_spider.cy, 8.0, 220.0, (224, 52, 64)])
        for h in anthills:
            if h.active and math.hypot(h.x-ix, h.y-iy)<115:
                h.take_damage(2)
                if h.theme["species"] in ("red","orange"):
                    for b in bugs_list:
                        if b.p["agresivan"] and b.is_visible() and math.hypot(b.x-h.x, b.y-h.y)<240: b.enrage_timer = 300.0
                    spawn_float_text(h.x,h.y-26,"SOLDIERS!",(244,118,74),0.84,46)
        sr = (260 if self.is_magma else 240)*cs
        for lb in ladybugs:
            if lb.alive and lb.armor_hp > 0 and math.hypot(lb.x - ix, lb.y - iy) < sr + 24: lb.hit_by_slam(self.is_magma)
        for cp in centipedes:
            if cp.alive and not cp.captured_by_player and cp.emerge_tremble <= 0 and math.hypot(cp.x - ix, cp.y - iy) < sr + 24: cp.trigger_slam_bolt(ix, iy)
        for b in bugs_list:
            if not b.is_visible(): continue
            d = math.hypot(b.x-ix, b.y-iy)
            if d < sr:
                b.paralyzed_timer = 200.0; pa, ps = math.atan2(iy-b.y, ix-b.x), (1-d/sr)*16
                b.vx += math.cos(pa)*ps; b.vy += math.sin(pa)*ps
                if self.is_magma and d<120: emit_magma_embers(b.x,b.y,3)
        if active_boss and active_boss.state in ("active","walk","idle","crouch","eat") and math.hypot(active_boss.x-ix, active_boss.y-iy)<260*cs:
            self.add_frenzy(7.0); active_boss.take_slam_hit(self.is_magma, fm["dmg"]*cs)

    def trigger_feast(self, bx, by, bc, is_gold=False):
        global dna_collected, queen_cooldown_sec
        if self.is_feasting or mercy_timer>0 or self.leap_state is not None or self.cocoon_timer > 0: return
        if self.is_burrowed: self.unburrow()
        fm = self.get_frenzy_mults(); self.auto_hunt_target = None
        self.is_feasting, self.feasting_boss, self.feasting_centipede, self.feast_timer = True, None, None, max(20.0,35.0/fm["speed"])
        self._feast_ticks_done, self.feast_target, self.feast_bug_color, self.feasting_gold = set(), (clamp_x(bx),clamp_y(by)), bc, is_gold
        self.add_frenzy(26.0 if is_gold else 12.0); fm = self.get_frenzy_mults()
        dg = self.dna_bonus(int(round((14 if is_gold else 3)*fm["dna"]))); self.add_heat(35 if is_gold else 8)
        dna_collected = min(100, dna_collected+dg); self.hp = min(self.max_hp, self.hp+(35.0 if is_gold else 10.0)*fm["heal"])
        if is_gold: queen_cooldown_sec = 35.0; spawn_float_text(bx,by-26,f"+{dg} GOLDEN DNA",UI_GOLD,1.06,62)
        else: spawn_float_text(bx,by-18,f"+{dg} DNA"+(f" ({fm['tag']})" if fm["tier"]>0 else ""),(116,232,144),0.86+fm["tier"]*0.05)
        play_snd(snd_catch); haptic(50,180); spill_blood(bx,by,bc,14,5.2); emit_alarm(bx,by)

    def trigger_centipede_feast(self, cp):
        if self.is_feasting or mercy_timer > 0 or self.leap_state is not None or self.cocoon_timer > 0: return
        if self.is_burrowed: self.unburrow()
        cp.captured_by_player = True; cp.release_eaten_ant(); cp.coil_timer = 0.0
        self.auto_hunt_target = None; self.is_feasting = True; self.feasting_boss = None; self.feasting_centipede = cp
        self.feast_timer = 44.0; self._feast_ticks_done = set()
        self.feast_target = (clamp_x(cp.x), clamp_y(cp.y)); self.feast_bug_color = cp.pal["main"]; self.feasting_gold = False
        play_snd(snd_catch); haptic(80, 200); add_shake(10); spill_blood(cp.x, cp.y, cp.pal["main"], 12, 5.4)

    def trigger_boss_feast(self, boss):
        global dna_collected
        if self.is_burrowed: self.unburrow()
        self.leap_state = None; self.cocoon_timer = 0.0; self.webbed_timer = 0.0
        self.is_feasting, self.feasting_boss, self.feasting_centipede, self.feast_timer, self.auto_hunt_target = True, boss, None, 150.0, None
        self._feast_ticks_done, self.feast_target, self.feast_bug_color, self.feasting_gold = set(), (clamp_x(boss.x),clamp_y(boss.y)), boss.spec["c_main"], False
        self.hp = min(self.max_hp, self.hp+40); self.add_frenzy(30); self.add_heat(50); dna_collected = 100
        lbl = "TARAGOLIATH SLAIN!" if getattr(boss,"is_taragoliath",False) else ("GOLDEN QUEEN SLAIN!" if getattr(boss,"is_golden_queen",False) else "BOSS DEFEATED!")
        spawn_float_text(boss.x, boss.y-(152 if getattr(boss,"is_golden_queen",False) else 56), lbl, boss.spec["c_main"], 1.2, 76)
        play_snd(snd_sp_death if getattr(boss,"is_taragoliath",False) else snd_catch); add_shake(22); haptic(280); spill_blood(boss.x,boss.y,boss.spec["c_main"],24,6.8)

    def trigger_sting(self, tx, ty):
        self.is_stinging, self.sting_progress, self.sting_target, self._sting_hit_done = True, 0.0, (clamp_x(tx),clamp_y(ty)), False

    def take_damage(self, amount, from_boss=False, killer_name="", bypass_invuln=False):
        global game_state, last_death_stats
        if mercy_timer > 0 or self.leap_state == "leaping": return
        if god_mode:
            h = self.segments[0]; emit_particles(h.x, h.y, UI_GOLD, 4, 0.6); return
        if not bypass_invuln and self.invulnerable_timer > 0: return
        self.hp = max(0.0, self.hp - amount)
        if not bypass_invuln: self.invulnerable_timer = 44.0 if from_boss else 28.0
        self.add_heat(10 if from_boss else 3); add_shake(15 if from_boss else 6); haptic(170 if from_boss else 55, 245 if from_boss else 140); play_snd(snd_hurt)
        h = self.segments[0]; spill_blood(h.x,h.y,(218,66,74),10 if from_boss else 5)
        if self.hp <= 0:
            if self.feasting_centipede is not None: self.feasting_centipede.captured_by_player = False; self.feasting_centipede = None
            if from_boss and active_boss is not None and getattr(active_boss,"is_golden_queen",False): start_queen_mercy()
            elif from_boss:
                last_death_stats = {"lvl":self.evo_level,"bugs":self.bugs_eaten,"hills":sum(1 for x in anthills if x.active),"boss":killer_name or (active_boss.spec["name"] if active_boss else "BOSS")}
                delete_save_file(); game_state = "GAME_OVER"; add_shake(28); haptic(500,255)
            else:
                self.hp, self.hunger, self.heat, self.is_magma, self.invulnerable_timer = self.max_hp*0.55, self.max_hunger*0.55, 0.0, False, 180.0
                self.poison_timer = self.webbed_timer = self.cocoon_timer = 0.0
                self.evo_level, self.bugs_eaten = max(1,self.evo_level-3), max(0,self.bugs_eaten-2)
                self.is_feasting = self.is_stinging = self.is_burrowed = False; self.feasting_boss = self.feasting_centipede = self.auto_hunt_target = None; self.leap_state = None
                spawn_float_text(h.x,h.y-36,"RECOVERY -3 LVL",(242,128,102),1.02,68); self.rebuild_skeleton(h.x,h.y)

    def unburrow(self):
        if self.is_burrowed:
            self.is_burrowed = False; self.leap_state = None; self.leap_charge = 0.0
            h = self.segments[0]; play_snd(snd_burrow); emit_particles(h.x,h.y,(132,112,88),18,1.4); add_shake(12); haptic(100,200)

    def evolve_by(self, count=1):
        global flash_alpha, flash_color, autosave_needed
        actual = min(count, 100-self.evo_level)
        if actual <= 0: return
        self.evo_level += actual; autosave_needed = True; h = self.segments[0]; self.rebuild_skeleton(h.x,h.y)
        flash_alpha, flash_color = 165.0, UI_GOLD if (self.feasting_gold or actual>1) else (238,232,220)
        shockwaves.append([h.x,h.y,0,190+min(300,self.evo_level*5),flash_color])
        spawn_float_text(h.x,h.y-40,f"EVO +{actual}!",UI_GOLD,1.15 if actual>1 else 1.0,64); add_shake(26); play_snd(snd_evolve); haptic(350,255)

    def update(self, tx, ty, user_touching, bugs_list, dt60=1.0):
        global active_boss, queen_cooldown_sec, autosave_needed, dna_collected, queen_defeated, taragoliath_defeated, bosses_defeated, flash_alpha, flash_color, teaser_spawn_delay
        if mercy_timer > 0: return
        dt_sec, fm = dt60/60.0, self.get_frenzy_mults()
        self.pulse_phase = (self.pulse_phase+0.40*fm["speed"]*dt60)%(self.num_segments+6)
        head, tip = self.segments[0], self.segments[-1]
        if self.slam_cooldown > 0: self.slam_cooldown = max(0.0, self.slam_cooldown-dt_sec)
        if self.claw_spark_timer > 0: self.claw_spark_timer = max(0.0, self.claw_spark_timer-dt60)
        if self.webbed_timer > 0: self.webbed_timer = max(0.0, self.webbed_timer - dt_sec)
        now_ready = (self.slam_cooldown <= 0 and dna_collected >= SLAM_COST)
        if now_ready and not self._slam_was_ready: self.claw_spark_timer = 16.0; play_snd(snd_spark, 200)
        self._slam_was_ready = now_ready
        if self.poison_timer > 0:
            self.poison_timer = max(0.0, self.poison_timer - dt_sec)
            if random.random() < 0.38 * dt60:
                rs = random.choice(self.segments[:16])
                emit_particles(rs.x+random.uniform(-10,10), rs.y+random.uniform(-10,10), random.choice((UI_VENOM,(146,252,112),(56,174,72))), 1, 0.45)

        for attr in ("invulnerable_timer","boss_hit_cooldown","dna_fail_timer"):
            v = getattr(self, attr)
            if v > 0: setattr(self, attr, max(0.0, v-dt60))

        # Phase 3 TaraGoliath Cocoon Suspension: hanging overhead 10s, losing -10 HP/s!
        if self.cocoon_timer > 0:
            self.cocoon_timer = max(0.0, self.cocoon_timer - dt_sec)
            self.cocoon_wrap_prog = min(1.0, self.cocoon_wrap_prog + dt_sec * 1.35)
            self.cocoon_sway_t += dt_sec
            self.cocoon_tick_acc += dt_sec
            if self.cocoon_tick_acc >= 1.0:
                self.cocoon_tick_acc -= 1.0
                self.take_damage(10.0, True, "TARAGOLIATH", bypass_invuln=True)
                spawn_float_text(self.cocoon_pos[0], self.cocoon_pos[1] - 96, "-10 SILK!", (248, 128, 138), 0.90, 34)
            if self.cocoon_timer <= 0:
                play_snd(snd_crack); add_shake(14); emit_particles(self.cocoon_pos[0], self.cocoon_pos[1], (242, 240, 250), 22, 1.35)
                spawn_float_text(self.cocoon_pos[0], self.cocoon_pos[1] - 42, "ESCAPED!", UI_GOLD, 1.04, 48)
                self.invulnerable_timer = 50.0
            return

        if self.leap_state == "charging":
            self.leap_charge = min(1.0, self.leap_charge + dt_sec / 1.0)
            if self.leap_charge >= 1.0:
                self.leap_state = "aiming"; haptic(48, 175); play_snd(snd_spark, 120)
                self._set_leap_aim(*pygame.mouse.get_pos())
            return
        if self.leap_state == "aiming": return
        if self.leap_state == "leaping":
            self.leap_t += dt_sec / max(0.1, self.leap_dur); t = min(1.0, self.leap_t); ez = t*(2.0 - t)
            nx, ny = lerp(self.leap_start_pos[0], self.leap_end_pos[0], ez), lerp(self.leap_start_pos[1], self.leap_end_pos[1], ez)
            head.angle = math.atan2(self.leap_end_pos[1] - self.leap_start_pos[1], self.leap_end_pos[0] - self.leap_start_pos[0])
            head.x, head.y = clamp_x(nx, 25), clamp_y(ny, 25)
            for i in range(1, len(self.segments)): self.segments[i].follow(self.segments[i-1].x, self.segments[i-1].y)
            for limb in self.limbs: limb.update(dt60)
            if self.leap_t >= 1.0: self._finish_burrow_leap(bugs_list)
            return

        if self.frenzy_hold_timer > 0: self.frenzy_hold_timer = max(0.0, self.frenzy_hold_timer-dt_sec)
        elif self.frenzy > 0 and not self.is_feasting: self.frenzy = max(0.0, self.frenzy-(3.0,4.2,5.6,7.2)[fm["tier"]]*dt_sec); self.frenzy_tier = self.get_frenzy_tier()
        hpct = self.hunger/self.max_hunger
        if hpct>0.65 and self.hp<self.max_hp: self.hp = min(self.max_hp, self.hp+(2.5/60)*(1.15 if self.is_crowned else 1.0)*dt60)
        if self.is_magma:
            self.magma_timer -= dt60; self.heat = max(0.0,(self.magma_timer/600)*self.max_heat)
            if self.magma_timer<=0: self.is_magma, self.heat = False, 0.0
            if random.random()<0.25*dt60: rs = random.choice(self.segments[:16]); emit_magma_embers(rs.x,rs.y,1)
            for b in bugs_list:
                if b.is_visible() and math.hypot(b.x-head.x,b.y-head.y)<65 and random.random()<0.16*dt60: emit_magma_embers(b.x,b.y,1); b.paralyzed_timer = max(b.paralyzed_timer,60)
        else: self.heat = max(0.0, self.heat-0.05*dt60)
        self.breath_anim += 0.045*dt60; self.breath_timer -= dt_sec
        if self.breath_timer <= 0:
            self.breath_timer = random.uniform(7.5,11.5)
            if not self.is_feasting: play_snd(snd_breath)
        tx, ty = clamp_x(tx,35), clamp_y(ty,35); self.hunger = max(0.0, self.hunger-dt60*self.hunger_drain_mult); self.is_overdrive = hpct < 0.50
        if hpct<=0.05: self.auto_hunting = True
        elif hpct>=0.40: self.auto_hunting = False; self.auto_hunt_target = None
        if user_touching: self.ambush_timer = 0.0
        elif self.ambush_timer>0: self.ambush_timer = max(0.0, self.ambush_timer-dt60)
        dist_t = math.hypot(tx-head.x, ty-head.y)
        self.is_idle = ((dist_t<25 or (self.ambush_timer>0 and not user_touching)) and not self.is_feasting and not self.auto_hunting)
        if self.is_idle:
            self.idle_stand_ticks += dt60
            if self.idle_stand_ticks>180 and random.random()<0.005*dt60 and self.idle_stretch_timer<=0: self.idle_stretch_timer, self.tail_whip_timer = 60.0, 45.0
        else: self.idle_stand_ticks = 0.0
        for attr in ("idle_stretch_timer","tail_whip_timer","slam_timer"):
            v = getattr(self, attr)
            if v > 0: setattr(self, attr, max(0.0, v-dt60))
        if self.is_idle and not user_touching and hpct>0.45 and self.webbed_timer<=0:
            if not self.is_burrowed and random.random()<0.012*dt60:
                self.is_burrowed = True; play_snd(snd_burrow); emit_particles(head.x,head.y,(118,98,78),14); haptic(60,120); spawn_float_text(head.x,head.y-26,"AMBUSH",(232,208,162),0.82,40)
        elif (hpct<=0.45 or self.auto_hunting) and self.is_burrowed and not self.is_stinging: self.unburrow()
        if self.is_burrowed and not self.is_stinging and not self.is_feasting:
            self.ambush_cooldown += dt60
            if self.ambush_cooldown >= 20:
                self.ambush_cooldown = 0.0; cands = [b for b in bugs_list if b.is_visible() and math.hypot(b.x-tip.x,b.y-tip.y)<225]
                if active_boss and active_boss.state in ("active","walk","idle","crouch") and math.hypot(active_boss.x-tip.x,active_boss.y-tip.y)<225: cands.append(active_boss)
                if cands and random.random()<0.30: tgt = random.choice(cands); self.trigger_sting(tgt.x,tgt.y); self.ambush_target = tgt; spawn_float_text(tip.x,tip.y-20,"AMBUSH!",(242,118,126),0.9,34)
        if self.is_feasting:
            self.feast_timer -= dt60
            head.x += (self.feast_target[0]-head.x)*damp(0.25,dt60)+random.uniform(-2,2); head.y += (self.feast_target[1]-head.y)*damp(0.25,dt60)+random.uniform(-2,2)
            if math.hypot(self.feast_target[0]-head.x,self.feast_target[1]-head.y)>1: head.angle += norm_angle(math.atan2(self.feast_target[1]-head.y,self.feast_target[0]-head.x)-head.angle)*damp(0.35,dt60)
            if self.feasting_boss:
                for mk in (115,70,25):
                    if self.feast_timer<=mk and mk not in self._feast_ticks_done: self._feast_ticks_done.add(mk); play_snd(snd_tear); add_shake(15); haptic(180); spill_blood(self.feast_target[0],self.feast_target[1],self.feasting_boss.spec["c_main"],12)
                if self.feast_timer <= 0:
                    was_gq = getattr(self.feasting_boss,"is_golden_queen",False)
                    was_tg = getattr(self.feasting_boss,"is_taragoliath",False)
                    self.is_feasting, self.feasting_boss, active_boss, self.hunger = False, None, None, self.max_hunger
                    if was_tg:
                        taragoliath_defeated = True; dna_collected = 100; flash_alpha, flash_color = 220.0, UI_GOLD
                        self.hp = self.max_hp; shockwaves.append([head.x,head.y,8,380,UI_GOLD]); emit_particles(head.x,head.y,UI_GOLD,38,1.6)
                        play_snd(snd_queen); play_snd(snd_evolve); add_shake(30); haptic(480,255)
                        spawn_float_text(head.x,head.y-50,"APEX OVERLORD!",UI_GOLD,1.24,95)
                    elif was_gq:
                        queen_defeated = True; teaser_spawn_delay = 3.5  # Little Goliath Teaser Spider descends after Queen!
                        self.apply_royal_crown(True); dna_collected = 100; flash_alpha, flash_color = 210.0, UI_GOLD
                        shockwaves.append([head.x,head.y,6,360,UI_GOLD]); emit_particles(head.x,head.y,UI_GOLD,36,1.5)
                        play_snd(snd_queen); play_snd(snd_evolve); add_shake(28); haptic(450,255)
                        spawn_float_text(head.x,head.y-52,"CROWNED! +50 MAX HP",UI_GOLD,1.18,95); spawn_float_text(head.x,head.y-24,"+5% SPD · -25% HUNGER",(248,232,148),0.92,95)
                    else:
                        bosses_defeated = min(5, bosses_defeated+1); self.recalc_stats(True); self.evolve_by(5)
                        spawn_float_text(head.x,head.y-68,"+15 HP · -10% HUNGER · +5% XP",(152,238,168),0.92,85)
                    save_game(False); autosave_needed = True; self.ambush_timer = 0.0 if user_touching else 180.0
            elif self.feasting_centipede is not None:
                for mk, is_t in ((34,True),(26,False),(18,True),(10,False)):
                    if self.feast_timer<=mk and mk not in self._feast_ticks_done:
                        self._feast_ticks_done.add(mk)
                        if is_t: play_snd(snd_tear); add_shake(6); haptic(55,170); spill_blood(self.feast_target[0],self.feast_target[1],self.feast_bug_color,8,5.0)
                        else: play_snd(snd_chew); haptic(35,120)
                if self.feast_timer <= 0:
                    cp_ref = self.feasting_centipede; self.is_feasting = False; self.feasting_centipede = None
                    if cp_ref.alive: cp_ref.kill_and_reward(self, via_leap=False)
                    self.ambush_timer, self.pulse_phase = (0.0 if user_touching else 180.0), 0.0
            else:
                for mk, is_t in ((24,True),(19,False),(12,True),(7,False)):
                    if self.feast_timer<=mk and mk not in self._feast_ticks_done:
                        self._feast_ticks_done.add(mk)
                        if is_t: play_snd(snd_tear); haptic(35,140); spill_blood(self.feast_target[0],self.feast_target[1],self.feast_bug_color,6)
                        else: play_snd(snd_chew); haptic(25,100)
                if self.feast_timer <= 0:
                    self.is_feasting = False
                    if self.feasting_gold: self.bugs_eaten += 1; self.hunger = self.max_hunger; self.evolve_by(1)
                    else: self.hunger = min(self.max_hunger, self.hunger+self.max_hunger/3); self.gain_ant_xp()
                    self.ambush_timer, self.pulse_phase, self.feasting_gold = (0.0 if user_touching else 180.0), 0.0, False
        elif not self.is_idle and not self.is_burrowed and self.webbed_timer <= 0:
            psn_spd = 0.55 if self.poison_timer > 0 else 1.0
            sm = 0.92 * fm["speed"] * psn_spd
            spd = ((0.22 if (dist_t<120 and not user_touching) else 0.13) if self.is_magma else ((0.20 if (dist_t<120 and not user_touching) else 0.12) if self.is_overdrive else (0.17 if (dist_t<120 and not user_touching) else 0.09)))*sm
            mdx, mdy = (tx-head.x)*spd, (ty-head.y)*spd; head.x += mdx*dt60; head.y += mdy*dt60
            if math.hypot(mdx,mdy)>0.45: head.angle = norm_angle(head.angle+norm_angle(math.atan2(mdy,mdx)-head.angle)*damp(0.22 if self.auto_hunting else (0.26 if (self.is_magma or self.is_overdrive) else 0.20),dt60))
        head.x, head.y = clamp_x(head.x,25), clamp_y(head.y,25)
        if self.is_stinging:
            if self.sting_progress==0: play_snd(snd_sting)
            self.sting_progress += 0.07*dt60
            if not self._sting_hit_done and self.sting_progress>=0.44:
                self._sting_hit_done = True; add_shake(10); haptic(160,255); emit_particles(self.sting_target[0],self.sting_target[1],(242,136,52) if self.is_magma else (228,68,84),12)
                if self.ambush_target:
                    play_snd(snd_tear); self.add_heat(20 if self.is_magma else 12)
                    if self.ambush_target==active_boss: self.add_frenzy(6.0); active_boss.take_stinger_hit(int(round((16 if self.is_magma else 12)*fm["dmg"])))
                    elif hasattr(self.ambush_target,'blood_col') and self.ambush_target.is_visible():
                        spill_blood(self.ambush_target.x,self.ambush_target.y,self.ambush_target.blood_col,14)
                        if random.random()<0.16 or self.ambush_target.is_gold: dna_pickups.append(DNAPickup(self.ambush_target.x,self.ambush_target.y))
                        self.add_frenzy(26.0 if self.ambush_target.is_gold else 12.0); fm2 = self.get_frenzy_mults()
                        if self.ambush_target.is_gold:
                            self.bugs_eaten += 1; dg = self.dna_bonus(int(round(14*fm2["dna"]))); dna_collected = min(100,dna_collected+dg)
                            self.hp, self.hunger, queen_cooldown_sec = min(self.max_hp,self.hp+35*fm2["heal"]), self.max_hunger, 35.0
                            spawn_float_text(self.ambush_target.x,self.ambush_target.y-24,f"+{dg} GOLDEN DNA",UI_GOLD,1.02); self.evolve_by(1)
                        else:
                            dg = self.dna_bonus(int(round(3*fm2["dna"]))); dna_collected = min(100,dna_collected+dg)
                            self.hp, self.hunger = min(self.max_hp,self.hp+10*fm2["heal"]), min(self.max_hunger,self.hunger+350)
                            spawn_float_text(self.ambush_target.x,self.ambush_target.y-18,f"+{dg} DNA",(116,232,144),0.86); self.gain_ant_xp()
                        self.ambush_target.respawn()
                    self.ambush_target = None
            if self.sting_progress>=1: self.is_stinging, self.sting_progress = False, 0.0
        tr = 15
        for i in range(1, len(self.segments)): self.segments[i].follow(self.segments[i-1].x, self.segments[i-1].y)
        if self.tail_whip_timer>0:
            wa = math.sin((self.tail_whip_timer/45)*math.pi*3)*18
            for k in range(tr, len(self.segments)): self.segments[k].x += math.cos(self.segments[k].angle+1.5708)*wa*dt60*0.5
        if self.is_stinging:
            sw, tt, rs = math.sin(min(1,self.sting_progress)*math.pi), len(self.segments)-tr, self.segments[tr]
            for idx in range(tr, len(self.segments)):
                rel = (idx-tr)/float(tt); cs = self.segments[idx]
                cs.x += ((1-rel)*rs.x+rel*self.sting_target[0]-cs.x)*(0.65*sw); cs.y += ((1-rel)*rs.y+rel*self.sting_target[1]-math.sin(rel*math.pi)*110*sw-cs.y)*(0.65*sw)
        for limb in self.limbs: limb.update(dt60)

    def _set_leap_aim(self, mx, my):
        h = self.segments[0]; dx, dy = mx - h.x, my - h.y; d = math.hypot(dx, dy)
        if d > 720.0: mx, my = h.x + dx/d * 720.0, h.y + dy/d * 720.0
        self.leap_aim_pos = (clamp_x(mx, 28), clamp_y(my, 28))

    def draw_leap_aim_low(self, surf):
        h = self.segments[0]; hp_l = _pt(h.x, h.y)
        if self.leap_state == "charging":
            rad = _lr(24); pygame.draw.circle(surf, (84, 24, 30), hp_l, rad, 1)
            pts = [(int(hp_l[0]+math.cos(-1.5708+6.2832*i/20.0)*rad), int(hp_l[1]+math.sin(-1.5708+6.2832*i/20.0)*rad)) for i in range(max(1,int(20*self.leap_charge))+1)]
            if len(pts) >= 2: pygame.draw.lines(surf, (238, 62, 74), False, pts, 2)
            pygame.draw.circle(surf, (248, 128, 134), hp_l, max(1, int(3*self.leap_charge)))
        elif self.leap_state == "aiming":
            ax, ay = self.leap_aim_pos; dist = math.hypot(ax-h.x, ay-h.y); dots = max(6, int(dist/26))
            for i in range(1, dots):
                t = i/float(dots); dp = _pt(lerp(h.x, ax, t), lerp(h.y, ay, t) - math.sin(t*math.pi)*min(96.0, dist*0.28))
                pygame.draw.rect(surf, (244,72,82) if i%2==0 else (176,38,48), (dp[0]-1, dp[1]-1, 2, 2))
            ap_l = _pt(ax, ay); cr = _lr(14); pulse = 1.0 + 0.06*math.sin(pygame.time.get_ticks()*0.015)
            pygame.draw.circle(surf, (156,34,44), ap_l, _lr(124), 1); pygame.draw.circle(surf, (242,66,76), ap_l, max(4,int(_lr(24)*pulse)), 1)
            pygame.draw.line(surf, (248,108,114), (ap_l[0]-cr,ap_l[1]), (ap_l[0]+cr,ap_l[1]), 1)
            pygame.draw.line(surf, (248,108,114), (ap_l[0],ap_l[1]-cr), (ap_l[0],ap_l[1]+cr), 1)

    def draw_cocoon_low(self, surf):
        """16-bit silk cocoon dangling from viewer's ceiling overhead for 10 seconds!"""
        cx, cy = self.cocoon_pos
        sway_x = math.sin(self.cocoon_sway_t * 2.6) * 14.0
        sway_y = math.cos(self.cocoon_sway_t * 1.9) * 6.0
        # Detached shadow on the sand directly below the hanging cocoon!
        sp_sh = _pt(cx + sway_x*0.35, cy + 12)
        pygame.draw.ellipse(surf, C_GROUND_SHADOW, (sp_sh[0]-_lr(24), sp_sh[1]-_lr(12), _lr(48), _lr(24)))
        # Cocoon lifted overhead toward camera
        ox, oy = cx + sway_x, cy + sway_y - 96.0 * self.cocoon_wrap_prog
        op = _pt(ox, oy)
        # Foreshortened hanging silk thread rising toward viewer
        top_p = _pt(cx, max(MIN_Y + 4, cy - 165.0))
        pygame.draw.line(surf, (226, 224, 240), top_p, op, 1)
        # Wrapped silk cocoon oval with cross-hatched wrapping bands!
        rw, rh = _lr(22), _lr(32)
        pygame.draw.ellipse(surf, (132, 126, 148), (op[0]-rw-1, op[1]-rh-1, (rw+1)*2, (rh+1)*2))
        pygame.draw.ellipse(surf, (218, 214, 228), (op[0]-rw, op[1]-rh, rw*2, rh*2))
        pygame.draw.ellipse(surf, (248, 246, 254), (op[0]-rw//2, op[1]-rh+2, max(2,rw), max(2,int(rh*0.65))))
        for k in (-12, -5, 2, 9, 16):
            yy = op[1] + int(k * _SI * 1.5)
            pygame.draw.line(surf, (164, 158, 178), (op[0]-rw+2, yy-2), (op[0]+rw-2, yy+2), 1)
            pygame.draw.line(surf, (244, 242, 252), (op[0]-rw+2, yy+2), (op[0]+rw-2, yy-2), 1)
        # Small countdown arc/bar right above cocoon
        bw = _lr(52); bx, by = op[0] - bw//2, op[1] - rh - 7
        pygame.draw.rect(surf, (28, 20, 26), (bx, by, bw, 3))
        pygame.draw.rect(surf, (238, 68, 78), (bx+1, by+1, max(1, int((bw-2)*(self.cocoon_timer/self.cocoon_max))), 1))

    def draw_low(self, surf, skip_shadow=False):
        if self.cocoon_timer > 0 and not skip_shadow:
            self.draw_cocoon_low(surf); return
        head, tip, tr = self.segments[0], self.segments[-1], 15
        if self.leap_state == "leaping" and not skip_shadow:
            z = math.sin(self.leap_t*math.pi); sh_scale = max(0.58, 1.0 - 0.34*z)
            for idx in range(0, tr, 2):
                s = self.segments[idx]; sp = _pt(s.x, s.y); rx, ry = max(2,_lr(s.radius*1.15*sh_scale)), max(1,_lr(s.radius*0.65*sh_scale))
                pygame.draw.ellipse(surf, C_GROUND_SHADOW, (sp[0]-rx, sp[1]-ry, rx*2, ry*2))
            low_leap_surf.fill((1, 0, 1)); self.draw_low(low_leap_surf, skip_shadow=True)
            xs = [int(s.x*_SI) for s in self.segments] + [int(l.foot_x*_SI) for l in self.limbs]
            ys = [int(s.y*_SI) for s in self.segments] + [int(l.foot_y*_SI) for l in self.limbs]
            x0, x1, y0, y1 = max(0,min(xs)-22), min(PW,max(xs)+22), max(0,min(ys)-22), min(PH,max(ys)+22)
            bw, bh = max(2, x1-x0), max(2, y1-y0); sc = 1.0 + 0.36*z; nw, nh = max(2,int(bw*sc)), max(2,int(bh*sc))
            spr = pygame.transform.scale(low_leap_surf.subsurface((x0, y0, bw, bh)), (nw, nh)); spr.set_colorkey((1, 0, 1))
            surf.blit(spr, ((x0+x1)//2 - nw//2, (y0+y1)//2 - nh//2 - int(108*z*_SI))); return

        poisoned = (self.poison_timer > 0 and not self.is_magma and mercy_timer <= 0)
        gold = (self.is_crowned and not self.is_magma and not self.is_overdrive and not poisoned and mercy_timer<=0)
        pal = DOWNED_PAL if mercy_timer>0 else (MAGMA_PAL if self.is_magma else (POISON_PAL if poisoned else (OD_PAL if self.is_overdrive else NORM_PAL)))
        rim_tint, b_col = get_border_rim_tint(head.x, head.y), get_border_tuple()
        if not skip_shadow:
            if not self.is_burrowed:
                for idx in range(1, tr, 2):
                    s = self.segments[idx]; sp = _pt(s.x, s.y)
                    pygame.draw.ellipse(surf, C_GROUND_SHADOW, (sp[0]-_lr(s.radius*1.1)+1, sp[1]-_lr(s.radius*0.6)+1, _lr(s.radius*2.2), _lr(s.radius*1.2)))
                nt = len(self.segments)-tr
                for ti in range(tr, len(self.segments)):
                    s = self.segments[ti]; ha = math.sin(((ti-tr)/float(nt))*math.pi)*22; shr = _lr(s.radius*(1.1-ha*0.015))
                    sp = _pt(s.x+5+ha*0.45, s.y+7+ha*0.65); pygame.draw.ellipse(surf, C_GROUND_SHADOW, (sp[0]-shr, sp[1]-shr//2, shr*2, max(1,shr)))
            else:
                hp = _pt(head.x, head.y); pygame.draw.ellipse(surf,(44,34,28),(hp[0]-_lr(35),hp[1]-_lr(25),_lr(70),_lr(50)))
                pygame.draw.ellipse(surf,(78,60,46),(hp[0]-_lr(25),hp[1]-_lr(18),_lr(50),_lr(36)),1)
        for limb in self.limbs: limb.draw_low(surf, pal, gold=gold, skip_shadow=skip_shadow)
        perp, fwd, jl = head.angle+1.5708, head.angle, 15+min(8,self.evo_level*0.09)
        jp = 0 if mercy_timer>0 else math.sin(pygame.time.get_ticks()*0.05 if self.is_feasting else self.breath_anim*2.2)*0.22
        for side in (-1,1):
            jbx,jby = head.x+math.cos(fwd)*head.radius*0.8+math.cos(perp)*side*6, head.y+math.sin(fwd)*head.radius*0.8+math.sin(perp)*side*6
            ja = fwd+(0.35+jp)*side; jmx,jmy = jbx+math.cos(ja)*jl*0.6, jby+math.sin(ja)*jl*0.6; jtx,jty = jmx+math.cos(ja-0.55*side)*jl*0.55, jmy+math.sin(ja-0.55*side)*jl*0.55
            pygame.draw.lines(surf,GOLD_MAIN if gold else (UI_GOLD if self.is_magma else pal['spec']),False,[_pt(jbx,jby),_pt(jmx,jmy),_pt(jtx,jty)],1)
            if gold: pt = _pt(jtx, jty); safe_set_at(surf, pt[0], pt[1], GOLD_HI)
        breath = 0 if mercy_timer>0 else math.sin(self.breath_anim)*1.5
        for i in range(len(self.segments)-1,-1,-1):
            if self.is_burrowed and i<len(self.segments)-2: continue
            seg = self.segments[i]; cr,sr = math.cos(seg.angle+1.5708), math.sin(seg.angle+1.5708)
            a = (seg.radius+(breath if i<tr else 0))*(1.12 if (self.is_overdrive and not self.is_burrowed and mercy_timer<=0) else 1.0)
            b, ef = seg.length*1.15, max(0.0,1.0-abs(i-self.pulse_phase)/2.8)
            lpts = _pts(((seg.x+a*1.05*cr-b*0.6*sr,seg.y+a*1.05*sr+b*0.6*cr),(seg.x+a*0.85*cr+b*0.9*sr,seg.y+a*0.85*sr-b*0.9*cr),(seg.x-a*0.85*cr+b*0.9*sr,seg.y-a*0.85*sr-b*0.9*cr),(seg.x-a*1.05*cr-b*0.6*sr,seg.y-a*1.05*sr+b*0.6*cr)))
            pygame.draw.polygon(surf,pal['dark'],lpts); pygame.draw.line(surf,GOLD_MAIN if (gold and i%2==0) else pal['spec'],lpts[3],lpts[0],1); pygame.draw.line(surf,pal['shadow_edge'],lpts[1],lpts[2],1)
            if a>6:
                iw,il = a*0.56, b*0.48; ip = _pts(((seg.x+iw*cr,seg.y+iw*sr),(seg.x+math.cos(seg.angle)*il,seg.y+math.sin(seg.angle)*il),(seg.x-iw*cr,seg.y-iw*sr),(seg.x-math.cos(seg.angle)*il,seg.y-math.sin(seg.angle)*il)))
                if gold and i<tr: pygame.draw.polygon(surf,GOLD_DARK if i%2==0 else pal['mid'],ip); pygame.draw.lines(surf,GOLD_MAIN,True,ip,1)
                else: pygame.draw.polygon(surf,pal['fissure'] if (self.is_magma or poisoned) else pal['mid'],ip)
            if gold and i>=tr:
                pygame.draw.lines(surf,GOLD_MAIN if i%2==0 else GOLD_DARK,True,lpts,1)
                if i%2==0: pygame.draw.line(surf,GOLD_HI,_pt(seg.x-a*0.7*cr,seg.y-a*0.7*sr),_pt(seg.x+a*0.7*cr,seg.y+a*0.7*sr),1)
            else: pygame.draw.lines(surf,UI_VENOM if poisoned else (b_col if rim_tint>0.4 else pal['edge']),True,lpts,1)
            if not self.is_burrowed and 2<=i<=14:
                ba,sl = seg.angle+math.pi, a+7+min(11,self.evo_level*0.20)
                for ss in (-1,1):
                    bcx,bcy = seg.x+cr*a*0.85*ss, seg.y+sr*a*0.85*ss; tp = (clamp_x(seg.x+cr*sl*ss+math.cos(ba)*5),clamp_y(seg.y+sr*sl*ss+math.sin(ba)*5))
                    tri = _pts(((bcx-math.cos(ba)*4.8,bcy-math.sin(ba)*4.8),(bcx+math.cos(ba)*4.8,bcy+math.sin(ba)*4.8),tp))
                    pygame.draw.polygon(surf,pal['dark'],tri); pygame.draw.lines(surf,GOLD_MAIN if gold else (UI_VENOM if poisoned else ((242,146,52) if self.is_magma else pal['edge'])),True,tri,1)
                    if gold: safe_set_at(surf, tri[2][0], tri[2][1], GOLD_HI)
            if mercy_timer<=0 and (ef>0.2 or self.is_magma or poisoned or (self.frenzy_tier>=2 and i%3==0)):
                cc = (154,254,122) if poisoned else (GOLD_HI if (gold and ef>0.3) else ((248,224,96) if self.is_magma else ((248,218,86) if self.frenzy_tier>=3 else ((232,126,222) if self.frenzy_tier==2 and ef>0.2 else pal['core']))))
                sz = _lr(5 if (self.is_magma or poisoned) else (4+ef*2)); sp = _pt(seg.x, seg.y); pygame.draw.rect(surf,cc,(sp[0]-sz//2,sp[1]-sz//2,sz,sz))
        if not self.is_burrowed:
            hr = head.radius+2; hp = _pts(((head.x+math.cos(fwd)*hr*1.4,head.y+math.sin(fwd)*hr*1.4),(head.x+math.cos(fwd+0.9)*hr*1.05,head.y+math.sin(fwd+0.9)*hr*1.05),(head.x+math.cos(perp)*hr,head.y+math.sin(perp)*hr),(head.x-math.cos(fwd)*hr*0.85,head.y-math.sin(fwd)*hr*0.85),(head.x-math.cos(perp)*hr,head.y-math.sin(perp)*hr),(head.x+math.cos(fwd-0.9)*hr*1.05,head.y+math.sin(fwd-0.9)*hr*1.05)))
            pygame.draw.polygon(surf,pal['dark'],hp); pygame.draw.lines(surf,GOLD_MAIN if gold else (UI_VENOM if poisoned else (b_col if rim_tint>0.4 else pal['edge'])),True,hp,1)
            if gold:
                cm,cl,cr_p = _pt(head.x+math.cos(fwd)*hr*0.85,head.y+math.sin(fwd)*hr*0.85),_pt(head.x-math.cos(fwd)*hr*0.15-math.cos(perp)*hr*0.65,head.y-math.sin(fwd)*hr*0.15-math.sin(perp)*hr*0.65),_pt(head.x-math.cos(fwd)*hr*0.15+math.cos(perp)*hr*0.65,head.y-math.sin(fwd)*hr*0.15+math.sin(perp)*hr*0.65)
                pygame.draw.lines(surf,GOLD_MAIN,False,[cl,cm,cr_p],1); safe_set_at(surf, cm[0], cm[1], GOLD_HI)
            ec = (146,252,112) if poisoned else (GOLD_MAIN if gold else ((248,228,84) if self.is_magma else pal['neon']))
            for ss in (-1,1):
                ex,ey = _pt(head.x+math.cos(fwd)*hr*0.55+math.cos(perp)*ss*3.8, head.y+math.sin(fwd)*hr*0.55+math.sin(perp)*ss*3.8)
                pygame.draw.rect(surf,ec,(ex-1,ey-1,2,2))
                if mercy_timer<=0: safe_set_at(surf, ex, ey, GOLD_HI if gold else (254,250,242))
        sta = tip.angle+math.pi; ax,ay = tip.x+math.cos(sta)*10.2, tip.y+math.sin(sta)*10.2; ap = _pt(ax, ay); ar = _lr(9 if (self.is_magma or gold or poisoned) else 7)
        pygame.draw.circle(surf,pal['dark'],ap,ar+1); pygame.draw.circle(surf,GOLD_DARK if gold else (pal['fissure'] if (self.is_magma or poisoned) else pal['plate']),ap,ar)
        pygame.draw.circle(surf,(146,252,112) if poisoned else (GOLD_MAIN if gold else ((252,232,112) if self.is_magma else pal['neon'])),ap,max(1,ar//2))
        sp_t = _pt(clamp_x(tip.x+math.cos(sta)*24), clamp_y(tip.y+math.sin(sta)*24))
        pygame.draw.line(surf,UI_VENOM if poisoned else (GOLD_MAIN if gold else ((252,232,102) if self.is_magma else pal['edge'])),ap,sp_t,_lw(4 if gold else 3))
        pygame.draw.line(surf,GOLD_HI if gold else (254,252,246),ap,sp_t,1)
        # Draw white silk wrapping strands across body when WEBBED!
        if self.webbed_timer > 0 and not skip_shadow:
            hp_l = _pt(head.x, head.y); wr = _lr(28)
            for ang_w in (0.3, 1.4, 2.5, 3.6):
                pygame.draw.line(surf, (238, 238, 250), (int(hp_l[0]+math.cos(ang_w)*wr), int(hp_l[1]+math.sin(ang_w)*wr)),
                                 (int(hp_l[0]-math.cos(ang_w+0.4)*wr), int(hp_l[1]-math.sin(ang_w+0.4)*wr)), 1)

def start_queen_mercy():
    global mercy_timer, mercy_outcome, mercy_beat_idx, queen_death_count, is_user_touching, boss_projectiles
    chance = max(0.0, 0.50 - 0.10*queen_death_count)
    queen_death_count += 1; mercy_outcome = (random.random() < chance)
    mercy_timer, mercy_beat_idx, is_user_touching = 5.0, 0, False; boss_projectiles = []
    if scorpion.feasting_centipede is not None: scorpion.feasting_centipede.captured_by_player = False
    scorpion.is_feasting = scorpion.is_stinging = scorpion.is_burrowed = False; scorpion.feasting_boss = scorpion.feasting_centipede = None; scorpion.leap_state = None
    if active_boss is not None: active_boss.telegraph_timer = active_boss.dash_timer = 0.0
    add_shake(16); haptic(220,220); play_snd(snd_hurt)# ==================== CYBER BOSSES (NEW 5-STATE NATURAL AI + +20% HP / +10% DMG / +30% THREAT!) ====================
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
            ox, oy = 14*S, 16*S; fx, fy = self.cp[0]+ox+self.lift*0.25, self.cp[1]+oy+self.lift*0.35
            hx += ox; hy += oy; kx, ky = solve_ik(hx, hy, fx, fy, 54*S, 66*S, self.side)
            pygame.draw.line(surf,C_GROUND_SHADOW,_pt(hx,hy),_pt(kx,ky),_lw(8*S)); pygame.draw.line(surf,C_GROUND_SHADOW,_pt(kx,ky),_pt(fx,fy),_lw(6*S)); return
        fx, fy = self.cp[0], self.cp[1]-self.lift; kx, ky = solve_ik(hx, hy, fx, fy, 54*S, 66*S, self.side)
        sa = math.atan2(fy-ky, fx-kx); dx1, dy1 = kx-hx, ky-hy; l1 = max(1e-4,math.hypot(dx1,dy1)); n1x, n1y = -dy1/l1*5.8*S, dx1/l1*5.8*S
        fp = _pts(((hx-n1x*0.9,hy-n1y*0.9),(hx+n1x*1.15,hy+n1y*1.15),(kx+n1x*0.72,ky+n1y*0.72),(kx-n1x*0.65,ky-n1y*0.65)))
        pygame.draw.polygon(surf,self.spec["c_chassis"],fp); pygame.draw.polygon(surf,self.spec["c_dark"],fp,1)
        ph, pk, pf = _pt(hx,hy), _pt(kx,ky), _pt(fx,fy)
        pygame.draw.line(surf,self.spec["c_main"],ph,pk,_lw(2.2*S))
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
    EAT_DURATION = 90.0; TELEGRAPH_DURATION = 38.0; is_golden_queen = False; is_taragoliath = False
    def __init__(self, x, y, species_idx=0):
        self.spec, self.species_idx = BOSS_SPECIES[species_idx % len(BOSS_SPECIES)], species_idx
        self.x, self.y, self.angle = float(x), float(y), math.pi/2
        self.base_scale, self.growth_factor = 0.72*(1.05**species_idx), 1.0
        self.scale, self.ants_eaten, self.state, self.target_y = self.base_scale, 0, "entering", MIN_Y+120
        self.threat_radius = 299.0 * self.scale
        self.max_hp = int(round((38 + species_idx * 16) * 1.20)); self.hp = float(self.max_hp)
        self.speed = self.vel_x = self.vel_y = self.turn_rate = self.body_bend = self.rear_bend = self.head_turn = self.tail_inertia = 0.0
        self.max_speed = self.spec["base_speed"]
        self.stance_blend = self.hose_ix = self.hose_iy = self.aero_flap_open = self.gait_timer = 0.0
        self.anim_tick, self.active_tripod = random.uniform(0,10), 0
        self.attack_timer = self.contact_cooldown = self.stun_timer = self.eat_timer = self.ant_lunge_timer = self.ant_lunge_cd = self.ant_lunge_ang = 0.0
        self.seg_dist, self.eat_ant_ref, self.eat_ant_palette = 28.0, None, None
        self.eat_ant_scale, self.eat_ant_gold, self.eat_claw_clamp, self.eat_pulse, self._eat_marks = 0.65, False, 0.0, -1.0, set()
        self.telegraph_timer = self.dash_timer = self.dash_ang = self.telegraph_ang = 0.0
        # 5-State Natural AI
        self.ant_eat_cd = 6.0          # 14s healthy / 7s hurt (no more endless ant sucking!)
        self.ai_mode = "patrol"        # patrol | scan | siege
        self.patrol_target = self._pick_patrol_point()
        self.patrol_timer = random.uniform(3.5, 6.0)
        self.scan_timer = 0.0; self.scan_cd = random.uniform(4.8, 7.6); self.scan_pulse_done = False
        self.last_seen_pos = None; self.player_unseen_time = 0.0
        self.siege_hill = None; self.siege_cd = 12.0
        self.legs = [ModularLeg(self,1,(18,-26),(36,-110),(48,-94),0,0,self.spec), ModularLeg(self,1,(0,-32),(-6,-122),(0,-108),1,1,self.spec), ModularLeg(self,1,(-14,-28),(-54,-112),(-46,-96),0,2,self.spec),
                     ModularLeg(self,-1,(18,26),(36,110),(48,94),1,0,self.spec), ModularLeg(self,-1,(0,32),(-6,122),(0,108),0,1,self.spec), ModularLeg(self,-1,(-14,28),(-54,112),(-46,-96 if False else 96),1,2,self.spec)]
        for leg in self.legs: leg.init_pos(self.x, self.y, self.angle)

    def _pick_patrol_point(self):
        bid = self.spec["id"]
        if bid == 1:    # TITAN guards center
            return clamp_x(CAM_X + random.uniform(-160, 160), 75), clamp_y(CAM_Y + random.uniform(-190, 190), 75)
        elif bid == 3:  # CORRUPTOR hugs perimeter edges
            side = random.randint(0, 3)
            if side == 0: return random.uniform(MIN_X+85, MIN_X+175), random.uniform(MIN_Y+120, MAX_Y-120)
            if side == 1: return random.uniform(MAX_X-175, MAX_X-85), random.uniform(MIN_Y+120, MAX_Y-120)
            if side == 2: return random.uniform(MIN_X+110, MAX_X-110), random.uniform(MIN_Y+105, MIN_Y+195)
            return random.uniform(MIN_X+110, MAX_X-110), random.uniform(MAX_Y-195, MAX_Y-105)
        elif bid == 4:  # SOLARIS sweeps dominant inner arena
            return clamp_x(CAM_X + random.uniform(-220, 220), 80), clamp_y(CAM_Y + random.uniform(-240, 240), 80)
        return random.uniform(MIN_X+95, MAX_X-95), random.uniform(MIN_Y+115, MAX_Y-95)

    def _emit_scan_radar(self):
        r_max = 175.0 * self.scale if self.spec["id"] != 4 else 220.0 * self.scale
        shockwaves.append([self.x, self.y, 12.0, r_max, self.spec["c_main"]])
        play_snd(snd_spark, 220)

    def start_eating_ant(self, ant):
        if self.eat_timer>0 or self.telegraph_timer>0 or not ant.is_visible(): return
        ant.captured_by_boss = True
        if ant.carrying_nugget and ant in ant.carrying_nugget.carriers: ant.carrying_nugget.carriers.remove(ant); ant.carrying_nugget = None
        if ant.carrying_ball and ant in ant.carrying_ball.carriers: ant.carrying_ball.carriers.remove(ant); ant.carrying_ball = None
        self.eat_timer, self.eat_ant_ref, self.eat_ant_palette, self.eat_ant_scale, self.eat_ant_gold = self.EAT_DURATION, ant, ant.p, ant.s, ant.is_gold
        self._eat_marks, self.eat_pulse, self.speed, self.vel_x, self.vel_y = set(), -1.0, 0.0, 0.0, 0.0
        play_snd(snd_catch); haptic(45,140); spill_blood(ant.x, ant.y, ant.blood_col, 8, 4.2)

    def finish_eating_ant(self):
        global queen_cooldown_sec
        if self.eat_ant_ref is not None:
            self.ants_eaten += 1; heal = 18.0 if self.eat_ant_gold else (5.0+self.species_idx*0.7)
            self.hp = min(self.max_hp, self.hp+heal); spawn_float_text(self.x, self.y-52*self.scale, f"BOSS +{int(heal)} HP", self.spec["c_glow"], 0.85)
            if self.eat_ant_gold: queen_cooldown_sec = 35.0
            if self.ants_eaten % 2 == 0:
                self.growth_factor *= 1.05; self.scale = self.base_scale*self.growth_factor; self.threat_radius = 299.0*self.scale
                emit_particles(self.x,self.y,self.spec["c_main"],18); play_snd(snd_evolve); add_shake(10)
            self.eat_ant_ref.captured_by_boss = False; self.eat_ant_ref.respawn(); self.eat_ant_ref = None
        # Natural forage cooldown: ~14s healthy, ~7s if wounded (<60% HP)
        self.ant_eat_cd = (6.5 if self.spec["id"] == 3 else 7.5) if (self.hp < self.max_hp * 0.60) else 14.0
        self.eat_timer = self.eat_claw_clamp = 0.0; self.eat_pulse = -1.0

    def release_eaten_ant(self):
        if self.eat_ant_ref is not None: self.eat_ant_ref.captured_by_boss = False; self.eat_ant_ref.respawn(); self.eat_ant_ref = None
        self.eat_timer = self.eat_claw_clamp = 0.0; self.eat_pulse = -1.0

    def _start_telegraph(self, px, py):
        bid = self.spec["id"]; self.telegraph_timer, self.telegraph_ang = self.TELEGRAPH_DURATION, math.atan2(py-self.y, px-self.x)
        spawn_float_text(self.x, self.y-96*self.scale, {0:"DASH!",1:"SLAM!",2:"EMP!",3:"ACID!",4:"SOLAR!"}.get(bid,"ATTACK!"), self.spec["c_main"], 1.02, 36)
        play_snd(snd_charge if bid in (1,4) else snd_sting)

    def _exec_attack(self, px, py, player):
        bid = self.spec["id"]
        if bid == 0: self.dash_timer, self.dash_ang, self.angle = 18.0, self.telegraph_ang, self.telegraph_ang; emit_particles(self.x,self.y,self.spec["c_main"],14,1.2); play_snd(snd_sting); add_shake(12)
        elif bid == 1:
            shockwaves.append([self.x,self.y,0,175*self.scale,self.spec["c_main"]]); add_shake(18); play_snd(snd_slam)
            for h in anthills:
                if h.active and math.hypot(h.x-self.x, h.y-self.y)<120: h.take_damage(2)
            if not player.is_burrowed and player.hits_circle(self.x, self.y, 175*self.scale): player.take_damage(19.8, True, self.spec["name"])
        elif bid == 2:
            shockwaves.append([self.x,self.y,0,155*self.scale,(86,214,238)]); play_snd(snd_sting)
            if not player.is_burrowed and player.hits_circle(self.x, self.y, 155*self.scale): player.take_damage(16.5, True, self.spec["name"])
        elif bid == 3:
            for off in (-0.22,0,0.22): a = self.telegraph_ang+off; boss_projectiles.append([self.x,self.y,math.cos(a)*6.5,math.sin(a)*6.5,125,self.spec["name"],(96,226,114)])
            play_snd(snd_sting)
        else:
            shockwaves.append([self.x,self.y,0,190*self.scale,(248,220,86)]); emit_magma_embers(self.x,self.y,14); play_snd(snd_charge)
            if not player.is_burrowed and player.hits_circle(self.x, self.y, 190*self.scale): player.take_damage(22.0, True, self.spec["name"])

    def update(self, px, py, ants_list, player, dt60=1.0):
        dt = dt60 / 60.0; self.anim_tick += 0.11*dt60
        if self.contact_cooldown > 0: self.contact_cooldown = max(0.0, self.contact_cooldown-dt60)
        if self.ant_lunge_cd > 0: self.ant_lunge_cd = max(0.0, self.ant_lunge_cd-dt60)
        if self.ant_eat_cd > 0: self.ant_eat_cd = max(0.0, self.ant_eat_cd - dt)
        if self.siege_cd > 0: self.siege_cd = max(0.0, self.siege_cd - dt)
        if self.state == "entering":
            self.y += 2.6*dt60
            if self.y >= self.target_y:
                self.state = "active"; add_shake(18); haptic(200); play_snd(snd_slam)
                spawn_float_text(self.x, self.y-92*self.scale, f"BOSS: {self.spec['name']}!", self.spec["c_main"], 1.15, 70)
            return
        if self.state == "captured": return
        if self.stun_timer > 0: self.stun_timer = max(0.0, self.stun_timer-dt60); self.aero_flap_open *= 0.85**dt60; return
        if self.dash_timer > 0:
            self.dash_timer = max(0.0, self.dash_timer-dt60); ds = 13.5*self.scale
            self.vel_x, self.vel_y = math.cos(self.dash_ang)*ds, math.sin(self.dash_ang)*ds
            self.x, self.y = clamp_x(self.x+self.vel_x*dt60,32), clamp_y(self.y+self.vel_y*dt60,32)
            if random.random()<0.6*dt60: emit_particles(self.x,self.y,self.spec["c_spark"],1,0.7)
            if self.contact_cooldown<=0 and not player.is_burrowed and player.hits_circle(self.x, self.y, 46*self.scale):
                player.take_damage(19.8, True, self.spec["name"]); self.contact_cooldown = 46.0; add_shake(16); haptic(210)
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
            self.vel_x, self.vel_y = math.cos(self.angle)*ls, math.sin(self.angle)*ls
            self.x, self.y = clamp_x(self.x+self.vel_x*dt60,30), clamp_y(self.y+self.vel_y*dt60,30)
            for a in ants_list:
                if a.is_visible() and math.hypot(self.x-a.x,self.y-a.y)<68*self.scale: self.ant_lunge_timer = 0.0; self.start_eating_ant(a); return
            for leg in self.legs: sx,sy,sa = self._seg_tf(leg.pseg); leg.update(sx,sy,sa,True,ls,self.vel_x,self.vel_y,self.active_tripod,1.0,dt60)
            return

        # ---- 5-STATE NATURAL AI ----
        dp = math.hypot(px-self.x, py-self.y); tgt, is_tp, spd_mul = None, False, 0.72
        sees_player = (dp < self.threat_radius and not player.is_burrowed and player.cocoon_timer <= 0)
        if sees_player:
            self.last_seen_pos = (px, py); self.player_unseen_time = 0.0; self.scan_timer = 0.0
            self.ai_mode = "chase"; tgt, is_tp, spd_mul = (px, py), True, 1.0
        else:
            self.player_unseen_time += dt
            # SCAN state: mechanical pause + radar pulse + head sweep!
            if self.scan_timer > 0:
                self.scan_timer -= dt; self.speed = self.vel_x = self.vel_y = 0.0
                self.aero_flap_open = lerp(self.aero_flap_open, 0.92, damp(0.18, dt60))
                self.head_turn = math.sin(self.anim_tick * 2.1) * 0.65
                if not self.scan_pulse_done and self.scan_timer < 1.1:
                    self.scan_pulse_done = True; self._emit_scan_radar()
                for leg in self.legs: sx,sy,sa = self._seg_tf(leg.pseg); leg.update(sx,sy,sa,False,0,0,0,self.active_tripod,self.stance_blend,dt60)
                return
            # FORAGE only when ant_eat_cd <= 0 (no endless ant eating!)
            av = [a for a in ants_list if a.is_visible()]
            if self.ant_eat_cd <= 0 and av:
                ca = min(av, key=lambda a: math.hypot(a.x-self.x, a.y-self.y)); da = math.hypot(self.x-ca.x, self.y-ca.y)
                if da < 68*self.scale: self.start_eating_ant(ca); return
                if da < 125*self.scale and self.ant_lunge_cd <= 0:
                    self.ant_lunge_timer, self.ant_lunge_cd, self.ant_lunge_ang = 13.0, 95.0, math.atan2(ca.y-self.y,ca.x-self.x)
                    emit_particles(self.x,self.y,self.spec["c_spark"],6,0.9); return
                tgt, spd_mul = (ca.x, ca.y), 0.92
            # PROVOKE / SIEGE: strike an active anthill if player stays hidden > 12s!
            elif self.player_unseen_time > 12.0 and self.siege_cd <= 0 and any(h.active for h in anthills):
                if self.siege_hill is None or not self.siege_hill.active:
                    self.siege_hill = min([h for h in anthills if h.active], key=lambda h: math.hypot(h.x-self.x, h.y-self.y))
                tgt, spd_mul = (self.siege_hill.x, self.siege_hill.y), 0.80
                if math.hypot(self.siege_hill.x - self.x, self.siege_hill.y - self.y) < 75*self.scale:
                    self.siege_hill.take_damage(2); shockwaves.append([self.siege_hill.x, self.siege_hill.y, 6, 120, self.spec["c_main"]])
                    play_snd(snd_slam); add_shake(12); spawn_float_text(self.siege_hill.x, self.siege_hill.y-28, "SIEGE!", self.spec["c_main"], 0.96, 44)
                    if self.siege_hill.theme["species"] in ("red","orange"):
                        for b in ants_list:
                            if b.p["agresivan"] and b.is_visible() and math.hypot(b.x-self.siege_hill.x, b.y-self.siege_hill.y)<240: b.enrage_timer = 260.0
                    self.siege_hill = None; self.siege_cd = (9.0 if self.spec["id"]==1 else 15.0)
                    self.scan_timer = 1.6; self.scan_pulse_done = False; return
            # Investigate last known position if player burrowed!
            elif self.last_seen_pos is not None:
                tgt, spd_mul = self.last_seen_pos, 0.78
                if math.hypot(tgt[0] - self.x, tgt[1] - self.y) < 42:
                    self.last_seen_pos = None; self.scan_timer = (2.5 if self.spec["id"]==2 else 1.8); self.scan_pulse_done = False; return
            # PATROL strategic waypoints with periodic SCAN pauses
            else:
                self.scan_cd -= dt; self.patrol_timer -= dt
                if self.scan_cd <= 0:
                    self.scan_timer = 2.4 if self.spec["id"]==2 else (1.2 if self.spec["id"]==0 else 1.8)
                    self.scan_pulse_done = False
                    self.scan_cd = random.uniform(4.5, 7.2) if self.spec["id"]==2 else random.uniform(5.5, 8.8); return
                if self.patrol_timer <= 0 or math.hypot(self.patrol_target[0]-self.x, self.patrol_target[1]-self.y) < 45:
                    self.patrol_target = self._pick_patrol_point()
                    self.patrol_timer = random.uniform(2.6, 4.5) if self.spec["id"]==0 else random.uniform(4.0, 6.8)
                tgt, spd_mul = self.patrol_target, (0.85 if self.spec["id"]==0 else 0.64)

        mv = False
        if tgt:
            dx, dy = tgt[0]-self.x, tgt[1]-self.y; d = math.hypot(dx, dy)
            if d > 18*self.scale:
                mv = True; self.turn_rate = max(-0.15,min(0.15,norm_angle(math.atan2(dy,dx)-self.angle)*0.30)); self.angle += self.turn_rate*dt60
                self.speed = min(self.max_speed * spd_mul, d*0.11)
                self.vel_x, self.vel_y = math.cos(self.angle)*self.speed, math.sin(self.angle)*self.speed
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
        if is_tp and self.contact_cooldown <= 0 and player.hits_circle(self.x, self.y, 44*self.scale):
            player.take_damage((16.0+self.species_idx*3.0)*1.10, True, self.spec["name"]); self.contact_cooldown = 46.0; add_shake(16); haptic(210)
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
        spill_blood(self.x, self.y, self.spec["c_main"], 20, 6.2)
        spawn_float_text(self.x, self.y-102*self.scale, f"AMBUSH! -{dmg} STUN!", (248, 86, 98), 1.12, 56)
        if self.hp <= 0: self.release_eaten_ant(); self.state = "captured"; scorpion.trigger_boss_feast(self)
    def draw_low(self, surf):
        S = self.scale; cp_l = _pt(self.x, self.y)
        if self.telegraph_timer > 0:
            prog, bid, c = 1.0-max(0.0,self.telegraph_timer/self.TELEGRAPH_DURATION), self.spec["id"], self.spec["c_main"]
            bk = 255 if int(prog*14)%2==0 else 155; col = (min(255,c[0]*bk//255),min(255,c[1]*bk//255),min(255,c[2]*bk//255))
            if bid == 0:
                ex, ey = clamp_x(self.x+math.cos(self.telegraph_ang)*230*S,16), clamp_y(self.y+math.sin(self.telegraph_ang)*230*S,16)
                draw_dashed_line_low(surf,col,(self.x,self.y),(ex,ey),3,14,8); pygame.draw.circle(surf,col,_pt(ex,ey),_lr(max(6,14*(1.1-prog*0.4))),1)
            elif bid == 3:
                for off in (-0.22,0,0.22): a = self.telegraph_ang+off; draw_dashed_line_low(surf,col,(self.x,self.y),(clamp_x(self.x+math.cos(a)*210*S,14),clamp_y(self.y+math.sin(a)*210*S,14)),2,10,8)
            else: rad = (175 if bid==1 else (155 if bid==2 else 190))*S; pygame.draw.circle(surf,col,cp_l,_lr(rad),1); pygame.draw.circle(surf,self.spec["c_glow"],cp_l,_lr(max(6,rad*prog)),1)
        if get_border_rim_tint(self.x, self.y) > 0: pygame.draw.circle(surf, get_border_tuple(), cp_l, _lr(50*S), 1)
        if self.spec["id"]==2 and self.telegraph_timer>0 and int(self.telegraph_timer*0.7)%2==0:
            self._render_low(surf, True); pygame.draw.circle(surf,(86,214,238),cp_l,_lr(38*S),1)
        else: self._render_low(surf, True); self._render_low(surf, False)
        if self.state != "captured":
            bw = _lr(126*min(1.5, S)); bx, by = cp_l[0]-bw//2, cp_l[1]-_lr(88*S)
            pygame.draw.rect(surf,(30,24,34),(bx,by,bw,3))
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
                p,sc = self.eat_ant_palette, self.eat_ant_scale*(1-max(0,(prog-0.58)/0.24)*0.72)
                ax,ay = to_world(lerp(108,62,min(1,prog/0.25)),math.sin(prog*55)*(5 if prog<0.65 else 2),s0x,s0y,s0a,sw,S); aa = s0a+math.pi+math.sin(prog*38)*0.28; ap = _pt(ax, ay)
                for side in (-1,1):
                    for idx in range(3): ka = aa+side*(0.65+idx*0.72+math.sin(prog*62+idx+side)*0.25); pygame.draw.line(surf,p["potkoljenica"],ap,_pt(ax+math.cos(ka)*18*sc,ay+math.sin(ka)*18*sc),1)
                pygame.draw.polygon(surf,p["zadak"],_pts(rot_oval_pts(ax-math.cos(aa)*15*sc,ay-math.sin(aa)*15*sc,15*sc,10*sc,aa,p["zadak_vrh"],8)))
                pygame.draw.polygon(surf,p["prsa"],_pts(rot_oval_pts(ax,ay,11*sc,6*sc,aa,n=6))); pygame.draw.polygon(surf,p["glava"],_pts(rot_oval_pts(ax+math.cos(aa)*14*sc,ay+math.sin(aa)*14*sc,8*sc,6.5*sc,aa,n=6)))
        sp = lerp(0.06,0.52,self.stance_blend)+math.sin(self.anim_tick*1.5)*0.04
        if self.eat_timer>0: sp = lerp(sp,-0.34,self.eat_claw_clamp)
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
                cp,hr = _pt(*to_world(16,0,s0x,s0y,ha,sw,S)),_lr(20*S); pygame.draw.circle(surf,self.spec["c_main"],cp,hr,1)
                for i in range(6): ra = self.anim_tick*1.1+i*1.0472; pygame.draw.line(surf,self.spec["c_core"],(int(cp[0]+math.cos(ra)*(hr-1)),int(cp[1]+math.sin(ra)*(hr-1))),(int(cp[0]+math.cos(ra)*(hr+_lr(7*S))),int(cp[1]+math.sin(ra)*(hr+_lr(7*S)))),1)
        cx,cy = to_world(-24,0,s2x,s2y,s2a,sw,S); ta = lerp(s2a+math.pi+math.sin(self.anim_tick*0.8)*0.12,s2a+math.pi+self.tail_inertia,self.stance_blend); vp = [(cx,cy)]
        for vi in range(7):
            vl,vw = (19-vi*1.4)*S, _lw(max(4,14-vi*1.5)*S); ta += self.tail_inertia*0.22+math.sin(self.anim_tick*1.2+vi)*0.04+lerp(0.03,0.09,self.stance_blend)
            nx,ny = cx+math.cos(ta)*vl, cy+math.sin(ta)*vl
            if sh: pygame.draw.line(surf,C_GROUND_SHADOW,_pt(cx,cy),_pt(nx,ny),vw+1)
            else:
                pygame.draw.line(surf,self.spec["c_chassis"],_pt(cx,cy),_pt(nx,ny),vw); pygame.draw.line(surf,self.spec["c_main"],_pt(cx,cy),_pt(nx,ny),max(1,vw//2))
                if self.eat_pulse>=0 and abs(vi/6.0-self.eat_pulse)<0.24: pygame.draw.circle(surf,self.spec["c_core"],_pt(nx,ny),max(1,vw//2))
            cx,cy = nx,ny; vp.append((cx,cy))
        sd,sl = ta+1.25, 22*S; tip = (cx+math.cos(sd)*sl, cy+math.sin(sd)*sl); pc, ptip = _pt(cx,cy), _pt(*tip)
        if sh: pygame.draw.line(surf,C_GROUND_SHADOW,pc,ptip,_lw(6*S)); return
        ts = self.spec["tail"]
        if ts=="whip_fork":
            h1,h2 = (tip[0]+math.cos(sd+0.6)*9*S,tip[1]+math.sin(sd+0.6)*9*S),(tip[0]+math.cos(sd-0.6)*9*S,tip[1]+math.sin(sd-0.6)*9*S)
            pygame.draw.line(surf,C_CHROME,pc,ptip,_lw(3*S)); pygame.draw.line(surf,self.spec["c_main"],ptip,_pt(*h1),1); pygame.draw.line(surf,self.spec["c_main"],ptip,_pt(*h2),1); draw_arc_low(surf,h1,h2,self.spec["c_main"],segs=2,jit=3,S=S)
        elif ts=="pile_driver": pygame.draw.line(surf,self.spec["c_metal"],pc,ptip,_lw(6*S)); pygame.draw.circle(surf,self.spec["c_main"],ptip,_lr(5*S))
        elif ts=="emp_orb":
            pygame.draw.circle(surf,self.spec["c_dark"],ptip,_lr(7*S)); pygame.draw.circle(surf,self.spec["c_core"],ptip,_lr(4*S))
            if random.random()<0.22 and len(vp)>=2: draw_arc_low(surf,vp[-2],tip,self.spec["c_main"],segs=3,jit=4,S=S)
        elif ts=="tri_syringe":
            for off in (-0.3,0,0.3): st = _pt(cx+math.cos(sd+off)*sl,cy+math.sin(sd+off)*sl); pygame.draw.line(surf,self.spec["c_main"],pc,st,1); pygame.draw.circle(surf,self.spec["c_glow"],st,max(1,_lr(2*S)))
        elif ts=="solar_lance":
            tf = _pt(cx+math.cos(sd)*(sl+8*S),cy+math.sin(sd)*(sl+8*S)); pygame.draw.line(surf,self.spec["c_main"],pc,tf,_lw(5*S)); pygame.draw.line(surf,self.spec["c_core"],pc,tf,1)
            for rs in (0.35,0.65,0.90): pygame.draw.circle(surf,self.spec["c_core"],(int(lerp(pc[0],tf[0],rs)),int(lerp(pc[1],tf[1],rs))),max(1,_lr((5-rs*2)*S)),1)
        if self.eat_pulse>=0: pygame.draw.circle(surf,self.spec["c_core"],_pt(lerp(s0x,s2x,self.eat_pulse),lerp(s0y,s2y,self.eat_pulse)),_lr(9*S*(1-self.eat_pulse*0.4)))

# ==================== SECRET BOSS: GOLDEN QUEEN (+50% HP, +10% DMG!) ====================
class GoldenQueenBoss:
    TELEGRAPH_DURATION = 42.0; is_golden_queen = True; is_taragoliath = False
    def __init__(self, x, y, phase=1):
        self.spec = {"id":99,"name":"GOLDEN QUEEN","c_main":(244,204,68),"c_dark":(132,92,22),"c_glow":(254,232,128),"c_core":(254,250,228),"c_chassis":(62,42,18),"c_metal":(212,168,56),"c_spring":(236,196,72),"c_spark":(252,226,102),"scale_w":1.15}
        self.x, self.y, self.angle = float(x), float(y), math.pi/2
        self.scale, self.growth_factor, self.phase = 1.24, 1.0, int(phase)
        self.state, self.target_y = "entering", MIN_Y+145
        self.max_hp = 315.0 if self.phase >= 2 else 263.0; self.hp = float(self.max_hp)
        self.eat_timer = self.stun_timer = self.contact_cooldown = self.attack_timer = self.telegraph_timer = self.dash_timer = self.dash_ang = self.telegraph_ang = self.retreat_timer = 0.0
        self.attack_kind, self.anim_tick, self.march_phase = 0, 0.0, 0.0
        self.last_seen_pos = self.patrol_target = None; self.patrol_timer = self.search_rally_cd = 0.0
        self.legs = []; self._init_legs()
    def _init_legs(self):
        self.legs, S = [], self.scale
        for side,idx,koff,l1,l2,rasp,grp in ((-1,0,-0.62,48,58,82,0),(1,0,0.62,48,58,82,1),(-1,1,-1.52,46,60,86,1),(1,1,1.52,46,60,86,0),(-1,2,-2.42,54,68,96,0),(1,2,2.42,54,68,96,1)):
            hx, hy = self._get_hip(idx, side); ix, iy = hx+math.cos(self.angle+koff)*rasp*S, hy+math.sin(self.angle+koff)*rasp*S
            self.legs.append({"side":side,"idx":idx,"koff":koff,"l1":l1*S,"l2":l2*S,"rasp":rasp*S,"grp":grp,"fx":ix,"fy":iy,"sx":ix,"sy":iy,"tx":ix,"ty":iy,"air":False,"t":0.0,"lift":0.0})
    def _get_hip(self, idx, side):
        S = self.scale; of, ol = [22,2,-18][idx]*S, [14,18,14][idx]*side*S; ck, sk = math.cos(self.angle), math.sin(self.angle)
        return self.x+ck*of-sk*ol, self.y+sk*of+ck*ol
    def _update_legs(self, spd, dt60):
        dt = dt60/60.0; self.march_phase = (self.march_phase+(6.5 if spd>0.4 else 2.2)*dt)%2.0; grp = int(self.march_phase)%2
        for leg in self.legs:
            hx, hy = self._get_hip(leg["idx"], leg["side"])
            ix, iy = hx+math.cos(self.angle+leg["koff"])*leg["rasp"]+math.cos(self.angle)*spd*4.5, hy+math.sin(self.angle+leg["koff"])*leg["rasp"]+math.sin(self.angle)*spd*4.5
            di, st = math.hypot(ix-leg["fx"],iy-leg["fy"]), math.hypot(leg["fx"]-hx,leg["fy"]-hy); mr = leg["l1"]+leg["l2"]-4
            if st > mr*1.45: leg["fx"], leg["fy"], leg["air"], leg["lift"] = ix, iy, False, 0.0; continue
            if not leg["air"] and ((leg["grp"]==grp and di>24) or st>mr): leg["air"], leg["t"], leg["sx"], leg["sy"], leg["tx"], leg["ty"] = True, 0.0, leg["fx"], leg["fy"], ix, iy
            if leg["air"]:
                leg["tx"], leg["ty"], leg["t"] = ix, iy, leg["t"]+7.5*dt
                if leg["t"]>=1: leg["t"], leg["fx"], leg["fy"], leg["air"], leg["lift"] = 1.0, ix, iy, False, 0.0; emit_particles(ix,iy,UI_GOLD,2,0.4)
                else: t = leg["t"]; ez = t*t*(3-2*t); leg["fx"], leg["fy"], leg["lift"] = lerp(leg["sx"],leg["tx"],ez), lerp(leg["sy"],leg["ty"],ez), math.sin(t*math.pi)*18
    def _start_attack(self, px, py):
        self.attack_kind = random.choice([0,1,2,3] if self.phase>=2 else [0,1,2])
        self.telegraph_timer = self.TELEGRAPH_DURATION*(0.84 if self.phase>=2 else 1.0)
        self.telegraph_ang = math.atan2(py-self.y, px-self.x)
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
            for off in ((-0.34,-0.17,0,0.17,0.34) if self.phase>=2 else (-0.28,0,0.28)): a = self.telegraph_ang+off; boss_projectiles.append([self.x,self.y,math.cos(a)*6.8,math.sin(a)*6.8,135,"GOLDEN QUEEN",UI_GOLD])
            play_snd(snd_sting)
        else:
            shockwaves.append([self.x,self.y,8,225,UI_GOLD]); emit_particles(self.x,self.y,UI_GOLD,24,1.4); add_shake(24); play_snd(snd_slam); haptic(240,255)
            if not player.is_burrowed and player.hits_circle(self.x, self.y, 225): player.take_damage(34.9, True, "GOLDEN QUEEN")
    def update(self, px, py, ants_list, player, dt60=1.0):
        self.anim_tick += (0.18 if self.phase>=2 else 0.11)*dt60
        if self.contact_cooldown > 0: self.contact_cooldown = max(0.0, self.contact_cooldown-dt60)
        if self.search_rally_cd > 0: self.search_rally_cd = max(0.0, self.search_rally_cd-dt60)
        if self.state == "entering":
            self.y += 2.2*dt60; self._update_legs(2.2, dt60)
            if self.y >= self.target_y:
                self.state = "active"; add_shake(24); haptic(300,255); play_snd(snd_queen); play_snd(snd_slam)
                shockwaves.append([self.x,self.y,10,240,UI_GOLD]); spawn_float_text(self.x,self.y-148,"GOLDEN QUEEN!",UI_GOLD,1.25,80)
            return
        if self.state == "captured": return
        if mercy_timer > 0:
            ta = math.atan2(py-self.y, px-self.x); self.angle = norm_angle(self.angle+norm_angle(ta-self.angle)*damp(0.10,dt60))
            dp, spd = math.hypot(px-self.x, py-self.y), 0.0
            if dp > 135: spd = 1.4; self.x, self.y = clamp_x(self.x+math.cos(ta)*spd*dt60,52), clamp_y(self.y+math.sin(ta)*spd*dt60,52)
            elif dp < 95: spd = 1.2; self.x, self.y = clamp_x(self.x-math.cos(ta)*spd*dt60,52), clamp_y(self.y-math.sin(ta)*spd*dt60,52)
            if random.random()<0.25*dt60: emit_particles(self.x+random.uniform(-24,24),self.y+random.uniform(-24,24),UI_GOLD,1,0.35)
            self._update_legs(spd, dt60); return
        if self.retreat_timer > 0:
            self.retreat_timer = max(0.0, self.retreat_timer-dt60); ra = math.atan2(self.y-py, self.x-px); spd = 4.2
            self.angle = norm_angle(self.angle+norm_angle(math.atan2(py-self.y,px-self.x)-self.angle)*damp(0.16,dt60))
            self.x, self.y = clamp_x(self.x+math.cos(ra)*spd*dt60,58), clamp_y(self.y+math.sin(ra)*spd*dt60,58); self._update_legs(spd, dt60); return
        if self.stun_timer > 0: self.stun_timer = max(0.0, self.stun_timer-dt60); return
        if self.dash_timer > 0:
            self.dash_timer = max(0.0, self.dash_timer-dt60); ds = 15.6 if self.phase>=2 else 14.2
            self.x, self.y = clamp_x(self.x+math.cos(self.dash_ang)*ds*dt60,48), clamp_y(self.y+math.sin(self.dash_ang)*ds*dt60,48)
            if random.random()<0.7*dt60: emit_particles(self.x,self.y,UI_GOLD,2,0.8)
            if self.contact_cooldown<=0 and not player.is_burrowed and player.hits_circle(self.x, self.y, 64):
                player.take_damage(32.0, True, "GOLDEN QUEEN"); self.contact_cooldown = 46.0; add_shake(18); haptic(220)
            self._update_legs(ds, dt60); return
        if self.telegraph_timer > 0:
            self.telegraph_timer -= dt60
            if self.attack_kind in (0,2): self.telegraph_ang = math.atan2(py-self.y, px-self.x); self.angle = norm_angle(self.angle+norm_angle(self.telegraph_ang-self.angle)*damp(0.18,dt60))
            if self.telegraph_timer <= 0: self.telegraph_timer = 0.0; self._exec_attack(px, py, ants_list, player)
            return
        if self.phase == 1 and self.hp <= self.max_hp*0.50:
            self.phase = 2; bonus = 52.0; self.max_hp = 315.0; self.hp = min(self.max_hp, self.hp + bonus)
            shockwaves.append([self.x,self.y,12,280,UI_GOLD]); emit_particles(self.x,self.y,UI_GOLD,28,1.4)
            play_snd(snd_queen); play_snd(snd_charge); add_shake(22); haptic(280,255); spawn_float_text(self.x,self.y-156,"PHASE 2: ROYAL WRATH!",UI_GOLD,1.18,72)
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
            if dtgt > 18:
                self.angle = norm_angle(self.angle+norm_angle(math.atan2(dy,dx)-self.angle)*damp(0.10,dt60))
                spd = 2.4 if self.phase>=2 else 1.95
                self.x, self.y = clamp_x(self.x+math.cos(self.angle)*spd*dt60,48), clamp_y(self.y+math.sin(self.angle)*spd*dt60,48)
            if self.search_rally_cd <= 0: self.search_rally_cd = 260.0; shockwaves.append([self.x,self.y,10,175,(238,202,88)])
            self._update_legs(spd, dt60); return
        self.last_seen_pos = (px, py); self.patrol_target = None
        dx, dy = px-self.x, py-self.y; dp = math.hypot(dx, dy); spd = 0.0
        if dp > 62:
            self.angle = norm_angle(self.angle+norm_angle(math.atan2(dy,dx)-self.angle)*damp(0.14,dt60))
            spd = 3.85 if self.phase>=2 else 2.85
            self.x, self.y = clamp_x(self.x+math.cos(self.angle)*spd*dt60,48), clamp_y(self.y+math.sin(self.angle)*spd*dt60,48)
        if self.contact_cooldown <= 0 and player.hits_circle(self.x, self.y, 58):
            player.take_damage(29.2 if self.phase>=2 else 23.3, True, "GOLDEN QUEEN"); self.contact_cooldown = 48.0
        self.attack_timer += dt60
        if self.attack_timer >= (92 if self.phase>=2 else 118): self.attack_timer = 0.0; self._start_attack(px, py)
        self._update_legs(spd, dt60)
    def take_stinger_hit(self, damage=4):
        if self.state == "captured": return
        self.hp = max(0.0, self.hp-damage); add_shake(12); haptic(140); spill_blood(self.x,self.y,UI_GOLD,10)
        spawn_float_text(self.x, self.y-152, f"-{int(damage)}", (252,234,132), 0.92, 34)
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
        self.hp = max(0.0, self.hp-dmg); self.stun_timer = max(self.stun_timer, 78.0)
        spill_blood(self.x, self.y, UI_GOLD, 22, 6.2); spawn_float_text(self.x, self.y-162, f"AMBUSH! -{dmg} STUN!", (248, 86, 98), 1.14, 58)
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
            fx, fy = clamp_reach(hx, hy, leg["fx"]-vis*0.4, leg["fy"]-vis*0.7, leg["l1"]+leg["l2"]-2)
            jx, jy = solve_ik(hx, hy, fx, fy, leg["l1"], leg["l2"], -leg["side"] if leg["idx"]==2 else leg["side"])
            pygame.draw.lines(surf,C_GROUND_SHADOW,False,[_pt(hx+8,hy+10),_pt(jx+8,jy+10),_pt(fx+8,fy+10)],_lw(8))
            ph, pj, pf = _pt(hx,hy), _pt(jx,jy), _pt(fx,fy)
            pygame.draw.line(surf,(86,56,16),ph,pj,_lw(10)); pygame.draw.line(surf,(196,148,36),ph,pj,_lw(6))
            pygame.draw.line(surf,(86,56,16),pj,pf,_lw(7)); pygame.draw.line(surf,UI_GOLD,pj,pf,_lw(4)); pygame.draw.circle(surf,(254,242,168),pj,_lr(5))
        gx, gy = self.x+ck*44*S, self.y+sk*44*S; zx, zy = self.x-ck*56*S, self.y-sk*56*S
        for ox,oy,rx,ry,tp,n in ((zx,zy,46,32,0.30,10),(self.x,self.y,30,20,0,8),(gx,gy,24,20,0,8)): pygame.draw.polygon(surf,C_GROUND_SHADOW,_pts(rot_oval_pts(ox+10,oy+12,rx*S,ry*S,a,tp,n)))
        gp = _pts(rot_oval_pts(zx,zy,46*S,32*S,a,0.30,10)); pygame.draw.polygon(surf,(176,126,26),gp); pygame.draw.polygon(surf,(84,54,14),gp,1)
        for lx, hw in ((22*S,26*S),(2*S,30*S),(-18*S,24*S)): pygame.draw.lines(surf,(252,224,98),False,_pts(curved_stripe_pts(zx,zy,lx,hw,6*S,a)),_lw(5))
        pygame.draw.polygon(surf,(254,246,192),_pts(rot_oval_pts(zx-4,zy-6,20*S,10*S,a,0,8)))
        wa_b = (0.45 if self.phase>=2 else 0.30)+math.sin(self.anim_tick*(5.2 if self.phase>=2 else 2.8))*0.14
        for side in (-1,1):
            wa = a+math.pi+side*wa_b; wp = _pts(((self.x,self.y),(self.x+math.cos(wa+side*0.24)*56*S,self.y+math.sin(wa+side*0.24)*56*S),(self.x+math.cos(wa)*84*S,self.y+math.sin(wa)*84*S),(self.x+math.cos(wa-side*0.16)*52*S,self.y+math.sin(wa-side*0.16)*52*S)))
            pygame.draw.polygon(surf,(238,224,166),wp); pygame.draw.polygon(surf,(152,114,34),wp,1)
        tp = _pts(rot_oval_pts(self.x,self.y,30*S,20*S,a,0,8)); pygame.draw.polygon(surf,(216,166,36),tp); pygame.draw.polygon(surf,(88,56,14),tp,1)
        pygame.draw.polygon(surf,(254,244,184),_pts(rot_oval_pts(self.x-2,self.y-4,14*S,7*S,a,0,6)))
        oa = math.sin(self.anim_tick*2.2)*0.16
        for side in (-1,1):
            bx,by = gx+math.cos(a+side*0.42)*18*S, gy+math.sin(a+side*0.42)*18*S; mx,my = bx+math.cos(a+side*(0.45+oa))*22*S, by+math.sin(a+side*(0.45+oa))*22*S; tx,ty = bx+math.cos(a+side*(0.08+oa*0.7))*38*S, by+math.sin(a+side*(0.08+oa*0.7))*38*S
            pygame.draw.lines(surf,(78,48,12),False,[_pt(bx,by),_pt(mx,my),_pt(tx,ty)],_lw(8)); pygame.draw.lines(surf,(252,238,178),False,[_pt(bx,by),_pt(mx,my),_pt(tx,ty)],_lw(4))
            ak = a+side*0.58+math.sin(self.anim_tick+side)*0.15; ax1,ay1 = gx+math.cos(ak)*32*S, gy+math.sin(ak)*32*S
            pygame.draw.lines(surf,UI_GOLD,False,[_pt(gx,gy),_pt(ax1,ay1),_pt(ax1+math.cos(ak-side*0.45)*30*S,ay1+math.sin(ak-side*0.45)*30*S)],_lw(3))
        hp = _pts(rot_oval_pts(gx,gy,24*S,20*S,a,0,8)); pygame.draw.polygon(surf,(228,178,42),hp); pygame.draw.polygon(surf,(88,56,14),hp,1)
        for side in (-1,1):
            ex,ey = _pt(gx+math.cos(a+side*0.95)*14*S, gy+math.sin(a+side*0.95)*14*S)
            pygame.draw.rect(surf,(224,48,56) if self.phase>=2 else (42,20,12),(ex-2,ey-2,4,4)); safe_set_at(surf,ex-1,ey-1,(254,246,224))
        perp = a+1.5708
        for sc_p, fc_p in ((-14,-4),(0,6),(14,-4)):
            cxp,cyp = _pt(gx+math.cos(perp)*sc_p*S+ck*fc_p*S, gy+math.sin(perp)*sc_p*S+sk*fc_p*S)
            pygame.draw.rect(surf,(254,240,128),(cxp-2,cyp-2,4,4)); safe_set_at(surf,cxp,cyp,(218,54,62))
        if self.state != "captured":
            bw = _lr(166); bx, by = cp_l[0]-bw//2, cp_l[1]-_lr(132)
            pygame.draw.rect(surf,(34,24,16),(bx,by,bw,3))
            hr = max(0.0, self.hp/float(self.max_hp))
            if hr > 0: pygame.draw.rect(surf,UI_GOLD,(bx+1,by+1,max(1,int((bw-2)*hr)),1))
            pygame.draw.rect(surf,(254,244,186),(bx,by,bw,3),1)# ==================== POST-QUEEN TEASER SPIDER (MINI GOLIATH, 60-FPS CROPPED SHADOW!) ====================
SPIDER_CORNERS = [
    (MIN_X + 4, MIN_Y + 4,  1,  1),
    (MAX_X - 4, MIN_Y + 4, -1,  1),
    (MIN_X + 4, MAX_Y - 4,  1, -1),
    (MAX_X - 4, MAX_Y - 4, -1, -1),
]
_MINI_SP_LEGS = [
    (-1, 0,  6.5, -5.5, -0.58, 17, 23, 30, 0), ( 1, 0,  6.5,  5.5,  0.58, 17, 23, 30, 1),
    (-1, 1,  2.5, -6.5, -1.18, 16, 22, 29, 1), ( 1, 1,  2.5,  6.5,  1.18, 16, 22, 29, 0),
    (-1, 2, -2.0, -6.5, -1.85, 16, 22, 29, 0), ( 1, 2, -2.0,  6.5,  1.85, 16, 22, 29, 1),
    (-1, 3, -6.0, -5.5, -2.48, 19, 26, 34, 1), ( 1, 3, -6.0,  5.5,  2.48, 19, 26, 34, 0),
]

# 16-bit Goliath Birdeater palette matched to Apex Titan terrarium!
G_OUT, G_VOID, G_SHD = (12, 9, 12), (22, 15, 12), (34, 22, 16)
G_DARK, G_MID, G_LIT, G_HI = (54, 36, 24), (88, 60, 40), (126, 86, 56), (162, 118, 76)
G_COPPER, G_RUST, G_PATCH, G_URT = (154, 84, 44), (112, 68, 40), (68, 44, 28), (108, 62, 36)
G_LEG_S, G_LEG_D, G_LEG_M, G_LEG_H = (24, 16, 12), (44, 30, 20), (78, 54, 36), (120, 84, 54)
G_RING, G_RING_S, G_SCOP = (192, 158, 112), (128, 96, 66), (18, 12, 14)
G_CHEL_D, G_CHEL_M, G_FANG, G_FANG_E = (32, 22, 16), (62, 42, 30), (14, 10, 14), (88, 76, 84)
G_EYE_D, G_EYE_W, G_EYE_R = (6, 4, 8), (250, 244, 236), (242, 48, 60)

class TeaserSpider:
    def __init__(self, corner_idx=None, instant_hidden=False):
        self.base_scale = 1.06; self.scale = self.base_scale if instant_hidden else 0.42
        self.corner_idx = random.randint(0, 3) if corner_idx is None else (corner_idx % 4)
        cx, cy, dx_c, dy_c = SPIDER_CORNERS[self.corner_idx]
        self.cx, self.cy, self.dir_x, self.dir_y = float(cx), float(cy), dx_c, dy_c
        self.mid_ang = math.atan2(dy_c, dx_c)
        self.land_x = clamp_x(lerp(CAM_X, cx + dx_c * 140, 0.38), 115)
        self.land_y = clamp_y(lerp(CAM_Y, cy + dy_c * 140, 0.34), 125)
        rx_c, ry_c = self.land_x - CAM_X, self.land_y - CAM_Y; rd_c = max(1.0, math.hypot(rx_c, ry_c))
        self.ceil_x = clamp_x(self.land_x + (rx_c / rd_c) * 86.0, 20)
        self.ceil_y = clamp_y(self.land_y + (ry_c / rd_c) * 86.0 - 24.0, 20)
        self.descent_t, self.descent_dur = 0.0, 3.0
        self.x, self.y = self.ceil_x, self.ceil_y
        self.angle = self.mid_ang + math.pi
        self.state = "descending"; self.time_acc = self.state_timer = 0.0
        self.thread_alpha = 1.0; self.hide_blend = 0.0
        self.eye_blink_timer = random.uniform(1.4, 2.6); self.eye_glint = 0.0
        self.march_phase = self.bob_x = self.bob_y = self.sway_x = self.sway_y = 0.0

        self.web_radius = 96.0
        self.spoke_angs = [self.mid_ang + (k / 5.0 - 0.5) * (math.pi * 0.5) for k in range(6)]
        self.spokes = [[(self.cx, self.cy), (clamp_x(self.cx+math.cos(a)*self.web_radius, 3), clamp_y(self.cy+math.sin(a)*self.web_radius, 3)), False] for a in self.spoke_angs]
        self.ring_fracs = (0.26, 0.44, 0.62, 0.80, 0.97)
        self.arc_strands, self.weave_steps = [], []
        for si, sp in enumerate(self.spokes):
            self.weave_steps.append((sp[1][0], sp[1][1], "spoke", si))
            if si < len(self.spokes) - 1:
                ma = self.spoke_angs[si + 1]
                self.weave_steps.append((self.cx + math.cos(ma)*self.web_radius*0.36, self.cy + math.sin(ma)*self.web_radius*0.36, None, -1))
        sidx = 0
        for ri, rf in enumerate(self.ring_fracs):
            r = self.web_radius * rf
            order = range(5) if (ri % 2 == 0) else range(4, -1, -1)
            for k in order:
                a1, a2 = self.spoke_angs[k], self.spoke_angs[k + 1]
                if ri % 2 == 1: a1, a2 = a2, a1
                p1, p2 = (self.cx + math.cos(a1)*r, self.cy + math.sin(a1)*r), (self.cx + math.cos(a2)*r, self.cy + math.sin(a2)*r)
                am = (a1 + a2) * 0.5; pm = (self.cx + math.cos(am)*(r*0.90), self.cy + math.sin(am)*(r*0.90))
                self.arc_strands.append([(p1, pm, p2), False])
                self.weave_steps.append((p2[0], p2[1], "arc", sidx)); sidx += 1
        self.weave_idx = 0
        self.sh_rect, self.sh_tiers = self._bake_cropped_shadows()
        self.legs = []; self._init_legs()
        if instant_hidden:
            for sp in self.spokes: sp[2] = True
            for ar in self.arc_strands: ar[1] = True
            self.x, self.y = self.cx + math.cos(self.mid_ang)*20.0, self.cy + math.sin(self.mid_ang)*20.0
            self.angle = self.mid_ang; self.thread_alpha = 0.0; self.hide_blend = 1.0
            self.state = "hidden"; self.eye_glint = 0.8
            for leg in self.legs:
                ix, iy = self._get_ideal_foot(leg, 0.0, 0.58)
                leg["fx"] = leg["sx"] = leg["tx"] = ix; leg["fy"] = leg["sy"] = leg["ty"] = iy
        else:
            play_snd(snd_sp_descend, 300)

    def _bake_cropped_shadows(self):
        rl = _lr(self.web_radius) + 4; cxl, cyl = _pt(self.cx, self.cy)
        bx0, by0 = _pt(MIN_X + 2, MIN_Y + 2); bx1, by1 = _pt(MAX_X - 2, MAX_Y - 2)
        rect = pygame.Rect(max(bx0, cxl-rl), max(by0, cyl-rl), max(4, min(bx1, cxl+rl)-max(bx0, cxl-rl)), max(4, min(by1, cyl+rl)-max(by0, cyl-rl)))
        tiers = []
        for mult in (0.35, 0.68, 1.0):
            s = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
            for rf, al in ((1.02, 26), (0.84, 34), (0.66, 46), (0.48, 60), (0.32, 86), (0.19, 134)):
                r = self.web_radius * rf; pts = [(cxl - rect.x, cyl - rect.y)]
                for k in range(len(self.spoke_angs)):
                    a = self.spoke_angs[k]; px, py = _pt(self.cx + math.cos(a)*r, self.cy + math.sin(a)*r); pts.append((px - rect.x, py - rect.y))
                    if k < len(self.spoke_angs) - 1:
                        am = (a + self.spoke_angs[k + 1]) * 0.5
                        pmx, pmy = _pt(self.cx + math.cos(am)*(r*0.91), self.cy + math.sin(am)*(r*0.91)); pts.append((pmx - rect.x, pmy - rect.y))
                pygame.draw.polygon(s, (10, 8, 16, int(al * mult)), pts)
            tiers.append(s)
        return rect, tiers

    def _get_hip(self, leg):
        s = self.scale; ck, sk = math.cos(self.angle), math.sin(self.angle)
        return self.x + ck*leg["hf"]*s - sk*leg["hl"]*s, self.y + sk*leg["hf"]*s + ck*leg["hl"]*s
    def _get_ideal_foot(self, leg, lead=0.0, tuck=1.0):
        hx, hy = self._get_hip(leg); a = self.angle + leg["ra"]; r = leg["reach"]*self.scale*tuck
        return hx + math.cos(a)*r + math.cos(self.angle)*lead, hy + math.sin(a)*r + math.sin(self.angle)*lead
    def _init_legs(self):
        self.legs = []
        for side, idx, hf, hl, ra, l1, l2, reach, grp in _MINI_SP_LEGS:
            leg = {"side":side,"idx":idx,"hf":hf,"hl":hl,"ra":ra,"bl1":l1,"bl2":l2,"reach":reach,"grp":grp,"fx":0.,"fy":0.,"sx":0.,"sy":0.,"tx":0.,"ty":0.,"air":False,"t":0.,"lift":0.}
            ix, iy = self._get_ideal_foot(leg, 0.0, 0.72)
            leg["fx"]=leg["sx"]=leg["tx"]=ix; leg["fy"]=leg["sy"]=leg["ty"]=iy; self.legs.append(leg)
    def _update_legs(self, dt, spd, tuck=1.0):
        pspd = min(16.0, (spd / 24.0) + 3.0) if spd > 8.0 else 3.2
        lead = min(10.0*self.scale, (spd / pspd)*0.42) if spd > 8.0 else 0.0
        self.march_phase = (self.march_phase + pspd*dt) % 2.0; grp = int(self.march_phase) % 2
        sway = math.sin(self.march_phase*math.pi)*(1.2 if spd > 12.0 else 0.0)
        self.bob_x, self.bob_y = -math.sin(self.angle)*sway, math.cos(self.angle)*sway
        for leg in self.legs:
            hx, hy = self._get_hip(leg); l1, l2 = leg["bl1"]*self.scale, leg["bl2"]*self.scale
            ix, iy = self._get_ideal_foot(leg, lead, tuck)
            di, st, mr = math.hypot(ix-leg["fx"], iy-leg["fy"]), math.hypot(leg["fx"]-hx, leg["fy"]-hy), l1+l2-1.5
            if st > mr*1.45: leg["fx"], leg["fy"], leg["air"], leg["lift"] = ix, iy, False, 0.0; continue
            if not leg["air"] and ((leg["grp"]==grp and di > 6.5*self.scale) or st > mr):
                leg["air"], leg["t"], leg["sx"], leg["sy"], leg["tx"], leg["ty"] = True, 0.0, leg["fx"], leg["fy"], ix, iy
            if leg["air"]:
                leg["tx"], leg["ty"], leg["t"] = ix, iy, leg["t"] + pspd*1.45*dt
                if leg["t"] >= 1.0: leg["t"], leg["fx"], leg["fy"], leg["air"], leg["lift"] = 1.0, ix, iy, False, 0.0
                else: t = leg["t"]; ez = t*t*(3-2*t); leg["fx"], leg["fy"], leg["lift"] = lerp(leg["sx"],leg["tx"],ez), lerp(leg["sy"],leg["ty"],ez), math.sin(t*math.pi)*6.5*self.scale
    def _move_toward(self, tx, ty, spd_s, dt, dt60):
        dx, dy = tx - self.x, ty - self.y; d = math.hypot(dx, dy)
        if d < 1e-3: return 0.0
        self.angle = norm_angle(self.angle + norm_angle(math.atan2(dy, dx) - self.angle) * damp(0.24, dt60))
        step = min(d, spd_s * dt); self.x += (dx/d)*step; self.y += (dy/d)*step; return step / max(dt, 0.001)

    def update(self, dt):
        global autosave_needed
        dt60 = dt * 60.0; self.time_acc += dt
        if self.state == "descending":
            self.descent_t = min(1.0, self.descent_t + dt / self.descent_dur)
            ez = self.descent_t*self.descent_t*(3.0 - 2.0*self.descent_t); alt = 1.0 - ez
            self.scale = lerp(0.42, self.base_scale, ez)
            amp = math.sin(self.descent_t * math.pi)*0.65 + alt*0.55
            self.sway_x, self.sway_y = math.sin(self.time_acc*3.1)*32.0*amp, math.cos(self.time_acc*2.2)*16.0*amp
            self.x, self.y = lerp(self.ceil_x, self.land_x, ez) + self.sway_x, lerp(self.ceil_y, self.land_y, ez) + self.sway_y
            self.angle = norm_angle(self.mid_ang + math.pi + math.sin(self.time_acc*2.5)*0.55*alt)
            for leg in self.legs:
                ix, iy = self._get_ideal_foot(leg, 0.0, 0.70 + 0.14*math.sin(self.time_acc*6.2 + leg["idx"]))
                leg["fx"], leg["fy"], leg["lift"] = ix, iy, 3.0*alt
            if self.descent_t >= 1.0:
                self.scale = self.base_scale; self.x, self.y = self.land_x, self.land_y; self.sway_x = self.sway_y = 0.0
                self.state = "landing"; self.state_timer = 0.95; play_snd(snd_sp_step, 120)
                emit_particles(self.x, self.y + 4, (148, 128, 102), 12, 1.0)
                for leg in self.legs: leg["lift"] = 0.0
        elif self.state == "landing":
            self.state_timer -= dt; self.thread_alpha = max(0.0, self.thread_alpha - dt*1.8)
            tca = math.atan2(self.cy - self.y, self.cx - self.x)
            scan = math.sin(self.time_acc*6.5)*0.25 if self.state_timer > 0.40 else 0.0
            self.angle = norm_angle(self.angle + norm_angle(tca + scan - self.angle)*damp(0.14, dt60))
            self._update_legs(dt, 0.0, 1.0)
            if self.state_timer <= 0: self.state = "walking"; self.thread_alpha = 0.0
        elif self.state == "walking":
            wx, wy = self.cx + math.cos(self.mid_ang)*self.web_radius*0.72, self.cy + math.sin(self.mid_ang)*self.web_radius*0.72
            spd = self._move_toward(wx, wy, 128.0, dt, dt60); self._update_legs(dt, spd, 1.0)
            if math.hypot(wx - self.x, wy - self.y) < 12.0: self.state = "weaving"; self.weave_idx = 0
        elif self.state == "weaving":
            if self.weave_idx < len(self.weave_steps):
                tx, ty, act, idx = self.weave_steps[self.weave_idx]
                spd = self._move_toward(tx, ty, 152.0, dt, dt60); self._update_legs(dt, spd, 0.94)
                if math.hypot(tx - self.x, ty - self.y) < 9.0:
                    if act == "spoke": self.spokes[idx][2] = True; play_snd(snd_sp_web, 260)
                    elif act == "arc": self.arc_strands[idx][1] = True
                    self.weave_idx += 1
            else: self.state = "hiding"
        elif self.state == "hiding":
            hx_t, hy_t = self.cx + math.cos(self.mid_ang)*20.0, self.cy + math.sin(self.mid_ang)*20.0
            if math.hypot(hx_t - self.x, hy_t - self.y) > 5.0:
                spd = self._move_toward(hx_t, hy_t, 88.0, dt, dt60); self._update_legs(dt, spd, 0.82)
            else:
                self.angle = norm_angle(self.angle + norm_angle(self.mid_ang - self.angle)*damp(0.18, dt60))
                self.hide_blend = min(1.0, self.hide_blend + dt*1.4); self._update_legs(dt, 0.0, lerp(0.82, 0.58, self.hide_blend))
                if self.hide_blend >= 1.0 and abs(norm_angle(self.mid_ang - self.angle)) < 0.08:
                    self.state = "hidden"; self.eye_glint = 1.0; autosave_needed = True
        elif self.state == "hidden":
            self.eye_blink_timer -= dt
            if self.eye_blink_timer <= 0: self.eye_glint = 1.0; self.eye_blink_timer = random.uniform(1.8, 3.6)
            if self.eye_glint > 0: self.eye_glint = max(0.0, self.eye_glint - dt*1.15)
            for leg in self.legs:
                ix, iy = self._get_ideal_foot(leg, 0.0, 0.58)
                leg["fx"] += (ix - leg["fx"])*0.15; leg["fy"] += (iy - leg["fy"])*0.15; leg["lift"] = 0.0

    def draw_web_shadow_low(self, surf):
        built_n = sum(1 for sp in self.spokes if sp[2]) + sum(1 for ar in self.arc_strands if ar[1])
        if built_n <= 0: return
        prog = built_n / float(max(1, len(self.spokes) + len(self.arc_strands)))
        surf.blit(self.sh_tiers[2 if prog >= 0.72 else (1 if prog >= 0.34 else 0)], self.sh_rect.topleft)

    def draw_web_low(self, surf, soil_tint=DAY_TINT):
        sm = tint_rgb((214,212,224), (lerp(1,soil_tint[0],0.4), lerp(1,soil_tint[1],0.4), lerp(1,soil_tint[2],0.4)))
        sd = tint_rgb((152,148,168), (lerp(1,soil_tint[0],0.5), lerp(1,soil_tint[1],0.5), lerp(1,soil_tint[2],0.5)))
        for p0, p1, built in self.spokes:
            if built: pygame.draw.line(surf, sm, _pt(*p0), _pt(*p1), 1)
        for pts, built in self.arc_strands:
            if built: pygame.draw.lines(surf, sd, False, _pts(pts), 1)
        if self.state == "weaving" and self.weave_idx < len(self.weave_steps):
            sp_x, sp_y = self.x - math.cos(self.angle)*(14*self.scale), self.y - math.sin(self.angle)*(14*self.scale)
            anchor = (self.cx, self.cy) if self.weave_idx < 12 else self.weave_steps[max(0, self.weave_idx - 1)][:2]
            pygame.draw.line(surf, (236, 234, 244), _pt(*anchor), _pt(sp_x, sp_y), 1)

    def draw_overhead_thread_low(self, surf, soil_tint=DAY_TINT):
        if self.thread_alpha <= 0.02: return
        s = self.scale; ck, sk = math.cos(self.angle), math.sin(self.angle)
        sp_x, sp_y = self.x - ck*(12.0*s), self.y - sk*(12.0*s); tx, ty = self.ceil_x, self.ceil_y
        mx, my = (sp_x+tx)*0.5 - self.sway_x*0.16, (sp_y+ty)*0.5 - self.sway_y*0.16
        bg = tint_rgb((66, 54, 46), soil_tint)
        for i in range(8):
            t0, t1 = i/8.0, (i+1)/8.0
            p0 = ((1-t0)**2*sp_x + 2*(1-t0)*t0*mx + t0**2*tx, (1-t0)**2*sp_y + 2*(1-t0)*t0*my + t0**2*ty)
            p1 = ((1-t1)**2*sp_x + 2*(1-t1)*t1*mx + t1**2*tx, (1-t1)**2*sp_y + 2*(1-t1)*t1*my + t1**2*ty)
            fd = (1.0 - t0*0.78)*self.thread_alpha
            pygame.draw.line(surf, (int(lerp(bg[0],244,fd)), int(lerp(bg[1],242,fd)), int(lerp(bg[2],252,fd))), _pt(*p0), _pt(*p1), 1)

    def draw_spider_low(self, surf):
        s = self.scale; a = self.angle; ck, sk = math.cos(a), math.sin(a); cx, cy = self.x + self.bob_x, self.y + self.bob_y
        if self.state == "descending":
            alt = 1.0 - (self.descent_t*self.descent_t*(3.0 - 2.0*self.descent_t)); sh_r = _lr(lerp(5.5, 14.5, self.descent_t))
            sp_sh = _pt(self.land_x + self.sway_x*0.45, self.land_y + self.sway_y*0.45 + 6.0*alt)
            pygame.draw.ellipse(surf, C_GROUND_SHADOW, (sp_sh[0]-sh_r, sp_sh[1]-max(1,int(sh_r*0.65)), sh_r*2, max(2,int(sh_r*1.3))))
        dim = 1.0 - 0.56 * self.hide_blend
        def D(c): return (max(8, int(c[0]*dim)), max(6, int(c[1]*dim)), max(5, int(c[2]*dim)))
        c_out, c_l1, c_l2, c_rg = G_OUT, D(G_LEG_M), D(G_LEG_D), D(G_RING)
        c_cp, c_ab, c_urt, c_hi = D(G_MID), D(G_DARK), D(G_COPPER), D(G_HI)
        if self.state != "descending" and self.hide_blend < 0.85:
            pygame.draw.polygon(surf, C_GROUND_SHADOW, _pts(rot_oval_pts(cx-ck*11*s+4, cy-sk*11*s+6, 13*s, 10*s, a, n=8)))
            pygame.draw.polygon(surf, C_GROUND_SHADOW, _pts(rot_oval_pts(cx+ck*5*s+4, cy+sk*5*s+6, 8.5*s, 7.5*s, a, n=8)))
        for leg in self.legs:
            hx, hy = self._get_hip(leg); hx += self.bob_x; hy += self.bob_y; vis = leg["lift"]
            fx, fy = leg["fx"] - vis*0.35, leg["fy"] - vis*0.75
            jx, jy = solve_ik(hx, hy, fx, fy, leg["bl1"]*s, leg["bl2"]*s, -leg["side"] if leg["idx"]>=2 else leg["side"])
            ph, pj, pf = _pt(hx, hy), _pt(jx, jy), _pt(fx, fy)
            pygame.draw.line(surf, c_out, ph, pj, _lw(4.4*s)); pygame.draw.line(surf, c_l1, ph, pj, _lw(2.5*s))
            pygame.draw.line(surf, c_out, pj, pf, _lw(3.4*s)); pygame.draw.line(surf, c_l2, pj, pf, 1)
            if s > 0.55: safe_set_at(surf, pj[0], pj[1], c_rg)
        ax, ay = cx - ck*12.5*s, cy - sk*12.5*s; ab = _pts(rot_oval_pts(ax, ay, 13.0*s, 10.5*s, a, n=10))
        pygame.draw.polygon(surf, c_ab, ab); pygame.draw.polygon(surf, c_out, ab, 1)
        pygame.draw.polygon(surf, c_urt, _pts(rot_oval_pts(ax-ck*3.2*s, ay-sk*3.2*s, 6.2*s, 5.2*s, a, n=8)))
        safe_set_at(surf, (ax - 2.0*s)*_SI, (ay - 3.0*s)*_SI, c_hi)
        hx_c, hy_c = cx + ck*5.5*s, cy + sk*5.5*s; ch = _pts(rot_oval_pts(hx_c, hy_c, 8.8*s, 7.6*s, a, n=8))
        pygame.draw.polygon(surf, c_cp, ch); pygame.draw.polygon(surf, c_out, ch, 1)
        tw = math.sin(self.time_acc*11.0)*0.14
        for side in (-1, 1):
            pa = a + side*(0.42 + tw)
            pygame.draw.line(surf, c_l1, _pt(hx_c+ck*5*s+(-sk)*side*3.5*s, hy_c+sk*5*s+ck*side*3.5*s), _pt(hx_c+math.cos(pa)*14*s, hy_c+math.sin(pa)*14*s), _lw(2.6*s))
        if self.hide_blend < 0.5:
            for side in (-1, 1): e1 = _pt(hx_c+ck*6.8*s+(-sk)*side*2.4*s, hy_c+sk*6.8*s+ck*side*2.4*s); safe_set_at(surf, e1[0], e1[1], (255, 42, 54))

    def draw_hidden_eyes_low(self, surf):
        if self.hide_blend < 0.5: return
        s = self.scale; a = self.angle; ck, sk = math.cos(a), math.sin(a)
        hx_c, hy_c = self.x + ck*5.5*s, self.y + sk*5.5*s; fl = max(0.32, self.eye_glint)
        if self.eye_glint > 0.20:
            em = _pt(hx_c + ck*6.2*s, hy_c + sk*6.2*s)
            surf.blit(_eye_glow_surf, (em[0]-9, em[1]-9), special_flags=pygame.BLEND_RGB_ADD)
        cb = (255, int(24+44*fl), int(34+42*fl)) if fl > 0.55 else (int(255*fl), int(22*fl), int(32*fl))
        co = (int(235*fl), int(18*fl), int(30*fl))
        for side in (-1, 1):
            e1 = _pt(hx_c+ck*6.8*s+(-sk)*side*2.6*s, hy_c+sk*6.8*s+ck*side*2.6*s)
            e2 = _pt(hx_c+ck*5.0*s+(-sk)*side*5.2*s, hy_c+sk*5.0*s+ck*side*5.2*s)
            if fl > 0.65:
                pygame.draw.rect(surf, cb, (max(0,min(PW-2,e1[0])), max(0,min(PH-2,e1[1])), 2, 2)); safe_set_at(surf, e1[0], e1[1], (255, 210, 210))
            else: safe_set_at(surf, e1[0], e1[1], cb)
            safe_set_at(surf, e2[0], e2[1], co)

# ==================== SILK TRAP (3s WEB SNARE ON GROUND — MAGMA BURNS IT!) ====================
class SilkTrap:
    def __init__(self, x, y, rad=44.0):
        self.x, self.y, self.rad, self.life, self.max_life = clamp_x(x, 28), clamp_y(y, 28), float(rad), 14.0, 14.0
        self.ang0 = random.uniform(0, 6.28)
    def update(self, dt_sec): self.life -= dt_sec; return self.life > 0
    def draw_low(self, surf):
        f = max(0.0, min(1.0, self.life / 2.5)); cx, cy = _pt(self.x, self.y); r = _lr(self.rad)
        c1 = (int(lerp(92,228,f)), int(lerp(88,228,f)), int(lerp(104,242,f)))
        c2 = (int(lerp(72,172,f)), int(lerp(68,170,f)), int(lerp(86,192,f)))
        for k in range(6):
            a = self.ang0 + k*1.0472
            pygame.draw.line(surf, c1, (cx, cy), (int(cx+math.cos(a)*r), int(cy+math.sin(a)*r)), 1)
        pts = [(int(cx+math.cos(self.ang0+k*1.0472)*r*0.72), int(cy+math.sin(self.ang0+k*1.0472)*r*0.72)) for k in range(6)]
        pygame.draw.lines(surf, c2, True, pts, 1)
        pts2 = [(int(cx+math.cos(self.ang0+k*1.0472)*r*0.38), int(cy+math.sin(self.ang0+k*1.0472)*r*0.38)) for k in range(6)]
        pygame.draw.lines(surf, c1, True, pts2, 1)

# ==================== GOLIATH 16-BIT SPRITE BUILDERS & TARAGOLIATH BOSS (-15%, 3 PHASES, COCOON!) ====================
def _g_rot_ell(surf, cx, cy, rx, ry, ang, col, n=14):
    ca, sa = math.cos(ang), math.sin(ang)
    pygame.draw.polygon(surf, col, [(int(round(cx+math.cos(a)*rx*ca-math.sin(a)*ry*sa)), int(round(cy+math.cos(a)*rx*sa+math.sin(a)*ry*ca))) for a in ((i/n)*math.tau for i in range(n))])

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
    if sc:
        os_ = -ls*max(1.0, min(w1,w2)*0.26)
        pygame.draw.line(surf, sc, (int(x1+nx*os_),int(y1+ny*os_)), (int(x2+nx*os_),int(y2+ny*os_)), max(1,int(min(w1,w2)*0.36)))
    if rc:
        oh = ls*max(0.8, min(w1,w2)*0.24)
        pygame.draw.line(surf, rc, (int(x1+nx*oh),int(y1+ny*oh)), (int(x2+nx*oh),int(y2+ny*oh)), max(1,int(min(w1,w2)*0.28)))

def _build_goliath_sprites(sc=0.85):
    def _car(rx, ry):
        pad = 6; w, h = int(math.ceil((rx+pad)*2)), int(math.ceil((ry+pad)*2)); cx, cy = w*0.5, h*0.5
        s = pygame.Surface((w, h), pygame.SRCALPHA); rng = random.Random(101); irx, iry = 1.0/rx, 1.0/ry
        for py in range(h):
            dy, by = py - cy, py & 3
            for px in range(w):
                nu, nv = (px-cx)*irx, dy*iry; ang = math.atan2(nv, nu)
                sm = 1.0 + 0.06*math.cos(ang*4.0) - (0.05 if nu > 0.35 else 0.0)
                r2 = (nu*nu + nv*nv) / (sm*sm)
                if r2 > 1.18: continue
                if r2 > 1.0: s.set_at((px, py), G_OUT); continue
                shade = clamp(math.sqrt(max(0.0,1.0-r2))*0.78 + (nu*-0.45+nv*-0.82)*0.36 + 0.14, 0.0, 1.0)
                val = shade + (BAYER_4X4[by][px & 3]/16.0 - 0.5)*0.18
                if 0.07 < r2 < 0.88 and abs(math.sin((ang+0.12)*3.0)) < 0.085 and nu < 0.55: val -= 0.28
                if r2 > 0.82 and rng.random() < 0.45: s.set_at((px, py), G_COPPER if val > 0.38 else G_RUST); continue
                c = G_VOID if val<0.18 else (G_SHD if val<0.34 else (G_DARK if val<0.50 else (G_MID if val<0.68 else (G_LIT if val<0.84 else G_HI))))
                s.set_at((px, py), c)
        for ao in (-1.28,-0.68,0.68,1.28,-2.12,2.12,-2.65,2.65):
            p0, p1 = (cx+math.cos(ao)*2.6, cy+math.sin(ao)*2.2), (cx+math.cos(ao)*rx*0.74, cy+math.sin(ao)*ry*0.74)
            pygame.draw.line(s, G_OUT, (int(p0[0]),int(p0[1])), (int(p1[0]),int(p1[1])), 2)
            pygame.draw.line(s, G_HI, (int(p0[0]),int(p0[1]-1)), (int(p1[0]*0.72+p0[0]*0.28),int(p1[1]*0.72+p0[1]*0.28-1)), 1)
        pygame.draw.ellipse(s, G_OUT, (int(cx-3), int(cy-3), 3, 6))
        return s
    def _abd(rx, ry):
        pad = 6; w, h = int(math.ceil((rx+pad)*2)), int(math.ceil((ry+pad)*2)); cx, cy = w*0.5, h*0.5
        s = pygame.Surface((w, h), pygame.SRCALPHA); rng = random.Random(202); irx, iry = 1.0/rx, 1.0/ry
        for py in range(h):
            dy, by = py - cy, py & 3
            for px in range(w):
                nu, nv = (px-cx)*irx, dy*iry; r2 = nu*nu + nv*nv
                if r2 > 1.18: continue
                if r2 > 1.0: s.set_at((px, py), G_OUT); continue
                shade = clamp(math.sqrt(max(0.0,1.0-r2))*0.80 + (nu*-0.45+nv*-0.82)*0.38 + 0.14, 0.0, 1.0)
                d = (BAYER_4X4[by][px & 3]/16.0 - 0.5)*0.20; val = shade + d
                if nu < -0.14 and abs(nv) < 0.72 and ((nu+0.38)/0.44)**2 + (nv/0.48)**2 < 1.0 + d*0.7:
                    s.set_at((px, py), G_URT if val > 0.48 else G_PATCH); continue
                if rng.random() < 0.12: val -= 0.10
                c = G_VOID if val<0.19 else (G_SHD if val<0.36 else (G_DARK if val<0.52 else (G_MID if val<0.70 else (G_LIT if val<0.85 else G_HI))))
                s.set_at((px, py), c)
        return s
    return _car(20.0*sc, 17.2*sc), _abd(24.0*sc, 19.2*sc)

TG_CARAPACE, TG_ABDOMEN = _build_goliath_sprites(0.85)  # -15% size!

class GoliathLeg:
    def __init__(self, index, pair, side, local_root, rest_local, group, max_sector=0.30, sc=0.85):
        self.index, self.pair, self.side, self.group, self.max_sector, self.sc = index, pair, side, group, max_sector, sc
        self.local_root = (local_root[0]*sc, local_root[1]*sc)
        self.rest_local = (rest_local[0]*sc, rest_local[1]*sc)
        dx, dy = self.rest_local[0]-self.local_root[0], self.rest_local[1]-self.local_root[1]
        self.rest_angle, self.rest_dist = math.atan2(dy, dx), math.hypot(dx, dy)
        tl = self.rest_dist * 1.28; self.l1, self.l2, self.l3 = tl*0.38, tl*0.34, tl*0.28
        self.foot_x = self.foot_y = self.foot_z = self.start_x = self.start_y = self.target_x = self.target_y = 0.0
        self.stepping, self.pending_delay, self.step_progress, self.lift_height = False, -1.0, 0.0, 0.0
    def l2w(self, sp, lx, ly): c, s = math.cos(sp.angle), math.sin(sp.angle); return sp._lx + lx*c - ly*s, sp._ly + lx*s + ly*c
    def w2l(self, sp, wx, wy): dx, dy = wx - sp._lx, wy - sp._ly; c, s = math.cos(-sp.angle), math.sin(-sp.angle); return dx*c - dy*s, dx*s + dy*c
    def reset(self, sp):
        wx, wy = self.l2w(sp, *self.rest_local)
        self.foot_x = self.target_x = self.start_x = wx; self.foot_y = self.target_y = self.start_y = wy
        self.foot_z = self.lift_height = self.step_progress = 0.0; self.stepping, self.pending_delay = False, -1.0
    def clamp_s(self, sp, wx, wy):
        lx, ly = self.w2l(sp, wx, wy); dx, dy = lx - self.local_root[0], ly - self.local_root[1]
        ca = self.rest_angle + clamp(angle_diff(self.rest_angle, math.atan2(dy, dx)), -self.max_sector, self.max_sector)
        cd = clamp(math.hypot(dx, dy), self.rest_dist*0.66, self.rest_dist*1.15)
        return self.l2w(sp, self.local_root[0]+math.cos(ca)*cd, self.local_root[1]+math.sin(ca)*cd)
    def desired(self, sp, lead=0.14):
        rl = sp.angular_vel*(lead*1.15); cr, sr = math.cos(rl), math.sin(rl); lx, ly = self.rest_local
        wx, wy = self.clamp_s(sp, *self.l2w(sp, lx*cr-ly*sr, lx*sr+ly*cr))
        wx, wy = self.clamp_s(sp, wx + sp.vx*lead, wy + sp.vy*lead)
        for o in sp.legs:
            if o is self or o.side != self.side or abs(o.pair-self.pair) != 1: continue
            dx, dy = wx - o.foot_x, wy - o.foot_y; d = math.hypot(dx, dy)
            if 0.001 < d < 20.0: wx += (dx/d)*(20.0-d)*0.6; wy += (dy/d)*(20.0-d)*0.6
        return self.clamp_s(sp, wx, wy)
    def update(self, dt, sp, step_speed=7.8):
        if sp.state == 'eat' and self.pair == 1: self.stepping, self.pending_delay, self.lift_height = False, -1.0, 0.0; return
        if self.pending_delay >= 0.0 and not self.stepping:
            self.pending_delay -= dt
            if self.pending_delay <= 0.0:
                if sp.can_leg_lift(self): self.start_x, self.start_y, self.stepping, self.pending_delay, self.step_progress = self.foot_x, self.foot_y, True, -1.0, 0.0
                else: self.pending_delay = 0.015
        if self.stepping:
            self.step_progress += dt * step_speed
            if self.step_progress >= 1.0:
                self.step_progress, self.stepping, self.foot_x, self.foot_y, self.foot_z, self.lift_height = 1.0, False, self.target_x, self.target_y, 0.0, 0.0
                if self.pair == 1: play_snd(snd_sp_step, 140)
            else:
                st = ease_in_out_quint(self.step_progress)
                self.foot_x, self.foot_y = lerp(self.start_x, self.target_x, st), lerp(self.start_y, self.target_y, st)
                self.lift_height = (math.sin(self.step_progress*math.pi)**0.85)*(16.0*self.sc); self.foot_z = self.lift_height
        else:
            cx, cy = self.clamp_s(sp, self.foot_x, self.foot_y)
            if math.hypot(cx - self.foot_x, cy - self.foot_y) > 1.4:
                self.foot_x, self.foot_y = lerp(self.foot_x, cx, min(1.0, dt*8.0)), lerp(self.foot_y, cy, min(1.0, dt*8.0))
            self.foot_z = self.lift_height = 0.0
    def pose_3d(self, sp, body_z, pitch, roll):
        c, s = math.cos(sp.angle), math.sin(sp.angle); lx, ly = self.local_root; sc = self.sc
        rx, ry = sp._lx + (lx*c - ly*s)*sp.leg_spread_scale, sp._ly + (lx*s + ly*c)*sp.leg_spread_scale
        root3d = (rx, ry, max(4.0, body_z + lx*0.14*pitch + ly*0.18*roll))
        fx, fy, fz = self.foot_x, self.foot_y, self.foot_z
        if sp.state == 'jump':
            lrx, lry = self.rest_local
            if sp.vz > 90: fz = max(0, body_z - (22 if self.pair>=3 else 8))
            elif sp.vz < -50: fz = max(0, body_z - (28 if self.pair<=2 else 10))
            else: fz = max(0, body_z - 14)
            fx, fy = self.l2w(sp, lrx*sp.air_leg_pose, lry*sp.air_leg_pose)
        elif sp.state == 'fall':
            br = clamp((sp.fall_u - 0.65)/0.35, 0, 1); be = br*br*(3-2*br); fl = math.sin(sp.fall_t*26+self.index*1.35)*(1-be)*9.5; fs = lerp(0.76, 1.09, be)
            fx, fy = self.l2w(sp, self.rest_local[0]*fs + fl*0.4, self.rest_local[1]*fs + self.side*fl); fz = lerp(14, 0, be)
        fb = sp.breath_phase*0.035 + (0.36 if sp.state=='crouch' else (0.52 if sp.state=='rear_up' and self.pair==1 else (0.28 if sp.state=='land' else (-0.14 if sp.state=='jump' else (0.25*(self.lift_height/14.0) if self.stepping else 0.0)))))
        foot3d = (fx, fy, fz); j1, j2 = solve_3seg_ik_25d(root3d, foot3d, self.l1, self.l2, self.l3, fb)
        if sp.state == 'rear_up' and self.pair == 1:
            # Raise front pair menacingly upward!
            j1 = (j1[0], j1[1], j1[2] + 18*sc); j2 = (j2[0], j2[1], j2[2] + 28*sc); foot3d = (foot3d[0], foot3d[1], foot3d[2] + 34*sc)
        elif sp.state == 'cocoon_climb':
            # Rear legs reach up toward camera wrapping the scorpion cocoon!
            wv = math.sin(sp.time_acc*14.0 + self.side*1.5)*6.0
            if self.pair in (3, 4):
                foot3d = (sp.cocoon_wx*_SI + wv, sp.cocoon_wy*_SI - 28.0, 26.0)
                j1 = (root3d[0], root3d[1], root3d[2] + 18.0)
                j2 = ((root3d[0]+foot3d[0])*0.5, (root3d[1]+foot3d[1])*0.5, 28.0)
        elif sp.state == 'eat' and self.pair == 1:
            ph = sp.eat_phase*1.45 + (0 if self.side<0 else math.pi); gr, lf = math.sin(ph), max(0, math.cos(ph))
            def lw(a,b,d,tl): sx,sy,sz = scale_vec_to_len(a,b,d,tl); return sx*c-sy*s, sx*s+sy*c, sz
            d1 = lw(23+gr*3.5, self.side*(26+gr*2), 6+lf*2, self.l1); ej1 = (root3d[0]+d1[0], root3d[1]+d1[1], max(5,root3d[2]+d1[2]))
            d2 = lw(26+gr*3, self.side*(-10+gr*3), -11+lf*1.5, self.l2); ej2 = (ej1[0]+d2[0], ej1[1]+d2[1], max(4,ej1[2]+d2[2]))
            d3 = lw(-19-gr*2.5, self.side*(-10-gr*3.5), -6.5-lf, self.l3); ef = (ej2[0]+d3[0], ej2[1]+d3[1], max(2,ej2[2]+d3[2]))
            b = ease_in_out_quint(sp.eat_blend); j1, j2, foot3d = lerp_3d(j1,ej1,b), lerp_3d(j2,ej2,b), lerp_3d(foot3d,ef,b)
        return root3d, j1, j2, foot3d

class TaraGoliathBoss:
    """Ultimate Secret Boss: 3 Phases, -15% size, Silk Trail, Web Shot, Pounce, Phase 3 Cocoon Suspension!"""
    is_golden_queen = False; is_taragoliath = True
    def __init__(self, wx, wy):
        self.spec = {"id":100,"name":"TARAGOLIATH","c_main":(214,108,58),"c_dark":(104,52,32),"c_glow":(248,176,92),"c_core":(254,238,196),"c_chassis":(36,24,18),"c_metal":(168,128,88),"c_spring":(192,158,112),"c_spark":(242,168,92),"scale_w":1.0}
        self.sc = 0.85; self.scale = 0.85; self.growth_factor = 1.0
        self._lx, self._ly, self.z, self.base_z = float(wx)*_SI, float(wy)*_SI, 0.0, 14.0*self.sc
        self.vx = self.vy = self.vz = 0.0; self.angle = math.pi*0.5; self.angular_vel = 0.0
        self.abdomen_angle = self.angle; self.abdomen_pulse = self.breath_t = self.breath_phase = 0.0
        self.body_pitch = self.body_roll = self.body_sway_z = 0.0; self.time_acc = 0.0
        self.max_hp = 480.0; self.hp = self.max_hp; self.phase = 1; self.phase2_drop_done = False
        self.state = 'fall'; self.state_timer = 0.0; self.land_from_fall = False; self.land_duration = 0.36
        self.leg_spread_scale = self.air_leg_pose = 1.0; self.eat_blend = 0.0; self.telegraph_timer = 0.0
        self.fall_t = self.fall_u = 0.0; self.fall_lead_duration = 0.24; self.fall_air_duration = 0.58
        self.jump_cd = 3.8; self.web_shot_cd = 4.6; self.bite_cd = 0.0; self.ant_eat_cd = 10.0; self.rear_cd = 9.0
        self.silk_drop_cd = 2.6; self.stun_timer = 0.0; self.eat_timer = 0.0; self.eat_ant = None; self.eat_phase = 0.0
        self.cocoon_wx = wx; self.cocoon_wy = wy; self.cocoon_feed_burst = 0
        self.jump_target = (self._lx, self._ly); self.target_x, self.target_y = self._lx, self._ly
        self.last_seen_pos = None; self.flank_dir = random.choice((-1, 1)); self.flank_flip_cd = 3.5
        self.shockwave_t = -1.0; self.shockwave_dur = 0.44; self.shockwave_x = self._lx; self.shockwave_y = self._ly
        self.carapace_base, self.abdomen_base = TG_CARAPACE, TG_ABDOMEN
        specs = ((1,10.,-9.,80.,-29.,0,.26),(1,10.,9.,80.,29.,1,.26),(2,4.4,-11.,50.,-64.,1,.34),(2,4.4,11.,50.,64.,0,.34),
                 (3,-2.,-11.,-8.,-70.,0,.34),(3,-2.,11.,-8.,70.,1,.34),(4,-8.,-9.5,-54.,-56.,1,.30),(4,-8.,9.5,-54.,56.,0,.30))
        self.legs = [GoliathLeg(i, p, 1 if ry>0 else -1, (rx,ry), (tx,ty), g, ma, self.sc) for i,(p,rx,ry,tx,ty,g,ma) in enumerate(specs)]
        for lg in self.legs: lg.reset(self)
        self.active_group = 0
        # Optimized pre-allocated buffers (ZERO full-screen BLEND_RGBA_MULT on shadow!)
        self.fall_buf_size = 210
        self.fall_buffer = pygame.Surface((self.fall_buf_size, self.fall_buf_size), pygame.SRCALPHA)
        self.ring_surf = pygame.Surface((200, 180), pygame.SRCALPHA)
        self.wind_surf = pygame.Surface((240, 240), pygame.SRCALPHA)
        self.shadow_hi_size = 216; self.shadow_lo_size = 108; self.shadow_ck = (1, 0, 1)
        self.shadow_lo = pygame.Surface((108, 108)).convert()
        self.shadow_hi = pygame.Surface((216, 216)).convert(); self.shadow_hi.set_colorkey(self.shadow_ck)
        rng_w = random.Random(77)
        self.wind_streaks = [(rng_w.uniform(0, math.tau), rng_w.uniform(18, 48), rng_w.uniform(14, 34)) for _ in range(12)]
        play_snd(snd_sp_descend); play_snd(snd_sp_hiss)

    @property
    def x(self): return self._lx * PX
    @property
    def y(self): return self._ly * PX

    def can_leg_lift(self, leg):
        if sum(1 for l in self.legs if not l.stepping) <= 4: return False
        for o in self.legs:
            if o is leg or not o.stepping: continue
            if o.pair == leg.pair or (o.side == leg.side and abs(o.pair - leg.pair) == 1): return False
        return True

    def _fall_pose_at_u(self, u):
        u = clamp(u, 0.0, 1.0); df = 0.25*u + 0.75*(u*u); z = 250.0*(1.0 - df)
        return z, 400.0/max(1.0, 400.0-z), -20.0*(z/250.0), -148.0*(z/250.0)

    def _release_ant(self):
        if self.eat_ant is not None: self.eat_ant.captured_by_boss = False; self.eat_ant.respawn(); self.eat_ant = None
        self.eat_blend = self.eat_timer = 0.0

    def take_stinger_hit(self, damage=4):
        if self.state in ('fall', 'captured', 'cocoon_climb'): return
        self.hp = max(0.0, self.hp - damage); add_shake(10); haptic(120); spill_blood(self.x, self.y, self.spec["c_main"], 8)
        spawn_float_text(self.x, self.y - 78, f"-{int(damage)}", (248, 224, 128), 0.9, 34)
        if self.hp <= 0: self._release_ant(); self.state = "captured"; scorpion.trigger_boss_feast(self)

    def take_slam_hit(self, is_magma=False, dmg_mult=1.0):
        if self.state in ('fall', 'captured', 'cocoon_climb'): return
        dmg, inter = int(round((16 if is_magma else 12)*dmg_mult)), (self.state in ('crouch', 'eat', 'rear_up'))
        if inter: dmg += 6; self._release_ant(); self.state = 'idle'; self.telegraph_timer = 0.0; emit_particles(self.x, self.y, UI_GOLD, 16, 1.2)
        self.hp = max(0.0, self.hp - dmg); self.stun_timer = max(self.stun_timer, 1.15); add_shake(20); haptic(210)
        spill_blood(self.x, self.y, self.spec["c_main"], 16)
        spawn_float_text(self.x, self.y - 84, f"INTERRUPT! -{dmg}" if inter else f"-{dmg} STUN!", UI_GOLD if inter else (244, 186, 92), 1.02, 50)
        if self.hp <= 0: self._release_ant(); self.state = "captured"; scorpion.trigger_boss_feast(self)

    def take_leap_hit(self, is_magma=False, dmg_mult=1.0):
        if self.state in ('fall', 'captured', 'cocoon_climb'): return
        dmg = int(round((30 if is_magma else 22)*dmg_mult))
        if self.state in ('crouch', 'eat', 'rear_up'): dmg += 8; self._release_ant(); self.state = 'idle'; self.telegraph_timer = 0.0
        self.hp = max(0.0, self.hp - dmg); self.stun_timer = max(self.stun_timer, 1.45)
        spill_blood(self.x, self.y, self.spec["c_main"], 22, 6.2)
        spawn_float_text(self.x, self.y - 90, f"AMBUSH! -{dmg} STUN!", (248, 86, 98), 1.14, 58)
        if self.hp <= 0: self._release_ant(); self.state = "captured"; scorpion.trigger_boss_feast(self)

    def _fire_web_shot(self, px, py):
        ang = math.atan2(py - self.y, px - self.x)
        offsets = (-0.24, 0.0, 0.24) if self.phase >= 2 else (0.0,)
        for off in offsets:
            a = ang + off; spider_projectiles.append([self.x, self.y, math.cos(a)*7.6, math.sin(a)*7.6, 110.0])
        play_snd(snd_sp_web)

    def _check_phases(self):
        if self.phase == 1 and self.hp <= self.max_hp * 0.65:
            self.phase = 2; play_snd(snd_sp_hiss); add_shake(20); haptic(250, 240)
            shockwaves.append([self.x, self.y, 10, 260, (242, 138, 64)])
            spawn_float_text(self.x, self.y - 92, "PHASE 2: BROOD WRATH!", (248, 168, 82), 1.16, 72)
            self.state, self.state_timer = 'rear_up', 1.15
        elif self.phase == 2 and self.hp <= self.max_hp * 0.30:
            self.phase = 3; play_snd(snd_sp_hiss); play_snd(snd_charge); add_shake(26); haptic(320, 255)
            shockwaves.append([self.x, self.y, 12, 310, (238, 56, 72)])
            spawn_float_text(self.x, self.y - 96, "PHASE 3: NIGHTMARE!", (248, 72, 82), 1.22, 78)
            self.state, self.state_timer = 'rear_up', 1.25

    def update(self, px, py, ants_list, player, dt60=1.0):
        if self.state == "captured" or self.hp <= 0: return
        dt = max(0.001, min(0.05, dt60 / 60.0)); prev_a = self.angle
        self.time_acc += dt; self.eat_phase += dt*9.5; self.breath_t += dt*2.4; self.breath_phase = math.sin(self.breath_t)
        for attr in ("bite_cd","jump_cd","web_shot_cd","ant_eat_cd","rear_cd","silk_drop_cd","flank_flip_cd"):
            v = getattr(self, attr)
            if v > 0: setattr(self, attr, max(0.0, v - dt))
        if self.telegraph_timer > 0: self.telegraph_timer = max(0.0, self.telegraph_timer - dt60)
        if self.shockwave_t >= 0.0:
            self.shockwave_t += dt
            if self.shockwave_t >= self.shockwave_dur: self.shockwave_t = -1.0

        min_lx, max_lx = (MIN_X + 68)*_SI, (MAX_X - 68)*_SI
        min_ly, max_ly = (MIN_Y + 68)*_SI, (MAX_Y - 68)*_SI
        px_l, py_l = px*_SI, py*_SI

        if self.state == 'fall':
            self.fall_t += dt
            self.fall_u = 0.0 if self.fall_t < self.fall_lead_duration else clamp((self.fall_t-self.fall_lead_duration)/self.fall_air_duration, 0, 1)
            if self.fall_u >= 1.0:
                self.state, self.land_from_fall, self.land_duration, self.state_timer = 'land', True, 0.36, 0.36
                self.leg_spread_scale, self.body_sway_z = 0.80, -10.0; self.abdomen_angle = self.angle
                self.shockwave_t, self.shockwave_x, self.shockwave_y = 0.0, self._lx, self._ly
                add_shake(28); haptic(340, 255); play_snd(snd_sp_drop)
                emit_particles(self.x, self.y, (164, 138, 104), 28, 1.55)
                spawn_float_text(self.x, self.y - 88, "TARAGOLIATH!", (242, 138, 68), 1.26, 84)
                for lg in self.legs: lg.reset(self)
                if not player.is_burrowed and player.leap_state != "leaping" and player.cocoon_timer <= 0 and player.hits_circle(self.x, self.y, 130):
                    player.take_damage(36.0, True, "TARAGOLIATH")
            elif self.fall_u > 0.0:
                self.angle += math.sin(self.fall_u*5.0)*dt*0.55
                self.abdomen_angle = self.angle + math.sin(self.fall_u*9.0)*0.14*(1.0-self.fall_u)
            return

        if self.stun_timer > 0:
            self.stun_timer = max(0.0, self.stun_timer - dt); self.vx *= 0.80; self.vy *= 0.80; return
        self._check_phases()

        if self.state == 'rear_up':
            self.state_timer -= dt; self.vx *= 0.78; self.vy *= 0.78; self.telegraph_timer = 15.0
            self.angle = norm_angle(self.angle + norm_angle(math.atan2(py_l-self._ly, px_l-self._lx) - self.angle)*min(1.0, dt*8.0))
            if self.state_timer <= 0:
                play_snd(snd_slam); add_shake(20); haptic(220, 240)
                shockwaves.append([self.x, self.y, 10, 195, (238, 118, 62)])
                if not player.is_burrowed and player.hits_circle(self.x, self.y, 180): player.take_damage(22.0, True, "TARAGOLIATH")
                self.rear_cd = 9.0; self.telegraph_timer = 0.0
                if self.phase == 2 and not self.phase2_drop_done:
                    self.phase2_drop_done = True; self.state = 'fall'; self.fall_t = self.fall_u = 0.0
                    self._lx, self._ly = clamp(px_l, min_lx, max_lx), clamp(py_l, min_ly, max_ly)
                    play_snd(snd_sp_descend)
                else: self.state = 'idle'
            return

        # Phase 3 special: climb up on hind legs wrapping scorpion into dangling silk cocoon!
        if self.state == 'cocoon_climb':
            self.state_timer -= dt
            emit_particles(self.cocoon_wx + random.uniform(-22, 22), self.cocoon_wy + random.uniform(-22, 22), (242, 240, 252), 2, 0.7)
            if self.state_timer <= 0:
                # Drops back to ground & goes into a feeding burst on ants while player hangs 10s!
                self.state = 'idle'; self.cocoon_feed_burst = 3; self.ant_eat_cd = 0.0
                play_snd(snd_sp_drop); add_shake(14)
                for lg in self.legs: lg.reset(self)
            return

        if self.state == 'crouch':
            self.state_timer -= dt; self.vx *= 0.80; self.vy *= 0.80; self.telegraph_timer = max(1.0, self.state_timer*60.0)
            self.angle += angle_diff(self.angle, math.atan2(self.jump_target[1]-self._ly, self.jump_target[0]-self._lx))*min(1.0, dt*11.0)
            self.leg_spread_scale = lerp(self.leg_spread_scale, 0.78, dt*10.0)
            self.body_sway_z = lerp(self.body_sway_z, -7.2, dt*12.0)
            if self.state_timer <= 0.0:
                self.state = 'jump'; self.telegraph_timer = 0.0; play_snd(snd_sp_pounce)
                dx, dy = self.jump_target[0]-self._lx, self.jump_target[1]-self._ly
                dist = clamp(math.hypot(dx, dy), 50.0, 180.0); ang = math.atan2(dy, dx); ft = 0.48
                self.vx, self.vy, self.vz = (math.cos(ang)*dist)/ft, (math.sin(ang)*dist)/ft, 305.0
                self.leg_spread_scale, self.air_leg_pose = 1.0, 0.96
                for lg in self.legs: lg.stepping, lg.pending_delay = False, -1.0
        elif self.state == 'jump':
            self._lx += self.vx*dt; self._ly += self.vy*dt; self.z += self.vz*dt; self.vz -= 1240.0*dt; self.body_sway_z = 0.0
            self.air_leg_pose = lerp(self.air_leg_pose, 0.90 if self.vz > 0 else 1.05, dt*5.5)
            for lg in self.legs: lg.foot_x, lg.foot_y = lg.l2w(self, *lg.rest_local)
            if self.z <= 0.0:
                self.z = self.vz = 0.0; self.vx *= 0.18; self.vy *= 0.18
                self.shockwave_t, self.shockwave_x, self.shockwave_y = 0.0, self._lx, self._ly
                add_shake(20); haptic(230, 245); play_snd(snd_slam)
                emit_particles(self.x, self.y, (148, 128, 102), 18, 1.35)
                if not player.is_burrowed and player.leap_state != "leaping" and player.cocoon_timer <= 0 and player.hits_circle(self.x, self.y, 108):
                    if self.phase >= 3:
                        # Successful Phase 3 POUNCE triggers the SILK COCOON SUSPENSION!
                        self.cocoon_wx, self.cocoon_wy = player.segments[0].x, player.segments[0].y
                        player.start_cocoon(10.0)
                        self.state, self.state_timer = 'cocoon_climb', 1.35
                        return
                    player.take_damage(34.0 if self.phase >= 2 else 30.0, True, "TARAGOLIATH")
                self.state, self.land_from_fall, self.land_duration, self.state_timer = 'land', False, 0.24, 0.24
                self.leg_spread_scale, self.body_sway_z, self.air_leg_pose = 0.84, -7.8, 1.0
        elif self.state == 'land':
            self.state_timer -= dt; self.vx *= 0.82; self.vy *= 0.82; self._lx += self.vx*dt; self._ly += self.vy*dt
            if self.land_from_fall:
                p = 1.0 - clamp(self.state_timer/max(0.001, self.land_duration), 0, 1)
                self.body_sway_z = -10.0*math.exp(-5.0*p)*math.cos(p*math.pi*2.1)
                self.leg_spread_scale = 1.0 - 0.20*math.exp(-4.5*p)*math.cos(p*math.pi*2.0)
            else:
                self.leg_spread_scale = lerp(self.leg_spread_scale, 1.0, dt*9.0); self.body_sway_z = lerp(self.body_sway_z, 0.0, dt*8.0)
            if self.state_timer <= 0: self.state, self.land_from_fall, self.leg_spread_scale, self.body_sway_z = 'idle', False, 1.0, 0.0
        elif self.state == 'eat':
            self.vx *= 0.75; self.vy *= 0.75; self.eat_blend = min(1.0, self.eat_blend + dt*4.8); self.eat_timer -= dt
            self.abdomen_pulse = math.sin(self.eat_phase*0.85)*0.07; self.body_sway_z = math.sin(self.eat_phase*0.85)*1.2
            if self.eat_ant is not None:
                self.eat_ant.x = (self._lx + math.cos(self.angle)*28.0)*PX; self.eat_ant.y = (self._ly + math.sin(self.angle)*28.0)*PX
                if random.random() < 0.08*dt60: play_snd(snd_chew); emit_particles(self.eat_ant.x, self.eat_ant.y, self.eat_ant.blood_col, 3, 0.6)
            if self.eat_timer <= 0:
                heal = 34.0 if self.cocoon_feed_burst > 0 else 22.0
                self.hp = min(self.max_hp, self.hp + heal); spawn_float_text(self.x, self.y - 76, f"GOLIATH +{int(heal)} HP", (238, 174, 86), 0.90, 42)
                self._release_ant()
                if self.cocoon_feed_burst > 0:
                    self.cocoon_feed_burst -= 1; self.ant_eat_cd = 0.6
                else:
                    self.ant_eat_cd = 8.5 if self.phase >= 2 else 14.0
                self.abdomen_pulse = 0.0; self.state = 'idle'
        else:
            # ---- ADVANCED PREDATORY AI (STALK / FLANK / WEB TRAILS / COCOON FEEDING) ----
            if self.flank_flip_cd <= 0: self.flank_dir = -self.flank_dir; self.flank_flip_cd = random.uniform(2.8, 5.2)
            # Drop sticky silk trap patches on the ground while stalking/walking!
            if self.state == 'walk' and self.silk_drop_cd <= 0 and len(silk_traps) < (10 if self.phase >= 2 else 6):
                silk_traps.append(SilkTrap(self.x - math.cos(self.angle)*38, self.y - math.sin(self.angle)*38, 46.0 if self.phase >= 2 else 42.0))
                play_snd(snd_sp_web, 260)
                self.silk_drop_cd = random.uniform(1.9, 3.0) if self.phase >= 2 else random.uniform(2.8, 4.4)

            wants_ant = ((self.cocoon_feed_burst > 0 and player.cocoon_timer > 0) or (self.ant_eat_cd <= 0 and self.hp < self.max_hp * 0.78))
            av = [a for a in ants_list if a.is_visible()]
            if wants_ant and av:
                ca = min(av, key=lambda a: math.hypot(a.x - self.x, a.y - self.y))
                self.target_x, self.target_y = ca.x*_SI, ca.y*_SI
                if math.hypot(self.target_x - self._lx, self.target_y - self._ly) < 36.0:
                    ca.captured_by_boss = True
                    if ca.carrying_nugget and ca in ca.carrying_nugget.carriers: ca.carrying_nugget.carriers.remove(ca); ca.carrying_nugget = None
                    if ca.carrying_ball and ca in ca.carrying_ball.carriers: ca.carrying_ball.carriers.remove(ca); ca.carrying_ball = None
                    self.eat_ant = ca; self.eat_timer = 1.65 if self.cocoon_feed_burst > 0 else 2.4; self.eat_blend = 0.0
                    self.state = 'eat'; play_snd(snd_tear); return
            elif not player.is_burrowed and player.cocoon_timer <= 0:
                self.last_seen_pos = (px_l, py_l); dp = math.hypot(px_l - self._lx, py_l - self._ly)
                # Flank/stalk angle approach instead of robotic straight line!
                if dp > 95.0:
                    to_p = math.atan2(py_l - self._ly, px_l - self._lx) + self.flank_dir * 0.42
                    self.target_x = clamp(px_l - math.cos(to_p)*36.0, min_lx, max_lx)
                    self.target_y = clamp(py_l - math.sin(to_p)*36.0, min_ly, max_ly)
                else: self.target_x, self.target_y = px_l, py_l
                # Attack choices
                if self.phase >= 2 and dp < 68.0 and self.rear_cd <= 0:
                    self.state, self.state_timer = 'rear_up', 0.95; play_snd(snd_sp_hiss); spawn_float_text(self.x, self.y-88, "TREMOR!", (248,148,68), 1.0, 36)
                elif 62.0 < dp < 178.0 and self.jump_cd <= 0:
                    lead_x, lead_y = px_l + math.cos(player.segments[0].angle)*16, py_l + math.sin(player.segments[0].angle)*16
                    self.state, self.state_timer = 'crouch', (0.48 if self.phase >= 3 else (0.54 if self.phase == 2 else 0.62))
                    self.jump_target = (clamp(lead_x, min_lx, max_lx), clamp(lead_y, min_ly, max_ly))
                    self.jump_cd = random.uniform(3.2, 4.4) if self.phase >= 3 else (random.uniform(3.9, 5.2) if self.phase == 2 else random.uniform(4.8, 6.4))
                    play_snd(snd_sp_hiss); spawn_float_text(self.x, self.y-86, "COCOON POUNCE!" if self.phase>=3 else "POUNCE!", (248, 72, 82), 1.04, 38)
                    for lg in self.legs: lg.pending_delay = -1.0
                elif 90.0 < dp < 250.0 and self.web_shot_cd <= 0:
                    self._fire_web_shot(px, py)
                    self.web_shot_cd = random.uniform(3.8, 5.4) if self.phase >= 2 else random.uniform(5.2, 7.2)
                elif dp < 48.0 and self.bite_cd <= 0 and player.leap_state != "leaping":
                    self.bite_cd = 1.25; player.take_damage(28.0 if self.phase>=2 else 24.0, True, "TARAGOLIATH")
                    play_snd(snd_sp_bite); spawn_float_text(px, py-34, "FANG BITE!", (248, 92, 92), 0.94, 34)
            else:
                # Player burrowed or cocooned: patrol & plant silk traps near last seen spot!
                if self.last_seen_pos is not None:
                    self.target_x, self.target_y = self.last_seen_pos
                    if math.hypot(self.target_x - self._lx, self.target_y - self._ly) < 28.0:
                        self.last_seen_pos = None
                        if len(silk_traps) < 9: silk_traps.append(SilkTrap(self.x, self.y, 48.0)); play_snd(snd_sp_web)
                elif math.hypot(self.target_x - self._lx, self.target_y - self._ly) < 28.0:
                    self.target_x, self.target_y = random.uniform(min_lx, max_lx), random.uniform(min_ly, max_ly)

            if self.state not in ('crouch', 'eat', 'rear_up'):
                dx, dy = self.target_x - self._lx, self.target_y - self._ly; dist = math.hypot(dx, dy)
                if dist > 15.0:
                    self.state = 'walk'; diff = angle_diff(self.angle, math.atan2(dy, dx))
                    self.angle += diff * min(1.0, dt*(6.2 if self.phase>=2 else 5.2))
                    base_s = 112.0 if self.phase >= 3 else (98.0 if self.phase == 2 else 86.0)
                    spd = min(base_s, dist*2.0) * max(0.20, math.cos(diff))
                    self.vx = lerp(self.vx, math.cos(self.angle)*spd, dt*6.0); self.vy = lerp(self.vy, math.sin(self.angle)*spd, dt*6.0)
                else: self.state = 'idle'; self.vx *= 0.80; self.vy *= 0.80
                self._lx += self.vx*dt; self._ly += self.vy*dt; self.leg_spread_scale = lerp(self.leg_spread_scale, 1.0, dt*8.0)

        self.angular_vel = lerp(self.angular_vel, angle_diff(prev_a, self.angle)/dt, min(1.0, dt*10.0))
        self._lx, self._ly = clamp(self._lx, min_lx, max_lx), clamp(self._ly, min_ly, max_ly)
        self.abdomen_angle += angle_diff(self.abdomen_angle, self.angle)*min(1.0, dt*3.8)
        if self.state != 'jump':
            it = abs(self.angular_vel) > 0.35
            for lg in self.legs: lg.update(dt, self, 8.2 if (self.state=='walk' or it) else 6.0)
            if not any(l.stepping or l.pending_delay >= 0.0 for l in self.legs):
                st = 9.2 if it else (11.2 if self.state=='walk' else 17.5); gn = [False, False]
                for lg in self.legs:
                    if self.state=='eat' and lg.pair==1: continue
                    dx, dy = lg.desired(self, 0.14)
                    if math.hypot(dx - lg.foot_x, dy - lg.foot_y) > st: gn[lg.group] = True
                ch = (self.active_group if (gn[0] and gn[1]) else (0 if gn[0] else (1 if gn[1] else None)))
                if gn[0] and gn[1]: self.active_group = 1 - self.active_group
                if ch is not None:
                    for lg in self.legs:
                        if lg.group == ch and not (self.state=='eat' and lg.pair==1):
                            tx, ty = lg.desired(self, 0.14); lg.pending_delay = max(0.0, (4-lg.pair)*0.042); lg.target_x, lg.target_y = tx, ty
        tp = tr = 0.0; lf = 0
        for lg in self.legs:
            if lg.stepping: lf += 1; tr -= lg.side*0.55; tp -= (2.5-lg.pair)*0.25
        if self.state not in ('crouch','land','eat','rear_up'):
            self.body_sway_z = lerp(self.body_sway_z, self.breath_phase*1.6 if self.state=='idle' else (math.sin(self.breath_t*2.5)*1.0 + (1.0 if lf>0 else -0.7)), dt*8.0)
        self.body_roll = lerp(self.body_roll, tr, dt*8.0); self.body_pitch = lerp(self.body_pitch, tp, dt*8.0)

    def _draw_shadow_fast(self, surf, dx, dy, bz, lp, pd, ac, as_, pu):
        self.shadow_lo.fill(self.shadow_ck); sh = (8, 6, 8)
        gx, gy = (int(round(dx))//2)*2, (int(round(dy))//2)*2; hlo, sc = 54.0, 0.5
        def ts(wx, wy, wz): return (wx + wz*0.20 - gx)*sc + hlo, (wy + wz*0.27 - gy)*sc + hlo
        for _, (r3, j1, j2, f3) in lp:
            sr, s1, s2, sf = ts(*r3), ts(*j1), ts(*j2), ts(*f3)
            _g_sh_seg(self.shadow_lo, sr, s1, 9.6*self.sc*sc, 7.8*self.sc*sc, sh)
            _g_sh_seg(self.shadow_lo, s1, s2, 7.4*self.sc*sc, 5.6*self.sc*sc, sh)
            _g_sh_seg(self.shadow_lo, s2, sf, 5.2*self.sc*sc, 3.2*self.sc*sc, sh)
        for _, pb, pm, pt in pd:
            _g_sh_seg(self.shadow_lo, ts(*pb), ts(*pm), 7.0*self.sc*sc, 5.4*self.sc*sc, sh)
            _g_sh_seg(self.shadow_lo, ts(*pm), ts(*pt), 5.2*self.sc*sc, 3.4*self.sc*sc, sh)
        sa = ts(dx - ac*29.0*self.sc, dy - as_*29.0*self.sc, max(2.0, bz-1.5))
        _g_rot_ell(self.shadow_lo, sa[0], sa[1], 24.5*self.sc*pu*sc, 19.5*self.sc*pu*sc, self.abdomen_angle, sh, 12)
        sb = ts(dx, dy, bz); _g_rot_ell(self.shadow_lo, sb[0], sb[1], 20.5*self.sc*sc, 17.5*self.sc*sc, self.angle, sh, 12)
        pygame.transform.scale(self.shadow_lo, (216, 216), self.shadow_hi)
        self.shadow_hi.set_alpha(int(lerp(136, 68, clamp(self.z / 42.0, 0, 1))))
        surf.blit(self.shadow_hi, self.shadow_hi.get_rect(center=(gx, gy)))

    def _draw_body(self, surf, dx, dy, inc_shadow=True):
        ox, oy = dx - self._lx, dy - self._ly; sc = self.sc
        c, s = math.cos(self.angle), math.sin(self.angle); ac, as_ = math.cos(self.abdomen_angle), math.sin(self.abdomen_angle)
        bz = max(3.6, self.base_z + self.z + self.body_sway_z); bx, by = dx, dy - bz*0.65
        pu = 1.0 + self.abdomen_pulse + (self.breath_phase*0.02 if self.state=='idle' else 0.0)
        lp = [(lg, tuple((p[0]+ox, p[1]+oy, p[2]) for p in lg.pose_3d(self, bz, self.body_pitch, self.body_roll))) for lg in self.legs]
        ch = math.sin(self.eat_phase*1.9)*3.2 if self.state=='eat' else math.sin(self.eat_phase*0.28)*0.7
        pd = [(sd, (dx+c*15*sc-s*(sd*8*sc), dy+s*15*sc+c*(sd*8*sc), bz), (dx+c*(29+ch*0.4)*sc-s*(sd*13.5*sc), dy+s*(29+ch*0.4)*sc+c*(sd*13.5*sc), bz-1), (dx+c*(43+ch*sd)*sc-s*(sd*9*sc), dy+s*(43+ch*sd)*sc+c*(sd*9*sc), max(2,bz-3))) for sd in (-1, 1)]
        if inc_shadow: self._draw_shadow_fast(surf, dx, dy, bz, lp, pd, ac, as_, pu)
        lp.sort(key=lambda it: it[1][1][1])
        def p3(p): return (p[0], p[1] - p[2]*0.65)
        for lg, (r3, j1, j2, f3) in lp:
            pr, p1, p2, pf = p3(r3), p3(j1), p3(j2), p3(f3)
            _g_tap_seg(surf, pr, p1, 9.8*sc, 7.8*sc, G_LEG_M, G_LEG_H, G_LEG_S)
            _g_tap_seg(surf, p1, p2, 7.5*sc, 5.6*sc, G_LEG_D, G_LEG_M, G_LEG_S)
            _g_tap_seg(surf, p2, pf, 5.2*sc, 3.2*sc, G_LEG_D, G_LEG_H, G_LEG_S)
            for jp, jr in ((p1, 4), (p2, 3)):
                pygame.draw.circle(surf, G_OUT, (int(jp[0]),int(jp[1])), jr+1)
                pygame.draw.circle(surf, G_RING_S, (int(jp[0]),int(jp[1])), jr)
                pygame.draw.arc(surf, G_RING, (int(jp[0]-jr),int(jp[1]-jr),jr*2,jr*2), 0.7, 3.0, 1)
            pygame.draw.circle(surf, G_SCOP, (int(pf[0]),int(pf[1])), 2)
        for sd, pb, pm, pt in pd:
            p0, p1, p2 = p3(pb), p3(pm), p3(pt)
            _g_tap_seg(surf, p0, p1, 7.0*sc, 5.4*sc, G_LEG_M, G_LIT, G_LEG_S)
            _g_tap_seg(surf, p1, p2, 5.2*sc, 3.4*sc, G_LEG_D, G_COPPER, G_LEG_S)
            pygame.draw.circle(surf, G_RING, (int(p1[0]),int(p1[1])), 2)
        # Chelicerae & metallic fangs
        sp_f = (2.2+math.sin(self.eat_phase*2.1)*2.8) if self.state=='eat' else (0.5+math.sin(self.breath_t*1.3)*0.6)
        for sd in (-1, 1):
            cc = p3((dx+c*18*sc-s*(sd*(4.4+sp_f*0.35)*sc), dy+s*18*sc+c*(sd*(4.4+sp_f*0.35)*sc), bz))
            _g_rot_ell(surf, cc[0], cc[1], 5.4*sc, 3.6*sc, self.angle+sd*0.14, G_OUT, 8)
            _g_rot_ell(surf, cc[0], cc[1], 4.4*sc, 2.7*sc, self.angle+sd*0.14, G_CHEL_D, 8)
            rt = p3((dx+c*29*sc-s*(sd*(1.4+sp_f*0.3)*sc), dy+s*29*sc+c*(sd*(1.4+sp_f*0.3)*sc), max(1.5, bz-2)))
            pygame.draw.line(surf, G_OUT, (int(cc[0]),int(cc[1])), (int(rt[0]),int(rt[1])), 3)
            pygame.draw.line(surf, G_FANG_E, (int(cc[0]),int(cc[1])), (int(rt[0]),int(rt[1])), 1)
            safe_set_at(surf, rt[0], rt[1], G_EYE_W)
        # Abdomen + spinnerets
        ax, ay = p3((dx - ac*29.0*sc, dy - as_*29.0*sc, bz - 1.5))
        ra = pygame.transform.rotate(self.abdomen_base, -math.degrees(self.abdomen_angle))
        surf.blit(ra, ra.get_rect(center=(int(ax), int(ay))))
        spw = math.sin(self.breath_t*1.4)*0.7
        for sd in (-1, 1):
            sb = (ax - ac*20*sc - as_*(sd*4*sc), ay - as_*20*sc + ac*(sd*4*sc))
            st = (sb[0] - ac*6.8*sc - as_*(sd*(2+spw)*sc), sb[1] - as_*6.8*sc + ac*(sd*(2+spw)*sc))
            pygame.draw.line(surf, G_OUT, (int(sb[0]),int(sb[1])), (int(st[0]),int(st[1])), 3)
            pygame.draw.line(surf, G_RUST, (int(sb[0]),int(sb[1])), (int(st[0]),int(st[1])), 1)
        # Carapace + 8 gleaming crimson/white eyes
        rc = pygame.transform.rotate(self.carapace_base, -math.degrees(self.angle))
        surf.blit(rc, rc.get_rect(center=(int(bx), int(by))))
        ec_r = (255, 36, 48) if self.phase >= 2 else G_EYE_R
        for ex, ey, gl in ((13.8,-1.6,G_EYE_W),(13.8,1.6,G_EYE_W),(13.2,-4.2,ec_r),(13.2,4.2,ec_r),(11.4,-2.0,ec_r),(11.4,2.0,ec_r)):
            safe_set_at(surf, bx + c*ex*sc - s*ey*sc, by + s*ex*sc + c*ey*sc, gl)

    def draw_low(self, surf):
        if self.state == "captured" or self.hp <= 0: return
        if self.state == 'crouch':
            prog = 1.0 - clamp(self.state_timer / 0.54, 0, 1); col = (248, 68, 76) if int(prog*14)%2==0 else (168, 42, 48)
            tx, ty = int(self.jump_target[0]), int(self.jump_target[1])
            pygame.draw.circle(surf, col, (tx, ty), 36, 1); pygame.draw.circle(surf, (254, 152, 128), (tx, ty), max(4, int(36*prog)), 1)
        if self.state == 'fall':
            self.fall_buffer.fill((0, 0, 0, 0)); half = self.fall_buf_size * 0.5
            self._draw_body(self.fall_buffer, half, half, inc_shadow=False)
            u = self.fall_u
            if u <= 0.0:
                lp = clamp(self.fall_t/self.fall_lead_duration, 0, 1)
                ss, sox, soy, sal = lerp(2.05, 1.75, lp), lerp(48, 30, lp), lerp(68, 44, lp), int(lerp(0, 62, lp))
            else:
                z, _, _, _ = self._fall_pose_at_u(u); zn = z/250.0
                ss, sox, soy, sal = lerp(1.0, 1.75, zn), lerp(3, 30, zn), lerp(4, 44, zn), int(lerp(168, 62, zn))
            if sal > 4:
                sw, sh = max(12, int(self.fall_buf_size*ss)), max(12, int(self.fall_buf_size*ss))
                si = pygame.transform.scale(self.fall_buffer, (sw, sh)); si.fill((0,0,0,sal), special_flags=pygame.BLEND_RGBA_MULT)
                surf.blit(si, si.get_rect(center=(int(self._lx+sox), int(self._ly+soy))))
            if u > 0.0:
                self.wind_surf.fill((0,0,0,0)); wa = int(math.sin(u*math.pi)*68)
                if wa > 4:
                    for ang, r0, sl in self.wind_streaks:
                        ri = r0+(1-u)*46; ro = ri+sl*(0.65+u*0.6)
                        pygame.draw.line(self.wind_surf, (190,182,170,wa), (int(120+math.cos(ang)*ri),int(120+math.sin(ang)*ri)), (int(120+math.cos(ang)*ro),int(120+math.sin(ang)*ro)), 1)
                    surf.blit(self.wind_surf, self.wind_surf.get_rect(center=(int(self._lx), int(self._ly))))
                _, sc, dx, dy = self._fall_pose_at_u(u)
                sw, sh = max(12, int(self.fall_buf_size*sc)), max(12, int(self.fall_buf_size*sc))
                surf.blit(pygame.transform.scale(self.fall_buffer, (sw, sh)), (int(self._lx+dx-sw//2), int(self._ly+dy-sh//2)))
            return
        if self.shockwave_t >= 0.0:
            p = clamp(self.shockwave_t/self.shockwave_dur, 0, 1); r = lerp(16, 84, 1-(1-p)**2); al = int(((1-p)**1.6)*115)
            if al > 4:
                self.ring_surf.fill((0,0,0,0))
                pygame.draw.ellipse(self.ring_surf, (186, 134, 82, al), (int(100-r), int(90-r*0.88), int(r*2), int(r*1.76)), max(1, int(lerp(4, 1, p))))
                surf.blit(self.ring_surf, self.ring_surf.get_rect(center=(int(self.shockwave_x), int(self.shockwave_y))))
        self._draw_body(surf, self._lx, self._ly, inc_shadow=True)
        # Boss HP bar right above TaraGoliath
        bw = 54; bx, by = int(self._lx) - bw//2, int(self._ly) - 46
        pygame.draw.rect(surf, (30, 22, 24), (bx, by, bw, 4))
        hr = clamp(self.hp / self.max_hp, 0.0, 1.0)
        if hr > 0: pygame.draw.rect(surf, (238, 66, 72) if self.phase >= 3 else (224, 108, 52), (bx+1, by+1, max(1, int((bw-2)*hr)), 2))
        pygame.draw.rect(surf, (232, 186, 124), (bx, by, bw, 4), 1)# ==================== DARK COZY PIXEL UI HELPERS ====================
def draw_gloss_bar(surf, x, y, w, h, ratio, col_bg, col_fill, col_border, col_shine, label_left, text_right, label_color=UI_TEXT, ticks=None, icon=None):
    p = max(2, UI_P // 2); ratio = max(0.0, min(1.0, ratio))
    rect = pygame.Rect(int(x), int(y), int(w), int(h))
    draw_pixel_box(surf, rect, p, col_bg, border=col_border, notch=1)
    fw = int((w - p*4) * ratio)
    if fw > 0:
        pygame.draw.rect(surf, col_fill, (rect.x+p*2, rect.y+p*2, fw, h-p*4))
        pygame.draw.rect(surf, col_shine, (rect.x+p*2, rect.y+p*2, fw, max(p, (h-p*4)//3)))
    if ticks:
        nh = max(4, p * 2)
        for thr in ticks:
            tx = int(rect.x + p*2 + (w - p*4)*thr)
            pygame.draw.rect(surf, UI_TEXT, (tx, rect.bottom - p*2 - nh, max(2, p), nh))
    ty = rect.y + (h - font_label.get_height())//2; lx_txt = rect.x + p*3
    if icon:
        isc = max(1, (h - p*4)//8)
        iw, _ = blit_pixel_icon(surf, icon, lx_txt, rect.y + (h - 8*isc)//2, scale=isc)
        lx_txt += iw + p*2
    draw_text_shadow(surf, font_label, label_left, (lx_txt, ty), label_color, UI_SH, off=max(1, p))
    draw_text_shadow(surf, font_value, text_right, (rect.right-p*3, ty), UI_TEXT, UI_SH, align_right=True, off=max(1, p))

def draw_cycle_icon(surf, cx, cy, r, mode):
    name = "sun" if mode=="DAY" else ("sunset" if mode=="DUSK" else "moon")
    blit_pixel_icon(surf, name, cx, cy, scale=max(1, int(round((r*2.2)/7.0))), center=True)

def draw_menu_button(surf, rect, label, sublabel=None, bg=UI_SAGE, border=UI_BORDER, text_col=UI_TEXT, enabled=True, shimmer_t=None, icon=None, big_text=False):
    p = UI_P
    if not enabled: bg, border, text_col = (44,40,52), (72,66,82), (108,102,118)
    hi_c = (min(255,bg[0]+28), min(255,bg[1]+28), min(255,bg[2]+26))
    sh_c = (max(0,bg[0]-28), max(0,bg[1]-28), max(0,bg[2]-24))
    draw_pixel_box(surf, rect.move(p, p), p, UI_SH, border=None, notch=1)
    draw_pixel_box(surf, rect, p, bg, border=border, hi=hi_c, sh=sh_c, notch=1)
    if shimmer_t is not None and enabled:
        pos = int(((shimmer_t*120)%(rect.width+110))-55)
        sx0 = max(rect.x+p*2, ((rect.x+pos)//p)*p); sx1 = min(rect.right-p*2, sx0+p*5)
        if sx1 > sx0: pygame.draw.rect(surf, hi_c, (sx0, rect.y+p*2, sx1-sx0, rect.height-p*4))
    max_tw = max(40, rect.width - (p*14 if icon else p*6))
    f_main = fit_font(label, max_tw, max(19 if big_text else 15, int((25 if big_text else 18)*UI_S)), 9, True)
    if icon: blit_pixel_icon(surf, icon, rect.x+p*6, rect.centery, scale=max(2, int((2.5 if big_text else 2.0)*UI_S)), center=True)
    if sublabel:
        f_sub = fit_font(sublabel, max_tw, max(12, int(15*UI_S)), 9, False)
        th = f_main.get_height()+f_sub.get_height()+p; y0 = rect.y+(rect.height-th)//2
        draw_text_shadow(surf, f_main, label, (rect.centerx, y0), text_col, UI_SH, align_center=True, off=max(2, p//2))
        draw_text_shadow(surf, f_sub, sublabel, (rect.centerx, y0+f_main.get_height()+p), (238,224,174) if enabled else (106,100,114), UI_SH, align_center=True, off=max(1, p//2))
    else:
        draw_text_shadow(surf, f_main, label, (rect.centerx, rect.y+(rect.height-f_main.get_height())//2), text_col, UI_SH, align_center=True, off=max(2, p//2))

def draw_card_header(surf, rect, title, max_sz=26, rib_bg=UI_RIBBON):
    p = UI_P; pw_c = rect.width
    tf = fit_font(title, pw_c-p*14, max(18, int(max_sz*UI_S)), 12, True)
    rib_h = tf.get_height()+p*5; rib_r = pygame.Rect(rect.x+p*5, rect.y+p*5, pw_c-p*10, rib_h)
    draw_pixel_ribbon(surf, rib_r, max(2, p//2), bg=rib_bg)
    draw_text_shadow(surf, tf, title, (rib_r.centerx, rib_r.y+(rib_h-tf.get_height())//2), UI_TEXT, UI_SH, align_center=True)
    return rib_r.bottom + p*5

# ==================== SAVE / LOAD / RESET (100% BACKWARD COMPATIBLE!) ====================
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
active_buttons, haptic_bar_rect, pause_btn_rect = [], pygame.Rect(0, 0, 0, 0), pygame.Rect(0, 0, 0, 0)
dragging_haptic = False

def reset_new_game():
    global anthills, scorpion, ants, fireflies, caterpillars, ladybugs, centipedes, scarab_rollers, scarab_balls
    global silk_traps, spider_projectiles, dna_collected, dna_pickups, big_nuggets, blood_drops, footprints
    global ground_cracks, shockwaves, alarm_rings, pheromone_trails, particles, boss_projectiles, floating_texts
    global active_boss, boss_schedule_idx, bosses_defeated, flies_eaten, slams_used
    global queen_cooldown_sec, play_time_ms, autosave_timer, autosave_needed
    global next_nugget_timer, next_fly_timer, next_cat_timer, next_ladybug_timer, next_centipede_timer, next_scarab_timer
    global target_x, target_y, is_user_touching, door_open_progress, flash_alpha, screen_shake, hitstop_timer
    global queen_ritual_pts, queen_omen50_done, queen_omen80_done, queen_spawned, queen_defeated
    global queen_event_mode, queen_event_timer, queen_dread_beat_idx, queen_death_count
    global mercy_timer, mercy_outcome, mercy_beat_idx
    global teaser_spider, teaser_spawn_delay, taragoliath_defeated, taragoliath_summon_timer
    dna_collected = 45; dna_pickups, big_nuggets, blood_drops, footprints = [], [], [], []
    ground_cracks, shockwaves, alarm_rings, pheromone_trails = [], [], [], []
    particles, boss_projectiles, floating_texts = [], [], []
    silk_traps, spider_projectiles = [], []
    active_boss, boss_schedule_idx, bosses_defeated = None, 0, 0
    flies_eaten = slams_used = 0
    queen_cooldown_sec = play_time_ms = autosave_timer = door_open_progress = flash_alpha = screen_shake = hitstop_timer = 0.0
    autosave_needed, is_user_touching = False, False
    next_nugget_timer, next_fly_timer, next_cat_timer = 7.0, 2.0, 11.0
    next_ladybug_timer, next_centipede_timer, next_scarab_timer = 26.0, 22.0, 14.0
    queen_ritual_pts = 0; queen_omen50_done = queen_omen80_done = queen_spawned = queen_defeated = False
    queen_event_mode = None; queen_event_timer = 0.0; queen_dread_beat_idx = queen_death_count = 0
    mercy_timer = 0.0; mercy_outcome = False; mercy_beat_idx = 0
    teaser_spider = None; teaser_spawn_delay = 0.0
    taragoliath_defeated = False; taragoliath_summon_timer = 0.0
    weather.set_weather("CLEAR", 0.0)
    anthills = create_initial_anthills(); target_x, target_y = WIDTH//2, (MIN_Y+MAX_Y)//2
    scorpion = Scorpion(target_x, target_y)
    ants = []
    for _ in range(6): ants.append(Ant())
    fireflies = [Firefly(rare=(i == 0)) for i in range(12)]
    caterpillars = [Caterpillar() for _ in range(2)]
    ladybugs = [ArmoredLadybug()]
    centipedes, scarab_rollers, scarab_balls = [], [], []

def save_game(show_toast=False):
    global save_toast_timer
    try:
        h = scorpion.segments[0]
        data = {
            "dna_collected": int(dna_collected), "boss_schedule_idx": int(boss_schedule_idx),
            "bosses_defeated": int(bosses_defeated), "queen_cooldown_sec": float(queen_cooldown_sec),
            "play_time_ms": float(play_time_ms), "queen_ritual_pts": int(queen_ritual_pts),
            "queen_omen50_done": bool(queen_omen50_done), "queen_omen80_done": bool(queen_omen80_done),
            "queen_spawned": bool(queen_spawned), "queen_defeated": bool(queen_defeated),
            "queen_death_count": int(queen_death_count),
            "taragoliath_defeated": bool(taragoliath_defeated),
            "teaser_corner": int(teaser_spider.corner_idx) if teaser_spider is not None else -1,
            "flies_eaten": int(flies_eaten), "slams_used": int(slams_used),
            "scorpion": {"evo_level": int(scorpion.evo_level), "evo_xp": float(scorpion.evo_xp),
                         "total_xp": float(scorpion.total_xp), "bugs_eaten": int(scorpion.bugs_eaten),
                         "hp": float(scorpion.hp), "hunger": float(scorpion.hunger), "heat": float(scorpion.heat),
                         "frenzy": float(scorpion.frenzy), "frenzy_hold": float(scorpion.frenzy_hold_timer),
                         "is_magma": bool(scorpion.is_magma), "magma_timer": float(scorpion.magma_timer),
                         "is_crowned": bool(scorpion.is_crowned), "x": float(h.x), "y": float(h.y), "angle": float(h.angle)},
            "anthills": [{"x": float(x.x), "y": float(x.y), "active": bool(x.active), "grains": int(x.grains)} for x in anthills],
            "dna_pickups": [{"x": float(d.x), "y": float(d.y)} for d in dna_pickups],
            "big_nuggets": [{"x": float(n.x), "y": float(n.y)} for n in big_nuggets],
            "active_boss": None,
        }
        if active_boss is not None and active_boss.state != "captured":
            if getattr(active_boss, "is_taragoliath", False):
                data["active_boss"] = {"is_taragoliath": True, "x": float(active_boss.x), "y": float(active_boss.y),
                                       "hp": float(active_boss.hp), "phase": int(active_boss.phase)}
            elif getattr(active_boss, "is_golden_queen", False):
                data["active_boss"] = {"is_golden_queen": True, "x": float(active_boss.x), "y": float(active_boss.y),
                                       "angle": float(active_boss.angle), "hp": float(active_boss.hp),
                                       "phase": int(active_boss.phase), "state": active_boss.state}
            else:
                data["active_boss"] = {"is_golden_queen": False, "species_idx": int(active_boss.species_idx),
                                       "x": float(active_boss.x), "y": float(active_boss.y), "angle": float(active_boss.angle),
                                       "hp": float(active_boss.hp), "ants_eaten": int(active_boss.ants_eaten),
                                       "growth_factor": float(active_boss.growth_factor), "state": active_boss.state}
        with open(SAVE_FILE, "w", encoding="utf-8") as f: json.dump(data, f)
        if show_toast: save_toast_timer = 1.8
        return True
    except Exception: return False

def load_game():
    global dna_collected, boss_schedule_idx, bosses_defeated, queen_cooldown_sec, play_time_ms
    global flies_eaten, slams_used, active_boss, scorpion, anthills, ants, fireflies, caterpillars
    global ladybugs, centipedes, scarab_rollers, scarab_balls, dna_pickups, big_nuggets
    global target_x, target_y, is_user_touching, door_open_progress, autosave_timer
    global queen_ritual_pts, queen_omen50_done, queen_omen80_done, queen_spawned, queen_defeated, queen_death_count
    global teaser_spider, teaser_spawn_delay, taragoliath_defeated
    try:
        with open(SAVE_FILE, "r", encoding="utf-8") as f: data = json.load(f)
        sc, hd_l = data["scorpion"], data["anthills"]
        if len(hd_l) != 8: return False
        reset_new_game()
        dna_collected = max(0, min(100, int(data.get("dna_collected", 45))))
        boss_schedule_idx = max(0, min(len(boss_schedule), int(data.get("boss_schedule_idx", 0))))
        queen_cooldown_sec = max(0.0, float(data.get("queen_cooldown_sec", 0.0)))
        play_time_ms = max(0.0, float(data.get("play_time_ms", 0.0)))
        flies_eaten = max(0, int(data.get("flies_eaten", 0)))
        slams_used = max(0, int(data.get("slams_used", 0)))
        queen_ritual_pts = max(0, min(QUEEN_RITUAL_TARGET, int(data.get("queen_ritual_pts", 0))))
        queen_omen50_done = bool(data.get("queen_omen50_done", False))
        queen_omen80_done = bool(data.get("queen_omen80_done", False))
        queen_defeated = bool(data.get("queen_defeated", False))
        queen_spawned = bool(data.get("queen_spawned", queen_defeated))
        queen_death_count = max(0, int(data.get("queen_death_count", 0)))
        taragoliath_defeated = bool(data.get("taragoliath_defeated", False))
        tc = int(data.get("teaser_corner", -1))
        if tc >= 0: teaser_spider = TeaserSpider(corner_idx=tc % 4, instant_hidden=True)
        elif queen_defeated: teaser_spawn_delay = 2.0
        for i, hd in enumerate(hd_l):
            anthills[i].x, anthills[i].y = clamp_x(float(hd["x"]), 65), clamp_y(float(hd["y"]), 65)
            anthills[i].active = bool(hd["active"])
            anthills[i].grains = max(0, min(anthills[i].grains_needed, int(hd["grains"])))
            anthills[i].radius = 14 + int(17*(anthills[i].grains/float(anthills[i].grains_needed)))
        bd = data.get("active_boss")
        if isinstance(bd, dict):
            if bd.get("is_taragoliath", False):
                b = TaraGoliathBoss(clamp_x(float(bd["x"]), 70), clamp_y(float(bd["y"]), 70))
                b.hp = max(1.0, min(b.max_hp, float(bd.get("hp", b.max_hp))))
                b.phase = max(1, min(3, int(bd.get("phase", 1))))
            elif bd.get("is_golden_queen", False):
                b = GoldenQueenBoss(clamp_x(float(bd["x"]),48), clamp_y(float(bd["y"]),48), int(bd.get("phase",1)))
                b.angle = float(bd.get("angle", math.pi/2)); b.hp = max(1.0, min(b.max_hp, float(bd.get("hp", b.max_hp))))
                b.state = "active" if bd.get("state")=="active" else "entering"; b._init_legs(); queen_spawned = True
            else:
                b = CyberBossScorpion(clamp_x(float(bd["x"]),35), clamp_y(float(bd["y"]),35), int(bd["species_idx"]))
                b.angle, b.growth_factor = float(bd.get("angle",math.pi/2)), max(1.0, float(bd.get("growth_factor",1.0)))
                b.scale, b.threat_radius = b.base_scale*b.growth_factor, 299.0*b.base_scale*b.growth_factor
                b.hp, b.ants_eaten = max(1.0, min(b.max_hp, float(bd.get("hp",b.max_hp)))), max(0, int(bd.get("ants_eaten",0)))
                b.state = "active" if bd.get("state")=="active" else "entering"
                for leg in b.legs: leg.init_pos(b.x, b.y, b.angle)
            active_boss = b
        if "bosses_defeated" in data: bosses_defeated = max(0, min(5, int(data["bosses_defeated"])))
        else:
            ac = (active_boss is not None and not getattr(active_boss,"is_golden_queen",False) and not getattr(active_boss,"is_taragoliath",False))
            bosses_defeated = max(0, min(5, boss_schedule_idx - (1 if ac else 0)))
        sx, sy = clamp_x(float(sc["x"]), 35), clamp_y(float(sc["y"]), 35)
        scorpion.evo_level = max(1, min(100, int(sc["evo_level"]))); scorpion.bugs_eaten = max(0, int(sc["bugs_eaten"]))
        scorpion.evo_xp = max(0.0, min(99.0, float(sc.get("evo_xp", (scorpion.bugs_eaten%5)*20.0))))
        scorpion.total_xp = float(sc.get("total_xp", (scorpion.evo_level - 1)*100.0 + scorpion.evo_xp))
        if bool(sc.get("is_crowned", False)) or queen_defeated: scorpion.is_crowned = True
        scorpion.recalc_stats(False); scorpion.rebuild_skeleton(sx, sy); ang = float(sc.get("angle", 0.0))
        scorpion.segments[0].x, scorpion.segments[0].y, scorpion.segments[0].angle = sx, sy, ang
        for i in range(1, len(scorpion.segments)):
            p = scorpion.segments[i-1]
            scorpion.segments[i].x, scorpion.segments[i].y, scorpion.segments[i].angle = clamp_x(p.x-math.cos(ang)*scorpion.seg_len), clamp_y(p.y-math.sin(ang)*scorpion.seg_len), ang
        for limb in scorpion.limbs:
            hx, hy, la = limb.get_hip(); ia = la + ((math.pi/3.0) if limb.is_heavy else (math.pi/2.2))*limb.side
            limb.foot_x = limb.target_x = limb.sx = clamp_x(hx+math.cos(ia)*limb.reach)
            limb.foot_y = limb.target_y = limb.sy = clamp_y(hy+math.sin(ia)*limb.reach); limb.step_progress = 1.0
        scorpion.hp = max(1.0, min(scorpion.max_hp, float(sc["hp"])))
        scorpion.hunger = max(0.0, min(scorpion.max_hunger, float(sc["hunger"])))
        scorpion.heat = max(0.0, min(scorpion.max_heat, float(sc["heat"])))
        scorpion.frenzy = max(0.0, min(100.0, float(sc.get("frenzy",0.0))))
        scorpion.frenzy_hold_timer = max(0.0, float(sc.get("frenzy_hold",0.0))); scorpion.frenzy_tier = scorpion.get_frenzy_tier()
        scorpion.is_magma, scorpion.magma_timer = bool(sc.get("is_magma",False)), max(0.0, float(sc.get("magma_timer",0.0)))
        scorpion._slam_was_ready = (dna_collected >= SLAM_COST)
        target_x, target_y = sx, sy
        dna_pickups = [DNAPickup(float(d["x"]), float(d["y"])) for d in data.get("dna_pickups",[])[:12]]
        big_nuggets = [BigNugget(float(n["x"]), float(n["y"])) for n in data.get("big_nuggets",[])[:2]]
        ah = sum(1 for h in anthills if h.active)
        ants = []
        for _ in range(min(8, 6 + max(0, (ah-4)//2))): ants.append(Ant())
        fireflies = [Firefly(rare=(i == 0)) for i in range(12)]
        caterpillars = [Caterpillar() for _ in range(2)]
        ladybugs = [ArmoredLadybug()]
        centipedes, scarab_rollers, scarab_balls, silk_traps, spider_projectiles = [], [], [], [], []
        is_user_touching, door_open_progress, autosave_timer = False, 0.0, 0.0
        return True
    except Exception: return False

def apply_dev_preset(boss_num):
    """Sets clean Post-Boss state (1-5 = Cyber Bosses, 6 = Post Golden Queen)."""
    global bosses_defeated, boss_schedule_idx, queen_defeated, queen_spawned, queen_ritual_pts
    global teaser_spider, teaser_spawn_delay, taragoliath_defeated, dna_collected, ants
    global active_boss, silk_traps, spider_projectiles, game_state
    reset_new_game()
    if boss_num <= 5:
        bosses_defeated = boss_num; boss_schedule_idx = boss_num
        scorpion.evo_level = min(100, boss_schedule[boss_num - 1] + 2)
        hills_on = min(8, 3 + boss_num)
        for i in range(hills_on):
            anthills[i].active = True; anthills[i].grains = anthills[i].grains_needed; anthills[i].radius = 30
    else:
        bosses_defeated = 5; boss_schedule_idx = 5
        queen_defeated = True; queen_spawned = True; queen_ritual_pts = QUEEN_RITUAL_TARGET
        scorpion.evo_level = 100; scorpion.is_crowned = True
        for h in anthills: h.active = True; h.grains = h.grains_needed; h.radius = 30
        teaser_spider = TeaserSpider(corner_idx=random.randint(0, 3), instant_hidden=True)
    scorpion.recalc_stats(False); scorpion.hp = scorpion.max_hp; scorpion.hunger = scorpion.max_hunger
    scorpion.rebuild_skeleton(WIDTH//2, (MIN_Y+MAX_Y)//2)
    dna_collected = 100; active_boss = None; silk_traps = []; spider_projectiles = []
    ah = sum(1 for h in anthills if h.active)
    ants = []
    for _ in range(min(8, 6 + max(0, (ah-4)//2))): ants.append(Ant())
    save_game(False); game_state = "PLAYING"

# ==================== MENUS, OPTIONS, DEV EDIT & EXPANDED PAUSED ====================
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
    card = pygame.Rect(cx-pw_c//2, max(int(HEIGHT*0.28), (HEIGHT-card_h)//2), pw_c, card_h)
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
    labels = (("EVO", UI_PLUM), ("BOSS", UI_CRIMSON), ("XL", UI_ACCENT))
    tot_w = sum(font_badge.size(l)[0]+max(2, p//2)*5 for l, _ in labels) + p*6
    bx_b, by_b = sr.centerx-tot_w//2, sr.centery-max(10, int(11*UI_S))
    for lbl, col in labels: bw_i, _ = draw_pixel_badge(screen, bx_b, by_b, lbl, max(2, p//2), col); bx_b += bw_i+p*3
    y += strip_h+p*5; bw, bx = pw_c-px_c*2, card.x+px_c
    if save_info:
        r = pygame.Rect(bx, y, bw, bh_big); draw_menu_button(screen, r, "CONTINUE", save_info, bg=UI_SAGE, shimmer_t=t_sec, icon="scorpion", big_text=True); btns.append((r, "LOAD")); y += bh_big+gap
    for lbl, act, col, ic, sh in (("START" if not save_info else "NEW GAME", "START", UI_ACCENT, "flame", None if save_info else t_sec),
                                  ("HOW TO PLAY", "INSTRUCTIONS", UI_SLATE, "hill", None),
                                  ("OPTIONS", "OPTIONS", UI_PLUM, "bolt", None),
                                  ("EXIT", "QUIT", UI_CRIMSON, "boss", None)):
        r = pygame.Rect(bx, y, bw, bh); draw_menu_button(screen, r, lbl, bg=col, shimmer_t=sh, icon=ic, big_text=True); btns.append((r, act)); y += bh+gap
    return btns

def draw_instructions_screen():
    btns, p = [], UI_P; pw_c = min(WIDTH-p*6, int(620*UI_S)); iw = pw_c-p*14
    tips = [("MOVEMENT & SLAM:", "Drag to guide Titan. Double-tap to SLAM (20 DNA, 1.5s CD)."),
            ("BURROW LEAP:", "Stand still to burrow. Hold 1s to charge, drag to aim, release to leap!"),
            ("ARMORED LADYBUG:", "Shell blocks contact. Crack with SLAM or shatter in 1 hit with LEAP!"),
            ("VENOM CENTIPEDE:", "Body poisons (-15 HP, slow 5s). Eat safely in MAGMA or LEAP!"),
            ("WEATHER & CYCLE:", "Rain spawns more prey. Sand Gust speeds HEAT (+20%) with no prey."),
            ("FRENZY & BOSSES:", "Hunt fast for x3 Frenzy. Defeat bosses for permanent buffs!")]
    blocks, body_h = [], 0
    for h_t, d_t in tips:
        fh = fit_font(h_t, iw, max(13, int(15*UI_S)), 10); ls = wrap_text(d_t, font_menu_body, iw)
        blocks.append((fh, h_t, ls)); body_h += fh.get_height()+len(ls)*(font_menu_body.get_height()+p)+p*2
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
    draw_menu_button(screen, rb, "BACK", bg=UI_SLATE, big_text=True); btns.append((rb, "BACK_TO_MENU")); return btns

def draw_options_screen():
    global haptic_bar_rect
    btns, p = [], UI_P; pw_c = min(WIDTH-p*8, int(580*UI_S))
    bh = max(42, min(int(52*UI_S), (HEIGHT - 230) // 10))
    slider_h = max(34, int(40*UI_S)); gap = max(7, int(9*UI_S))
    lbl_h = font_menu_small.get_height() + 4
    ph = p*16 + 44 + bh*8 + lbl_h + slider_h + gap*8
    rect = pygame.Rect((WIDTH-pw_c)//2, max(12, (HEIGHT-ph)//2), pw_c, ph)
    draw_dark_card(screen, rect); y = draw_card_header(screen, rect, "OPTIONS", 26); bx, bw = rect.x+p*7, pw_c-p*14

    def _btn(act, txt, bg, enabled=True):
        nonlocal y
        r = pygame.Rect(bx, y, bw, bh); draw_menu_button(screen, r, txt, bg=bg, enabled=enabled, big_text=False)
        if enabled: btns.append((r, act))
        y += bh + gap

    _btn("TOGGLE_SOUND",   f"SOUND: {'ON' if game_settings['sound'] else 'OFF'}", UI_SAGE if game_settings["sound"] else UI_CRIMSON)
    _btn("TOGGLE_HAPTICS", f"HAPTICS: {'ON' if game_settings['haptics'] else 'OFF'}", UI_SAGE if game_settings["haptics"] else UI_CRIMSON)

    hlvl = int(game_settings.get("haptic_lvl", 2)); hon = bool(game_settings["haptics"])
    draw_text_shadow(screen, font_menu_small, f"HAPTICS STRENGTH: {('LOW','MED','HIGH')[hlvl-1]}", (bx + 2, y), UI_TEXT if hon else UI_TEXT_SOFT, UI_SH, off=1)
    y += lbl_h
    haptic_bar_rect = pygame.Rect(bx, y, bw, slider_h)
    draw_pixel_box(screen, haptic_bar_rect, max(2, p//2), UI_PANEL, border=UI_BORDER if hon else UI_RIBBON, notch=1)
    seg_w = (bw - p*4) // 3
    for idx, name in enumerate(("LOW", "MED", "HIGH"), start=1):
        sr = pygame.Rect(bx + p*2 + (idx-1)*seg_w, y + p, seg_w - p//2, slider_h - p*2)
        active = (idx == hlvl)
        scol = (UI_GOLD if idx==3 else (UI_ACCENT if idx==2 else UI_SAGE)) if (active and hon) else ((72,66,82) if active else UI_BG)
        pygame.draw.rect(screen, scol, sr)
        if active and hon: pygame.draw.rect(screen, (min(255,scol[0]+35),min(255,scol[1]+35),min(255,scol[2]+30)), (sr.x, sr.y, sr.width, max(2, sr.height//3)))
        draw_text_shadow(screen, font_badge, name, (sr.centerx, sr.y+(sr.height-font_badge.get_height())//2), UI_SH if (active and hon and idx==3) else (UI_TEXT if hon else UI_TEXT_SOFT), UI_HI if (active and hon and idx==3) else UI_SH, align_center=True, off=1)
        btns.append((sr, f"SET_HAPTIC_{idx}"))
    y += slider_h + gap

    _btn("TOGGLE_SHAKE",    f"SCREEN SHAKE: {'ON' if game_settings['shake'] else 'OFF'}", UI_SAGE if game_settings["shake"] else UI_CRIMSON)
    _btn("TOGGLE_LIGHTING", f"LIGHTING: {'ON' if game_settings['lighting'] else 'OFF'}", UI_SLATE if game_settings["lighting"] else UI_CRIMSON)
    _btn("TOGGLE_FPS",      f"TARGET FPS: {game_settings['fps']}", UI_PLUM if game_settings["fps"]==60 else UI_ACCENT)
    _btn("OPEN_DEV_EDIT",   "DEV EDIT", (134, 92, 42))
    _btn("DELETE_SAVE",     "DELETE SAVE", (138,46,54), enabled=has_save_file())
    _btn("BACK_FROM_OPTIONS", "BACK", UI_PLUM)
    if save_toast_timer > 0: draw_text_shadow(screen, font_menu_small, "SETTINGS SAVED!", (rect.centerx, rect.bottom+p*2), UI_GOLD, UI_SH, align_center=True)
    return btns

def draw_dev_edit_screen():
    btns, p = [], UI_P; pw_c = min(WIDTH - p*6, int(620 * UI_S))
    bw = pw_c - p*12; hw = (bw - p*3) // 2
    bh = max(40, min(int(48 * UI_S), (HEIGHT - 160) // 11))
    gap = max(6, int(8 * UI_S))
    ph = p*16 + 44 + bh*9 + gap*8 + font_menu_small.get_height()*2 + p*6
    rect = pygame.Rect((WIDTH-pw_c)//2, max(12, (HEIGHT-ph)//2), pw_c, ph)
    draw_dark_card(screen, rect, border=UI_GOLD)
    y = draw_card_header(screen, rect, "DEV EDIT", 24, (108, 72, 34))
    bx = rect.x + p*6; bx2 = bx + hw + p*3

    def _pair(lbl1, act1, col1, lbl2, act2, col2, en1=True, en2=True):
        nonlocal y
        r1 = pygame.Rect(bx, y, hw, bh); draw_menu_button(screen, r1, lbl1, bg=col1, enabled=en1)
        if en1: btns.append((r1, act1))
        r2 = pygame.Rect(bx2, y, hw, bh); draw_menu_button(screen, r2, lbl2, bg=col2, enabled=en2)
        if en2: btns.append((r2, act2))
        y += bh + gap

    def _full(lbl, act, col, en=True):
        nonlocal y
        r = pygame.Rect(bx, y, bw, bh); draw_menu_button(screen, r, lbl, bg=col, enabled=en)
        if en: btns.append((r, act))
        y += bh + gap

    draw_text_shadow(screen, font_menu_small, "POST-BOSS PRESETS:", (bx, y), UI_GOLD, UI_SH, off=1); y += font_menu_small.get_height() + p
    _pair("POST 1: CRIMSON", "DEV_PB_1", (138,44,56), "POST 2: TITAN", "DEV_PB_2", (142,102,38))
    _pair("POST 3: PHANTOM", "DEV_PB_3", (48,112,138), "POST 4: CORRUPT", "DEV_PB_4", (52,122,64))
    _pair("POST 5: SOLARIS", "DEV_PB_5", (152,124,42), "POST ANT QUEEN", "DEV_PB_6", (166,132,36))

    y += p
    draw_text_shadow(screen, font_menu_small, "EVENTS & TOOLS:", (bx, y), UI_ACCENT, UI_SH, off=1); y += font_menu_small.get_height() + p
    has_teaser = (teaser_spider is not None)
    _pair("NIGHT + RAIN", "DEV_NIGHT_RAIN", UI_SLATE, "DAY + SAND GUST", "DEV_DAY_SAND", UI_ACCENT)
    _pair("RESET SPIDER", "DEV_RESET_TG", UI_CRIMSON, "DROP TARAGOLIATH", "DEV_DROP_TG", (128,58,42), en1=has_teaser)
    _pair("SPAWN CENTIPEDE", "DEV_SPAWN_CP", (76,128,68), "SPAWN SCARAB", "DEV_SPAWN_SCARAB", (128,88,44))
    _pair("HEAL + 100 DNA", "DEV_HEAL_DNA", UI_SAGE, "TRIGGER MAGMA", "DEV_MAGMA", (178,94,38))
    _full(f"GOD MODE: {'ON' if god_mode else 'OFF'}", "DEV_GOD", UI_SAGE if god_mode else UI_PANEL)
    _full("BACK", "BACK_FROM_DEV", UI_PLUM)
    return btns

def draw_pause_popup(active_hill_count):
    btns, p = [], UI_P; screen.blit(menu_scrim, (0, 0))
    pw_c = min(WIDTH-p*6, int(560*UI_S)); bw = pw_c - p*14
    bh = max(48, min(int(56*UI_S), (HEIGHT - 360) // 6)); gap = max(9, int(11*UI_S))
    trophy_box_h = max(62, int(74*UI_S))
    stat_row_h = font_menu_small.get_height() + max(6, p*2)
    stats_box_h = font_badge.get_height() + p*4 + stat_row_h*4 + p*4
    ph = min(HEIGHT - p*10, p*16 + 46 + trophy_box_h + p*4 + stats_box_h + p*5 + bh*4 + gap*3 + (p*6 if save_toast_timer>0 else 0))
    rect = pygame.Rect((WIDTH-pw_c)//2, max(p*5, (HEIGHT-ph)//2 - int(18*UI_S)), pw_c, ph)
    bx = rect.x + p*7; draw_dark_card(screen, rect)
    y = draw_card_header(screen, rect, "PAUSED", 26)

    # ---- TROPHIES (5 Cyber + hidden 6th Queen + hidden 7th TaraGoliath!) ----
    tr_rect = pygame.Rect(bx, y, bw, trophy_box_h)
    draw_pixel_box(screen, tr_rect, max(2, p//2), UI_PANEL, border=UI_RIBBON, notch=1)
    t_count = 5 + (1 if queen_defeated else 0) + (1 if taragoliath_defeated else 0)
    slot_gap = max(5, p*2); slot_w = min(int(64*UI_S), (bw - p*6 - slot_gap*(t_count-1)) // t_count); slot_h = trophy_box_h - p*4
    sx0 = tr_rect.centerx - (slot_w*t_count + slot_gap*(t_count-1)) // 2; sy0 = tr_rect.y + p*2
    isc = max(2, min(4, int((slot_h - p*4) / 10)))
    cur_slot = 0
    for i in range(5):
        sr = pygame.Rect(sx0 + cur_slot*(slot_w + slot_gap), sy0, slot_w, slot_h); cur_slot += 1
        defeated = (i < bosses_defeated); bcol = BOSS_SPECIES[i]["c_main"]
        draw_pixel_box(screen, sr, max(2, p//2), (34, 30, 44) if defeated else (22, 19, 28), border=bcol if defeated else (52, 46, 62), notch=1)
        blit_pixel_icon(screen, f"trophy_{i}", sr.centerx, sr.centery, scale=isc, tint=bcol if defeated else None, center=True, silhouette=(not defeated))
    if queen_defeated:
        sr = pygame.Rect(sx0 + cur_slot*(slot_w + slot_gap), sy0, slot_w, slot_h); cur_slot += 1
        draw_pixel_box(screen, sr, max(2, p//2), (52, 38, 20), border=UI_GOLD, notch=1)
        if game_settings["lighting"]: blit_hud_banded_glow(screen, sr.centerx, sr.centery, slot_w//2, UI_GOLD, strength=0.34)
        blit_pixel_icon(screen, "trophy_q", sr.centerx, sr.centery, scale=isc, center=True)
    if taragoliath_defeated:
        sr = pygame.Rect(sx0 + cur_slot*(slot_w + slot_gap), sy0, slot_w, slot_h)
        draw_pixel_box(screen, sr, max(2, p//2), (48, 24, 20), border=(224, 112, 62), notch=1)
        if game_settings["lighting"]: blit_hud_banded_glow(screen, sr.centerx, sr.centery, slot_w//2, (224, 112, 62), strength=0.34)
        blit_pixel_icon(screen, "trophy_t", sr.centerx, sr.centery, scale=isc, center=True)
    y = tr_rect.bottom + p*4

    st_rect = pygame.Rect(bx, y, bw, stats_box_h)
    draw_pixel_box(screen, st_rect, max(2, p//2), UI_PANEL, border=UI_RIBBON, notch=1)
    sy_t = st_rect.y + p*2
    draw_text_shadow(screen, font_badge, "~~ STATISTICS ~~", (st_rect.centerx, sy_t), UI_ACCENT, UI_SH, align_center=True, off=1)
    sy_t += font_badge.get_height() + p*2
    tot_s = int(play_time_ms // 1000); time_str = f"{tot_s // 60:02d}:{tot_s % 60:02d}"
    left_stats = (("TIME", time_str, UI_TEXT), ("ANTS", str(scorpion.bugs_eaten), UI_TEXT),
                  ("BOSS", f"{bosses_defeated}/5", UI_CRIMSON if bosses_defeated < 5 else UI_GOLD),
                  ("HILLS", f"{active_hill_count}/8", UI_SAGE if active_hill_count >= 8 else UI_TEXT))
    right_stats = (("FLIES", str(flies_eaten), (132, 232, 182)), ("SLAMS", str(slams_used), (156, 232, 172)),
                   ("MAX HP", str(int(scorpion.max_hp)), (238, 128, 134)), ("XP", str(int(scorpion.total_xp)), UI_GOLD))
    col_mid = st_rect.centerx; l_x0, l_x1 = st_rect.x + p*4, col_mid - p*3; r_x0, r_x1 = col_mid + p*3, st_rect.right - p*4
    pygame.draw.line(screen, UI_RIBBON, (col_mid, sy_t), (col_mid, st_rect.bottom - p*2), max(1, p//2))
    for row_i in range(4):
        ry = sy_t + row_i * stat_row_h
        lk, lv, lc = left_stats[row_i]; rk, rv, rc = right_stats[row_i]
        draw_text_shadow(screen, font_menu_small, lk, (l_x0, ry), UI_TEXT_SOFT, UI_SH, off=1)
        draw_text_shadow(screen, font_menu_small, lv, (l_x1, ry), lc, UI_SH, align_right=True, off=1)
        draw_text_shadow(screen, font_menu_small, rk, (r_x0, ry), UI_TEXT_SOFT, UI_SH, off=1)
        draw_text_shadow(screen, font_menu_small, rv, (r_x1, ry), rc, UI_SH, align_right=True, off=1)
    y = st_rect.bottom + p*5

    for act, lbl, bg in (("RESUME","RESUME",UI_SAGE),("SAVE","SAVE GAME",UI_SLATE),("OPTIONS_FROM_PAUSE","SETTINGS",UI_PLUM),("MENU_FROM_PAUSE","MAIN MENU",UI_CRIMSON)):
        r = pygame.Rect(bx, y, bw, bh); draw_menu_button(screen, r, lbl, bg=bg, big_text=True); btns.append((r, act)); y += bh+gap
    if save_toast_timer>0: draw_text_shadow(screen, font_menu_small, "GAME SAVED!", (rect.centerx, y+p), (132,232,148), UI_SH, align_center=True)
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
    y += p*4; rm = pygame.Rect(rect.x+p*7, y, pw_c-p*14, bh); draw_menu_button(screen, rm, "MAIN MENU", bg=UI_PLUM, big_text=True); btns.append((rm, "BACK_TO_MENU"))
    y += bh+gap; rn = pygame.Rect(rect.x+p*7, y, pw_c-p*14, bh); draw_menu_button(screen, rn, "NEW GAME", bg=UI_ACCENT, icon="flame", big_text=True); btns.append((rn, "START"))
    return btns

def _apply_haptic_lvl_from_x(mx):
    if haptic_bar_rect.width <= 0: return
    rel = max(0.0, min(0.999, (mx - haptic_bar_rect.x) / float(haptic_bar_rect.width)))
    lvl = int(rel * 3) + 1
    if lvl != game_settings.get("haptic_lvl", 2): game_settings["haptic_lvl"] = lvl; save_settings(); haptic(60, 255, force=True)

def handle_ui_action(action):
    global game_state, options_return_state, save_toast_timer, play_time_ms
    global active_boss, taragoliath_defeated, taragoliath_summon_timer, teaser_spider
    global dna_collected, god_mode, silk_traps, spider_projectiles
    if action == "START": reset_new_game(); game_state = "PLAYING"
    elif action == "LOAD":
        if load_game(): game_state = "PLAYING"
    elif action == "INSTRUCTIONS": game_state = "INSTRUCTIONS"
    elif action == "OPTIONS": options_return_state = "MENU"; game_state = "OPTIONS"
    elif action == "OPTIONS_FROM_PAUSE": options_return_state = "PAUSED"; game_state = "OPTIONS"
    elif action == "OPEN_DEV_EDIT": game_state = "DEV_EDIT"
    elif action == "BACK_FROM_DEV": game_state = "OPTIONS"
    elif action == "BACK_FROM_OPTIONS": game_state = options_return_state
    elif action == "BACK_TO_MENU": game_state = "MENU"
    elif action == "RESUME": game_state = "PLAYING"
    elif action == "SAVE": save_game(True)
    elif action == "MENU_FROM_PAUSE": save_game(False); game_state = "MENU"
    elif action == "TOGGLE_SOUND": game_settings["sound"] = not game_settings["sound"]; save_settings(); save_toast_timer = 1.2
    elif action == "TOGGLE_HAPTICS": game_settings["haptics"] = not game_settings["haptics"]; save_settings(); save_toast_timer = 1.2
    elif action == "TOGGLE_SHAKE": game_settings["shake"] = not game_settings["shake"]; save_settings(); save_toast_timer = 1.2
    elif action == "TOGGLE_LIGHTING": game_settings["lighting"] = not game_settings["lighting"]; save_settings(); save_toast_timer = 1.2
    elif action == "TOGGLE_FPS": game_settings["fps"] = 30 if game_settings["fps"]==60 else 60; save_settings(); save_toast_timer = 1.2
    elif action.startswith("SET_HAPTIC_"):
        game_settings["haptic_lvl"] = int(action[-1]); game_settings["haptics"] = True; save_settings(); save_toast_timer = 1.2; haptic(70, 255, force=True)
    elif action == "DELETE_SAVE": delete_save_file(); save_toast_timer = 1.2
    # DEV EDIT ACTIONS
    elif action.startswith("DEV_PB_"): apply_dev_preset(int(action[-1]))
    elif action == "DEV_NIGHT_RAIN":
        play_time_ms = 72000.0; weather.set_weather("RAIN", 45.0); game_state = "PLAYING"
    elif action == "DEV_DAY_SAND":
        play_time_ms = 12000.0; weather.set_weather("SAND", 35.0); game_state = "PLAYING"
    elif action == "DEV_RESET_TG":
        taragoliath_defeated = False; taragoliath_summon_timer = 0.0
        if active_boss is not None and getattr(active_boss, "is_taragoliath", False): active_boss = None
        silk_traps = []; spider_projectiles = []; scorpion.cocoon_timer = 0.0; scorpion.webbed_timer = 0.0
        scorpion.hp = scorpion.max_hp; play_time_ms = 72000.0; weather.set_weather("RAIN", 45.0); game_state = "PLAYING"
    elif action == "DEV_DROP_TG":
        if teaser_spider is None: teaser_spider = TeaserSpider(corner_idx=random.randint(0,3), instant_hidden=True)
        silk_traps = []; spider_projectiles = []; scorpion.cocoon_timer = 0.0
        active_boss = TaraGoliathBoss(WIDTH*0.5, MIN_Y + (MAX_Y - MIN_Y)*0.44); game_state = "PLAYING"
    elif action == "DEV_SPAWN_CP":
        centipedes[:] = [Centipede(scorpion.segments[0].x, scorpion.segments[0].y)]; game_state = "PLAYING"
    elif action == "DEV_SPAWN_SCARAB":
        scarab_rollers.append(ScarabRoller()); game_state = "PLAYING"
    elif action == "DEV_HEAL_DNA":
        scorpion.hp = scorpion.max_hp; scorpion.hunger = scorpion.max_hunger; scorpion.poison_timer = scorpion.webbed_timer = scorpion.cocoon_timer = 0.0
        dna_collected = 100; game_state = "PLAYING"
    elif action == "DEV_MAGMA":
        scorpion.is_magma = True; scorpion.magma_timer = 600.0; scorpion.heat = scorpion.max_heat; game_state = "PLAYING"
    elif action == "DEV_GOD": god_mode = not god_mode
    elif action == "QUIT": return False
    return True# ==================== DIRECT LOW-RES WORLD RENDER ====================
def render_world_low(surf, is_night, day_blend, b_col, b_glow):
    if is_night: cur_terr, soil_tint = terrain_night, NIGHT_TINT
    elif day_blend < 0.65: cur_terr, soil_tint = terrain_dusk, DUSK_TINT
    else: cur_terr, soil_tint = terrain_day, DAY_TINT
    surf.blit(cur_terr, (0, 0))

    if teaser_spider is not None:
        teaser_spider.draw_web_shadow_low(surf)

    for f in pheromone_trails:
        fade = max(0.0, f[2]/float(f[3])); px, py = _pt(f[0], f[1])
        surf.set_at((max(0,min(PW-1,px)), max(0,min(PH-1,py))), (int(52+(f[4][0]-52)*fade), int(42+(f[4][1]-42)*fade), int(38+(f[4][2]-38)*fade)))

    omen_hills = (queen_event_mode == "omen80")
    for h in anthills: h.draw_low(surf, soil_tint=soil_tint, golden_omen=omen_hills)

    bx0, by0 = _pt(MIN_X, MIN_Y); bx1, by1 = _pt(MAX_X, MAX_Y); bw, bh = bx1 - bx0, by1 - by0
    pygame.draw.rect(surf, UI_SH, (bx0-1, by0-1, bw+2, bh+2), 1)
    pygame.draw.rect(surf, b_col, (bx0, by0, bw, bh), 1)
    cl = 7
    for cx, cy, sx, sy in ((bx0,by0,1,1),(bx1-1,by0,-1,1),(bx0,by1-1,1,-1),(bx1-1,by1-1,-1,-1)):
        pygame.draw.line(surf, UI_BORDER, (cx, cy), (cx + sx*cl, cy), 2)
        pygame.draw.line(surf, UI_BORDER, (cx, cy), (cx, cy + sy*cl), 2)
        safe_set_at(surf, cx+sx, cy+sy, UI_GOLD if (queen_defeated or taragoliath_defeated) else b_glow)

    dx, ds = (MIN_X+MAX_X)//2 - 85, int(85*door_open_progress)
    gate_gold = (queen_event_mode in ("omen50","omen80") or (queen_event_mode=="dread5s" and queen_event_timer>5.0))
    gc = UI_GOLD if gate_gold else b_glow
    pygame.draw.line(surf, gc, _pt(dx,MIN_Y), _pt(dx+85-ds,MIN_Y), 2)
    pygame.draw.line(surf, gc, _pt(dx+85+ds,MIN_Y), _pt(dx+170,MIN_Y), 2)
    if gate_gold and ds > 4: pygame.draw.rect(surf, (252,232,128), _lrc(dx+85-ds, MIN_Y-PX, ds*2, PX*3))

    for gc_e in ground_cracks: gc_e.draw_low(surf)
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
    for lb in ladybugs: lb.draw_low(surf)
    for cp in centipedes: cp.draw_low(surf)
    for ant in ants: ant.draw_shadow_low(surf)
    for ant in ants: ant.draw_legs_low(surf)
    for ant in sorted(ants, key=lambda a: a.y): ant.draw_body_low(surf)

    if teaser_spider is not None:
        if teaser_spider.state in ("hiding", "hidden"):
            teaser_spider.draw_spider_low(surf)
            teaser_spider.draw_web_low(surf, soil_tint)
            teaser_spider.draw_hidden_eyes_low(surf)
        else:
            teaser_spider.draw_web_low(surf, soil_tint)
            teaser_spider.draw_spider_low(surf)
            teaser_spider.draw_overhead_thread_low(surf, soil_tint)

    big_q = [(sc_r.y, sc_r) for sc_r in scarab_rollers]
    if active_boss: big_q.append((active_boss.y, active_boss))
    if scorpion.leap_state != "leaping" and scorpion.cocoon_timer <= 0:
        big_q.append((scorpion.segments[0].y, scorpion))
    big_q.sort(key=lambda it: it[0])
    for _, ent in big_q: ent.draw_low(surf)

    if scorpion.cocoon_timer > 0:
        scorpion.draw_cocoon_low(surf)
    elif scorpion.leap_state == "leaping":
        scorpion.draw_low(surf)
    elif scorpion.leap_state in ("charging", "aiming"):
        scorpion.draw_leap_aim_low(surf)

    for fl in fireflies: fl.draw_low(surf)
    for prj in boss_projectiles:
        px_l, py_l = _pt(prj[0], prj[1])
        pygame.draw.rect(surf, prj[6], (px_l-2, py_l-2, 4, 4)); pygame.draw.rect(surf, (254,250,236), (px_l-1, py_l-1, 2, 2))
    for spj in spider_projectiles:
        sx_l, sy_l = _pt(spj[0], spj[1])
        pygame.draw.circle(surf, (176, 172, 196), (sx_l, sy_l), 3)
        pygame.draw.circle(surf, (248, 246, 254), (sx_l, sy_l), 2)
    for pt in particles:
        sz = max(1, int(1.8*(pt[4]/pt[5]))); px_l, py_l = _pt(clamp_x(pt[0]), clamp_y(pt[1]))
        pygame.draw.rect(surf, pt[6], (px_l-sz//2, py_l-sz//2, sz, sz))
    if not is_night and weather.mode == "CLEAR":
        for dm in day_motes:
            px_l, py_l = _pt(dm[0], dm[1]); safe_set_at(surf, px_l, py_l, (192,178,152))

    # Rain / Sand Gust particles
    weather.draw_low(surf)

    if game_settings["lighting"]:
        gate_cx = (MIN_X + MAX_X) // 2
        if queen_event_mode == "omen50":
            stamp_gate_golden_light(surf, gate_cx, MIN_Y, 134, 0.9 + 0.35*math.sin(pygame.time.get_ticks()*0.01))
        elif queen_event_mode == "omen80":
            stamp_gate_golden_light(surf, gate_cx, MIN_Y, 182, 1.3)
            for h in anthills:
                if h.active: stamp_glow(surf, h.x, h.y, 70, UI_GOLD, 0.30)
        elif queen_event_mode == "dread5s" and queen_event_timer > 5.0:
            stamp_gate_golden_light(surf, gate_cx, MIN_Y, 220, 1.35)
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
        if scorpion.poison_timer > 0 and not scorpion.is_magma and mercy_timer <= 0:
            h0 = scorpion.segments[0]; stamp_glow(surf, h0.x, h0.y, 64, UI_VENOM, 0.22)
        if active_boss:
            if getattr(active_boss, "is_golden_queen", False): stamp_glow(surf, active_boss.x, active_boss.y, 148 if active_boss.phase>=2 else 124, UI_GOLD, 0.26)
            elif getattr(active_boss, "is_taragoliath", False): stamp_glow(surf, active_boss.x, active_boss.y, 118 if active_boss.phase>=3 else 96, (218, 92, 54), 0.24)
            else: stamp_glow(surf, active_boss.x, active_boss.y, int(round(74*active_boss.scale/8))*8, active_boss.spec["c_main"], 0.22)

    if mercy_timer > 0: surf.blit(low_mercy_overlay, (0, 0))

# ==================== DARK COZY 16-BIT HUD (WEATHER PILL + CLEAN ROW 5!) ====================
def render_hud(is_night, day_blend, active_hill_count):
    global pause_btn_rect
    p = max(2, UI_P//2)
    pygame.draw.rect(screen, UI_BG, (0,0,WIDTH,HUD_BAR_HEIGHT))
    pygame.draw.rect(screen, UI_RIBBON, (0,0,WIDTH,HUD_ROW2_Y-p*2))
    pygame.draw.rect(screen, UI_SH, (0,HUD_ROW2_Y-p*2,WIDTH,p))
    pygame.draw.rect(screen, UI_SH, (0,HUD_BAR_HEIGHT-p*2,WIDTH,p*2))
    pygame.draw.rect(screen, get_border_tuple(), (0,HUD_BAR_HEIGHT-p,WIDTH,p))

    poisoned = (scorpion.poison_timer > 0 and not scorpion.is_magma)
    if scorpion.cocoon_timer > 0: badge_txt, badge_bg = "SILK", (152, 148, 172)
    elif scorpion.is_magma: badge_txt, badge_bg = "MAGMA", UI_ACCENT
    elif scorpion.webbed_timer > 0: badge_txt, badge_bg = "WEB", (128, 128, 152)
    elif poisoned: badge_txt, badge_bg = "POISON", (44, 152, 62)
    elif scorpion.frenzy_tier >= 3: badge_txt, badge_bg = "APEX", UI_GOLD
    elif scorpion.is_overdrive: badge_txt, badge_bg = "OD", UI_CRIMSON
    else: badge_txt, badge_bg = "EVO", UI_PLUM
    bh_r1 = HUD_ROW1_H
    bw, bh = draw_pixel_badge(screen, HUD_PAD_X, HUD_ROW1_Y, badge_txt, p, badge_bg, fixed_h=bh_r1)

    # Larger Pause button (||)
    pw_btn = max(46, min(56, int(50*UI_S))); px_btn = WIDTH - HUD_PAD_X - pw_btn
    pause_btn_rect = pygame.Rect(px_btn, HUD_ROW1_Y, pw_btn, bh_r1)
    draw_pixel_box(screen, pause_btn_rect, p, UI_PANEL, border=UI_BORDER, hi=UI_HI, notch=1)
    bhp_i = max(12, bh_r1 - p*6); py_p = HUD_ROW1_Y + (bh_r1 - bhp_i)//2; bar_w = max(4, p + 2)
    pygame.draw.rect(screen, UI_TEXT, (px_btn + pw_btn//2 - bar_w - max(2, p), py_p, bar_w, bhp_i))
    pygame.draw.rect(screen, UI_TEXT, (px_btn + pw_btn//2 + max(2, p), py_p, bar_w, bhp_i))

    # DAY / DUSK / NIGHT pill
    phase_name = "NIGHT" if is_night else ("DAY" if day_blend>0.65 else "DUSK")
    cycle_col = (132,186,236) if is_night else (UI_GOLD if day_blend>0.65 else (238,152,118))
    cp_w = font_badge.size(phase_name)[0]+int(28*UI_S); cp_x = px_btn-p*3-cp_w
    draw_pixel_box(screen, pygame.Rect(cp_x, HUD_ROW1_Y, cp_w, bh_r1), p, UI_PANEL, border=UI_BORDER, notch=1)
    draw_cycle_icon(screen, cp_x+int(12*UI_S), HUD_ROW1_Y+bh_r1//2, max(5, int(6*UI_S)), phase_name)
    draw_text_shadow(screen, font_badge, phase_name, (cp_x+int(23*UI_S), HUD_ROW1_Y+(bh_r1-font_badge.get_height())//2), cycle_col, UI_SH, off=1)

    # Compact WEATHER pill immediately to the LEFT of DAY / DUSK / NIGHT!
    w_mode = weather.mode
    w_lbl, w_icon, w_col = (("RAIN", "w_rain", (118, 204, 246)) if w_mode=="RAIN"
                            else (("GUST", "w_sand", (236, 188, 96)) if w_mode=="SAND"
                            else ("CLEAR", "w_clear", (184, 188, 204))))
    wp_w = font_badge.size(w_lbl)[0] + int(27*UI_S); wp_x = cp_x - p*3 - wp_w
    draw_pixel_box(screen, pygame.Rect(wp_x, HUD_ROW1_Y, wp_w, bh_r1), p, UI_PANEL, border=w_col if w_mode!="CLEAR" else UI_BORDER, notch=1)
    blit_pixel_icon(screen, w_icon, wp_x + int(12*UI_S), HUD_ROW1_Y + bh_r1//2, scale=max(1, int(round(2.0*UI_S))), center=True)
    draw_text_shadow(screen, font_badge, w_lbl, (wp_x + int(23*UI_S), HUD_ROW1_Y+(bh_r1-font_badge.get_height())//2), w_col, UI_SH, off=1)

    title_x = HUD_PAD_X+bw+p*4
    if scorpion.is_crowned:
        csc = max(2, int(bh_r1/10.5))
        if game_settings["lighting"]:
            pulse = 0.36 if ((pygame.time.get_ticks()//320)%2==0) else 0.24
            blit_hud_banded_glow(screen, title_x+4*csc, HUD_ROW1_Y+bh_r1//2, 18, UI_GOLD, strength=pulse)
        cw_i, _ = blit_pixel_icon(screen, "crown", title_x, HUD_ROW1_Y+(bh_r1-8*csc)//2, scale=csc)
        title_x += cw_i+p*4
    title_str = f"LVL {scorpion.evo_level} · APEX TITAN"
    ft = fit_font(title_str, max(48, wp_x-title_x-p*3), font_title_size, 9, True)
    t_col = UI_VENOM if poisoned else (UI_GOLD if scorpion.is_crowned else (UI_ACCENT if scorpion.is_magma else (UI_CRIMSON if scorpion.is_overdrive else UI_TEXT)))
    draw_text_shadow(screen, ft, title_str, (title_x, HUD_ROW1_Y+(bh_r1-ft.get_height())//2), t_col, UI_SH, off=1)

    gap_col = max(10, int(14*UI_S)); col_w = (WIDTH-HUD_PAD_X*2-gap_col)//2; full_w = WIDTH-HUD_PAD_X*2
    lx, rx = HUD_PAD_X, HUD_PAD_X+col_w+gap_col

    hp_pct = max(0.0, scorpion.hp/scorpion.max_hp); hp_low = hp_pct<0.35 and (pygame.time.get_ticks()//180)%2==0
    draw_gloss_bar(screen, lx, HUD_ROW2_Y, col_w, HUD_BAR_H, hp_pct, (24,46,28) if poisoned else (46,26,32),
                   (68,192,82) if poisoned else ((218,86,94) if hp_low else UI_CRIMSON),
                   UI_VENOM if poisoned else UI_BORDER, (148,242,138) if poisoned else (212,112,118),
                   "HP", f"{int(scorpion.hp)}/{int(scorpion.max_hp)}" + (" ★" if god_mode else ""), icon="heart")
    hung_pct = scorpion.hunger/scorpion.max_hunger
    if scorpion.cocoon_timer > 0: st_txt = f"SILK {int(math.ceil(scorpion.cocoon_timer))}s"
    elif scorpion.webbed_timer > 0: st_txt = f"WEB {int(math.ceil(scorpion.webbed_timer))}s"
    elif poisoned: st_txt = f"PSN {int(math.ceil(scorpion.poison_timer))}s"
    else: st_txt = "BURROW" if scorpion.is_burrowed else ("HUNT" if scorpion.auto_hunting else ("OD" if scorpion.is_overdrive else "ACT"))
    draw_gloss_bar(screen, lx, HUD_ROW3_Y, col_w, HUD_BAR_H, hung_pct, (46,36,26), UI_ACCENT if scorpion.is_overdrive else (188,138,48), UI_BORDER, (226,184,96), "HUNGER", f"{int(hung_pct*100)}% {st_txt}")
    heat_pct = min(1.0, scorpion.heat/scorpion.max_heat)
    draw_gloss_bar(screen, rx, HUD_ROW2_Y, col_w, HUD_BAR_H, heat_pct, (46,30,24), UI_GOLD if scorpion.is_magma else UI_ACCENT, UI_BORDER, (242,198,108), "MAGMA" if scorpion.is_magma else "HEAT", "MELTDOWN!" if scorpion.is_magma else f"{int(heat_pct*100)}%", icon="flame")

    slam_r = pygame.Rect(rx, HUD_ROW3_Y, col_w, HUD_BAR_H)
    draw_pixel_box(screen, slam_r, p, (28,42,34), border=UI_CRIMSON if scorpion.dna_fail_timer>0 else UI_BORDER, notch=1)
    slams_avail = dna_collected // SLAM_COST; lbl_sw = max(56, int(62*UI_S))
    sa_x, sa_w = rx+lbl_sw, max(36, col_w-lbl_sw-max(38, int(42*UI_S))); seg_w = max(4, (sa_w-p*8)//5)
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
    draw_gloss_bar(screen, lx, HUD_ROW4_Y, full_w, HUD_BAR_H, max(0.0,min(1.0,scorpion.frenzy/100)), (42,30,50), ff, UI_BORDER, fsh,
                   f"FRENZY · {fm['label']}", f"{fm['tag']} · {int(scorpion.frenzy)}% · SPD+{int((fm['speed']-1)*100)}%", ticks=(0.25,0.60,0.90), icon="bolt")

    row5_r = pygame.Rect(lx, HUD_ROW5_Y, full_w, HUD_ROW5_H)
    if active_boss:
        bc = active_boss.spec["c_main"]
        is_gq = getattr(active_boss, "is_golden_queen", False)
        is_tg = getattr(active_boss, "is_taragoliath", False)
        draw_pixel_box(screen, row5_r, p, (48,36,20) if is_gq else ((46,24,20) if is_tg else (48,26,34)), border=bc, notch=1)
        if is_tg:
            ptag = ("", " · BROOD WRATH!", " · NIGHTMARE!")[max(0, min(2, active_boss.phase - 1))]
            bl = f"TARAGOLIATH{ptag}"
        elif is_gq: bl = f"GOLDEN QUEEN{' · WRATH!' if active_boss.phase>=2 else ''}"
        else: bl = f"BOSS: {active_boss.spec['name']} (x{active_boss.growth_factor:.2f}){' · FEEDING!' if active_boss.eat_timer>0 else (' · ATTACK!' if active_boss.telegraph_timer>0 else '')}"
        bw2 = max(90, int(WIDTH*0.28)); fb = fit_font(bl, max(80, full_w-bw2-int(34*UI_S)), max(12, int(14*UI_S)), 9, True)
        isc5 = max(1, (HUD_ROW5_H-p*4)//8); blit_pixel_icon(screen, "crown" if is_gq else ("trophy_t" if is_tg else "boss"), lx+p*3, row5_r.y+(HUD_ROW5_H-8*isc5)//2, scale=isc5)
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
            draw_text_shadow(screen, font_label, "GOLDEN AGE", (WIDTH-HUD_PAD_X-p*3, HUD_ROW5_Y+(HUD_ROW5_H-font_label.get_height())//2), UI_GOLD, UI_SH, align_right=True, off=1)

# ==================== MAIN LOOP ====================
BACK_KEY = getattr(pygame, "K_AC_BACK", None)
running, menu_clock_sec = True, 0.0

while running:
    target_fps = game_settings["fps"] if game_state == "PLAYING" else 30
    dt_sec = min(0.05, max(0.001, clock.tick(target_fps) / 1000.0))
    dt60 = dt_sec * 60.0; menu_clock_sec += dt_sec
    if save_toast_timer > 0: save_toast_timer = max(0.0, save_toast_timer - dt_sec)
    update_border_color(menu_clock_sec, active_boss if game_state in ("PLAYING","PAUSED") else None, dt_sec)

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            if game_state in ("PLAYING","PAUSED"): save_game(False)
            running = False
        elif event.type == pygame.KEYDOWN and (event.key==pygame.K_ESCAPE or (BACK_KEY and event.key==BACK_KEY)):
            if game_state=="PLAYING": is_user_touching = False; scorpion.leap_state = None; game_state = "PAUSED"
            elif game_state=="PAUSED": game_state = "PLAYING"
            elif game_state=="DEV_EDIT": game_state = "OPTIONS"
            elif game_state=="OPTIONS": game_state = options_return_state
            elif game_state in ("INSTRUCTIONS","GAME_OVER"): game_state = "MENU"
        elif event.type == pygame.MOUSEBUTTONDOWN:
            if game_state == "PLAYING":
                if pause_btn_rect.inflate(16, 16).collidepoint(event.pos):
                    is_user_touching = False
                    if scorpion.leap_state in ("charging", "aiming"): scorpion.leap_state = None; scorpion.leap_charge = 0.0
                    game_state = "PAUSED"
                elif mercy_timer <= 0 and scorpion.leap_state != "leaping" and scorpion.cocoon_timer <= 0:
                    is_user_touching = True; scorpion.ambush_timer = 0.0; scorpion.auto_hunt_target = None
                    if scorpion.is_burrowed and scorpion.leap_state is None:
                        scorpion.leap_state = "charging"; scorpion.leap_charge = 0.0; scorpion.leap_touch_start = event.pos
                    else:
                        now_ms = pygame.time.get_ticks()
                        if now_ms-last_click_time < DOUBLE_CLICK_THRESH: scorpion.trigger_slam(ants)
                        last_click_time = now_ms; target_x, target_y = clamp_x(event.pos[0]), clamp_y(event.pos[1])
            else:
                if game_state == "OPTIONS" and haptic_bar_rect.collidepoint(event.pos):
                    dragging_haptic = True; game_settings["haptics"] = True; _apply_haptic_lvl_from_x(event.pos[0])
                else:
                    for rect, act in active_buttons:
                        if rect.collidepoint(event.pos):
                            if not handle_ui_action(act): running = False
                            break
        elif event.type == pygame.MOUSEMOTION:
            if game_state == "PLAYING" and is_user_touching and mercy_timer <= 0 and scorpion.cocoon_timer <= 0:
                if scorpion.leap_state == "charging":
                    if math.hypot(event.pos[0]-scorpion.leap_touch_start[0], event.pos[1]-scorpion.leap_touch_start[1]) > 24.0:
                        scorpion.leap_state = None; scorpion.leap_charge = 0.0; scorpion.unburrow()
                        target_x, target_y = clamp_x(event.pos[0]), clamp_y(event.pos[1])
                elif scorpion.leap_state == "aiming": scorpion._set_leap_aim(event.pos[0], event.pos[1])
                elif scorpion.leap_state is None: target_x, target_y = clamp_x(event.pos[0]), clamp_y(event.pos[1]); scorpion.ambush_timer = 0.0
            elif game_state=="OPTIONS" and dragging_haptic: _apply_haptic_lvl_from_x(event.pos[0])
        elif event.type == pygame.MOUSEBUTTONUP:
            if game_state == "PLAYING":
                if scorpion.leap_state == "charging": scorpion.leap_state = None; scorpion.leap_charge = 0.0
                elif scorpion.leap_state == "aiming":
                    h0 = scorpion.segments[0]
                    if math.hypot(scorpion.leap_aim_pos[0]-h0.x, scorpion.leap_aim_pos[1]-h0.y) >= 35.0: scorpion.start_burrow_leap(*scorpion.leap_aim_pos)
                    else: scorpion.leap_state = None; scorpion.leap_charge = 0.0
            is_user_touching = False; dragging_haptic = False

    if not running: break
    day_blend = get_day_blend(play_time_ms)
    is_night = (day_blend < 0.35)
    active_hill_count = sum(1 for h in anthills if h.active)

    if game_state in ("MENU","INSTRUCTIONS","OPTIONS","DEV_EDIT"):
        draw_terrarium_menu_backdrop(dt_sec)
        if game_state == "MENU": active_buttons = draw_main_menu(menu_clock_sec)
        elif game_state == "INSTRUCTIONS": active_buttons = draw_instructions_screen()
        elif game_state == "OPTIONS": active_buttons = draw_options_screen()
        else: active_buttons = draw_dev_edit_screen()
        pygame.display.flip(); continue

    if game_state == "PLAYING":
        if hitstop_timer > 0:
            hitstop_timer = max(0.0, hitstop_timer - dt_sec)
        else:
            play_time_ms += dt_sec*1000.0; autosave_timer += dt_sec
            if (autosave_needed or autosave_timer>=25.0) and mercy_timer<=0:
                save_game(False); autosave_timer = 0.0; autosave_needed = False
            if queen_cooldown_sec > 0: queen_cooldown_sec = max(0.0, queen_cooldown_sec-dt_sec)

            # Random weather + 16-bit procedural ambient audio!
            weather.update(dt_sec, is_night, day_blend, scorpion)

            # Post-Queen Little Goliath Teaser Spider
            if queen_defeated and teaser_spider is None:
                teaser_spawn_delay -= dt_sec
                if teaser_spawn_delay <= 0: teaser_spider = TeaserSpider()
            if teaser_spider is not None: teaser_spider.update(dt_sec)

            # Night + Rain + SLAM TaraGoliath summoning countdown!
            if taragoliath_summon_timer > 0:
                taragoliath_summon_timer -= dt_sec; add_shake(6)
                if taragoliath_summon_timer <= 0:
                    taragoliath_summon_timer = 0.0
                    active_boss = TaraGoliathBoss(WIDTH*0.5, MIN_Y + (MAX_Y - MIN_Y)*0.44)
                    save_game(False)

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
                        active_boss = GoldenQueenBoss(gcx, MIN_Y-70, 1); play_snd(snd_queen); add_shake(22); haptic(300,255); save_game(False)

            if mercy_timer > 0:
                mercy_timer -= dt_sec; mbeat = int(5.0-max(0.0, mercy_timer))
                if mbeat > mercy_beat_idx and mbeat <= 4: mercy_beat_idx = mbeat; play_snd(snd_step); haptic(45,115)
                if mercy_timer <= 0:
                    mercy_timer = 0.0
                    if mercy_outcome and active_boss is not None:
                        scorpion.hp, scorpion.invulnerable_timer = scorpion.max_hp, 100.0
                        active_boss.hp, active_boss.retreat_timer = active_boss.max_hp, 72.0
                        active_boss.attack_timer = active_boss.telegraph_timer = active_boss.dash_timer = 0.0
                        flash_alpha, flash_color = 190.0, UI_GOLD; h0 = scorpion.segments[0]
                        shockwaves.append([h0.x,h0.y,6,240,UI_GOLD]); emit_particles(h0.x,h0.y,UI_GOLD,28,1.3)
                        play_snd(snd_queen); play_snd(snd_evolve); haptic(260,245)
                        spawn_float_text(h0.x,h0.y-46,"QUEEN'S MERCY!",UI_GOLD,1.2,75); spawn_float_text(h0.x,h0.y-18,"REVIVED!",(252,242,184),1.0,75)
                    else:
                        last_death_stats = {"lvl":scorpion.evo_level,"bugs":scorpion.bugs_eaten,"hills":active_hill_count,"boss":"GOLDEN QUEEN"}
                        delete_save_file(); game_state = "GAME_OVER"; play_snd(snd_slam); add_shake(26); haptic(450,255)

            if is_user_touching and mercy_timer<=0 and scorpion.leap_state is None and scorpion.cocoon_timer <= 0:
                mp = pygame.mouse.get_pos(); target_x, target_y = clamp_x(mp[0]), clamp_y(mp[1]); scorpion.ambush_timer = 0.0
            head, fm, hb = scorpion.segments[0], scorpion.get_frenzy_mults(), scorpion.get_hitbox_bonus()

            surv_dna = []
            for d in dna_pickups:
                if not d.update(dt60): continue
                if mercy_timer<=0 and not scorpion.is_burrowed and scorpion.leap_state != "leaping" and scorpion.cocoon_timer <= 0 and dna_collected<100 and math.hypot(head.x-d.x,head.y-d.y)<64+hb*0.6:
                    gain = scorpion.dna_bonus(int(round(4*fm["dna"]))); dna_collected = min(100,dna_collected+gain)
                    play_snd(snd_dna); haptic(50,150); emit_particles(d.x,d.y,(92,224,126),12); spawn_float_text(d.x,d.y-16,f"+{gain} DNA",(112,238,142),0.86); continue
                surv_dna.append(d)
            dna_pickups = surv_dna

            for h in anthills: h.update(dt60)

            # Fireflies & Caterpillars react dynamically to WEATHER!
            if weather.mode == "SAND":
                fireflies.clear(); caterpillars.clear()
            else:
                desired_flies = (24 if is_night else 18) if weather.mode == "RAIN" else (16 if is_night else 11)
                next_fly_timer -= dt_sec
                if len(fireflies)<desired_flies and next_fly_timer<=0:
                    fireflies.append(Firefly(rare=(random.random()<0.09)))
                    next_fly_timer = random.uniform(0.45, 1.0) if weather.mode=="RAIN" else random.uniform(1.0, 2.2)
                surv_flies = []
                for fl in fireflies:
                    if not fl.update(dt60, head.x, head.y, scorpion.is_burrowed or mercy_timer>0): continue
                    if mercy_timer<=0 and not scorpion.is_burrowed and scorpion.leap_state != "leaping" and scorpion.cocoon_timer <= 0 and (is_user_touching or scorpion.auto_hunting) and math.hypot(head.x-fl.x,head.y-fl.y)<48+hb*0.6:
                        flies_eaten += 1; gain = scorpion.dna_bonus(int(round((4 if fl.is_rare else 1)*fm["dna"]))); dna_collected = min(100,dna_collected+gain)
                        scorpion.add_frenzy(6.0 if fl.is_rare else 3.0); play_snd(snd_fly); emit_particles(fl.x,fl.y,fl.color,9,0.8)
                        spawn_float_text(fl.x,fl.y-14,f"+{gain} DNA" if fl.is_rare else f"+{gain}",fl.color,0.78); continue
                    surv_flies.append(fl)
                fireflies = surv_flies

                max_cats = 6 if weather.mode == "RAIN" else 3
                next_cat_timer -= dt_sec
                if len(caterpillars)<max_cats and next_cat_timer<=0:
                    caterpillars.append(Caterpillar())
                    next_cat_timer = random.uniform(3.8, 6.2) if weather.mode=="RAIN" else random.uniform(10.0, 15.0)
                caterpillars = [c for c in caterpillars if c.update(dt60)]

            # Ground Silk Traps (3s snare; MAGMA burns them!)
            surv_traps = []
            for st in silk_traps:
                if not st.update(dt_sec): continue
                if mercy_timer<=0 and not scorpion.is_burrowed and scorpion.leap_state != "leaping" and scorpion.cocoon_timer <= 0 and scorpion.hits_circle(st.x, st.y, st.rad*0.72):
                    if scorpion.is_magma:
                        emit_magma_embers(st.x, st.y, 10); play_snd(snd_crack, 200)
                        spawn_float_text(st.x, st.y - 16, "BURNED!", (248, 186, 82), 0.78, 30); continue
                    else:
                        scorpion.apply_webbed(3.0); continue
                surv_traps.append(st)
            silk_traps = surv_traps

            # Armored Ladybugs (2.25x bigger, eats caterpillars ~every 30s)
            if len(ladybugs) < 2:
                next_ladybug_timer -= dt_sec
                if next_ladybug_timer <= 0: ladybugs.append(ArmoredLadybug()); next_ladybug_timer = random.uniform(25.0, 35.0)
            surv_lb = []
            for lb in ladybugs:
                if not lb.update(dt60, caterpillars): continue
                if mercy_timer <= 0 and not scorpion.is_burrowed and scorpion.leap_state != "leaping" and scorpion.cocoon_timer <= 0 and not scorpion.is_feasting:
                    if math.hypot(head.x - lb.x, head.y - lb.y) < 74 + hb:
                        if lb.armor_hp == 0: lb.consume(scorpion); continue
                        elif lb.clank_cd <= 0 and (is_user_touching or scorpion.auto_hunting):
                            lb.clank_cd = 0.65; play_snd(snd_clank); haptic(35, 110)
                            emit_particles((head.x+lb.x)*0.5, (head.y+lb.y)*0.5, (250, 232, 168), 7, 0.9)
                            spawn_float_text(lb.x, lb.y - 34, "ARMORED!", (236, 112, 112), 0.84, 30)
                surv_lb.append(lb)
            ladybugs = surv_lb

            # Centipede (-30% size, emerges from sand, FULL-BODY poison, 50% coil, respawn ONLY after dead!)
            if len(centipedes) == 0:
                next_centipede_timer -= dt_sec
                if next_centipede_timer <= 0: centipedes.append(Centipede(head.x, head.y))
            surv_cp = []
            for cp in centipedes:
                if not cp.update(dt60, scorpion, ants, fireflies, caterpillars, active_boss): continue
                if mercy_timer <= 0 and not scorpion.is_burrowed and scorpion.leap_state != "leaping" and scorpion.cocoon_timer <= 0 and not scorpion.is_feasting and not cp.captured_by_player:
                    vis_n = cp.visible_count
                    if vis_n > 0:
                        hit_cp = any(math.hypot(head.x - s["x"], head.y - s["y"]) < 48 + hb*0.5 for s in cp.segs[:vis_n])
                        if hit_cp:
                            if scorpion.is_magma: scorpion.trigger_centipede_feast(cp)
                            elif cp.bite_cd <= 0:
                                cp.bite_cd = 1.4; cp.coil_timer = 0.0; cp.release_eaten_ant(); scorpion.apply_poison()
                surv_cp.append(cp)
            centipedes = surv_cp

            # Scarab Roller (spawns ONLY after first 5 bosses are defeated, 100% immune!)
            if bosses_defeated >= 5 and active_boss is None and queen_event_mode != "dread5s" and mercy_timer <= 0:
                if len(scarab_rollers) == 0 and len(scarab_balls) == 0:
                    next_scarab_timer -= dt_sec
                    if next_scarab_timer <= 0: scarab_rollers.append(ScarabRoller()); next_scarab_timer = random.uniform(16.0, 24.0)
            scarab_rollers = [sr for sr in scarab_rollers if sr.update(dt60, ants, scorpion)]
            surv_balls = []
            for bl in scarab_balls:
                if bl.update(ants, dt60): surv_balls.append(bl)
                else:
                    for ca in bl.carriers: ca.carrying_ball = None
            scarab_balls = surv_balls

            next_nugget_timer -= dt_sec
            if next_nugget_timer<=0 and len(big_nuggets)<2 and (any(not h.active or h.needs_repair for h in anthills) or is_queen_feeding_active()):
                big_nuggets.append(BigNugget(random.uniform(MIN_X+75,MAX_X-75), random.uniform(MIN_Y+75,MAX_Y-75))); next_nugget_timer = random.uniform(10.0,16.0)
            surv_nug = []
            for nug in big_nuggets:
                if mercy_timer<=0 and scorpion.leap_state != "leaping" and scorpion.cocoon_timer <= 0 and math.hypot(head.x-nug.x,head.y-nug.y)<60+hb*0.6 and (is_user_touching or scorpion.auto_hunting) and not scorpion.is_burrowed:
                    gain = scorpion.dna_bonus(int(round(6*fm["dna"]))); dna_collected = min(100,dna_collected+gain)
                    scorpion.add_frenzy(6.0); play_snd(snd_dna); haptic(60,170); emit_particles(nug.x,nug.y,(238,196,92),14)
                    spawn_float_text(nug.x,nug.y-18,f"+{gain} DNA",(248,218,108),0.9)
                    for ca in nug.carriers: ca.carrying_nugget = None
                    continue
                if nug.update(ants, dt60): surv_nug.append(nug)
                else:
                    for ca in nug.carriers: ca.carrying_nugget = None
            big_nuggets = surv_nug

            if boss_schedule_idx<len(boss_schedule) and scorpion.evo_level>=boss_schedule[boss_schedule_idx] and not active_boss:
                door_open_progress = 1.0; play_snd(snd_door)
                active_boss = CyberBossScorpion((MIN_X+MAX_X)//2, MIN_Y-50, boss_schedule_idx); boss_schedule_idx += 1
            if door_open_progress>0 and queen_event_mode not in ("omen80","dread5s"): door_open_progress = max(0.0, door_open_progress-0.015*dt60)

            while len(ants) < min(8, 6+max(0,(active_hill_count-4)//2)): ants.append(Ant())

            should_hunt = scorpion.auto_hunting and scorpion.ambush_timer<=0 and not scorpion.is_burrowed and mercy_timer<=0 and scorpion.leap_state is None and scorpion.cocoon_timer <= 0
            if not is_user_touching and not scorpion.is_feasting and scorpion.leap_state is None and scorpion.cocoon_timer <= 0:
                if active_boss and active_boss.state in ("active","walk","idle","crouch") and should_hunt: scorpion.auto_hunt_target = None; target_x, target_y = active_boss.x, active_boss.y
                elif should_hunt:
                    va = [b for b in ants if b.is_visible()]
                    if va:
                        nr = min(va, key=lambda b: math.hypot(head.x-b.x,head.y-b.y)); cur = scorpion.auto_hunt_target
                        if cur is None or cur not in va or math.hypot(head.x-nr.x,head.y-nr.y)+90 < math.hypot(head.x-cur.x,head.y-cur.y): scorpion.auto_hunt_target = nr
                        target_x, target_y = scorpion.auto_hunt_target.x, scorpion.auto_hunt_target.y
                    else: scorpion.auto_hunt_target = None; target_x, target_y = head.x, head.y
                else: scorpion.auto_hunt_target = None; target_x, target_y = head.x, head.y

            if active_boss:
                active_boss.update(head.x, head.y, ants, scorpion, dt60)
                is_tg = getattr(active_boss, "is_taragoliath", False)
                is_gq = getattr(active_boss, "is_golden_queen", False)
                hit_r = (86.0 if is_tg else (96.0 if is_gq else 70.0*active_boss.scale)) + hb*0.4
                boss_vuln = (active_boss.state in ("active","walk","idle","crouch","eat"))
                if active_boss and mercy_timer<=0 and not scorpion.is_burrowed and scorpion.leap_state != "leaping" and scorpion.cocoon_timer <= 0 and math.hypot(head.x-active_boss.x,head.y-active_boss.y)<hit_r and not scorpion.is_feasting and boss_vuln and scorpion.boss_hit_cooldown<=0:
                    scorpion.add_frenzy(4.0); active_boss.take_stinger_hit(int(round((6 if scorpion.is_magma else 4)*fm["dmg"]))); scorpion.boss_hit_cooldown = 34.0

            surv_proj = []
            for prj in boss_projectiles:
                prj[0] += prj[2]*dt60; prj[1] += prj[3]*dt60; prj[4] -= dt60
                if mercy_timer<=0 and not scorpion.is_burrowed and scorpion.leap_state != "leaping" and scorpion.cocoon_timer <= 0 and scorpion.hits_circle(prj[0], prj[1], 10.0):
                    pdmg = 26.2 if prj[5]=="GOLDEN QUEEN" else 19.8
                    scorpion.take_damage(pdmg, True, prj[5]); scorpion.hunger = max(0.0, scorpion.hunger-100); spill_blood(prj[0],prj[1],prj[6],6); continue
                if prj[4]>0 and MIN_X<prj[0]<MAX_X and MIN_Y<prj[1]<MAX_Y: surv_proj.append(prj)
            boss_projectiles = surv_proj

            surv_spj = []
            for spj in spider_projectiles:
                spj[0] += spj[2]*dt60; spj[1] += spj[3]*dt60; spj[4] -= dt60
                if mercy_timer<=0 and not scorpion.is_burrowed and scorpion.leap_state != "leaping" and scorpion.cocoon_timer <= 0 and scorpion.hits_circle(spj[0], spj[1], 12.0):
                    if scorpion.is_magma:
                        emit_magma_embers(spj[0], spj[1], 8); continue
                    scorpion.take_damage(10.0, True, "TARAGOLIATH"); scorpion.apply_webbed(3.0); continue
                if spj[4]>0 and MIN_X<spj[0]<MAX_X and MIN_Y<spj[1]<MAX_Y: surv_spj.append(spj)
            spider_projectiles = surv_spj

            for ant in list(ants):
                ant.update(head.x, head.y, scorpion.is_burrowed or mercy_timer>0, ants, dt60, day_blend, fireflies, scorpion, active_boss)
                if mercy_timer<=0 and scorpion.leap_state != "leaping" and scorpion.cocoon_timer <= 0 and ant.is_visible() and math.hypot(head.x-ant.x,head.y-ant.y)<62+hb and not scorpion.is_feasting and (is_user_touching or scorpion.auto_hunting) and not scorpion.is_burrowed:
                    if random.random()<0.16 or ant.is_gold: dna_pickups.append(DNAPickup(ant.x, ant.y))
                    scorpion.trigger_feast(ant.x, ant.y, ant.blood_col, ant.is_gold); ant.respawn(is_night)

            scorpion.update(target_x, target_y, is_user_touching, ants, dt60)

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
        scaled = pygame.transform.scale(low_world_surf, (WIDTH, HEIGHT))
        screen.fill(UI_SH); screen.blit(scaled, (sx, sy))
    else:
        if game_state=="PLAYING": screen_shake = 0.0
        pygame.transform.scale(low_world_surf, (WIDTH, HEIGHT), screen)

    for ft in floating_texts: ft.draw(screen)
    if flash_alpha>0 and game_state=="PLAYING":
        flash_surf.fill(flash_color); flash_surf.set_alpha(int(flash_alpha)); screen.blit(flash_surf, (0,0))
        flash_alpha = max(0.0, flash_alpha-12.0*dt60)
    render_hud(is_night, day_blend, active_hill_count)
    active_buttons = draw_pause_popup(active_hill_count) if game_state=="PAUSED" else (draw_game_over_screen() if game_state=="GAME_OVER" else [])
    pygame.display.flip()

pygame.quit()
sys.exit()
