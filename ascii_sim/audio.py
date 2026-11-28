"""Captura y análisis de audio en tiempo real en Python puro (sin dependencias externas)."""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass

SAMPLE_RATE = 16000
WINDOW_SIZE = 256
BAND_FREQS: tuple[float, ...] = (
    70.0,
    105.0,
    155.0,
    225.0,
    320.0,
    450.0,
    630.0,
    880.0,
    1220.0,
    1700.0,
    2350.0,
    3200.0,
    4300.0,
    5600.0,
)
NUM_BANDS = len(BAND_FREQS)

# Coeficientes Goertzel precalculados para 16 kHz y ventana de 256 muestras.
_GOERTZEL_COEFFS: tuple[float, ...] = tuple(
    2.0 * math.cos(2.0 * math.pi * round(WINDOW_SIZE * freq / SAMPLE_RATE) / WINDOW_SIZE)
    for freq in BAND_FREQS
)


@dataclass(frozen=True)
class AudioSnapshot:
    """Estado instantáneo del análisis de volumen y espectro."""

    volume: float
    peak: float
    beat: float
    bands: tuple[float, ...]
    source_label: str
    active: bool
    error: str | None = None


def analyze_pcm_s16le(samples: list[int] | memoryview) -> tuple[float, tuple[float, ...]]:
    """Calcula volumen RMS normalizado y energía por bandas usando Goertzel puro."""
    n = len(samples)
    if n == 0:
        return 0.0, (0.0,) * NUM_BANDS

    sq_sum = 0.0
    for s in samples:
        sq_sum += s * s
    rms = math.sqrt(sq_sum / n) / 32768.0
    # Curva perceptual para responder bien tanto a música suave como fuerte.
    volume = min(1.0, (rms ** 0.55) * 1.45)

    win = list(samples[-WINDOW_SIZE:])
    wn = len(win)
    if wn < 32:
        return volume, (volume,) * NUM_BANDS

    # Ventana Hann para reducir fugas espectrales.
    inv_denom = 1.0 / max(1, wn - 1)
    windowed = [
        (win[i] / 32768.0) * (0.5 - 0.5 * math.cos(2.0 * math.pi * i * inv_denom))
        for i in range(wn)
    ]

    bands: list[float] = []
    norm = wn * 0.5
    for coeff in _GOERTZEL_COEFFS:
        s1 = 0.0
        s2 = 0.0
        for x in windowed:
            s0 = x + coeff * s1 - s2
            s2 = s1
            s1 = s0
        power = s1 * s1 + s2 * s2 - coeff * s1 * s2
        mag = math.sqrt(max(0.0, power)) / max(1.0, norm)
        # Compresión logarítmica ligera para barras balanceadas.
        bands.append(min(1.0, (mag ** 0.5) * 1.65))

    return volume, tuple(bands)


def _build_capture_commands(source_mode: str) -> list[tuple[str, list[str]]]:
    """Construye los comandos candidatos según las herramientas disponibles."""
    cmds: list[tuple[str, list[str]]] = []
    has_parec = shutil.which("parec") is not None
    has_pw = shutil.which("pw-record") is not None
    has_arecord = shutil.which("arecord") is not None

    if source_mode in ("auto", "monitor") and has_parec:
        cmds.append(
            (
                "Monitor PC",
                [
                    "parec",
                    "--raw",
                    "--format=s16le",
                    f"--rate={SAMPLE_RATE}",
                    "--channels=1",
                    "--latency-msec=25",
                    "-d",
                    "@DEFAULT_MONITOR@",
                ],
            )
        )

    if source_mode in ("auto", "mic"):
        if has_parec:
            cmds.append(
                (
                    "Micrófono",
                    [
                        "parec",
                        "--raw",
                        "--format=s16le",
                        f"--rate={SAMPLE_RATE}",
                        "--channels=1",
                        "--latency-msec=25",
                        "-d",
                        "@DEFAULT_SOURCE@",
                    ],
                )
            )
        if has_pw:
            cmds.append(
                (
                    "PipeWire",
                    [
                        "pw-record",
                        "--raw",
                        "--format=s16",
                        f"--rate={SAMPLE_RATE}",
                        "--channels=1",
                        "--latency=25ms",
                        "-",
                    ],
                )
            )
        if has_arecord:
            cmds.append(
                (
                    "ALSA Mic",
                    [
                        "arecord",
                        "-q",
                        "-t",
                        "raw",
                        "-f",
                        "S16_LE",
                        "-r",
                        str(SAMPLE_RATE),
                        "-c",
                        "1",
                        "-",
                    ],
                )
            )

    return cmds


