"""Pruebas unitarias para el simulador ASCII (lluvia, nieve, fuego, música)."""

from __future__ import annotations

import re
import unittest
from unittest.mock import patch

from ascii_sim.app import build_arg_parser, format_hud_line
from ascii_sim.audio import AudioAnalyzer, analyze_pcm_s16le
from ascii_sim.simulations import MODE_ORDER, MusicSimulation, SnowSimulation, create_simulation
from ascii_sim.styles import STYLE_ORDER, STYLES, get_style
from ascii_sim.terminal import TerminalController

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def assert_pure_ascii(testcase: unittest.TestCase, text: str) -> None:
    for ch in text:
        code = ord(ch)
        testcase.assertTrue(
            32 <= code <= 126,
            f"Carácter no ASCII imprimible encontrado: {ch!r} (ord={code})",
        )


class TestStyles(unittest.TestCase):
    def test_all_style_glyphs_are_pure_ascii(self) -> None:
        for name, style in STYLES.items():
            with self.subTest(style=name):
                for part in style.rain_chars:
                    assert_pure_ascii(self, part)
                for part in style.snow_chars:
                    assert_pure_ascii(self, part)
                assert_pure_ascii(self, style.fire_ramp)
                assert_pure_ascii(self, style.spark_chars)

    def test_style_aliases(self) -> None:
        self.assertEqual(get_style("clasico").name, "classic")
        self.assertEqual(get_style("cyberpunk").name, "neon")
        self.assertEqual(get_style("monocromo").name, "mono")
        with self.assertRaises(ValueError):
            get_style("inexistente")


class TestSimulations(unittest.TestCase):
    def test_mode_order_includes_music(self) -> None:
        self.assertIn("music", MODE_ORDER)
        self.assertEqual(len(MODE_ORDER), 4)

    def test_modes_and_styles_render_exact_dimensions(self) -> None:
        width, height = 60, 20
        for mode in MODE_ORDER:
            for style_name in STYLE_ORDER:
                with self.subTest(mode=mode, style=style_name):
                    style = get_style(style_name)
                    sim = create_simulation(mode, width, height, style)
                    if isinstance(sim, MusicSimulation):
                        sim.set_audio(0.5, 0.0, (0.3,) * 14)
                    for _ in range(15):
                        sim.step(0.033)
                    lines = sim.render()
                    self.assertEqual(len(lines), height)
                    for line in lines:
                        if not style.use_color:
                            self.assertNotIn("\x1b", line)
                        plain = strip_ansi(line)
                        self.assertEqual(len(plain), width)
                        assert_pure_ascii(self, plain)

    def test_dynamic_resize_across_all_modes(self) -> None:
        sizes = [(40, 12), (110, 35), (25, 8), (1, 1), (80, 24)]
        for mode in MODE_ORDER:
            with self.subTest(mode=mode):
                sim = create_simulation(mode, 40, 12, get_style("storm"))
                if isinstance(sim, MusicSimulation):
                    sim.set_audio(0.6, 0.0, (0.4,) * 14)
                for _ in range(10):
                    sim.step(0.04)
                for w, h in sizes:
                    sim.resize(w, h)
                    sim.step(0.04)
                    lines = sim.render()
                    self.assertEqual(len(lines), h)
                    for line in lines:
                        plain = strip_ansi(line)
                        self.assertEqual(len(plain), w)
                        assert_pure_ascii(self, plain)

    def test_snow_pile_adapts_on_resize(self) -> None:
        sim = SnowSimulation(20, 15, get_style("classic"), intensity=2.0)
        sim._pile = [2.5] * 20
        sim.resize(50, 15)
        self.assertEqual(len(sim._pile), 50)
        self.assertTrue(all(v > 2.0 for v in sim._pile))
        sim.resize(15, 6)
        self.assertEqual(len(sim._pile), 15)
        self.assertTrue(all(v <= sim._max_pile_height() for v in sim._pile))

    def test_rain_populates_new_columns_when_widened(self) -> None:
        sim = create_simulation("rain", 20, 20, get_style("classic"))
        sim.resize(120, 20)
        has_right_drops = any(d.x >= 20 for d in sim._drops)
        self.assertTrue(has_right_drops)


