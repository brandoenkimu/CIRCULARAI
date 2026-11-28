# CircularAI mobile app (Flutter)

Same platform as the website: AI waste scan, recovery value, marketplace (list and map), pickups and
routes with live tracking, chat, M-Pesa payments and receipts, wallet, shop, firms directory, impact
certificate, surveys, help centre and support. It talks to the CircularAI Django server through
`/api/v1/` (see `../circularai/docs/API.md`).

Accounts: waste generators, collectors, recyclers/buyers and manufacturers.
Staff (admin, support, HR, analyst and so on) keep using the website.

---

## 1. Requirements

| Tool | Version | Notes |
| --- | --- | --- |
| Flutter | current stable | Bundles Dart. The app needs Dart 3.3.0 or newer. |
| Android Studio | latest stable | With the Android SDK, **Command-line Tools**, Platform-Tools and an emulator. |
| JDK | 17 or 21 | Use the one bundled with Android Studio (`...\Android Studio\jbr`). **Do not use JDK 22 or newer (e.g. 27):** Gradle and the Android plugin do not support it. |
| Python | 3.11 or 3.12 | For `tools/patch_platforms.py` and the backend. |
| Phone / emulator | Android 7 or newer | iOS builds need a Mac with Xcode. |

Windows only: turn on **Developer Mode** (`start ms-settings:developers`), or Flutter cannot link plugins.

Avoid spaces and OneDrive in the Flutter install path. Put Flutter in `C:\flutter` or `C:\src\flutter`.
If builds are slow or report locked files, copy this project out of OneDrive, for example to `C:\dev\circularai_app`.

---

## 2. One-time machine setup (Windows)

### 2.1 Add Flutter to PATH
1. Find the folder that contains `bin\flutter.bat`, for example `C:\flutter\bin`.
2. Start menu -> "Edit the system environment variables" -> **Environment Variables** -> under *User variables* select **Path** -> **Edit** -> **New** -> paste the `bin` path -> OK.
3. Close PowerShell completely and open a new window. Run `flutter doctor`.

For the current window only: `$env:Path += ";C:\flutter\bin"`.

### 2.2 Android toolchain
1. Open Android Studio -> **More Actions -> SDK Manager** (or *File -> Settings -> Languages & Frameworks -> Android SDK*).
2. **SDK Tools** tab: tick **Android SDK Command-line Tools (latest)**, **Platform-Tools** and **Build-Tools**. Untick *Hide Obsolete Packages* if you cannot see them. Apply.
3. Accept the licences (answer `y` each time):
   ```powershell
   flutter doctor --android-licenses
   ```
4. If doctor still says cmdline-tools are missing, point Flutter at the SDK folder shown in SDK Manager:
   ```powershell
   flutter config --android-sdk "C:\Users\<you>\AppData\Local\Android\Sdk"
   ```
5. Also install the **NDK**: on the same SDK Tools tab tick **Show Package Details**, expand **NDK (Side by side)** and tick **28.2.13676358** (or the version the build asks for), plus **CMake** if listed. Apply. Flutter's automatic NDK download fails with the new Android CLI (`Package ndk not found`), so install it by hand.
6. Run `flutter doctor`. The Android line must be green. The **Visual Studio** warning only affects Windows desktop apps and can be ignored.

### 2.3 Java
Check with `java -version`. If it is missing or newer than 21, point Flutter at Android Studio's JDK:
```powershell
flutter config --jdk-dir "C:\Program Files\Android\Android Studio\jbr"
```
Optional: add `C:\Program Files\Android\Android Studio\jbr\bin` to PATH so `java` and `keytool` work anywhere.

### 2.4 Network
Gradle downloads itself and libraries from `github.com`, `services.gradle.org`, `dl.google.com` and `repo.maven.apache.org`.
If you see `UnknownHostException` or `getaddrinfo failed`, your DNS or network blocks them:
* test with `nslookup github.com`;
* set DNS to `8.8.8.8` and `1.1.1.1` (Settings -> Network -> your connection -> DNS server assignment -> Manual), then `ipconfig /flushdns`;
* turn off VPN or proxy, or try a phone hotspot.

