import pygame
import math
import sys
import os
import json
import random
import array
import colorsys

# ==================== PUTANJE, POSTAVKE I SAVE SUSTAV ====================
def _data_path(filename):
    try:
        base = os.path.dirname(os.path.abspath(__file__))
    except Exception:
        base = os.getcwd()
    return os.path.join(base, filename)

SETTINGS_FILE = _data_path("apex_titan_settings.json")
SAVE_FILE = _data_path("apex_titan_save.json")

game_settings = {"sound": True, "haptics": True, "shake": True}

def load_settings():
    try:
        if os.path.exists(SETTINGS_FILE):
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                for k in ("sound", "haptics", "shake"):
                    if k in data:
                        game_settings[k] = bool(data[k])
    except Exception:
        pass

def save_settings():
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(game_settings, f, indent=2)
    except Exception:
        pass

def has_save_file():
    try:
        return os.path.exists(SAVE_FILE)
    except Exception:
        return False

def get_save_summary():
    try:
        with open(SAVE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        lvl = int(data["scorpion"]["evo_level"])
        active_h = sum(1 for h in data["anthills"] if h.get("active"))
        return f"LVL {lvl} · {active_h}/8 mravinjaka"
    except Exception:
        return None

def delete_save_file():
    try:
        if os.path.exists(SAVE_FILE):
            os.remove(SAVE_FILE)
    except Exception:
        pass

load_settings()

# ==================== SIGURAN HAPTIČKI SUSTAV ZA ANDROID ====================
vibrate_fn = lambda ms, strength=255: None
try:
    from jnius import autoclass
    PythonActivity = autoclass('org.kivy.android.PythonActivity')
    activity = PythonActivity.mActivity
    Context = autoclass('android.content.Context')
    vibrator_service = activity.getSystemService(Context.VIBRATOR_SERVICE)
    sdk_int = autoclass('android.os.Build$VERSION').SDK_INT
    VibrationEffect = autoclass('android.os.VibrationEffect') if sdk_int >= 26 else None

    def trigger_vibe(ms, strength=255):
        try:
            if vibrator_service and vibrator_service.hasVibrator():
                if VibrationEffect and sdk_int >= 26:
                    vibrator_service.vibrate(VibrationEffect.createOneShot(int(ms), min(255, max(1, int(strength)))))
                else:
                    vibrator_service.vibrate(int(ms))
        except Exception:
            pass
    vibrate_fn = trigger_vibe
except Exception:
    pass

def haptic(ms, strength=255):
    if game_settings["haptics"] and vibrate_fn:
        try:
            vibrate_fn(ms, strength)
        except Exception:
            pass

# ==================== PROCEDURALNI ZVUKOVI ====================
audio_enabled = False
snd_step = snd_catch = snd_tear = snd_chew = snd_sting = None
snd_evolve = snd_burrow = snd_breath = snd_slam = snd_door = None
snd_charge = snd_dna = snd_hurt = snd_queen = snd_build = None

try:
    pygame.mixer.pre_init(22050, -16, 1, 512)
    pygame.init()
    pygame.mixer.init()

    def synthesize_sound(sample_fn, duration_sec, volume=0.7):
        sr = 22050
        n = int(sr * duration_sec)
        buf = array.array('h')
        for i in range(n):
            t = i / sr
            s = max(-1.0, min(1.0, sample_fn(t, duration_sec))) * volume
            buf.append(int(s * 32767))
        return pygame.mixer.Sound(buffer=buf.tobytes())

    snd_step = synthesize_sound(lambda t, d: (math.sin(2 * math.pi * (140 - t * 2000) * t) * 0.6 + random.uniform(-0.3, 0.3)) * (1.0 - t / d) ** 2, 0.05, 0.42)
    snd_catch = synthesize_sound(lambda t, d: (random.uniform(-0.9, 0.9) if t < 0.015 else math.sin(2 * math.pi * 320 * t) * (1.0 - t / d)), 0.08, 0.72)
    snd_tear = synthesize_sound(lambda t, d: (random.uniform(-0.7, 0.7) * math.sin(2 * math.pi * 60 * t)) * (1.0 - (t / d) ** 0.5), 0.14, 0.8)
    snd_chew = synthesize_sound(lambda t, d: math.sin(2 * math.pi * (260 - t * 800) * t) * (1.0 - t / d) + random.uniform(-0.25, 0.25) * (1.0 - t / d), 0.09, 0.62)
    snd_sting = synthesize_sound(lambda t, d: (math.sin(2 * math.pi * (180 + t * 900) * t) * 0.7 + (random.uniform(-0.8, 0.8) if t > 0.1 else 0)) * (1.0 - t / d), 0.22, 0.92)
    snd_evolve = synthesize_sound(lambda t, d: math.sin(2 * math.pi * (110 + t * 650) * t) * math.sin(2 * math.pi * 12 * t) * (1.0 - (t / d) ** 2), 0.45, 0.88)
    snd_burrow = synthesize_sound(lambda t, d: (random.uniform(-0.8, 0.8) * math.sin(2 * math.pi * 45 * t)) * (1.0 - t / d), 0.25, 0.72)
    snd_breath = synthesize_sound(lambda t, d: (random.uniform(-0.4, 0.4) * (1.0 - math.cos(2 * math.pi * t / d))) * 0.5, 0.40, 0.30)
    snd_slam = synthesize_sound(lambda t, d: (math.sin(2 * math.pi * (80 - t * 250) * t) * 0.8 + random.uniform(-0.5, 0.5)) * (1.0 - t / d), 0.30, 0.95)
    snd_door = synthesize_sound(lambda t, d: (math.sin(2 * math.pi * 90 * t) + random.uniform(-0.3, 0.3)) * (1.0 - math.cos(2 * math.pi * t / d)), 0.50, 0.7)
    snd_charge = synthesize_sound(lambda t, d: math.sin(2 * math.pi * (70 + t * 400) * t) * (1.0 - t / d), 0.35, 0.88)
    snd_dna = synthesize_sound(lambda t, d: math.sin(2 * math.pi * (520 + t * 950) * t) * (1.0 - t / d), 0.18, 0.78)
    snd_hurt = synthesize_sound(lambda t, d: (math.sin(2 * math.pi * (160 - t * 300) * t) + random.uniform(-0.4, 0.4)) * (1.0 - t / d), 0.22, 0.85)
    snd_queen = synthesize_sound(lambda t, d: (math.sin(2 * math.pi * (440 + t * 520) * t) * 0.5 + math.sin(2 * math.pi * (660 + t * 780) * t) * 0.35) * math.sin(math.pi * t / d), 0.42, 0.55)
    snd_build = synthesize_sound(lambda t, d: (math.sin(2 * math.pi * (180 + t * 280) * t) * 0.65 + math.sin(2 * math.pi * 390 * t) * 0.25) * (1.0 - t / d) ** 1.3, 0.26, 0.55)
    audio_enabled = True
except Exception:
    pygame.init()

def play_snd(snd):
    if game_settings["sound"] and audio_enabled and snd:
        try:
            snd.play()
        except Exception:
            pass

# ==================== EKRAN, FONTOVI I GRANICE ARENE ====================
info = pygame.display.Info()
WIDTH = info.current_w if info.current_w > 0 else 1080
HEIGHT = info.current_h if info.current_h > 0 else 1920
screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.FULLSCREEN if hasattr(pygame, 'FULLSCREEN') else 0)
WIDTH, HEIGHT = screen.get_size()
pygame.display.set_caption("Apex Titan")
clock = pygame.time.Clock()

_font_cache = {}
def load_ui_font(size, bold=False):
    key = (size, bold)
    if key in _font_cache:
        return _font_cache[key]
    for name in ("roboto", "notosans", "liberation sans", "dejavusans", "segoeui", "arial", "freesans", "helvetica"):
        try:
            path = pygame.font.match_font(name, bold=bold)
            if path:
                f = pygame.font.Font(path, size)
                _font_cache[key] = f
                return f
        except Exception:
            pass
    try:
        f = pygame.font.SysFont(None, size, bold=bold)
    except Exception:
        f = pygame.font.Font(None, size)
    _font_cache[key] = f
    return f

def fit_font(text, max_w, start_size, min_size=11, bold=True):
    sz = start_size
    while sz > min_size:
        f = load_ui_font(sz, bold=bold)
        if f.size(text)[0] <= max_w:
            return f
        sz -= 1
    return load_ui_font(min_size, bold=bold)

def wrap_text(text, font, max_w):
    words = text.split()
    lines = []
    cur = ""
    for w in words:
        cand = w if not cur else f"{cur} {w}"
        if font.size(cand)[0] <= max_w:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines

def draw_text_shadow(surf, font, text, pos, color, shadow=(6, 4, 8), align_right=False, align_center=False):
    s_txt = font.render(text, True, shadow)
    f_txt = font.render(text, True, color)
    x, y = pos
    if align_right:
        x -= f_txt.get_width()
    elif align_center:
        x -= f_txt.get_width() // 2
    surf.blit(s_txt, (x + 1, y + 1))
    surf.blit(f_txt, (x, y))
    return f_txt.get_width()

UI_S = max(0.88, min(1.25, WIDTH / 920.0))
HUD_PAD_X = max(14, int(18 * UI_S))
HUD_ROW1_Y = int(8 * UI_S)
HUD_ROW2_Y = int(38 * UI_S)
HUD_BAR_H = max(19, int(21 * UI_S))
HUD_ROW3_Y = HUD_ROW2_Y + HUD_BAR_H + int(6 * UI_S)
HUD_ROW4_Y = HUD_ROW3_Y + HUD_BAR_H + int(8 * UI_S)
HUD_ROW4_H = int(24 * UI_S)
HUD_BAR_HEIGHT = HUD_ROW4_Y + HUD_ROW4_H + int(8 * UI_S)

font_title_size = max(17, int(21 * UI_S))
font_title = load_ui_font(font_title_size, bold=True)
font_badge = load_ui_font(max(12, int(13 * UI_S)), bold=True)
font_label = load_ui_font(max(12, int(14 * UI_S)), bold=True)
font_value = load_ui_font(max(12, int(14 * UI_S)), bold=False)

font_menu_title = load_ui_font(max(30, int(44 * UI_S)), bold=True)
font_menu_sub = load_ui_font(max(13, int(16 * UI_S)), bold=True)
font_menu_btn = load_ui_font(max(16, int(20 * UI_S)), bold=True)
font_menu_body = load_ui_font(max(13, int(15 * UI_S)), bold=False)
font_menu_small = load_ui_font(max(11, int(13 * UI_S)), bold=False)

SAFE_PAD_X = max(14, int(WIDTH * 0.025))
SAFE_PAD_BOTTOM = max(18, int(HEIGHT * 0.022))
MIN_X = SAFE_PAD_X
MAX_X = WIDTH - SAFE_PAD_X
MIN_Y = HUD_BAR_HEIGHT + 3
MAX_Y = HEIGHT - SAFE_PAD_BOTTOM

def clamp_x(val, extra=0):
    return max(MIN_X + extra, min(MAX_X - extra, val))

def clamp_y(val, extra=0):
    return max(MIN_Y + extra, min(MAX_Y - extra, val))

def get_border_rim_tint(x, y, max_dist=75):
    min_d = min(x - MIN_X, MAX_X - x, y - MIN_Y, MAX_Y - y)
    return 1.0 - (max(0, min_d) / float(max_dist)) if min_d < max_dist else 0.0

# Dinamična boja granice (žarke boje bez bossa -> boja bossa kad se spawna!)
border_col = [0.0, 235.0, 255.0]
border_glow = [90.0, 245.0, 255.0]

def get_border_tuple():
    return (int(border_col[0]), int(border_col[1]), int(border_col[2]))

def get_border_glow_tuple():
    return (int(border_glow[0]), int(border_glow[1]), int(border_glow[2]))

def update_border_color(t_sec, boss, dt):
    if boss is not None:
        tc = boss.spec["c_main"]
        tg = boss.spec["c_glow"]
        k = min(1.0, dt * 5.0)
    else:
        hue = (t_sec * 0.14) % 1.0
        r, g, b = colorsys.hsv_to_rgb(hue, 0.90, 1.0)
        tc = (r * 255.0, g * 255.0, b * 255.0)
        tg = (min(255.0, tc[0] + 65.0), min(255.0, tc[1] + 65.0), min(255.0, tc[2] + 65.0))
        k = min(1.0, dt * 3.5)
    for i in range(3):
        border_col[i] += (tc[i] - border_col[i]) * k
        border_glow[i] += (tg[i] - border_glow[i]) * k

