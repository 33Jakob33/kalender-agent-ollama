"""Kleiner Windows-Kalenderassistent. Start: python main.py"""
import os
import sys
import ctypes
from ctypes import wintypes
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QDate, QTime, Qt, QThread, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDateEdit, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMainWindow, QMenu, QMessageBox, QPushButton,
    QSystemTrayIcon, QTextEdit, QTimeEdit, QVBoxLayout, QWidget,
)

from agent import parse_message
from google_calendar import create_event

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
TZ = ZoneInfo("Europe/Berlin")


# Windows-Hotkey: Strg + Alt + K. Kein AutoHotkey und keine Adminrechte nötig.
WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
HOTKEY_ID = 0x4B41
VK_K = 0x4B


class HotkeyFilter(QAbstractNativeEventFilter):
    """Fängt WM_HOTKEY im nativen Qt-Eventloop ab."""

    def __init__(self, window):
        super().__init__()
        self.window = window

    def nativeEventFilter(self, event_type, message):
        if sys.platform == "win32" and event_type == b"windows_generic_MSG":
            # PySide6 übergibt einen Zeiger auf die Windows-MSG-Struktur.
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                self.window.show_window()
                return True, 0
        return False, 0


class GlobalHotkey:
    def __init__(self, window, app):
        self.window = window
        self.app = app
        self.hwnd = int(window.winId())
        self.filter = HotkeyFilter(window)
        app.installNativeEventFilter(self.filter)
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        user32.RegisterHotKey.restype = wintypes.BOOL
        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.UnregisterHotKey.restype = wintypes.BOOL
        self.user32 = user32
        self.registered = bool(user32.RegisterHotKey(
            self.hwnd, HOTKEY_ID, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_K
        ))
        self.error = ctypes.get_last_error() if not self.registered else 0

    def close(self):
        if self.registered:
            self.user32.UnregisterHotKey(self.hwnd, HOTKEY_ID)
            self.registered = False
        self.app.removeNativeEventFilter(self.filter)


class Worker(QObject):
    complete = Signal(object)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, action, *args, **kwargs):
        super().__init__()
        self.action, self.args, self.kwargs = action, args, kwargs

    def run(self):
        try:
            self.complete.emit(self.action(*self.args, **self.kwargs))
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            self.finished.emit()


