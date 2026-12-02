import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// Stayin' Alive: apps you keep never die. Closing their window hides it and they keep running,
// so their notifications still arrive; only Quit here stops them. The icon sits in the bar's
// tray drawer, out of sight, with no counts or highlight: this is not a notification center.
// The list comes from `stayin-alive status --follow` (one JSON line per change); every action
// goes through the same tool.
BarWidget {
  id: root
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  readonly property string tool: String(Qt.resolvedUrl("bin/stayin-alive")).replace(/^file:\/\//, "")
  readonly property color foreground: bar ? bar.foreground : Commons.Color.foreground
  readonly property color dim: Qt.darker(foreground, 1.5)
  readonly property string fontFamily: bar ? bar.fontFamily : Style.font.family
  property var apps: []
  property bool popupOpen: false
  // Set when "Keep the app I was just using" found no desktop entry to start it from.
  property bool keepUnknown: false

  onPopupOpenChanged: if (!popupOpen) keepUnknown = false

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  function close() { popupOpen = false }

  // Names come from window titles and a user-editable file: plain text only, no markup.
  function clean(value, length) {
    return String(value === undefined || value === null ? "" : value)
      .replace(/[\u0000-\u001f\u007f-\u009f]+/g, " ").replace(/[<>]/g, "").trim().slice(0, length)
  }

  function take(line) {
    let d = null
    try { d = JSON.parse(line) } catch (e) { return }
    if (!d || !Array.isArray(d.apps)) return
    const list = []
    for (let i = 0; i < d.apps.length && list.length < 30; i++) {
      const a = d.apps[i]
      if (!a || !/^[a-z0-9][a-z0-9-]{0,40}$/.test(String(a.id))) continue
      list.push({
        id: String(a.id),
        name: root.clean(a.name, 40) || String(a.id),
        state: ["running", "starting", "quit"].indexOf(a.state) >= 0 ? a.state : "running"
      })
    }
    root.apps = list
  }

  function run(args) {
    Quickshell.execDetached(["python3", root.tool].concat(args))
  }

  Process {
    id: watcher
    command: ["python3", root.tool, "status", "--follow"]
    running: true
    stdout: SplitParser { onRead: function(line) { root.take(line) } }
    onExited: again.restart()
  }

  Timer { id: again; interval: 3000; onTriggered: watcher.running = true }

  // `keep` exits 3 when the app has no desktop entry: the popup stays open and says so.
  Process {
    id: keeper
    command: ["python3", root.tool, "keep"]
    onExited: function(exitCode, exitStatus) {
      if (exitCode === 3) root.keepUnknown = true
      else root.popupOpen = false
    }
  }

  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: ""
    labelText: ""
    active: false
    tooltipText: {
      const kept = root.apps.filter(a => a.state !== "quit").map(a => a.name)
      return kept.length === 0 ? strings.t("title") : strings.t("tooltip.kept").arg(kept.join(", "))
    }
    onPressed: function(mouseButton) { root.popupOpen = !root.popupOpen }
  }

  PopupCard {
    id: popup
    anchorItem: root
    owner: root
    bar: root.bar
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(330))
    contentHeight: popup.fittedContentHeight(column.implicitHeight)

    Column {
      id: column
      anchors.fill: parent
      spacing: Style.space(8)

      Text {
        textFormat: Text.PlainText
        text: strings.t("title")
        color: root.foreground
        font.family: root.fontFamily
        font.pixelSize: Style.font.body
        font.bold: true
      }

      Text {
        textFormat: Text.PlainText
        text: root.apps.length === 0 ? strings.t("empty") : strings.t("explain")
        color: root.dim
        font.family: root.fontFamily
        font.pixelSize: Style.font.caption
        wrapMode: Text.WordWrap
        width: parent.width
      }

      Repeater {
        model: root.apps
        delegate: Item {
          id: row
          required property var modelData
          width: column.width
          implicitHeight: 30

          Text {
            textFormat: Text.PlainText
            anchors.verticalCenter: parent.verticalCenter
            anchors.left: parent.left
            anchors.right: actions.left
            anchors.rightMargin: Style.space(8)
            text: row.modelData.state === "quit" ? strings.t("row.quit").arg(row.modelData.name) : row.modelData.name
            color: row.modelData.state === "quit" ? root.dim : root.foreground
            font.family: root.fontFamily
            font.pixelSize: Style.font.bodySmall
            elide: Text.ElideRight
          }

          Row {
            id: actions
            anchors.verticalCenter: parent.verticalCenter
            anchors.right: parent.right
            spacing: Style.space(6)

            Button {
              text: strings.t("show")
              foreground: root.foreground
              horizontalPadding: 8
              verticalPadding: 3
              fontSize: Style.font.bodySmall
              onClicked: { root.popupOpen = false; root.run(["show", row.modelData.id]) }
            }

            Button {
              text: row.modelData.state === "quit" ? strings.t("start") : strings.t("quit")
              foreground: root.foreground
              horizontalPadding: 8
              verticalPadding: 3
              fontSize: Style.font.bodySmall
              onClicked: root.run([row.modelData.state === "quit" ? "start" : "quit", row.modelData.id])
            }

            Button {
              iconText: ""
              tooltipText: strings.t("forget").arg(row.modelData.name)
              foreground: root.dim
              horizontalPadding: 6
              verticalPadding: 3
              iconSize: Style.font.bodySmall
              onClicked: root.run(["forget", row.modelData.id])
            }
          }
        }
      }

      Button {
        text: strings.t("keep")
        iconText: ""
        foreground: root.foreground
        horizontalPadding: 8
        verticalPadding: 4
        fontSize: Style.font.bodySmall
        iconSize: Style.font.bodySmall
        onClicked: {
          root.keepUnknown = false
          if (!keeper.running) keeper.running = true
        }
      }

      Text {
        visible: root.keepUnknown
        textFormat: Text.PlainText
        text: strings.t("keep.unknown")
        color: root.dim
        font.family: root.fontFamily
        font.pixelSize: Style.font.caption
        wrapMode: Text.WordWrap
        width: parent.width
      }
    }
  }
}