# ==================== PJEŠČANI TERARIJ I PIKSEL-ART POZADINA MENIJA ====================
terrain_surf = pygame.Surface((WIDTH, HEIGHT))
def generate_terrarium_surface():
    terrain_surf.fill((24, 18, 14))
    for _ in range(4800):
        rx, ry = random.randint(MIN_X, MAX_X), random.randint(MIN_Y, MAX_Y)
        gc = random.choice([(36, 26, 18), (48, 34, 24), (30, 20, 15), (60, 42, 28), (18, 12, 9), (72, 50, 34), (88, 66, 46)])
        sz = random.choice([1, 1, 2, 2, 3])
        pygame.draw.rect(terrain_surf, gc, (rx, ry, sz, sz))
    for _ in range(80):
        kx, ky, kr = random.randint(MIN_X + 15, MAX_X - 15), random.randint(MIN_Y + 15, MAX_Y - 15), random.randint(3, 8)
        pygame.draw.ellipse(terrain_surf, (12, 8, 6), (kx - kr, ky - kr // 2 + 2, kr * 2, kr))
        pygame.draw.ellipse(terrain_surf, (68, 52, 40), (kx - kr, ky - kr // 2, kr * 2, kr))
        pygame.draw.ellipse(terrain_surf, (100, 84, 66), (kx - kr + 1, ky - kr // 2, kr, kr // 2))

generate_terrarium_surface()

def generate_pixel_menu_bg():
    gw = 108
    gh = max(120, int(gw * (HEIGHT / float(max(1, WIDTH)))))
    mini = pygame.Surface((gw, gh))
    mini.fill((18, 13, 11))

    # Zrnasto piksel-tlo i kamenčići
    rng = random.Random(42)
    soil_cols = [(24, 17, 13), (32, 23, 17), (42, 30, 21), (52, 36, 25), (16, 11, 9)]
    for _ in range(gw * gh // 2):
        mini.set_at((rng.randint(2, gw - 3), rng.randint(2, gh - 3)), rng.choice(soil_cols))
    for _ in range(28):
        px, py = rng.randint(6, gw - 8), rng.randint(6, gh - 8)
        pygame.draw.rect(mini, (12, 8, 7), (px, py + 1, 3, 2))
        pygame.draw.rect(mini, (72, 56, 44), (px, py, 3, 2))
        mini.set_at((px, py), (104, 86, 68))

    # Piksel-mravinjaci u kutovima (smeđi, crveni, zeleni, zlatni bastion)
    def px_hill(cx, cy, base_c, lit_c, rim_c, glow_c=None):
        pygame.draw.rect(mini, (10, 7, 7), (cx - 8, cy - 2, 17, 8))
        pygame.draw.rect(mini, base_c, (cx - 9, cy - 4, 18, 9))
        pygame.draw.rect(mini, lit_c, (cx - 7, cy - 5, 13, 6))
        pygame.draw.rect(mini, rim_c, (cx - 4, cy - 3, 8, 4))
        pygame.draw.rect(mini, (8, 5, 6), (cx - 2, cy - 2, 4, 2))
        if glow_c:
            mini.set_at((cx, cy - 1), glow_c)
            mini.set_at((cx - 1, cy - 1), glow_c)

    px_hill(18, int(gh * 0.20), (54, 38, 25), (96, 70, 44), (124, 92, 60))
    px_hill(gw - 19, int(gh * 0.24), (66, 30, 22), (124, 56, 36), (176, 78, 46), (255, 110, 50))
    px_hill(17, int(gh * 0.78), (32, 46, 28), (62, 92, 46), (92, 138, 66))
    px_hill(gw - 19, int(gh * 0.76), (72, 52, 22), (146, 112, 38), (222, 178, 56), (255, 232, 108))

    # Mali piksel-mravi u pokretu
    px_ants = [
        (30, int(gh * 0.30), (156, 102, 58)),
        (76, int(gh * 0.36), (226, 48, 28)),
        (24, int(gh * 0.64), (48, 198, 72)),
        (82, int(gh * 0.62), (186, 52, 232)),
        (44, int(gh * 0.72), (242, 196, 44)),
        (68, int(gh * 0.84), (46, 136, 232)),
    ]
    for ax, ay, ac in px_ants:
        pygame.draw.rect(mini, (8, 5, 6), (ax - 2, ay, 6, 3))
        mini.set_at((ax - 2, ay), ac)
        mini.set_at((ax, ay), ac)
        mini.set_at((ax + 2, ay), ac)
        mini.set_at((ax + 3, ay - 1), (255, 240, 200))
        mini.set_at((ax, ay - 1), (32, 22, 18))
        mini.set_at((ax, ay + 1), (32, 22, 18))

    # Piksel zeleni DNA kristal u sredini arene
    dx, dy = gw // 2, int(gh * 0.48)
    for k in range(-6, 7):
        sx = int(math.sin(k * 0.7) * 4)
        mini.set_at((dx + sx, dy + k), (40, 255, 105))
        mini.set_at((dx - sx, dy + k), (20, 225, 190))
        if k % 2 == 0:
            pygame.draw.line(mini, (165, 255, 198), (dx - sx, dy + k), (dx + sx, dy + k), 1)

    # Silueta CYBER BOSSA na vrhu (crveno-cijan oči i oštrice)
    bx, by = gw // 2, int(gh * 0.14)
    pygame.draw.rect(mini, (8, 6, 10), (bx - 16, by - 5, 32, 14))
    pygame.draw.rect(mini, (22, 24, 30), (bx - 10, by - 6, 20, 12))
    pygame.draw.line(mini, (255, 30, 65), (bx - 10, by), (bx - 22, by + 10), 2)
    pygame.draw.line(mini, (255, 30, 65), (bx + 10, by), (bx + 22, by + 10), 2)
    pygame.draw.line(mini, (255, 30, 65), (bx - 6, by + 6), (bx - 10, by + 16), 2)
    pygame.draw.line(mini, (255, 30, 65), (bx + 6, by + 6), (bx + 10, by + 16), 2)
    mini.set_at((bx - 4, by + 4), (255, 235, 240))
    mini.set_at((bx + 4, by + 4), (255, 235, 240))
    pygame.draw.rect(mini, (255, 45, 78), (bx - 2, by - 2, 5, 4))

    # Silueta APEX TITAN ŠKORPIONA na dnu s podignutim užarenim žalcem
    sx, sy = gw // 2, int(gh * 0.87)
    for k in range(5):
        w = 10 - k
        pygame.draw.rect(mini, (10, 7, 10), (sx - w, sy - 4 + k * 2, w * 2, 4))
        pygame.draw.rect(mini, (38, 28, 38), (sx - w + 1, sy - 4 + k * 2, w * 2 - 2, 2))
    # Kliješta prema gore
    pygame.draw.line(mini, (205, 198, 218), (sx - 8, sy - 4), (sx - 16, sy - 16), 2)
    pygame.draw.line(mini, (205, 198, 218), (sx + 8, sy - 4), (sx + 16, sy - 16), 2)
    pygame.draw.rect(mini, (255, 95, 28), (sx - 17, sy - 19, 3, 4))
    pygame.draw.rect(mini, (255, 95, 28), (sx + 15, sy - 19, 3, 4))
    # Rep i žalac
    pygame.draw.line(mini, (255, 120, 32), (sx, sy + 6), (sx, sy - 11), 2)
    pygame.draw.rect(mini, (255, 232, 92), (sx - 1, sy - 13, 3, 3))

    # Okvir piksel-arene
    pygame.draw.rect(mini, (0, 225, 245), (1, 1, gw - 2, gh - 2), 1)
    return pygame.transform.scale(mini, (WIDTH, HEIGHT))

pixel_menu_bg = generate_pixel_menu_bg()
menu_sparks = [[random.uniform(0, WIDTH), random.uniform(0, HEIGHT), random.uniform(-12, 12), random.uniform(-22, -6), random.choice([(255, 190, 68), (65, 245, 130), (85, 225, 255), (255, 92, 65)]), random.choice([4, 6])] for _ in range(18)]

night_overlay_night = pygame.Surface((WIDTH, HEIGHT))
night_overlay_night.fill((5, 10, 24))
night_overlay_night.set_alpha(110)

night_overlay_twilight = pygame.Surface((WIDTH, HEIGHT))
night_overlay_twilight.fill((24, 10, 18))
night_overlay_twilight.set_alpha(60)

menu_scrim = pygame.Surface((WIDTH, HEIGHT))
menu_scrim.fill((8, 6, 12))
menu_scrim.set_alpha(145)

world_surf = pygame.Surface((WIDTH, HEIGHT))
flash_surf = pygame.Surface((WIDTH, HEIGHT))

# ==================== PALETE BOJA SKORPIONA ====================
C_GROUND_SHADOW = (6, 4, 6)
C_CHROME = (230, 242, 252)

NORM_PAL = {
    'dark': (14, 11, 15), 'plate': (30, 24, 30), 'mid': (50, 38, 48),
    'spec': (185, 175, 195), 'edge': (220, 225, 240), 'shadow_edge': (8, 6, 9),
    'neon': (255, 30, 75), 'core': (255, 130, 50), 'fissure': (180, 30, 45)
}
OD_PAL = {
    'dark': (32, 8, 10), 'plate': (64, 14, 18), 'mid': (105, 18, 26),
    'spec': (255, 195, 125), 'edge': (255, 120, 32), 'shadow_edge': (16, 4, 6),
    'neon': (255, 225, 42), 'core': (255, 245, 150), 'fissure': (255, 100, 20)
}
MAGMA_PAL = {
    'dark': (10, 6, 8), 'plate': (28, 14, 12), 'mid': (70, 20, 12),
    'spec': (255, 150, 35), 'edge': (255, 90, 18), 'shadow_edge': (6, 3, 4),
    'neon': (255, 230, 55), 'core': (255, 255, 190), 'fissure': (255, 130, 15)
}

# ==================== POMOĆNE MATEMATIČKE FUNKCIJE ====================
def solve_ik(p0_x, p0_y, p2_x, p2_y, l1, l2, flip=1):
    dx, dy = p2_x - p0_x, p2_y - p0_y
    d = min(max(math.hypot(dx, dy), 1e-4), l1 + l2 - 0.001)
    ja = math.atan2(dy, dx) + math.acos(max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)))) * flip
    return p0_x + math.cos(ja) * l1, p0_y + math.sin(ja) * l1

def to_world(lx, ly, bx, by, ang, scale_w=1.0, S=1.0):
    c, s = math.cos(ang), math.sin(ang)
    ly *= scale_w
    return int(bx + (lx * c - ly * s) * S), int(by + (lx * s + ly * c) * S)

def lerp(a, b, t):
    return a + (b - a) * t

def norm_angle(kut):
    while kut > math.pi:
        kut -= 2.0 * math.pi
    while kut < -math.pi:
        kut += 2.0 * math.pi
    return kut

def rot_oval_pts(cx, cy, rx, ry, kut, taper_back=0.0, n=18):
    ck, sk = math.cos(kut), math.sin(kut)
    pts = []
    for i in range(n):
        fi = (2.0 * math.pi * i) / n
        lx, ly = math.cos(fi) * rx, math.sin(fi) * ry
        if taper_back != 0.0 and lx < 0.0:
            ly *= max(0.26, 1.0 + (lx / rx) * taper_back)
        pts.append((int(cx + lx * ck - ly * sk), int(cy + lx * sk + ly * ck)))
    return pts

def curved_stripe_pts(cx, cy, local_x, half_w, curve, kut):
    ck, sk = math.cos(kut), math.sin(kut)
    pts = []
    for s in (-1.0, -0.5, 0.0, 0.5, 1.0):
        lx, ly = local_x - (1.0 - s * s) * curve, s * half_w
        pts.append((int(cx + lx * ck - ly * sk), int(cy + lx * sk + ly * ck)))
    return pts

def draw_electric_arc(surf, p1, p2, col_main, col_core=C_CHROME, segments=3, jitter=4, S=1.0):
    pts = [p1]
    dx, dy = (p2[0] - p1[0]) / float(segments), (p2[1] - p1[1]) / float(segments)
    for i in range(1, segments):
        pts.append((int(p1[0] + dx * i + random.uniform(-jitter, jitter) * S), int(p1[1] + dy * i + random.uniform(-jitter, jitter) * S)))
    pts.append(p2)
    for i in range(len(pts) - 1):
        pygame.draw.line(surf, col_core, pts[i], pts[i + 1], max(1, int(1.2 * S)))
        pygame.draw.line(surf, col_main, pts[i], pts[i + 1], max(1, int(2.5 * S)))

def draw_sagging_hose(surf, p1, p2, sag_amt, inertia_x, inertia_y, c_body, c_glow, S=1.0):
    mx, my = (p1[0] + p2[0]) / 2 + inertia_x, (p1[1] + p2[1]) / 2 + sag_amt + inertia_y
    pts = [(int((1 - t) ** 2 * p1[0] + 2 * (1 - t) * t * mx + t ** 2 * p2[0]),
            int((1 - t) ** 2 * p1[1] + 2 * (1 - t) * t * my + t ** 2 * p2[1])) for t in (i / 6.0 for i in range(7))]
    pygame.draw.lines(surf, c_body, False, pts, max(1, int(3.0 * S)))
    pygame.draw.lines(surf, c_glow, False, pts, max(1, int(1.2 * S)))

def draw_coil_spring(surf, p1, p2, compression, c_spring, num_coils=5, S=1.0):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    dist = math.hypot(dx, dy)
    if dist < 2:
        return
    ux, uy = dx / dist, dy / dist
    nx, ny = -uy, ux
    pygame.draw.line(surf, C_CHROME, p1, p2, max(1, int(2.5 * S)))
    coil_r = (4.0 + (1.0 - compression) * 3.5) * S
    pts = [p1] + [(int(p1[0] + ux * (dist * i / (num_coils * 2.0)) + nx * (coil_r * (1 if i % 2 else -1))),
                   int(p1[1] + uy * (dist * i / (num_coils * 2.0)) + ny * (coil_r * (1 if i % 2 else -1)))) for i in range(1, num_coils * 2)] + [p2]
    pygame.draw.lines(surf, (15, 15, 18), False, pts, max(1, int(3.8 * S)))
    pygame.draw.lines(surf, c_spring, False, pts, max(1, int(1.8 * S)))

# ==================== DNA, GRUMENJE, TRAGOVI I EFEKTI ====================
class DNAPickup:
    def __init__(self, x, y):
        self.x, self.y = clamp_x(x, 15), clamp_y(y, 15)
        self.life = 720
        self.pulse = random.uniform(0, math.pi * 2)

    def update(self):
        self.pulse += 0.08
        self.life -= 1
        return self.life > 0

    def draw(self, surf):
        fade = min(1.0, self.life / 60.0)
        sz = 13 + math.sin(self.pulse) * 3
        pts1, pts2 = [], []
        for i in range(6):
            y_off = (i - 3.0) * 4.5
            x_off = math.sin(self.pulse + (i / 5.0) * math.pi * 2) * (sz * 0.7)
            p1, p2 = (self.x + x_off, self.y + y_off), (self.x - x_off, self.y + y_off)
            pts1.append(p1); pts2.append(p2)
            pygame.draw.line(surf, (160, 255, 190), p1, p2, 1)
        pygame.draw.lines(surf, (40, 255, 90), False, pts1, 3)
        pygame.draw.lines(surf, (20, 240, 150), False, pts2, 3)
        pygame.draw.circle(surf, (255, 255, 255), (int(self.x), int(self.y)), max(1, int(3 * fade)))

class BigNugget:
    def __init__(self, x, y):
        self.x, self.y = clamp_x(x, 60), clamp_y(y, 60)
        self.life = 1400
        self.carriers = []
        self.target_hill = None
        self.shape = [random.uniform(0.78, 1.18) for _ in range(7)]
        self.pulse = random.uniform(0, 6.28)

    def update(self, active_ants):
        self.life -= 1
        self.pulse += 0.06
        self.carriers = [a for a in self.carriers if a in active_ants and not a.captured_by_boss and not a.is_fleeing and a.paralyzed_timer <= 0 and a.in_tunnel_timer <= 0 and math.hypot(a.x - self.x, a.y - self.y) < 38]
        if self.target_hill and self.target_hill.active and self.target_hill.grains >= self.target_hill.grains_needed:
            incomplete = [h for h in anthills if not h.active or h.grains < h.grains_needed]
            self.target_hill = random.choice(incomplete) if incomplete else None
        if self.carriers and self.target_hill is None:
            incomplete = [h for h in anthills if not h.active or h.grains < h.grains_needed]
            if incomplete:
                self.target_hill = min(incomplete, key=lambda h: math.hypot(h.x - self.x, h.y - self.y))
        if self.carriers and self.target_hill:
            dx, dy = self.target_hill.x - self.x, self.target_hill.y - self.y
            d = math.hypot(dx, dy)
            if d < 28:
                for _ in range(3):
                    self.target_hill.add_grain()
                for c_ant in self.carriers:
                    c_ant.carrying_nugget = None
                return False
            spd = 0.28 if len(self.carriers) == 1 else 1.15
            self.x = clamp_x(self.x + (dx / d) * spd, 22)
            self.y = clamp_y(self.y + (dy / d) * spd, 22)
        return self.life > 0

    def draw(self, surf):
        r = 10
        pts_sh = [(int(self.x + 3 + math.cos(i * 2 * math.pi / 7) * r * f), int(self.y + 4 + math.sin(i * 2 * math.pi / 7) * r * f)) for i, f in enumerate(self.shape)]
        pts = [(int(self.x + math.cos(i * 2 * math.pi / 7) * r * f), int(self.y + math.sin(i * 2 * math.pi / 7) * r * f)) for i, f in enumerate(self.shape)]
        pygame.draw.polygon(surf, C_GROUND_SHADOW, pts_sh)
        pygame.draw.polygon(surf, (186, 138, 66), pts)
        pygame.draw.polygon(surf, (112, 78, 34), pts, 2)
        pygame.draw.circle(surf, (248, 220, 145), (int(self.x - 2), int(self.y - 2)), 3)
        if len(self.carriers) == 1:
            pygame.draw.circle(surf, (215, 175, 95), (int(self.x), int(self.y)), int(14 + math.sin(self.pulse) * 4), 1)

class BloodDrop:
    def __init__(self, x, y, vx, vy, color, size=4):
        self.x, self.y, self.vx, self.vy, self.color, self.size, self.life = x, y, vx, vy, color, size, 220

    def update(self):
        if abs(self.vx) > 0.08 or abs(self.vy) > 0.08:
            self.x, self.y = clamp_x(self.x + self.vx), clamp_y(self.y + self.vy)
            self.vx *= 0.84; self.vy *= 0.84
        self.life -= 1
        return self.life > 0

    def draw(self, surf):
        fade = min(1.0, self.life / 40.0)
        c = (int(self.color[0] * fade), int(self.color[1] * fade), int(self.color[2] * fade))
        pygame.draw.circle(surf, c, (int(self.x), int(self.y)), max(1, int(self.size * (0.8 + 0.2 * fade))))

class StainedFootprint:
    def __init__(self, x, y, radius, color):
        self.x, self.y, self.radius, self.color, self.life, self.max_life = x, y, radius, color, 120, 120

    def update(self):
        self.life -= 1
        return self.life > 0

    def draw(self, surf):
        fade = self.life / float(self.max_life)
        c = (int(self.color[0] * fade), int(self.color[1] * fade), int(self.color[2] * fade))
        pygame.draw.ellipse(surf, c, (int(self.x - self.radius), int(self.y - self.radius * 0.6), int(self.radius * 2), int(self.radius * 1.2)))

class MoltenFootprint:
    def __init__(self, x, y, radius):
        self.x, self.y, self.radius, self.life, self.max_life = x, y, radius, 90, 90

    def update(self):
        self.life -= 1
        return self.life > 0

    def draw(self, surf):
        fade = self.life / float(self.max_life)
        r = max(1, int(self.radius * fade))
        pygame.draw.circle(surf, (int(255 * fade), int(70 * fade), int(15 * fade)), (int(self.x), int(self.y)), r + 2)
        pygame.draw.circle(surf, (int(255 * fade), int(220 * fade), int(80 * fade)), (int(self.x), int(self.y)), max(1, r // 2))

dna_collected = 45
dna_pickups = []
big_nuggets = []
blood_drops = []
stained_footprints = []
molten_footprints = []
ground_cracks = []
shockwaves = []
alarm_rings = []
pheromone_trails = []
particles = []
boss_projectiles = []

screen_shake = 0
flash_alpha = 0
flash_color = (255, 255, 255)
last_click_time = 0
DOUBLE_CLICK_THRESH = 280

active_boss = None
boss_schedule = [25, 45, 65, 85, 100]
boss_schedule_idx = 0
queen_cooldown_sec = 0.0
play_time_ms = 0.0
autosave_timer = 0.0
autosave_needed = False
save_toast_timer = 0.0
game_state = "MENU"   # MENU, INSTRUCTIONS, OPTIONS, PLAYING, PAUSED, GAME_OVER
options_return_state = "MENU"
last_death_stats = None

def add_shake(amount):
    global screen_shake
    if game_settings["shake"]:
        screen_shake = max(screen_shake, amount)

def emit_alarm(x, y):
    if len(alarm_rings) < 5:
        alarm_rings.append([x, y, 8, 125, (215, 95, 70)])

def add_pheromone(x, y, color, tx, ty):
    if len(pheromone_trails) >= 75:
        pheromone_trails.pop(0)
    pheromone_trails.append([x, y, 420, 420, color, tx, ty])

def spill_blood(x, y, color, count=22, spread=5.8):
    for _ in range(count):
        ang = random.uniform(0, math.pi * 2)
        spd = random.uniform(1.2, spread)
        blood_drops.append(BloodDrop(x, y, math.cos(ang) * spd, math.sin(ang) * spd, color, random.randint(2, 5)))
    if len(blood_drops) > 160:
        del blood_drops[:len(blood_drops) - 160]

def emit_particles(x, y, color, count=14, speed_mult=1.0):
    for _ in range(count):
        ang = random.uniform(0, math.pi * 2)
        spd = random.uniform(2.0, 5.5) * speed_mult
        life = random.randint(12, 22)
        particles.append([clamp_x(x), clamp_y(y), math.cos(ang) * spd, math.sin(ang) * spd, life, life, color])

def emit_magma_embers(x, y, count=8):
    for _ in range(count):
        ang = random.uniform(-math.pi * 0.8, -math.pi * 0.2)
        spd = random.uniform(1.5, 4.2)
        life = random.randint(15, 30)
        particles.append([clamp_x(x), clamp_y(y), math.cos(ang) * spd, math.sin(ang) * spd, life, life, random.choice([(255, 60, 20), (255, 160, 30), (255, 230, 80)])])

class GroundCrackEffect:
    def __init__(self, x, y, max_radius=145, is_magma=False):
        self.x, self.y = clamp_x(x, 15), clamp_y(y, 15)
        self.duration = self.timer = 150
        self.is_magma = is_magma
        self.branches = []
        nm = random.randint(5, 8)
        for i in range(nm):
            ba = (i * (2 * math.pi / nm)) + random.uniform(-0.35, 0.35)
            bl = max_radius * random.uniform(0.7, 1.2)
            cx, cy = self.x, self.y
            steps = random.randint(4, 6)
            for s in range(steps):
                a = ba + random.uniform(-0.40, 0.40)
                nx, ny = clamp_x(cx + math.cos(a) * (bl / steps), 4), clamp_y(cy + math.sin(a) * (bl / steps), 4)
                self.branches.append((cx, cy, nx, ny, max(1, 4 - s // 2)))
                cx, cy = nx, ny

    def update(self):
        self.timer -= 1
        if self.is_magma and random.random() < 0.25:
            emit_magma_embers(self.x + random.uniform(-25, 25), self.y + random.uniform(-25, 25), count=1)
        return self.timer > 0

    def draw(self, surf):
        am = min(1.0, (self.timer / float(self.duration)) * 1.4)
        co = (int(90 * am), int(18 * am), int(10 * am)) if self.is_magma else (int(50 * am), int(12 * am), int(18 * am))
        ch = (int(255 * am), int(140 * am), int(30 * am)) if self.is_magma else (int(255 * am), int(190 * am), int(75 * am))
        cc = (int(255 * am), int(240 * am), int(120 * am)) if self.is_magma else None
        for x1, y1, x2, y2, th in self.branches:
            pygame.draw.line(surf, co, (x1, y1), (x2, y2), th + 3)
            pygame.draw.line(surf, ch, (x1, y1), (x2, y2), max(1, th + 1))
            if cc:
                pygame.draw.line(surf, cc, (x1, y1), (x2, y2), max(1, th - 1))

# ==================== 8 JEDINSTVENIH PRIRODNIH MRAVINJAKA ====================
ANTHILL_THEMES = [
    {"dot": (150, 108, 70), "species": "brown", "base": (52, 37, 25), "mid": (74, 52, 34), "lit": (104, 76, 50), "shade": (34, 24, 16), "rim": (122, 92, 62), "accent": (146, 112, 74), "glow": None, "style": "classic"},
    {"dot": (212, 68, 42), "species": "red", "base": (62, 30, 22), "mid": (90, 42, 30), "lit": (128, 60, 40), "shade": (38, 18, 14), "rim": (148, 66, 44), "accent": (215, 86, 46), "glow": (195, 55, 25), "style": "gravel"},
    {"dot": (70, 198, 92), "species": "green", "base": (34, 42, 28), "mid": (48, 64, 38), "lit": (72, 96, 52), "shade": (22, 28, 18), "rim": (86, 120, 62), "accent": (88, 210, 100), "glow": None, "style": "moss"},
    {"dot": (235, 186, 62), "species": "yellow", "base": (66, 48, 26), "mid": (98, 72, 34), "lit": (142, 108, 52), "shade": (40, 28, 14), "rim": (176, 136, 62), "accent": (238, 192, 72), "glow": (220, 175, 60), "style": "tower"},
    {"dot": (64, 152, 240), "species": "blue", "base": (30, 36, 44), "mid": (46, 56, 68), "lit": (72, 90, 110), "shade": (18, 22, 28), "rim": (88, 118, 152), "accent": (82, 178, 248), "glow": (56, 148, 240), "style": "crystal"},
    {"dot": (192, 76, 238), "species": "purple", "base": (44, 28, 48), "mid": (66, 38, 72), "lit": (98, 56, 106), "shade": (26, 16, 30), "rim": (132, 70, 148), "accent": (206, 98, 248), "glow": (185, 68, 238), "style": "fissure"},
    {"dot": (232, 132, 28), "species": "orange", "base": (58, 38, 22), "mid": (86, 56, 28), "lit": (126, 82, 42), "shade": (34, 22, 12), "rim": (162, 106, 46), "accent": (238, 152, 42), "glow": (235, 135, 25), "style": "fortress"},
    {"dot": (255, 220, 72), "species": "bastion", "base": (68, 50, 22), "mid": (106, 78, 28), "lit": (168, 128, 42), "shade": (42, 30, 12), "rim": (218, 174, 52), "accent": (255, 228, 108), "glow": (255, 212, 68), "style": "bastion"},
]

class Anthill:
    def __init__(self, x, y, theme_idx, active=False):
        self.x, self.y = clamp_x(x, 65), clamp_y(y, 65)
        self.theme = ANTHILL_THEMES[theme_idx % len(ANTHILL_THEMES)]
        self.grains_needed = 9
        self.active = active
        self.grains = self.grains_needed if active else 0
        self.radius = 30 if active else 14
        self.pulse = random.uniform(0.0, 6.28)
        self.flash_timer = self.damage_flash = 0
        self.outer_shape = [random.uniform(0.84, 1.18) for _ in range(14)]
        self.mid_shape = [random.uniform(0.86, 1.14) for _ in range(12)]
        self.top_shape = [random.uniform(0.88, 1.12) for _ in range(10)]
        self.granules = [(random.uniform(0, 6.28), random.uniform(0.85, 1.65), random.choice([1, 2, 2, 3]), random.uniform(-0.18, 0.22)) for _ in range(28)]
        self.pebbles = [(random.uniform(0, 6.28), random.uniform(0.62, 1.24), random.randint(2, 5)) for _ in range(10)]
        self.paths = [(random.uniform(0, 6.28), random.uniform(0.9, 1.55)) for _ in range(3)]
        self.cracks = [(random.uniform(0, 6.28), random.uniform(0.42, 1.05)) for _ in range(5)]

    @property
    def needs_repair(self):
        return self.active and self.grains < self.grains_needed

    def take_damage(self, amount=2):
        if self.active and self.grains > 4:
            self.grains = max(4, self.grains - amount)
            self.damage_flash = 45
            emit_particles(self.x, self.y, self.theme["lit"], count=12, speed_mult=0.9)

    def add_grain(self):
        global autosave_needed
        was_damaged = self.needs_repair
        if self.grains < self.grains_needed:
            self.grains += 1
            emit_particles(self.x, self.y, self.theme["accent"], count=5, speed_mult=0.55)
            if not self.active and self.grains >= self.grains_needed:
                self.active = True
                self.flash_timer = 65
                autosave_needed = True
                play_snd(snd_build)
                emit_particles(self.x, self.y, self.theme["accent"], count=32, speed_mult=1.35)
                shockwaves.append([self.x, self.y, 6, 95, self.theme["accent"]])
                add_shake(7)
            elif was_damaged and self.grains >= self.grains_needed:
                self.flash_timer = 28
                emit_particles(self.x, self.y, self.theme["accent"], count=14, speed_mult=0.8)
        self.radius = 14 + int(17 * (self.grains / float(self.grains_needed)))

    def _poly(self, rx, ry, factors, ox=0.0, oy=0.0):
        n = len(factors)
        return [(int(self.x + ox + math.cos(2.0 * math.pi * i / n) * rx * f),
                 int(self.y + oy + math.sin(2.0 * math.pi * i / n) * ry * f)) for i, f in enumerate(factors)]

    def _tint(self, col, delta):
        return (max(0, min(255, int(col[0] + delta * 255))), max(0, min(255, int(col[1] + delta * 255))), max(0, min(255, int(col[2] + delta * 255))))

    def draw(self, surf, is_night=False):
        self.pulse += 0.045
        if self.flash_timer > 0:
            self.flash_timer -= 1
        if self.damage_flash > 0:
            self.damage_flash -= 1
        th = self.theme
        prog = min(1.0, self.grains / float(self.grains_needed))
        style = th["style"]
        r = 14 + 17 * prog + ((2 if style == "tower" else (5 if style == "bastion" else 0)) if self.active else 0)
        ry = r * 0.72

        pygame.draw.polygon(surf, self._tint(th["base"], -0.08), self._poly(r * 1.48, ry * 1.48, self.outer_shape, ox=0, oy=1))
        sh_x = 4 + 3 * prog + (3 if style in ("tower", "bastion") else 0)
        sh_y = 5 + 4 * prog + (3 if style in ("tower", "bastion") else 0)
        pygame.draw.polygon(surf, C_GROUND_SHADOW, self._poly(r * 1.12, ry * 1.06, self.outer_shape, ox=sh_x, oy=sh_y))

        for ang, df, sz, sh in self.granules:
            if not self.active and df > 1.0 + prog * 0.65:
                continue
            pygame.draw.rect(surf, self._tint(th["mid"], sh), (int(self.x + math.cos(ang) * r * df), int(self.y + math.sin(ang) * ry * df), sz, sz))
        if prog >= 0.33:
            for ang, lf in self.paths:
                pygame.draw.line(surf, th["shade"], (int(self.x + math.cos(ang) * r * 0.32), int(self.y + math.sin(ang) * ry * 0.32)),
                                 (int(self.x + math.cos(ang) * r * lf), int(self.y + math.sin(ang) * ry * lf)), 3)

        pygame.draw.polygon(surf, th["shade"], self._poly(r * 1.04, ry * 1.02, self.mid_shape, ox=1, oy=2))
        pygame.draw.polygon(surf, th["mid"], self._poly(r * 0.96, ry * 0.94, self.mid_shape))
        if prog >= 0.33:
            pygame.draw.polygon(surf, th["lit"], self._poly(r * 0.72, ry * 0.70, self.top_shape, ox=-2.5 * prog, oy=-2.5 * prog))

        if self.active:
            if style == "moss":
                for ang, df, sz in self.pebbles[:7]:
                    mx, my = int(self.x + math.cos(ang) * r * (0.55 + df * 0.35)), int(self.y + math.sin(ang) * ry * (0.55 + df * 0.35))
                    pygame.draw.circle(surf, (56, 108, 48), (mx, my), max(2, sz))
                    pygame.draw.circle(surf, (92, 162, 72), (mx - 1, my - 1), max(1, sz // 2))
            elif style == "tower":
                pygame.draw.polygon(surf, th["rim"], self._poly(r * 0.56, ry * 0.54, self.top_shape, ox=-1, oy=-2), 2)
                pygame.draw.polygon(surf, th["mid"], self._poly(r * 0.44, ry * 0.42, self.top_shape, ox=0, oy=-3))
                pygame.draw.polygon(surf, th["accent"], self._poly(r * 0.34, ry * 0.32, self.top_shape, ox=-1, oy=-3), 1)
                if random.random() < 0.04:
                    emit_particles(self.x, self.y - 4, th["accent"], count=1, speed_mult=0.25)
            elif style == "crystal":
                cc = self._tint(th["accent"], 0.12 * (0.55 + 0.45 * math.sin(self.pulse * 1.4)) if is_night else -0.05)
                pygame.draw.polygon(surf, th["rim"], self._poly(r * 0.80, ry * 0.78, self.outer_shape), 1)
                for ang, df, sz in self.pebbles[:8]:
                    kx, ky = int(self.x + math.cos(ang) * r * (0.50 + df * 0.35)), int(self.y + math.sin(ang) * ry * (0.50 + df * 0.35))
                    pygame.draw.polygon(surf, cc, [(kx, ky - sz), (kx + sz, ky), (kx, ky + sz - 1), (kx - sz + 1, ky)])
            elif style == "fissure":
                pg = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(self.pulse * 2.2))
                vc = (int(th["accent"][0] * pg), int(th["accent"][1] * pg), int(th["accent"][2] * pg))
                for ang, lf in self.cracks:
                    pygame.draw.line(surf, vc, (int(self.x + math.cos(ang) * r * 0.24), int(self.y + math.sin(ang) * ry * 0.24)),
                                     (int(self.x + math.cos(ang + 0.15) * r * lf), int(self.y + math.sin(ang + 0.15) * ry * lf)), 2)
            elif style == "fortress":
                for i in range(10):
                    a = (2.0 * math.pi * i) / 10.0
                    bx, by = int(self.x + math.cos(a) * r * 0.84), int(self.y + math.sin(a) * ry * 0.84)
                    pygame.draw.ellipse(surf, (38, 28, 22), (bx - 5, by - 3, 10, 7))
                    pygame.draw.ellipse(surf, (108, 86, 66), (bx - 4, by - 4, 8, 6))
                pygame.draw.polygon(surf, th["glow"], self._poly(r * 0.54, ry * 0.52, self.top_shape), 1)
            elif style == "bastion":
                pg = 0.55 + 0.45 * math.sin(self.pulse * 1.8)
                gr = (int(255 * (0.75 + 0.25 * pg)), int(208 * (0.75 + 0.25 * pg)), int(62 + 38 * pg))
                pygame.draw.polygon(surf, th["rim"], self._poly(r * 0.86, ry * 0.84, self.outer_shape), 2)
                pygame.draw.polygon(surf, gr, self._poly(r * 0.62, ry * 0.60, self.mid_shape), 2)
                pygame.draw.polygon(surf, th["lit"], self._poly(r * 0.44, ry * 0.42, self.top_shape, ox=-1, oy=-2))
                if random.random() < 0.06:
                    emit_particles(self.x + random.uniform(-12, 12), self.y + random.uniform(-8, 8), (255, 225, 95), count=1, speed_mult=0.22)

        for ang, df, sz in self.pebbles:
            if not self.active and df > 0.95:
                continue
            kx, ky = int(self.x + math.cos(ang) * r * df), int(self.y + math.sin(ang) * ry * df)
            pygame.draw.ellipse(surf, (22, 16, 12), (kx - sz + 1, ky - sz // 2 + 2, sz * 2, sz))
            pygame.draw.ellipse(surf, self._tint(th["rim"], -0.10), (kx - sz, ky - sz // 2, sz * 2, sz))
            pygame.draw.ellipse(surf, self._tint(th["rim"], 0.12), (kx - sz + 1, ky - sz // 2, max(1, sz), max(1, sz // 2)))

        if self.active:
            hx, hy = max(6, int(r * 0.27)), max(4, int(ry * 0.28))
            pygame.draw.ellipse(surf, th["rim"], (int(self.x - hx - 2), int(self.y - hy - 2), (hx + 2) * 2, (hy + 2) * 2))
            pygame.draw.ellipse(surf, (28, 18, 14), (int(self.x - hx), int(self.y - hy), hx * 2, hy * 2))
            pygame.draw.ellipse(surf, (9, 6, 6), (int(self.x - hx * 0.78), int(self.y - hy * 0.60 + 2), int(hx * 1.56), int(hy * 1.32)))
            if th["glow"] and style in ("bastion", "fissure", "crystal"):
                pygame.draw.circle(surf, th["glow"], (int(self.x), int(self.y + 1)), max(2, int(2.5 + math.sin(self.pulse * 2.0) * 1.2)))
        else:
            pygame.draw.ellipse(surf, (36, 26, 18), (int(self.x - 6), int(self.y - 4), 12, 8))
            pygame.draw.circle(surf, th["accent"], (int(self.x), int(self.y)), 3)
            bw, bx, by = 34, int(self.x - 17), int(self.y - ry - 11)
            pygame.draw.rect(surf, (18, 13, 10), (bx, by, bw, 5), border_radius=2)
            if prog > 0:
                pygame.draw.rect(surf, th["accent"], (bx + 1, by + 1, max(1, int((bw - 2) * prog)), 3), border_radius=2)

        if self.needs_repair or self.damage_flash > 0:
            bw, bx, by = 32, int(self.x - 16), int(self.y - ry - 10)
            pygame.draw.rect(surf, (24, 10, 8), (bx, by, bw, 4), border_radius=2)
            pygame.draw.rect(surf, (255, 165, 55), (bx, by, int(bw * prog), 4), border_radius=2)

        if self.flash_timer > 0:
            pygame.draw.circle(surf, th["accent"], (int(self.x), int(self.y)), int(r * (1.2 + (65 - self.flash_timer) * 0.02)), 2)

def create_initial_anthills():
    hills = [
        Anthill(MIN_X + max(95, int(WIDTH * 0.14)), MIN_Y + max(130, int(HEIGHT * 0.14)), 0, active=True),
        Anthill(WIDTH // 2, HEIGHT // 2 + int(HEIGHT * 0.06), 1, active=True),
        Anthill(MAX_X - max(95, int(WIDTH * 0.14)), MAX_Y - max(140, int(HEIGHT * 0.14)), 2, active=True),
    ]
    spots = [
        (MAX_X - max(110, int(WIDTH * 0.18)), MIN_Y + max(150, int(HEIGHT * 0.16))),
        (MIN_X + max(110, int(WIDTH * 0.18)), MAX_Y - max(160, int(HEIGHT * 0.16))),
        (WIDTH // 2, MIN_Y + max(140, int(HEIGHT * 0.18))),
        (MIN_X + max(100, int(WIDTH * 0.16)), HEIGHT // 2),
        (MAX_X - max(100, int(WIDTH * 0.16)), HEIGHT // 2),
    ]
    for i, (sx, sy) in enumerate(spots):
        hills.append(Anthill(sx + random.uniform(-25, 25), sy + random.uniform(-25, 25), 3 + i, active=False))
    return hills

anthills = create_initial_anthills()

# ==================== MRAVI (BIOMEHANIČKI DIZAJN + 6 VRSTA + RIJETKA KRALJICA) ====================
ANT_GOLD_SPECIES = {
    "key": "gold", "is_gold": True, "skala": 0.80,
    "glava_rx": 1.06, "glava_ry": 1.02, "prsa_rx": 1.04, "prsa_ry": 1.02, "zadak_rx": 1.15, "zadak_ry": 1.16, "zadak_vrh": 0.28,
    "noge_skala": 1.06, "debljina_nogu": 1.02, "antena_skala": 1.24, "celjust_skala": 1.08, "broj_pruga": 3, "pruga_sirina": 2, "sjena_faktor": 1.12,
    "max_spd": 4.1, "flee_dist": 195.0, "agresivan": False, "sprinter": False, "sansa_pauza": 0.22,
    "zadak": (208, 155, 22), "zadak_rub": (110, 74, 8), "zadak_odsjaj": (255, 248, 182), "zadak_pruga": (255, 220, 86),
    "prsa": (238, 186, 28), "prsa_rub": (125, 84, 10), "prsa_odsjaj": (255, 250, 200),
    "glava": (226, 172, 24), "glava_rub": (118, 78, 8), "glava_odsjaj": (255, 246, 188),
    "bedro": (178, 132, 24), "potkoljenica": (234, 186, 54), "zglob": (120, 82, 10),
    "antena": (248, 218, 102), "celjust": (255, 244, 180), "oko": (22, 14, 6), "oko_sjaj": (255, 255, 242), "blood": (255, 235, 70), "pheromone": (195, 165, 82),
}

ANT_SPECIES_MAP = {
    "brown": {"key": "brown", "is_gold": False, "skala": 0.67, "glava_rx": 1.00, "glava_ry": 1.00, "prsa_rx": 1.00, "prsa_ry": 1.00, "zadak_rx": 1.00, "zadak_ry": 1.00, "zadak_vrh": 0.36, "noge_skala": 1.00, "debljina_nogu": 1.00, "antena_skala": 1.00, "celjust_skala": 1.00, "broj_pruga": 2, "pruga_sirina": 2, "sjena_faktor": 1.00, "max_spd": 3.3, "flee_dist": 180.0, "agresivan": False, "sprinter": False, "sansa_pauza": 0.18, "zadak": (120, 78, 48), "zadak_rub": (58, 34, 18), "zadak_odsjaj": (205, 158, 112), "zadak_pruga": (162, 114, 72), "prsa": (148, 98, 58), "prsa_rub": (68, 42, 22), "prsa_odsjaj": (218, 172, 125), "glava": (134, 88, 52), "glava_rub": (62, 38, 20), "glava_odsjaj": (212, 164, 118), "bedro": (108, 70, 42), "potkoljenica": (160, 114, 74), "zglob": (58, 36, 20), "antena": (198, 152, 108), "celjust": (235, 212, 186), "oko": (18, 12, 8), "oko_sjaj": (245, 238, 230), "blood": (190, 128, 72), "pheromone": (110, 84, 56)},
    "red": {"key": "red", "is_gold": False, "skala": 0.67, "glava_rx": 1.16, "glava_ry": 1.16, "prsa_rx": 1.04, "prsa_ry": 1.06, "zadak_rx": 0.96, "zadak_ry": 0.94, "zadak_vrh": 0.48, "noge_skala": 0.98, "debljina_nogu": 1.08, "antena_skala": 0.96, "celjust_skala": 1.38, "broj_pruga": 2, "pruga_sirina": 2, "sjena_faktor": 1.02, "max_spd": 3.9, "flee_dist": 158.0, "agresivan": True, "sprinter": False, "sansa_pauza": 0.14, "zadak": (182, 28, 18), "zadak_rub": (88, 12, 8), "zadak_odsjaj": (255, 138, 82), "zadak_pruga": (240, 82, 34), "prsa": (226, 42, 22), "prsa_rub": (106, 16, 10), "prsa_odsjaj": (255, 165, 105), "glava": (205, 36, 20), "glava_rub": (98, 14, 8), "glava_odsjaj": (255, 152, 95), "bedro": (158, 30, 18), "potkoljenica": (222, 68, 34), "zglob": (92, 16, 10), "antena": (255, 145, 78), "celjust": (250, 220, 205), "oko": (18, 6, 6), "oko_sjaj": (255, 230, 220), "blood": (255, 30, 20), "pheromone": (148, 62, 46)},
    "green": {"key": "green", "is_gold": False, "skala": 0.68, "glava_rx": 1.04, "glava_ry": 0.90, "prsa_rx": 1.12, "prsa_ry": 0.90, "zadak_rx": 1.08, "zadak_ry": 0.88, "zadak_vrh": 0.44, "noge_skala": 1.18, "debljina_nogu": 0.90, "antena_skala": 1.28, "celjust_skala": 1.06, "broj_pruga": 2, "pruga_sirina": 2, "sjena_faktor": 1.00, "max_spd": 3.4, "flee_dist": 195.0, "agresivan": False, "sprinter": False, "sansa_pauza": 0.22, "zadak": (30, 155, 58), "zadak_rub": (14, 72, 26), "zadak_odsjaj": (162, 255, 138), "zadak_pruga": (92, 232, 96), "prsa": (42, 198, 70), "prsa_rub": (18, 88, 30), "prsa_odsjaj": (185, 255, 155), "glava": (36, 178, 64), "glava_rub": (16, 78, 28), "glava_odsjaj": (172, 255, 145), "bedro": (34, 132, 52), "potkoljenica": (78, 212, 86), "zglob": (16, 66, 26), "antena": (168, 255, 118), "celjust": (228, 255, 228), "oko": (8, 18, 10), "oko_sjaj": (235, 255, 235), "blood": (35, 255, 80), "pheromone": (58, 128, 70)},
    "yellow": {"key": "yellow", "is_gold": False, "skala": 0.61, "glava_rx": 0.95, "glava_ry": 0.94, "prsa_rx": 0.94, "prsa_ry": 0.92, "zadak_rx": 1.04, "zadak_ry": 1.12, "zadak_vrh": 0.24, "noge_skala": 1.04, "debljina_nogu": 0.86, "antena_skala": 1.20, "celjust_skala": 0.84, "broj_pruga": 3, "pruga_sirina": 2, "sjena_faktor": 0.84, "max_spd": 3.8, "flee_dist": 225.0, "agresivan": False, "sprinter": False, "sansa_pauza": 0.30, "zadak": (168, 116, 24), "zadak_rub": (86, 56, 10), "zadak_odsjaj": (250, 214, 112), "zadak_pruga": (220, 162, 48), "prsa": (208, 146, 30), "prsa_rub": (104, 70, 12), "prsa_odsjaj": (255, 226, 128), "glava": (190, 132, 26), "glava_rub": (94, 62, 10), "glava_odsjaj": (252, 218, 116), "bedro": (146, 98, 20), "potkoljenica": (202, 148, 42), "zglob": (78, 52, 10), "antena": (252, 214, 108), "celjust": (255, 244, 210), "oko": (20, 14, 6), "oko_sjaj": (255, 248, 225), "blood": (245, 195, 55), "pheromone": (146, 122, 62)},
    "blue": {"key": "blue", "is_gold": False, "skala": 0.68, "glava_rx": 1.00, "glava_ry": 0.96, "prsa_rx": 1.02, "prsa_ry": 0.96, "zadak_rx": 1.04, "zadak_ry": 1.02, "zadak_vrh": 0.34, "noge_skala": 1.06, "debljina_nogu": 0.96, "antena_skala": 1.18, "celjust_skala": 1.02, "broj_pruga": 3, "pruga_sirina": 2, "sjena_faktor": 1.02, "max_spd": 3.7, "flee_dist": 205.0, "agresivan": False, "sprinter": False, "sansa_pauza": 0.24, "zadak": (26, 98, 192), "zadak_rub": (12, 44, 96), "zadak_odsjaj": (150, 220, 255), "zadak_pruga": (72, 172, 248), "prsa": (38, 126, 226), "prsa_rub": (16, 56, 114), "prsa_odsjaj": (168, 232, 255), "glava": (32, 112, 210), "glava_rub": (14, 50, 106), "glava_odsjaj": (158, 226, 255), "bedro": (28, 86, 168), "potkoljenica": (78, 168, 242), "zglob": (12, 42, 88), "antena": (132, 218, 255), "celjust": (228, 246, 255), "oko": (8, 14, 24), "oko_sjaj": (232, 248, 255), "blood": (75, 195, 255), "pheromone": (62, 112, 162)},
    "purple": {"key": "purple", "is_gold": False, "skala": 0.65, "glava_rx": 1.02, "glava_ry": 0.96, "prsa_rx": 1.08, "prsa_ry": 0.92, "zadak_rx": 1.06, "zadak_ry": 0.92, "zadak_vrh": 0.50, "noge_skala": 1.12, "debljina_nogu": 0.94, "antena_skala": 1.14, "celjust_skala": 1.10, "broj_pruga": 3, "pruga_sirina": 2, "sjena_faktor": 0.96, "max_spd": 4.2, "flee_dist": 215.0, "agresivan": False, "sprinter": True, "sansa_pauza": 0.28, "zadak": (142, 32, 186), "zadak_rub": (66, 12, 92), "zadak_odsjaj": (232, 165, 255), "zadak_pruga": (198, 92, 245), "prsa": (182, 46, 226), "prsa_rub": (82, 18, 112), "prsa_odsjaj": (238, 185, 255), "glava": (165, 40, 208), "glava_rub": (74, 15, 102), "glava_odsjaj": (228, 172, 255), "bedro": (126, 36, 162), "potkoljenica": (175, 118, 248), "zglob": (62, 14, 88), "antena": (168, 218, 255), "celjust": (242, 232, 255), "oko": (14, 6, 20), "oko_sjaj": (235, 245, 255), "blood": (225, 75, 255), "pheromone": (126, 66, 148)},
    "orange": {"key": "orange", "is_gold": False, "skala": 0.76, "glava_rx": 1.20, "glava_ry": 1.18, "prsa_rx": 1.08, "prsa_ry": 1.14, "zadak_rx": 1.10, "zadak_ry": 1.14, "zadak_vrh": 0.26, "noge_skala": 0.96, "debljina_nogu": 1.18, "antena_skala": 0.92, "celjust_skala": 1.28, "broj_pruga": 3, "pruga_sirina": 2, "sjena_faktor": 1.18, "max_spd": 3.0, "flee_dist": 148.0, "agresivan": False, "sprinter": False, "sansa_pauza": 0.16, "zadak": (182, 92, 12), "zadak_rub": (88, 42, 4), "zadak_odsjaj": (255, 208, 112), "zadak_pruga": (238, 152, 34), "prsa": (222, 118, 16), "prsa_rub": (106, 52, 6), "prsa_odsjaj": (255, 218, 125), "glava": (204, 106, 14), "glava_rub": (98, 48, 6), "glava_odsjaj": (255, 212, 116), "bedro": (152, 78, 12), "potkoljenica": (218, 140, 38), "zglob": (82, 40, 6), "antena": (255, 204, 96), "celjust": (255, 240, 212), "oko": (20, 12, 4), "oko_sjaj": (255, 248, 225), "blood": (255, 120, 30), "pheromone": (146, 98, 48)},
}

_ANT_LEG_TEMPLATE = [(-1, 0, -0.55, 18, 23, 31, 0), (1, 0, 0.55, 18, 23, 31, 1), (-1, 1, -1.50, 16, 23, 32, 1), (1, 1, 1.50, 16, 23, 32, 0), (-1, 2, -2.48, 21, 29, 40, 0), (1, 2, 2.48, 21, 29, 40, 1)]

class Ant:
    def __init__(self):
        self.paralyzed_timer = 0
        self.march_phase = random.uniform(0.0, 2.0)
        self.anim_time = random.uniform(0.0, 20.0)
        self.scan_phase = random.uniform(0.0, 6.28)
        self.target_wx = self.target_wy = self.target_timer = 0
        self.has_sand = self.has_residue = False
        self.carrying_nugget = self.target_anthill = None
        self.home_anthill = anthills[0]
        self.role = "graditelj"
        self.pause_timer = self.greet_timer = self.greet_cooldown = self.in_tunnel_timer = self.pheromone_timer = 0
        self.greet_partner = None
        self.captured_by_boss = self.is_fleeing = False
        self.guard_angle = random.uniform(0.0, 6.28)
        self._bob_x = self._bob_y = 0.0
        self.p = ANT_SPECIES_MAP["brown"]
        self.s, self.ns = self.p["skala"], self.p["noge_skala"]
        self.legs = []
        self.respawn()

    def get_spawn_anthill(self):
        active_hills = [h for h in anthills if h.active]
        return random.choice(active_hills) if active_hills else anthills[0]

    def _get_hip(self, idx, side):
        off_fwd = [9.0, 1.0, -8.0][idx] * self.s * self.p["prsa_rx"]
        off_lat = [3.6, 4.8, 3.6][idx] * side * self.s * self.p["prsa_ry"]
        ck, sk = math.cos(self.angle), math.sin(self.angle)
        return self.x + ck * off_fwd - sk * off_lat, self.y + sk * off_fwd + ck * off_lat

    def _get_ideal_foot(self, side, idx, kut_off, raspon, lead, trs):
        hx, hy = self._get_hip(idx, side)
        ang = self.angle + kut_off + max(-0.14, min(0.14, trs * 0.022))
        sl = lead * max(0.80, min(1.20, 1.0 - side * trs * 0.035))
        return hx + math.cos(ang) * raspon + math.cos(self.angle) * sl, hy + math.sin(ang) * raspon + math.sin(self.angle) * sl

    def _can_spawn_gold(self, is_night=False):
        if queen_cooldown_sec > 0.0 or any(a is not self and a.is_gold for a in ants):
            return False
        ac = sum(1 for h in anthills if h.active)
        chance = (0.022 + (0.022 if ac >= 8 else ac * 0.002)) * (0.45 if is_night else 1.0)
        return random.random() < chance

    def respawn(self, is_night=False):
        sh = self.get_spawn_anthill()
        self.home_anthill = sh
        self.x, self.y = sh.x + random.uniform(-4, 4), sh.y + random.uniform(-4, 4)
        self.angle = self.head_angle = self.gaster_angle = random.uniform(-math.pi, math.pi)
        self.vx, self.vy = math.cos(self.angle) * 0.6, math.sin(self.angle) * 0.6
        self.has_sand = self.has_residue = self.captured_by_boss = self.is_fleeing = False
        self.carrying_nugget = self.target_anthill = self.greet_partner = None
        self.pause_timer = self.greet_timer = self.paralyzed_timer = self.in_tunnel_timer = 0
        self.greet_cooldown = random.randint(60, 160)
        self.pheromone_timer = random.randint(15, 45)
        self._bob_x = self._bob_y = 0.0

        if self._can_spawn_gold(is_night=is_night):
            chosen = ANT_GOLD_SPECIES
            play_snd(snd_queen)
            emit_particles(sh.x, sh.y, (255, 225, 85), count=26, speed_mult=1.15)
            shockwaves.append([sh.x, sh.y, 4, 72, (255, 222, 85)])
        else:
            sk = sh.theme["species"]
            chosen = random.choice(list(ANT_SPECIES_MAP.values())) if (sk == "bastion" or sk not in ANT_SPECIES_MAP or random.random() >= 0.78) else ANT_SPECIES_MAP[sk]

        self.p = chosen
        self.s, self.ns = chosen["skala"], chosen["noge_skala"]
        self.blood_col = chosen["blood"]
        self.max_spd = chosen["max_spd"]
        self.is_gold = chosen["is_gold"]
        self.role = random.choice(["strazar", "graditelj"] if self.p["key"] in ("orange", "red") else (["izvidjac", "graditelj"] if self.p["key"] in ("yellow", "green") else ["graditelj", "cistac", "izvidjac"]))
        self.choose_new_target(is_night=is_night)

        self.legs = []
        for side, idx, koff, l1, l2, rasp, grp in _ANT_LEG_TEMPLATE:
            l1s, l2s, rs = l1 * self.s * self.ns, l2 * self.s * self.ns, rasp * self.s * self.ns
            ix, iy = self._get_ideal_foot(side, idx, koff, rs, 0.0, 0.0)
            self.legs.append({"side": side, "idx": idx, "kut_off": koff, "l1": l1s, "l2": l2s, "raspon": rs, "group": grp, "fx": ix, "fy": iy, "sx": ix, "sy": iy, "tx": ix, "ty": iy, "air": False, "t": 0.0, "lift": 0.0})

    def choose_new_target(self, is_night=False):
        dmg = [h for h in anthills if h.needs_repair]
        if dmg and not self.has_sand and random.random() < 0.72:
            self.target_anthill = random.choice(dmg)
            self.target_wx, self.target_wy, self.target_timer = random.randint(MIN_X + 75, MAX_X - 75), random.randint(MIN_Y + 75, MAX_Y - 75), 190
            return
        inc = [h for h in anthills if not h.active]
        if (self.has_sand or self.has_residue) and self.target_anthill:
            if self.target_anthill.grains >= self.target_anthill.grains_needed and inc:
                self.target_anthill = random.choice(inc)
            if self.target_anthill.grains < self.target_anthill.grains_needed:
                self.target_wx, self.target_wy, self.target_timer = self.target_anthill.x, self.target_anthill.y, 260
                return
            self.has_sand = self.has_residue = False
            self.target_anthill = None
        if not self.has_sand and inc and (self.role == "graditelj" or random.random() < 0.50):
            self.target_anthill = random.choice(inc)
            self.target_wx, self.target_wy, self.target_timer = random.randint(MIN_X + 80, MAX_X - 80), random.randint(MIN_Y + 80, MAX_Y - 80), 200
            return
        if self.role == "cistac" and blood_drops and not self.has_residue and random.random() < 0.65:
            dr = random.choice(blood_drops)
            self.target_anthill, self.target_wx, self.target_wy, self.target_timer = self.home_anthill, dr.x, dr.y, 170
            return
        if self.role == "strazar" and self.home_anthill and self.home_anthill.active and random.random() < 0.68:
            self.guard_angle += random.uniform(0.9, 1.8)
            rad = random.uniform(34, 65) if is_night else random.uniform(46, 95)
            self.target_wx = clamp_x(self.home_anthill.x + math.cos(self.guard_angle) * rad, 55)
            self.target_wy = clamp_y(self.home_anthill.y + math.sin(self.guard_angle) * rad, 55)
            self.target_timer = 120
            return
        if pheromone_trails and random.random() < 0.35:
            cand = [f for f in pheromone_trails if math.hypot(f[0] - self.x, f[1] - self.y) < 120]
            if cand:
                best = max(cand, key=lambda f: f[2])
                self.target_wx, self.target_wy, self.target_timer = clamp_x(best[5], 60), clamp_y(best[6], 60), 140
                return
        self.target_anthill = None
        if is_night and self.home_anthill:
            ang, rad = random.uniform(0, 6.28), random.uniform(60, 175)
            self.target_wx, self.target_wy = clamp_x(self.home_anthill.x + math.cos(ang) * rad, 70), clamp_y(self.home_anthill.y + math.sin(ang) * rad, 70)
        else:
            self.target_wx, self.target_wy = random.randint(MIN_X + 95, MAX_X - 95), random.randint(MIN_Y + 95, MAX_Y - 95)
        self.target_timer = random.randint(85, 200)

    def update(self, pred_x, pred_y, is_pred_burrowed, other_ants=None, dt60=1.0, day_blend=0.5):
        if self.captured_by_boss:
            return
        is_night, is_twilight = day_blend < 0.35, 0.35 <= day_blend <= 0.65
        dt = max(0.001, min(0.05, dt60 / 60.0))
        self.anim_time += dt
        if self.greet_cooldown > 0:
            self.greet_cooldown -= 1
        if self.in_tunnel_timer > 0:
            self.in_tunnel_timer -= 1
            if self.in_tunnel_timer <= 0:
                emit_particles(self.x, self.y, self.home_anthill.theme["accent"], count=4, speed_mult=0.35)
                self.choose_new_target(is_night=is_night)
            return
        if self.paralyzed_timer > 0:
            self.paralyzed_timer -= 1
            self.vx *= 0.86; self.vy *= 0.86
            self.x, self.y = clamp_x(self.x + self.vx * dt60, 12), clamp_y(self.y + self.vy * dt60, 12)
            self.head_angle = norm_angle(self.angle + math.sin(self.anim_time * 36.0 + self.scan_phase) * 0.2)
            for leg in self.legs:
                ix, iy = self._get_ideal_foot(leg["side"], leg["idx"], leg["kut_off"], leg["raspon"] * 0.92, 0.0, 0.0)
                leg["fx"] += (ix - leg["fx"]) * 0.25 + math.sin(self.anim_time * 30.0 + leg["idx"]) * 0.7
                leg["fy"] += (iy - leg["fy"]) * 0.25 + math.cos(self.anim_time * 28.0 + leg["side"]) * 0.7
                leg["lift"] = abs(math.sin(self.anim_time * 24.0 + leg["idx"])) * 1.8 * self.s
            return

        boost = (1.14 if all(h.active for h in anthills) else 1.0) * (1.15 if (is_twilight and (self.has_sand or self.has_residue)) else 1.0)
        self.pheromone_timer -= 1
        if self.pheromone_timer <= 0:
            if self.is_gold:
                self.pheromone_timer = 14
                add_pheromone(self.x, self.y, (230, 192, 72), self.target_wx, self.target_wy)
            elif self.has_sand or self.has_residue:
                self.pheromone_timer = 28
                add_pheromone(self.x, self.y, self.p["pheromone"], self.target_wx, self.target_wy)
            else:
                self.pheromone_timer = 55

        dx_p, dy_p = self.x - pred_x, self.y - pred_y
        dist_p = math.hypot(dx_p, dy_p)
        flee_dist = 0.0 if is_pred_burrowed else self.p["flee_dist"]
        trs = 0.0

        if self.target_anthill is not None and self.target_anthill.grains >= self.target_anthill.grains_needed:
            inc = [h for h in anthills if not h.active or h.needs_repair]
            if (self.has_sand or self.has_residue) and inc:
                self.target_anthill = random.choice(inc)
                self.target_wx, self.target_wy = self.target_anthill.x, self.target_anthill.y
            else:
                self.has_sand = self.has_residue = False
                self.target_anthill = None

        if self.carrying_nugget is not None and (self.carrying_nugget not in big_nuggets or self.carrying_nugget.life <= 0):
            self.carrying_nugget = None

        if 0 < dist_p < flee_dist:
            self.is_fleeing = True
            self.pause_timer = self.greet_timer = 0
            self.greet_partner = None
            if self.carrying_nugget is not None:
                if self in self.carrying_nugget.carriers:
                    self.carrying_nugget.carriers.remove(self)
                self.carrying_nugget = None
            ah = [h for h in anthills if h.active]
            th = None
            if not self.p["agresivan"] and ah:
                nh = min(ah, key=lambda h: math.hypot(h.x - self.x, h.y - self.y))
                dh = math.hypot(nh.x - self.x, nh.y - self.y)
                if dh < 135 and math.hypot(nh.x - pred_x, nh.y - pred_y) > 75:
                    th = nh
                    if dh < 16:
                        self.in_tunnel_timer, self.home_anthill, self.x, self.y = random.randint(150, 240), nh, nh.x, nh.y
                        emit_particles(nh.x, nh.y, nh.theme["mid"], count=5, speed_mult=0.4)
                        return
            if th is not None:
                fa = math.atan2(th.y - self.y, th.x - self.x)
            else:
                fa = math.atan2(dy_p, dx_p)
                if self.p["sprinter"]:
                    fa += math.sin(self.anim_time * 13.0 + self.scan_phase) * 0.52
                elif self.p["key"] == "yellow":
                    fa += math.sin(self.anim_time * 10.0 + self.scan_phase) * 0.36
                elif self.p["agresivan"] and dist_p > flee_dist * 0.55:
                    fa += math.sin(self.anim_time * 8.0) * 0.20
            fs = self.max_spd * 1.38 * boost
            self.vx += (math.cos(fa) * fs - self.vx) * 0.24
            self.vy += (math.sin(fa) * fs - self.vy) * 0.24
        elif self.carrying_nugget is not None:
            self.is_fleeing = False
            nug = self.carrying_nugget
            so = (-1 if (nug.carriers.index(self) if self in nug.carriers else 0) == 0 else 1) * 11 * self.s
            ah = math.atan2(nug.target_hill.y - nug.y, nug.target_hill.x - nug.x) if nug.target_hill else self.angle
            self.vx = (nug.x - math.cos(ah) * 11 + math.cos(ah + math.pi / 2) * so - self.x) * 0.35
            self.vy = (nug.y - math.sin(ah) * 11 + math.sin(ah + math.pi / 2) * so - self.y) * 0.35
            self.angle = norm_angle(self.angle + norm_angle(ah - self.angle) * 0.22)
        elif self.greet_timer > 0:
            self.is_fleeing = False
            self.greet_timer -= 1
            self.vx *= 0.72; self.vy *= 0.72
            if self.greet_partner is not None:
                diff = norm_angle(math.atan2(self.greet_partner.y - self.y, self.greet_partner.x - self.x) - self.angle)
                trs = max(-4.0, min(4.0, diff * 4.0))
                self.angle = norm_angle(self.angle + trs * dt)
            if self.greet_timer <= 0:
                self.greet_partner = None
        elif self.pause_timer > 0:
            self.is_fleeing = False
            self.pause_timer -= 1
            self.vx *= 0.74; self.vy *= 0.74
        else:
            self.is_fleeing = False
            if not self.has_sand and not self.has_residue and big_nuggets and any(not h.active or h.needs_repair for h in anthills):
                for nug in big_nuggets:
                    if len(nug.carriers) < 2 and math.hypot(nug.x - self.x, nug.y - self.y) < 115:
                        self.target_wx, self.target_wy = nug.x, nug.y
                        if math.hypot(nug.x - self.x, nug.y - self.y) < 24:
                            nug.carriers.append(self)
                            self.carrying_nugget = nug
                        break
            self.target_timer -= 1
            if self.target_timer <= 0:
                self.choose_new_target(is_night=is_night)
            dx_t, dy_t = self.target_wx - self.x, self.target_wy - self.y
            dist_t = math.hypot(dx_t, dy_t)
            if (self.has_sand or self.has_residue) and self.target_anthill:
                self.target_wx, self.target_wy = self.target_anthill.x, self.target_anthill.y
                if dist_t < 28:
                    self.target_anthill.add_grain()
                    if self.p["key"] == "blue" and self.has_sand and random.random() < 0.35:
                        self.target_anthill.add_grain()
                    self.has_sand = self.has_residue = False
                    self.target_anthill = None
                    self.pause_timer = random.randint(10, 22)
                    self.choose_new_target(is_night=is_night)
            elif not self.has_sand and not self.has_residue and self.target_anthill:
                if dist_t < 28:
                    if self.role == "cistac" and blood_drops:
                        self.has_residue = True
                        nd = min(blood_drops, key=lambda b: math.hypot(b.x - self.x, b.y - self.y))
                        if math.hypot(nd.x - self.x, nd.y - self.y) < 42:
                            blood_drops.remove(nd)
                    else:
                        self.has_sand = True
                    self.target_wx, self.target_wy, self.target_timer = self.target_anthill.x, self.target_anthill.y, 260
                    self.pause_timer = random.randint(10, 20)
            elif dist_t < 32:
                if random.random() < self.p["sansa_pauza"]:
                    self.pause_timer = random.randint(16, 48)
                self.choose_new_target(is_night=is_night)

            if other_ants and self.greet_cooldown <= 0:
                for o in other_ants:
                    if o is self or o.paralyzed_timer > 0 or o.is_fleeing or o.greet_timer > 0 or o.greet_cooldown > 0 or o.in_tunnel_timer > 0 or o.captured_by_boss:
                        continue
                    if 22 < math.hypot(o.x - self.x, o.y - self.y) < 46 * max(self.s, o.s) / 0.68:
                        self.greet_timer = o.greet_timer = random.randint(24, 42)
                        self.greet_cooldown = o.greet_cooldown = random.randint(220, 360)
                        self.greet_partner, o.greet_partner = o, self
                        if self.has_sand and self.target_anthill and not o.has_sand and not o.target_anthill and self.target_anthill.grains < self.target_anthill.grains_needed:
                            o.target_anthill = self.target_anthill
                        elif o.has_sand and o.target_anthill and not self.has_sand and not self.target_anthill and o.target_anthill.grains < o.target_anthill.grains_needed:
                            self.target_anthill = o.target_anthill
                        break

            if dist_t > 1.0:
                ws = self.max_spd * (0.72 if (self.has_sand or self.has_residue) else 0.78) * boost * (0.86 if (is_night and not self.is_gold) else 1.0)
                acc = 0.15 if self.p["sprinter"] else 0.09
                self.vx += ((dx_t / dist_t) * ws - self.vx) * acc
                self.vy += ((dy_t / dist_t) * ws - self.vy) * acc

        if other_ants and self.carrying_nugget is None:
            for o in other_ants:
                if o is self or o.in_tunnel_timer > 0 or o.captured_by_boss:
                    continue
                md = 32.0 * (self.s + o.s)
                dxo, dyo = self.x - o.x, self.y - o.y
                do = math.hypot(dxo, dyo)
                if 0.01 < do < md:
                    pu = ((md - do) / md) * 0.30
                    self.vx += (dxo / do) * pu; self.vy += (dyo / do) * pu

        if self.x < MIN_X + 88: self.vx += (MIN_X + 88 - self.x) * 0.065
        elif self.x > MAX_X - 88: self.vx -= (self.x - (MAX_X - 88)) * 0.065
        if self.y < MIN_Y + 88: self.vy += (MIN_Y + 88 - self.y) * 0.065
        elif self.y > MAX_Y - 88: self.vy -= (self.y - (MAX_Y - 88)) * 0.065

        spd_f = math.hypot(self.vx, self.vy)
        lim = self.max_spd * 1.45 * boost
        if spd_f > lim:
            self.vx, self.vy, spd_f = (self.vx / spd_f) * lim, (self.vy / spd_f) * lim, lim
        if spd_f > 0.22 and self.greet_timer <= 0 and self.carrying_nugget is None:
            step = norm_angle(math.atan2(self.vy, self.vx) - self.angle) * 0.24
            self.angle = norm_angle(self.angle + step)
            trs = max(-8.0, min(8.0, step / dt))

        self.x, self.y = clamp_x(self.x + self.vx * dt60, 14), clamp_y(self.y + self.vy * dt60, 14)

        scan = math.sin(self.anim_time * 4.5 + self.scan_phase) * 0.28 if self.pause_timer > 0 else (math.sin(self.anim_time * 10.0 + self.scan_phase) * 0.12 if self.greet_timer > 0 else (0.0 if self.is_fleeing else math.sin(self.anim_time * 4.8 + self.scan_phase) * 0.07))
        self.head_angle = norm_angle(self.head_angle + norm_angle(self.angle + trs * 0.055 + scan - self.head_angle) * min(1.0, 13.0 * dt))
        wag = math.sin(self.march_phase * math.pi) * (0.052 if spd_f > 0.35 else 0.008)
        self.gaster_angle = norm_angle(self.gaster_angle + norm_angle(self.angle - wag - self.gaster_angle) * min(1.0, 9.0 * dt))

        spd_s = spd_f * 60.0
        eff_s = self.s * self.ns
        pspd = min(17.0, (spd_s / (21.0 * eff_s)) + 2.0) if spd_s > 6.0 else 4.2
        lead = min(8.4 * eff_s, (spd_s / pspd) * 0.48) if spd_s > 6.0 else 0.0
        self.march_phase = (self.march_phase + pspd * dt) % 2.0
        grp = int(self.march_phase) % 2
        sw_spd = pspd * 1.32
        sway = math.sin(self.march_phase * math.pi) * (0.95 * self.s if spd_s > 10.0 else 0.0)
        self._bob_x, self._bob_y = -math.sin(self.angle) * sway, math.cos(self.angle) * sway

        for leg in self.legs:
            hx, hy = self._get_hip(leg["idx"], leg["side"])
            ix, iy = self._get_ideal_foot(leg["side"], leg["idx"], leg["kut_off"], leg["raspon"], lead, trs)
            di, st = math.hypot(ix - leg["fx"], iy - leg["fy"]), math.hypot(leg["fx"] - hx, leg["fy"] - hy)
            prag = (4.8 if spd_s > 10.0 else 6.0) * eff_s
            if not leg["air"] and ((leg["group"] == grp and di > prag) or st > (leg["l1"] + leg["l2"] - 1.5 * self.s)):
                leg["air"], leg["t"], leg["sx"], leg["sy"], leg["tx"], leg["ty"] = True, 0.0, leg["fx"], leg["fy"], ix, iy
            if leg["air"]:
                leg["tx"], leg["ty"] = ix, iy
                leg["t"] += sw_spd * dt
                if leg["t"] >= 1.0:
                    leg["t"], leg["fx"], leg["fy"], leg["air"], leg["lift"] = 1.0, ix, iy, False, 0.0
                else:
                    t = leg["t"]
                    ez = t * t * (3.0 - 2.0 * t)
                    leg["fx"], leg["fy"] = lerp(leg["sx"], leg["tx"], ez), lerp(leg["sy"], leg["ty"], ez)
                    leg["lift"] = math.sin(t * math.pi) * (4.5 * eff_s)

    def _get_body_layout(self):
        s, p = self.s, self.p
        cx, cy = self.x + self._bob_x, self.y + self._bob_y
        prx, pry = 14.5 * s * p["prsa_rx"], 7.2 * s * p["prsa_ry"]
        grx, gry = 10.8 * s * p["glava_rx"], 8.8 * s * p["glava_ry"]
        zrx, zry = 19.0 * s * p["zadak_rx"], 13.0 * s * p["zadak_ry"]
        gx, gy = cx + math.cos(self.angle) * prx * 0.96 + math.cos(self.head_angle) * grx * 0.96, cy + math.sin(self.angle) * prx * 0.96 + math.sin(self.head_angle) * grx * 0.96
        pet_x, pet_y = cx - math.cos(self.angle) * prx, cy - math.sin(self.angle) * prx
        zx, zy = pet_x - math.cos(self.gaster_angle) * (zrx * 1.06 + s), pet_y - math.sin(self.gaster_angle) * (zrx * 1.06 + s)
        return cx, cy, prx, pry, gx, gy, grx, gry, pet_x, pet_y, zx, zy, zrx, zry

    def is_visible(self):
        return self.in_tunnel_timer <= 0 and not self.captured_by_boss

    def draw_shadow(self, surf):
        if not self.is_visible():
            return
        s, p = self.s, self.p
        sdx, sdy = 4.0 * s * p["sjena_faktor"], 6.0 * s * p["sjena_faktor"]
        cx, cy, prx, pry, gx, gy, grx, gry, _, _, zx, zy, zrx, zry = self._get_body_layout()
        shw = max(1, int(round(1.9 * s * p["debljina_nogu"])))
        for leg in self.legs:
            hx, hy = self._get_hip(leg["idx"], leg["side"])
            hx += self._bob_x + sdx * 0.5; hy += self._bob_y + sdy * 0.5
            jx, jy = solve_ik(hx, hy, leg["fx"], leg["fy"], leg["l1"], leg["l2"], -leg["side"] if leg["idx"] == 2 else leg["side"])
            pygame.draw.lines(surf, C_GROUND_SHADOW, False, [(int(hx), int(hy)), (int(jx), int(jy)), (int(leg["fx"]), int(leg["fy"]))], shw)
        pygame.draw.polygon(surf, C_GROUND_SHADOW, rot_oval_pts(zx + sdx, zy + sdy, zrx, zry, self.gaster_angle, p["zadak_vrh"]))
        pygame.draw.polygon(surf, C_GROUND_SHADOW, rot_oval_pts(cx + sdx, cy + sdy, prx, pry, self.angle))
        pygame.draw.polygon(surf, C_GROUND_SHADOW, rot_oval_pts(gx + sdx, gy + sdy, grx, gry, self.head_angle))

    def draw_legs(self, surf):
        if not self.is_visible():
            return
        s, p, dn = self.s, self.p, self.p["debljina_nogu"]
        wf, wt, wta = max(2, int(round(2.9 * s * dn))), max(1, int(round(1.9 * s * dn))), max(1, int(round(1.3 * s * dn)))
        rc, rk, rs = max(1, int(round(2.0 * s * dn))), max(1, int(round(1.5 * s * dn))), max(1, int(round(1.2 * s * dn)))
        for leg in self.legs:
            hx, hy = self._get_hip(leg["idx"], leg["side"])
            hx += self._bob_x; hy += self._bob_y
            vis = leg["lift"]
            fx, fy = leg["fx"] - vis * 0.45, leg["fy"] - vis * 0.72
            jx, jy = solve_ik(hx, hy, fx, fy, leg["l1"], leg["l2"], -leg["side"] if leg["idx"] == 2 else leg["side"])
            kt = math.atan2(fy - jy, fx - jx)
            tx, ty = fx + math.cos(kt + leg["side"] * 0.14) * 3.2 * s * self.ns, fy + math.sin(kt + leg["side"] * 0.14) * 3.2 * s * self.ns
            pygame.draw.circle(surf, p["zglob"], (int(hx), int(hy)), rc)
            pygame.draw.line(surf, p["bedro"], (int(hx), int(hy)), (int(jx), int(jy)), wf)
            pygame.draw.line(surf, p["potkoljenica"], (int(jx), int(jy)), (int(fx), int(fy)), wt)
            pygame.draw.line(surf, p["zglob"], (int(fx), int(fy)), (int(tx), int(ty)), wta)
            pygame.draw.circle(surf, p["zglob"], (int(jx), int(jy)), rk)
            pygame.draw.circle(surf, p["zglob"], (int(tx), int(ty)), rs)

    def draw_body(self, surf):
        if not self.is_visible():
            return
        s, p, dn = self.s, self.p, self.p["debljina_nogu"]
        cx, cy, prx, pry, gx, gy, grx, gry, pet_x, pet_y, zx, zy, zrx, zry = self._get_body_layout()
        bt, at = (21.0, 0.23) if self.is_fleeing else ((22.0, 0.28) if self.greet_timer > 0 else ((9.0, 0.24) if self.pause_timer > 0 else (6.5, 0.14)))
        ants_s = p["antena_skala"] * s
        for side in (-1, 1):
            wave = math.sin(self.anim_time * bt + side * 1.5 + self.scan_phase) * at
            kx, ky = gx + math.cos(self.head_angle + side * 0.42) * grx * 0.72, gy + math.sin(self.head_angle + side * 0.42) * grx * 0.72
            a1 = self.head_angle + side * (0.34 if self.greet_timer > 0 else 0.56) + wave
            jx, jy = kx + math.cos(a1) * 13.5 * ants_s, ky + math.sin(a1) * 13.5 * ants_s
            a2 = a1 - side * (0.34 if self.greet_timer > 0 else 0.48) + math.cos(self.anim_time * bt * 1.35 + side) * at
            tx, ty = jx + math.cos(a2) * 14.5 * ants_s, jy + math.sin(a2) * 14.5 * ants_s
            pygame.draw.lines(surf, p["antena"], False, [(int(kx), int(ky)), (int(jx), int(jy)), (int(tx), int(ty))], max(1, int(round(1.5 * s))))

        cs = p["celjust_skala"] * s
        oa = math.sin(self.anim_time * 18.0 + self.scan_phase) * (0.14 if self.is_fleeing else 0.04)
        if self.has_sand or self.has_residue:
            mx, my = gx + math.cos(self.head_angle) * (grx * 0.88 + 5.8 * cs), gy + math.sin(self.head_angle) * (grx * 0.88 + 5.8 * cs)
            rm = max(2, int(round(3.6 * s)))
            pygame.draw.circle(surf, (140, 100, 58) if self.has_sand else (110, 32, 32), (int(mx), int(my)), rm + 1)
            pygame.draw.circle(surf, (224, 186, 122) if self.has_sand else (205, 72, 68), (int(mx), int(my)), rm)
        wc = max(1, int(round(2.1 * s * dn)))
        for side in (-1, 1):
            bx, by = gx + math.cos(self.head_angle + side * 0.35) * grx * 0.80, gy + math.sin(self.head_angle + side * 0.35) * grx * 0.80
            mid_x, mid_y = bx + math.cos(self.head_angle + side * (0.48 + oa)) * 5.8 * cs, by + math.sin(self.head_angle + side * (0.48 + oa)) * 5.8 * cs
            tip_x, tip_y = bx + math.cos(self.head_angle + side * (0.10 + oa * 0.8)) * 9.8 * cs, by + math.sin(self.head_angle + side * (0.10 + oa * 0.8)) * 9.8 * cs
            pygame.draw.lines(surf, p["celjust"], False, [(int(bx), int(by)), (int(mid_x), int(mid_y)), (int(tip_x), int(tip_y))], wc)

        gp = rot_oval_pts(zx, zy, zrx, zry, self.gaster_angle, p["zadak_vrh"])
        pygame.draw.polygon(surf, p["zadak"], gp); pygame.draw.polygon(surf, p["zadak_rub"], gp, 1)
        ps = max(1, int(round(p["pruga_sirina"] * s)))
        if p["broj_pruga"] >= 3:
            for lx, hw in ((zrx * 0.36, zry * 0.80), (0.0, zry * 0.90), (-zrx * 0.36, zry * 0.72)):
                pygame.draw.lines(surf, p["zadak_pruga"], False, curved_stripe_pts(zx, zy, lx, hw, 2.1 * s, self.gaster_angle), ps)
        else:
            for lx, hw in ((zrx * 0.28, zry * 0.85), (-zrx * 0.18, zry * 0.86)):
                pygame.draw.lines(surf, p["zadak_pruga"], False, curved_stripe_pts(zx, zy, lx, hw, 2.2 * s, self.gaster_angle), ps)
        pygame.draw.polygon(surf, p["zadak_odsjaj"], rot_oval_pts(zx - 1.8 * s, zy - 2.6 * s, zrx * 0.48, zry * 0.28, self.gaster_angle, n=14))

        pp = rot_oval_pts(pet_x, pet_y, 4.8 * s, 3.0 * s, self.angle, n=12)
        pygame.draw.polygon(surf, p["prsa"], pp); pygame.draw.polygon(surf, p["prsa_rub"], pp, 1)
        tp = rot_oval_pts(cx, cy, prx, pry, self.angle)
        pygame.draw.polygon(surf, p["prsa"], tp); pygame.draw.polygon(surf, p["prsa_rub"], tp, 1)
        pygame.draw.polygon(surf, p["prsa_odsjaj"], rot_oval_pts(cx - 1.0 * s, cy - 1.8 * s, prx * 0.56, pry * 0.34, self.angle, n=12))
        hp = rot_oval_pts(gx, gy, grx, gry, self.head_angle)
        pygame.draw.polygon(surf, p["glava"], hp); pygame.draw.polygon(surf, p["glava_rub"], hp, 1)
        pygame.draw.polygon(surf, p["glava_odsjaj"], rot_oval_pts(gx - 1.2 * s, gy - 2.0 * s, grx * 0.52, gry * 0.30, self.head_angle, n=12))
        re = max(2, int(round(2.3 * s)))
        for side in (-1, 1):
            ox, oy = gx + math.cos(self.head_angle + side * 1.05) * grx * 0.58, gy + math.sin(self.head_angle + side * 1.05) * gry * 0.72
            pygame.draw.circle(surf, p["oko"], (int(ox), int(oy)), re)
            pygame.draw.circle(surf, p["oko_sjaj"], (int(ox - 0.6 * s), int(oy - 0.7 * s)), max(1, re // 2))

# ==================== TITANSKI ŠKORPION (IGRAČ) ====================
class Segment:
    def __init__(self, x, y, length, radius, angle=0.0):
        self.x, self.y, self.length, self.radius, self.angle = clamp_x(x), clamp_y(y), length, radius, angle

    def follow(self, tx, ty):
        self.angle = math.atan2(ty - self.y, tx - self.x)
        self.x, self.y = clamp_x(tx - math.cos(self.angle) * self.length, self.radius * 0.4), clamp_y(ty - math.sin(self.angle) * self.length, self.radius * 0.4)

class Limb:
    def __init__(self, creature, seg_idx, side, l1, l2, reach, is_heavy=False, is_overdrive_leg=False):
        self.creature, self.seg_idx, self.side = creature, seg_idx, side
        self.l1, self.l2, self.reach = l1, l2, reach
        self.is_heavy, self.is_overdrive_leg = is_heavy, is_overdrive_leg
        self.step_progress = 1.0
        self.blood_stain_timer = 0
        self.blood_stain_color = (255, 0, 0)
        hx, hy, ang = self.get_hip()
        ia = ang + ((math.pi / 3.0) if is_heavy else (math.pi / 2.2)) * side
        self.foot_x = self.target_x = self.step_start_x = clamp_x(hx + math.cos(ia) * reach)
        self.foot_y = self.target_y = self.step_start_y = clamp_y(hy + math.sin(ia) * reach)

    def get_hip(self):
        seg = self.creature.segments[min(self.seg_idx, len(self.creature.segments) - 1)]
        perp = seg.angle + (math.pi / 2) * self.side
        hd = seg.radius * (1.28 if self.is_heavy else 1.05)
        return clamp_x(seg.x + math.cos(perp) * hd), clamp_y(seg.y + math.sin(perp) * hd), seg.angle

    def update(self):
        if (self.is_overdrive_leg and not self.creature.is_overdrive) or (self.creature.is_burrowed and not self.is_heavy):
            return
        if self.blood_stain_timer > 0:
            self.blood_stain_timer -= 1
        hx, hy, ang = self.get_hip()
        if not self.is_heavy and self.creature.idle_stretch_timer > 0:
            st = math.sin((self.creature.idle_stretch_timer / 60.0) * math.pi)
            sa = ang + (math.pi / 2.0 + st * 0.4) * self.side
            self.foot_x, self.foot_y = clamp_x(hx + math.cos(sa) * self.reach * (1.0 + st * 0.3)), clamp_y(hy + math.sin(sa) * self.reach * (1.0 + st * 0.3))
            return
        if self.is_heavy and self.creature.is_burrowed:
            t = pygame.time.get_ticks() * 0.003
            sa, rp = ang + (0.55 + math.sin(t + self.side) * 0.14) * self.side, self.reach * (0.65 + math.cos(t * 1.5) * 0.08)
            self.foot_x, self.foot_y = clamp_x(hx + math.cos(sa) * rp), clamp_y(hy + math.sin(sa) * rp)
            return
        if self.is_heavy and self.creature.slam_timer > 0:
            st = (25 - self.creature.slam_timer) / 25.0
            sa, sr = ang + 0.35 * self.side, self.reach * (0.8 + math.sin(st * math.pi) * 0.4)
            self.foot_x, self.foot_y = clamp_x(hx + math.cos(sa) * sr), clamp_y(hy + math.sin(sa) * sr)
            return
        if (self.is_heavy or self.is_overdrive_leg) and self.creature.is_feasting:
            prey = self.creature.feast_target
            self.foot_x = clamp_x(prey[0] + self.side * 18 + math.sin(pygame.time.get_ticks() * 0.035 + self.side * math.pi) * 16)
            self.foot_y = clamp_y(prey[1] + math.cos(pygame.time.get_ticks() * 0.025) * 8)
            return
        if hx < MIN_X + 95 and self.side == -1:
            self.foot_x, self.foot_y = MIN_X + 2, clamp_y(hy + math.sin(pygame.time.get_ticks() * 0.003) * 15); return
        if hx > MAX_X - 95 and self.side == 1:
            self.foot_x, self.foot_y = MAX_X - 2, clamp_y(hy + math.sin(pygame.time.get_ticks() * 0.003) * 15); return
        if self.is_heavy and self.creature.is_idle:
            t = pygame.time.get_ticks() * 0.003
            sa, rp = ang + (math.pi / 2.6 + math.sin(t + self.side) * 0.28) * self.side, self.reach * (1.1 + math.cos(t * 1.5) * 0.15)
            self.foot_x, self.foot_y = clamp_x(hx + math.cos(sa) * rp), clamp_y(hy + math.sin(sa) * rp)
            return

        ra = ang + ((math.pi / 3.2) if self.is_heavy else ((math.pi / 2.8) if self.is_overdrive_leg else (math.pi / 2.25))) * self.side
        ix, iy = clamp_x(hx + math.cos(ra) * self.reach), clamp_y(hy + math.sin(ra) * self.reach)
        if math.hypot(self.foot_x - ix, self.foot_y - iy) > self.reach * (0.75 if self.is_heavy else 0.85) and self.step_progress >= 1.0:
            self.step_start_x, self.step_start_y = self.foot_x, self.foot_y
            stride = 28 if self.is_heavy else 20
            self.target_x, self.target_y, self.step_progress = clamp_x(ix + math.cos(ang) * stride), clamp_y(iy + math.sin(ang) * stride), 0.0
        if self.step_progress < 1.0:
            self.step_progress += 0.30 if (self.creature.is_overdrive or self.is_heavy) else 0.24
            t = min(1.0, self.step_progress)
            self.foot_x, self.foot_y = clamp_x(lerp(self.step_start_x, self.target_x, t)), clamp_y(lerp(self.step_start_y, self.target_y, t))
            if self.step_progress >= 1.0 and not self.creature.is_burrowed:
                if self.creature.is_magma:
                    molten_footprints.append(MoltenFootprint(self.foot_x, self.foot_y, 7 if self.is_heavy else 4))
                else:
                    for dr in blood_drops:
                        if math.hypot(self.foot_x - dr.x, self.foot_y - dr.y) < 18:
                            self.blood_stain_timer, self.blood_stain_color = 120, dr.color; break
                    if self.blood_stain_timer > 0 and len(stained_footprints) < 90:
                        stained_footprints.append(StainedFootprint(self.foot_x, self.foot_y, 6 if self.is_heavy else 3, self.blood_stain_color))
                if self.is_heavy:
                    play_snd(snd_step); haptic(14, 70)

    def draw(self, surf, pal):
        if (self.is_overdrive_leg and not self.creature.is_overdrive) or (self.creature.is_burrowed and not self.is_heavy):
            return
        hx, hy, _ = self.get_hip()
        jx, jy = solve_ik(hx, hy, self.foot_x, self.foot_y, self.l1, self.l2, self.side)
        evo, im = self.creature.evo_level, self.creature.is_magma
        pygame.draw.ellipse(surf, C_GROUND_SHADOW, (int(self.foot_x - 11), int(self.foot_y - 5), 22, 10))
        jc = pal['core'] if im else pal['neon']
        if self.is_heavy:
            v1x, v1y = jx - hx, jy - hy
            l1 = max(1e-4, math.hypot(v1x, v1y))
            n1x, n1y = -v1y / l1 * (10.0 + min(9, evo * 0.10)), v1x / l1 * (10.0 + min(9, evo * 0.10))
            pf = [(hx - n1x * 0.7, hy - n1y * 0.7), (hx + n1x * 1.4, hy + n1y * 1.4), (jx + n1x, jy + n1y), (jx - n1x * 0.5, jy - n1y * 0.5)]
            pygame.draw.polygon(surf, pal['dark'], pf); pygame.draw.polygon(surf, pal['plate'], pf, 2); pygame.draw.lines(surf, pal['edge'], True, pf, 1)
            v2x, v2y = self.foot_x - jx, self.foot_y - jy
            l2 = max(1e-4, math.hypot(v2x, v2y))
            n2x, n2y = -v2y / l2 * (9.0 + min(8, evo * 0.09)), v2x / l2 * (9.0 + min(8, evo * 0.09))
            ps = [(jx - n2x * self.side * 0.5, jy - n2y * self.side * 0.5), (jx + n2x * self.side * 1.5, jy + n2y * self.side * 1.5), (self.foot_x + n2x * self.side * 1.1, self.foot_y + n2y * self.side * 1.1), (self.foot_x, self.foot_y)]
            pygame.draw.polygon(surf, pal['dark'], ps); pygame.draw.lines(surf, pal['edge'], True, ps, 1)
            pygame.draw.circle(surf, pal['plate'], (int(jx), int(jy)), 10 + min(5, evo // 16)); pygame.draw.circle(surf, jc, (int(jx), int(jy)), 5)
            ca, tl = math.atan2(v2y, v2x), 28 + min(20, evo * 0.22)
            pinch = math.sin(pygame.time.get_ticks() * 0.015) * 0.14
            oa, ia = ca + (0.28 + pinch) * self.side, ca - (0.36 - pinch) * self.side
            t1 = (clamp_x(self.foot_x + math.cos(oa) * tl), clamp_y(self.foot_y + math.sin(oa) * tl))
            t2 = (clamp_x(self.foot_x + math.cos(ia) * tl * 0.75), clamp_y(self.foot_y + math.sin(ia) * tl * 0.75))
            cp = [(self.foot_x - n2x * self.side * 0.6, self.foot_y - n2y * self.side * 0.6), t1, (self.foot_x + math.cos(ca) * 8, self.foot_y + math.sin(ca) * 8), t2]
            pygame.draw.polygon(surf, pal['dark'], cp); pygame.draw.lines(surf, pal['edge'], True, cp, 2)
            for ts in range(1, 4):
                tx1, ty1 = lerp(self.foot_x, t1[0], ts / 4.0), lerp(self.foot_y, t1[1], ts / 4.0)
                pygame.draw.line(surf, (255, 230, 80) if im else pal['spec'], (tx1, ty1), (tx1 - math.sin(oa) * 3.5 * self.side, ty1 + math.cos(oa) * 3.5 * self.side), 2)
            pygame.draw.circle(surf, pal['edge'], (int(t1[0]), int(t1[1])), 3); pygame.draw.circle(surf, pal['edge'], (int(t2[0]), int(t2[1])), 2)
        else:
            v1x, v1y = jx - hx, jy - hy
            l1 = max(1e-4, math.hypot(v1x, v1y))
            n1x, n1y = -v1y / l1 * 3.2, v1x / l1 * 3.2
            fp = [(hx - n1x, hy - n1y), (hx + n1x, hy + n1y), (jx + n1x * 0.7, jy + n1y * 0.7), (jx - n1x * 0.7, jy - n1y * 0.7)]
            pygame.draw.polygon(surf, pal['dark'], fp); pygame.draw.lines(surf, pal['edge'], True, fp, 1)
            v2x, v2y = self.foot_x - jx, self.foot_y - jy
            l2 = max(1e-4, math.hypot(v2x, v2y))
            n2x, n2y = -v2y / l2 * 2.5, v2x / l2 * 2.5
            tp = [(jx - n2x, jy - n2y), (jx + n2x, jy + n2y), (self.foot_x + n2x * 0.4, self.foot_y + n2y * 0.4), (self.foot_x - n2x * 0.4, self.foot_y - n2y * 0.4)]
            pygame.draw.polygon(surf, pal['plate'], tp); pygame.draw.lines(surf, pal['edge'], True, tp, 1)
            pygame.draw.line(surf, pal['edge'], (jx, jy), (jx + n1x * self.side * 2.2, jy + n1y * self.side * 2.2), 2)
            pygame.draw.circle(surf, jc, (int(jx), int(jy)), 3)
            ta = math.atan2(v2y, v2x)
            pygame.draw.line(surf, (255, 255, 255), (self.foot_x, self.foot_y), (self.foot_x + math.cos(ta) * 5, self.foot_y + math.sin(ta) * 5), 2)

class Scorpion:
    def __init__(self, x, y):
        self.evo_level = 1
        self.bugs_eaten = 0
        self.pulse_phase = 0.0
        self.max_hp = self.hp = 100.0
        self.invulnerable_timer = self.boss_hit_cooldown = self.dna_fail_timer = 0
        self.max_hunger = self.hunger = 1800.0
        self.auto_hunting = False
        self.ambush_timer = 0
        self.heat = 0.0
        self.max_heat = 100.0
        self.is_magma = False
        self.magma_timer = 0.0
        self.is_idle = self.is_burrowed = self.is_overdrive = self.is_feasting = self.feasting_gold = self.is_stinging = False
        self.idle_stand_ticks = self.idle_stretch_timer = self.tail_whip_timer = self.feast_timer = self.ambush_cooldown = self.slam_timer = 0
        self.feast_target = self.sting_target = (0, 0)
        self.feast_bug_color = (255, 255, 255)
        self.feasting_boss = self.ambush_target = None
        self.sting_progress = self.breath_clock = self.vx = self.vy = 0.0
        self.segments, self.limbs = [], []
        self.rebuild_skeleton(x, y)

    def rebuild_skeleton(self, x, y):
        new_num = 30 + min(7, int(self.evo_level * 0.07))
        self.seg_len = 10 + min(4, int(self.evo_level * 0.04))
        old = getattr(self, 'segments', [])
        new_s, base_r, tr = [], 16 + min(14, self.evo_level * 0.15), 15
        tt = max(1, new_num - tr)
        for i in range(new_num):
            r = (math.sin((i / float(tr)) * math.pi) * base_r + 8) if i < tr else ((base_r * 0.65) * (1.0 - ((i - tr) / float(tt - 1) if tt > 1 else 1.0) * 0.65) + 3.2)
            if i < len(old):
                new_s.append(Segment(old[i].x, old[i].y, self.seg_len, r, old[i].angle))
            elif new_s:
                p = new_s[-1]
                new_s.append(Segment(p.x - math.cos(p.angle) * self.seg_len, p.y - math.sin(p.angle) * self.seg_len, self.seg_len, r, p.angle))
            else:
                new_s.append(Segment(x, y, self.seg_len, r, 0.0))
        self.num_segments, self.segments = new_num, new_s
        fl1, fl2, fr = 52 + min(22, self.evo_level * 0.22), 56 + min(24, self.evo_level * 0.24), 84 + min(32, self.evo_level * 0.32)
        self.limbs = [Limb(self, 1, -1, fl1, fl2, fr, is_heavy=True), Limb(self, 1, 1, fl1, fl2, fr, is_heavy=True)]
        odf1, odf2, odfr = 40 + min(12, self.evo_level * 0.13), 44 + min(13, self.evo_level * 0.14), 70 + min(18, self.evo_level * 0.19)
        self.limbs.extend([Limb(self, 2, -1, odf1, odf2, odfr, is_overdrive_leg=True), Limb(self, 2, 1, odf1, odf2, odfr, is_overdrive_leg=True)])
        od1, od2, odr = 36 + min(11, self.evo_level * 0.12), 40 + min(12, self.evo_level * 0.14), 62 + min(16, self.evo_level * 0.17)
        self.limbs.extend([Limb(self, 4, -1, od1, od2, odr, is_overdrive_leg=True), Limb(self, 4, 1, od1, od2, odr, is_overdrive_leg=True)])
        b1, b2, br = 32 + min(11, self.evo_level * 0.12), 36 + min(12, self.evo_level * 0.14), 56 + min(16, self.evo_level * 0.17)
        for si in (6, 9, 12, 14):
            self.limbs.extend([Limb(self, si, -1, b1, b2, br), Limb(self, si, 1, b1, b2, br)])

    def add_heat(self, amt):
        if not self.is_magma:
            self.heat = min(self.max_heat, self.heat + amt)
            if self.heat >= self.max_heat:
                self.is_magma, self.magma_timer, self.heat = True, 600, self.max_heat
                play_snd(snd_charge); add_shake(25); haptic(450, 255)
                h = self.segments[0]
                shockwaves.append([h.x, h.y, 0, 320, (255, 120, 20)])
                emit_magma_embers(h.x, h.y, count=35)

    def trigger_slam(self, bugs_list):
        global dna_collected
        if dna_collected < 15:
            self.dna_fail_timer = 30
            play_snd(snd_catch); haptic(40, 90); return
        dna_collected -= 15
        self.slam_timer = 25
        play_snd(snd_slam); haptic(220); add_shake(24 if self.is_magma else 20)
        head = self.segments[0]
        ix, iy = clamp_x(head.x + math.cos(head.angle) * 60), clamp_y(head.y + math.sin(head.angle) * 60)
        if len(ground_cracks) < 8:
            ground_cracks.append(GroundCrackEffect(ix, iy, 155, self.is_magma))
        self.add_heat(15); emit_alarm(ix, iy)
        for h in anthills:
            if h.active and math.hypot(h.x - ix, h.y - iy) < 115:
                h.take_damage(2)
        sr = 260 if self.is_magma else 240
        for b in bugs_list:
            if b.captured_by_boss or b.in_tunnel_timer > 0:
                continue
            d = math.hypot(b.x - ix, b.y - iy)
            if d < sr:
                b.paralyzed_timer = 200
                pa, ps = math.atan2(iy - b.y, ix - b.x), (1.0 - d / sr) * 16.0
                b.vx += math.cos(pa) * ps; b.vy += math.sin(pa) * ps
                if self.is_magma and d < 120:
                    emit_magma_embers(b.x, b.y, count=4)
        if active_boss and active_boss.state == "active" and math.hypot(active_boss.x - ix, active_boss.y - iy) < 240:
            active_boss.take_slam_hit(is_magma=self.is_magma)

    def trigger_feast(self, bx, by, bc, is_gold=False):
        global dna_collected, queen_cooldown_sec
        if self.is_feasting:
            return
        if self.is_burrowed:
            self.unburrow()
        self.is_feasting, self.feasting_boss, self.feast_timer = True, None, 35
        self.feast_target, self.feast_bug_color, self.feasting_gold = (clamp_x(bx), clamp_y(by)), bc, is_gold
        self.add_heat(35 if is_gold else 8)
        dna_collected = min(100, dna_collected + (18 if is_gold else 4))
        self.hp = min(self.max_hp, self.hp + (35.0 if is_gold else 10.0))
        if is_gold:
            queen_cooldown_sec = 35.0
        play_snd(snd_catch); haptic(50, 180)
        spill_blood(bx, by, bc, count=18, spread=5.5); emit_alarm(bx, by)

    def trigger_boss_feast(self, boss):
        global dna_collected
        if self.is_burrowed:
            self.unburrow()
        self.is_feasting, self.feasting_boss, self.feast_timer = True, boss, 150
        self.feast_target, self.feast_bug_color, self.feasting_gold = (clamp_x(boss.x), clamp_y(boss.y)), boss.spec["c_main"], False
        self.hp = min(self.max_hp, self.hp + 30.0)
        self.add_heat(50); dna_collected = 100
        play_snd(snd_catch); add_shake(18); haptic(250)
        spill_blood(boss.x, boss.y, boss.spec["c_main"], count=28, spread=7.0)

    def trigger_sting(self, tx, ty):
        self.is_stinging, self.sting_progress, self.sting_target = True, 0.0, (clamp_x(tx), clamp_y(ty))

    def take_damage(self, amount, from_boss=False, killer_name=""):
        global game_state, last_death_stats
        if self.invulnerable_timer <= 0:
            self.hp = max(0.0, self.hp - amount)
            self.invulnerable_timer = 44
            self.add_heat(10); add_shake(15); haptic(170, 245); play_snd(snd_hurt)
            h = self.segments[0]
            spill_blood(h.x, h.y, (255, 30, 40), count=12)
            if self.hp <= 0.0:
                if from_boss:
                    # Poraz od bossa završava partiju i vodi na GAME OVER -> MENI!
                    last_death_stats = {
                        "lvl": self.evo_level,
                        "bugs": self.bugs_eaten,
                        "hills": sum(1 for x in anthills if x.active),
                        "boss": killer_name or (active_boss.spec["name"] if active_boss else "BOSS"),
                    }
                    delete_save_file()
                    game_state = "GAME_OVER"
                    add_shake(28); haptic(500, 255)
                else:
                    self.hp = self.max_hp * 0.55
                    self.hunger = self.max_hunger * 0.55
                    self.heat, self.is_magma, self.invulnerable_timer = 0.0, False, 180
                    self.evo_level, self.bugs_eaten = max(1, self.evo_level - 3), max(0, self.bugs_eaten - 2)
                    self.is_feasting = self.is_stinging = self.is_burrowed = False
                    self.feasting_boss = None
                    self.rebuild_skeleton(h.x, h.y)

    def unburrow(self):
        if self.is_burrowed:
            self.is_burrowed = False
            h = self.segments[0]
            play_snd(snd_burrow); emit_particles(h.x, h.y, (120, 100, 80), count=25, speed_mult=1.5); add_shake(12); haptic(100, 200)

    def evolve_now(self):
        global flash_alpha, flash_color, autosave_needed
        if self.evo_level < 100:
            self.evo_level += 1
            autosave_needed = True
            h = self.segments[0]
            self.rebuild_skeleton(h.x, h.y)
            flash_alpha = 200
            flash_color = (255, 215, 0) if self.feasting_gold else (255, 255, 255)
            shockwaves.append([h.x, h.y, 0, 190 + min(300, self.evo_level * 5), (255, 215, 0) if self.feasting_gold else (255, 35, 75)])
            add_shake(26); play_snd(snd_evolve); haptic(350, 255)

    def update(self, tx, ty, user_touching, bugs_list, dt60=1.0):
        global active_boss, queen_cooldown_sec, autosave_needed
        self.pulse_phase = (self.pulse_phase + 0.40) % (self.num_segments + 6)
        head, tip = self.segments[0], self.segments[-1]
        if self.invulnerable_timer > 0: self.invulnerable_timer -= 1
        if self.boss_hit_cooldown > 0: self.boss_hit_cooldown -= 1
        if self.dna_fail_timer > 0: self.dna_fail_timer -= 1

        hpct = self.hunger / self.max_hunger
        if hpct > 0.65 and self.hp < self.max_hp:
            self.hp = min(self.max_hp, self.hp + (2.5 / 60.0) * dt60)

        if self.is_magma:
            self.magma_timer -= dt60
            self.heat = max(0.0, (self.magma_timer / 600.0) * self.max_heat)
            if self.magma_timer <= 0:
                self.is_magma, self.heat = False, 0.0
            if random.random() < 0.35:
                rs = random.choice(self.segments[:16])
                emit_magma_embers(rs.x, rs.y, count=2)
            for b in bugs_list:
                if b.is_visible() and math.hypot(b.x - head.x, b.y - head.y) < 65 and random.random() < 0.2:
                    emit_magma_embers(b.x, b.y, count=2); b.paralyzed_timer = max(b.paralyzed_timer, 60)
        else:
            self.heat = max(0.0, self.heat - 0.05 * dt60)

        self.breath_clock += 0.025
        if int(self.breath_clock) % 240 == 0 and not self.is_feasting:
            play_snd(snd_breath)

        tx, ty = clamp_x(tx, 35), clamp_y(ty, 35)
        self.hunger = max(0.0, self.hunger - 1.0 * dt60)
        self.is_overdrive = hpct < 0.50
        if hpct <= 0.05: self.auto_hunting = True
        elif hpct >= 0.40: self.auto_hunting = False

        if user_touching: self.ambush_timer = 0
        elif self.ambush_timer > 0: self.ambush_timer -= 1

        dist_t = math.hypot(tx - head.x, ty - head.y)
        self.is_idle = ((dist_t < 25 or (self.ambush_timer > 0 and not user_touching)) and not self.is_feasting and not self.auto_hunting)
        if self.is_idle:
            self.idle_stand_ticks += 1
            if self.idle_stand_ticks > 180 and random.randint(1, 200) == 1 and self.idle_stretch_timer <= 0:
                self.idle_stretch_timer, self.tail_whip_timer = 60, 45
        else:
            self.idle_stand_ticks = 0
        if self.idle_stretch_timer > 0: self.idle_stretch_timer -= 1
        if self.tail_whip_timer > 0: self.tail_whip_timer -= 1
        if self.slam_timer > 0: self.slam_timer -= 1

        if self.is_idle and not user_touching and hpct > 0.45:
            if not self.is_burrowed and random.random() < 0.012:
                self.is_burrowed = True
                play_snd(snd_burrow); emit_particles(head.x, head.y, (100, 85, 70), count=18); haptic(60, 120)
        elif (user_touching or hpct <= 0.45 or self.auto_hunting) and self.is_burrowed and not self.is_stinging:
            self.unburrow()

        if self.is_burrowed and not self.is_stinging and not self.is_feasting:
            self.ambush_cooldown += 1
            if self.ambush_cooldown >= 20:
                self.ambush_cooldown = 0
                cands = [b for b in bugs_list if b.is_visible() and math.hypot(b.x - tip.x, b.y - tip.y) < 220.0]
                if active_boss and active_boss.state == "active" and math.hypot(active_boss.x - tip.x, active_boss.y - tip.y) < 220.0:
                    cands.append(active_boss)
                if cands and random.random() < 0.07:
                    tgt = random.choice(cands)
                    self.trigger_sting(tgt.x, tgt.y); self.ambush_target = tgt

        if self.is_feasting:
            self.feast_timer -= 1
            head.x += (self.feast_target[0] - head.x) * 0.25 + random.uniform(-2, 2)
            head.y += (self.feast_target[1] - head.y) * 0.25 + random.uniform(-2, 2)
            if math.hypot(self.feast_target[0] - head.x, self.feast_target[1] - head.y) > 1.0:
                head.angle += ((math.atan2(self.feast_target[1] - head.y, self.feast_target[0] - head.x) - head.angle + math.pi) % (2 * math.pi) - math.pi) * 0.35
            if self.feasting_boss:
                if self.feast_timer in (115, 70, 25):
                    play_snd(snd_tear); add_shake(15); haptic(180)
                    spill_blood(self.feast_target[0], self.feast_target[1], self.feasting_boss.spec["c_main"], count=16)
                if self.feast_timer <= 0:
                    self.is_feasting, self.feasting_boss, active_boss, self.hunger = False, None, None, self.max_hunger
                    for _ in range(5):
                        self.evolve_now()
                    autosave_needed = True
                    self.ambush_timer = 0 if user_touching else 180
            else:
                if self.feast_timer in (25, 12):
                    play_snd(snd_tear); haptic(35, 140); spill_blood(self.feast_target[0], self.feast_target[1], self.feast_bug_color, count=8)
                elif self.feast_timer in (20, 8):
                    play_snd(snd_chew); haptic(25, 100)
                if self.feast_timer <= 0:
                    self.is_feasting = False
                    self.bugs_eaten += 1
                    if self.feasting_gold:
                        self.hunger = self.max_hunger; self.evolve_now()
                    else:
                        self.hunger = min(self.max_hunger, self.hunger + self.max_hunger / 3.0)
                        if self.bugs_eaten % 5 == 0:
                            self.evolve_now()
                    self.ambush_timer, self.pulse_phase, self.feasting_gold = (0 if user_touching else 180), 0.0, False
        elif not self.is_idle and not self.is_burrowed:
            sm = 0.92
            if self.is_magma:
                spd = (0.22 if (dist_t < 120 and not user_touching) else 0.13) * sm
                mdx, mdy = (tx - head.x) * spd, (ty - head.y) * spd
            elif self.is_overdrive:
                spd = (0.20 if (dist_t < 120 and not user_touching) else 0.12) * sm
                mdx, mdy = (tx - head.x) * spd + math.sin(pygame.time.get_ticks() * 0.06) * 1.4, (ty - head.y) * spd
            else:
                spd = (0.17 if (dist_t < 120 and not user_touching) else 0.09) * sm
                mdx, mdy = (tx - head.x) * spd, (ty - head.y) * spd
            head.x += mdx; head.y += mdy
            if math.hypot(mdx, mdy) > 0.35:
                head.angle += ((math.atan2(mdy, mdx) - head.angle + math.pi) % (2 * math.pi) - math.pi) * (0.28 if self.is_magma else (0.30 if self.is_overdrive else 0.20))

        head.x, head.y = clamp_x(head.x, 25), clamp_y(head.y, 25)

        if self.is_stinging:
            if self.sting_progress == 0.0: play_snd(snd_sting)
            self.sting_progress += 0.07
            if 0.44 <= self.sting_progress <= 0.52:
                add_shake(10); haptic(160, 255)
                emit_particles(self.sting_target[0], self.sting_target[1], (255, 120, 20) if self.is_magma else (255, 20, 60), count=16)
                if self.ambush_target:
                    play_snd(snd_tear); self.add_heat(20 if self.is_magma else 12)
                    if self.ambush_target == active_boss:
                        active_boss.take_stinger_hit(damage=16 if self.is_magma else 12)
                    elif hasattr(self.ambush_target, 'blood_col') and self.ambush_target.is_visible():
                        spill_blood(self.ambush_target.x, self.ambush_target.y, self.ambush_target.blood_col, count=22)
                        if random.random() < 0.16 or self.ambush_target.is_gold:
                            dna_pickups.append(DNAPickup(self.ambush_target.x, self.ambush_target.y))
                        self.bugs_eaten += 1
                        if self.ambush_target.is_gold:
                            self.hp, self.hunger, queen_cooldown_sec = min(self.max_hp, self.hp + 35.0), self.max_hunger, 35.0
                            self.evolve_now()
                        else:
                            self.hp, self.hunger = min(self.max_hp, self.hp + 10.0), min(self.max_hunger, self.hunger + 350.0)
                            if self.bugs_eaten % 5 == 0:
                                self.evolve_now()
                        self.ambush_target.respawn()
                    self.ambush_target = None
            if self.sting_progress >= 1.0:
                self.is_stinging, self.sting_progress = False, 0.0

        tr = 15
        for i in range(1, len(self.segments)):
            self.segments[i].follow(self.segments[i - 1].x, self.segments[i - 1].y)
        if self.tail_whip_timer > 0:
            wa = math.sin((self.tail_whip_timer / 45.0) * math.pi * 3) * 18.0
            for k in range(tr, len(self.segments)):
                self.segments[k].x += math.cos(self.segments[k].angle + math.pi / 2) * wa
        if self.is_stinging:
            sw, tt, rs = math.sin(self.sting_progress * math.pi), len(self.segments) - tr, self.segments[tr]
            for idx in range(tr, len(self.segments)):
                rel = (idx - tr) / float(tt)
                cs = self.segments[idx]
                cs.x += ((1 - rel) * rs.x + rel * self.sting_target[0] - cs.x) * (0.65 * sw)
                cs.y += ((1 - rel) * rs.y + rel * self.sting_target[1] - math.sin(rel * math.pi) * 110 * sw - cs.y) * (0.65 * sw)
        for limb in self.limbs:
            limb.update()

    def draw(self, surf):
        head, tip, tr = self.segments[0], self.segments[-1], 15
        pal = MAGMA_PAL if self.is_magma else (OD_PAL if self.is_overdrive else NORM_PAL)
        rim_tint = get_border_rim_tint(head.x, head.y)
        b_col = get_border_tuple()

        if not self.is_burrowed:
            for idx in range(1, tr, 2):
                s = self.segments[idx]
                pygame.draw.ellipse(surf, C_GROUND_SHADOW, (int(s.x - s.radius * 1.1 + 3), int(s.y - s.radius * 0.6 + 5), int(s.radius * 2.2), int(s.radius * 1.2)))
            nt = len(self.segments) - tr
            for ti in range(tr, len(self.segments)):
                s = self.segments[ti]
                ha = math.sin(((ti - tr) / float(nt)) * math.pi) * 22.0
                shr = max(2, int(s.radius * (1.1 - ha * 0.015)))
                pygame.draw.ellipse(surf, C_GROUND_SHADOW, (int(s.x + 5 + ha * 0.45 - shr), int(s.y + 7 + ha * 0.65 - shr * 0.5), shr * 2, int(shr * 1.1)))
        else:
            pygame.draw.ellipse(surf, (22, 16, 12), (head.x - 35, head.y - 25, 70, 50))
            pygame.draw.ellipse(surf, (36, 26, 18), (head.x - 25, head.y - 18, 50, 36), 2)

        for limb in self.limbs:
            limb.draw(surf, pal)

        perp, fwd, jl = head.angle + math.pi / 2, head.angle, 15 + min(8, self.evo_level * 0.09)
        jp = math.sin(pygame.time.get_ticks() * 0.05 if self.is_feasting else self.breath_clock * 3) * 0.22
        for side in (-1, 1):
            jbx, jby = head.x + math.cos(fwd) * head.radius * 0.8 + math.cos(perp) * side * 6, head.y + math.sin(fwd) * head.radius * 0.8 + math.sin(perp) * side * 6
            ja = fwd + (0.35 + jp) * side
            jmx, jmy = jbx + math.cos(ja) * jl * 0.6, jby + math.sin(ja) * jl * 0.6
            jtx, jty = jmx + math.cos(ja - 0.55 * side) * jl * 0.55, jmy + math.sin(ja - 0.55 * side) * jl * 0.55
            pygame.draw.lines(surf, (255, 240, 80) if self.is_magma else pal['spec'], False, [(jbx, jby), (jmx, jmy), (jtx, jty)], 2)
            pygame.draw.circle(surf, (255, 255, 255), (int(jtx), int(jty)), 1)

        breath = math.sin(self.breath_clock) * 1.5
        for i in range(len(self.segments) - 1, -1, -1):
            if self.is_burrowed and i < len(self.segments) - 2: continue
            seg = self.segments[i]
            cr, sr = math.cos(seg.angle + math.pi / 2), math.sin(seg.angle + math.pi / 2)
            a = (seg.radius + (breath if i < tr else 0)) * (1.12 if (self.is_overdrive and not self.is_burrowed) else 1.0)
            b = seg.length * 1.15
            ef = max(0.0, 1.0 - abs(i - self.pulse_phase) / 2.8)
            p1, p2 = (seg.x + a * 1.05 * cr - b * 0.6 * sr, seg.y + a * 1.05 * sr + b * 0.6 * cr), (seg.x + a * 0.85 * cr + b * 0.9 * sr, seg.y + a * 0.85 * sr - b * 0.9 * cr)
            p3, p4 = (seg.x - a * 0.85 * cr + b * 0.9 * sr, seg.y - a * 0.85 * sr - b * 0.9 * cr), (seg.x - a * 1.05 * cr - b * 0.6 * sr, seg.y - a * 1.05 * sr + b * 0.6 * cr)
            pts = [p1, p2, p3, p4]
            pygame.draw.polygon(surf, pal['dark'], pts); pygame.draw.polygon(surf, pal['plate'], pts, 2)
            pygame.draw.line(surf, pal['spec'], p4, p1, 2); pygame.draw.line(surf, pal['shadow_edge'], p2, p3, 2)
            if a > 6:
                iw, il = a * 0.58, b * 0.48
                pygame.draw.polygon(surf, pal['fissure'] if self.is_magma else pal['mid'], [(seg.x + iw * cr, seg.y + iw * sr), (seg.x + math.cos(seg.angle) * il, seg.y + math.sin(seg.angle) * il), (seg.x - iw * cr, seg.y - iw * sr), (seg.x - math.cos(seg.angle) * il, seg.y - math.sin(seg.angle) * il)])
            pygame.draw.lines(surf, b_col if rim_tint > 0.4 else pal['edge'], True, pts, 1)
            if not self.is_burrowed and 2 <= i <= 14:
                ba, sl = seg.angle + math.pi, a + 7 + min(11, self.evo_level * 0.20)
                for ss in (-1, 1):
                    bcx, bcy = seg.x + cr * a * 0.85 * ss, seg.y + sr * a * 0.85 * ss
                    tri = [(bcx - math.cos(ba) * 4.8, bcy - math.sin(ba) * 4.8), (bcx + math.cos(ba) * 4.8, bcy + math.sin(ba) * 4.8), (clamp_x(seg.x + cr * sl * ss + math.cos(ba) * 5), clamp_y(seg.y + sr * sl * ss + math.sin(ba) * 5))]
                    pygame.draw.polygon(surf, pal['dark'], tri); pygame.draw.lines(surf, (255, 140, 20) if self.is_magma else pal['edge'], True, tri, 1)
            if ef > 0.2 or self.is_magma:
                pygame.draw.circle(surf, (255, 230, 80) if self.is_magma else pal['core'], (int(seg.x), int(seg.y)), 5 if self.is_magma else int(4 + ef * 2))

        if not self.is_burrowed:
            hr = head.radius + 2
            hpts = [(head.x + math.cos(fwd) * hr * 1.4, head.y + math.sin(fwd) * hr * 1.4), (head.x + math.cos(fwd + 0.9) * hr * 1.05, head.y + math.sin(fwd + 0.9) * hr * 1.05), (head.x + math.cos(perp) * hr, head.y + math.sin(perp) * hr), (head.x - math.cos(fwd) * hr * 0.85, head.y - math.sin(fwd) * hr * 0.85), (head.x - math.cos(perp) * hr, head.y - math.sin(perp) * hr), (head.x + math.cos(fwd - 0.9) * hr * 1.05, head.y + math.sin(fwd - 0.9) * hr * 1.05)]
            pygame.draw.polygon(surf, pal['dark'], hpts); pygame.draw.polygon(surf, pal['plate'], hpts, 2)
            pygame.draw.lines(surf, b_col if rim_tint > 0.4 else pal['edge'], True, hpts, 2)
            ec = (255, 240, 60) if self.is_magma else pal['neon']
            for ss in (-1, 1):
                ex, ey = head.x + math.cos(fwd) * hr * 0.55 + math.cos(perp) * ss * 3.5, head.y + math.sin(fwd) * hr * 0.55 + math.sin(perp) * ss * 3.5
                pygame.draw.circle(surf, ec, (int(ex), int(ey)), 3); pygame.draw.circle(surf, (255, 255, 255), (int(ex), int(ey)), 1)
                for eo in range(3):
                    pygame.draw.circle(surf, ec, (int(head.x + math.cos(fwd) * (hr * 0.15 - eo * 2.5) + math.cos(perp) * ss * hr * 0.75), int(head.y + math.sin(fwd) * (hr * 0.15 - eo * 2.5) + math.sin(perp) * ss * hr * 0.75)), 2)

        sta = tip.angle + math.pi
        ax, ay = tip.x + math.cos(sta) * 9.9, tip.y + math.sin(sta) * 9.9
        ar = 9 if self.is_magma else 7
        pygame.draw.circle(surf, pal['dark'], (int(ax), int(ay)), ar + 2)
        pygame.draw.circle(surf, pal['fissure'] if self.is_magma else pal['plate'], (int(ax), int(ay)), ar)
        pygame.draw.circle(surf, (255, 240, 100) if self.is_magma else pal['neon'], (int(ax), int(ay)), max(1, ar // 2))
        stx, sty = clamp_x(tip.x + math.cos(sta) * 22), clamp_y(tip.y + math.sin(sta) * 22)
        pygame.draw.line(surf, (255, 240, 80) if self.is_magma else pal['edge'], (ax, ay), (stx, sty), 3)
        pygame.draw.circle(surf, (255, 255, 255), (int(stx), int(sty)), 2)

# ==================== CYBER BOSSOVI ====================
class ModularLeg:
    def __init__(self, boss, side, mount_local, idle_foot, move_foot, group_id, parent_seg, spec):
        self.boss, self.side, self.mount_local, self.idle_foot, self.move_foot = boss, side, mount_local, idle_foot, move_foot
        self.group_id, self.parent_seg, self.spec = group_id, parent_seg, spec
        self.cur_pos, self.tgt_pos, self.start_pos = [0.0, 0.0], [0.0, 0.0], [0.0, 0.0]
        self.lift, self.step_t, self.compression = 0.0, 1.0, 1.0

    def init_pos(self, bx, by, ang):
        fx, fy = to_world(self.idle_foot[0], self.idle_foot[1], bx, by, ang, self.spec["scale_w"], self.boss.scale)
        self.cur_pos, self.tgt_pos = [float(fx), float(fy)], [float(fx), float(fy)]

    def update(self, bx, by, ang, is_moving, speed, vx, vy, grp, blend):
        S = self.boss.scale
        ix, iy = to_world(lerp(self.idle_foot[0], self.move_foot[0], blend), lerp(self.idle_foot[1], self.move_foot[1], blend), bx, by, ang, self.spec["scale_w"], S)
        ix += vx * 8.5 * S; iy += vy * 8.5 * S
        if is_moving and self.step_t >= 1.0 and math.hypot(ix - self.cur_pos[0], iy - self.cur_pos[1]) > 28 * S and self.group_id == grp:
            self.start_pos, self.tgt_pos, self.step_t = list(self.cur_pos), [ix, iy], 0.0
        if self.step_t < 1.0:
            self.step_t += 0.17 * max(1.0, speed * 0.45)
            if self.step_t >= 1.0:
                self.step_t, self.cur_pos, self.lift = 1.0, list(self.tgt_pos), 0.0
                emit_particles(self.cur_pos[0], self.cur_pos[1], self.spec["c_spark"], count=3, speed_mult=0.5)
            else:
                t = self.step_t
                self.cur_pos[0], self.cur_pos[1], self.lift = lerp(self.start_pos[0], self.tgt_pos[0], t), lerp(self.start_pos[1], self.tgt_pos[1], t), math.sin(t * math.pi) * 20.0 * S
        self.compression = lerp(self.compression, 1.15 if self.lift > 2.0 else 0.75, 0.22)

    def draw(self, surf, bx, by, ang, hix, hiy, is_shadow=False):
        S = self.boss.scale
        hx, hy = to_world(self.mount_local[0], self.mount_local[1], bx, by, ang, self.spec["scale_w"], S)
        fx, fy = int(self.cur_pos[0] + (14 * S if is_shadow else 0)), int(self.cur_pos[1] - (0 if is_shadow else self.lift) + (16 * S if is_shadow else 0))
        if is_shadow: hx += int(14 * S); hy += int(16 * S)
        dx, dy = fx - hx, fy - hy
        d = min(max(10.0, math.hypot(dx, dy)), 120.0 * S - 5.0)
        l1, l2 = 54.0 * S, 66.0 * S
        ba = math.atan2(dy, dx)
        ka = ba + self.side * math.acos(max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d))))
        kx, ky = int(hx + math.cos(ka) * l1), int(hy + math.sin(ka) * l1)
        if is_shadow:
            pygame.draw.line(surf, C_GROUND_SHADOW, (hx, hy), (kx, ky), max(1, int(7 * S)))
            pygame.draw.line(surf, C_GROUND_SHADOW, (kx, ky), (fx, fy), max(1, int(5 * S))); return
        pygame.draw.line(surf, self.spec["c_chassis"], (hx, hy), (kx, ky), max(1, int(10 * S)))
        pygame.draw.line(surf, self.spec["c_dark"], (hx, hy), (kx, ky), max(1, int(6 * S)))
        pygame.draw.line(surf, self.spec["c_main"], (hx, hy), (kx, ky), max(1, int(2.0 * S)))
        pygame.draw.circle(surf, self.spec["c_chassis"], (kx, ky), max(1, int(8 * S)))
        pygame.draw.circle(surf, self.spec["c_metal"], (kx, ky), max(1, int(5 * S)))
        pygame.draw.circle(surf, self.spec["c_main"], (kx, ky), max(1, int(2 * S)))
        draw_coil_spring(surf, (kx, ky), (int(kx + (fx - kx) * 0.88), int(ky + (fy - ky) * 0.88)), self.compression, self.spec["c_spring"], S=S)
        draw_sagging_hose(surf, (hx, hy), (kx, ky), 6 * S, hix * 0.4, hiy * 0.4, self.spec["c_chassis"], self.spec["c_main"], S=S)
        ft = self.spec["foot"]
        if ft == "blade":
            bd = ba + 0.45 * self.side
            b1, b2 = (int(fx - math.cos(bd) * 12 * S), int(fy - math.sin(bd) * 12 * S)), (int(fx + math.cos(ba) * 8 * S), int(fy + math.sin(ba) * 8 * S))
            pygame.draw.polygon(surf, self.spec["c_chassis"], [(fx, fy), b1, b2]); pygame.draw.line(surf, self.spec["c_main"], b1, b2, max(1, int(2.2 * S)))
        elif ft == "heavy_pad":
            pygame.draw.circle(surf, self.spec["c_metal"], (fx, fy), max(2, int(6 * S))); pygame.draw.line(surf, self.spec["c_main"], (fx - 4, fy), (fx + 4, fy), max(1, int(3 * S)))
        elif ft == "stilt":
            tip = (int(fx + math.cos(ba) * 6), int(fy + math.sin(ba) * 6))
            pygame.draw.line(surf, self.spec["c_main"], (fx, fy), tip, max(1, int(2.5 * S))); pygame.draw.circle(surf, self.spec["c_core"], tip, max(1, int(1.8 * S)))
        elif ft == "talon":
            for ao in (-0.4, 0.4):
                pygame.draw.line(surf, self.spec["c_main"], (fx, fy), (int(fx + math.cos(ba + ao) * 9 * S), int(fy + math.sin(ba + ao) * 9 * S)), max(1, int(2 * S)))
        else:
            pygame.draw.circle(surf, self.spec["c_core"], (fx, fy), max(1, int(4 * S))); pygame.draw.circle(surf, self.spec["c_main"], (fx, fy), max(1, int(2 * S)))

BOSS_SPECIES = [
    {"id": 0, "name": "CRIMSON", "c_main": (255, 20, 55), "c_dark": (140, 10, 25), "c_glow": (255, 70, 100), "c_core": (255, 245, 248), "c_chassis": (16, 18, 22), "c_metal": (75, 85, 96), "c_spring": (205, 155, 50), "c_spark": (255, 40, 70), "base_speed": 4.4, "claw": "mantis", "head": "v_visor", "tail": "whip_fork", "body": "aero_flaps", "foot": "blade", "scale_w": 1.0},
    {"id": 1, "name": "TITAN", "c_main": (255, 180, 10), "c_dark": (150, 90, 5), "c_glow": (255, 130, 0), "c_core": (255, 240, 200), "c_chassis": (22, 22, 24), "c_metal": (90, 95, 105), "c_spring": (70, 75, 85), "c_spark": (255, 160, 20), "base_speed": 3.3, "claw": "crusher", "head": "bunker", "tail": "pile_driver", "body": "exhaust_stacks", "foot": "heavy_pad", "scale_w": 1.35},
    {"id": 2, "name": "PHANTOM", "c_main": (0, 225, 255), "c_dark": (0, 100, 140), "c_glow": (70, 160, 255), "c_core": (220, 250, 255), "c_chassis": (12, 14, 20), "c_metal": (60, 75, 95), "c_spring": (0, 180, 220), "c_spark": (0, 240, 255), "base_speed": 4.8, "claw": "needle", "head": "tri_eye", "tail": "emp_orb", "body": "stealth_fins", "foot": "stilt", "scale_w": 0.88},
    {"id": 3, "name": "CORRUPTOR", "c_main": (50, 255, 75), "c_dark": (20, 120, 35), "c_glow": (160, 255, 30), "c_core": (230, 255, 230), "c_chassis": (18, 22, 16), "c_metal": (70, 90, 75), "c_spring": (120, 180, 40), "c_spark": (80, 255, 100), "base_speed": 3.9, "claw": "xeno_jaw", "head": "crest", "tail": "tri_syringe", "body": "acid_vials", "foot": "talon", "scale_w": 1.05},
    {"id": 4, "name": "SOLARIS", "c_main": (255, 215, 0), "c_dark": (160, 120, 10), "c_glow": (255, 145, 0), "c_core": (255, 255, 245), "c_chassis": (26, 24, 22), "c_metal": (195, 185, 170), "c_spring": (230, 180, 30), "c_spark": (255, 230, 80), "base_speed": 4.2, "claw": "solar_glaive", "head": "halo_star", "tail": "solar_lance", "body": "solar_wings", "foot": "strider", "scale_w": 1.1},
]

class CyberBossScorpion:
    EAT_DURATION = 90

    def __init__(self, x, y, species_idx=0):
        self.spec = BOSS_SPECIES[species_idx % len(BOSS_SPECIES)]
        self.species_idx = species_idx
        self.x, self.y, self.angle = float(x), float(y), math.pi / 2
        self.base_scale = 0.70 * (1.05 ** species_idx)
        self.growth_factor = 1.0
        self.scale = self.base_scale
        self.ants_eaten = 0
        self.state = "entering"
        self.target_y = MIN_Y + 120
        self.threat_radius = 220.0 * self.scale
        self.max_hp = 36 + species_idx * 16
        self.hp = float(self.max_hp)
        self.speed = self.vel_x = self.vel_y = self.turn_rate = self.body_bend = self.rear_bend = self.head_turn = self.tail_inertia = 0.0
        self.max_speed = self.spec["base_speed"]
        self.stance_blend = self.hose_ix = self.hose_iy = self.aero_flap_open = self.gait_timer = 0.0
        self.anim_tick = random.uniform(0, 10)
        self.active_tripod = self.attack_timer = self.contact_cooldown = self.stun_timer = self.eat_timer = 0
        self.seg_dist = 28.0
        self.eat_ant_ref = self.eat_ant_palette = None
        self.eat_ant_scale, self.eat_ant_gold, self.eat_claw_clamp, self.eat_pulse = 0.65, False, 0.0, -1.0
        self.legs = [
            ModularLeg(self, 1, (18, -26), (36, -110), (48, -94), 0, 0, self.spec),
            ModularLeg(self, 1, (0, -32), (-6, -122), (0, -108), 1, 1, self.spec),
            ModularLeg(self, 1, (-14, -28), (-54, -112), (-46, -96), 0, 2, self.spec),
            ModularLeg(self, -1, (18, 26), (36, 110), (48, 94), 1, 0, self.spec),
            ModularLeg(self, -1, (0, 32), (-6, 122), (0, 108), 0, 1, self.spec),
            ModularLeg(self, -1, (-14, 28), (-54, 112), (-46, 96), 1, 2, self.spec),
        ]
        for leg in self.legs:
            leg.init_pos(self.x, self.y, self.angle)

    def start_eating_ant(self, ant):
        if self.eat_timer > 0 or not ant.is_visible(): return
        ant.captured_by_boss = True
        if ant.carrying_nugget is not None:
            if ant in ant.carrying_nugget.carriers: ant.carrying_nugget.carriers.remove(ant)
            ant.carrying_nugget = None
        self.eat_timer, self.eat_ant_ref, self.eat_ant_palette, self.eat_ant_scale, self.eat_ant_gold = self.EAT_DURATION, ant, ant.p, ant.s, ant.is_gold
        self.eat_pulse, self.speed, self.vel_x, self.vel_y = -1.0, 0.0, 0.0, 0.0
        play_snd(snd_catch); haptic(45, 140); spill_blood(ant.x, ant.y, ant.blood_col, count=10, spread=4.2)

    def finish_eating_ant(self):
        global queen_cooldown_sec
        if self.eat_ant_ref is not None:
            self.ants_eaten += 1
            self.hp = min(self.max_hp, self.hp + (18.0 if self.eat_ant_gold else (5.0 + self.species_idx * 0.7)))
            if self.eat_ant_gold: queen_cooldown_sec = 35.0
            if self.ants_eaten % 5 == 0:
                self.growth_factor *= 1.05
                self.scale = self.base_scale * self.growth_factor
                self.threat_radius = 220.0 * self.scale
                emit_particles(self.x, self.y, self.spec["c_main"], count=25); play_snd(snd_evolve); add_shake(10)
            self.eat_ant_ref.captured_by_boss = False
            self.eat_ant_ref.respawn()
            self.eat_ant_ref = None
        self.eat_timer, self.eat_claw_clamp, self.eat_pulse = 0, 0.0, -1.0

    def release_eaten_ant(self):
        if self.eat_ant_ref is not None:
            self.eat_ant_ref.captured_by_boss = False
            self.eat_ant_ref.respawn()
            self.eat_ant_ref = None
        self.eat_timer, self.eat_claw_clamp, self.eat_pulse = 0, 0.0, -1.0

    def update(self, px, py, ants_list, player):
        self.anim_tick += 0.11
        if self.contact_cooldown > 0: self.contact_cooldown -= 1
        if self.state == "entering":
            self.y += 2.6
            if self.y >= self.target_y:
                self.state = "active"; add_shake(18); haptic(200); play_snd(snd_slam)
            return
        if self.state == "captured": return
        if self.stun_timer > 0:
            self.stun_timer -= 1; self.aero_flap_open *= 0.85; return

        if self.eat_timer > 0:
            self.eat_timer -= 1
            prog = 1.0 - (self.eat_timer / float(self.EAT_DURATION))
            self.stance_blend = lerp(self.stance_blend, 0.25, 0.18)
            self.hose_ix *= 0.82; self.hose_iy *= 0.82
            if prog < 0.20:
                self.eat_claw_clamp, self.aero_flap_open = lerp(0.0, 1.0, prog / 0.20), lerp(self.aero_flap_open, 0.45, 0.18)
            elif prog < 0.60:
                self.eat_claw_clamp, self.head_turn, self.tail_inertia, self.aero_flap_open = 0.86 + math.sin(prog * 52.0) * 0.14, math.sin(prog * 44.0) * 0.16, math.sin(prog * 30.0) * 0.10, 0.85
                if self.eat_timer in (66, 52, 40) and self.eat_ant_palette:
                    ex, ey = to_world(78, 0, self.x, self.y, self.angle, self.spec["scale_w"], self.scale)
                    spill_blood(ex, ey, self.eat_ant_palette["blood"], count=8, spread=4.5); emit_particles(ex, ey, self.spec["c_spark"], count=5, speed_mult=0.8)
                    play_snd(snd_chew if self.eat_timer != 52 else snd_tear)
            elif prog < 0.83:
                self.eat_claw_clamp = 1.0
                if self.eat_timer == 35:
                    ex, ey = to_world(74, 0, self.x, self.y, self.angle, self.spec["scale_w"], self.scale)
                    bid = self.spec["id"]
                    if bid == 0: emit_particles(ex, ey, (255, 40, 75), count=18, speed_mult=1.2); self.tail_inertia = 0.45; play_snd(snd_tear)
                    elif bid == 1: add_shake(9); play_snd(snd_slam); shockwaves.append([ex, ey, 2, 48 * self.scale, (255, 175, 40)]); emit_particles(self.x, self.y, (110, 95, 80), count=14, speed_mult=0.9)
                    elif bid == 2: shockwaves.append([ex, ey, 2, 54 * self.scale, (0, 235, 255)]); emit_particles(ex, ey, (0, 240, 255), count=20, speed_mult=1.1); play_snd(snd_sting)
                    elif bid == 3: spill_blood(ex, ey, (60, 255, 80), count=18, spread=5.2); emit_particles(ex, ey, (140, 255, 40), count=16, speed_mult=0.85); play_snd(snd_tear)
                    else: shockwaves.append([ex, ey, 2, 62 * self.scale, (255, 225, 65)]); emit_magma_embers(ex, ey, count=20); play_snd(snd_charge)
            else:
                sub = (prog - 0.83) / 0.17
                self.eat_claw_clamp, self.eat_pulse, self.head_turn, self.aero_flap_open = lerp(1.0, 0.0, sub), sub, self.head_turn * 0.80, lerp(self.aero_flap_open, 0.15, 0.15)
            if self.eat_timer <= 0:
                self.finish_eating_ant()
            return

        dp = math.hypot(px - self.x, py - self.y)
        tgt, is_tp = None, False
        if dp < self.threat_radius and not player.is_burrowed:
            tgt, is_tp = (px, py), True
        else:
            av = [a for a in ants_list if a.is_visible()]
            if av:
                ca = min(av, key=lambda a: math.hypot(a.x - self.x, a.y - self.y))
                if math.hypot(self.x - ca.x, self.y - ca.y) < 50 * self.scale:
                    self.start_eating_ant(ca); return
                tgt = (ca.x, ca.y)

        moving = False
        if tgt:
            dx, dy = tgt[0] - self.x, tgt[1] - self.y
            d = math.hypot(dx, dy)
            if d > 18 * self.scale:
                moving = True
                self.turn_rate = max(-0.13, min(0.13, ((math.atan2(dy, dx) - self.angle + math.pi) % (2 * math.pi) - math.pi) * 0.28))
                self.angle += self.turn_rate
                self.speed = min(self.max_speed, d * 0.09)
                self.vel_x, self.vel_y = math.cos(self.angle) * self.speed, math.sin(self.angle) * self.speed
                self.x += self.vel_x; self.y += self.vel_y
                tb = self.turn_rate * 4.6
                self.body_bend += (tb - self.body_bend) * 0.19
                self.rear_bend += (tb * 1.9 - self.rear_bend) * 0.15
                self.head_turn += (self.turn_rate * 3.0 - self.head_turn) * 0.29
                self.tail_inertia += (-self.turn_rate * 4.0 - self.tail_inertia) * 0.13
                self.aero_flap_open += (min(1.0, (self.speed / self.max_speed) * 0.9 + abs(self.turn_rate) * 4.0) - self.aero_flap_open) * 0.22
                self.gait_timer += self.speed * (0.08 / self.scale)
                if self.gait_timer >= 1.0:
                    self.gait_timer, self.active_tripod = 0.0, 1 - self.active_tripod
            else:
                self.speed = self.turn_rate = 0.0
        else:
            self.speed = self.turn_rate = 0.0

        self.stance_blend += ((1.0 if moving else 0.0) - self.stance_blend) * 0.07
        self.hose_ix += (-self.vel_x * 2.2 - self.hose_ix) * 0.16
        self.hose_iy += (-self.vel_y * 2.2 - self.hose_iy) * 0.16
        if not moving:
            self.body_bend *= 0.85; self.rear_bend *= 0.85; self.head_turn *= 0.85; self.tail_inertia *= 0.88; self.aero_flap_open *= 0.85

        if is_tp and dp < 52 * self.scale and self.contact_cooldown <= 0:
            player.take_damage(16.0 + self.species_idx * 3.0, from_boss=True, killer_name=self.spec["name"])
            self.contact_cooldown = 46; add_shake(16); haptic(210)

        self.attack_timer += 1
        if is_tp and self.attack_timer >= 120:
            self.attack_timer = 0
            bid = self.spec["id"]
            if bid == 1:
                shockwaves.append([self.x, self.y, 0, 175 * self.scale, self.spec["c_main"]])
                add_shake(18); play_snd(snd_slam)
                for h in anthills:
                    if h.active and math.hypot(h.x - self.x, h.y - self.y) < 120: h.take_damage(2)
                if dp < 175 * self.scale: player.take_damage(18.0, from_boss=True, killer_name=self.spec["name"])
            elif bid == 2:
                shockwaves.append([self.x, self.y, 0, 155 * self.scale, (0, 235, 255)]); play_snd(snd_sting)
                if dp < 155 * self.scale: player.take_damage(15.0, from_boss=True, killer_name=self.spec["name"])
            elif bid == 3:
                ang = math.atan2(py - self.y, px - self.x)
                boss_projectiles.append([self.x, self.y, math.cos(ang) * 6.5, math.sin(ang) * 6.5, 120, self.spec["name"]])
                play_snd(snd_sting)
            elif bid == 4:
                shockwaves.append([self.x, self.y, 0, 190 * self.scale, (255, 225, 65)])
                emit_magma_embers(self.x, self.y, count=14); play_snd(snd_charge)
                if dp < 190 * self.scale: player.take_damage(20.0, from_boss=True, killer_name=self.spec["name"])

        for leg in self.legs:
            sx, sy, sa = self._get_seg_transform(leg.parent_seg)
            leg.update(sx, sy, sa, moving, self.speed, self.vel_x, self.vel_y, self.active_tripod, self.stance_blend)
        self.x, self.y = clamp_x(self.x, 30), clamp_y(self.y, 30)

    def _get_seg_transform(self, idx):
        S = self.scale
        if idx == 0: return self.x, self.y, self.angle
        a1 = self.angle - self.body_bend
        px1, py1 = self.x - math.cos(a1) * self.seg_dist * S, self.y - math.sin(a1) * self.seg_dist * S
        if idx == 1: return px1, py1, a1
        a2 = a1 - self.rear_bend
        return px1 - math.cos(a2) * self.seg_dist * S, py1 - math.sin(a2) * self.seg_dist * S, a2

    def take_stinger_hit(self, damage=4):
        if self.state == "captured": return
        self.hp = max(0.0, self.hp - damage); add_shake(14); haptic(150); spill_blood(self.x, self.y, self.spec["c_main"], count=14)
        if self.hp <= 0:
            self.release_eaten_ant(); self.state = "captured"; scorpion.trigger_boss_feast(self)

    def take_slam_hit(self, is_magma=False):
        if self.state == "captured": return
        dmg = 14 if is_magma else 10
        if self.eat_timer > 0:
            dmg += 4; self.release_eaten_ant(); emit_particles(self.x, self.y, (255, 235, 90), count=22, speed_mult=1.2)
        self.hp = max(0.0, self.hp - dmg); self.stun_timer = max(self.stun_timer, 66)
        add_shake(20); haptic(200); spill_blood(self.x, self.y, self.spec["c_main"], count=22)
        if self.hp <= 0:
            self.release_eaten_ant(); self.state = "captured"; scorpion.trigger_boss_feast(self)

    def draw(self, surf):
        S = self.scale
        if get_border_rim_tint(self.x, self.y) > 0:
            pygame.draw.circle(surf, get_border_tuple(), (int(self.x), int(self.y)), int(50 * S), 2)
        self._render(surf, True); self._render(surf, False)
        if self.state != "captured":
            bw, bx, by = int(130 * S), int(self.x - 65 * S), int(self.y - 54 * S)
            pygame.draw.rect(surf, (25, 10, 15), (bx, by, bw, 8), border_radius=3)
            hr = max(0.0, self.hp / float(self.max_hp))
            if hr > 0: pygame.draw.rect(surf, self.spec["c_main"], (bx, by, int(bw * hr), 8), border_radius=3)
            pygame.draw.rect(surf, (255, 255, 255), (bx, by, bw, 8), 1, border_radius=3)

    def _draw_captured_ant(self, surf, s0x, s0y, s0a):
        if self.eat_timer <= 0 or not self.eat_ant_palette: return
        prog = 1.0 - (self.eat_timer / float(self.EAT_DURATION))
        if prog > 0.82: return
        S, p = self.scale, self.eat_ant_palette
        sc = self.eat_ant_scale * (1.0 - max(0.0, (prog - 0.58) / 0.24) * 0.72)
        ax, ay = to_world(lerp(108.0, 62.0, min(1.0, prog / 0.25)), math.sin(prog * 55.0) * (5.0 if prog < 0.65 else 2.0), s0x, s0y, s0a, self.spec["scale_w"], S)
        ang = s0a + math.pi + math.sin(prog * 38.0) * 0.28
        for side in (-1, 1):
            for idx in range(3):
                ka = ang + side * (0.65 + idx * 0.72 + math.sin(prog * 62.0 + idx + side) * 0.25)
                pygame.draw.line(surf, p["potkoljenica"], (ax, ay), (int(ax + math.cos(ka) * 18 * sc), int(ay + math.sin(ka) * 18 * sc)), max(1, int(1.8 * sc)))
        pygame.draw.polygon(surf, p["zadak"], rot_oval_pts(ax - math.cos(ang) * 15 * sc, ay - math.sin(ang) * 15 * sc, 15 * sc, 10 * sc, ang, p["zadak_vrh"], n=12))
        pygame.draw.polygon(surf, p["prsa"], rot_oval_pts(ax, ay, 11 * sc, 6 * sc, ang, n=12))
        pygame.draw.polygon(surf, p["glava"], rot_oval_pts(ax + math.cos(ang) * 14 * sc, ay + math.sin(ang) * 14 * sc, 8 * sc, 6.5 * sc, ang, n=12))
        if 0.60 <= prog <= 0.82 and self.spec["id"] in (0, 2):
            draw_electric_arc(surf, (ax - 8, ay - 6), (ax + 8, ay + 6), (255, 45, 75) if self.spec["id"] == 0 else (0, 240, 255), segments=3, jitter=4, S=S)

    def _render(self, surf, is_shadow):
        S = self.scale
        ox, oy = (int(14 * S), int(16 * S)) if is_shadow else (0, 0)
        s0x, s0y, s0a = self._get_seg_transform(0); s0x += ox; s0y += oy
        s1x, s1y, s1a = self._get_seg_transform(1); s1x += ox; s1y += oy
        s2x, s2y, s2a = self._get_seg_transform(2); s2x += ox; s2y += oy
        for leg in self.legs:
            sx, sy, sa = (s0x, s0y, s0a) if leg.parent_seg == 0 else ((s1x, s1y, s1a) if leg.parent_seg == 1 else (s2x, s2y, s2a))
            leg.draw(surf, sx, sy, sa, self.hose_ix, self.hose_iy, is_shadow)
        if not is_shadow: self._draw_captured_ant(surf, s0x, s0y, s0a)
        self._draw_claws(surf, s0x, s0y, s0a, is_shadow)
        self._draw_meta_thorax(surf, s2x, s2y, s2a, is_shadow)
        self._draw_meso_thorax(surf, s1x, s1y, s1a, is_shadow)
        self._draw_pro_thorax(surf, s0x, s0y, s0a, is_shadow)
        self._draw_tail(surf, s2x, s2y, s2a, is_shadow)
        if not is_shadow and self.eat_pulse >= 0.0:
            pygame.draw.circle(surf, self.spec["c_core"], (int(lerp(s0x, s2x, self.eat_pulse)), int(lerp(s0y, s2y, self.eat_pulse))), max(3, int(9 * S * (1.0 - self.eat_pulse * 0.4))))

    def _draw_claws(self, surf, s0x, s0y, s0a, is_shadow):
        S, cs = self.scale, self.spec["claw"]
        sp = lerp(0.06, 0.52, self.stance_blend) + math.sin(self.anim_tick * 1.5) * 0.04
        if self.eat_timer > 0:
            sp = lerp(sp, -0.34, self.eat_claw_clamp)
        for side in (-1, 1):
            sh = to_world(24, side * 18, s0x, s0y, s0a, self.spec["scale_w"], S)
            el = to_world(52, side * (38 + sp * 26), s0x, s0y, s0a, self.spec["scale_w"], S)
            wr = to_world(90, side * (26 + sp * 36), s0x, s0y, s0a, self.spec["scale_w"], S)
            if is_shadow:
                pygame.draw.line(surf, C_GROUND_SHADOW, sh, el, max(1, int(12 * S))); pygame.draw.line(surf, C_GROUND_SHADOW, el, wr, max(1, int(9 * S)))
            else:
                pygame.draw.line(surf, self.spec["c_chassis"], sh, el, max(1, int(13 * S))); pygame.draw.line(surf, self.spec["c_dark"], sh, el, max(1, int(8 * S)))
                pygame.draw.line(surf, self.spec["c_main"], sh, el, max(1, int(2.5 * S))); pygame.draw.line(surf, self.spec["c_chassis"], el, wr, max(1, int(10 * S))); pygame.draw.circle(surf, self.spec["c_metal"], el, max(1, int(6 * S)))
            if cs == "mantis":
                t1, m1 = to_world(140, side * (18 + sp * 22), s0x, s0y, s0a, self.spec["scale_w"], S), to_world(122, side * (42 + sp * 40), s0x, s0y, s0a, self.spec["scale_w"], S)
                if is_shadow: pygame.draw.polygon(surf, C_GROUND_SHADOW, [wr, m1, t1])
                else: pygame.draw.polygon(surf, self.spec["c_chassis"], [wr, m1, t1]); pygame.draw.line(surf, self.spec["c_dark"], wr, m1, max(1, int(5 * S))); pygame.draw.line(surf, self.spec["c_main"], m1, t1, max(1, int(3.5 * S))); pygame.draw.line(surf, self.spec["c_core"], wr, t1, max(1, int(1.5 * S)))
            elif cs == "crusher":
                b1, b2 = to_world(116, side * (40 + sp * 24), s0x, s0y, s0a, self.spec["scale_w"], S), to_world(134, side * (12 + sp * 14), s0x, s0y, s0a, self.spec["scale_w"], S)
                if is_shadow: pygame.draw.polygon(surf, C_GROUND_SHADOW, [wr, b1, b2])
                else: pygame.draw.polygon(surf, self.spec["c_chassis"], [wr, b1, b2]); pygame.draw.polygon(surf, self.spec["c_main"], [wr, b1, b2], max(1, int(2.5 * S))); pygame.draw.line(surf, self.spec["c_core"], wr, to_world(126, side * 22, s0x, s0y, s0a, self.spec["scale_w"], S), max(1, int(3 * S)))
            elif cs == "needle":
                t1 = to_world(152, side * (12 + sp * 16), s0x, s0y, s0a, self.spec["scale_w"], S)
                if is_shadow: pygame.draw.line(surf, C_GROUND_SHADOW, wr, t1, max(1, int(5 * S)))
                else: pygame.draw.line(surf, self.spec["c_main"], wr, t1, max(1, int(3 * S))); pygame.draw.line(surf, self.spec["c_core"], wr, t1, max(1, int(1.2 * S))); pygame.draw.circle(surf, self.spec["c_core"], t1, max(1, int(2 * S)))
            elif cs == "xeno_jaw":
                t1 = to_world(136, side * (26 + sp * 18), s0x, s0y, s0a, self.spec["scale_w"], S)
                if is_shadow: pygame.draw.line(surf, C_GROUND_SHADOW, wr, t1, max(1, int(8 * S)))
                else: pygame.draw.line(surf, self.spec["c_dark"], wr, t1, max(1, int(7 * S))); pygame.draw.line(surf, self.spec["c_main"], wr, t1, max(1, int(3 * S)))
            else:
                t1, t2 = to_world(144, side * (22 + sp * 24), s0x, s0y, s0a, self.spec["scale_w"], S), to_world(120, side * (5 + sp * 10), s0x, s0y, s0a, self.spec["scale_w"], S)
                if is_shadow: pygame.draw.line(surf, C_GROUND_SHADOW, wr, t1, max(1, int(7 * S)))
                else: pygame.draw.line(surf, self.spec["c_main"], wr, t1, max(1, int(5 * S))); pygame.draw.line(surf, self.spec["c_core"], wr, t1, max(1, int(2 * S))); pygame.draw.line(surf, self.spec["c_metal"], wr, t2, max(1, int(3 * S)))

    def _draw_pro_thorax(self, surf, bx, by, ang, is_shadow):
        S, ha = self.scale, ang + self.head_turn * 0.45
        pts = [to_world(38, 0, bx, by, ha, self.spec["scale_w"], S), to_world(24, 25, bx, by, ha, self.spec["scale_w"], S), to_world(-10, 28, bx, by, ha, self.spec["scale_w"], S), to_world(-16, 0, bx, by, ha, self.spec["scale_w"], S), to_world(-10, -28, bx, by, ha, self.spec["scale_w"], S), to_world(24, -25, bx, by, ha, self.spec["scale_w"], S)]
        if is_shadow: pygame.draw.polygon(surf, C_GROUND_SHADOW, pts); return
        pygame.draw.polygon(surf, self.spec["c_chassis"], pts); pygame.draw.polygon(surf, self.spec["c_dark"], pts, max(1, int(3 * S))); pygame.draw.polygon(surf, self.spec["c_main"], pts, max(1, int(1.4 * S)))
        hs = self.spec["head"]
        if hs == "v_visor":
            for side in (-1, 1):
                v1, v2 = to_world(36, side * 3, bx, by, ha, self.spec["scale_w"], S), to_world(26, side * 16, bx, by, ha, self.spec["scale_w"], S)
                pygame.draw.line(surf, self.spec["c_core"], v1, v2, max(1, int(2 * S))); pygame.draw.line(surf, self.spec["c_main"], v1, v2, max(1, int(4 * S)))
        elif hs == "bunker":
            s1, s2 = to_world(32, -14, bx, by, ha, self.spec["scale_w"], S), to_world(32, 14, bx, by, ha, self.spec["scale_w"], S)
            pygame.draw.line(surf, self.spec["c_core"], s1, s2, max(1, int(3 * S))); pygame.draw.line(surf, self.spec["c_main"], s1, s2, max(1, int(5 * S)))
        elif hs == "tri_eye":
            for dy in (-10, 0, 10):
                ep = to_world(30 if dy == 0 else 24, dy, bx, by, ha, self.spec["scale_w"], S)
                pygame.draw.circle(surf, self.spec["c_core"], ep, max(1, int(2.2 * S))); pygame.draw.circle(surf, self.spec["c_main"], ep, max(1, int(1.2 * S)))
        elif hs == "crest":
            tip = to_world(44, 0, bx, by, ha, self.spec["scale_w"], S)
            pygame.draw.line(surf, self.spec["c_main"], to_world(22, 0, bx, by, ha, self.spec["scale_w"], S), tip, max(1, int(4 * S))); pygame.draw.circle(surf, self.spec["c_glow"], tip, max(1, int(3 * S)))
        else:
            cp = to_world(28, 0, bx, by, ha, self.spec["scale_w"], S)
            pygame.draw.circle(surf, self.spec["c_core"], cp, max(1, int(5 * S))); pygame.draw.circle(surf, self.spec["c_main"], cp, max(1, int(2.5 * S)))

    def _draw_meso_thorax(self, surf, bx, by, ang, is_shadow):
        S = self.scale
        pts = [to_world(16, -26, bx, by, ang, self.spec["scale_w"], S), to_world(16, 26, bx, by, ang, self.spec["scale_w"], S), to_world(-16, 28, bx, by, ang, self.spec["scale_w"], S), to_world(-16, -28, bx, by, ang, self.spec["scale_w"], S)]
        if is_shadow: pygame.draw.polygon(surf, C_GROUND_SHADOW, pts); return
        pygame.draw.polygon(surf, self.spec["c_chassis"], pts); pygame.draw.polygon(surf, self.spec["c_dark"], pts, max(1, int(3 * S)))
        bs = self.spec["body"]
        if bs == "aero_flaps":
            fl = 26 + self.aero_flap_open * 10
            for side in (-1, 1):
                f1, f2, f3 = to_world(10, side * 18, bx, by, ang, self.spec["scale_w"], S), to_world(-12, side * fl, bx, by, ang, self.spec["scale_w"], S), to_world(-16, side * 16, bx, by, ang, self.spec["scale_w"], S)
                pygame.draw.polygon(surf, self.spec["c_metal"], [f1, f2, f3]); pygame.draw.line(surf, self.spec["c_main"], f1, f2, max(1, int(2 * S)))
        elif bs == "exhaust_stacks":
            for side in (-1, 1):
                p = to_world(-8, side * 22, bx, by, ang, self.spec["scale_w"], S)
                pygame.draw.circle(surf, self.spec["c_metal"], p, max(2, int(5 * S))); pygame.draw.circle(surf, self.spec["c_glow"], p, max(1, int(2.5 * S)))
        elif bs == "acid_vials":
            for side in (-1, 1):
                v1, v2 = to_world(-6, side * 16, bx, by, ang, self.spec["scale_w"], S), to_world(10, side * 16, bx, by, ang, self.spec["scale_w"], S)
                pygame.draw.line(surf, self.spec["c_glow"], v1, v2, max(1, int(4 * S))); pygame.draw.circle(surf, self.spec["c_core"], v2, max(1, int(2 * S)))
        elif bs == "solar_wings":
            for side in (-1, 1):
                w1, w2 = to_world(4, side * 18, bx, by, ang, self.spec["scale_w"], S), to_world(-20, side * 36, bx, by, ang, self.spec["scale_w"], S)
                pygame.draw.line(surf, self.spec["c_main"], w1, w2, max(1, int(3 * S))); pygame.draw.line(surf, self.spec["c_core"], w1, w2, max(1, int(1.2 * S)))
        br = max(2, int((7 + math.sin(self.anim_tick * (3.0 if self.eat_timer > 0 else 1.5)) * (2.8 if self.eat_timer > 0 else 1.2)) * S))
        pygame.draw.circle(surf, self.spec["c_dark"], (int(bx), int(by)), max(3, int(9 * S)))
        pygame.draw.circle(surf, self.spec["c_main"], (int(bx), int(by)), br); pygame.draw.circle(surf, self.spec["c_core"], (int(bx), int(by)), max(1, int(br * 0.4)))

    def _draw_meta_thorax(self, surf, bx, by, ang, is_shadow):
        S = self.scale
        pts = [to_world(14, -24, bx, by, ang, self.spec["scale_w"], S), to_world(14, 24, bx, by, ang, self.spec["scale_w"], S), to_world(-22, 16, bx, by, ang, self.spec["scale_w"], S), to_world(-22, -16, bx, by, ang, self.spec["scale_w"], S)]
        if is_shadow: pygame.draw.polygon(surf, C_GROUND_SHADOW, pts); return
        pygame.draw.polygon(surf, self.spec["c_chassis"], pts); pygame.draw.polygon(surf, self.spec["c_dark"], pts, max(1, int(2.5 * S))); pygame.draw.polygon(surf, self.spec["c_main"], pts, max(1, int(1.2 * S)))

    def _draw_tail(self, surf, s2x, s2y, s2a, is_shadow):
        S = self.scale
        cx, cy = to_world(-24, 0, s2x, s2y, s2a, self.spec["scale_w"], S)
        ta = lerp(s2a + math.pi + math.sin(self.anim_tick * 0.8) * 0.12, s2a + math.pi + self.tail_inertia, self.stance_blend)
        vp = [(cx, cy)]
        for vi in range(7):
            vl, vw = int((19 - vi * 1.4) * S), max(2, int(max(4, 14 - vi * 1.5) * S))
            ta += self.tail_inertia * 0.22 + math.sin(self.anim_tick * 1.2 + vi) * 0.04 + lerp(0.03, 0.09, self.stance_blend)
            nx, ny = cx + int(math.cos(ta) * vl), cy + int(math.sin(ta) * vl)
            if is_shadow: pygame.draw.line(surf, C_GROUND_SHADOW, (cx, cy), (nx, ny), vw + 2)
            else:
                pygame.draw.line(surf, self.spec["c_chassis"], (cx, cy), (nx, ny), vw)
                pygame.draw.line(surf, self.spec["c_main"], (cx, cy), (nx, ny), max(1, int(vw * 0.4)))
                if self.eat_pulse >= 0.0 and abs((vi / 6.0) - self.eat_pulse) < 0.24:
                    pygame.draw.circle(surf, self.spec["c_core"], (nx, ny), max(2, int(vw * 0.6)))
            cx, cy = nx, ny; vp.append((cx, cy))
        sd, sl = ta + 1.25, int(22 * S)
        tip = (cx + int(math.cos(sd) * sl), cy + int(math.sin(sd) * sl))
        if is_shadow: pygame.draw.line(surf, C_GROUND_SHADOW, (cx, cy), tip, max(1, int(6 * S))); return
        ts = self.spec["tail"]
        if ts == "whip_fork":
            h1, h2 = (int(tip[0] + math.cos(sd + 0.6) * 9 * S), int(tip[1] + math.sin(sd + 0.6) * 9 * S)), (int(tip[0] + math.cos(sd - 0.6) * 9 * S), int(tip[1] + math.sin(sd - 0.6) * 9 * S))
            pygame.draw.line(surf, C_CHROME, (cx, cy), tip, max(1, int(3 * S)))
            pygame.draw.line(surf, self.spec["c_main"], tip, h1, max(1, int(2 * S)))
            pygame.draw.line(surf, self.spec["c_main"], tip, h2, max(1, int(2 * S)))
            draw_electric_arc(surf, h1, h2, self.spec["c_main"], segments=2, jitter=3, S=S)
        elif ts == "pile_driver":
            pygame.draw.line(surf, self.spec["c_metal"], (cx, cy), tip, max(1, int(6 * S)))
            pygame.draw.circle(surf, self.spec["c_main"], tip, max(2, int(5 * S)))
        elif ts == "emp_orb":
            pygame.draw.circle(surf, self.spec["c_dark"], tip, max(2, int(7 * S)))
            pygame.draw.circle(surf, self.spec["c_core"], tip, max(1, int(4 * S)))
            if random.random() < 0.25 and len(vp) >= 2:
                draw_electric_arc(surf, vp[-2], tip, self.spec["c_main"], segments=3, jitter=4, S=S)
        elif ts == "tri_syringe":
            for off in (-0.3, 0.0, 0.3):
                st = (cx + int(math.cos(sd + off) * sl), cy + int(math.sin(sd + off) * sl))
                pygame.draw.line(surf, self.spec["c_main"], (cx, cy), st, max(1, int(2 * S)))
                pygame.draw.circle(surf, self.spec["c_glow"], st, max(1, int(2 * S)))
        else:
            pygame.draw.line(surf, self.spec["c_core"], (cx, cy), tip, max(1, int(4 * S)))
            for rs in (0.4, 0.8):
                pygame.draw.circle(surf, self.spec["c_main"], (int(lerp(cx, tip[0], rs)), int(lerp(cy, tip[1], rs))), max(1, int(4 * S)), 1)


# ==================== UI POMOĆNE FUNKCIJE ====================
def draw_gloss_bar(surf, x, y, w, h, ratio, col_bg, col_fill, col_border, col_shine, label_left, text_right, label_color=(242, 244, 250)):
    ratio = max(0.0, min(1.0, ratio))
    pygame.draw.rect(surf, col_bg, (x, y, w, h), border_radius=4)
    fw = int((w - 2) * ratio)
    if fw > 0:
        pygame.draw.rect(surf, col_fill, (x + 1, y + 1, fw, h - 2), border_radius=3)
        pygame.draw.rect(surf, col_shine, (x + 2, y + 2, max(1, fw - 2), max(2, (h - 2) // 3)), border_radius=2)
    pygame.draw.rect(surf, col_border, (x, y, w, h), 1, border_radius=4)
    ty = y + (h - font_label.get_height()) // 2
    draw_text_shadow(surf, font_label, label_left, (x + 7, ty), label_color)
    draw_text_shadow(surf, font_value, text_right, (x + w - 7, ty), (255, 255, 255), align_right=True)

def draw_cycle_icon(surf, cx, cy, r, mode):
    if mode == "DAN":
        pygame.draw.circle(surf, (255, 218, 72), (cx, cy), r)
        pygame.draw.circle(surf, (255, 248, 185), (cx - 1, cy - 1), max(1, r // 2))
    elif mode == "SUMRAK":
        pygame.draw.circle(surf, (255, 138, 92), (cx, cy), r)
        pygame.draw.rect(surf, (22, 16, 26), (cx - r - 1, cy + 1, r * 2 + 2, r + 2))
        pygame.draw.line(surf, (255, 212, 142), (cx - r, cy + 1), (cx + r, cy + 1), 1)
    else:
        pygame.draw.circle(surf, (175, 212, 255), (cx, cy), r)
        pygame.draw.circle(surf, (22, 16, 26), (cx + max(2, r // 2), cy - max(1, r // 3)), max(2, int(r * 0.85)))

def draw_rounded_panel(surf, rect, bg=(16, 13, 22, 228), border=(188, 152, 74), radius=14):
    panel = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
    pygame.draw.rect(panel, bg, (0, 0, rect.width, rect.height), border_radius=radius)
    pygame.draw.rect(panel, (*border, 235), (0, 0, rect.width, rect.height), 2, border_radius=radius)
    pygame.draw.rect(panel, (255, 245, 215, 28), (4, 3, rect.width - 8, max(6, rect.height // 10)), border_radius=radius)
    surf.blit(panel, rect.topleft)

def draw_menu_button(surf, rect, label, sublabel=None, bg=(42, 32, 48), border=(198, 160, 78), text_col=(255, 250, 238), enabled=True):
    if not enabled:
        bg, border, text_col = (26, 22, 30), (74, 66, 80), (120, 112, 128)
    pygame.draw.rect(surf, (6, 4, 9), (rect.x + 2, rect.y + 4, rect.width, rect.height), border_radius=12)
    pygame.draw.rect(surf, bg, rect, border_radius=12)
    shine_h = max(6, rect.height // 3)
    shine_c = (min(255, bg[0] + 24), min(255, bg[1] + 22), min(255, bg[2] + 26))
    pygame.draw.rect(surf, shine_c, (rect.x + 3, rect.y + 3, rect.width - 6, shine_h), border_radius=9)
    pygame.draw.rect(surf, border, rect, 2, border_radius=12)

    pad_x = 18
    max_tw = max(40, rect.width - pad_x * 2)
    f_main = fit_font(label, max_tw, max(16, int(20 * UI_S)), min_size=12, bold=True)
    if sublabel:
        f_sub = fit_font(sublabel, max_tw, max(11, int(13 * UI_S)), min_size=10, bold=False)
        total_h = f_main.get_height() + f_sub.get_height() + 2
        y0 = rect.y + (rect.height - total_h) // 2
        draw_text_shadow(surf, f_main, label, (rect.centerx, y0), text_col, align_center=True)
        draw_text_shadow(surf, f_sub, sublabel, (rect.centerx, y0 + f_main.get_height() + 2), (218, 202, 152) if enabled else (105, 98, 112), align_center=True)
    else:
        draw_text_shadow(surf, f_main, label, (rect.centerx, rect.y + (rect.height - f_main.get_height()) // 2), text_col, align_center=True)


# ==================== SAVE / LOAD I RESET IGRE ====================
target_x, target_y = WIDTH // 2, (MIN_Y + MAX_Y) // 2
scorpion = Scorpion(target_x, target_y)
ants = []
for _ in range(6):
    ants.append(Ant())
next_nugget_timer = 7.0
is_user_touching = False
door_open_progress = 0.0
active_buttons = []
pause_btn_rect = pygame.Rect(0, 0, 0, 0)

def reset_new_game():
    global anthills, scorpion, ants, dna_collected, dna_pickups, big_nuggets
    global blood_drops, stained_footprints, molten_footprints, ground_cracks
    global shockwaves, alarm_rings, pheromone_trails, particles, boss_projectiles
    global active_boss, boss_schedule_idx, queen_cooldown_sec, play_time_ms
    global autosave_timer, autosave_needed, next_nugget_timer, target_x, target_y
    global is_user_touching, door_open_progress, flash_alpha, screen_shake

    dna_collected = 45
    dna_pickups, big_nuggets, blood_drops = [], [], []
    stained_footprints, molten_footprints, ground_cracks = [], [], []
    shockwaves, alarm_rings, pheromone_trails = [], [], []
    particles, boss_projectiles = [], []
    active_boss = None
    boss_schedule_idx = 0
    queen_cooldown_sec = 0.0
    play_time_ms = 0.0
    autosave_timer = 0.0
    autosave_needed = False
    next_nugget_timer = 7.0
    is_user_touching = False
    door_open_progress = 0.0
    flash_alpha = 0
    screen_shake = 0

    anthills = create_initial_anthills()
    target_x, target_y = WIDTH // 2, (MIN_Y + MAX_Y) // 2
    scorpion = Scorpion(target_x, target_y)
    ants = []
    for _ in range(6):
        ants.append(Ant())

def save_game(show_toast=False):
    global save_toast_timer
    try:
        head = scorpion.segments[0]
        data = {
            "dna_collected": int(dna_collected),
            "boss_schedule_idx": int(boss_schedule_idx),
            "queen_cooldown_sec": float(queen_cooldown_sec),
            "play_time_ms": float(play_time_ms),
            "scorpion": {
                "evo_level": int(scorpion.evo_level),
                "bugs_eaten": int(scorpion.bugs_eaten),
                "hp": float(scorpion.hp),
                "hunger": float(scorpion.hunger),
                "heat": float(scorpion.heat),
                "is_magma": bool(scorpion.is_magma),
                "magma_timer": float(scorpion.magma_timer),
                "x": float(head.x),
                "y": float(head.y),
                "angle": float(head.angle),
            },
            "anthills": [
                {"x": float(h.x), "y": float(h.y), "active": bool(h.active), "grains": int(h.grains)}
                for h in anthills
            ],
            "dna_pickups": [{"x": float(d.x), "y": float(d.y)} for d in dna_pickups],
            "big_nuggets": [{"x": float(n.x), "y": float(n.y)} for n in big_nuggets],
            "active_boss": None,
        }
        if active_boss is not None and active_boss.state != "captured":
            data["active_boss"] = {
                "species_idx": int(active_boss.species_idx),
                "x": float(active_boss.x),
                "y": float(active_boss.y),
                "angle": float(active_boss.angle),
                "hp": float(active_boss.hp),
                "ants_eaten": int(active_boss.ants_eaten),
                "growth_factor": float(active_boss.growth_factor),
                "state": active_boss.state,
            }
        with open(SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f)
        if show_toast:
            save_toast_timer = 1.8
        return True
    except Exception:
        return False

def load_game():
    global dna_collected, boss_schedule_idx, queen_cooldown_sec, play_time_ms
    global active_boss, scorpion, anthills, ants, dna_pickups, big_nuggets
    global blood_drops, stained_footprints, molten_footprints, ground_cracks
    global shockwaves, alarm_rings, pheromone_trails, particles, boss_projectiles
    global target_x, target_y, is_user_touching, door_open_progress, autosave_timer
    try:
        with open(SAVE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        sc = data["scorpion"]
        hills_data = data["anthills"]
        if len(hills_data) != 8:
            return False

        reset_new_game()
        dna_collected = max(0, min(100, int(data.get("dna_collected", 45))))
        boss_schedule_idx = max(0, min(len(boss_schedule), int(data.get("boss_schedule_idx", 0))))
        queen_cooldown_sec = max(0.0, float(data.get("queen_cooldown_sec", 0.0)))
        play_time_ms = max(0.0, float(data.get("play_time_ms", 0.0)))

        for i, hd in enumerate(hills_data):
            anthills[i].x = clamp_x(float(hd["x"]), 65)
            anthills[i].y = clamp_y(float(hd["y"]), 65)
            anthills[i].active = bool(hd["active"])
            anthills[i].grains = max(0, min(anthills[i].grains_needed, int(hd["grains"])))
            anthills[i].radius = 14 + int(17 * (anthills[i].grains / float(anthills[i].grains_needed)))

        sx, sy = clamp_x(float(sc["x"]), 35), clamp_y(float(sc["y"]), 35)
        scorpion.evo_level = max(1, min(100, int(sc["evo_level"])))
        scorpion.bugs_eaten = max(0, int(sc["bugs_eaten"]))
        scorpion.rebuild_skeleton(sx, sy)
        ang = float(sc.get("angle", 0.0))
        scorpion.segments[0].x, scorpion.segments[0].y, scorpion.segments[0].angle = sx, sy, ang
        for i in range(1, len(scorpion.segments)):
            p = scorpion.segments[i - 1]
            scorpion.segments[i].x = clamp_x(p.x - math.cos(ang) * scorpion.seg_len)
            scorpion.segments[i].y = clamp_y(p.y - math.sin(ang) * scorpion.seg_len)
            scorpion.segments[i].angle = ang
        for limb in scorpion.limbs:
            hx, hy, la = limb.get_hip()
            ia = la + ((math.pi / 3.0) if limb.is_heavy else (math.pi / 2.2)) * limb.side
            limb.foot_x = limb.target_x = limb.step_start_x = clamp_x(hx + math.cos(ia) * limb.reach)
            limb.foot_y = limb.target_y = limb.step_start_y = clamp_y(hy + math.sin(ia) * limb.reach)
            limb.step_progress = 1.0

        scorpion.hp = max(1.0, min(scorpion.max_hp, float(sc["hp"])))
        scorpion.hunger = max(0.0, min(scorpion.max_hunger, float(sc["hunger"])))
        scorpion.heat = max(0.0, min(scorpion.max_heat, float(sc["heat"])))
        scorpion.is_magma = bool(sc.get("is_magma", False))
        scorpion.magma_timer = max(0.0, float(sc.get("magma_timer", 0.0)))
        target_x, target_y = sx, sy

        dna_pickups = [DNAPickup(float(d["x"]), float(d["y"])) for d in data.get("dna_pickups", [])[:12]]
        big_nuggets = [BigNugget(float(n["x"]), float(n["y"])) for n in data.get("big_nuggets", [])[:2]]

        bd = data.get("active_boss")
        if isinstance(bd, dict):
            b = CyberBossScorpion(clamp_x(float(bd["x"]), 35), clamp_y(float(bd["y"]), 35), species_idx=int(bd["species_idx"]))
            b.angle = float(bd.get("angle", math.pi / 2))
            b.growth_factor = max(1.0, float(bd.get("growth_factor", 1.0)))
            b.scale = b.base_scale * b.growth_factor
            b.threat_radius = 220.0 * b.scale
            b.hp = max(1.0, min(b.max_hp, float(bd.get("hp", b.max_hp))))
            b.ants_eaten = max(0, int(bd.get("ants_eaten", 0)))
            b.state = "active" if bd.get("state") == "active" else "entering"
            for leg in b.legs:
                leg.init_pos(b.x, b.y, b.angle)
            active_boss = b

        active_h = sum(1 for h in anthills if h.active)
        ants = [Ant() for _ in range(min(8, 6 + max(0, (active_h - 4) // 2)))]
        is_user_touching = False
        door_open_progress = 0.0
        autosave_timer = 0.0
        return True
    except Exception:
        return False


# ==================== CRTAČI EKRANA MENIJA / PAUZE / OPCIJA / UPUTA ====================
def draw_pixel_menu_backdrop(dt, t_sec):
    screen.blit(pixel_menu_bg, (0, 0))
    for sp in menu_sparks:
        sp[0] = (sp[0] + sp[2] * dt) % WIDTH
        sp[1] = (sp[1] + sp[3] * dt) % HEIGHT
        pygame.draw.rect(screen, sp[4], (int(sp[0]), int(sp[1]), sp[5], sp[5]))
    screen.blit(menu_scrim, (0, 0))
    bc = get_border_tuple()
    pygame.draw.rect(screen, bc, (6, 6, WIDTH - 12, HEIGHT - 12), 2, border_radius=8)

def draw_main_menu():
    btns = []
    pw = min(WIDTH - 36, int(440 * UI_S))
    cx = WIDTH // 2
    b_col = get_border_tuple()

    # Naslov iznad kartice
    title_str = "APEX TITAN"
    f_t = fit_font(title_str, WIDTH - 40, max(34, int(52 * UI_S)), min_size=24, bold=True)
    sub_str = "KOLONIJA · BOSSOVI · EVOLUCIJA"
    f_s = fit_font(sub_str, WIDTH - 48, max(12, int(15 * UI_S)), min_size=10, bold=True)

    has_save = has_save_file()
    save_info = get_save_summary() if has_save else None
    bh_big = max(56, int(62 * UI_S))
    bh = max(48, int(54 * UI_S))
    gap = max(12, int(14 * UI_S))
    items_count = 4 + (1 if save_info else 0)
    card_h = 34 + (bh_big if save_info else 0) + (gap if save_info else 0) + bh * 4 + gap * 3
    total_h = f_t.get_height() + f_s.get_height() + 28 + card_h
    top_y = max(24, (HEIGHT - total_h) // 2)

    draw_text_shadow(screen, f_t, title_str, (cx, top_y), (255, 232, 138), shadow=(10, 6, 12), align_center=True)
    draw_text_shadow(screen, f_s, sub_str, (cx, top_y + f_t.get_height() + 6), b_col, shadow=(8, 6, 10), align_center=True)

    card_rect = pygame.Rect(cx - pw // 2, top_y + f_t.get_height() + f_s.get_height() + 26, pw, card_h)
    draw_rounded_panel(screen, card_rect, bg=(14, 11, 20, 224), border=b_col, radius=16)

    bw = pw - 36
    bx = card_rect.x + 18
    by = card_rect.y + 17

    if save_info:
        r_load = pygame.Rect(bx, by, bw, bh_big)
        draw_menu_button(screen, r_load, "NASTAVI", sublabel=save_info, bg=(26, 68, 44), border=(76, 238, 128))
        btns.append((r_load, "LOAD"))
        by += bh_big + gap

    r_start = pygame.Rect(bx, by, bw, bh)
    draw_menu_button(screen, r_start, "START" if not save_info else "NOVA IGRA", bg=(108, 38, 22), border=(255, 168, 68))
    btns.append((r_start, "START"))
    by += bh + gap

    r_inst = pygame.Rect(bx, by, bw, bh)
    draw_menu_button(screen, r_inst, "UPUTE", bg=(34, 42, 62), border=(110, 178, 245))
    btns.append((r_inst, "INSTRUCTIONS"))
    by += bh + gap

    r_opt = pygame.Rect(bx, by, bw, bh)
    draw_menu_button(screen, r_opt, "OPCIJE", bg=(48, 34, 58), border=(196, 140, 238))
    btns.append((r_opt, "OPTIONS"))
    by += bh + gap

    r_exit = pygame.Rect(bx, by, bw, bh)
    draw_menu_button(screen, r_exit, "IZLAZ", bg=(40, 24, 28), border=(152, 92, 102))
    btns.append((r_exit, "QUIT"))
    return btns

def draw_instructions_screen():
    btns = []
    pw = min(WIDTH - 30, int(520 * UI_S))
    inner_w = pw - 44
    tips = [
        ("Kretanje:", "Dodirni ili povuci prstom po areni kako bi vodio APEX TITANA."),
        ("SLAM (15 DNA):", "Brzi dvostruki dodir udara o tlo, privlači mrave i ošamućuje bossa."),
        ("Zasjeda:", "Kad miruješ, škorpion se ukopa — mravi ga ne vide pa možeš udariti žalcem."),
        ("Liječenje:", "Svaki pojedeni mrav liječi +10 HP (Zlatna Kraljica +35 HP), ali liječi i bossove!"),
        ("Kolonija:", "Mravi grade 8 jedinstvenih mravinjaka (9 zrnca). Ukradi veliko grumenje za +8 DNA."),
        ("Bossovi:", "Kad se boss pojavi, granica preuzima njegovu boju. Prekini ga SLAM-om dok 1.5 s jede mrava!"),
    ]
    rendered_blocks = []
    body_h = 0
    for head_t, desc_t in tips:
        fh = fit_font(head_t, inner_w, max(13, int(15 * UI_S)), min_size=11, bold=True)
        lines = wrap_text(desc_t, font_menu_body, inner_w)
        rendered_blocks.append((fh, head_t, lines))
        body_h += fh.get_height() + len(lines) * (font_menu_body.get_height() + 2) + 12

    bh = max(46, int(50 * UI_S))
    title_f = fit_font("UPUTE ZA IGRANJE", inner_w, max(20, int(26 * UI_S)), min_size=14, bold=True)
    panel_h = min(HEIGHT - 40, 24 + title_f.get_height() + 14 + body_h + 14 + bh + 20)
    rect = pygame.Rect((WIDTH - pw) // 2, (HEIGHT - panel_h) // 2, pw, panel_h)
    draw_rounded_panel(screen, rect, bg=(14, 11, 20, 240), border=(110, 178, 245), radius=16)

    y = rect.y + 20
    draw_text_shadow(screen, title_f, "UPUTE ZA IGRANJE", (rect.centerx, y), (168, 215, 255), align_center=True)
    y += title_f.get_height() + 10
    pygame.draw.line(screen, (62, 86, 122), (rect.x + 22, y), (rect.right - 22, y), 1)
    y += 12

    btn_top_limit = rect.bottom - bh - 26
    for fh, head_t, lines in rendered_blocks:
        if y + fh.get_height() > btn_top_limit:
            break
        draw_text_shadow(screen, fh, head_t, (rect.x + 22, y), (255, 215, 108))
        y += fh.get_height() + 1
        for ln in lines:
            if y + font_menu_body.get_height() > btn_top_limit:
                break
            draw_text_shadow(screen, font_menu_body, ln, (rect.x + 22, y), (228, 224, 236))
            y += font_menu_body.get_height() + 2
        y += 9

    r_back = pygame.Rect(rect.x + 22, rect.bottom - bh - 16, pw - 44, bh)
    draw_menu_button(screen, r_back, "NATRAG", bg=(34, 42, 62), border=(110, 178, 245))
    btns.append((r_back, "BACK_TO_MENU"))
    return btns

def draw_options_screen():
    btns = []
    pw = min(WIDTH - 36, int(440 * UI_S))
    bh = max(48, int(52 * UI_S))
    gap = max(11, int(13 * UI_S))
    title_f = fit_font("OPCIJE", pw - 40, max(22, int(28 * UI_S)), min_size=15, bold=True)
    panel_h = 24 + title_f.get_height() + 20 + bh * 5 + gap * 4 + 22
    rect = pygame.Rect((WIDTH - pw) // 2, (HEIGHT - panel_h) // 2, pw, panel_h)
    draw_rounded_panel(screen, rect, bg=(14, 11, 20, 242), border=(196, 140, 238), radius=16)

    y = rect.y + 20
    draw_text_shadow(screen, title_f, "OPCIJE", (rect.centerx, y), (226, 192, 255), align_center=True)
    y += title_f.get_height() + 16
    bx, bw = rect.x + 20, pw - 40

    toggles = [
        ("TOGGLE_SOUND", f"ZVUK: {'UKLJ.' if game_settings['sound'] else 'ISKLJ.'}", game_settings["sound"]),
        ("TOGGLE_HAPTICS", f"VIBRACIJE: {'UKLJ.' if game_settings['haptics'] else 'ISKLJ.'}", game_settings["haptics"]),
        ("TOGGLE_SHAKE", f"POTRES EKRANA: {'UKLJ.' if game_settings['shake'] else 'ISKLJ.'}", game_settings["shake"]),
    ]
    for act, txt, on in toggles:
        r = pygame.Rect(bx, y, bw, bh)
        draw_menu_button(screen, r, txt, bg=(26, 68, 44) if on else (48, 28, 34), border=(76, 238, 128) if on else (168, 92, 102))
        btns.append((r, act))
        y += bh + gap

    can_del = has_save_file()
    r_del = pygame.Rect(bx, y, bw, bh)
    draw_menu_button(screen, r_del, "OBRIŠI SAVE", bg=(76, 24, 24), border=(228, 86, 86), enabled=can_del)
    if can_del:
        btns.append((r_del, "DELETE_SAVE"))
    y += bh + gap

    r_back = pygame.Rect(bx, y, bw, bh)
    draw_menu_button(screen, r_back, "NATRAG", bg=(48, 34, 58), border=(196, 140, 238))
    btns.append((r_back, "BACK_FROM_OPTIONS"))
    if save_toast_timer > 0.0:
        draw_text_shadow(screen, font_menu_small, "Postavke ažurirane!", (rect.centerx, rect.bottom + 10), (140, 255, 165), align_center=True)
    return btns

def draw_pause_popup():
    btns = []
    screen.blit(menu_scrim, (0, 0))
    pw = min(WIDTH - 40, int(420 * UI_S))
    bh = max(48, int(52 * UI_S))
    gap = max(11, int(13 * UI_S))
    title_f = fit_font("PAUZA", pw - 40, max(24, int(30 * UI_S)), min_size=16, bold=True)
    panel_h = 24 + title_f.get_height() + 18 + bh * 4 + gap * 3 + 24 + (20 if save_toast_timer > 0.0 else 0)
    rect = pygame.Rect((WIDTH - pw) // 2, (HEIGHT - panel_h) // 2, pw, panel_h)
    draw_rounded_panel(screen, rect, bg=(14, 11, 20, 244), border=get_border_tuple(), radius=16)

    y = rect.y + 20
    draw_text_shadow(screen, title_f, "PAUZA", (rect.centerx, y), (255, 236, 152), align_center=True)
    y += title_f.get_height() + 14
    bx, bw = rect.x + 20, pw - 40

    for act, lbl, bg, bd in (
        ("RESUME", "NASTAVI", (26, 68, 44), (76, 238, 128)),
        ("SAVE", "SPREMI IGRU", (34, 52, 74), (102, 186, 252)),
        ("OPTIONS_FROM_PAUSE", "POSTAVKE", (48, 34, 58), (196, 140, 238)),
        ("MENU_FROM_PAUSE", "MENI", (68, 28, 32), (226, 108, 114)),
    ):
        r = pygame.Rect(bx, y, bw, bh)
        draw_menu_button(screen, r, lbl, bg=bg, border=bd)
        btns.append((r, act))
        y += bh + gap

    if save_toast_timer > 0.0:
        draw_text_shadow(screen, font_menu_small, "Igra je spremljena!", (rect.centerx, y + 2), (112, 255, 152), align_center=True)
    return btns

def draw_game_over_screen():
    btns = []
    screen.blit(menu_scrim, (0, 0))
    pw = min(WIDTH - 36, int(440 * UI_S))
    bh = max(48, int(52 * UI_S))
    gap = 12
    title_f = fit_font("PORAZ OD BOSSA", pw - 36, max(22, int(30 * UI_S)), min_size=15, bold=True)
    stats = last_death_stats or {"lvl": 1, "bugs": 0, "hills": 3, "boss": "BOSS"}
    info_lines = [
        f"Poražen od: {stats['boss']}",
        f"Dostignuti nivo: LVL {stats['lvl']} · APEX TITAN",
        f"Pojedeni mravi: {stats['bugs']}   |   Mravinjaci: {stats['hills']}/8",
    ]
    wrapped_info = []
    for line in info_lines:
        wrapped_info.extend(wrap_text(line, font_menu_body, pw - 40))

    panel_h = 26 + title_f.get_height() + 18 + len(wrapped_info) * (font_menu_body.get_height() + 6) + 20 + bh * 2 + gap + 24
    rect = pygame.Rect((WIDTH - pw) // 2, (HEIGHT - panel_h) // 2, pw, panel_h)
    draw_rounded_panel(screen, rect, bg=(20, 10, 14, 246), border=(255, 62, 82), radius=16)

    y = rect.y + 22
    draw_text_shadow(screen, title_f, "PORAZ OD BOSSA", (rect.centerx, y), (255, 92, 108), align_center=True)
    y += title_f.get_height() + 16
    for ln in wrapped_info:
        draw_text_shadow(screen, font_menu_body, ln, (rect.centerx, y), (242, 232, 236), align_center=True)
        y += font_menu_body.get_height() + 6
    y += 16

    r_menu = pygame.Rect(rect.x + 20, y, pw - 40, bh)
    draw_menu_button(screen, r_menu, "MENI", bg=(48, 34, 58), border=(196, 140, 238))
    btns.append((r_menu, "BACK_TO_MENU"))
    y += bh + gap

    r_new = pygame.Rect(rect.x + 20, y, pw - 40, bh)
    draw_menu_button(screen, r_new, "NOVA IGRA", bg=(108, 38, 22), border=(255, 168, 68))
    btns.append((r_new, "START"))
    return btns

def handle_ui_action(action):
    global game_state, options_return_state, save_toast_timer
    if action == "START":
        reset_new_game(); game_state = "PLAYING"
    elif action == "LOAD":
        if load_game():
            game_state = "PLAYING"
    elif action == "INSTRUCTIONS":
        game_state = "INSTRUCTIONS"
    elif action == "OPTIONS":
        options_return_state = "MENU"; game_state = "OPTIONS"
    elif action == "OPTIONS_FROM_PAUSE":
        options_return_state = "PAUSED"; game_state = "OPTIONS"
    elif action == "BACK_FROM_OPTIONS":
        game_state = options_return_state
    elif action == "BACK_TO_MENU":
        game_state = "MENU"
    elif action == "RESUME":
        game_state = "PLAYING"
    elif action == "SAVE":
        save_game(show_toast=True)
    elif action == "MENU_FROM_PAUSE":
        save_game(show_toast=False)
        game_state = "MENU"
    elif action == "TOGGLE_SOUND":
        game_settings["sound"] = not game_settings["sound"]; save_settings(); save_toast_timer = 1.2
    elif action == "TOGGLE_HAPTICS":
        game_settings["haptics"] = not game_settings["haptics"]; save_settings(); save_toast_timer = 1.2
    elif action == "TOGGLE_SHAKE":
        game_settings["shake"] = not game_settings["shake"]; save_settings(); save_toast_timer = 1.2
    elif action == "DELETE_SAVE":
        delete_save_file(); save_toast_timer = 1.2
    elif action == "QUIT":
        return False
    return True

def render_world(is_night, is_twilight, b_col, b_glow):
    world_surf.blit(terrain_surf, (0, 0))
    if is_night:
        world_surf.blit(night_overlay_night, (0, 0))
    elif is_twilight:
        world_surf.blit(night_overlay_twilight, (0, 0))

    for f in pheromone_trails:
        fade = f[2] / float(f[3])
        fc = (int(24 + (f[4][0] - 24) * fade), int(18 + (f[4][1] - 18) * fade), int(14 + (f[4][2] - 14) * fade))
        pygame.draw.circle(world_surf, fc, (int(f[0]), int(f[1])), 2 if fade > 0.4 else 1)

    for h in anthills:
        h.draw(world_surf, is_night=is_night)

    pygame.draw.rect(world_surf, b_col, (MIN_X, MIN_Y, MAX_X - MIN_X, MAX_Y - MIN_Y), 3, border_radius=6)
    pygame.draw.rect(world_surf, b_glow, (MIN_X - 1, MIN_Y - 1, MAX_X - MIN_X + 2, MAX_Y - MIN_Y + 2), 1, border_radius=7)
    door_w, door_x = 170, (MIN_X + MAX_X) // 2 - 85
    ds = int(85 * door_open_progress)
    pygame.draw.line(world_surf, b_glow, (door_x, MIN_Y), (door_x + 85 - ds, MIN_Y), 5)
    pygame.draw.line(world_surf, b_glow, (door_x + 85 + ds, MIN_Y), (door_x + 170, MIN_Y), 5)

    for gc in ground_cracks: gc.draw(world_surf)
    for al in alarm_rings:
        fade = 1.0 - (al[2] / float(al[3]))
        ac = (int(24 + (al[4][0] - 24) * fade), int(18 + (al[4][1] - 18) * fade), int(14 + (al[4][2] - 14) * fade))
        pygame.draw.circle(world_surf, ac, (int(al[0]), int(al[1])), int(al[2]), 1)
    for mf in molten_footprints: mf.draw(world_surf)
    for fp in stained_footprints: fp.draw(world_surf)
    for dr in blood_drops: dr.draw(world_surf)
    for w in shockwaves: pygame.draw.circle(world_surf, w[4], (int(w[0]), int(w[1])), int(w[2]), 3)
    for d in dna_pickups: d.draw(world_surf)
    for nug in big_nuggets: nug.draw(world_surf)

    for ant in ants: ant.draw_shadow(world_surf)
    for ant in ants: ant.draw_legs(world_surf)
    for ant in sorted(ants, key=lambda a: a.y): ant.draw_body(world_surf)

    big_q = [(active_boss.y, active_boss)] if active_boss else []
    big_q.append((scorpion.segments[0].y, scorpion))
    big_q.sort(key=lambda item: item[0])
    for _, ent in big_q: ent.draw(world_surf)

    for pr in boss_projectiles:
        pygame.draw.circle(world_surf, (45, 255, 80), (int(pr[0]), int(pr[1])), 6)
    for p in particles:
        pygame.draw.circle(world_surf, p[6], (int(clamp_x(p[0])), int(clamp_y(p[1]))), max(1, int(3.5 * (p[4] / p[5]))))

def render_hud(is_night, day_blend, active_hill_count):
    global pause_btn_rect
    pygame.draw.rect(screen, (14, 11, 18), (0, 0, WIDTH, HUD_BAR_HEIGHT))
    pygame.draw.rect(screen, (22, 17, 26), (0, 0, WIDTH, HUD_ROW2_Y - 4))
    pygame.draw.line(screen, (52, 38, 36), (0, HUD_ROW2_Y - 4), (WIDTH, HUD_ROW2_Y - 4), 1)
    pygame.draw.line(screen, get_border_tuple(), (0, HUD_BAR_HEIGHT - 2), (WIDTH, HUD_BAR_HEIGHT - 2), 2)
    pygame.draw.line(screen, (25, 18, 22), (0, HUD_BAR_HEIGHT), (WIDTH, HUD_BAR_HEIGHT), 1)

    badge_txt = "MAGMA" if scorpion.is_magma else ("OD" if scorpion.is_overdrive else "EVO")
    badge_bg = (165, 68, 16) if scorpion.is_magma else ((145, 22, 38) if scorpion.is_overdrive else (54, 42, 62))
    badge_bd = (255, 215, 70) if scorpion.is_magma else ((255, 75, 95) if scorpion.is_overdrive else (168, 145, 182))
    bw, bh = font_badge.size(badge_txt)[0] + 14, int(20 * UI_S)
    pygame.draw.rect(screen, badge_bg, (HUD_PAD_X, HUD_ROW1_Y, bw, bh), border_radius=4)
    pygame.draw.rect(screen, badge_bd, (HUD_PAD_X, HUD_ROW1_Y, bw, bh), 1, border_radius=4)
    draw_text_shadow(screen, font_badge, badge_txt, (HUD_PAD_X + 7, HUD_ROW1_Y + (bh - font_badge.get_height()) // 2), (255, 255, 255))

    # Gumb PAUZE (desni rub 1. reda)
    pw_btn = max(28, int(30 * UI_S))
    px_btn = WIDTH - HUD_PAD_X - pw_btn
    pause_btn_rect = pygame.Rect(px_btn, HUD_ROW1_Y, pw_btn, bh)
    pygame.draw.rect(screen, (36, 28, 42), pause_btn_rect, border_radius=6)
    pygame.draw.rect(screen, (120, 102, 134), pause_btn_rect, 1, border_radius=6)
    bar_h_p = max(8, bh - 8)
    py_p = HUD_ROW1_Y + (bh - bar_h_p) // 2
    pygame.draw.rect(screen, (245, 240, 252), (px_btn + pw_btn // 2 - 5, py_p, 3, bar_h_p), border_radius=1)
    pygame.draw.rect(screen, (245, 240, 252), (px_btn + pw_btn // 2 + 2, py_p, 3, bar_h_p), border_radius=1)

    phase_name = "NOĆ" if is_night else ("DAN" if day_blend > 0.65 else "SUMRAK")
    cycle_col = (158, 206, 255) if is_night else ((255, 226, 98) if day_blend > 0.65 else (255, 152, 132))
    cp_w = font_badge.size(phase_name)[0] + 30
    cp_x = px_btn - 8 - cp_w
    pygame.draw.rect(screen, (22, 16, 26), (cp_x, HUD_ROW1_Y, cp_w, bh), border_radius=10)
    pygame.draw.rect(screen, (66, 52, 70), (cp_x, HUD_ROW1_Y, cp_w, bh), 1, border_radius=10)
    draw_cycle_icon(screen, cp_x + 11, HUD_ROW1_Y + bh // 2, max(5, int(6 * UI_S)), phase_name)
    draw_text_shadow(screen, font_badge, phase_name, (cp_x + 22, HUD_ROW1_Y + (bh - font_badge.get_height()) // 2), cycle_col)

    # Naslov je uvijek samo APEX TITAN (automatski prilagođen prostoru)
    title_x = HUD_PAD_X + bw + 9
    max_title_w = max(60, cp_x - title_x - 8)
    title_str = f"LVL {scorpion.evo_level} · APEX TITAN"
    ft = fit_font(title_str, max_title_w, font_title_size, min_size=12, bold=True)
    title_col = (255, 215, 85) if scorpion.is_magma else ((255, 110, 125) if scorpion.is_overdrive else (246, 244, 250))
    draw_text_shadow(screen, ft, title_str, (title_x, HUD_ROW1_Y + (bh - ft.get_height()) // 2), title_col)

    gap_col = max(10, int(14 * UI_S))
    col_w = (WIDTH - HUD_PAD_X * 2 - gap_col) // 2
    left_x, right_x = HUD_PAD_X, HUD_PAD_X + col_w + gap_col

    hp_pct = max(0.0, scorpion.hp / scorpion.max_hp)
    hp_low = hp_pct < 0.35 and (pygame.time.get_ticks() // 180) % 2 == 0
    draw_gloss_bar(screen, left_x, HUD_ROW2_Y, col_w, HUD_BAR_H, hp_pct, (38, 12, 16), (255, 78, 88) if hp_low else (225, 34, 58), (255, 92, 108) if hp_low else (142, 68, 82), (255, 130, 142), "HP", f"{int(scorpion.hp)}/{int(scorpion.max_hp)}")

    hung_pct = scorpion.hunger / scorpion.max_hunger
    st_txt = "UKOPAN" if scorpion.is_burrowed else ("HUNT" if scorpion.auto_hunting else ("OD" if scorpion.is_overdrive else "AKTIVAN"))
    draw_gloss_bar(screen, left_x, HUD_ROW3_Y, col_w, HUD_BAR_H, hung_pct, (34, 20, 10), (226, 98, 22) if scorpion.is_overdrive else (218, 152, 34), (148, 104, 58), (255, 208, 118), "GLAD", f"{int(hung_pct * 100)}% {st_txt}")

    heat_pct = min(1.0, scorpion.heat / scorpion.max_heat)
    draw_gloss_bar(screen, right_x, HUD_ROW2_Y, col_w, HUD_BAR_H, heat_pct, (34, 12, 8), (248, 198, 42) if scorpion.is_magma else (228, 78, 22), (255, 212, 88) if scorpion.is_magma else (152, 74, 48), (255, 232, 142), "MAGMA" if scorpion.is_magma else "HEAT", "MELTDOWN!" if scorpion.is_magma else f"{int(heat_pct * 100)}%")

    pygame.draw.rect(screen, (10, 28, 16), (right_x, HUD_ROW3_Y, col_w, HUD_BAR_H), border_radius=4)
    slams_avail = dna_collected // 15
    lbl_sw = max(54, int(60 * UI_S))
    sa_x, sa_w = right_x + lbl_sw, max(36, col_w - lbl_sw - max(40, int(44 * UI_S)))
    seg_w = max(4, (sa_w - 15) // 6)
    for si in range(6):
        sx_i, sy_i, sh_i = sa_x + si * (seg_w + 3), HUD_ROW3_Y + 4, HUD_BAR_H - 8
        if si < slams_avail:
            pygame.draw.rect(screen, (42, 238, 96), (sx_i, sy_i, seg_w, sh_i), border_radius=2)
            pygame.draw.rect(screen, (175, 255, 198), (sx_i + 1, sy_i + 1, max(1, seg_w - 2), max(1, sh_i // 3)), border_radius=1)
        elif si == slams_avail:
            pygame.draw.rect(screen, (20, 48, 28), (sx_i, sy_i, seg_w, sh_i), border_radius=2)
            pt = (dna_collected % 15) / 15.0
            if pt > 0.05:
                pygame.draw.rect(screen, (32, 152, 68), (sx_i, sy_i, max(2, int(seg_w * pt)), sh_i), border_radius=2)
        else:
            pygame.draw.rect(screen, (18, 36, 24), (sx_i, sy_i, seg_w, sh_i), border_radius=2)
    pygame.draw.rect(screen, (255, 62, 62) if scorpion.dna_fail_timer > 0 else (64, 158, 92), (right_x, HUD_ROW3_Y, col_w, HUD_BAR_H), 2 if scorpion.dna_fail_timer > 0 else 1, border_radius=4)
    tys = HUD_ROW3_Y + (HUD_BAR_H - font_label.get_height()) // 2
    draw_text_shadow(screen, font_label, "SLAM", (right_x + 7, tys), (255, 85, 85) if scorpion.dna_fail_timer > 0 else (188, 255, 204))
    draw_text_shadow(screen, font_value, f"{dna_collected}", (right_x + col_w - 7, tys), (110, 255, 148), align_right=True)

    if active_boss:
        bc = active_boss.spec["c_main"]
        pygame.draw.rect(screen, (34, 12, 18), (left_x, HUD_ROW4_Y, WIDTH - HUD_PAD_X * 2, HUD_ROW4_H), border_radius=4)
        pygame.draw.rect(screen, bc, (left_x, HUD_ROW4_Y, WIDTH - HUD_PAD_X * 2, HUD_ROW4_H), 1, border_radius=4)
        b_lbl = f"BOSS: {active_boss.spec['name']} (x{active_boss.growth_factor:.2f})" + (" · HRANI SE!" if active_boss.eat_timer > 0 else "")
        bhp_w = max(90, int(WIDTH * 0.28))
        fb = fit_font(b_lbl, max(80, WIDTH - HUD_PAD_X * 2 - bhp_w - 28), max(12, int(14 * UI_S)), min_size=10, bold=True)
        draw_text_shadow(screen, fb, b_lbl, (left_x + 8, HUD_ROW4_Y + (HUD_ROW4_H - fb.get_height()) // 2), bc)
        bhp_x, bhp_y, bhp_h = WIDTH - HUD_PAD_X - bhp_w - 8, HUD_ROW4_Y + 6, HUD_ROW4_H - 12
        pygame.draw.rect(screen, (18, 8, 12), (bhp_x, bhp_y, bhp_w, bhp_h), border_radius=3)
        br = max(0.0, active_boss.hp / float(active_boss.max_hp))
        if br > 0:
            pygame.draw.rect(screen, bc, (bhp_x + 1, bhp_y + 1, max(1, int((bhp_w - 2) * br)), bhp_h - 2), border_radius=2)
    else:
        pygame.draw.rect(screen, (20, 16, 24), (left_x, HUD_ROW4_Y, WIDTH - HUD_PAD_X * 2, HUD_ROW4_H), border_radius=4)
        pygame.draw.rect(screen, (52, 42, 54), (left_x, HUD_ROW4_Y, WIDTH - HUD_PAD_X * 2, HUD_ROW4_H), 1, border_radius=4)
        lw = draw_text_shadow(screen, font_label, f"MRAVINJACI {active_hill_count}/8", (left_x + 9, HUD_ROW4_Y + (HUD_ROW4_H - font_label.get_height()) // 2), (208, 198, 186))
        dsx, dy_d, dst = left_x + 22 + lw, HUD_ROW4_Y + HUD_ROW4_H // 2, max(16, int(21 * UI_S))
        for hi, hill in enumerate(anthills):
            dxh = dsx + hi * dst
            if hill.active:
                pygame.draw.circle(screen, hill.theme["dot"], (dxh, dy_d), 6)
                pygame.draw.circle(screen, (255, 255, 255), (dxh - 2, dy_d - 2), 1)
                if hill.needs_repair and (pygame.time.get_ticks() // 220) % 2 == 0:
                    pygame.draw.circle(screen, (255, 165, 55), (dxh, dy_d), 8, 1)
            else:
                pygame.draw.circle(screen, (42, 34, 44), (dxh, dy_d), 5)
                pygame.draw.circle(screen, hill.theme["dot"], (dxh, dy_d), 5, 1)
        if any(a.is_gold and a.is_visible() for a in ants):
            qc = (255, 224, 82) if (pygame.time.get_ticks() // 250) % 2 == 0 else (238, 186, 46)
            draw_text_shadow(screen, font_label, "★ KRALJICA", (WIDTH - HUD_PAD_X - 9, HUD_ROW4_Y + (HUD_ROW4_H - font_label.get_height()) // 2), qc, align_right=True)
        elif active_hill_count >= 8:
            draw_text_shadow(screen, font_label, "ZLATNO DOBA", (WIDTH - HUD_PAD_X - 9, HUD_ROW4_Y + (HUD_ROW4_H - font_label.get_height()) // 2), (242, 206, 92), align_right=True)
        else:
            draw_text_shadow(screen, font_value, f"MRAVI: {len(ants)}", (WIDTH - HUD_PAD_X - 9, HUD_ROW4_Y + (HUD_ROW4_H - font_value.get_height()) // 2), (176, 168, 182), align_right=True)


# ==================== GLAVNA PETLJA ====================
BACK_KEY = getattr(pygame, "K_AC_BACK", None)
running = True
menu_clock_sec = 0.0

while running:
    dt_sec = min(0.05, max(0.001, clock.tick(60) / 1000.0))
    dt60 = dt_sec * 60.0
    menu_clock_sec += dt_sec
    if save_toast_timer > 0.0:
        save_toast_timer = max(0.0, save_toast_timer - dt_sec)

    update_border_color(menu_clock_sec, active_boss if game_state in ("PLAYING", "PAUSED") else None, dt_sec)

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            if game_state in ("PLAYING", "PAUSED"):
                save_game(show_toast=False)
            running = False
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE or (BACK_KEY and event.key == BACK_KEY):
                if game_state == "PLAYING":
                    is_user_touching = False; game_state = "PAUSED"
                elif game_state == "PAUSED":
                    game_state = "PLAYING"
                elif game_state == "OPTIONS":
                    game_state = options_return_state
                elif game_state in ("INSTRUCTIONS", "GAME_OVER"):
                    game_state = "MENU"
        elif event.type == pygame.MOUSEBUTTONDOWN:
            if game_state == "PLAYING":
                if pause_btn_rect.collidepoint(event.pos):
                    is_user_touching = False
                    game_state = "PAUSED"
                else:
                    is_user_touching = True
                    scorpion.ambush_timer = 0
                    if scorpion.is_burrowed:
                        scorpion.unburrow()
                    now_ms = pygame.time.get_ticks()
                    if now_ms - last_click_time < DOUBLE_CLICK_THRESH:
                        scorpion.trigger_slam(ants)
                    last_click_time = now_ms
                    target_x, target_y = clamp_x(event.pos[0]), clamp_y(event.pos[1])
            else:
                for rect, act in active_buttons:
                    if rect.collidepoint(event.pos):
                        if not handle_ui_action(act):
                            running = False
                        break
        elif event.type == pygame.MOUSEMOTION:
            if game_state == "PLAYING" and is_user_touching:
                target_x, target_y = clamp_x(event.pos[0]), clamp_y(event.pos[1])
                scorpion.ambush_timer = 0
        elif event.type == pygame.MOUSEBUTTONUP:
            is_user_touching = False

    if not running:
        break

    day_blend = 0.5 + 0.5 * math.sin(play_time_ms * 0.00010)
    is_night, is_twilight = day_blend < 0.35, 0.35 <= day_blend <= 0.65
    active_hill_count = sum(1 for h in anthills if h.active)

    if game_state in ("MENU", "INSTRUCTIONS", "OPTIONS"):
        draw_pixel_menu_backdrop(dt_sec, menu_clock_sec)
        if game_state == "MENU":
            active_buttons = draw_main_menu()
        elif game_state == "INSTRUCTIONS":
            active_buttons = draw_instructions_screen()
        else:
            active_buttons = draw_options_screen()
        pygame.display.flip()
        continue

    if game_state == "PLAYING":
        play_time_ms += dt_sec * 1000.0
        autosave_timer += dt_sec
        if autosave_needed or autosave_timer >= 25.0:
            save_game(show_toast=False)
            autosave_timer = 0.0
            autosave_needed = False

        if queen_cooldown_sec > 0.0:
            queen_cooldown_sec = max(0.0, queen_cooldown_sec - dt_sec)

        if is_user_touching:
            mp = pygame.mouse.get_pos()
            target_x, target_y = clamp_x(mp[0]), clamp_y(mp[1])
            scorpion.ambush_timer = 0

        head = scorpion.segments[0]
        dna_pickups = [d for d in dna_pickups if d.update() and not (math.hypot(head.x - d.x, head.y - d.y) < 46 and ((dna_collected := min(100, dna_collected + 6)) or True) and (play_snd(snd_dna) or haptic(50, 150) or emit_particles(d.x, d.y, (40, 255, 90), count=16) or True))]

        next_nugget_timer -= dt_sec
        if next_nugget_timer <= 0.0 and len(big_nuggets) < 2 and any(not h.active or h.needs_repair for h in anthills):
            big_nuggets.append(BigNugget(random.uniform(MIN_X + 75, MAX_X - 75), random.uniform(MIN_Y + 75, MAX_Y - 75)))
            next_nugget_timer = random.uniform(11.0, 18.0)

        surv_nug = []
        for nug in big_nuggets:
            if math.hypot(head.x - nug.x, head.y - nug.y) < 42 and (is_user_touching or scorpion.auto_hunting) and not scorpion.is_burrowed:
                dna_collected = min(100, dna_collected + 8)
                play_snd(snd_dna); haptic(60, 170); emit_particles(nug.x, nug.y, (238, 192, 78), count=18)
                for ca in nug.carriers: ca.carrying_nugget = None
                continue
            if nug.update(ants): surv_nug.append(nug)
            else:
                for ca in nug.carriers: ca.carrying_nugget = None
        big_nuggets = surv_nug

        if boss_schedule_idx < len(boss_schedule) and scorpion.evo_level >= boss_schedule[boss_schedule_idx] and not active_boss:
            door_open_progress = 1.0; play_snd(snd_door)
            active_boss = CyberBossScorpion((MIN_X + MAX_X) // 2, MIN_Y - 50, species_idx=boss_schedule_idx)
            boss_schedule_idx += 1
        if door_open_progress > 0:
            door_open_progress = max(0.0, door_open_progress - 0.015)

        desired_ants = min(8, 6 + max(0, (active_hill_count - 4) // 2))
        while len(ants) < desired_ants:
            ants.append(Ant())

        should_hunt = scorpion.auto_hunting and scorpion.ambush_timer <= 0 and not scorpion.is_burrowed
        if not is_user_touching and not scorpion.is_feasting:
            if active_boss and active_boss.state == "active" and should_hunt:
                target_x, target_y = active_boss.x, active_boss.y
            elif should_hunt:
                va = [b for b in ants if b.is_visible()]
                if va:
                    ca = min(va, key=lambda b: math.hypot(head.x - b.x, head.y - b.y))
                    target_x, target_y = ca.x, ca.y
                else:
                    target_x, target_y = head.x, head.y
            else:
                target_x, target_y = head.x, head.y

        if active_boss:
            active_boss.update(head.x, head.y, ants, scorpion)
            if active_boss and math.hypot(head.x - active_boss.x, head.y - active_boss.y) < 52 * active_boss.scale and not scorpion.is_feasting and active_boss.state == "active" and scorpion.boss_hit_cooldown <= 0:
                active_boss.take_stinger_hit(damage=6 if scorpion.is_magma else 4)
                scorpion.boss_hit_cooldown = 34

        surv_proj = []
        for pr in boss_projectiles:
            pr[0] += pr[2]; pr[1] += pr[3]; pr[4] -= 1
            if math.hypot(head.x - pr[0], head.y - pr[1]) < 32:
                scorpion.take_damage(18.0, from_boss=True, killer_name=pr[5])
                scorpion.hunger = max(0.0, scorpion.hunger - 100.0)
                spill_blood(pr[0], pr[1], (45, 255, 80), count=8)
                continue
            if pr[4] > 0 and MIN_X < pr[0] < MAX_X and MIN_Y < pr[1] < MAX_Y:
                surv_proj.append(pr)
        boss_projectiles = surv_proj

        for ant in list(ants):
            ant.update(head.x, head.y, scorpion.is_burrowed, other_ants=ants, dt60=dt60, day_blend=day_blend)
            if ant.is_visible() and math.hypot(head.x - ant.x, head.y - ant.y) < 44 and not scorpion.is_feasting and (is_user_touching or scorpion.auto_hunting) and not scorpion.is_burrowed:
                if random.random() < 0.16 or ant.is_gold:
                    dna_pickups.append(DNAPickup(ant.x, ant.y))
                scorpion.trigger_feast(ant.x, ant.y, ant.blood_col, ant.is_gold)
                ant.respawn(is_night=is_night)

        scorpion.update(target_x, target_y, is_user_touching, ants, dt60)

        pheromone_trails = [f for f in pheromone_trails if (f.__setitem__(2, f[2] - 1) or f[2] > 0)]
        ground_cracks = [gc for gc in ground_cracks if gc.update()]
        alarm_rings = [al for al in alarm_rings if (al.__setitem__(2, al[2] + 4.5) or al[2] < al[3])]
        molten_footprints = [mf for mf in molten_footprints if mf.update()]
        stained_footprints = [fp for fp in stained_footprints if fp.update()]
        blood_drops = [dr for dr in blood_drops if dr.update()]
        shockwaves = [w for w in shockwaves if (w.__setitem__(2, w[2] + 5) or w[2] < w[3])]
        surv_p = []
        for p in particles:
            p[0] += p[2]; p[1] += p[3]; p[2] *= 0.90; p[3] *= 0.90; p[4] -= 1
            if p[4] > 0: surv_p.append(p)
        particles = surv_p[-75:]

    # Iscrtavanje svijeta (vidljivo i zamrznuto iza pauze / game overa)
    render_world(is_night, is_twilight, get_border_tuple(), get_border_glow_tuple())

    if game_state == "PLAYING" and screen_shake > 0.5:
        sm = min(screen_shake, 12)
        sx, sy = random.randint(-int(sm), int(sm)), random.randint(-int(sm), int(sm))
        screen_shake *= 0.85
    else:
        sx = sy = 0
        if game_state == "PLAYING":
            screen_shake = 0

    screen.fill((0, 0, 0))
    screen.blit(world_surf, (sx, sy))
    if flash_alpha > 0 and game_state == "PLAYING":
        flash_surf.fill(flash_color); flash_surf.set_alpha(int(flash_alpha)); screen.blit(flash_surf, (0, 0))
        flash_alpha = max(0, flash_alpha - 12)

    render_hud(is_night, day_blend, active_hill_count)

    if game_state == "PAUSED":
        active_buttons = draw_pause_popup()
    elif game_state == "GAME_OVER":
        active_buttons = draw_game_over_screen()
    else:
        active_buttons = []

    pygame.display.flip()

pygame.quit()
sys.exit()