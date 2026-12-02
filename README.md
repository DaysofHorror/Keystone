# Keystone

Our own Linux operating system, for private use. Built on a Debian 13 (trixie)
core, with its own desktop written from scratch: window manager, panel,
launcher, desktop, terminal, boot splash and branding.

## What's in 0.1

| Part | What it is |
| --- | --- |
| **Keystone WM** (`keystone-wm`) | Our own X11 window manager: title bars, move/resize, min/max/close, snapping to the top to maximise, Alt+Tab, fullscreen video |
| **Panel** (`keystone-panel`) | Taskbar: Apps button, open windows with icons, Wi-Fi, sound, clock, power menu |
| **Launcher** (`keystone-launcher`) | Apps menu with search. Opens with the Super key |
| **Desktop** (`keystone-desktop`) | Wallpaper drawn live with the Keystone arch, shortcuts, and 4 colour styles (right-click) |
| **Terminal** (`keystone-terminal`) | Our own terminal app |
| **About** (`keystone-about`) | Version and system info |
| **Boot splash** | Plymouth theme with a pulsing keystone |

Starter apps until we build our own: Firefox ESR, PCManFM (files), Mousepad (text).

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
