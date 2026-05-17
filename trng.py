import sys
import traceback
import cv2
import numpy as np
import sounddevice as sd
import vlc
import hashlib
import time
import threading
import struct

from PySide6.QtWidgets import (
    QApplication, QWidget, QPushButton, QLabel, QFileDialog,
    QVBoxLayout, QHBoxLayout, QScrollArea, QFrame, QComboBox, QSlider,
    QGroupBox, QSizePolicy, QDoubleSpinBox, QLineEdit
)
from PySide6.QtGui import QImage, QPixmap, QGuiApplication
from PySide6.QtCore import Qt, QThread, Signal, QTimer


vlc_audio_instance = vlc.Instance("--no-video")


APP_STYLE = """
QWidget {
    background-color: #1e1f22;
    color: #f1f1f1;
    font-size: 13px;
}

QGroupBox {
    border: 1px solid #3a3b3f;
    border-radius: 8px;
    margin-top: 12px;
    padding: 10px;
    font-weight: bold;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
}

QFrame#ChannelCard {
    background-color: #2b2d31;
    border: 1px solid #404249;
    border-radius: 12px;
    padding: 10px;
}

QLabel#ChannelTitle {
    font-size: 15px;
    font-weight: bold;
    color: #ffffff;
}

QLabel#PreviewArea {
    background-color: #111214;
    border: 1px solid #44464d;
    border-radius: 8px;
}

QLineEdit, QDoubleSpinBox {
    background-color: #111214;
    border: 1px solid #44464d;
    border-radius: 6px;
    padding: 8px;
    color: #ffffff;
    selection-background-color: #3b82f6;
}

QLineEdit:hover, QDoubleSpinBox:hover {
    border: 1px solid #3b82f6;
}

QPushButton {
    background-color: #3b82f6;
    border: none;
    border-radius: 6px;
    padding: 7px 12px;
    color: white;
    font-weight: bold;
}

QPushButton:hover {
    background-color: #2563eb;
}

QPushButton:disabled {
    background-color: #4b5563;
    color: #9ca3af;
}

QPushButton#StopButton {
    background-color: #f59e0b;
}

QPushButton#StopButton:hover {
    background-color: #d97706;
}

QPushButton#DeleteButton {
    background-color: #ef4444;
}

QPushButton#DeleteButton:hover {
    background-color: #dc2626;
}

QComboBox {
    background-color: #111214;
    border: 1px solid #44464d;
    border-radius: 6px;
    padding: 6px 34px 6px 8px;
    color: #ffffff;
}

QComboBox:hover {
    border: 1px solid #3b82f6;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 30px;
    border-left: 1px solid #44464d;
    border-top-right-radius: 6px;
    border-bottom-right-radius: 6px;
    background-color: #2b2d31;
}

QComboBox::drop-down:hover {
    background-color: #3b82f6;
}

QComboBox::down-arrow {
    image: none;
    width: 0;
    height: 0;
    border-left: 5px solid transparent;
    border-right: 5px solid transparent;
    border-top: 6px solid #ffffff;
    margin-right: 9px;
}

QComboBox QAbstractItemView {
    background-color: #111214;
    border: 1px solid #44464d;
    selection-background-color: #3b82f6;
    selection-color: #ffffff;
    outline: none;
}

QSlider::groove:horizontal {
    height: 6px;
    background: #44464d;
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #3b82f6;
    width: 14px;
    margin: -5px 0;
    border-radius: 7px;
}

QScrollArea {
    border: 1px solid #3a3b3f;
    border-radius: 10px;
    background-color: #18191c;
}

QScrollBar:vertical {
    background-color: #18191c;
    width: 14px;
    margin: 4px;
    border-radius: 7px;
}

QScrollBar::handle:vertical {
    background-color: #3b82f6;
    min-height: 30px;
    border-radius: 7px;
}

QScrollBar::handle:vertical:hover {
    background-color: #2563eb;
}

QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical {
    height: 0px;
}

QScrollBar::add-page:vertical,
QScrollBar::sub-page:vertical {
    background: transparent;
}
"""