class AudioAnalyzer:
    """Lector de audio en segundo plano con suavizado temporal y modo demo opcional."""

    SOURCE_MODES: tuple[str, ...] = ("auto", "monitor", "mic", "demo")

    def __init__(self, source_mode: str = "auto") -> None:
        self.source_mode = source_mode if source_mode in self.SOURCE_MODES else "auto"
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._proc: subprocess.Popen[bytes] | None = None
        self._running = False

        self._ring: deque[int] = deque([0] * WINDOW_SIZE, maxlen=WINDOW_SIZE)
        self._raw_vol = 0.0
        self._raw_bands: tuple[float, ...] = (0.0,) * NUM_BANDS
        self._smooth_vol = 0.0
        self._peak_vol = 0.0
        self._beat = 0.0
        self._avg_vol = 0.05
        self._smooth_bands: list[float] = [0.0] * NUM_BANDS
        self._source_label = "Iniciando"
        self._error: str | None = None
        self._last_sample_time = 0.0
        self._start_time = time.monotonic()

    def start(self) -> None:
        if self._running:
            return
        self._stop_event.clear()
        self._running = True
        self._start_time = time.monotonic()
        self._thread = threading.Thread(target=self._worker_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        self._stop_event.set()
        self._terminate_proc()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=0.5)
        self._thread = None

    def set_source_mode(self, mode: str) -> None:
        if mode not in self.SOURCE_MODES:
            return
        was_running = self._running
        if was_running:
            self.stop()
        with self._lock:
            self.source_mode = mode
            self._raw_vol = 0.0
            self._raw_bands = (0.0,) * NUM_BANDS
            self._error = None
        if was_running:
            self.start()

    def cycle_source_mode(self) -> str:
        idx = self.SOURCE_MODES.index(self.source_mode)
        nxt = self.SOURCE_MODES[(idx + 1) % len(self.SOURCE_MODES)]
        self.set_source_mode(nxt)
        return nxt

    def _terminate_proc(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=0.25)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    proc.kill()
                except OSError:
                    pass

    def _worker_loop(self) -> None:
        if self.source_mode == "demo":
            with self._lock:
                self._source_label = "Demo"
                self._error = None
            return

        candidates = _build_capture_commands(self.source_mode)
        if not candidates:
            with self._lock:
                self._source_label = "Sin backend"
                self._error = "No se encontró parec/pw-record/arecord"
            return

        last_err = "Sin dispositivo de audio"
        for label, cmd in candidates:
            if self._stop_event.is_set():
                return
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    bufsize=0,
                )
            except OSError as exc:
                last_err = str(exc)
                continue

            self._proc = proc
            stdout = proc.stdout
            if stdout is None:
                self._terminate_proc()
                continue

            fd = stdout.fileno()
            got_audio = False
            # Espera brevemente para confirmar que el servidor de audio aceptó el flujo.
            deadline = time.monotonic() + 0.6
            while not self._stop_event.is_set():
                if proc.poll() is not None:
                    err_bytes = b""
                    if proc.stderr is not None:
                        try:
                            err_bytes = proc.stderr.read(256)
                        except OSError:
                            pass
                    if err_bytes:
                        last_err = err_bytes.decode("utf-8", errors="replace").strip().splitlines()[0]
                    break

                try:
                    chunk = os.read(fd, 1024)
                except OSError as exc:
                    last_err = str(exc)
                    break

                if not chunk:
                    if time.monotonic() > deadline and not got_audio:
                        break
                    time.sleep(0.01)
                    continue

                if not got_audio:
                    got_audio = True
                    with self._lock:
                        self._source_label = label
                        self._error = None

                # Garantiza longitud par para s16le.
                usable = len(chunk) - (len(chunk) % 2)
                if usable <= 0:
                    continue
                samples = memoryview(chunk[:usable]).cast("h")
                self._ring.extend(samples)
                vol, bands = analyze_pcm_s16le(list(self._ring))
                with self._lock:
                    self._raw_vol = vol
                    self._raw_bands = bands
                    self._last_sample_time = time.monotonic()

            self._terminate_proc()
            if got_audio or self._stop_event.is_set():
                return

        with self._lock:
            self._source_label = "Sin audio"
            self._error = last_err

    def _compute_demo_signal(self, now: float) -> tuple[float, tuple[float, ...]]:
        t = now - self._start_time
        # Pulso rítmico estilo música electrónica a ~122 BPM + fraseo dinámico.
        beat_pos = (t * (122.0 / 60.0)) % 1.0
        kick = math.exp(-beat_pos * 6.5)
        snare_pos = (t * (122.0 / 60.0) + 0.5) % 1.0
        snare = math.exp(-snare_pos * 9.0) * 0.75
        envelope = 0.25 + 0.75 * max(0.0, math.sin(t * 0.45) * 0.5 + 0.5)
        vol = min(1.0, (0.12 + 0.62 * kick + 0.32 * snare) * envelope)

        bands: list[float] = []
        for idx in range(NUM_BANDS):
            rel = idx / max(1, NUM_BANDS - 1)
            bass_weight = max(0.0, 1.0 - rel * 2.2)
            mid_wave = 0.5 + 0.5 * math.sin(t * (2.8 + idx * 0.45) + idx)
            high_weight = max(0.0, (rel - 0.45) * 1.8)
            val = (kick * bass_weight * 0.95 + snare * high_weight * 0.8 + mid_wave * 0.35) * envelope
            bands.append(min(1.0, max(0.0, val)))
        return vol, tuple(bands)

    def snapshot(self, dt: float) -> AudioSnapshot:
        """Devuelve métricas suavizadas de volumen y bandas para el cuadro actual."""
        now = time.monotonic()
        with self._lock:
            mode = self.source_mode
            label = self._source_label
            err = self._error
            raw_vol = self._raw_vol
            raw_bands = self._raw_bands
            recent = (now - self._last_sample_time) < 0.35

        if mode == "demo":
            raw_vol, raw_bands = self._compute_demo_signal(now)
            active = True
        else:
            active = err is None and self._running
            if not recent:
                raw_vol = 0.0
                raw_bands = (0.0,) * NUM_BANDS

        # Ataque rápido para golpes de batería y caída suave estilo visualizador Canva.
        attack = min(1.0, dt * 24.0)
        decay = min(1.0, dt * 7.5)

        rate = attack if raw_vol > self._smooth_vol else decay
        self._smooth_vol += (raw_vol - self._smooth_vol) * rate

        if self._smooth_vol > self._peak_vol:
            self._peak_vol = self._smooth_vol
        else:
            self._peak_vol = max(0.0, self._peak_vol - dt * 0.45)

        if self._smooth_vol > self._avg_vol * 1.38 and self._smooth_vol > 0.16:
            self._beat = 1.0
        else:
            self._beat = max(0.0, self._beat - dt * 4.5)
        self._avg_vol += (self._smooth_vol - self._avg_vol) * min(1.0, dt * 2.5)

        for i in range(NUM_BANDS):
            target = raw_bands[i]
            b_rate = attack if target > self._smooth_bands[i] else decay
            self._smooth_bands[i] += (target - self._smooth_bands[i]) * b_rate

        return AudioSnapshot(
            volume=self._smooth_vol,
            peak=self._peak_vol,
            beat=self._beat,
            bands=tuple(self._smooth_bands),
            source_label=label,
            active=active,
            error=err,
        )

    def __enter__(self) -> AudioAnalyzer:
        self.start()
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.stop()
