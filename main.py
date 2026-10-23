"""Entry point for the Cluster L10n desktop app."""
import sys

from PyQt5.QtWidgets import QApplication

from cluster_l10n.ui.main_window import MainWindow
from cluster_l10n.ui.settings import Settings


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('Cluster L10n')
    window = MainWindow(Settings())
    window.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