class EntropyPool:
    def __init__(self):
        self.lock = threading.Lock()
        self.pool = bytearray()
        self.total_bytes_collected = 0
        self.digest_counter = 0

    def add_entropy(self, data: bytes, source: str = ""):
        if not data:
            return

        timestamp = time.perf_counter_ns()
        jitter = struct.pack(">Q", timestamp)

        mixed = hashlib.sha256(
            source.encode("utf-8") +
            jitter +
            data
        ).digest()

        with self.lock:
            self.pool.extend(mixed)
            self.total_bytes_collected += len(data)

            if len(self.pool) > 8192:
                self.pool = bytearray(
                    hashlib.sha512(self.pool).digest() + self.pool[-2048:]
                )

    def available_bytes(self):
        with self.lock:
            return len(self.pool)

    def total_collected(self):
        with self.lock:
            return self.total_bytes_collected

    def generate_digest(self):
        with self.lock:
            if len(self.pool) < 32:
                return None

            self.digest_counter += 1

            counter_bytes = struct.pack(">Q", self.digest_counter)
            jitter = struct.pack(">Q", time.perf_counter_ns())

            digest = hashlib.sha512(
                bytes(self.pool) +
                counter_bytes +
                jitter
            ).digest()

            self.pool = bytearray(
                hashlib.sha512(digest + bytes(self.pool)).digest()
            )

            return digest


entropy_pool = EntropyPool()


def get_available_cameras(max_tested=10):
    cameras = []

    for i in range(max_tested):
        cap = cv2.VideoCapture(i)

        if cap.isOpened():
            cameras.append(i)
            cap.release()

    return cameras


def get_available_microphones():
    devices = sd.query_devices()
    microphones = []

    for idx, device in enumerate(devices):
        if device["max_input_channels"] > 0:
            microphones.append((idx, device["name"]))

    return microphones


def extract_video_entropy(frame, previous_frame=None):
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    if previous_frame is not None:
        previous_gray = cv2.cvtColor(previous_frame, cv2.COLOR_BGR2GRAY)
        diff = cv2.absdiff(gray, previous_gray)
    else:
        diff = gray

    lsb = diff & 1

    packed_bits = np.packbits(lsb.flatten())

    sample = packed_bits[:512].tobytes()

    histogram = cv2.calcHist([gray], [0], None, [256], [0, 256])
    histogram_bytes = histogram.astype(np.uint32).tobytes()

    jitter = struct.pack(">Q", time.perf_counter_ns())

    return hashlib.sha256(sample + histogram_bytes + jitter).digest()


def extract_audio_entropy(indata):
    samples = np.asarray(indata, dtype=np.float32).flatten()

    if samples.size == 0:
        return b""

    int_samples = np.clip(samples * 32767, -32768, 32767).astype(np.int16)

    deltas = np.diff(int_samples, prepend=int_samples[0]).astype(np.int16)

    lsb = deltas & 1
    packed_bits = np.packbits(lsb.astype(np.uint8))

    jitter = struct.pack(">Q", time.perf_counter_ns())

    return hashlib.sha256(
        packed_bits.tobytes() +
        int_samples[:512].tobytes() +
        jitter
    ).digest()


class VideoChannel(QThread):
    frame_ready = Signal(np.ndarray)
    loop_restart = Signal()
    entropy_ready = Signal(bytes, str)

    def __init__(self, source, loop=False, entropy_source_name="video"):
        super().__init__()

        self.source = source
        self.loop = loop
        self.running = False
        self.previous_frame = None
        self.entropy_source_name = entropy_source_name

    def run(self):
        self.running = True
        cap = cv2.VideoCapture(self.source)

        while self.running:
            ret, frame = cap.read()

            if not ret:
                if self.loop:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    self.loop_restart.emit()
                    self.previous_frame = None
                    continue
                break

            entropy = extract_video_entropy(frame, self.previous_frame)
            self.entropy_ready.emit(entropy, self.entropy_source_name)

            self.previous_frame = frame.copy()

            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            self.frame_ready.emit(rgb_frame)

            self.msleep(30)

        cap.release()

    def stop(self):
        self.running = False
        self.wait()


