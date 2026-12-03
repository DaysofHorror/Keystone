"""The recording engine behind KeyOBS: builds and runs the ffmpeg command.

No GTK here, so it can be tested on its own.
"""
import json
import os
import shutil
import signal
import subprocess
import time

CACHE = os.path.expanduser("~/.cache/keyobs")
STATE = os.path.join(CACHE, "state.json")
LOG = os.path.join(CACHE, "last-recording.log")


def videos_folder():
    base = os.path.expanduser("~/Videos")
    try:
        out = subprocess.run(["xdg-user-dir", "VIDEOS"], capture_output=True, text=True,
                             timeout=3).stdout.strip()
        if out and out != os.path.expanduser("~"):
            base = out
    except (OSError, subprocess.SubprocessError):
        pass
    return os.path.join(base, "KeyOBS")


def file_name(when=None):
    """UK style: 'Recording 3-12-26 21.30.05'."""
    t = time.localtime(when)
    return f"Recording {t.tm_mday}-{t.tm_mon}-{t.tm_year % 100:02d} " + \
        time.strftime("%H.%M.%S", t)


def _pactl(*args):
    if not shutil.which("pactl"):
        return None
    try:
        p = subprocess.run(["pactl", *args], capture_output=True, text=True, timeout=4)
    except (OSError, subprocess.SubprocessError):
        return None
    return p.stdout if p.returncode == 0 else None


def computer_sound_source():
    """The 'monitor' of the speakers/headphones: everything the computer is playing."""
    sink = _pactl("get-default-sink")
    if sink and sink.strip():
        return sink.strip() + ".monitor"
    return "@DEFAULT_MONITOR@"


def microphones():
    """-> [(name, description)] of real inputs (not speaker monitors)."""
    out = _pactl("--format=json", "list", "sources")
    mics = []
    if out:
        try:
            for s in json.loads(out):
                name = s.get("name", "")
                if name.endswith(".monitor") or s.get("monitor_of_sink") not in (None, "n/a", ""):
                    continue
                mics.append((name, s.get("description") or name))
        except ValueError:
            pass
    if not mics:
        out = _pactl("list", "short", "sources") or ""
        for line in out.splitlines():
            parts = line.split("\t")
            if len(parts) > 1 and not parts[1].endswith(".monitor"):
                mics.append((parts[1], parts[1]))
    return mics


def even(n):
    return max(2, int(n) // 2 * 2)


def build_command(opts, out_path):
    """opts: display, x, y, w, h, fps, pointer, computer_sound, mic (name or None),
    small (scale to 720 lines), audio_test (use silent test audio instead of the
    sound server, for automatic tests)."""
    w, h = even(opts["w"]), even(opts["h"])
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-nostats", "-y"]
    cmd += ["-thread_queue_size", "1024", "-f", "x11grab",
            "-framerate", str(opts.get("fps", 30)),
            "-draw_mouse", "1" if opts.get("pointer", True) else "0",
            "-video_size", f"{w}x{h}",
            "-i", f"{opts.get('display', os.environ.get('DISPLAY', ':0'))}+{opts['x']},{opts['y']}"]
    audio_inputs = []
    sources = []
    if opts.get("computer_sound", True):
        sources.append(computer_sound_source())
    if opts.get("mic"):
        sources.append(opts["mic"])
    for src in sources:
        if opts.get("audio_test"):
            cmd += ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000"]
        else:
            cmd += ["-thread_queue_size", "1024", "-f", "pulse", "-sample_rate", "48000",
                    "-channels", "2", "-i", src]
        audio_inputs.append(len(audio_inputs) + 1)

    vf = []
    if opts.get("small") and h > 720:
        vf.append("scale=-2:720:flags=fast_bilinear")
    vf.append("format=yuv420p")
    filters = [f"[0:v]{','.join(vf)}[v]"]
    if len(audio_inputs) == 2:
        filters.append("[1:a][2:a]amix=inputs=2:duration=longest:normalize=0,"
                       "aresample=async=1000[a]")
    elif len(audio_inputs) == 1:
        filters.append("[1:a]aresample=async=1000[a]")
    cmd += ["-filter_complex", ";".join(filters), "-map", "[v]"]
    if audio_inputs:
        cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "21",
            "-g", str(int(opts.get("fps", 30)) * 2), out_path]
    return cmd


class Recorder:
    """Runs one recording. Records to .mkv (safe if anything crashes), then
    turns it into a normal .mp4 when stopped."""

    def __init__(self, opts, folder=None):
        self.opts = opts
        self.folder = folder or videos_folder()
        self.proc = None
        self.started = None
        self.base = None
        self.log = None

    @property
    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self):
        os.makedirs(self.folder, exist_ok=True)
        os.makedirs(CACHE, exist_ok=True)
        self.base = os.path.join(self.folder, file_name())
        self.mkv = self.base + ".mkv"
        cmd = build_command(self.opts, self.mkv)
        self.log = open(LOG, "w")
        self.log.write(" ".join(cmd) + "\n\n")
        self.log.flush()
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                     stderr=self.log)
        self.started = time.time()
        with open(STATE, "w") as f:
            json.dump({"pid": os.getpid(), "start": self.started}, f)

    def elapsed(self):
        return time.time() - self.started if self.started else 0

    def stop(self):
        """Stop and finish the file. Returns (path or None, error text)."""
        clear_state()
        if self.proc is None:
            return None, "Not recording."
        if self.proc.poll() is None:
            try:
                self.proc.stdin.write(b"q")
                self.proc.stdin.flush()
                self.proc.stdin.close()
            except (BrokenPipeError, OSError):
                pass
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.proc.send_signal(signal.SIGINT)
                try:
                    self.proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
        if self.log:
            self.log.close()
        if not os.path.exists(self.mkv) or os.path.getsize(self.mkv) < 1024:
            return None, last_log_lines()
        mp4 = self.base + ".mp4"
        r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", self.mkv,
                            "-c", "copy", "-movflags", "+faststart", mp4],
                           capture_output=True, text=True)
        if r.returncode == 0 and os.path.exists(mp4) and os.path.getsize(mp4) > 0:
            os.remove(self.mkv)
            return mp4, ""
        return self.mkv, ""  # the .mkv is still a perfectly good video

    def failed_early(self):
        """True if ffmpeg stopped by itself (e.g. no sound device)."""
        return self.proc is not None and self.proc.poll() is not None


def clear_state():
    try:
        os.remove(STATE)
    except OSError:
        pass


def recording_state():
    """For the top bar: start time of a running recording, or None."""
    try:
        with open(STATE) as f:
            st = json.load(f)
        os.kill(int(st["pid"]), 0)
        return float(st["start"])
    except (OSError, ValueError, KeyError):
        return None


def last_log_lines(n=8):
    try:
        with open(LOG) as f:
            lines = [ln for ln in f.read().splitlines()[2:] if ln.strip()]
        return "\n".join(lines[-n:])
    except OSError:
        return ""


def recent_recordings(folder=None, n=6):
    folder = folder or videos_folder()
    if not os.path.isdir(folder):
        return []
    files = [os.path.join(folder, f) for f in os.listdir(folder)
             if f.lower().endswith((".mp4", ".mkv"))]
    return sorted(files, key=os.path.getmtime, reverse=True)[:n]


def free_space(folder=None):
    folder = folder or videos_folder()
    path = folder
    while not os.path.exists(path):
        path = os.path.dirname(path)
    return shutil.disk_usage(path).free


def duration_text(seconds):
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
