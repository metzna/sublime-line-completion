import sys

prefix = __package__ + "."  # type: ignore # Don't clear the base package
for module_name in [name for name in sys.modules if name.startswith(prefix) and name != __name__]:
    del sys.modules[module_name]


from .src.plugin import (  # noqa: F401, E402
    LineCompletionAcceptCommand,
    LineCompletionDismissCommand,
    LineCompletionListener,
    LineCompletionTriggerCommand,
)


def plugin_loaded():
    from .src import server

    server.autostart()


def plugin_unloaded():
    from .src import server

    server.stop()
