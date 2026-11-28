"""Simulaciones ASCII de lluvia, nieve y fuego con adaptación dinámica al tamaño."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .styles import RESET_ANSI, StyleConfig, fg_ansi


def render_grid(
    chars: list[list[str]],
    colors: list[list[int | None]],
    use_color: bool,
) -> list[str]:
    """Convierte matrices de caracteres y colores en líneas listas para la terminal."""
    lines: list[str] = []
    if not use_color:
        for row in chars:
            lines.append("".join(row))
        return lines

    for row_chars, row_colors in zip(chars, colors):
        parts: list[str] = []
        active_color: int | None = None
        for ch, col in zip(row_chars, row_colors):
            if ch == " ":
                if active_color is not None:
                    parts.append(RESET_ANSI)
                    active_color = None
                parts.append(" ")
                continue
            if col != active_color:
                if col is None:
                    parts.append(RESET_ANSI)
                else:
                    parts.append(fg_ansi(col))
                active_color = col
            parts.append(ch)
        if active_color is not None:
            parts.append(RESET_ANSI)
        lines.append("".join(parts))
    return lines


def _clamp(val: float, low: float, high: float) -> float:
    return max(low, min(high, val))


def _resample_1d(values: list[float], new_len: int) -> list[float]:
    """Remuestrea una lista 1D suavemente al cambiar el ancho de ventana."""
    if new_len <= 0:
        return []
    old_len = len(values)
    if old_len == 0:
        return [0.0] * new_len
    if old_len == new_len:
        return list(values)
    if new_len == 1:
        return [sum(values) / old_len]

    result: list[float] = []
    scale = (old_len - 1) / (new_len - 1)
    for i in range(new_len):
        pos = i * scale
        lo = int(pos)
        hi = min(lo + 1, old_len - 1)
        frac = pos - lo
        result.append(values[lo] * (1.0 - frac) + values[hi] * frac)
    return result


class BaseSimulation:
    """Clase base común para todas las simulaciones ASCII."""

    mode_name: str = "base"
    mode_label: str = "Base"

    def __init__(
        self,
        width: int,
        height: int,
        style: StyleConfig,
        intensity: float = 1.0,
        wind: float = 0.0,
    ) -> None:
        self.width = max(1, width)
        self.height = max(1, height)
        self.style = style
        self.intensity = _clamp(intensity, 0.3, 2.5)
        self.wind = _clamp(wind, -3.0, 3.0)
        self.elapsed = 0.0

    @property
    def effective_wind(self) -> float:
        return _clamp(self.wind + self.style.wind_bias, -4.0, 4.0)

    def set_style(self, style: StyleConfig) -> None:
        self.style = style

    def set_intensity(self, intensity: float) -> None:
        self.intensity = _clamp(intensity, 0.3, 2.5)

    def set_wind(self, wind: float) -> None:
        self.wind = _clamp(wind, -3.0, 3.0)

    def resize(self, width: int, height: int) -> None:
        self.width = max(1, width)
        self.height = max(1, height)

    def reset(self) -> None:
        self.elapsed = 0.0

    def step(self, dt: float) -> None:
        raise NotImplementedError

    def render(self) -> list[str]:
        raise NotImplementedError


@dataclass
class _RainDrop:
    x: float
    y: float
    speed: float
    layer: int  # 0: lejano, 1: medio, 2: cercano
    glyph_idx: int


@dataclass
class _Splash:
    x: int
    ttl: float
    max_ttl: float


@dataclass
class _LightningBolt:
    cells: list[tuple[int, int, str]]
    ttl: float


class RainSimulation(BaseSimulation):
    """Simulación de lluvia ASCII con capas de profundidad, viento, salpicaduras y relámpagos."""

    mode_name = "rain"
    mode_label = "Lluvia"

    def __init__(
        self,
        width: int,
        height: int,
        style: StyleConfig,
        intensity: float = 1.0,
        wind: float = 0.0,
    ) -> None:
        super().__init__(width, height, style, intensity, wind)
        self._drops: list[_RainDrop] = []
        self._splashes: list[_Splash] = []
        self._bolt: _LightningBolt | None = None
        self._flash_ttl = 0.0
        self._sync_drop_count(fill_screen=True)

    def _target_count(self) -> int:
        area = self.width * self.height
        base = area * 0.042 * self.style.density_mult * self.intensity
        return max(4, min(int(base), area))

    def _spawn_drop(
        self,
        x_range: tuple[int, int] | None = None,
        y_range: tuple[int, int] | None = None,
    ) -> _RainDrop:
        x_lo, x_hi = x_range if x_range else (0, self.width)
        y_lo, y_hi = y_range if y_range else (0, self.height)
        layer = random.choices((0, 1, 2), weights=(45, 35, 20), k=1)[0]
        base_speed = (15.0, 25.0, 38.0)[layer] * random.uniform(0.85, 1.18)
        x = random.uniform(x_lo, max(x_lo + 0.01, float(x_hi)))
        y = random.uniform(y_lo, max(y_lo + 0.01, float(y_hi)))
        return _RainDrop(x=x, y=y, speed=base_speed, layer=layer, glyph_idx=random.randint(0, 1))

    def _sync_drop_count(self, fill_screen: bool = False) -> None:
        target = self._target_count()
        while len(self._drops) < target:
            y_rng = (0, self.height) if fill_screen else (-3, 0)
            self._drops.append(self._spawn_drop(y_range=y_rng))
        if len(self._drops) > target:
            self._drops = self._drops[:target]

    def resize(self, width: int, height: int) -> None:
        old_w = self.width
        old_h = self.height
        super().resize(width, height)

        if self.width > old_w:
            # Llena inmediatamente la nueva franja derecha al ensanchar la terminal.
            area_new = (self.width - old_w) * self.height
            extra = max(1, int(area_new * 0.042 * self.style.density_mult * self.intensity))
            for _ in range(extra):
                self._drops.append(
                    self._spawn_drop(x_range=(old_w, self.width), y_range=(0, self.height))
                )

        if self.height > old_h:
            area_new = self.width * (self.height - old_h)
            extra = max(1, int(area_new * 0.042 * self.style.density_mult * self.intensity))
            for _ in range(extra):
                self._drops.append(
                    self._spawn_drop(x_range=(0, self.width), y_range=(old_h, self.height))
                )

        for d in self._drops:
            d.x = d.x % self.width
            if d.y >= self.height:
                d.y = random.uniform(0.0, max(1.0, self.height - 1.0))

        self._splashes = [s for s in self._splashes if 0 <= s.x < self.width]
        self._bolt = None
        self._sync_drop_count(fill_screen=True)

    def reset(self) -> None:
        super().reset()
        self._drops.clear()
        self._splashes.clear()
        self._bolt = None
        self._flash_ttl = 0.0
        self._sync_drop_count(fill_screen=True)

    def _maybe_trigger_lightning(self, dt: float) -> None:
        if not self.style.storm_lightning or self.width < 8 or self.height < 6:
            return
        if self._bolt is not None or self._flash_ttl > 0.0:
            return
        chance = 0.28 * self.intensity * dt
        if random.random() >= chance:
            return

        bx = random.randint(2, max(2, self.width - 3))
        cells: list[tuple[int, int, str]] = []
        max_row = max(2, int(self.height * random.uniform(0.55, 0.9)))
        for by in range(0, max_row):
            step = random.choice((-1, 0, 0, 1))
            bx = int(_clamp(bx + step, 0, self.width - 1))
            ch = "/" if step < 0 else ("\\" if step > 0 else "|")
            cells.append((bx, by, ch))
            if random.random() < 0.18 and by + 2 < max_row:
                branch_x = int(_clamp(bx + random.choice((-2, 2)), 0, self.width - 1))
                cells.append((branch_x, by + 1, "*" if random.random() < 0.4 else "/"))
        self._bolt = _LightningBolt(cells=cells, ttl=0.14)
        self._flash_ttl = 0.16

    def step(self, dt: float) -> None:
        dt = min(dt, 0.1)
        self.elapsed += dt
        self._sync_drop_count(fill_screen=False)

        eff_wind = self.effective_wind
        speed_factor = self.style.speed_mult * (0.75 + 0.25 * self.intensity)

        for d in self._drops:
            vy = d.speed * speed_factor
            vx = eff_wind * (4.0 + d.layer * 3.0)
            d.y += vy * dt
            d.x = (d.x + vx * dt) % self.width

            if d.y >= self.height:
                if d.layer >= 1 and len(self._splashes) < self.width:
                    self._splashes.append(_Splash(x=int(d.x), ttl=0.18, max_ttl=0.18))
                d.y = random.uniform(-2.0, 0.0)
                d.x = random.uniform(0.0, float(self.width))

        alive_splashes: list[_Splash] = []
        for s in self._splashes:
            s.ttl -= dt
            if s.ttl > 0.0:
                alive_splashes.append(s)
        self._splashes = alive_splashes

        if self._flash_ttl > 0.0:
            self._flash_ttl = max(0.0, self._flash_ttl - dt)
        if self._bolt is not None:
            self._bolt.ttl -= dt
            if self._bolt.ttl <= 0.0:
                self._bolt = None
        else:
            self._maybe_trigger_lightning(dt)

    def render(self) -> list[str]:
        chars = [[" "] * self.width for _ in range(self.height)]
        colors: list[list[int | None]] = [[None] * self.width for _ in range(self.height)]

        far_c, mid_c, near_c, angled_c, splash_chars = self.style.rain_chars
        far_col, mid_col, near_col, splash_col, flash_col = self.style.rain_colors
        eff_wind = self.effective_wind
        flashing = self._flash_ttl > 0.0

        for d in self._drops:
            iy = int(d.y)
            ix = int(d.x) % self.width
            if not (0 <= iy < self.height):
                continue

            if self.style.name == "matrix":
                ch = (far_c, mid_c, near_c)[d.layer]
                if d.layer >= 1 and random.random() < 0.08:
                    ch = angled_c
            else:
                if abs(eff_wind) >= 0.7 and d.layer >= 1:
                    ch = "\\" if eff_wind > 0 else angled_c
                else:
                    ch = (far_c, mid_c, near_c)[d.layer]

            col = flash_col if flashing else (far_col, mid_col, near_col)[d.layer]
            chars[iy][ix] = ch
            colors[iy][ix] = col

        bottom = self.height - 1
        for s in self._splashes:
            if 0 <= s.x < self.width:
                progress = 1.0 - (s.ttl / s.max_ttl)
                idx = min(len(splash_chars) - 1, int(progress * len(splash_chars)))
                chars[bottom][s.x] = splash_chars[idx]
                colors[bottom][s.x] = flash_col if flashing else splash_col
                if progress > 0.4 and self.width >= 3:
                    for dx in (-1, 1):
                        nx = s.x + dx
                        if 0 <= nx < self.width and chars[bottom][nx] == " ":
                            chars[bottom][nx] = "."
                            colors[bottom][nx] = splash_col

        if self._bolt is not None:
            for bx, by, bch in self._bolt.cells:
                if 0 <= by < self.height and 0 <= bx < self.width:
                    chars[by][bx] = bch
                    colors[by][bx] = flash_col

        return render_grid(chars, colors, self.style.use_color)


@dataclass
class _SnowFlake:
    x: float
    y: float
    speed: float
    layer: int
    phase: float
    sway_amp: float
    sway_freq: float


class SnowSimulation(BaseSimulation):
    """Simulación de nieve ASCII con oscilación orgánica y acumulación adaptable."""

    mode_name = "snow"
    mode_label = "Nieve"

    def __init__(
        self,
        width: int,
        height: int,
        style: StyleConfig,
        intensity: float = 1.0,
        wind: float = 0.0,
    ) -> None:
        super().__init__(width, height, style, intensity, wind)
        self._flakes: list[_SnowFlake] = []
        self._pile: list[float] = [0.0] * self.width
        self._sync_flake_count(fill_screen=True)

    def _max_pile_height(self) -> float:
        if self.height <= 3:
            return 0.5
        return max(0.8, min(self.height * 0.22, 6.0))

    def _target_count(self) -> int:
        area = self.width * self.height
        base = area * 0.032 * self.style.density_mult * self.intensity
        return max(4, min(int(base), area))

    def _spawn_flake(
        self,
        x_range: tuple[int, int] | None = None,
        y_range: tuple[int, int] | None = None,
    ) -> _SnowFlake:
        x_lo, x_hi = x_range if x_range else (0, self.width)
        y_lo, y_hi = y_range if y_range else (0, self.height)
        layer = random.choices((0, 1, 2), weights=(40, 40, 20), k=1)[0]
        speed = (3.0, 5.2, 7.6)[layer] * random.uniform(0.8, 1.2)
        return _SnowFlake(
            x=random.uniform(x_lo, max(x_lo + 0.01, float(x_hi))),
            y=random.uniform(y_lo, max(y_lo + 0.01, float(y_hi))),
            speed=speed,
            layer=layer,
            phase=random.uniform(0.0, math.tau),
            sway_amp=random.uniform(0.8, 2.4),
            sway_freq=random.uniform(1.0, 2.6),
        )

    def _sync_flake_count(self, fill_screen: bool = False) -> None:
        target = self._target_count()
        while len(self._flakes) < target:
            y_rng = (0, self.height) if fill_screen else (-2, 0)
            self._flakes.append(self._spawn_flake(y_range=y_rng))
        if len(self._flakes) > target:
            self._flakes = self._flakes[:target]

    def resize(self, width: int, height: int) -> None:
        old_w = self.width
        old_h = self.height
        super().resize(width, height)

        self._pile = _resample_1d(self._pile, self.width)
        max_pile = self._max_pile_height()
        self._pile = [min(v, max_pile) for v in self._pile]

        if self.width > old_w:
            area_new = (self.width - old_w) * self.height
            extra = max(1, int(area_new * 0.032 * self.style.density_mult * self.intensity))
            for _ in range(extra):
                self._flakes.append(
                    self._spawn_flake(x_range=(old_w, self.width), y_range=(0, self.height))
                )

        if self.height > old_h:
            area_new = self.width * (self.height - old_h)
            extra = max(1, int(area_new * 0.032 * self.style.density_mult * self.intensity))
            for _ in range(extra):
                self._flakes.append(
                    self._spawn_flake(x_range=(0, self.width), y_range=(old_h, self.height))
                )

        for f in self._flakes:
            f.x = f.x % self.width
            if f.y >= self.height:
                f.y = random.uniform(0.0, max(1.0, self.height - 1.0))

        self._sync_flake_count(fill_screen=True)

    def reset(self) -> None:
        super().reset()
        self._pile = [0.0] * self.width
        self._flakes.clear()
        self._sync_flake_count(fill_screen=True)

    def _smooth_pile(self) -> None:
        if self.width < 2:
            return
        max_pile = self._max_pile_height()
        for i in range(self.width):
            if i > 0 and self._pile[i] - self._pile[i - 1] > 0.55:
                diff = (self._pile[i] - self._pile[i - 1]) * 0.25
                self._pile[i] -= diff
                self._pile[i - 1] += diff
            if i + 1 < self.width and self._pile[i] - self._pile[i + 1] > 0.55:
                diff = (self._pile[i] - self._pile[i + 1]) * 0.25
                self._pile[i] -= diff
                self._pile[i + 1] += diff
            if self._pile[i] > max_pile:
                self._pile[i] = max_pile

    def step(self, dt: float) -> None:
        dt = min(dt, 0.1)
        self.elapsed += dt
        self._sync_flake_count(fill_screen=False)

        eff_wind = self.effective_wind
        speed_factor = self.style.speed_mult * (0.75 + 0.25 * self.intensity)
        max_pile = self._max_pile_height()

        for f in self._flakes:
            sway = math.sin(self.elapsed * f.sway_freq + f.phase) * f.sway_amp
            vx = eff_wind * (1.8 + 0.8 * f.layer) + sway
            vy = f.speed * speed_factor
            f.x = (f.x + vx * dt) % self.width
            f.y += vy * dt

            col = int(f.x) % self.width
            surface_y = max(1.0, self.height - self._pile[col] - 0.15)
            if f.y >= surface_y:
                if self._pile[col] < max_pile:
                    self._pile[col] = min(max_pile, self._pile[col] + 0.11 * (1 + f.layer * 0.3))
                f.y = random.uniform(-2.0, 0.0)
                f.x = random.uniform(0.0, float(self.width))

        # Ligero asentamiento para mantener el banco de nieve vivo.
        if self.elapsed > 0.0:
            settle = 0.025 * dt
            for i in range(self.width):
                if self._pile[i] > max_pile * 0.85:
                    self._pile[i] = max(0.0, self._pile[i] - settle)
        self._smooth_pile()

    def render(self) -> list[str]:
        chars = [[" "] * self.width for _ in range(self.height)]
        colors: list[list[int | None]] = [[None] * self.width for _ in range(self.height)]

        far_c, mid_c, near_c, pile_ramp = self.style.snow_chars
        far_col, mid_col, near_col, pile_col = self.style.snow_colors

        for f in self._flakes:
            iy = int(f.y)
            ix = int(f.x) % self.width
            if 0 <= iy < self.height:
                chars[iy][ix] = (far_c, mid_c, near_c)[f.layer]
                colors[iy][ix] = (far_col, mid_col, near_col)[f.layer]

        # Dibuja la acumulación en la base.
        for x in range(self.width):
            depth = self._pile[x]
            if depth <= 0.05:
                continue
            full_rows = int(depth)
            frac = depth - full_rows
            for offset in range(full_rows):
                ry = self.height - 1 - offset
                if 0 <= ry < self.height:
                    chars[ry][x] = pile_ramp[-1]
                    colors[ry][x] = pile_col
            if frac > 0.08:
                ry = self.height - 1 - full_rows
                if 0 <= ry < self.height:
                    idx = min(len(pile_ramp) - 1, int(frac * len(pile_ramp)))
                    chars[ry][x] = pile_ramp[idx]
                    colors[ry][x] = pile_col

        return render_grid(chars, colors, self.style.use_color)


@dataclass
class _Spark:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    max_life: float
    char: str


class FireSimulation(BaseSimulation):
    """Simulación de fuego ASCII por propagación térmica y chispas ascendentes."""

    mode_name = "fire"
    mode_label = "Fuego"

    def __init__(
        self,
        width: int,
        height: int,
        style: StyleConfig,
        intensity: float = 1.0,
        wind: float = 0.0,
    ) -> None:
        super().__init__(width, height, style, intensity, wind)
        self._heat: list[list[float]] = [[0.0] * self.width for _ in range(self.height)]
        self._sparks: list[_Spark] = []
        self._accum = 0.0
        self._seed_base()
        # Precalienta ligeramente para que arranque con llama visible desde el primer cuadro.
        for _ in range(min(30, max(8, self.height))):
            self._tick_fire()

    def _seed_base(self) -> None:
        if self.height <= 0 or self.width <= 0:
            return
        bottom = self.height - 1
        calm_mode = self.style.name == "calm"
        storm_mode = self.style.name == "storm"

        for x in range(self.width):
            if calm_mode:
                # Fogata centrada con bordes suaves.
                dist = abs(x - (self.width - 1) / 2.0) / max(1.0, self.width / 2.0)
                base_val = max(0.0, 1.0 - (dist ** 1.7) * 1.15)
                self._heat[bottom][x] = _clamp(
                    base_val * random.uniform(0.55, 1.0) * (0.75 + 0.25 * self.intensity),
                    0.0,
                    1.0,
                )
            elif storm_mode:
                self._heat[bottom][x] = _clamp(
                    random.uniform(0.82, 1.0) * (0.85 + 0.15 * self.intensity), 0.0, 1.0
                )
            else:
                wave = 0.86 + 0.14 * math.sin(x * 0.35 + self.elapsed * 5.0)
                self._heat[bottom][x] = _clamp(
                    wave * random.uniform(0.65, 1.05) * (0.75 + 0.25 * self.intensity),
                    0.0,
                    1.0,
                )

    def resize(self, width: int, height: int) -> None:
        old_w = self.width
        old_h = self.height
        super().resize(width, height)

        if old_h <= 0 or old_w <= 0:
            self._heat = [[0.0] * self.width for _ in range(self.height)]
            self._seed_base()
            return

        # Remuestrea horizontalmente cada fila existente y luego alinea desde la base.
        horiz_resized = [_resample_1d(row, self.width) for row in self._heat]
        new_heat: list[list[float]] = [[0.0] * self.width for _ in range(self.height)]

        if self.height == 1:
            new_heat[0] = list(horiz_resized[-1])
        else:
            for ny in range(self.height):
                # Mapea proporcionalmente anclando la base en height - 1.
                rel_from_bottom = (self.height - 1 - ny) / max(1, self.height - 1)
                oy = int(round((old_h - 1) * (1.0 - rel_from_bottom)))
                oy = max(0, min(old_h - 1, oy))
                new_heat[ny] = list(horiz_resized[oy])

        self._heat = new_heat
        self._sparks = [
            s for s in self._sparks if 0.0 <= s.x < self.width and 0.0 <= s.y < self.height
        ]
        self._seed_base()

    def reset(self) -> None:
        super().reset()
        self._heat = [[0.0] * self.width for _ in range(self.height)]
        self._sparks.clear()
        self._seed_base()

    def _tick_fire(self) -> None:
        self._seed_base()
        if self.height < 2:
            return

        eff_wind = self.effective_wind
        if self.style.name == "calm":
            flame_ratio = 0.45
        elif self.style.name == "storm":
            flame_ratio = 0.92
        else:
            flame_ratio = 0.72

        flame_ratio = _clamp(flame_ratio * (0.75 + 0.25 * self.intensity), 0.25, 1.05)
        avg_cool = 1.0 / max(3.0, self.height * flame_ratio)

        new_heat = [list(row) for row in self._heat]
        for y in range(self.height - 1):
            below_row = self._heat[y + 1]
            for x in range(self.width):
                wind_shift = int(round(-eff_wind * 0.45)) if random.random() < 0.65 else 0
                jitter = random.choice((-1, 0, 0, 0, 1))
                sx = (x + wind_shift + jitter) % self.width
                left_x = (sx - 1) % self.width
                right_x = (sx + 1) % self.width
                sampled = below_row[sx] * 0.72 + (below_row[left_x] + below_row[right_x]) * 0.14
                cool = random.uniform(0.18, 1.85) * avg_cool
                new_heat[y][x] = max(0.0, sampled - cool)

        self._heat = new_heat

        # Emisión de chispas ascendentes.
        spark_rate = 0.28 * self.style.density_mult * self.intensity
        if self.height >= 4 and len(self._sparks) < max(6, self.width // 3):
            if random.random() < spark_rate:
                sx = random.randint(0, self.width - 1)
                sy = random.randint(max(1, self.height // 2), self.height - 1)
                if self._heat[sy][sx] > 0.45:
                    life = random.uniform(0.45, 1.25)
                    self._sparks.append(
                        _Spark(
                            x=float(sx),
                            y=float(sy),
                            vx=eff_wind * 3.5 + random.uniform(-2.0, 2.0),
                            vy=-random.uniform(7.0, 15.0) * self.style.speed_mult,
                            life=life,
                            max_life=life,
                            char=random.choice(self.style.spark_chars),
                        )
                    )

    def step(self, dt: float) -> None:
        dt = min(dt, 0.1)
        self.elapsed += dt

        step_interval = 1.0 / (28.0 * self.style.speed_mult)
        self._accum += dt
        ticks = 0
        while self._accum >= step_interval and ticks < 4:
            self._accum -= step_interval
            self._tick_fire()
            ticks += 1

        eff_wind = self.effective_wind
        alive_sparks: list[_Spark] = []
        for sp in self._sparks:
            sp.life -= dt
            if sp.life <= 0.0:
                continue
            sp.x = (sp.x + (sp.vx + eff_wind * 2.0 + random.uniform(-1.5, 1.5)) * dt) % self.width
            sp.y += sp.vy * dt
            if 0.0 <= sp.y < self.height:
                alive_sparks.append(sp)
        self._sparks = alive_sparks

    def render(self) -> list[str]:
        chars = [[" "] * self.width for _ in range(self.height)]
        colors: list[list[int | None]] = [[None] * self.width for _ in range(self.height)]

        ramp = self.style.fire_ramp
        palette = self.style.fire_colors
        ramp_max = len(ramp) - 1
        pal_max = len(palette) - 1

        for y in range(self.height):
            row = self._heat[y]
            for x in range(self.width):
                val = row[x]
                if val <= 0.04:
                    continue
                c_idx = min(ramp_max, max(1, int(val * ramp_max + 0.5)))
                p_idx = min(pal_max, max(0, int(val * pal_max)))
                chars[y][x] = ramp[c_idx]
                colors[y][x] = palette[p_idx]

        for sp in self._sparks:
            iy = int(sp.y)
            ix = int(sp.x) % self.width
            if 0 <= iy < self.height and self._heat[iy][ix] < 0.45:
                chars[iy][ix] = sp.char
                colors[iy][ix] = self.style.spark_color

        return render_grid(chars, colors, self.style.use_color)


@dataclass
class _MusicSpark:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    char: str


class MusicSimulation(BaseSimulation):
    """Visualizador de música ASCII con barras de frecuencia reactivas al volumen."""

    mode_name = "music"
    mode_label = "Música"

    def __init__(
        self,
        width: int,
        height: int,
        style: StyleConfig,
        intensity: float = 1.0,
        wind: float = 0.0,
    ) -> None:
        super().__init__(width, height, style, intensity, wind)
        self._num_bands = 14
        self._target_bars: list[float] = [0.0] * self._num_bands
        self._smooth_bars: list[float] = [0.0] * self._num_bands
        self._peaks: list[float] = [0.0] * self._num_bands
        self._sparks: list[_MusicSpark] = []
        self._volume = 0.0
        self._beat = 0.0
        self._prev_beat = 0.0
        self._flash_ttl = 0.0

    def set_audio(
        self,
        volume: float,
        beat: float,
        bands: tuple[float, ...] | list[float],
    ) -> None:
        """Recibe datos de audio del analizador para alimentar la visualización."""
        self._volume = _clamp(volume, 0.0, 1.0)
        self._prev_beat = self._beat
        self._beat = beat

        # Destello y chispas al detectar un golpe rítmico.
        if beat > 0.5 and self._prev_beat < 0.3:
            self._flash_ttl = 0.09
            num_sparks = max(2, int(self.width * 0.07 * self.intensity))
            for _ in range(num_sparks):
                sx = random.randint(0, max(0, self.width - 1))
                band_idx = min(
                    self._num_bands - 1,
                    int(sx / max(1, self.width) * self._num_bands),
                )
                bar_h = self._smooth_bars[band_idx]
                sy = max(0.0, self.height - 1.0 - bar_h * self.height * 0.8)
                self._sparks.append(
                    _MusicSpark(
                        x=float(sx),
                        y=sy,
                        vx=random.uniform(-4.0, 4.0) + self.effective_wind * 2.0,
                        vy=random.uniform(-12.0, -6.0),
                        life=random.uniform(0.3, 0.9),
                        char=random.choice(self.style.spark_chars),
                    )
                )

        for i in range(min(len(bands), self._num_bands)):
            self._target_bars[i] = _clamp(bands[i] * self.intensity, 0.0, 1.0)

    def resize(self, width: int, height: int) -> None:
        super().resize(width, height)
        self._sparks = [
            s
            for s in self._sparks
            if 0.0 <= s.x < self.width and 0.0 <= s.y < self.height
        ]

    def reset(self) -> None:
        super().reset()
        self._smooth_bars = [0.0] * self._num_bands
        self._peaks = [0.0] * self._num_bands
        self._sparks.clear()
        self._flash_ttl = 0.0

    def step(self, dt: float) -> None:
        dt = min(dt, 0.1)
        self.elapsed += dt

        # Suavizado de barras: ataque rápido para golpes, caída más suave.
        attack = min(1.0, dt * 24.0)
        decay = min(1.0, dt * 7.0)
        for i in range(self._num_bands):
            target = self._target_bars[i]
            rate = attack if target > self._smooth_bars[i] else decay
            self._smooth_bars[i] += (target - self._smooth_bars[i]) * rate

        # Picos con caída lenta.
        for i in range(self._num_bands):
            if self._smooth_bars[i] > self._peaks[i]:
                self._peaks[i] = self._smooth_bars[i]
            else:
                self._peaks[i] = max(0.0, self._peaks[i] - dt * 0.55)

        # Actualizar chispas.
        alive: list[_MusicSpark] = []
        eff_wind = self.effective_wind
        for sp in self._sparks:
            sp.life -= dt
            if sp.life <= 0.0:
                continue
            sp.x = (sp.x + (sp.vx + eff_wind + random.uniform(-1.0, 1.0)) * dt) % self.width
            sp.y += sp.vy * dt
            if 0.0 <= sp.y < self.height:
                alive.append(sp)
        self._sparks = alive

        if self._flash_ttl > 0.0:
            self._flash_ttl = max(0.0, self._flash_ttl - dt)

    def render(self) -> list[str]:
        chars = [[" "] * self.width for _ in range(self.height)]
        colors: list[list[int | None]] = [[None] * self.width for _ in range(self.height)]

        ramp = self.style.fire_ramp
        palette = self.style.fire_colors
        ramp_max = len(ramp) - 1
        pal_max = len(palette) - 1

        # Interpola bandas al ancho de la terminal para un aspecto fluido.
        bar_values = _resample_1d(self._smooth_bars, self.width)
        peak_values = _resample_1d(list(self._peaks), self.width)

        usable_h = max(1, self.height - 1)
        flash_boost = 0.15 if self._flash_ttl > 0.0 else 0.0

        for x in range(self.width):
            val = _clamp(bar_values[x] + flash_boost, 0.0, 1.0)
            bar_h = int(val * usable_h * 0.92)
            if bar_h <= 0:
                continue

            for offset in range(min(bar_h, usable_h)):
                row = self.height - 1 - offset
                if row < 1:
                    break
                rel = (offset + 1) / max(1, bar_h)
                boosted = _clamp(rel + flash_boost, 0.0, 1.0)
                c_idx = min(ramp_max, max(1, int(boosted * ramp_max)))
                p_idx = min(pal_max, max(0, int(boosted * pal_max)))
                chars[row][x] = ramp[c_idx]
                colors[row][x] = palette[p_idx]

            # Indicador de pico.
            peak_h = int(peak_values[x] * usable_h * 0.92)
            peak_row = self.height - 1 - peak_h
            if 1 <= peak_row < self.height and peak_values[x] > 0.06:
                chars[peak_row][x] = "-"
                colors[peak_row][x] = palette[pal_max]

        for sp in self._sparks:
            iy = int(sp.y)
            ix = int(sp.x) % self.width
            if 1 <= iy < self.height:
                chars[iy][ix] = sp.char
                colors[iy][ix] = self.style.spark_color

        return render_grid(chars, colors, self.style.use_color)


SIMULATION_CLASSES: dict[str, type[BaseSimulation]] = {
    "rain": RainSimulation,
    "snow": SnowSimulation,
    "fire": FireSimulation,
    "music": MusicSimulation,
}

MODE_ORDER: tuple[str, ...] = ("rain", "snow", "fire", "music")


def create_simulation(
    mode: str,
    width: int,
    height: int,
    style: StyleConfig,
    intensity: float = 1.0,
    wind: float = 0.0,
) -> BaseSimulation:
    """Crea una instancia de simulación por nombre (acepta alias en español)."""
    key = mode.strip().lower()
    aliases = {
        "lluvia": "rain",
        "nieve": "snow",
        "fuego": "fire",
        "musica": "music",
    }
    key = aliases.get(key, key)
    if key not in SIMULATION_CLASSES:
        raise ValueError(f"Modo desconocido '{mode}'. Disponibles: {', '.join(MODE_ORDER)}")
    return SIMULATION_CLASSES[key](
        width=width,
        height=height,
        style=style,
        intensity=intensity,
        wind=wind,
    )
