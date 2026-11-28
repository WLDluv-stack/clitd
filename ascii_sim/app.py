"""Aplicación principal, barra de estado (HUD) y controles interactivos."""

from __future__ import annotations

import argparse
import time

from .audio import AudioAnalyzer
from .simulations import MODE_ORDER, BaseSimulation, MusicSimulation, create_simulation
from .styles import RESET_ANSI, STYLE_ORDER, StyleConfig, fg_ansi, get_style
from .terminal import TerminalController


def format_hud_line(
    sim: BaseSimulation,
    width: int,
    paused: bool,
    audio_info: str = "",
) -> str:
    """Construye una línea compacta de HUD ajustada al ancho actual."""
    if width <= 0:
        return ""

    pause_tag = " [PAUSA]" if paused else ""
    wind_val = sim.wind
    wind_str = f"{wind_val:+.1f}" if abs(wind_val) >= 0.05 else "0.0"
    audio_tag = f" | {audio_info}" if audio_info else ""

    full_text = (
        f" {sim.mode_label.upper()} | Estilo: {sim.style.label} ({sim.style.name})"
        f" | {sim.width}x{sim.height} | Int:{sim.intensity:.1f} Viento:{wind_str}"
        f"{audio_tag}{pause_tag}"
        " | [1-4/m]Modo [s]Estilo [+/-]Int [</>]Viento [o]Audio [p]Pausa [h]HUD [q]Salir "
    )
    medium_text = (
        f" {sim.mode_label} | {sim.style.label} | {sim.width}x{sim.height}"
        f" | I:{sim.intensity:.1f}{audio_tag}{pause_tag}"
        " | [m]Modo [s]Est [o]Audio [h]HUD [q]Salir "
    )
    short_text = f" {sim.mode_label} | {sim.style.label}{audio_tag}{pause_tag} "

    if len(full_text) <= width:
        plain = full_text.ljust(width)
    elif len(medium_text) <= width:
        plain = medium_text.ljust(width)
    elif len(short_text) <= width:
        plain = short_text.ljust(width)
    else:
        plain = short_text[:width]

    if not sim.style.use_color:
        return plain

    return f"\x1b[7m{fg_ansi(sim.style.hud_accent)}{plain}{RESET_ANSI}"


def build_arg_parser() -> argparse.ArgumentParser:
    """Configura los argumentos de línea de comandos."""
    parser = argparse.ArgumentParser(
        prog="simulador",
        description="Simulador ASCII de lluvia, nieve, fuego y visualización musical.",
    )
    parser.add_argument(
        "-m", "--mode", default="rain",
        help="Modo inicial: rain, snow, fire, music (por defecto: rain)",
    )
    parser.add_argument(
        "-s", "--style", default="classic",
        help=f"Estilo visual: {', '.join(STYLE_ORDER)} (por defecto: classic)",
    )
    parser.add_argument(
        "--fps", type=float, default=30.0,
        help="Cuadros por segundo objetivo (por defecto: 30)",
    )
    parser.add_argument(
        "--intensity", type=float, default=1.0,
        help="Intensidad inicial entre 0.3 y 2.5 (por defecto: 1.0)",
    )
    parser.add_argument(
        "--wind", type=float, default=0.0,
        help="Viento inicial entre -3.0 y 3.0 (por defecto: 0.0)",
    )
    parser.add_argument(
        "--no-hud", action="store_true",
        help="Oculta la barra superior de controles",
    )
    parser.add_argument(
        "--no-color", action="store_true",
        help="Fuerza el estilo monocromo sin secuencias de color ANSI",
    )
    parser.add_argument(
        "--audio-source", default="demo",
        choices=["auto", "monitor", "mic", "demo"],
        help="Fuente de audio para el modo música: auto, monitor, mic, demo (por defecto: demo)",
    )
    parser.add_argument(
        "--duration", type=float, default=0.0, metavar="SEG",
        help="Ejecuta durante N segundos y sale automáticamente (0 = infinito)",
    )
    return parser


def _cycle_next(items: tuple[str, ...], current: str, step: int = 1) -> str:
    idx = items.index(current)
    return items[(idx + step) % len(items)]


