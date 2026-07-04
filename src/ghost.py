"""Render a suggestion as gray "ghost text" phantoms.

The first suggestion line is drawn inline right behind the cursor, any
further lines as a block phantom below the current line (this pushes the
following buffer lines down, same as VS Code's multi-line ghost text).
"""

import html

import sublime

_STYLE = "color: color(var(--foreground) alpha(0.40)); font-style: italic;"


def _escape(line):
    text = html.escape(line, quote=False)
    text = text.replace("\t", " " * 4)
    # minihtml collapses runs of regular spaces, so keep indentation with nbsp
    return text.replace(" ", " ")


class GhostText:
    """Owns the phantoms that display one suggestion in one view."""

    def __init__(self, view):
        self._inline = sublime.PhantomSet(view, "line_completion_inline")
        self._block = sublime.PhantomSet(view, "line_completion_block")

    def show(self, pt, text):
        region = sublime.Region(pt, pt)
        lines = text.split("\n")

        inline = []
        if lines[0]:
            content = '<span style="{}">{}</span>'.format(_STYLE, _escape(lines[0]))
            inline.append(sublime.Phantom(region, content, sublime.LAYOUT_INLINE))

        block = []
        if len(lines) > 1:
            rows = "".join(
                '<div style="{}">{}</div>'.format(_STYLE, _escape(line) or " ")
                for line in lines[1:]
            )
            block.append(sublime.Phantom(region, rows, sublime.LAYOUT_BLOCK))

        self._inline.update(inline)
        self._block.update(block)

    def hide(self):
        self._inline.update([])
        self._block.update([])
