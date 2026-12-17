# themetest — Πλάνο υλοποίησης (αναθεώρηση 2, μετά από native και claudeflow review)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ένα χειροκίνητο dev εργαλείο (`themetest`) που ελέγχει τη γεωμετρία των κουμπιών παραθύρου σε όλα τα είδη εφαρμογών και θεμάτων, βρίσκει μόνο του τι επηρέασε μια αλλαγή, και στη συνέχεια η διόρθωση των browsers/Electron σε GTK4 με αυτό ως δίχτυ.

**Architecture:** Python πακέτο `tt/`: απομονωμένο περιβάλλον (ψεύτικο HOME, ιδιωτικά XDG_*, ιδιωτικό runtime dir, παραγόμενο dconf), headless gnome-shell με δικό μας μικρό shell extension (λίστα/focus/θέση παραθύρων, screenshot), ανιχνευτής κουμπιών μέσα στο ορθογώνιο του παραθύρου που δίνει το shell, GTK probe (υπολογισμένες CSS τιμές + μοντέλο του Chromium) στο ίδιο απομονωμένο περιβάλλον, compile θεμάτων από καρφωμένες πηγές, κανόνες/baselines, επιλογή, αναφορά. CLI `themetest`.

**Tech Stack:** Python 3.14, PyGObject (Gtk 4.0 + Adw 1, και Gtk 3.0, σε ξεχωριστές διεργασίες), Pillow 13, pytest 9, sassc, gnome-shell 51 `--headless`, GJS (το shell extension), `systemd-run --user --scope`, Xwayland μόνο για X11 frames.

**Spec:** `/mnt/SSD/packaging/generic_gtk_fixes/tests/DESIGN.md`

## Global Constraints

- Τοποθεσία: `/mnt/SSD/packaging/generic_gtk_fixes/tests/`. Δεν μπαίνει σε PKGBUILD, δεν τρέχει αυτόματα, δεν το αντιγράφει το `relic-gtk-fixes/sync.sh`. Cache/screenshots/runs: `~/.cache/themetest/` (όχι στο sync). Ο φάκελος δεν είναι git repo: δεν υπάρχουν commits· πριν από κάθε αλλαγή σε υπάρχον αρχείο fixes, αντίγραφο στο `generic_gtk_fixes/backup/<file>.pre-<topic>-YYYYMMDD`.
- **Απομόνωση (αντι-στόχος: ποτέ αλλαγή στην πραγματική συνεδρία).** Κάθε συνεδρία και κάθε probe τρέχει με:
  - περιβάλλον από whitelist: `PATH`, `LANG`, `LC_*`, `USER`, `LOGNAME`, `SHELL`· όλα τα άλλα (ιδίως `DISPLAY`, `WAYLAND_DISPLAY`, `XAUTHORITY`, `DBUS_SESSION_BUS_ADDRESS`, `XDG_SESSION_*`, `XDG_CURRENT_DESKTOP`, `GTK_*`, `GDK_*`, `ELECTRON_*`, `SSH_AUTH_SOCK`, `GNOME_KEYRING_*`) αφαιρούνται.
  - `HOME=<run>/home` (ψεύτικο, με symlinks μόνο σε `~/.local/share/fonts`, `~/.fonts`, `~/.local/share/icons`, `~/.icons`, `~/.themes` αν υπάρχουν), `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_STATE_HOME`, `XDG_CACHE_HOME` κάτω από το `<run>/home`, `XDG_RUNTIME_DIR=<run>/runtime` (0700), `TMPDIR=<run>/tmp`.
  - μέσα σε `systemd-run --user --scope --unit=themetest-<id> -p MemoryMax=6G` (GPD: 3G)· στο τέλος (και σε exception/Ctrl-C) `systemctl --user stop themetest-<id>.scope`. Στην εκκίνηση του εργαλείου: σταματούν παλιά `themetest-*.scope`.
  - `dbus-run-session` μέσα στο scope.
