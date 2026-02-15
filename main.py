import sys
import winreg
from PyQt6.QtWidgets import (QApplication, QWidget, QLabel, QVBoxLayout, 
                             QHBoxLayout, QMenu, QSystemTrayIcon, QPushButton, 
                             QDialog, QFormLayout, QLineEdit, QColorDialog, QSlider, 
                             QDialogButtonBox, QFrame, QCheckBox)
from PyQt6.QtCore import Qt, QTimer, QPoint, QSize
from PyQt6.QtGui import QFont, QColor, QPainter, QBrush, QAction, QPixmap, QIcon
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PyQt6.QtCore import QUrl
import weather_api
import json
import os

# Configuration
# ==========================================
CONFIG_FILE = "config.json"
DEFAULT_CONFIG = {
    "city": "Moscow",
    "api_key": "e7eab0b8f8d5f40e26474f1f1d8157ff",
    "bg_color_hex": "#1e1e28",
    "transparency": 200
}
# ==========================================

class SettingsDialog(QDialog):
    def __init__(self, parent=None, settings=None, startup_enabled=False):
        super().__init__(parent)
        self.setWindowTitle("Настройки")
        self.setFixedSize(300, 300)
        self.settings = settings or {}
        self.startup_enabled = startup_enabled
        
        layout = QFormLayout()
        
        # City Input
        self.city_input = QLineEdit(self.settings.get("city", ""))
        layout.addRow("Город:", self.city_input)
        
        # Color Picker
        self.bg_color_hex = self.settings.get("bg_color_hex", "#1e1e28")
        self.color_btn = QPushButton()
        self.update_color_btn()
        self.color_btn.clicked.connect(self.pick_color)
        layout.addRow("Цвет фона:", self.color_btn)
        
        # Transparency Slider
        self.transparency_slider = QSlider(Qt.Orientation.Horizontal)
        self.transparency_slider.setRange(50, 255)
        self.transparency_slider.setValue(self.settings.get("transparency", 200))
        layout.addRow("Прозрачность:", self.transparency_slider)

        # Startup Checkbox
        self.startup_cb = QCheckBox("Запускать при старте Windows")
        self.startup_cb.setChecked(self.startup_enabled)
        layout.addRow("", self.startup_cb)
        
        # Buttons
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addRow(self.buttons)
        
        self.setLayout(layout)
        
    def update_color_btn(self):
        self.color_btn.setStyleSheet(f"background-color: {self.bg_color_hex}; border: none;")
        
    def pick_color(self):
        color = QColorDialog.getColor(QColor(self.bg_color_hex), self, "Выберите цвет фона")
        if color.isValid():
            self.bg_color_hex = color.name()
            self.update_color_btn()
            
    def get_settings(self):
        return {
            "city": self.city_input.text(),
            "bg_color_hex": self.bg_color_hex,
            "transparency": self.transparency_slider.value(),
            "startup": self.startup_cb.isChecked()
        }

