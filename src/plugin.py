import sublime
import sublime_plugin

from . import completion


class LineCompletionListener(sublime_plugin.EventListener):
    def on_modified_async(self, view):
        completion.maybe_trigger(view)

    def on_selection_modified_async(self, view):
        completion.cursor_moved(view)

    def on_deactivated_async(self, view):
        completion.dismiss(view)

    def on_close(self, view):
        completion.forget(view)

    def on_query_context(self, view, key, operator, operand, match_all):
        if key != "line_completion_visible":
            return None
        visible = completion.visible(view)
        if operator == sublime.OP_EQUAL:
            return visible == operand
        if operator == sublime.OP_NOT_EQUAL:
            return visible != operand
        return None


class LineCompletionAcceptCommand(sublime_plugin.TextCommand):
    def run(self, edit, first_line_only=False):
        text = completion.accept_text(self.view, first_line_only)
        if text is None:
            return
        pt = self.view.sel()[0].b
        completion.dismiss(self.view)
        end = pt + self.view.insert(edit, pt, text)
        selection = self.view.sel()
        selection.clear()
        selection.add(sublime.Region(end))
        completion.suppress_next_trigger(self.view)


class LineCompletionDismissCommand(sublime_plugin.TextCommand):
    def run(self, edit):
        completion.dismiss(self.view)


class LineCompletionTriggerCommand(sublime_plugin.TextCommand):
    def run(self, edit):
        completion.maybe_trigger(self.view, manual=True)