### 2.5 Emulator
Android Studio -> **Device Manager -> Create device**: choose **Pixel 8** (or Pixel 7; Pixel 6a on a low-RAM PC), a system image with **API 34 or 35** (Google APIs or Google Play, x86_64). Avoid Pixel Fold, Tablet, Wear and TV. A very new image (for example API 37) works but is the first suspect if you get odd SDK errors; API 34 or 35 is the safe choice.
If the emulator will not start, enable virtualization (Intel VT-x / AMD-V) in the BIOS and the Windows feature **Windows Hypervisor Platform**.

---

## 3. Set up this project

Put this folder next to the backend:

```
circular/
|-- circularai/        Django backend
`-- circularai_app/    this app
```

In this folder:

```powershell
flutter create --org com.circularai --project-name circularai_app .
python tools/patch_platforms.py      # adds internet, camera, location and notification permissions
flutter pub get
flutter analyze                       # lists any compile errors
dart run flutter_launcher_icons      # app icon from assets/icon.png
```

* `flutter create .` keeps the `lib/` and `pubspec.yaml` already here.
* The **package name** it creates is `<org>.circularai_app`. Without `--org` it is `com.example.circularai_app`. Use exactly the same name when you add the Android app in Firebase.
* The code was written without a Flutter compiler, so expect a few small type or lint errors the first time. Paste the `flutter analyze` output to get them fixed.
* `flutter analyze` may list about 40 **info** notices: `package:flutter/material.dart` deprecated, `withOpacity` deprecated, `value` deprecated on dropdowns. They are only hints; the app builds and runs. Only errors block a build.
* Geolocator is pinned to `^12.0.0`, which uses `desiredAccuracy:` (the newer `locationSettings:` option does not exist in that version).

---

## 4. Start the server

### Live site (Vercel): no local server needed
Use `--dart-define=API_BASE=https://your-app.vercel.app` when running (section 5). **You do not have to start Django on your computer.** Check that the home page of the site opens in a browser first.

The live site needs: the Supabase variables (photos), the `DB_*` variables, migrations applied (`python manage.py migrate` with your `.env` pointing at Supabase) and a registered, active model (`python manage.py import_model ml_models/v9 --activate`, with the model folder committed and pushed). See `../circularai/docs/VERCEL.md`.

### Local server (only if you want to test without Vercel)
In `circularai/.env` allow the emulator and your computer's address (find it with `ipconfig`):

```
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,10.0.2.2,192.168.1.50
```

Start Django on all interfaces (not only 127.0.0.1):

```powershell
python manage.py runserver 0.0.0.0:8000
```

---

## 5. Run the app

Start the emulator (or plug in a phone with **USB debugging** on), check `flutter devices`, then:

```powershell
flutter run                                                        # emulator -> http://10.0.2.2:8000
flutter run --dart-define=API_BASE=http://192.168.1.50:8000        # real phone on the same Wi-Fi
flutter run --dart-define=API_BASE=https://your-app.vercel.app     # live site
```

Pick the Android device when asked (not Windows, Chrome or Edge), or name it: `flutter run -d emulator-5554 --dart-define=API_BASE=...` (`flutter devices` lists the id).

The first build downloads Gradle, the Android libraries and the NDK and can take 10 to 20 minutes. Later builds take a minute or two.

For a detailed log, add `-v` and keep a copy:

```powershell
flutter run -v -d emulator-5554 --dart-define=API_BASE=https://your-app.vercel.app 2>&1 | Tee-Object -FilePath run-log.txt
```

The cause of a failure is usually after the lines `FAILURE`, `What went wrong` or `Error`. While the app runs: `r` hot reload, `R` restart, `q` quit. You can also change the server inside the app: sign-in screen -> **Server**, or More -> Settings.

Demo accounts (after `python manage.py seed_demo`, password `demo1234`):
`amina@circularai.app` (generator), `kevin@circularai.app` (collector), `greenloop@circularai.app` (buyer).