class WeatherWidget(QWidget):
    def __init__(self):
        super().__init__()
        
        self.settings = self.load_config()
        self.api_key = self.settings.get("api_key", DEFAULT_CONFIG["api_key"])
        self.city = self.settings.get("city", DEFAULT_CONFIG["city"])
        
        self.initUI()
        self.setup_connections()
        
        # Dragging variables
        self.oldPos = self.pos()
        
        # Initial Update
        self.update_weather()
        
    def initUI(self):
        # Window setup
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Weather Widget")
        self.resize(220, 300)

        # Style layout
        self.layout = QVBoxLayout()
        self.layout.setContentsMargins(15, 15, 15, 15)
        self.setLayout(self.layout)

        # Header (City + Settings)
        header_layout = QHBoxLayout()
        
        # City Label
        self.city_label = QLabel(self.city, self)
        self.city_label.setStyleSheet("color: white; background: transparent; font-weight: bold;")
        self.city_label.setFont(QFont("Segoe UI", 12))
        header_layout.addWidget(self.city_label)
        
        header_layout.addStretch()
        
        # Settings Button
        self.settings_btn = QPushButton("⚙", self)
        self.settings_btn.setFixedSize(30, 30)
        self.settings_btn.setStyleSheet("""
            QPushButton {
                color: rgba(255, 255, 255, 150);
                background: transparent;
                border: none;
                font-size: 16px;
            }
            QPushButton:hover {
                color: white;
            }
        """)
        self.settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_btn.clicked.connect(self.open_settings)
        header_layout.addWidget(self.settings_btn)

        # Close Button
        self.close_btn = QPushButton("✕", self)
        self.close_btn.setFixedSize(30, 30)
        self.close_btn.setStyleSheet("""
            QPushButton {
                color: rgba(255, 255, 255, 150);
                background: transparent;
                border: none;
                font-size: 16px;
            }
            QPushButton:hover {
                color: #ff5555;
            }
        """)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.close)
        header_layout.addWidget(self.close_btn)
        
        self.layout.addLayout(header_layout)

        # UI Elements
        
        # 1. Icon
        self.icon_label = QLabel(self)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_label.setStyleSheet("background: transparent;")
        self.icon_label.setFixedSize(100, 100)
        
        # 2. Temperature
        self.temp_label = QLabel("--°C", self)
        self.temp_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.temp_label.setStyleSheet("color: white; background: transparent;")
        self.temp_label.setFont(QFont("Segoe UI", 36, QFont.Weight.Bold))
        
        # 3. Description
        self.desc_label = QLabel("Загрузка...", self)
        self.desc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.desc_label.setStyleSheet("color: #ddd; background: transparent;")
        self.desc_label.setFont(QFont("Segoe UI", 10))
        
        # 4. Details (Pressure, Humidity, Wind)
        self.details_layout = QVBoxLayout()
        self.details_layout.setSpacing(5)
        
        self.pressure_label = self.create_detail_label("Давление: -- мм рт. ст.")
        self.humidity_label = self.create_detail_label("Влажность: -- %")
        self.wind_label = self.create_detail_label("Ветер: -- м/с")
        
        self.details_layout.addWidget(self.pressure_label)
        self.details_layout.addWidget(self.humidity_label)
        self.details_layout.addWidget(self.wind_label)

        # Container for icon to center it
        icon_container = QHBoxLayout()
        icon_container.addStretch()
        icon_container.addWidget(self.icon_label)
        icon_container.addStretch()

        # Add to main layout
        self.layout.addLayout(icon_container)
        self.layout.addWidget(self.temp_label)
        self.layout.addWidget(self.desc_label)
        self.layout.addSpacing(10)
        self.layout.addLayout(self.details_layout)
        self.layout.addStretch()

        # Network manager for downloading icons
        self.nam = QNetworkAccessManager()
        self.nam.finished.connect(self.handle_icon_download)

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                print(f"Error loading config: {e}")
        return DEFAULT_CONFIG.copy()

    def create_detail_label(self, text):
        lbl = QLabel(text)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setStyleSheet("color: #eee; background: transparent;")
        lbl.setFont(QFont("Segoe UI", 9))
        return lbl

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Glassmorphism background
        bg_color = QColor(self.settings.get("bg_color_hex", "#1e1e28"))
        bg_color.setAlpha(self.settings.get("transparency", 200))
        painter.setBrush(QBrush(bg_color)) 
        painter.setPen(Qt.PenStyle.NoPen)
        
        # Draw rounded rectangle
        rect = self.rect()
        painter.drawRoundedRect(rect, 20, 20)
        
        super().paintEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.oldPos = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton:
            delta = QPoint(event.globalPosition().toPoint() - self.oldPos)
            self.move(self.x() + delta.x(), self.y() + delta.y())
            self.oldPos = event.globalPosition().toPoint()

    def contextMenuEvent(self, event):
        menu = QMenu(self)

        # Settings
        settings_action = QAction("Настройки", self)
        settings_action.triggered.connect(self.open_settings)
        menu.addAction(settings_action)
        menu.addSeparator()
        
        # Toggle Always on Top
        on_top_action = QAction("Поверх всех окон", self)
        on_top_action.setCheckable(True)
        is_on_top = bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        on_top_action.setChecked(is_on_top)
        on_top_action.triggered.connect(self.toggle_always_on_top)
        menu.addAction(on_top_action)
        
        # Refresh
        refresh_action = QAction("Обновить", self)
        refresh_action.triggered.connect(self.update_weather)
        menu.addAction(refresh_action)

        menu.addSeparator()
        
        # Exit
        quit_action = QAction("Выход", self)
        quit_action.triggered.connect(QApplication.instance().quit)
        menu.addAction(quit_action)
        
        menu.exec(event.globalPos())

    def toggle_always_on_top(self, checked):
        if checked:
            self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        else:
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowStaysOnTopHint)
        self.show()

    def setup_connections(self):
        # Timer for 15 minutes (15 * 60 * 1000 ms)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_weather)
        self.timer.start(900000) 

    def update_weather(self):
        data = weather_api.get_weather(self.api_key, self.city)
        if data:
            self.temp_label.setText(f"{data['temp']}°")
            self.pressure_label.setText(f"Давление: {data['pressure']} мм рт. ст.")
            self.humidity_label.setText(f"Влажность: {data['humidity']}%")
            self.wind_label.setText(f"Ветер: {data['wind_speed']} м/с")
            self.desc_label.setText(data['description'].capitalize())
            
            # Load icon
            icon_code = data['icon']
            # Using 4x for better quality on large displays
            icon_url = f"http://openweathermap.org/img/wn/{icon_code}@4x.png"
            self.nam.get(QNetworkRequest(QUrl(icon_url)))
        else:
            self.desc_label.setText("Ошибка: Проверьте ключ")

    def handle_icon_download(self, reply):
        if reply.error() == reply.NetworkError.NoError:
            data = reply.readAll()
            pixmap = QPixmap()
            pixmap.loadFromData(data)
            self.icon_label.setPixmap(pixmap.scaled(100, 100, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        reply.deleteLater()

    def open_settings(self):
        is_startup = self.is_startup_enabled()
        dialog = SettingsDialog(self, self.settings, is_startup)
        if dialog.exec():
            new_settings = dialog.get_settings()
            
            # Application settings
            self.settings["city"] = new_settings["city"]
            self.settings["bg_color_hex"] = new_settings["bg_color_hex"]
            self.settings["transparency"] = new_settings["transparency"]

            # Startup logic
            if new_settings["startup"] != is_startup:
                self.toggle_startup(new_settings["startup"])
            
            # Update attributes
            self.city = self.settings.get("city", "Moscow")
            self.city_label.setText(self.city)
            
            # Save to file
            try:
                with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                    json.dump(self.settings, f, indent=4, ensure_ascii=False)
            except Exception as e:
                print(f"Error saving settings: {e}")
            
            # Refresh UI
            self.update_weather()
            self.update() # Triggers paintEvent

    def _get_exe_path(self):
        """Возвращает путь к EXE (если упакован) или к python + скрипту."""
        if getattr(sys, 'frozen', False):
            # Запущено из PyInstaller EXE
            return f'"{sys.executable}"'
        else:
            # Запущено как скрипт
            script = os.path.abspath(__file__)
            return f'"{sys.executable}" "{script}"'

    def is_startup_enabled(self):
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0, winreg.KEY_READ
            )
            winreg.QueryValueEx(key, "WeatherWidget")
            winreg.CloseKey(key)
            return True
        except (FileNotFoundError, OSError):
            return False

    def toggle_startup(self, enable):
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0, winreg.KEY_SET_VALUE
            )
            if enable:
                winreg.SetValueEx(key, "WeatherWidget", 0, winreg.REG_SZ, self._get_exe_path())
            else:
                try:
                    winreg.DeleteValue(key, "WeatherWidget")
                except FileNotFoundError:
                    pass
            winreg.CloseKey(key)
        except Exception as e:
            print(f"Ошибка автозапуска: {e}")

if __name__ == '__main__':
    app = QApplication(sys.argv)
    w = WeatherWidget()
    w.show()
    sys.exit(app.exec())