- **Παραγόμενο dconf (όχι αντίγραφο του πραγματικού)**, με `dconf load` μέσα στο ιδιωτικό bus πριν ξεκινήσει το shell: `org.gnome.desktop.interface` {gtk-theme=`tt-<theme>`, icon-theme `Tela-circle-dracula-dark`, cursor-theme, font-name `Inter Variable 11`, text-scaling-factor 1.0, scaling-factor 0, color-scheme `prefer-dark` για Dark θέματα αλλιώς `default`, enable-animations false, font-hinting `slight`, font-antialiasing `grayscale`, font-rgba-order `rgb`}, `org.gnome.desktop.wm.preferences button-layout`, `org.gnome.desktop.background` {picture-uri '', picture-uri-dark '', picture-options 'none', color-shading-type 'solid', primary-color '#ff00ff'}, `org.gnome.desktop.notifications show-banners false`, `org.gnome.shell` {enabled-extensions ['themetest-helper@local'], disable-user-extensions false, disable-extension-version-validation true, welcome-dialog-last-shown-version '999'}. Οι τιμές γράφονται στο `env` κάθε αποτελέσματος. Το icon theme και ο cursor διαβάζονται μία φορά από την πραγματική συνεδρία (`~/.config/gtk-4.0/settings.ini`, read-only).
- **`settings.ini` παράγεται** (gtk-3.0 και gtk-4.0) με τις ίδιες τιμές· `gtk-theme-name=tt-<theme>`.
- **Φόρτωση θέματος όπως η εγκατάσταση:** κάθε `ThemeRef` εγκαθίσταται στο `<run>/share/themes/tt-<theme>/{gtk-3.0,gtk-4.0}` (με assets), `XDG_DATA_DIRS=<run>/share:/usr/local/share:/usr/share`, και `~/.config/gtk-4.0/{gtk.css,gtk-dark.css,assets}` symlinks προς εκεί (όπως κάνουν τα θέματά μας). Το ίδιο για τα probes.
- Headless: `gnome-shell --headless --wayland --no-x11 --virtual-monitor 1400x900`· για X11 frames ξεχωριστή συνεδρία χωρίς `--no-x11`.
- **Δικό μας shell extension** `themetest-helper@local` (εγκαθίσταται στο ιδιωτικό `XDG_DATA_HOME/gnome-shell/extensions/`, το μόνο ενεργό): στην εκκίνηση `Main.overview.hide()`· εκθέτει στο ιδιωτικό bus `org.themetest.Helper` στο `/org/themetest/Helper` με: `Ready() -> b`, `Windows() -> s` (JSON: `[{id, wm_class, pid, title, focus, rect:[x,y,w,h], frame_type}]`), `Activate(id: u)`, `Place(id: u, x: i, y: i, w: i, h: i)` (unmaximize + move_resize_frame), `Screenshot(path: s) -> b` (`Shell.Screenshot` εσωτερικά — χωρίς allowlist), `X11Display() -> s` (το `DISPLAY` του Xwayland του shell, κενό αν δεν υπάρχει).
- Browsers: `--user-data-dir=<run>/profile-<app> --password-store=basic --no-first-run --no-default-browser-check --disable-background-networking --gtk-version=<4|3> --ozone-platform=wayland` και `<profile>/Default/Preferences` = `{"extensions":{"theme":{"id":"","system_theme":1}}}`. **Τα πραγματικά `*-flags.conf` δεν αντιγράφονται** (φέρνουν GPU flags ανά μηχάνημα, π.χ. `--render-node-override`): τα flags που αλλάζουν τη γεωμετρία δίνονται ρητά. Electron: `--password-store=basic --gtk-version=<4|3> --ozone-platform=wayland`.
- Μετά το launch ελέγχεται το `/proc/<pid>/cmdline` ότι το τελευταίο `--gtk-version` είναι το ζητούμενο· αλλιώς `unmeasured` με reason.
- **Κανόνες:** `close-gap`: side = top − 1 (ακριβώς)· `spacing`: τα βήματα κέντρο-προς-κέντρο των κουμπιών διαφέρουν ≤ 1px· `match-native` (browser*, electron*): για κάθε i `abs(pitch_i − nautilus.pitch_i) ≤ 1` και `abs(size − nautilus.size) ≤ 1` (ανά διάσταση), Nautilus του ίδιου θέματος, ίδιο view, ίδια εκτέλεση· αν ο Nautilus είναι unmeasured, το αποτέλεσμα είναι `?`.
- «Δεν βρέθηκαν κουμπιά» = `unmeasured`, ποτέ pass. Κενό screenshot ή μη σταθερό header → μία επανάληψη, μετά `unmeasured`.
- Baselines αλλάζουν μόνο με `themetest accept`, που αρνείται `unmeasured` και αποτυχίες κανόνων χωρίς `--force`.
- Dev αρχεία fixes: `generic_gtk_fixes/fixes-{3,4}.0.scss` + τα αρχεία του πακέτου (ρητά από τον `source` πίνακα του PKGBUILD, ποτέ `(Copy)`/`.sync-conflict-*`)· relic: `generic_gtk_fixes/` + `relic/fixes/`. Ποτέ το `relic/relic-gtk-fixes/` (μόνο έλεγχος ότι είναι συγχρονισμένο).
- Python modules με ονόματα που δεν σκιάζουν stdlib (όχι `select.py`, `inspect.py`, `types.py`)· τα scripts που τρέχουν σε υπο-διεργασίες: `python3 -I -m tt.<module>` με `cwd=tests/`.
- Κώδικας και σχόλια στα αγγλικά, στο ύφος του `tools/gtk-theme-check.py`. Πρωτότυπα με όλα τα σημερινά gotchas: `tests/proto/`. Screenshots της 2026-10-22: `tests/unit/fixtures/raw/`.

## Review Focus

- Η εφαρμογή ανοίγει δεύτερο παράθυρο (first-run, welcome, keyring prompt) ή αργεί: το εργαλείο διαλέγει το παράθυρο της εφαρμογής από το `Windows()` (pid/wm_class), το κάνει `Activate` και επιβεβαιώνει `focus: true` πριν από κάθε «active» screenshot (Task 2).
- Θέμα με επίπεδα glyphs ή πολύ αχνά κουμπιά σε backdrop: ο ανιχνευτής δίνει `unmeasured`, όχι νούμερα από tab icons/«▾» (Task 1, με test πάνω σε όλα τα `fam-before` screenshots).
- Διάταξη δεξιά: τα κουμπιά βρίσκονται διαφορικά (ίδιο παράθυρο, αριστερά vs δεξιά διάταξη: ό,τι μετακινήθηκε είναι τα κουμπιά), ώστε το appmenu/μενού της εφαρμογής να μη μπερδεύεται (Task 3).
- Παράλληλες συνεδρίες (`--jobs 3`): μοναδικά run dirs, scopes, displays· καμία κοινή κατάσταση· διαρροή διεργασιών μετά το τέλος = fail του test (Task 2, Task 7).
- Εφαρμογή που αλλάζει μόνη της (update) ή θέμα που άλλαξε σε σημείο που δεν «βλέπει» το probe: το auto mode προειδοποιεί «CSS changed, not probed» και τρέχει τα primary όλων των kinds του θέματος (Task 7).

---

### Task 1: Ανιχνευτής κουμπιών (`tt/detect.py`)

**Files:**
- Create: `tests/tt/__init__.py`, `tests/tt/detect.py`, `tests/pytest.ini` (markers `slow`, `session`· default `-m "not slow"`), `tests/unit/conftest.py` (fixture `load(name)`), `tests/unit/test_detect.py`
- Create: `tests/unit/fixtures/*.png` + `tests/unit/fixtures/expected.json`

**Interfaces:**
- Produces:
  - `@dataclass Measurement: status: str  # 'measured'|'unmeasured'; reason: str; buttons: list[tuple[int,int,int,int]]  # x0,y0,x1,y1 σχετικά με το window rect; side: int; top: int; size: tuple[int,int]  # του εξωτερικού κουμπιού; pitches: list[int]  # κέντρο-προς-κέντρο; gaps: list[int]  # άκρη-προς-άκρη, μόνο για αναφορά`
  - `measure(img: PIL.Image, rect: tuple[int,int,int,int], corner: str, n: int) -> Measurement` — `rect` = frame rect από το shell (Task 2)· ψάχνει μόνο μέσα στο rect, στα πρώτα 160px από τη γωνία και στα πρώτα 70px από πάνω.
  - `buttons_by_diff(img_left: Image, img_right: Image, rect, n: int) -> tuple[list, list]` — blobs του header που μετακινήθηκαν μεταξύ των δύο διατάξεων (για τον έλεγχο του Task 3).
  - `window_rect_from_pixels(img) -> tuple | None` — μόνο για τα fixtures (bounding box της μεγαλύτερης συνεκτικής μη-magenta περιοχής πάνω από το panel· magenta/σκιά: `g < 24 and abs(r-b) < 24 and r > 110`).
- Αλγόριθμος σειράς: blobs (4-connected, μακριά από το κυρίαρχο χρώμα του header κατά > 60 στο άθροισμα RGB, ≥ 12 px)· υποψήφια σειρά = n blobs που επικαλύπτονται κάθετα, με πλάτος < 40 και ύψος < 40, το καθένα ≥ 5px σε μία τουλάχιστον διάσταση· διαλέγεται η σειρά πιο κοντά στη γωνία. Το spacing **δεν** χρησιμοποιείται για να απορριφθεί σειρά (αλλιώς μια παλινδρόμηση spacing γίνεται `?`).

