# themetest

Regression checks for the window buttons of our GTK themes: every kind of app we have fixed
(GTK4/libadwaita, GTK3 with and without a headerbar, Electron, Electron 42, Chromium browsers in
GTK4 and GTK3 mode, X11 windows framed by mutter) is opened in an isolated headless GNOME session
and measured. A dev tool, run by hand while changing the fixes; never part of a PKGBUILD.
Design: `DESIGN.md`, plan and decisions: `PLAN.md`.

## Use

    ./themetest                         what the change affected: probe and app versions vs the baselines
    ./themetest --tag browser           primary apps of a kind (gtk4 gtk3 gtk3-dd electron electron-legacy
                                        electron-gtk3 browser browser-gtk3 x11-frame), or gtk-version-3
    ./themetest --app helium --theme Graphite-Dark
    ./themetest --family Colloid --tag spacing      rule tags narrow the report: close-gap spacing size
                                        match-native mark round seam icon-square parity
    ./themetest --hover --theme T --app brave    also hover every window button (rule hover)
    ./themetest --all [--jobs 3]        everything (~25 min with 3 sessions)
    ./themetest --source pkg:<dir>      test a makepkg pkg/ tree instead of building; --source installed
    ./themetest accept [--tag/--app/--theme] [--force]   approve the last run as baseline
    ./themetest probe --theme T [--extra-css f.css] --diff   which CSS nodes change, with the winning rules' file:line
    ./themetest sources [--init | --update [PKG]]          pinned upstream sources

Exit code 1 when a check failed. The run directory (`~/.cache/themetest/runs/<id>/`) has
`results.json`, the screenshots and `sheet.png` (accepted | now, for every failed cell).

## Rules

- **close-gap**: the outer window button as far from the window side as from the top (since
  2026-10-23; was 1px closer). The browsers follow Chromium's 40px tab strip (Chromium, Chrome,
  Brave); Helium's 34px one puts its buttons 3px higher with the same CSS and is exempt.
- **spacing**: buttons equally spaced, centre to centre (glyphs X / - / □ differ in width).
- **size**, **match-native**: Chromium-based apps' buttons as big and as far apart as Nautilus'
  (same theme, same view, ±1px); Nautilus joins every such job.
- **mark**: Chromium-based apps' outer button (circle or glyph) as bright as Nautilus' (±7%, at
  least ±10 luminance), focused views only: Chromium under GTK4 drew glyphs at their alpha squared.
- **round**: Electron's window buttons are painted by Chromium from the theme's own button box, so a
  theme that rounds them to a circle (a radius of half the box, as `9999px`/`50%` do) needs that box
  square: Orchis' `$electron-gtk3-button-padding: 0 2px` made it 28x24 and the background a squashed
  circle (2026-10-26). The browsers' box takes its height from the icon Chromium puts in it and is
  not judged (`tt/round.py`).
- **seam**: no 1px horizontal line a few px below the window's top edge across the headerbar: the
  theme's hairline (`box-shadow: inset 0 1px`, a lit window edge) belongs on the edge. Themes that
  don't port libadwaita's flat top bar (Orchis, Colloid, Lavanda, Orianin) drew it 3px down, a
  stray line above the pathbar and above GNOME Extensions' top bar (2026-10-26); fixes-4.0 now
  gives a collapsed toolbar bar's 3px gap to the headerbar, so its edge is the window's. A
  control's own outline inside the headerbar sits lower and is not a seam.
- **hover** (`./themetest --hover`, extra sessions' time): the pointer on each window button of the
  focused window with the buttons on the right: minimize and maximize show a glyph 28-72% of the
  circle, close a dot (`tt/hovercheck.py`). Added after the mac themes' Chromium buttons showed
  nothing on hover (2026-11-30). `TT_HOVER="dx,dy"` works for every app now.
- **icon-square**: the icon-only buttons of a GTK3 header bar (an image button, a toggle, a menu
  button: gnome-terminal's search and menu) as wide as they are tall, and alike. The probe puts
  them in a real `GtkHeaderBar` (`probe3.py` `icons`) and the rule judges every native GTK3 app
  (`tt/icons.py`). Colloid, Graphite, Magnetic and Orchis were 2px taller than wide, Lavanda's menu
  button 2px narrower (2026-12-17); `unit/test_icons.py` also compiles `generic/fixes-3.0.scss`
  for each family's geometry.
- **baseline**: side, top, size and pitches exactly as last accepted.
- **parity**: every `.nautilus-window` rule of the compiled gtk-4.0/gtk.css also for
  `.nautilus-file-chooser` (the portal's Open/Save dialog, app `nautilus-chooser`), same
  declarations (`tt/parity.py`; from the probe, so it costs no session). Shown as
  `nautilus-chooser css parity`.
Decided exceptions go in `tt/rules.py` `EXEMPT` with the reason.

Views: focused and in :backdrop, buttons left (`close,minimize,maximize:appmenu`) and right.

## How it works

- `tt/env.py`, `tt/session.py`: a fake HOME, private XDG and runtime dirs, a generated dconf
  (fixed font/scaling/hinting, solid #ff00ff desktop), whitelisted environment, the theme
  installed as `tt-<name>`; gnome-shell `--headless` in `dbus-run-session` in a `systemd-run
  --user --scope` stopped as a whole at the end. `extension/themetest-helper@local` lists windows,
  focuses and places them and takes screenshots. Nothing touches the real session
  (`unit/test_session.py::test_real_session_untouched`).
- `tt/detect.py`: the button row in the window corner (button backgrounds, else glyphs).
- `tt/probe*.py`: computed CSS of the nodes each kind of app reads (Chromium's own node paths
  with the `.chromium` class, real Adw/GTK headerbars), `GTK_CSS_DEBUG=1` locations, and a model of
  Chromium's button layout. Auto mode runs screenshots only for kinds whose nodes changed.
- `tt/build.py`, `tt/recipes.py`: the PKGBUILD's prepare()/build() on pinned sources
  (`baselines/sources.json`) with the dev fixes, then install.sh for one variant.
- `baselines/`: `measure/<theme>.json`, `probe/<theme>.json`, `sources.json` (synced; accepted
  screenshots stay in `~/.cache/themetest/accepted/`).

## Adding things

- an app: `tt/apps.py`, the `APPS` list (`AppSpec`: kind, command with `{profile}` `{work}` `{gtk}`,
  `primary` if it stands for its kind, `nbuttons`, `extra_tags` such as `fix:blackbox-tabs` for an
  app that guards one fix: `./themetest --tag fix:blackbox-tabs`).
- apps that are not installed are skipped with a warning (their baselines stay); a missing
  primary app is replaced by another installed app of its kind, or the kind is reported unchecked.
- a theme: `tt/recipes.py` (package, install.sh arguments for that variant); representatives in
  `REPRESENTATIVES`.

## Tests of the tool

    python3 -m pytest              fast (seconds)
    python3 -m pytest -m slow      sessions and builds (minutes)

Per-machine `.stignore`: `tests/**/__pycache__`, `tests/.pytest_cache`.
