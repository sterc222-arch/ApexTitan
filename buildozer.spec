[app]

# Osnovni podaci o aplikaciji (prilagodite po želji)
title = Moja Aplikacija
package.name = mojaaplikacija
package.domain = org.test

# Izvorni kod
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json,ttf

# Verzija
version = 0.1

# Potrebne biblioteke (dodajte svoje ako ih koristite, npr. requests, pillow...)
requirements = python3,kivy

# Orijentacija ekrana (portrait, landscape ili all)
orientation = portrait
fullscreen = 0

# --- ANDROID POSTAVKE (Ključno za rješavanje greške) ---
android.permissions = INTERNET
android.api = 33
android.minapi = 21
android.ndk = 25b
android.build_tools_version = 33.0.2
android.accept_sdk_license = True
android.archs = arm64-v8a, armeabi-v7a
android.allow_backup = True

[buildozer]
log_level = 2
warn_on_root = 1
