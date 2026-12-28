[app]

# Podaci o igri
title = Apex Titan
package.name = apextitan
package.domain = org.apextitan

# Izvorni kod (tvoja igra je 100% proceduralna + opcionalni menu_bg.png)
source.dir = .
source.include_exts = py,png,jpg,json

# Verzija
version = 1.0

# Biblioteke koje tvoj main.py stvarno koristi (pygame + pyjnius za save i vibraciju)
requirements = python3,pygame,pyjnius

# Portret i puni ekran
orientation = portrait
fullscreen = 1

icon.filename = %(source.dir)s/icon.png
presplash.filename = %(source.dir)s/presplash.png
android.presplash_color = #14101c

# --- ANDROID POSTAVKE ---
# VIBRATE je obavezno da rade 3 razine vibracije (haptics) na mobitelu!
android.permissions = VIBRATE
android.api = 36
android.minapi = 24
android.ndk = 29
android.ndk_api = 24
android.accept_sdk_license = True
android.archs = arm64-v8a
android.allow_backup = True

# SDL2 bootstrap (omogućava Pygame + org.kivy.android.PythonActivity) i develop grana p4a
p4a.bootstrap = sdl2
p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
