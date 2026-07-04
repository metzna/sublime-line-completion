# LineCompletion

Local AI line completion for Sublime Text, in the spirit of JetBrains'
Full Line Code Completion: a small code model runs on your own machine,
its suggestion is shown as gray ghost text behind the cursor, Tab accepts
it. No cloud, no account, works offline.

## How it works

- **Model**: Qwen2.5-Coder-1.5B (Q4_K_M GGUF, ~1 GB) in `models/`, served
  by llama.cpp's `llama-server` (Vulkan build in `bin-vulkan/`, all layers
  offloaded to the GPU) on port 8012. The plugin talks to its
  fill-in-the-middle `/infill` endpoint, sending the text before and after
  the cursor. A CPU build (`bin/`) and a 0.5B model are kept as fallback,
  selectable via the `server_*` settings.
- **Server lifecycle**: the plugin starts the server when Sublime starts
  and stops it when the package is disabled (`plugin_unloaded`). The child
  process sets `PR_SET_PDEATHSIG`, so it also dies when Sublime quits or
  crashes. A pidfile (`.server.pid`) lets a reloaded plugin re-own a
  server it started earlier; a server that is already running (e.g. from
  `./serve.sh`) is detected and left alone. Server output goes to
  `server.log`.
- **UI**: the first suggestion line is an inline phantom behind the
  cursor, further lines are a block phantom below the current line (the
  following buffer lines are pushed down, like VS Code's multi-line ghost
  text).
- **Trigger**: debounced on modification when the cursor is at the end of
  a line; stale responses (buffer changed, cursor moved) are dropped.
- **Post-processing**: the raw model output is trimmed — at the first
  blank line, after `max_lines`, and at the first line that is indented
  less than the cursor line (the suggestion left the current scope; this
  also cuts off the repetition loops small models tend to fall into).

## Setup

1. Symlink this directory into Sublime's `Packages/` as `LineCompletion`.
2. Fetch the binaries and a model (not in git):
   - server: `llama-<build>-bin-ubuntu-vulkan-x64.tar.gz` (and optionally
     the plain `-x64` CPU build into `bin/`) from
     https://github.com/ggml-org/llama.cpp/releases, extracted into
     `bin-vulkan/`
   - model: `Qwen2.5-Coder-1.5B.Q4_K_M.gguf`
     (e.g. from `mradermacher/Qwen2.5-Coder-1.5B-GGUF` on Hugging Face)
     into `models/`
3. Restart Sublime and type code. The status bar shows
   "model server ready" once completions are available.

`./serve.sh` starts the same server manually, e.g. for debugging.

## Keys

| Key          | Action                              |
| ------------ | ----------------------------------- |
| `tab`        | accept suggestion (while visible)   |
| `ctrl+right` | accept first line only              |
| `escape`     | dismiss suggestion                  |
| `alt+\`      | trigger manually (also mid-line)    |

## Settings

See `LineCompletion.sublime-settings`: backend and endpoint, server
binary/model/args, debounce, context size, suggestion length. Set
`"backend": "fake"` to test the phantom UI without a model server, or
`"manage_server": false` if you run your own server.

## Status / ideas

Working prototype. Known gaps:

- Auto-trigger requires an empty rest of line, which rarely holds in
  brace languages with auto-paired `)`/`}` after the cursor — allow a
  closers-only rest of line instead.
- Suggestions are not syntax-checked; TreeEnhancer's completion engine
  could validate or repair them.
- No prefix consumption while typing (every keystroke re-requests) and
  no word-wise accept.
