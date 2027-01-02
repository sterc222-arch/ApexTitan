[app]
title = Apex Titan
package.name = apextitan
package.domain = org.apextitan
version = 1.0

source.dir = .
source.include_exts = py,png,jpg,jpeg,webp
source.exclude_dirs = .git,.github,.buildozer,bin

# Igra ne treba numpy ni druge pakete; pyjnius je za vibraciju, kontroler i screenshot
requirements = python3,pygame,pyjnius

orientation = portrait
fullscreen = 1

# Ikona: icon.png mora biti pored main.py. Za splash sliku dodaj presplash.png i makni # ispod
icon.filename = %(source.dir)s/icon.png
#presplash.filename = %(source.dir)s/presplash.png
android.presplash_color = #1A1720

android.permissions = VIBRATE
android.api = 33
android.minapi = 24
android.ndk = 25b
android.ndk_api = 24
# Za starije 32-bitne mobitele dodaj: , armeabi-v7a
android.archs = arm64-v8a
android.accept_sdk_license = True
android.allow_backup = True

# Fiksirana verzija s Pythonom 3.10: pygame 2.1.0 iz ovog recepta ne kompajlira se na 3.11+
p4a.branch = v2023.09.16
p4a.bootstrap = sdl2

[buildozer]
log_level = 2
warn_on_root = 1