class AudioChannel(QThread):
    volume_ready = Signal(float)
    entropy_ready = Signal(bytes, str)

    def __init__(self, device=None, gain=1.0, entropy_source_name="microphone"):
        super().__init__()

        self.device = device
        self.gain = gain
        self.running = False
        self.stream = None
        self.entropy_source_name = entropy_source_name

    def set_gain(self, gain):
        self.gain = gain

    def audio_callback(self, indata, frames, time_info, status):
        volume = np.linalg.norm(indata) * 10 * self.gain
        self.volume_ready.emit(volume)

        entropy = extract_audio_entropy(indata)
        self.entropy_ready.emit(entropy, self.entropy_source_name)

    def run(self):
        self.running = True

        self.stream = sd.InputStream(
            device=self.device,
            channels=1,
            callback=self.audio_callback
        )

        self.stream.start()

        while self.running:
            self.msleep(100)

        self.stream.stop()
        self.stream.close()

    def stop(self):
        self.running = False
        self.wait()


class VideoChannelWidget(QFrame):
    def __init__(self, source_name, source, is_file=False, on_delete=None):
        super().__init__()

        self.setObjectName("ChannelCard")
        self.setFixedHeight(470)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self.source_name = source_name
        self.source = source
        self.is_file = is_file
        self.on_delete = on_delete
        self.thread = None
        self.media_player = None

        if self.is_file:
            self.media_player = vlc_audio_instance.media_player_new()

        icon = "🎞️" if self.is_file else "📷"
        entropy_note = "Deterministic/test entropy" if self.is_file else "Physical sensor entropy"

        self.title = QLabel(f"{icon} {source_name}")
        self.title.setObjectName("ChannelTitle")

        self.status_label = QLabel("Status: Ready")
        self.entropy_label = QLabel(f"Entropy: {entropy_note}")

        self.label = QLabel("Preview loading...")
        self.label.setObjectName("PreviewArea")
        self.label.setFixedSize(520, 292)
        self.label.setAlignment(Qt.AlignCenter)

        self.volume_slider = QSlider(Qt.Horizontal)
        self.volume_slider.setMinimum(0)
        self.volume_slider.setMaximum(100)
        self.volume_slider.setValue(100)

        self.start_btn = QPushButton("▶ Start")
        self.stop_btn = QPushButton("⏸ Stop")
        self.delete_btn = QPushButton("🗑 Delete")

        self.stop_btn.setObjectName("StopButton")
        self.delete_btn.setObjectName("DeleteButton")

        buttons = QHBoxLayout()
        buttons.addWidget(self.start_btn)
        buttons.addWidget(self.stop_btn)
        buttons.addWidget(self.delete_btn)

        layout = QVBoxLayout()
        layout.addWidget(self.title)
        layout.addWidget(self.status_label)
        layout.addWidget(self.entropy_label)
        layout.addWidget(self.label)
        layout.addWidget(QLabel("🔊 Volume / Gain"))
        layout.addWidget(self.volume_slider)
        layout.addLayout(buttons)
        layout.addStretch()

        self.setLayout(layout)

        self.start_btn.clicked.connect(self.start_channel)
        self.stop_btn.clicked.connect(self.stop_channel)
        self.delete_btn.clicked.connect(self.delete_channel)
        self.volume_slider.valueChanged.connect(self.change_volume)

        self.start_channel()

    def start_channel(self):
        if self.thread and self.thread.isRunning():
            return

        entropy_name = "video_file" if self.is_file else "camera"

        self.thread = VideoChannel(
            self.source,
            loop=self.is_file,
            entropy_source_name=entropy_name
        )

        self.thread.frame_ready.connect(self.update_frame)
        self.thread.loop_restart.connect(self.restart_media_audio)
        self.thread.entropy_ready.connect(self.add_entropy)
        self.thread.start()

        if self.media_player:
            media = vlc_audio_instance.media_new(self.source)
            self.media_player.set_media(media)
            self.media_player.audio_set_volume(self.volume_slider.value())
            self.media_player.play()

        self.status_label.setText("Status: Running")

    def add_entropy(self, data, source):
        entropy_pool.add_entropy(data, source)

    def stop_channel(self):
        if self.thread:
            self.thread.stop()

        if self.media_player:
            self.media_player.stop()

        self.label.setText("Stopped")
        self.status_label.setText("Status: Stopped")

    def delete_channel(self):
        self.stop_channel()

        if self.on_delete:
            self.on_delete(self.source)

        self.setParent(None)
        self.deleteLater()

    def restart_media_audio(self):
        if self.media_player:
            self.media_player.stop()
            media = vlc_audio_instance.media_new(self.source)
            self.media_player.set_media(media)
            self.media_player.audio_set_volume(self.volume_slider.value())
            self.media_player.play()

    def change_volume(self, value):
        if self.media_player:
            self.media_player.audio_set_volume(value)

    def update_frame(self, frame):
        h, w, ch = frame.shape
        image = QImage(frame.data, w, h, ch * w, QImage.Format_RGB888)
        pixmap = QPixmap.fromImage(image)

        self.label.setPixmap(
            pixmap.scaled(
                self.label.width(),
                self.label.height(),
                Qt.KeepAspectRatio
            )
        )


