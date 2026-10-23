"""Entry point for the Cluster L10n desktop app."""
import sys

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import QApplication

from cluster_l10n.ui.main_window import MainWindow
from cluster_l10n.ui.settings import Settings

#: base UI font size in points; overridable via settings (key "font_pt").
DEFAULT_FONT_PT = 11


def main():
    # crisp text and correct sizing on high-DPI displays
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setApplicationName('Cluster L10n')

    settings = Settings()
    try:
        pt = int(settings.get('font_pt') or DEFAULT_FONT_PT)
    except ValueError:
        pt = DEFAULT_FONT_PT
    font = app.font()
    font.setPointSize(pt)
    app.setFont(font)

    window = MainWindow(settings)
    window.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
