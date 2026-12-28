[app]

# Osnovni podaci o aplikaciji (promijeni title i package.name ako želiš zasebnu aplikaciju na mobitelu)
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

# --- ANDROID POSTAVKE ---
android.permissions = INTERNET
android.api = 36
android.minapi = 24
android.ndk = 29
android.ndk_api = 24
android.accept_sdk_license = True
android.archs = arm64-v8a, armeabi-v7a
android.allow_backup = True

# Koristi develop granu gdje je popravljen pip/capture_logging bug
p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1