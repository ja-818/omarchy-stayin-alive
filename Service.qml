import QtQuick
import Quickshell
import Quickshell.Io

// Runs the Stayin' Alive daemon for as long as the plugin is enabled: it starts kept apps hidden
// at login, starts a kept app again if its last window dies, and brings a hidden window to the
// current workspace when something focuses it. No systemd unit, nothing installed: the daemon
// lives and dies with this service, so disabling or removing the plugin stops it.
Item {
  id: root

  // Injected by the shell's service loader.
  property var shell: null
  property var manifest: null

  readonly property string tool: String(Qt.resolvedUrl("bin/stayin-alive")).replace(/^file:\/\//, "")
  property int quickExits: 0
  property bool stopping: false

  Process {
    id: daemon
    command: ["python3", root.tool, "daemon"]
    running: true

    property double startedAt: 0
    onStarted: startedAt = Date.now()
    stderr: SplitParser {
      onRead: function(line) { console.warn("stayin-alive: " + String(line).slice(0, 300)) }
    }
    onExited: function(exitCode, exitStatus) {
      if (root.stopping) return
      // Like Restart=always, with a back-off if it keeps failing straight away.
      root.quickExits = Date.now() - startedAt < 10000 ? Math.min(root.quickExits + 1, 6) : 0
      again.interval = 2000 * Math.pow(2, root.quickExits)
      again.restart()
    }
  }

  Timer {
    id: again
    onTriggered: if (!root.stopping) daemon.running = true
  }

  // Unloading is a reload, a shell restart, or the plugin being turned off or removed. In the
  // last two cases nothing should stay hidden: this asks the tool to check, in a few seconds,
  // whether the plugin is still on, and to bring hidden windows back if it isn't.
  Component.onDestruction: {
    root.stopping = true
    Quickshell.execDetached(["python3", root.tool, "release-if-disabled"])
  }
}