class TestMusicSimulation(unittest.TestCase):
    def test_set_audio_drives_bars(self) -> None:
        sim = MusicSimulation(80, 24, get_style("neon"))
        bands = tuple(i / 14.0 for i in range(14))
        sim.set_audio(0.75, 0.0, bands)
        for _ in range(30):
            sim.step(0.033)
        # Las barras suavizadas deben ser no-cero para bandas > 0.
        self.assertTrue(any(v > 0.01 for v in sim._smooth_bars))

    def test_beat_spawns_sparks(self) -> None:
        sim = MusicSimulation(80, 24, get_style("classic"))
        sim.set_audio(0.6, 0.0, (0.5,) * 14)
        sim.step(0.033)
        # Simula un beat: prev_beat=0.0, beat=0.8.
        sim.set_audio(0.8, 0.8, (0.7,) * 14)
        # Las chispas se generan en set_audio al detectar beat.
        self.assertGreater(len(sim._sparks), 0)

    def test_zero_volume_zero_bars(self) -> None:
        sim = MusicSimulation(60, 20, get_style("mono"))
        sim.set_audio(0.0, 0.0, (0.0,) * 14)
        for _ in range(20):
            sim.step(0.033)
        lines = sim.render()
        self.assertEqual(len(lines), 20)
        # Con volumen 0, todas las líneas internas deben ser espacios vacíos.
        for line in lines[1:]:
            plain = strip_ansi(line)
            self.assertTrue(plain.strip() == "", f"Esperaba vacío, pero: {plain!r}")

    def test_hud_formatting_fits_any_width(self) -> None:
        for mode in MODE_ORDER:
            sim = create_simulation(mode, 80, 24, get_style("mono"))
            for width in (140, 80, 40, 12, 1):
                with self.subTest(mode=mode, width=width):
                    sim.resize(width, 24)
                    hud = format_hud_line(sim, width, paused=True, audio_info="Demo [####      ]")
                    plain = strip_ansi(hud)
                    # Longitud debe coincidir exactamente con el ancho.
                    self.assertEqual(len(plain), width)


class TestAudioAnalyzer(unittest.TestCase):
    def test_demo_mode_snapshot(self) -> None:
        analyzer = AudioAnalyzer(source_mode="demo")
        analyzer.start()
        import time
        time.sleep(0.05)
        snap = analyzer.snapshot(0.033)
        self.assertTrue(snap.active)
        self.assertEqual(snap.source_label, "Demo")
        self.assertIsNone(snap.error)
        self.assertEqual(len(snap.bands), 14)
        # En demo, siempre hay algo de volumen.
        self.assertGreater(snap.volume, 0.0)
        analyzer.stop()

    def test_analyze_pcm_silence(self) -> None:
        silence = [0] * 256
        vol, bands = analyze_pcm_s16le(silence)
        self.assertAlmostEqual(vol, 0.0, places=3)
        for b in bands:
            self.assertAlmostEqual(b, 0.0, places=2)

    def test_analyze_pcm_loud_signal(self) -> None:
        # Señal fuerte: onda cuadrada a mitad de amplitud.
        loud = [16384 if i % 2 == 0 else -16384 for i in range(256)]
        vol, bands = analyze_pcm_s16le(loud)
        self.assertGreater(vol, 0.3)

    def test_cycle_source_mode(self) -> None:
        analyzer = AudioAnalyzer(source_mode="demo")
        result = analyzer.cycle_source_mode()
        self.assertEqual(result, "auto")
        result = analyzer.cycle_source_mode()
        self.assertEqual(result, "monitor")
        result = analyzer.cycle_source_mode()
        self.assertEqual(result, "mic")
        result = analyzer.cycle_source_mode()
        self.assertEqual(result, "demo")


class TestTerminalResizeDetection(unittest.TestCase):
    def test_poll_resize_detects_size_change_and_sigwinch(self) -> None:
        with patch.object(TerminalController, "get_size", side_effect=[(80, 24), (80, 24), (100, 30), (100, 30)]):
            term = TerminalController()
            changed, size = term.poll_resize()
            self.assertFalse(changed)
            self.assertEqual(size, (80, 24))
            changed, size = term.poll_resize()
            self.assertTrue(changed)
            self.assertEqual(size, (100, 30))
            term._on_sigwinch(28, None)
            changed, size = term.poll_resize()
            self.assertTrue(changed)
            self.assertEqual(size, (100, 30))

    def test_arg_parser_defaults(self) -> None:
        parser = build_arg_parser()
        args = parser.parse_args([])
        self.assertEqual(args.mode, "rain")
        self.assertEqual(args.style, "classic")
        self.assertEqual(args.audio_source, "demo")


if __name__ == "__main__":
    unittest.main()