---

## 5b. Look and feel, icon and staff sign-in

**Themes.** More -> Appearance (also in Settings): 7 backgrounds (Navy, Midnight, Emerald, Purple, Crimson, Carbon, White) and 8 accent colours, the same set as the website. The choice is saved on the phone.

**App icon.** The icon is `assets/icon.png` (with `assets/icon_fg.png` for Android's adaptive icon). After `flutter pub get` run once:

```powershell
dart run flutter_launcher_icons
```

then rebuild (`flutter run`). Uninstall the old app from the emulator first if the icon does not change.

**Photos.** The welcome carousel and home banners use `assets/photos/` (the same waste photos as the website).

**Staff sign-in.** Landing screen -> Staff (or Sign in -> Staff sign in). Enter work email and password, then the 6-digit code that is emailed. The email must work on the server (Gmail SMTP variables in Vercel). In developer mode (`SHOW_DEMO_LOGINS=True`) the code is shown on screen. A staff session lasts 12 hours. What a staff member sees depends on their role: admin (everything), HR (people, attendance, payroll, jobs, applications), support (tickets, disputes), analyst (analytics, warehouse, mining, model evaluation, surveys), developer and maintenance (errors, health). Every staff screen needs the matching backend update (`apps/api/views_staff.py`), so deploy the backend first.

## 6. Firebase push notifications (optional but recommended)

The app uses Firebase **only for push (FCM)**. Do **not** create a Firestore or Realtime Database: all data lives in your Django server and Supabase Postgres.

1. Go to <https://console.firebase.google.com> -> **Add project** (Analytics can stay off).
2. Click the **Android** icon and enter the package name from section 3 (for example `com.circularai.circularai_app`). Choose **Kotlin DSL (build.gradle.kts)** if asked; the project uses `.kts` Gradle files.
3. In the app folder run:
   ```powershell
   dart pub global activate flutterfire_cli
   flutterfire configure
   ```
   (You may first need `npm install -g firebase-tools` and `firebase login`.) Select your project and **Android**. It replaces `lib/firebase_options.dart`, writes `android\app\google-services.json` and edits the Gradle files for you.
   If you add the file by hand instead, put it at `android\app\google-services.json`, add `id("com.google.gms.google-services") version "4.4.2" apply false` to the `plugins { }` block in `android\settings.gradle.kts`, and `id("com.google.gms.google-services")` to the `plugins { }` block in `android\app\build.gradle.kts`.
4. **Server key:** Firebase console -> gear icon -> **Project settings -> Service accounts -> Generate new private key**. Paste the **whole JSON file** (from `{` to `}`, no extra quotes) as the value of `FCM_SERVICE_ACCOUNT` in the Vercel environment variables (or `.env` locally), then redeploy. Delete the downloaded file afterwards and never commit it. Add `*-firebase-adminsdk-*.json` to `.gitignore`.
5. Test: sign in on the phone, allow notifications, then trigger an event (a new order or message). Vercel function logs show FCM errors if the paste was wrong.

Without these steps the app still works; alerts then show only in the Notifications screen and as red badges.

### 6.1 SHA-256 fingerprint (optional)
Push notifications do **not** need it. You need it only if you later add Google Sign-In or phone sign-in. To get the debug fingerprint:

```powershell
# create the debug keystore if it does not exist yet (the first build also creates it)
mkdir $env:USERPROFILE\.android
& "C:\Program Files\Android\Android Studio\jbr\bin\keytool.exe" -genkey -v -keystore "$env:USERPROFILE\.android\debug.keystore" -alias androiddebugkey -storepass android -keypass android -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=Android Debug,O=Android,C=US"

# show the fingerprints
& "C:\Program Files\Android\Android Studio\jbr\bin\keytool.exe" -list -v -keystore "$env:USERPROFILE\.android\debug.keystore" -alias androiddebugkey -storepass android -keypass android
```

Copy the `SHA256:` value into Firebase -> Project settings -> **Your apps -> Add fingerprint**. A release build uses a different keystore with its own fingerprint.
`cd android; .\gradlew signingReport` shows the same values once Gradle can download itself.

---

## 7. Photos that survive on Vercel (backend setting)

Vercel's disk is temporary. In Supabase create a **public** Storage bucket named `circularai`, then set `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` (service_role key, server only) and `SUPABASE_BUCKET` in Vercel and redeploy. See `../circularai/docs/VERCEL.md`. The bucket is public with random file names, so anyone with a link can view a photo.

---

## 8. Maps

OpenStreetMap tiles are used in the marketplace map, listing detail, firm directory (with service radius), collector route (road line from OSRM) and live pickup tracking. Listing pins are approximate for everyone except the owner. Collectors share their position every 30 seconds while the **Route** tab is open and they are on duty; nothing is sent in the background.

---

## 9. Build a release

```powershell
flutter build apk --release          # build/app/outputs/flutter-apk/app-release.apk
flutter build appbundle --release    # for Google Play
```

For release use an **https** server. In `android/app/src/main/AndroidManifest.xml` remove `android:usesCleartextTraffic="true"` once you no longer test over plain http. Sign release builds with your own keystore (never commit it).

---

## 10. How it is built

| Folder | What |
| --- | --- |
| `lib/core` | API client (bearer token), session and secure storage, theme, formatting, GPS, OSRM road lines, push |
| `lib/widgets` | shared widgets: logo, buttons, loader with retry and pull-to-refresh, map, avatar |
| `lib/screens` | auth, home shell (tabs by role), dashboard, scan, market, orders and M-Pesa, pickups and route, chat, firms, extras (reviews, receipts, impact, survey, help, tracking), more |

* The sign-in token is kept in the phone's secure storage (Keystore / Keychain). The server stores only a hash.
* A token expires after 90 days or when you change your password on another device.
* Chat, pickup tracking and payment status use short polling (every few seconds while a screen is open). This also works on Vercel, which has no WebSockets.
* Dark and light themes use the website's palette; the logo is the same SVG as the website.

---

## 11. Troubleshooting

| Problem | Fix |
| --- | --- |
| `flutter` not recognised | Add `...\flutter\bin` to PATH and open a new PowerShell (2.1). |
| `cmdline-tools component is missing` | SDK Manager -> SDK Tools -> Command-line Tools (2.2). |
| `Building with plugins requires symlink support` | Turn on Windows Developer Mode. |
| `UnknownHostException` / `getaddrinfo failed` | DNS or network problem (2.4). |
| `keytool` / `java` not recognised | Use the full path under `Android Studio\jbr\bin`, or add it to PATH (2.3). |
| `Android sdkmanager did not install NDK ...` / `Package ndk not found` | Install the NDK by hand: SDK Manager > SDK Tools > Show Package Details > NDK (Side by side) (2.2). |
| `The named parameter 'locationSettings' isn't defined` | Use `desiredAccuracy:` with Geolocator 12 (already done in this project). |
| Photo scan fails with `Read-only file system` on the live site | Set `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` and `SUPABASE_BUCKET` in Vercel and redeploy (section 7). |
| `No trained model is active` on the live site | Run `python manage.py import_model ml_models/v9 --activate` against the live database and push the model folder. |
| Build fails on a new JDK | Use JDK 17 or 21 (2.3). |
| Slow builds or locked files | Move the project out of OneDrive (section 1). |
| App cannot reach the server | Check `API_BASE`, that the site opens in a browser, and `DJANGO_ALLOWED_HOSTS` for a local server. |
| Visual Studio warning in `flutter doctor` | Ignore it; it is only for Windows desktop apps. |

---

## 12. Known limits

* The code was written without a Flutter compiler. Run `flutter analyze` first and fix what it reports.
* Staff roles use the website only.
* Live position sharing stops when the Route tab is closed (no background location).
* Chat and payment status use polling because Vercel has no WebSockets.
* Photos are served from a public Supabase bucket with random file names.
