"""Suggestion state and request lifecycle.

One ``_State`` per view tracks the currently displayed suggestion. Every
trigger bumps ``generation``; responses arriving for an older generation or
for a changed buffer are dropped, which gives us debouncing and cancelling
of stale requests without locks.
"""

import threading

import sublime

from . import backends, ghost

SETTINGS_FILE = "LineCompletion.sublime-settings"

_states = {}
_backend = None
_backend_name = None


def settings():
    return sublime.load_settings(SETTINGS_FILE)


class _State:
    def __init__(self, view):
        self.ghost = ghost.GhostText(view)
        self.text = None  # currently displayed suggestion
        self.shown_at = None  # buffer position the suggestion was shown at
        self.generation = 0
        self.suppress_until_change = -1


def _state_for(view):
    return _states.setdefault(view.id(), _State(view))


def _get_backend(cfg):
    global _backend, _backend_name
    name = cfg.get("backend", "llama")
    if _backend is None or name != _backend_name:
        _backend = backends.create(cfg)
        _backend_name = name
    return _backend


def visible(view):
    state = _states.get(view.id())
    return state is not None and state.text is not None


def dismiss(view):
    state = _states.get(view.id())
    if state is None:
        return
    state.generation += 1
    if state.text is not None:
        state.text = None
        state.shown_at = None
        state.ghost.hide()


def forget(view):
    _states.pop(view.id(), None)


def cursor_moved(view):
    state = _states.get(view.id())
    if state is None or state.text is None:
        return
    selection = view.sel()
    if len(selection) != 1 or not selection[0].empty() or selection[0].b != state.shown_at:
        dismiss(view)


def accept_text(view, first_line_only=False):
    """Return the suggestion to insert, or None if there is none."""
    state = _states.get(view.id())
    if state is None or state.text is None:
        return None
    text = state.text.split("\n", 1)[0] if first_line_only else state.text
    return text or None


def suppress_next_trigger(view):
    """Skip the auto trigger caused by our own insert (called after accept)."""
    _state_for(view).suppress_until_change = view.change_count()


def maybe_trigger(view, manual=False):
    cfg = settings()
    if not cfg.get("enabled", True):
        return
    if not manual and not cfg.get("auto_trigger", True):
        return
    if view.settings().get("is_widget") or view.is_read_only():
        return
    selection = view.sel()
    if len(selection) != 1 or not selection[0].empty():
        dismiss(view)
        return
    pt = selection[0].b
    rest_of_line = sublime.Region(pt, view.line(pt).b)
    if not manual and view.substr(rest_of_line).strip():
        dismiss(view)  # only complete at the (visual) end of a line
        return

    state = _state_for(view)
    if not manual and view.change_count() <= state.suppress_until_change:
        return
    dismiss(view)  # hide a stale suggestion right away
    state.generation += 1
    generation = state.generation
    change_count = view.change_count()
    delay = 0 if manual else int(cfg.get("debounce_ms", 150))
    sublime.set_timeout_async(lambda: _request(view, pt, generation, change_count), delay)


def _request(view, pt, generation, change_count):
    state = _states.get(view.id())
    if state is None or state.generation != generation:
        return
    if not view.is_valid() or view.change_count() != change_count:
        return

    cfg = settings()
    context = int(cfg.get("context_chars", 4000))
    prefix = view.substr(sublime.Region(max(0, pt - context), pt))
    suffix = view.substr(sublime.Region(pt, min(view.size(), pt + context // 2)))
    backend = _get_backend(cfg)
    max_lines = int(cfg.get("max_lines", 6))
    cursor_line = view.substr(view.line(pt))
    base_indent = len(cursor_line) - len(cursor_line.lstrip())

    def worker():
        text = _clean(backend.complete(prefix, suffix), max_lines, base_indent)
        if text is None:
            return
        sublime.set_timeout(lambda: _show(view, pt, generation, change_count, text))

    threading.Thread(target=worker, daemon=True).start()


def _clean(text, max_lines, base_indent):
    if not text:
        return None
    lines = text.split("\n")
    kept = [lines[0]]  # continues the cursor line
    for line in lines[1:max_lines]:
        if not line.strip():
            break  # stop at the first blank line
        indent = len(line) - len(line.lstrip())
        if indent < base_indent:
            break  # dedent below the cursor line: suggestion left the scope
        kept.append(line)
    text = "\n".join(kept).rstrip()
    return text or None


def _show(view, pt, generation, change_count, text):
    state = _states.get(view.id())
    if state is None or state.generation != generation:
        return
    if not view.is_valid() or view.change_count() != change_count:
        return
    selection = view.sel()
    if len(selection) != 1 or not selection[0].empty() or selection[0].b != pt:
        return
    state.text = text
    state.shown_at = pt
    state.ghost.show(pt, text)