def run_app(args: argparse.Namespace) -> int:
    """Ejecuta el bucle principal del simulador."""
    style: StyleConfig = get_style("mono" if args.no_color else args.style)
    fps = max(5.0, min(120.0, float(args.fps)))
    frame_duration = 1.0 / fps
    show_hud = not args.no_hud
    paused = False
    duration_sec = max(0.0, float(args.duration))

    with TerminalController() as term, AudioAnalyzer(source_mode=args.audio_source) as audio:
        width, height = term.get_size()
        sim = create_simulation(
            mode=args.mode,
            width=width,
            height=height,
            style=style,
            intensity=args.intensity,
            wind=args.wind,
        )

        start_time = time.monotonic()
        last_time = start_time
        need_clear = True

        while True:
            now = time.monotonic()
            dt = now - last_time
            last_time = now

            if duration_sec > 0.0 and (now - start_time) >= duration_sec:
                break

            resized, (new_w, new_h) = term.poll_resize()
            if resized:
                sim.resize(new_w, new_h)
                need_clear = True

            for key in term.read_keys():
                if key in ("q", "Q", "ESC", "\x03"):
                    return 0
                if key == "1":
                    sim = create_simulation("rain", sim.width, sim.height, sim.style, sim.intensity, sim.wind)
                    need_clear = True
                elif key == "2":
                    sim = create_simulation("snow", sim.width, sim.height, sim.style, sim.intensity, sim.wind)
                    need_clear = True
                elif key == "3":
                    sim = create_simulation("fire", sim.width, sim.height, sim.style, sim.intensity, sim.wind)
                    need_clear = True
                elif key == "4":
                    sim = create_simulation("music", sim.width, sim.height, sim.style, sim.intensity, sim.wind)
                    need_clear = True
                elif key in ("m", "M", "\t"):
                    next_mode = _cycle_next(MODE_ORDER, sim.mode_name, 1)
                    sim = create_simulation(next_mode, sim.width, sim.height, sim.style, sim.intensity, sim.wind)
                    need_clear = True
                elif key in ("s", "]"):
                    sim.set_style(get_style(_cycle_next(STYLE_ORDER, sim.style.name, 1)))
                elif key in ("S", "["):
                    sim.set_style(get_style(_cycle_next(STYLE_ORDER, sim.style.name, -1)))
                elif key in ("+", "=", "UP"):
                    sim.set_intensity(sim.intensity + 0.2)
                elif key in ("-", "_", "DOWN"):
                    sim.set_intensity(sim.intensity - 0.2)
                elif key in ("RIGHT", "d", "D"):
                    sim.set_wind(sim.wind + 0.3)
                elif key in ("LEFT", "a", "A"):
                    sim.set_wind(sim.wind - 0.3)
                elif key in ("w", "W"):
                    sim.set_wind(0.0)
                elif key in ("p", "P", " "):
                    paused = not paused
                elif key in ("h", "H", "?"):
                    show_hud = not show_hud
                elif key in ("r", "R"):
                    sim.reset()
                elif key in ("o", "O"):
                    audio.cycle_source_mode()

            # Alimenta datos de audio al modo música.
            snap = audio.snapshot(dt)
            audio_info = ""
            if isinstance(sim, MusicSimulation):
                sim.set_audio(snap.volume, snap.beat, snap.bands)
                bar_fill = "#" * int(snap.volume * 10)
                audio_info = f"{snap.source_label} [{bar_fill:<10}]"

            if not paused:
                sim.step(dt)

            lines = sim.render()
            if show_hud and lines:
                lines[0] = format_hud_line(sim, sim.width, paused, audio_info)

            term.draw_frame(lines, clear_screen=need_clear)
            need_clear = False

            elapsed_frame = time.monotonic() - now
            sleep_for = frame_duration - elapsed_frame
            if sleep_for > 0.0:
                time.sleep(sleep_for)

    return 0


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada CLI."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    try:
        return run_app(args)
    except KeyboardInterrupt:
        return 0
    except ValueError as exc:
        parser.error(str(exc))
        return 2