- [ ] **Step 1: Fixtures.** Από τα `tests/unit/fixtures/raw/` αντίγραψε (ολόκληρα screenshots): `circles-nautilus.png` (`before/nautilus.png`, Catppuccin-Rosewater), `circles-chromium.png` (`before/chromium.png`), και για **κάθε** αρχείο του `raw/fam-before/<theme>/{nautilus,chromium}.png` γράψε στο `expected.json` τις τιμές side/top/size/pitches που διαβάζεις με το χέρι από crop ×8 (ή `null` όπου τα κουμπιά δεν είναι αναγνωρίσιμα ούτε με το μάτι, με λόγο). Το `before/bitwarden.png` είναι **ανενεργό** παράθυρο (γκρι κύκλοι): fixture `backdrop-bitwarden.png`, με σχόλιο ότι τεκμηριώνει την κατάσταση πριν από τη διόρθωση.
- [ ] **Step 2: Tests.**

```python
def test_circles_native(load):          # Catppuccin-Rosewater, Nautilus
    img = load('circles-nautilus.png'); m = measure(img, window_rect_from_pixels(img), 'left', 3)
    assert (m.side, m.top, m.size, m.gaps) == (14, 15, (16, 16), [6, 6])
    assert m.pitches == [22, 22]

def test_circles_chromium(load):        # Chromium --gtk-version=4, σημερινό λάθος
    ...  # (20, 12, (16, 16), [5, 5]), pitches [21, 21]

@pytest.mark.parametrize('case', EXPECTED)     # όλα τα fam-before με μη-null τιμές
def test_family_screenshots(load, case): ...    # ίδια side/top/size/pitches

@pytest.mark.parametrize('case', EXPECTED_NULL)
def test_unrecognisable_is_unmeasured(load, case): assert m.status == 'unmeasured'

def test_backdrop_grey_circles(load): ...       # measured, side 15 top 15
def test_no_buttons_is_unmeasured(): ...        # magenta + σκούρο ορθογώνιο χωρίς κουμπιά
def test_uneven_spacing_is_measured_not_rejected(): ...  # συνθετική εικόνα με pitches [22, 30] → measured
```

- [ ] **Step 3:** `cd tests && python3 -m pytest unit/test_detect.py -v` → FAIL (`ModuleNotFoundError`).
- [ ] **Step 4:** Υλοποίηση (βάση: `tests/proto/measure.py`).
- [ ] **Step 5:** PASS. Τύπωσε πίνακα measured/unmeasured για όλα τα fam-before· τα `null` του `expected.json` είναι η μόνη αποδεκτή λίστα unmeasured.

### Task 2: Απομονωμένο περιβάλλον και headless συνεδρία (`tt/env.py`, `tt/theme.py`, `tt/session.py`, extension)

**Files:**
- Create: `tests/tt/env.py`, `tests/tt/theme.py`, `tests/tt/session.py`, `tests/tt/_inner.py`, `tests/tt/_helper_window.py`, `tests/extension/themetest-helper@local/{metadata.json,extension.js}`
- Test: `tests/unit/test_env.py` (γρήγορα), `tests/unit/test_session.py` (`slow`, `session`)

**Interfaces:**
- Produces:
  - `theme.py`: `@dataclass ThemeRef: name: str; gtk3_dir: Path | None; gtk4_dir: Path | None; origin: str  # 'installed'|'build'|'pkg'` με `ThemeRef.installed(name)`, `ThemeRef.from_dir(path, name)` (π.χ. `pkg/<pkgname>/usr/share/themes/<name>`), `ThemeRef.from_build(name, outdir)`.
  - `env.py`: `class RunDir` (context manager: δημιουργεί `<cache>/runs/<ts>-<id>/{home,runtime,tmp,share}`, το ψεύτικο HOME, το `settings.ini`, το dconf keyfile, εγκαθιστά το θέμα ως `tt-<name>`, το extension)· `RunDir.env(extra: dict | None) -> dict` (whitelist + XDG)· `RunDir.dconf_keyfile() -> str`· `Settings` dataclass με τις σταθερές τιμές των Global Constraints, `Settings.as_env_record() -> dict`.
  - `session.py`: `class Session` (context manager) `Session(theme: ThemeRef, x11: bool = False, layout: str = 'left')`:
    - `__enter__`: `systemd-run --user --scope` → `dbus-run-session` → `python3 -I -m tt._inner` (κρατά το shell, μιλά με το extension)· περιμένει `Ready()` (poll 0.2 s, max 30 s).
    - `launch(app: 'AppSpec') -> 'AppWindow'` — ξεκινά την εφαρμογή με `RunDir.env(app.env | {'WAYLAND_DISPLAY': …})` (ή `DISPLAY` από `X11Display()` αν `app.x11`), cwd = `<run>/tmp/work` (άδειο), περιμένει `app.wait` s, μετά διαλέγει το παράθυρο της εφαρμογής από `Windows()` (pid του δέντρου διεργασιών ή `app.wm_class`), `Place(id, 40, 40, 1100, 760)`, `Activate`, και περιμένει μέχρι το crop του header (πάνω 70px του rect) να είναι ίδιο σε 3 διαδοχικά screenshots (0.5 s), max `app.settle` s.
    - `shot(win: AppWindow, path: Path) -> tuple[Image, rect]`
    - `set_layout(side: str)` — `gsettings set … button-layout`, μετά ξανά «σταθερό header».
    - `backdrop(on: bool)` — ανοίγει/κλείνει το `_helper_window.py` (GTK4, 200×100), `Place` στο (1180, 600), `Activate` αυτό· μετά επιβεβαιώνει ότι το παράθυρο της εφαρμογής έχει `focus: false` (on) ή `true` (off, με `Activate` της εφαρμογής).
    - `assert_focus(win, expected: bool)` — από `Windows()`· αλλιώς `StateError`.
  - Επικοινωνία host ↔ `_inner`: Unix socket στο `<run>/runtime/tt.sock`, μία JSON εντολή ανά γραμμή, απάντηση JSON.

- [ ] **Step 1: Γρήγορα tests (`test_env.py`):** `test_env_whitelist` (κανένα `DISPLAY`/`WAYLAND_DISPLAY`/`DBUS_SESSION_BUS_ADDRESS` από το πραγματικό env· `HOME` κάτω από το run dir)· `test_dconf_keyfile_has_pinned_keys` (font, scaling, hinting, layout, background, extension)· `test_theme_installed_like_package` (`share/themes/tt-X/gtk-4.0/gtk.css` υπάρχει, `home/.config/gtk-4.0/gtk.css` symlink σε αυτό, `settings.ini` έχει `gtk-theme-name=tt-X`).
- [ ] **Step 2: Slow tests (`test_session.py`, με Catppuccin-Rosewater-Dark-MB):**

