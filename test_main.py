import sys

from PySide6.QtWidgets import QApplication

from video_experimments_structure.video_window import VideoWindow


def main():
    app = QApplication(sys.argv)

    window = VideoWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()