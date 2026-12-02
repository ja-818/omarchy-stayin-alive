import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui

ShellRoot {
  FloatingWindow {
    id: win
    implicitWidth: card.width
    implicitHeight: card.height
    color: "transparent"

    Rectangle {
      id: card
      readonly property int pad: Style.spacing.popupPadding
      width: Style.space(330) + pad * 2
      height: column.implicitHeight + pad * 2
      color: Commons.Color.popups.background
      border.color: Commons.Color.popups.border
      border.width: Math.max(1, Style.space(2))
      readonly property color foreground: Commons.Color.popups.text
      readonly property color dim: Qt.darker(foreground, 1.5)

      Column {
        id: column
        x: card.pad; y: card.pad
        width: Style.space(330)
        spacing: Style.space(8)
        Text { textFormat: Text.PlainText; text: "Stayin' Alive"; color: card.foreground; font.family: Style.font.family; font.pixelSize: Style.font.body; font.bold: true }
        Text { textFormat: Text.PlainText; text: "These keep running after you close them, so you still get their notifications. Quit stops one for real."; color: card.dim; font.family: Style.font.family; font.pixelSize: Style.font.caption; wrapMode: Text.WordWrap; width: parent.width }
        Repeater {
          model: [{n: "Slack", q: false}, {n: "WhatsApp", q: false}, {n: "Gmail", q: false}, {n: "Google Calendar", q: true}]
          delegate: Item {
            required property var modelData
            width: column.width; implicitHeight: 30
            Text { textFormat: Text.PlainText; anchors.verticalCenter: parent.verticalCenter; text: modelData.q ? modelData.n + " (quit)" : modelData.n; color: modelData.q ? card.dim : card.foreground; font.family: Style.font.family; font.pixelSize: Style.font.bodySmall }
            Row {
              anchors.verticalCenter: parent.verticalCenter; anchors.right: parent.right; spacing: Style.space(6)
              Button { text: "Show"; foreground: card.foreground; horizontalPadding: 8; verticalPadding: 3; fontSize: Style.font.bodySmall }
              Button { text: modelData.q ? "Start" : "Quit"; foreground: card.foreground; horizontalPadding: 8; verticalPadding: 3; fontSize: Style.font.bodySmall }
              Button { iconText: ""; foreground: card.dim; horizontalPadding: 6; verticalPadding: 3; iconSize: Style.font.bodySmall }
            }
          }
        }
        Button { text: "Keep the app I was just using"; iconText: ""; foreground: card.foreground; horizontalPadding: 8; verticalPadding: 4; fontSize: Style.font.bodySmall; iconSize: Style.font.bodySmall }
      }
    }

    Timer {
      interval: 1500; running: true
      onTriggered: card.grabToImage(function(r) { r.saveToFile(Quickshell.env("OUT")); Qt.quit() }, Qt.size(card.width * 2, card.height * 2))
    }
  }
}