class AudioChannelWidget(QFrame):
    def __init__(self, device_index, device_name):
        super().__init__()

        self.setObjectName("ChannelCard")
        self.setFixedHeight(285)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self.device_index = device_index
        self.device_name = device_name
        self.thread = None

        self.title = QLabel(f"🎙️ Microphone: {device_name}")
        self.title.setObjectName("ChannelTitle")

        self.status_label = QLabel("Status: Ready")
        self.entropy_label = QLabel("Entropy: Physical ADC / microphone noise")
        self.volume_label = QLabel("Input level: 0")

        self.gain_slider = QSlider(Qt.Horizontal)
        self.gain_slider.setMinimum(0)
        self.gain_slider.setMaximum(200)
        self.gain_slider.setValue(100)

        self.start_btn = QPushButton("▶ Start")
        self.stop_btn = QPushButton("⏸ Stop")
        self.delete_btn = QPushButton("🗑 Delete")

        self.stop_btn.setObjectName("StopButton")
        self.delete_btn.setObjectName("DeleteButton")

        buttons = QHBoxLayout()
        buttons.addWidget(self.start_btn)
        buttons.addWidget(self.stop_btn)
        buttons.addWidget(self.delete_btn)

        layout = QVBoxLayout()
        layout.addWidget(self.title)
        layout.addWidget(self.status_label)
        layout.addWidget(self.entropy_label)
        layout.addWidget(self.volume_label)
        layout.addWidget(QLabel("🔊 Microphone Gain"))
        layout.addWidget(self.gain_slider)
        layout.addLayout(buttons)
        layout.addStretch()

        self.setLayout(layout)

        self.start_btn.clicked.connect(self.start_channel)
        self.stop_btn.clicked.connect(self.stop_channel)
        self.delete_btn.clicked.connect(self.delete_channel)
        self.gain_slider.valueChanged.connect(self.change_gain)

        self.start_channel()

    def start_channel(self):
        if self.thread and self.thread.isRunning():
            return

        gain = self.gain_slider.value() / 100

        self.thread = AudioChannel(
            device=self.device_index,
            gain=gain,
            entropy_source_name="microphone"
        )

        self.thread.volume_ready.connect(self.update_volume)
        self.thread.entropy_ready.connect(self.add_entropy)
        self.thread.start()

        self.status_label.setText("Status: Running")

    def add_entropy(self, data, source):
        entropy_pool.add_entropy(data, source)

    def stop_channel(self):
        if self.thread:
            self.thread.stop()

        self.volume_label.setText("Input level: Stopped")
        self.status_label.setText("Status: Stopped")

    def delete_channel(self):
        self.stop_channel()
        self.setParent(None)
        self.deleteLater()

    def change_gain(self, value):
        if self.thread:
            self.thread.set_gain(value / 100)

    def update_volume(self, volume):
        self.volume_label.setText(f"Input level: {volume:.2f}")