```python
def test_ready_and_no_overview(...):            # Ready() true· ένα screenshot χωρίς εφαρμογή είναι σχεδόν όλο #ff00ff
def test_nautilus_focus_and_rect(...):          # launch nautilus → focus true, rect == (40, 40, 1100, 760) περίπου (frame)
def test_backdrop_toggles_focus(...):           # backdrop(True) → focus false· backdrop(False) → true· τα pixels των κουμπιών αλλάζουν
def test_layout_switch_live_gtk4(...):          # set_layout('right') → τα κουμπιά στη δεξιά γωνία
def test_parallel_sessions_isolated(...):       # δύο Session ταυτόχρονα: διαφορετικά run dirs/displays, και τα δύο Ready
def test_no_leftover_processes(...):            # μετά το __exit__: `systemctl --user list-units 'themetest-*'` κενό, κανένα gnome-shell με --headless
def test_real_session_untouched(...):           # πριν/μετά: sha256 + mtime των ~/.config/dconf/user, ~/.local/share/recently-used.xbel,
                                                # ~/.local/share/keyrings/*, ~/.local/share/gnome-shell/{application_state,session.gvdb},
                                                # ~/.config/{FreeTube,Bitwarden,vesktop,chromium,BraveSoftware,net.imput.helium}/** (mtimes)· όλα ίδια,
                                                # αφού τρέξει μία εφαρμογή κάθε είδους
```

- [ ] **Step 3:** FAIL → υλοποίηση (βάση: `tests/proto/{run1,session,session-setup}.sh`, `shot.py`· το extension: GNOME 51 ESM extension, `export default class extends Extension`, D-Bus με `Gio.DBusExportedObject.wrapJSObject`) → PASS.

### Task 3: Εφαρμογές και μέτρηση ανά εφαρμογή (`tt/apps.py`, `tt/measure_app.py`)

**Files:**
- Create: `tests/tt/apps.py`, `tests/tt/measure_app.py`, `tests/unit/test_apps.py`

**Interfaces:**
- Consumes: `Session`, `AppWindow`, `measure`, `buttons_by_diff`
- Produces:
  - `@dataclass AppSpec: name: str; kind: str; tags: frozenset[str]; cmd: list[str]; env: dict = {}; x11: bool = False; primary: bool = False; browser_profile: bool = False; wait: float = 5; settle: float = 15; nbuttons: int = 3; wm_class: str | None = None; version: Callable[[], str]; seed: Callable[[Path], None] | None = None  # γράφει αρχεία στο ψεύτικο HOME πριν το launch`
  - `APPS: list[AppSpec]`. Kinds και primary:
    - `gtk4`: **nautilus** (primary, `nautilus --new-window <run>/tmp/work`, env `GDK_BACKEND=wayland`), text-editor (`gnome-text-editor --new-window --standalone`)
    - `gtk3`: **gedit** (primary, `--new-window --standalone`)
    - `gtk3-dd`: **lxappearance** (primary)
    - `electron`: **bitwarden** (primary), vesktop (`nbuttons` όσα δείχνει το first-run παράθυρο, βλ. Step 3)
    - `electron-legacy`: **freetube** (primary· Electron 42, ClientFrameViewLinux — άλλο code path από το Bitwarden)
    - `browser`: **chromium** (primary), **helium** (primary: δικό του tab strip), brave, chrome
    - `browser-gtk3`, `electron-gtk3`: οι ίδιες εφαρμογές με `--gtk-version=3`, names `<app>@gtk3`, με δικό τους primary (chromium@gtk3, helium@gtk3, bitwarden@gtk3)
    - `x11-frame`: **sourcegit** (primary, `x11=True`· `seed` γράφει `~/.config/SourceGit/preference.json` με `"UseSystemWindowFrame": true`, ώστε το mutter να σχεδιάσει frame)
    - Το signal-desktop αφαιρείται (δεν σχεδιάζει GTK κουμπιά: unmeasured στο πρωτότυπο).
    - Tags κάθε εφαρμογής: το kind, το όνομά της, και `gtk-version-3` για τα `@gtk3`.
    - `version`: `pacman -Qo` του πραγματικού binary (resolve symlinks/wrapper scripts: π.χ. `/usr/bin/freetube` → `electron42`), plus για bundled Electron η έκδοση από το `version` αρχείο της εγκατάστασης. Τα σωστά πακέτα σήμερα: chromium = `ungoogled-chromium-xdg`, brave = `brave-bin`, helium = `helium-browser-bin`, bitwarden = `bitwarden-bin`, freetube = `freetube-git` + `electron42`.
  - `VIEWS = ('active-left', 'backdrop-left', 'active-right', 'backdrop-right')`
  - `measure_app(session, app) -> AppResult` — `AppResult: app: str; version: str; views: dict[str, Measurement]; shots: dict[str, Path]`. Σειρά: launch (layout left) → `active-left` → `backdrop(True)` → `backdrop-left` → `set_layout('right')` → `backdrop-right` → `backdrop(False)` → `active-right` → `set_layout('left')`. Αν μετά το `set_layout` τα κουμπιά δεν μετακινήθηκαν (`buttons_by_diff` κενό), η εφαρμογή ξανανοίγει με την καινούρια διάταξη (για kinds που δεν ακολουθούν ζωντανά). Το `corner` της μέτρησης = η πλευρά της διάταξης.

- [ ] **Step 1: Γρήγορα tests:** `test_every_kind_has_primary` (κάθε kind ≥ 1 primary), `test_gtk3_variants`, `test_tags_include_kind_and_name`, `test_version_resolves_wrappers` (freetube → περιέχει `electron42`).
- [ ] **Step 2:** FAIL → υλοποίηση → PASS.
- [ ] **Step 3 (slow, Catppuccin-Rosewater-Dark-MB):** `test_measure_app_views[app]` για κάθε primary: και τα 4 views `measured`, `active-*` με focus επιβεβαιωμένο. Για vesktop/freetube: αν δεν μετριούνται, βρες γιατί (first-run παράθυρο, δικό τους frame) και διόρθωσε το `seed`/`cmd`/`nbuttons`· αν δεν γίνεται, αφαίρεσέ τα από το `APPS` και γράψε τον λόγο σε σχόλιο. Τύπωσε τον πίνακα αποτελεσμάτων: αυτός **αντικαθιστά** τις μετρήσεις του πρωτοτύπου (μερικές έγιναν σε ανενεργά παράθυρα).

