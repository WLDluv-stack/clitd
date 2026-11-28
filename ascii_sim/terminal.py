"""Controlador de terminal puro (sin dependencias externas) con soporte de redimensionado."""

from __future__ import annotations

import os
import select
import shutil
import signal
import sys
import termios
import threading
import tty
from types import FrameType


class TerminalController:
    """Gestiona pantalla alternativa, entrada no bloqueante, cursor y eventos SIGWINCH."""

    def __init__(self) -> None:
        self._is_tty = sys.stdin.isatty() and sys.stdout.isatty()
        self._old_termios: list[object] | None = None
        self._old_sigwinch: object = None
        self._sigwinch_installed = False
        self._resize_flag = False
        self._last_size: tuple[int, int] = self.get_size()

    def get_size(self) -> tuple[int, int]:
        """Devuelve (ancho, alto) actual de la terminal."""
        size = shutil.get_terminal_size(fallback=(80, 24))
        return max(1, size.columns), max(1, size.lines)

    def _on_sigwinch(self, _signum: int, _frame: FrameType | None) -> None:
        self._resize_flag = True

    def poll_resize(self) -> tuple[bool, tuple[int, int]]:
        """Detecta si cambió el tamaño de ventana por señal o consulta directa."""
        current = self.get_size()
        changed = self._resize_flag or current != self._last_size
        self._resize_flag = False
        if changed:
            self._last_size = current
        return changed, current

    def __enter__(self) -> TerminalController:
        if hasattr(signal, "SIGWINCH") and threading.current_thread() is threading.main_thread():
            self._old_sigwinch = signal.getsignal(signal.SIGWINCH)
            signal.signal(signal.SIGWINCH, self._on_sigwinch)
            self._sigwinch_installed = True

        if self._is_tty:
            fd = sys.stdin.fileno()
            self._old_termios = termios.tcgetattr(fd)
            tty.setcbreak(fd)
            # Pantalla alternativa, ocultar cursor, desactivar auto-wrap para evitar scroll.
            sys.stdout.write("\x1b[?1049h\x1b[?25l\x1b[?7l\x1b[2J\x1b[H")
            sys.stdout.flush()

        self._last_size = self.get_size()
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        if self._sigwinch_installed and hasattr(signal, "SIGWINCH"):
            signal.signal(signal.SIGWINCH, self._old_sigwinch)
            self._sigwinch_installed = False

        if self._is_tty:
            if self._old_termios is not None:
                try:
                    termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, self._old_termios)
                except termios.error:
                    pass
                self._old_termios = None
            try:
                sys.stdout.write("\x1b[0m\x1b[?7h\x1b[?25h\x1b[?1049l")
                sys.stdout.flush()
            except OSError:
                pass

    def read_keys(self) -> list[str]:
        """Lee teclas disponibles sin bloquear, decodificando flechas y Escape."""
        if not self._is_tty:
            return []

        fd = sys.stdin.fileno()
        keys: list[str] = []
        while True:
            ready, _, _ = select.select([fd], [], [], 0.0)
            if not ready:
                break
            chunk = os.read(fd, 32)
            if not chunk:
                break
            i = 0
            while i < len(chunk):
                b = chunk[i]
                if b == 0x1B:
                    if i + 2 < len(chunk) and chunk[i + 1] == ord("["):
                        code = chr(chunk[i + 2])
                        arrow_map = {
                            "A": "UP",
                            "B": "DOWN",
                            "C": "RIGHT",
                            "D": "LEFT",
                        }
                        if code in arrow_map:
                            keys.append(arrow_map[code])
                            i += 3
                            continue
                    keys.append("ESC")
                    i += 1
                else:
                    keys.append(chr(b))
                    i += 1
        return keys

    def draw_frame(self, lines: list[str], clear_screen: bool = False) -> None:
        """Dibuja un cuadro completo en una sola escritura sincronizada sin parpadeo."""
        prefix = "\x1b[?2026h"
        if clear_screen:
            prefix += "\x1b[2J"
        prefix += "\x1b[H"
        body = "\r\n".join(lines)
        suffix = "\x1b[0m\x1b[?2026l"
        sys.stdout.write(prefix + body + suffix)
        sys.stdout.flush()