class AudioFileWidget(QFrame):
    def __init__(self, file_path):
        super().__init__()

        self.setObjectName("ChannelCard")
        self.setFixedHeight(285)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self.file_path = file_path
        self.player = vlc_audio_instance.media_player_new()

        self.title = QLabel("🎵 Audio File")
        self.title.setObjectName("ChannelTitle")

        self.label = QLabel(file_path)
        self.status_label = QLabel("Status: Ready")
        self.entropy_label = QLabel("Entropy: Deterministic/test entropy from file path + playback jitter")

        self.volume_slider = QSlider(Qt.Horizontal)
        self.volume_slider.setMinimum(0)
        self.volume_slider.setMaximum(100)
        self.volume_slider.setValue(100)

        self.start_btn = QPushButton("▶ Start")
        self.stop_btn = QPushButton("⏸ Stop")
        self.delete_btn = QPushButton("🗑 Delete")

        self.stop_btn.setObjectName("StopButton")
        self.delete_btn.setObjectName("DeleteButton")

        buttons = QHBoxLayout()
        buttons.addWidget(self.start_btn)
        buttons.addWidget(self.stop_btn)
        buttons.addWidget(self.delete_btn)

        layout = QVBoxLayout()
        layout.addWidget(self.title)
        layout.addWidget(self.status_label)
        layout.addWidget(self.entropy_label)
        layout.addWidget(self.label)
        layout.addWidget(QLabel("🔊 Volume"))
        layout.addWidget(self.volume_slider)
        layout.addLayout(buttons)
        layout.addStretch()

        self.setLayout(layout)

        self.loop_timer = QTimer(self)
        self.loop_timer.timeout.connect(self.check_loop)
        self.loop_timer.start(500)

        self.entropy_timer = QTimer(self)
        self.entropy_timer.timeout.connect(self.add_file_entropy)
        self.entropy_timer.start(100)

        self.start_btn.clicked.connect(self.start_audio)
        self.stop_btn.clicked.connect(self.stop_audio)
        self.delete_btn.clicked.connect(self.delete_audio)
        self.volume_slider.valueChanged.connect(self.change_volume)

        self.start_audio()

    def start_audio(self):
        self.player.stop()
        media = vlc_audio_instance.media_new(self.file_path)
        self.player.set_media(media)
        self.player.audio_set_volume(self.volume_slider.value())
        self.player.play()

        self.status_label.setText("Status: Playing")
        self.label.setText(self.file_path)

    def stop_audio(self):
        self.player.stop()
        self.status_label.setText("Status: Stopped")

    def delete_audio(self):
        self.loop_timer.stop()
        self.entropy_timer.stop()
        self.player.stop()
        self.setParent(None)
        self.deleteLater()

    def change_volume(self, value):
        self.player.audio_set_volume(value)

    def check_loop(self):
        if self.player.get_state() == vlc.State.Ended:
            self.start_audio()

    def add_file_entropy(self):
        state = self.player.get_state()
        pos = self.player.get_position()
        t = time.perf_counter_ns()

        data = f"{self.file_path}|{state}|{pos}|{t}".encode("utf-8")
        entropy_pool.add_entropy(data, "audio_file")


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("🎲 True Random Number Generator (TRNG)")
        self.resize(1450, 900)

        self.available_cameras = get_available_cameras()
        self.active_cameras = set()

        self.main_layout = QVBoxLayout()

        self.header = QLabel("🎲 True Random Number Generator (TRNG)")
        self.header.setStyleSheet("font-size: 22px; font-weight: bold; padding: 8px;")
        self.main_layout.addWidget(self.header)

        trng_group = QGroupBox("🎲 TRNG Output Settings")
        trng_layout = QVBoxLayout()
        trng_controls = QHBoxLayout()

        self.min_value_input = QDoubleSpinBox()
        self.min_value_input.setRange(-9999999999.0, 9999999999.0)
        self.min_value_input.setDecimals(8)
        self.min_value_input.setSingleStep(0.1)
        self.min_value_input.setValue(0.0)

        self.max_value_input = QDoubleSpinBox()
        self.max_value_input.setRange(-9999999999.0, 9999999999.0)
        self.max_value_input.setDecimals(8)
        self.max_value_input.setSingleStep(0.1)
        self.max_value_input.setValue(255.0)

        self.number_format_selector = QComboBox()
        self.number_format_selector.addItem("Decimal", "decimal")
        self.number_format_selector.addItem("Hexadecimal", "hex")
        self.number_format_selector.addItem("Binary", "binary")

        self.generate_trng_btn = QPushButton("🎲 Generate")

        trng_controls.addWidget(QLabel("Min value"))
        trng_controls.addWidget(self.min_value_input)
        trng_controls.addWidget(QLabel("Max value"))
        trng_controls.addWidget(self.max_value_input)
        trng_controls.addWidget(QLabel("Number format"))
        trng_controls.addWidget(self.number_format_selector)
        trng_controls.addWidget(self.generate_trng_btn)

        self.trng_output = QLineEdit()
        self.trng_output.setReadOnly(True)
        self.trng_output.setPlaceholderText("Generated TRNG value will appear here...")

        self.copy_trng_btn = QPushButton("📋 Copy")

        output_layout = QHBoxLayout()
        output_layout.addWidget(self.trng_output)
        output_layout.addWidget(self.copy_trng_btn)

        self.entropy_status_label = QLabel("Entropy pool: 0 bytes | Total collected: 0 bytes")

        trng_layout.addLayout(trng_controls)
        trng_layout.addLayout(output_layout)
        trng_layout.addWidget(self.entropy_status_label)

        trng_group.setLayout(trng_layout)
        self.main_layout.addWidget(trng_group)

        controls = QHBoxLayout()

        camera_group = QGroupBox("📷 Camera Source")
        camera_layout = QVBoxLayout()

        self.camera_selector = QComboBox()
        self.add_webcam_btn = QPushButton("➕ Add Webcam")
        self.refresh_camera_dropdown()

        camera_layout.addWidget(self.camera_selector)
        camera_layout.addWidget(self.add_webcam_btn)
        camera_group.setLayout(camera_layout)

        video_group = QGroupBox("🎞️ Video File")
        video_layout = QVBoxLayout()

        self.add_video_btn = QPushButton("📂 Add Video File")

        video_layout.addWidget(self.add_video_btn)
        video_group.setLayout(video_layout)

        microphone_group = QGroupBox("🎙️ Microphone Source")
        microphone_layout = QVBoxLayout()

        self.microphone_selector = QComboBox()
        for idx, name in get_available_microphones():
            self.microphone_selector.addItem(name, idx)

        self.add_audio_btn = QPushButton("➕ Add Microphone")

        microphone_layout.addWidget(self.microphone_selector)
        microphone_layout.addWidget(self.add_audio_btn)
        microphone_group.setLayout(microphone_layout)

        audio_group = QGroupBox("🎵 Audio File")
        audio_layout = QVBoxLayout()

        self.add_audio_file_btn = QPushButton("📂 Add Audio File")

        audio_layout.addWidget(self.add_audio_file_btn)
        audio_group.setLayout(audio_layout)

        controls.addWidget(camera_group)
        controls.addWidget(video_group)
        controls.addWidget(microphone_group)
        controls.addWidget(audio_group)

        self.main_layout.addLayout(controls)

        self.scroll = QScrollArea()
        self.scroll_widget = QWidget()
        self.channels_layout = QVBoxLayout()

        self.channels_layout.setAlignment(Qt.AlignTop)
        self.channels_layout.setSpacing(12)

        self.scroll_widget.setLayout(self.channels_layout)
        self.scroll.setWidget(self.scroll_widget)
        self.scroll.setWidgetResizable(True)

        self.main_layout.addWidget(self.scroll)
        self.setLayout(self.main_layout)

        self.copy_trng_btn.clicked.connect(self.copy_trng_value)
        self.generate_trng_btn.clicked.connect(self.generate_trng_value)
        self.add_webcam_btn.clicked.connect(self.add_webcam)
        self.add_video_btn.clicked.connect(self.add_video)
        self.add_audio_btn.clicked.connect(self.add_audio)
        self.add_audio_file_btn.clicked.connect(self.add_audio_file)

        self.entropy_ui_timer = QTimer(self)
        self.entropy_ui_timer.timeout.connect(self.update_entropy_status)
        self.entropy_ui_timer.start(500)

    def update_entropy_status(self):
        self.entropy_status_label.setText(
            f"Entropy pool: {entropy_pool.available_bytes()} bytes | "
            f"Total collected: {entropy_pool.total_collected()} bytes"
        )

    def get_trng_settings(self):
        min_value = self.min_value_input.value()
        max_value = self.max_value_input.value()
        number_format = self.number_format_selector.currentData()

        if min_value > max_value:
            min_value, max_value = max_value, min_value

        return min_value, max_value, number_format

    def generate_trng_value(self):
        digest = entropy_pool.generate_digest()

        if digest is None:
            self.trng_output.setText("Not enough entropy yet. Add/start camera or microphone.")
            return

        min_value, max_value, _ = self.get_trng_settings()

        raw_int = int.from_bytes(digest[:8], byteorder="big", signed=False)
        normalized = raw_int / ((1 << 64) - 1)

        result = min_value + normalized * (max_value - min_value)

        self.trng_output.setText(self.format_trng_value(result))

    def format_trng_value(self, value):
        number_format = self.number_format_selector.currentData()

        if number_format == "hex":
            return float.hex(value)

        if number_format == "binary":
            return format(
                int.from_bytes(
                    np.float64(value).tobytes(),
                    byteorder="big"
                ),
                "064b"
            )

        return f"{value:.8f}".rstrip("0").rstrip(".")

    def copy_trng_value(self):
        value = self.trng_output.text()

        if value:
            QGuiApplication.clipboard().setText(value)

    def refresh_camera_dropdown(self):
        current = self.camera_selector.currentData()

        self.camera_selector.clear()

        available = [
            cam for cam in self.available_cameras
            if cam not in self.active_cameras
        ]

        for cam in available:
            self.camera_selector.addItem(f"Camera {cam}", cam)

        if not available:
            self.camera_selector.addItem("No available cameras", None)
            self.add_webcam_btn.setEnabled(False)
        else:
            self.add_webcam_btn.setEnabled(True)

            if current in available:
                index = self.camera_selector.findData(current)
                self.camera_selector.setCurrentIndex(index)

    def release_camera(self, cam_index):
        if cam_index in self.active_cameras:
            self.active_cameras.remove(cam_index)

        self.refresh_camera_dropdown()

    def add_webcam(self):
        cam_index = self.camera_selector.currentData()

        if cam_index is None:
            return

        self.active_cameras.add(cam_index)
        self.refresh_camera_dropdown()

        widget = VideoChannelWidget(
            f"Camera {cam_index}",
            cam_index,
            is_file=False,
            on_delete=self.release_camera
        )

        self.channels_layout.addWidget(widget)

    def add_video(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Video File",
            "",
            "Video Files (*.mp4 *.avi *.mkv *.mov *.wmv)"
        )

        if file_path:
            widget = VideoChannelWidget(
                file_path,
                file_path,
                is_file=True
            )

            self.channels_layout.addWidget(widget)

    def add_audio(self):
        device_index = self.microphone_selector.currentData()
        device_name = self.microphone_selector.currentText()

        widget = AudioChannelWidget(device_index, device_name)
        self.channels_layout.addWidget(widget)

    def add_audio_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Audio File",
            "",
            "Audio Files (*.mp3 *.wav *.flac *.ogg)"
        )

        if file_path:
            widget = AudioFileWidget(file_path)
            self.channels_layout.addWidget(widget)


if __name__ == "__main__":
    try:
        app = QApplication(sys.argv)
        app.setStyleSheet(APP_STYLE)

        window = MainWindow()
        window.show()

        sys.exit(app.exec())

    except Exception:
        traceback.print_exc()
        input("Press Enter to exit...")