### Task 4: GTK probe (`tt/probe4.py`, `tt/probe3.py`, `tt/probe.py`)

**Files:**
- Create: `tests/tt/probe4.py` (`python3 -I -m tt.probe4 <out.json>`), `tests/tt/probe3.py`, `tests/tt/probe.py`, `tests/unit/test_probe.py`, `tests/unit/fixtures/css/catppuccin-rosewater-dark-mb-20261022/{gtk-3.0,gtk-4.0}/gtk.css` (αντίγραφο του σημερινού εγκατεστημένου CSS)

**Interfaces:**
- Consumes: `ThemeRef`, `RunDir` (τα probes τρέχουν στο ίδιο απομονωμένο περιβάλλον, μέσα σε `dbus-run-session` με το παραγόμενο dconf, πάνω σε headless Wayland display: ένα `Session` χωρίς εφαρμογές, ή `GDK_BACKEND=broadway` αν είναι απλούστερο — κάν' το ίδιο για GTK3 και GTK4)
- Produces:
  - `probe(theme: ThemeRef, extra_css: Path | None = None) -> dict` με:
    - `nodes`: κλειδί `"<kind>/<node>[:<state>]"`, τιμή `{margin, border, padding, min}`. Kinds/nodes:
      - `browser`, `electron` (GTK4) και `browser-gtk3`, `electron-gtk3` (GTK3): `header`, `windowcontrols`, `close`, `minimize`, `maximize`, `close/image` — paths όπως στο `nav_button_provider_gtk.cc` (`window.background.csd > headerbar.header-bar.titlebar | headerbar.default-decoration.titlebar > windowcontrols > button.titlebutton.<type> > image`), **με `chromium` σε κάθε node** και την αλυσίδα ζωντανή. GTK4: `GtkBox` με `css-name` (όπως `gtk_util.cc` GTK4)· GTK3: `GtkWidgetPath` με `G_TYPE_NONE`, object name και classes, `GtkStyleContext` στο path (όπως `gtk_util.cc` GTK3), min size από τα style properties `min-width`/`min-height`.
      - `gtk4`: από **πραγματικό** `Adw.HeaderBar` μέσα σε `Adw.ApplicationWindow` (realized): `headerbar`, `windowcontrols.start`, `windowcontrols.end`, τα buttons του καθενός και τα `image` τους, plus ένα `Gtk.HeaderBar` (μη-Adw) με τα ίδια.
      - `gtk3`: πραγματικό `Gtk.HeaderBar` (GTK3) με `show-close-button`, σε `Gtk.Window`: headerbar, buttons, images· `gtk3-dd`: `Gtk.Dialog` χωρίς headerbar (default decoration).
      - `x11-frame` (GTK4: το `mutter-x11-frames` είναι GTK4/libadwaita): `window.ssd-frame > widget.default-decoration > headerbar.titlebar.default-decoration` (όπως το `scene_frame` του `tools/gtk-theme-check.py`).
      - Κάθε node και σε `:backdrop`· τα browser/electron και με `window.background.csd.maximized`.
    - `chromium_model`: για `browser`, `electron`, `browser-gtk3`, `electron-gtk3`: `{top_area, header_padding, scale, spacing, buttons: {type: {size, margin, image}}, pred: {side_offset, top, pitch}}` όπου `scale = min(1, min over types of top_area / (pad_t + btn_h + m_t + m_b + pad_b))`, `spacing = round(scale * 6)`, `pred.side_offset = round(scale * pad_l) + round(scale * close.margin_l)` (χωρίς το frame inset), `pred.pitch = round(scale*btn_w) + spacing + round(scale*(m_r + m_l))`. Το `top_area` ανά kind είναι **βαθμονόμηση**: αποθηκεύεται στο `baselines/calibration.json` από screenshot (Task 9) και αρχικά: browser 40, electron 44. `scale` στρογγυλεμένο σε 3 δεκαδικά.
    - `css_sha256` του compiled gtk.css (GTK3 και GTK4).
  - `NODE_KINDS(key) -> str` (το πρόθεμα του κλειδιού).
- [ ] **Step 1: Tests (στο fixture CSS, όχι στο εγκατεστημένο):**

```python
def test_browser_close_legacy_chromium_rules(fixture_theme):
    p = probe(fixture_theme)['nodes']
    assert p['browser/close']['margin'] == [16, -20, 16, 22]
    assert p['browser/close/image']['min'] == [30, 30]
    assert p['browser/header']['padding'] == [0, 8, 0, 6]

def test_chromium_model_scales_down(fixture_theme):
    m = probe(fixture_theme)['chromium_model']['browser']
    assert m['scale'] < 1 and m['buttons']['close']['size'] == [36, 36]

def test_probe_ignores_real_user_css(tmp_path, fixture_theme):
    # το ίδιο probe με διαφορετικό πραγματικό ~/.config/gtk-4.0/gtk.css δίνει ίδιο αποτέλεσμα:
    # τρέξε probe με HOME του χρήστη μασκαρισμένο (monkeypatch του env πριν το RunDir) → ίδιο dict

def test_extra_css_with_chromium_class_changes_only_browser(fixture_theme, tmp_path):
    # extra: 'window.background.csd.chromium > headerbar.header-bar.titlebar > windowcontrols > button.titlebutton { margin-top: 0; margin-bottom: 0; }'
    # → μόνο κλειδιά browser/* αλλάζουν· gtk4/*, gtk3*, electron*, x11-frame/* ίδια

def test_native_gtk4_close_is_real_adw(fixture_theme): ...  # gtk4/windowcontrols.start/close υπάρχει, classes του πραγματικού κουμπιού γραμμένες στο output
```

- [ ] **Step 2:** FAIL → υλοποίηση (βάση: `tests/proto/probe.py`) → PASS.

### Task 5: Compile θεμάτων από καρφωμένες πηγές (`tt/build.py`, `tt/recipes.py`)

**Files:**
- Create: `tests/tt/build.py`, `tests/tt/recipes.py`, `tests/baselines/sources.json`, `tests/unit/test_build.py`

**Interfaces:**
- Produces:
  - `@dataclass Recipe: package: str  # dir στο /mnt/SSD/packaging (relic: relic/aur/<pkg>); themes: dict[str, VariantArgs]  # theme name → ό,τι χρειάζεται για το variant; representative: str  # το Dark θέμα της οικογένειας`
  - `RECIPES: dict[str, Recipe]`, `recipe_for_theme(name) -> Recipe` (`KeyError` με λίστα των διαθέσιμων αν δεν υπάρχει), `REPRESENTATIVES: list[str]` (ρητή λίστα: ένα Dark ανά οικογένεια· για Catppuccin το Rosewater-Dark-MB).
  - `build(theme: str) -> ThemeRef` στο `~/.cache/themetest/themes/<key>/<theme>/`. Κλειδί cache = sha256 των dev αρχείων fixes του πακέτου + PKGBUILD + `recipes.py` + pin + `sassc --version` + variant args.
  - Διαδικασία `build`:
    1. Πηγή: `~/.cache/themetest/src/<pkg>/<pin>/` (git clone/tarball στο pin του `sources.json`), **αντιγράφεται σε καινούριο** `srcdir` κάθε φορά (τα `sed -i`/`printf >>` του `prepare()` δεν είναι idempotent).
    2. Τα αρχεία του `source` πίνακα του PKGBUILD τοποθετούνται στο `srcdir` όπως θα τα έβαζε το makepkg, **από τα dev αρχεία**· για relic: `relic-gtk-fixes-${_fixes}/{generic,relic}/…` από `generic_gtk_fixes/` και `relic/fixes/`.
    3. `bash -c 'set -e; cd "$srcdir"; source "$PKGBUILD"; prepare'` (και `build` αν υπάρχει) με `HOME`/`XDG_*` σε temp (όπως στο `RunDir`)· ποτέ `install.sh -l`/`--libadwaita`· πάντα `--dest`/`-d` σε temp.
    4. Variant: η εντολή ή τα tweaks με τα οποία το `package()` χτίζει **αυτό** το θέμα (π.χ. Graphite: `install.sh -t <color> -c dark --tweaks <ctype> normal rimless float colorful --round 14px -d <tmp>`, όπως στο PKGBUILD)· μόνο τα `gtk-3.0` και `gtk-4.0` (με assets) αντιγράφονται στο out.
    5. Relic: δύο templates του `relic/generate.py` (`batch`: catppuccin, vague· `classic`: οι υπόλοιποι) — το `prepare()` διαβάζεται από το ίδιο το `relic/aur/relic-<theme>-gtk-theme/PKGBUILD`, οπότε η διαφορά καλύπτεται αυτόματα.
  - `sources_init()` — αρχικά pins: από το εγκατεστημένο pkgver όπου έχει hash (π.χ. colloid `r3.gfe11342` → `fe11342`)· relic: `_commit` του PKGBUILD· αλλιώς (π.χ. graphite: pkgver = ημερομηνία) το commit του upstream στην ημερομηνία του pkgver, με σημείωση στο `sources.json`.
  - `sources_update(pkg: str | None) -> list[str]` — ενημερώνει pins (επιστρέφει ποια άλλαξαν)· το CLI τρέχει μετά τα tests των θεμάτων τους και σημειώνει τις διαφορές ως «upstream change».
  - `check_relic_sync() -> list[str]`.
  - `oracle_css(theme) -> tuple[str, str] | None` — το CSS του εγκατεστημένου πακέτου **μόνο** αν είναι relic-package του ίδιου ονόματος (ή το αντίστοιχο non-relic πακέτο) και η ημερομηνία build του (`pacman -Qi`) είναι νεότερη από το νεότερο dev αρχείο fixes· αλλιώς `None`.
- [ ] **Step 1: Tests:**

```python
@pytest.mark.slow
@pytest.mark.parametrize('theme', REPRESENTATIVES)
def test_build_matches_oracle(theme):
    o = oracle_css(theme)
    if o is None: pytest.skip(f'{theme}: installed build older than dev fixes or different package')
    ref = build(theme)
    assert norm(ref.gtk4_css_text()) == norm(o[1]) and norm(ref.gtk3_css_text()) == norm(o[0])
    # norm(s) = '\n'.join(l for l in s.splitlines() if l.strip())

@pytest.mark.slow
def test_build_with_makepkg_parity(): ...   # για ένα θέμα με oracle None (π.χ. Colloid): makepkg -o/-e σε temp BUILDDIR/PKGDEST → ίδιο CSS με build()

def test_dev_edit_reaches_build(...): ...   # προσωρινό dev fixes-4.0 με '/* tt-marker */' → και σε relic και σε graphite build το marker υπάρχει
def test_relic_reads_dev_not_sync_copy(): ...
def test_build_is_repeatable(): ...         # δύο build() του ίδιου θέματος με καθαρό cache → ίδιο CSS (prepare όχι διπλό)
```

- [ ] **Step 2:** FAIL → υλοποίηση → PASS για κάθε recipe (ένα θέμα ανά recipe στο parametrize). Όπου skip λόγω παλιού εγκατεστημένου build, το `test_build_with_makepkg_parity` πρέπει να τρέξει για εκείνο το recipe.
- [ ] **Step 3: Slow parity rendering:** `test_build_renders_like_installed` για Catppuccin-Rosewater-Dark-MB (εγκατεστημένο νεότερο από τα fixes): `measure_app` nautilus και chromium με `ThemeRef.installed` vs `build()` → ίδια views.

### Task 6: Κανόνες, baselines, αποτελέσματα (`tt/rules.py`, `tt/baseline.py`, `tt/results.py`)

**Files:**
- Create: `tests/tt/rules.py`, `tests/tt/baseline.py`, `tests/tt/results.py`, `tests/unit/test_rules.py`, `tests/unit/test_baseline.py`
- Create (κενά): `tests/baselines/measure/`, `tests/baselines/probe/`, `tests/baselines/calibration.json`

**Interfaces:**
- Produces:
  - `results.py`: `@dataclass RunResult: run_id: str; env: dict  # Settings.as_env_record + versions + machine; themes: dict[str, ThemeResult]`, `ThemeResult: probe: dict; apps: dict[str, AppResult]`· `save(run) -> Path` (`~/.cache/themetest/runs/<id>/results.json`)· `load_last() -> RunResult`.
  - `@dataclass Check: theme: str; app: str; view: str; rule: str  # 'close-gap'|'spacing'|'size'|'match-native'|'baseline'; ok: bool | None; detail: str`
  - `check_rules(theme: str, apps: dict[str, AppResult]) -> list[Check]` — `close-gap`, `spacing` για κάθε app/view· `size` και `match-native` για `browser*`/`electron*` έναντι του `nautilus` (ελέγχει size ανά διάσταση ±1 και pitches ανά στοιχείο ±1· δύο ξεχωριστά Check: `size`, `match-native`).
  - `compare_baseline(theme, apps) -> list[Check]` (side/top/size/pitches ακριβώς ίσα· app/view χωρίς baseline → κανένα Check).
  - `accept(run: RunResult, themes: set[str] | None, apps: set[str] | None, force: bool = False) -> list[str]` — γράφει `measure/<theme>.json` (`{"env": {...}, "apps": {app: {view: {side, top, size, pitches}}}}`) μόνο για τα επιλεγμένα apps· αρνείται `unmeasured` πάντα και `ok is False` χωρίς `force`· ενημερώνει στο `probe/<theme>.json` **μόνο** τα nodes των kinds των accepted apps· αντιγράφει τα screenshots στο `~/.cache/themetest/accepted/<theme>/<app>-<view>.png`· αρνείται run με `env` (font/scaling/layout) διαφορετικό από το baseline του θέματος.
- [ ] **Step 1: Tests:** `test_close_gap` (14/15 ok· 20/12 fail· 14/12 fail), `test_spacing_uses_pitch` (glyphs με gaps [7,9] αλλά pitches [22,22] → ok), `test_match_native_elementwise` (pitches [21,21] vs [22,22] ok· [27,27] fail), `test_match_native_without_nautilus_is_unknown`, `test_unmeasured_never_ok`, `test_accept_refuses_failed_without_force`, `test_accept_updates_probe_only_for_accepted_kinds`, `test_accept_refuses_other_env`, `test_baseline_roundtrip`.
- [ ] **Step 2:** FAIL → υλοποίηση → PASS.

### Task 7: Επιλογή και εκτέλεση (`tt/selection.py`, `tt/runner.py`)

**Files:**
- Create: `tests/tt/selection.py`, `tests/tt/runner.py`, `tests/unit/test_selection.py`

**Interfaces:**
- Consumes: `probe`, `NODE_KINDS`, `APPS`, `REPRESENTATIVES`, `build`, `ThemeRef`, `Session`, `measure_app`, `check_rules`, `compare_baseline`, `results.save`
- Produces:
  - `@dataclass Job: theme: str; apps: list[AppSpec]; reasons: list[str]`
  - `select(themes: list[str] | None, families: list[str], tags: set[str], apps: set[str], all_: bool, source: str) -> tuple[list[Job], list[str]  # warnings]`:
    - Σημασιολογία tags: OR μέσα στην ίδια κατηγορία (kinds/ονόματα εφαρμογών· ιδιότητες), AND μεταξύ κατηγοριών. Ιδιότητες (`close-gap`, `spacing`, `size`, `match-native`) φιλτράρουν ποιοι κανόνες αναφέρονται, όχι ποιες εφαρμογές τρέχουν. Tag kind → τα primary του kind· όνομα εφαρμογής → αυτή.
    - Θέματα: `themes` αν δόθηκαν, αλλιώς `--family` → representative της, αλλιώς `REPRESENTATIVES` + το ενεργό θέμα (διαβασμένο από το symlink `~/.config/gtk-4.0/gtk.css`, όχι gsettings).
    - **Αυτόματο** (τίποτα από τα παραπάνω): για κάθε θέμα `probe(build(theme))` vs `baselines/probe/<theme>.json` → kinds με αλλαγμένα nodes → τα primary τους· plus kinds των οποίων η `version` κάποιας εφαρμογής διαφέρει από το baseline → αυτή η εφαρμογή· plus θέματα χωρίς baseline → όλα τα primary· plus, αν άλλαξε το `css_sha256` αλλά κανένα node, warning «CSS changed, not probed» και όλα τα primary του θέματος.
    - Κάθε job με `browser*`/`electron*` εφαρμογή περιέχει και το `nautilus` (για `match-native`).
  - `run(jobs, jobs_n: int, source: str) -> RunResult` — ανά θέμα ένα `Session` (Wayland) και, αν το job έχει `x11` εφαρμογή, ένα δεύτερο `Session(x11=True)`· `jobs_n` θέματα παράλληλα (default: 3 αν `nproc >= 16` και διαθέσιμη μνήμη > 12G, αλλιώς 1). `source`: `build` (default), `pkg:<dir>` (`ThemeRef.from_dir`), `installed`.
- [ ] **Step 1: Tests (mock probe/versions, χωρίς συνεδρίες):** `test_auto_selects_kind_of_changed_node` (μόνο `browser/close` άλλαξε → chromium, helium, nautilus)· `test_auto_gtk3_section_change_selects_gtk3_variants` (`browser-gtk3/close` → chromium@gtk3, helium@gtk3, nautilus)· `test_auto_version_change` (freetube έκδοση → freetube, nautilus)· `test_auto_css_changed_not_probed_warns`· `test_tags_or_within_and_across` (`--tag browser --tag electron` → και τα δύο kinds· `--tag browser --tag spacing` → browsers, μόνο ο κανόνας spacing)· `test_all`· `test_x11_job_gets_second_session` (mock Session: δύο instances για job με sourcegit).
- [ ] **Step 2:** FAIL → υλοποίηση → PASS.

### Task 8: Αναφορά και CLI (`tt/report.py`, `themetest`, README)

**Files:**
- Create: `tests/tt/report.py`, `tests/themetest` (εκτελέσιμο, `#!/usr/bin/env python3`, `sys.path.insert(0, <dir του script>)`), `tests/README.md`, `tests/unit/test_cli.py`

**Interfaces:**
- CLI:
  - `themetest [--theme T]... [--family F]... [--tag X]... [--app A]... [--all] [--jobs N] [--source build|pkg:<dir>|installed]`
  - `themetest accept [--theme T]... [--tag X]... [--app A]... [--force]` (πάνω στο τελευταίο run· ίδια σημασιολογία tags)
  - `themetest sources [--init] [--update [PKG]]`
  - `themetest probe --theme T [--extra-css FILE] [--diff]` (diff έναντι του baseline probe ή, με `--extra-css`, έναντι του ίδιου θέματος χωρίς το extra)
- Αναφορά terminal: στην αρχή οι warnings (relic sync, CSS not probed, άλλαξε έκδοση)· ένα block ανά θέμα, γραμμή ανά εφαρμογή, στήλη ανά view, κελί `✓` / `✗ <rule> <detail>` / `? <reason>`· σύνοψη· διαδρομή contact sheet και `results.json`.
- Contact sheet `~/.cache/themetest/runs/<id>/sheet.png`: για κάθε `✗`/`?`/αλλαγμένο κελί, η γωνία ×3 (accepted screenshot αν υπάρχει | τωρινό), με ετικέτα θέμα/app/view/κανόνας.
- README: εντολές, κανόνες, accept, πώς προστίθεται εφαρμογή/θέμα/recipe, πού είναι τα αρχεία, ότι το `tests/` θέλει στο `.stignore` κάθε μηχανήματος τα `__pycache__`, `.pytest_cache`.
- [ ] **Step 1:** `test_cli_parses_combinations`, `test_report_marks_unmeasured_and_failed` → FAIL → υλοποίηση → PASS.
- [ ] **Step 2 (end-to-end):** `./themetest --theme Catppuccin-Rosewater-Dark-MB --app nautilus --app chromium` → Nautilus `✓`, Chromium `✗ close-gap` και `✗ match-native` (σημερινή κατάσταση), contact sheet και results.json γράφονται.

### Task 9: Βαθμονόμηση, πρώτο baseline, σταθερότητα

**Files:**
- Modify: `tests/baselines/**` (μέσω `themetest accept`), `tests/baselines/calibration.json`

- [ ] **Step 1: Βαθμονόμηση του μοντέλου του Chromium.** Για Catppuccin και ένα glyph θέμα: σύγκρινε `chromium_model.pred` με τη μέτρηση (chromium, helium, bitwarden, freetube, και `@gtk3`)· βρες `top_area` και το frame inset ανά kind που κάνουν την πρόβλεψη να ταιριάζει ±1 με τα screenshots, και γράψ' τα στο `calibration.json`.
- [ ] **Step 2:** `./themetest --all --jobs 3` στη σημερινή κατάσταση. **Σταμάτα και ανέφερε στον χρήστη** (πίνακας + contact sheet) πριν από οποιοδήποτε accept: ποια native (gtk4, gtk3, gtk3-dd, x11-frame) και ποια `@gtk3` αποτυγχάνουν σε `close-gap`/`spacing`. Ήδη υπάρχει ένδειξη από τα πρωτότυπα (Text Editor 14/12, LXAppearance 14/16, Vague Nautilus 14/16, Chromium@gtk3 14/13, μερικά σε ανενεργά παράθυρα). Ο χρήστης αποφασίζει ανά περίπτωση: διόρθωση (νέα δουλειά, μετά το Task 10) ή εξαίρεση από τον κανόνα (γράφεται στο `rules.py` ως `EXEMPT = {(theme|*, app, rule): reason}`).
- [ ] **Step 3:** Μετά την απόφαση: `./themetest accept` για native, x11-frame και `@gtk3` (με `--force` μόνο για τις εξαιρέσεις που ενέκρινε).
- [ ] **Step 4 (σταθερότητα):** `./themetest --all --jobs 3` τρεις φορές χωρίς αλλαγές → μηδέν `✗` σε όσα έχουν baseline, μηδέν `?` εκτός των `null` του Task 1· τύπωσε αν κάποιο κελί άλλαξε τιμή μεταξύ εκτελέσεων. Αν όχι σταθερό, διόρθωσε την αιτία πριν συνεχίσεις.
- [ ] **Step 5:** `./themetest` (αυτόματο) χωρίς αλλαγές → μηδέν screenshot jobs, καμία warning.
- [ ] **Step 6 (δεύτερο μηχάνημα):** ο χρήστης τρέχει στο GPD (μετά το Syncthing) `./themetest --all --jobs 1` → μηδέν `✗`. Διαφορές = θέμα του εργαλείου (ή του μηχανήματος, π.χ. fonts), όχι των θεμάτων· διορθώνονται πριν από το Task 10.

### Task 10: Διόρθωση browsers και Electron σε GTK4 (`fixes-4.0.scss`)

**Files:**
- Modify: `generic_gtk_fixes/fixes-4.0.scss` (νέο τμήμα «Chromium browsers and Electron in GTK mode (GTK4)», μετά το τμήμα των X11 frames)
- Modify (μόνο αν το generic δεν αρκεί): `*/fixes-variables.scss`, `relic/fixes/fixes-variables.scss`
- Backup: `generic_gtk_fixes/backup/fixes-4.0.scss.pre-chromium-gtk4-<YYYYMMDD>` και κάθε `fixes-variables.scss` που αλλάζει
- Test: `tests/unit/test_fixes_selectors.py`

**Interfaces:**
- Consumes: όλο το `themetest`.
- Γεγονότα (μετρημένα 2026-10-22, βλ. DESIGN): nodes browsers `… headerbar.header-bar.titlebar …`, Electron `… headerbar.default-decoration.titlebar …`, `.chromium` σε κάθε node· θέση πρώτου κουμπιού = frame inset + `padding-left` + `margin-left`· κενό = `round(scale*6) + margin-r + margin-l`· `scale < 1` όταν το κουμπί με τα κάθετα margins δεν χωρά στο `top_area`· στο GTK4 μετρά και σχεδιάζεται και το `image` (Catppuccin: min 30px από γενικά button rules)· τα παλιά `.chromium` rules των θεμάτων (Catppuccin: padding 2.5px, margin `16px -20px 16px 22px`) ισχύουν και σε GTK4. Αναλογία: GTK3 τμήμα του `fixes-3.0` (`$chromium-titlebar-padding`, `$chromium-close-margin`, `$default-decoration-*`).
- Στόχος: `close-gap`, `size`, `match-native` ✓ για `browser` και `electron`/`electron-legacy` σε κάθε representative· καμία αλλαγή στα baselines των άλλων kinds.

- [ ] **Step 1:** Backups.
- [ ] **Step 2: Test επιλογέων:** `test_fixes_selectors.py`: κάθε νέος selector του τμήματος (ανάμεσα σε `// themetest:chromium-gtk4 begin` / `end` markers στο `fixes-4.0.scss`) περιέχει `.chromium`· αλλιώς fail (φύλακας: τα native GTK4 δεν έχουν ποτέ αυτή την κλάση). FAIL πριν υπάρξει το τμήμα.
- [ ] **Step 3:** `./themetest --tag browser --tag electron --tag electron-legacy` → καταγραφή των σημερινών `✗`.
- [ ] **Step 4:** Πειραματισμός με `./themetest probe --theme <T> --extra-css <f> --diff` σε όλα τα representatives, μέχρι το `chromium_model.pred` να ταιριάζει με τον Nautilus· μετά το rule στο `fixes-4.0` μέσα στα markers, με σχόλιο στο ύφος του αρχείου (τι διαβάζει το Chromium, γιατί, τι μετρήθηκε, ημερομηνία). Generic πρώτα· μεταβλητή ανά θέμα μόνο όπου το generic δεν αρκεί, με τη μέτρηση στο σχόλιο.
- [ ] **Step 5:** `./themetest` (αυτόματο) → επιλέγει browser/electron + nautilus· όλα `✓`· κανένα άλλο kind δεν επιλέγεται (το probe τους δεν άλλαξε).
- [ ] **Step 6:** `./themetest --all --jobs 3` → μηδέν `✗`, μηδέν απρόσμενο `?`.
- [ ] **Step 7:** Πίνακας πριν/μετά και contact sheet στον χρήστη· με την έγκρισή του `./themetest accept --tag browser --tag electron --tag electron-legacy`. Υπενθύμιση: για το relic `sync.sh` + νέο tag (ο χρήστης).
