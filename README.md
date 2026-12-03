# Keystone

Our own Linux operating system, for private use. Built on a Debian 13 (trixie)
core, with its own desktop written from scratch: window manager, panel,
launcher, desktop, terminal, boot splash and branding.

## What's in Keystone

| Part | What it is |
| --- | --- |
| **Keystone WM** (`keystone-wm`) | Our own X11 window manager: title bars, move/resize, min/max/close, snapping to the top to maximise, Alt+Tab, fullscreen video |
| **Desktop** (`keystone-desktop`) | Mountain-and-lake wallpapers drawn live (Alpine, Dusk, Ember, Forest), with a big clock, greeting and positive quote of the day. Right-click to change |
| **Top bar** (`keystone-topbar`) | Apps, the current window, date and time, Wi-Fi, sound, power |
| **Dock** (`keystone-dock`) | Floating glass dock with pinned apps, open apps and the Apps grid |
| **Apps menu** (`keystone-launcher`) | Glass panel with categories and search. Opens with the Super key |
| **Settings** (`keystone-settings`) | Appearance, dock apps and size, effects, Wi-Fi, sound, display resolution, keyboard layout, about. Saved in `~/.config/keystone/settings.ini` |
| **Login & lock screen** (`keystone-greeter`) | LightDM greeter with the landscape, clock and a glass login card; also the lock screen (Super+L, lid, idle) |
| **Notifications** (`keystone-notify`) | Pop-ups top-right; volume and brightness keys show a level bar (`keystone-osd`) |
| **Updater** (`keystone-update`, Settings > Updates) | Installs the latest Keystone from GitHub, plus Debian security updates |
| **Boot menus** | Keystone GRUB theme on the USB stick and on installed systems |
| **Terminal** (`keystone-terminal`) | Our own terminal app |
| **About** (`keystone-about`) | Version and system info |
| **Effects** | picom: shadows, rounded corners, fades, frosted glass (`/etc/xdg/picom.conf`) |
| **Boot splash** | Plymouth theme with a pulsing keystone |

Icons: Papirus. Font: Inter. Starter apps until we build our own: Firefox ESR, PCManFM (files), Mousepad (text).

## Installing Keystone on a computer

When running live, click **Install Keystone** (top-left of the desktop, or in the Apps menu).
The installer (Calamares, Keystone-branded) asks for language, keyboard, disk, your name and
password, then installs. Tick **Log in automatically** to go straight to the desktop.
Turn **Secure Boot** off in the computer's setup screen first.

## Keyboard shortcuts

| Keys | Does |
| --- | --- |
| Super | Apps menu |
| Ctrl+Alt+T | Terminal |
| Alt+Tab | Switch windows |
| Alt+F4 | Close window |
| Super+Up / Super+Down | Maximise / minimise |
| Super+D | Show desktop |
| Super+E | Files |
| Alt + drag | Move a window from anywhere |
| Alt + right-drag | Resize a window |

## Building

You don't need Linux to build it. GitHub does the work:

1. Push this repo to GitHub.
2. Go to **Actions → Build Keystone ISO → Run workflow** (it also runs on every push to `main`).
3. After about 20–30 minutes, open **Releases** and download `keystone-0.1.0-amd64.iso`.

Private repos get 2,000 free Actions minutes a month. Each build uses about 25–35 of them.

## Trying it in VirtualBox

1. **New** → Name `Keystone`, Type **Linux**, Version **Debian (64-bit)**.
2. 4 GB RAM, 2 CPUs, no hard disk needed (it runs live).
3. Settings → Display → Graphics Controller **VMSVGA**, Video Memory 128 MB.
4. Settings → Storage → click the empty optical drive → choose the `.iso`.
5. Start it. You'll see the Keystone splash, then the desktop.

The live user is `keystone`, password `live`, and it has `sudo`.
Changes are lost on reboot for now (installing to disk comes later).

## Layout

```
build.sh                         builds the ISO (Debian live-build)
VERSION                          version number
.github/workflows/build-iso.yml  GitHub Actions build + release
config/package-lists/            Debian packages included
config/hooks/normal/             branding steps run during the build
config/includes.chroot/          files copied straight into the OS
  usr/bin/keystone-*             our programs
  usr/lib/keystone/brand.py      colours + the arch logo
  usr/share/plymouth/themes/     boot splash
  etc/skel/                      the user's starting home folder
```

## Roadmap ideas

- Installer to put Keystone on a real disk (or USB with saved changes)
- Our own file manager, text editor and settings app
- Branded boot menu (GRUB) and login screen
- Bring in our own apps: Stillwater browser, Spindle music player, Folio notes
