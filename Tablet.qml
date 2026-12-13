import QtQuick
import qs.Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "vandaimer.tablet-usb"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight
  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }
  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "󰓶"
    tooltipText: strings.t("tooltip")
    onPressed: root.bar.run("python3 ~/.config/omarchy/plugins/vandaimer.tablet-usb/tablet.py")
  }
}
