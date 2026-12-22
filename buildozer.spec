[app]
title = ApexTitan
package.name = apextitan
package.domain = org.sterc222
source.dir = .
source.include_exts = py,png,jpg,jpeg,wav,ogg,mp3,ttf,txt,json
version = 1.0

requirements = python3==3.10.12,hostpython3==3.10.12,sdl2,sdl2_image,sdl2_mixer,sdl2_ttf,pyjnius==1.5.0,pygame

orientation = portrait
fullscreen = 1

android.permissions = VIBRATE
android.api = 33
android.minapi = 21
android.ndk = 25b
android.archs = arm64-v8a
android.accept_sdk_license = True
android.allow_backup = True
android.debug_artifact = apk

p4a.branch = master
p4a.bootstrap = sdl2

[buildozer]
log_level = 2
warn_on_root = 1
