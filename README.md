# Stayin' Alive

Apps you keep never die. Closing their window hides it instead of quitting, so the app keeps
running and its notifications keep arriving. Click a notification, or press the app's key, and
the window comes back to the workspace you're on.

A Quickshell plugin for **Omarchy** (the Quattro shell). It suits chat and mail apps you want
to hear from all day without keeping their windows on screen: Slack, WhatsApp, Gmail, Signal,
Discord, and the like, as web apps or native apps.

<img src="preview.png" alt="The Stayin' Alive popup listing kept apps, each with Show, Quit and a forget button" width="420">

## What it does

- **Close hides.** Super+W on a kept app moves its window out of sight (to a special workspace
  nothing shows). The app keeps running. Anything you don't keep closes as usual.
- **Comes back when needed.** A notification click, the app's key, or anything else that focuses
  a hidden window brings it to your current workspace.
- **Never dies.** If a kept app's last window goes away (it crashed, or you quit it from inside
  the app), it starts again hidden about two seconds later. Only **Quit** in the popup stops it.
- **Starts with you.** At login, kept apps start hidden.
- **Out of the way.** A heart icon in the bar's tray drawer, with no counts, badges, or
  highlights. Its popup lists your kept apps with **Show**, **Quit** (or **Start**), and **×** to
  stop keeping one, plus **Keep the app I was just using**.

## Install

```bash
omarchy plugin add https://github.com/ja-818/omarchy-stayin-alive --enable
```

The icon lands in the bar's tray drawer. Then make Super+W hide kept apps instead of closing
them: add these lines to `~/.config/hypr/bindings.lua`.

```lua
-- Stayin' Alive: closing a kept app's window hides it (a normal close if the plugin is gone).
o.rebind("SUPER + W", "Close window", "~/.config/omarchy/plugins/ja818.stayin-alive/bin/stayin-alive close || hyprctl dispatch 'hl.dsp.window.close()'")
o.rebind("SUPER + Q", "Close window", "~/.config/omarchy/plugins/ja818.stayin-alive/bin/stayin-alive close || hyprctl dispatch 'hl.dsp.window.close()'")
```

Then check them with `hyprctl reload && hyprctl configerrors`. Omarchy binds both keys to
*Close window*; take the Super+Q line out if you use that key for something else. The plugin
never edits your Hyprland config itself.

## Keep an app

1. Open the app and use it for a moment, so its window has focus.
2. Open the bar's tray drawer and click the heart icon.
3. Click **Keep the app I was just using**.

From then on Super+W hides it. Web apps made with Omarchy's *Web Apps* (or
`omarchy-launch-webapp`) are recognised from their window and started the same way, in the same
browser profile. Native apps are started from their desktop entry's `Exec` line.

An app with no desktop entry can't be kept from the popup: it says so, and you add the app to
[the list](#the-list) by hand with the command that starts it. Stayin' Alive never records the
command line of a running process, because arguments can carry tokens, passwords, or private file
paths.

## The list

Kept apps live in `~/.config/omarchy/stayin-alive.json`, which starts empty. You can edit it by
hand:

```json
{
  "apps": [
    {"id": "slack", "name": "Slack",
     "class": "^chrome-app\\.slack\\.com__client-Default$",
     "launch": "omarchy-launch-webapp https://app.slack.com/client --profile-directory=Default"},
    {"id": "signal", "name": "Signal", "class": "^signal$", "launch": "signal-desktop"}
  ]
}
```

- `id`: lowercase letters, digits and dashes.
- `class`: a regular expression for the window class (`hyprctl clients` shows it).
- `launch`: the shell command that starts the app.

## Command line

Everything the popup does is one command away. The tool lives inside the plugin and need not be
on your `PATH`:

```bash
sa=~/.config/omarchy/plugins/ja818.stayin-alive/bin/stayin-alive

"$sa" status        # the list, as JSON
"$sa" keep          # keep the focused app
"$sa" show slack    # bring it here (starting it if needed)
"$sa" quit slack    # really stop it, until you show or start it again
"$sa" start slack   # start it hidden
"$sa" forget slack  # stop keeping it; its hidden windows come back
"$sa" release       # bring every hidden window back
```

## How it works

- The plugin's service runs `bin/stayin-alive daemon` while the plugin is enabled. It listens to
  Hyprland's event socket: it hides the first window of an app it started, starts a kept app
  again when its last window closes, and brings a hidden window over when something focuses it.
- There is no systemd unit and nothing to install: the daemon lives and dies with the shell. While
  the shell restarts (a few seconds), a kept app that dies is started again once it's back.
- No network access, no root. No sudo or pkexec is required.
- Files: the list at `~/.config/omarchy/stayin-alive.json`, written owner-only (`0600`; a list
  an older version left readable by others is tightened), and quit flags in
  `$XDG_RUNTIME_DIR/stayin-alive/` (owner-only, cleared at logout).

## Requirements

- Omarchy with the Quickshell-based shell (Quattro).
- Python 3, which Omarchy installs.
- A Chromium-based browser for web apps, as Omarchy's web apps already need.

## Remove

1. Take the Stayin' Alive lines out of `~/.config/hypr/bindings.lua`, then
   `hyprctl reload && hyprctl configerrors`. (Forget this and the keys still work: the lines fall
   back to a normal close once the plugin is gone.)
2. Remove the plugin. Its hidden windows come back to your workspace by themselves, and the daemon
   stops.

   ```bash
   omarchy plugin remove ja818.stayin-alive
   ```

3. Optionally delete the list: `rm ~/.config/omarchy/stayin-alive.json`.

Turning the plugin off (`omarchy plugin disable ja818.stayin-alive`) also brings hidden windows
back and stops the daemon.

## Development

```bash
python3 -m unittest discover -s tests   # engine tests; never touch Hyprland or your config
omarchy plugin validate .
tools/render-preview                    # redraw preview.png offscreen with your current theme
```

## License

MIT. See [LICENSE](LICENSE).
