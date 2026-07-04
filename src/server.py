"""Start/stop the bundled llama-server together with the plugin.

The server is spawned as a child of Sublime's plugin host. ``stop()`` is
called from ``plugin_unloaded`` (package disabled/removed). For the cases
where Sublime exits without unloading plugins (quit, crash, kill) the
child sets PR_SET_PDEATHSIG, so the kernel sends it SIGTERM as soon as
the plugin host is gone.

A pidfile lets a reloaded plugin (which loses the Popen handle) take
ownership of a server it started earlier.
"""

import ctypes
import os
import signal
import subprocess
import urllib.error
import urllib.parse
import urllib.request

import sublime

from .completion import settings

_PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PIDFILE = os.path.join(_PACKAGE_DIR, ".server.pid")
_LOGFILE = os.path.join(_PACKAGE_DIR, "server.log")

_process = None


def autostart():
    if not settings().get("manage_server", True):
        return
    if settings().get("backend") == "fake":
        return
    sublime.set_timeout_async(_start, 0)


def stop():
    global _process
    process = _process
    _process = None
    if process is not None and process.poll() is None:
        _shutdown(process)
    else:
        _kill_from_pidfile()
    _remove_pidfile()


def _endpoint():
    return settings().get("endpoint", "http://127.0.0.1:8012").rstrip("/")


def _health(timeout=0.5):
    """Return "ready", "loading" or "down"."""
    try:
        with urllib.request.urlopen(_endpoint() + "/health", timeout=timeout):
            return "ready"
    except urllib.error.HTTPError:
        return "loading"  # port is served, model still loading
    except OSError:
        return "down"


def _model_path():
    directory = os.path.join(_PACKAGE_DIR, "models")
    if not os.path.isdir(directory):
        return None
    for name in sorted(os.listdir(directory)):
        if name.endswith(".gguf"):
            return os.path.join(directory, name)
    return None


def _die_with_parent():
    # PR_SET_PDEATHSIG = 1: SIGTERM when the parent (plugin host) exits
    try:
        ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGTERM, 0, 0, 0)
    except Exception:
        pass


def _start():
    global _process
    if _process is not None and _process.poll() is None:
        return
    if _health() != "down":
        return  # already running (earlier plugin load or manual serve.sh)

    cfg = settings()
    binary = os.path.join(_PACKAGE_DIR, cfg.get("server_binary", "bin/llama-server"))
    model_name = cfg.get("server_model")
    model = os.path.join(_PACKAGE_DIR, model_name) if model_name else _model_path()
    if not os.path.exists(binary) or model is None or not os.path.exists(model):
        sublime.status_message(
            "LineCompletion: server binary or model missing, see README"
        )
        return

    port = urllib.parse.urlparse(_endpoint()).port or 8012
    env = os.environ.copy()
    bin_dir = os.path.dirname(binary)
    env["LD_LIBRARY_PATH"] = bin_dir + os.pathsep + env.get("LD_LIBRARY_PATH", "")
    with open(_LOGFILE, "wb") as log:
        _process = subprocess.Popen(
            [
                binary,
                "-m", model,
                "--port", str(port),
                "--ctx-size", "4096",
                "--cache-reuse", "256",
            ] + [str(arg) for arg in cfg.get("server_args", [])],
            stdout=log,
            stderr=subprocess.STDOUT,
            env=env,
            preexec_fn=_die_with_parent,
        )
    _write_pidfile(_process.pid)
    sublime.status_message("LineCompletion: starting model server ...")
    _poll_ready(30)


def _poll_ready(attempts):
    process = _process
    if process is None:
        return
    if process.poll() is not None:
        sublime.status_message(
            "LineCompletion: model server exited, see server.log in the package"
        )
        return
    if _health() == "ready":
        sublime.status_message("LineCompletion: model server ready")
        return
    if attempts > 0:
        sublime.set_timeout_async(lambda: _poll_ready(attempts - 1), 1000)


def _shutdown(process):
    process.terminate()
    try:
        process.wait(3)
    except subprocess.TimeoutExpired:
        process.kill()
        try:
            process.wait(1)
        except subprocess.TimeoutExpired:
            pass


def _kill_from_pidfile():
    """Kill a server started by a previous load of this plugin."""
    try:
        with open(_PIDFILE) as handle:
            pid = int(handle.read().strip())
        with open("/proc/{}/cmdline".format(pid), "rb") as handle:
            cmdline = handle.read()
    except (OSError, ValueError):
        return
    if b"llama-server" not in cmdline:
        return  # pid was recycled by an unrelated process
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        pass


def _write_pidfile(pid):
    try:
        with open(_PIDFILE, "w") as handle:
            handle.write(str(pid))
    except OSError:
        pass


def _remove_pidfile():
    try:
        os.remove(_PIDFILE)
    except OSError:
        pass