def make_icon():
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor("#2875d9"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(5, 9, 54, 50, 10, 10)
    p.setBrush(QColor("#ffffff"))
    p.drawRoundedRect(12, 22, 40, 29, 4, 4)
    p.setBrush(QColor("#2875d9"))
    p.drawRect(18, 29, 10, 7)
    p.drawRect(34, 29, 10, 7)
    p.drawRect(18, 40, 10, 6)
    p.end()
    return QIcon(pix)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Kalender-Agent")
        self.setWindowIcon(make_icon())
        self.resize(540, 640)
        self.draft = None
        self.thread = None
        self.worker = None
        self.saving = False
        self.allow_close = False

        base = QWidget()
        layout = QVBoxLayout(base)
        layout.setSpacing(10)
        layout.addWidget(QLabel("<h2>Kalender-Agent</h2>"))
        layout.addWidget(QLabel("WhatsApp-Nachricht oder E-Mail einfügen:"))
        self.message = QTextEdit()
        self.message.setPlaceholderText("Moin, hast du am 28. vormittags Zeit? ...")
        self.message.setMaximumHeight(125)
        layout.addWidget(self.message)
        self.analyze = QPushButton("✨ Nachricht analysieren")
        self.analyze.clicked.connect(self.on_analyze)
        layout.addWidget(self.analyze)

        self.result_label = QLabel("Noch kein Terminvorschlag.\nEs wird nichts automatisch eingetragen.")
        self.result_label.setWordWrap(True)
        layout.addWidget(self.result_label)
        form = QFormLayout()
        self.title_field = QLineEdit()
        form.addRow("Titel", self.title_field)
        self.date_field = QDateEdit()
        self.date_field.setCalendarPopup(True)
        self.date_field.setDisplayFormat("dd.MM.yyyy")
        self.date_field.setDate(QDate.currentDate())
        form.addRow("Datum", self.date_field)
        self.date_verified = QCheckBox("Datum geprüft")
        form.addRow("", self.date_verified)
        times = QWidget()
        ts = QHBoxLayout(times)
        ts.setContentsMargins(0, 0, 0, 0)
        self.start_field = QTimeEdit()
        self.end_field = QTimeEdit()
        self.start_field.setDisplayFormat("HH:mm")
        self.end_field.setDisplayFormat("HH:mm")
        self.start_field.setTime(QTime(9, 0))
        self.end_field.setTime(QTime(10, 0))
        ts.addWidget(self.start_field)
        ts.addWidget(QLabel("bis"))
        ts.addWidget(self.end_field)
        form.addRow("Uhrzeit", times)
        self.time_verified = QCheckBox("Uhrzeit geprüft (bei ungenauen Angaben selbst festlegen)")
        form.addRow("", self.time_verified)
        self.location = QLineEdit()
        form.addRow("Ort", self.location)
        self.description = QTextEdit()
        self.description.setMaximumHeight(78)
        form.addRow("Notizen", self.description)
        self.tentative = QCheckBox("Nur vorläufig / noch nicht zugesagt")
        self.tentative.setChecked(True)
        form.addRow("", self.tentative)
        layout.addLayout(form)
        self.save = QPushButton("✓ Nach Bestätigung in Google Kalender eintragen")
        self.save.clicked.connect(self.on_save)
        self.save.setEnabled(False)
        layout.addWidget(self.save)
        self.status = QLabel("Bereit")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color: #727272")
        layout.addWidget(self.status)
        self.setCentralWidget(base)

        self.tray = QSystemTrayIcon(make_icon(), self)
        menu = QMenu()
        show_action = QAction("Kalender-Agent öffnen", self)
        show_action.triggered.connect(self.show_window)
        menu.addAction(show_action)
        quit_action = QAction("Beenden", self)
        quit_action.triggered.connect(self.exit_app)
        menu.addAction(quit_action)
        self.tray.setContextMenu(menu)
        self.tray.setToolTip("Kalender-Agent")
        self.tray.activated.connect(self.tray_clicked)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        self.show()

    def tray_clicked(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_window()

    def show_window(self):
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def closeEvent(self, event):
        if self.allow_close or not QSystemTrayIcon.isSystemTrayAvailable():
            event.accept()
        else:
            event.ignore()
            self.hide()

    def exit_app(self):
        if self.thread is not None and self.thread.isRunning():
            QMessageBox.information(self, "Bitte warten", "Ein Vorgang läuft noch.")
            return
        self.allow_close = True
        self.tray.hide()
        QApplication.instance().quit()

    def busy(self, value):
        self.analyze.setEnabled(not value)
        self.save.setEnabled(not value and self.draft is not None)

    def task(self, fn, success, *args, **kwargs):
        if self.thread is not None and self.thread.isRunning():
            return
        self.busy(True)
        self.thread = QThread(self)
        self.worker = Worker(fn, *args, **kwargs)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.complete.connect(success)
        self.worker.failed.connect(self.on_error)
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.finished.connect(self.task_finished)
        self.thread.start()

    def task_finished(self):
        self.thread = None
        self.worker = None
        self.busy(False)

    def on_error(self, message):
        self.status.setText("Fehler: " + message)
        QMessageBox.warning(self, "Fehler", message)

    def on_analyze(self):
        raw = self.message.toPlainText().strip()
        if not raw:
            QMessageBox.information(self, "Nachricht fehlt", "Bitte eine Nachricht einfügen.")
            return
        self.draft = None
        self.save.setEnabled(False)
        self.date_verified.setChecked(False)
        self.time_verified.setChecked(False)
        self.status.setText("Lokales Ollama-Modell analysiert die Nachricht …")
        self.task(parse_message, self.parsed, raw, os.getenv("OLLAMA_MODEL", "qwen3:4b"))

    def parsed(self, draft):
        if not draft.is_event:
            self.result_label.setText("Die KI hat keine konkrete Terminanfrage erkannt.")
            self.status.setText("Kein Eintrag erstellt.")
            return
        self.draft = draft
        self.title_field.setText(draft.title)
        if draft.date:
            dt = QDate.fromString(draft.date, "yyyy-MM-dd")
            if dt.isValid():
                self.date_field.setDate(dt)
        self.date_verified.setChecked(bool(draft.date and draft.date_certain))
        if draft.start_time:
            t = QTime.fromString(draft.start_time, "HH:mm")
            if t.isValid():
                self.start_field.setTime(t)
        if draft.end_time:
            t = QTime.fromString(draft.end_time, "HH:mm")
            if t.isValid():
                self.end_field.setTime(t)
        self.time_verified.setChecked(bool(draft.start_time and draft.end_time))
        self.location.setText(draft.location)
        self.description.setPlainText(draft.description)
        self.tentative.setChecked(draft.tentative)
        questions = "\n".join("• " + q for q in draft.questions)
        self.result_label.setText("Vorschlag erkannt. Bitte prüfen und ggf. korrigieren." +
                                  ("\nOffene Fragen:\n" + questions if questions else ""))
        self.status.setText("Noch nicht im Kalender gespeichert.")

    def on_save(self):
        if self.draft is None:
            return
        if not self.title_field.text().strip():
            QMessageBox.warning(self, "Titel fehlt", "Bitte einen Titel eingeben.")
            return
        if not self.date_verified.isChecked() or not self.time_verified.isChecked():
            QMessageBox.warning(self, "Angaben prüfen", "Bitte Datum und Uhrzeit prüfen und beide Kontrollkästchen aktivieren.")
            return
        d = self.date_field.date().toPython()
        t1 = self.start_field.time().toPython()
        t2 = self.end_field.time().toPython()
        start = datetime.combine(d, t1, TZ)
        end = datetime.combine(d, t2, TZ)
        if end <= start:
            QMessageBox.warning(self, "Zeitfehler", "Das Ende muss nach dem Beginn liegen (gleicher Kalendertag).")
            return
        if start.utcoffset() is None or end.utcoffset() is None:
            QMessageBox.warning(self, "Zeitzone", "Ungültige Zeitzone.")
            return
        confirmation = QMessageBox.question(
            self, "Kalendereintrag bestätigen",
            f"Jetzt wirklich in Google Kalender eintragen?\n\n"
            f"{self.title_field.text()}\n"
            f"{start.strftime('%d.%m.%Y %H:%M')} – {end.strftime('%H:%M')}\n"
            f"Status: {'Vorläufig' if self.tentative.isChecked() else 'Bestätigt'}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirmation != QMessageBox.StandardButton.Yes:
            return
        self.status.setText("Verbinde Google Kalender und erstelle Termin …")
        self.task(
            create_event, self.saved,
            title=self.title_field.text().strip(),
            start_iso=start.isoformat(), end_iso=end.isoformat(),
            location=self.location.text(), description=self.description.toPlainText(),
            tentative=self.tentative.isChecked(),
            calendar_id=os.getenv("GOOGLE_CALENDAR_ID", "primary"),
        )

    def saved(self, url):
        self.draft = None  # verhindert Doppelklick/Doppelanlage
        self.save.setEnabled(False)
        self.status.setText("✓ Termin wurde in Google Kalender erstellt.")
        QMessageBox.information(self, "Gespeichert", "Der Kalendereintrag wurde erfolgreich erstellt.\n" + url)


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(make_icon())
    window = Window()
    hotkey = None
    if sys.platform == "win32":
        hotkey = GlobalHotkey(window, app)
        if hotkey.registered:
            window.status.setText("Bereit – Strg + Alt + K öffnet dieses Fenster.")
        else:
            window.status.setText("Bereit – globaler Hotkey konnte nicht registriert werden.")
            QMessageBox.warning(
                window, "Tastenkombination nicht verfügbar",
                "Strg + Alt + K konnte nicht registriert werden. "
                "Möglicherweise verwendet eine andere App diese Kombination.\n"
                f"Windows-Fehlercode: {hotkey.error}"
            )
    try:
        sys.exit(app.exec())
    finally:
        if hotkey is not None:
            hotkey.close()


if __name__ == "__main__":
    main()
