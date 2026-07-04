"""Completion backends.

``FakeBackend`` returns canned suggestions so the phantom UI can be
developed and tested without a model. ``LlamaCppBackend`` talks to a local
llama-server (llama.cpp) via its fill-in-the-middle ``/infill`` endpoint.

``complete()`` blocks and is expected to be called from a worker thread.
"""

import json
import urllib.error
import urllib.request

import sublime


class FakeBackend:
    def complete(self, prefix, suffix):
        line = prefix.rsplit("\n", 1)[-1]
        stripped = line.strip()
        if not stripped:
            return None
        indent = line[: len(line) - len(line.lstrip())]
        if stripped.endswith(":"):
            body = indent + "    "
            return "\n" + body + 'print("ghost")\n' + body + "return None"
        return "  # ghost: fake suggestion"


class LlamaCppBackend:
    def __init__(self, settings):
        self.endpoint = settings.get("endpoint", "http://127.0.0.1:8012").rstrip("/")
        self.max_tokens = int(settings.get("max_tokens", 64))
        self._warned = False

    def complete(self, prefix, suffix):
        payload = json.dumps(
            {
                "input_prefix": prefix,
                "input_suffix": suffix,
                "n_predict": self.max_tokens,
                "temperature": 0.1,
                "cache_prompt": True,
                "stream": False,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            self.endpoint + "/infill",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=5.0) as response:
                body = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError):
            self._warn_once()
            return None
        return body.get("content") or None

    def _warn_once(self):
        if self._warned:
            return
        self._warned = True
        sublime.status_message(
            "LineCompletion: llama-server not reachable at {} (see server.log)".format(
                self.endpoint
            )
        )


def create(settings):
    if settings.get("backend") == "fake":
        return FakeBackend()
    return LlamaCppBackend(settings)
