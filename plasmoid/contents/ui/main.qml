// Reopen Windows: the panel widget (placed next to the system tray: a tray
// entry gets the tray's header and its fixed, mostly empty popup size; a panel
// widget's popup is just as big as its content). Everything runs as the command-line
// tool (its progress and results appear as desktop notifications); this only
// shows the status and starts commands.
//   left click: a small popup (Save & Shut Down first, then icons with tips,
//   the profiles); right click: Plasma's menu with Save Windows Now added.
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.extras as PlasmaExtras
import org.kde.plasma.plasma5support as P5Support
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root

    // set by install.sh
    readonly property string bin: "@BIN@"
    readonly property string settingsBin: "@SETTINGS@"
    readonly property string shutdownKeys: "Meta+Shift+End"

    property var status: ({})
    property bool running: false          // a command started here is running
    readonly property bool busy: running || !!status.busy

    // no dash in the name: Plasma would fall back to Breeze's "plasma" icon
    Plasmoid.icon: "reopenwindows"
    toolTipMainText: "Reopen Windows"
    toolTipSubText: busy ? "Working… (progress in the notification)"
                   : status.autosave ? "Last autosave: " + status.autosave : "No autosave yet"

    // the line icon in the panel's text colour (an icon outside an icon theme
    // that follows the colour scheme keeps its own colour)
    compactRepresentation: MouseArea {
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton
        onClicked: root.expanded = !root.expanded
        Kirigami.Icon {
            anchors.fill: parent
            source: Plasmoid.icon
            isMask: true
            color: Kirigami.Theme.textColor
            active: parent.containsMouse
        }
    }

    Plasmoid.contextualActions: [
        PlasmaCore.Action {
            text: "Save Windows Now"
            icon.name: "document-save-symbolic"
            enabled: !root.busy
            onTriggered: root.run("autosave now")
        }
    ]

    function quote(s) { return "'" + String(s).replace(/'/g, "'\\''") + "'" }

    // the status (quick: reads files only)
    P5Support.DataSource {
        id: statusSource
        engine: "executable"
        onNewData: (source, data) => {
            disconnectSource(source)
            try { root.status = JSON.parse(data["stdout"]) } catch (e) {}
        }
    }
    function refresh() { statusSource.connectSource(bin + " widget") }

    // commands (they may take minutes: a load waits for its windows)
    P5Support.DataSource {
        id: commandSource
        engine: "executable"
        onNewData: (source, data) => {
            disconnectSource(source)
            root.running = false
            root.refresh()
        }
    }
    function run(args) {
        root.running = true
        root.expanded = false
        commandSource.connectSource(bin + " " + args)
    }
    function openSettings() {
        root.expanded = false
        commandSource.connectSource(settingsBin)
    }

    Timer {
        interval: root.expanded || root.busy ? 3000 : 60000
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: root.refresh()
    }
    onExpandedChanged: if (expanded) refresh()

    component IconAction: PlasmaComponents.ToolButton {
        property string tip
        display: PlasmaComponents.AbstractButton.IconOnly
        Layout.preferredWidth: Kirigami.Units.iconSizes.medium + Kirigami.Units.largeSpacing * 2
        Layout.preferredHeight: Layout.preferredWidth
        icon.width: Kirigami.Units.iconSizes.medium
        icon.height: Kirigami.Units.iconSizes.medium
        PlasmaComponents.ToolTip.text: tip
        PlasmaComponents.ToolTip.visible: hovered
        PlasmaComponents.ToolTip.delay: Kirigami.Units.toolTipDelay
    }

    // just as big as its content
    // icons: the "-symbolic" (line) variants; at 170 % scaling Breeze drew the
    // update icon from its coloured 48 px app icon
    fullRepresentation: Item {
        // as wide as the row of icons needs (the text wraps to it)
        Layout.minimumWidth: Math.max(Kirigami.Units.gridUnit * 15, iconRow.implicitWidth + Kirigami.Units.largeSpacing * 2)
        Layout.preferredWidth: Layout.minimumWidth
        // never wider: Plasma remembers a popup's size per panel, and kept an
        // older, wider one on two of three panels (measured: 560 instead of 304)
        Layout.maximumWidth: Layout.minimumWidth
        Layout.minimumHeight: column.implicitHeight
        Layout.preferredHeight: column.implicitHeight
        Layout.maximumHeight: column.implicitHeight

          ColumnLayout {
            id: column
            anchors.left: parent.left
            anchors.right: parent.right
            spacing: Kirigami.Units.smallSpacing

            PlasmaComponents.Label {
                Layout.fillWidth: true
                Layout.margins: Kirigami.Units.smallSpacing
                wrapMode: Text.Wrap
                opacity: 0.8
                text: root.busy ? "Working… (progress in the notification)"
                     : root.status.autosave ? "Last autosave: " + root.status.autosave : "No autosave yet"
            }

            // the main action, first and largest
            PlasmaComponents.Button {
                Layout.fillWidth: true
                Layout.preferredHeight: Kirigami.Units.gridUnit * 2.5
                icon.name: "system-shutdown-symbolic"
                text: "Save & Shut Down"
                enabled: !root.busy
                onClicked: root.run("shutdown")
                PlasmaComponents.ToolTip.text: "Saves the open apps and windows, closes them and shuts down; "
                    + "asks first (“Ask before closing all apps”). Shortcut: " + root.shutdownKeys
                PlasmaComponents.ToolTip.visible: hovered
                PlasmaComponents.ToolTip.delay: Kirigami.Units.toolTipDelay
            }

            RowLayout {
                id: iconRow
                Layout.alignment: Qt.AlignHCenter
                spacing: 0
                IconAction {
                    icon.name: "document-revert-symbolic"
                    tip: root.status.autosave ? "Restore Last Autosave (" + root.status.autosave + ")"
                                              : "Restore Last Autosave (none yet)"
                    enabled: !root.busy && !!root.status.autosave
                    onClicked: root.run("autosave restore ask")
                }
                IconAction {
                    icon.name: "edit-undo-symbolic"
                    tip: root.status.undo ? "Undo the last " + root.status.undo : "Undo (nothing to undo)"
                    enabled: !root.busy && !!root.status.undo
                    onClicked: root.run("profile undo")
                }
                IconAction {
                    id: profilesButton
                    icon.name: "project-open-symbolic"
                    tip: (root.status.profiles || []).length ? "Load a profile…" : "Load a profile (none saved yet)"
                    enabled: !root.busy && (root.status.profiles || []).length > 0
                    onClicked: profileMenu.popup(profilesButton, 0, profilesButton.height)
                    PlasmaComponents.Menu {
                        id: profileMenu
                        Instantiator {
                            model: root.status.profiles || []
                            delegate: PlasmaComponents.MenuItem {
                                required property string modelData
                                text: modelData
                                icon.name: "project-open-symbolic"
                                onTriggered: root.run("profile load " + root.quote(modelData))
                            }
                            onObjectAdded: (index, object) => profileMenu.insertItem(index, object)
                            onObjectRemoved: (index, object) => profileMenu.removeItem(object)
                        }
                    }
                }
                IconAction {
                    icon.name: "system-reboot-symbolic"
                    tip: "Save & Restart"
                    enabled: !root.busy
                    onClicked: root.run("reboot")
                }
                IconAction {
                    visible: !!root.status.update
                    icon.name: "system-software-update-symbolic"
                    tip: "Save & Update & Restart: downloads the updates first, then saves, installs them and restarts"
                    enabled: !root.busy
                    onClicked: root.run("update")
                }
                IconAction {
                    visible: !!root.status.settings
                    icon.name: "configure-symbolic"
                    tip: "Settings and profiles (the Reopen Windows app)"
                    onClicked: root.openSettings()
                }
            }

          }
    }
}
