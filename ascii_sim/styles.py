"""Definición de estilos visuales y paletas ASCII puras."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StyleConfig:
    """Configuración visual y física de un estilo del simulador."""

    name: str
    label: str
    description: str
    use_color: bool
    density_mult: float
    speed_mult: float
    wind_bias: float
    storm_lightning: bool
    rain_chars: tuple[str, str, str, str, str]  # far, mid, near, angled, splash
    rain_colors: tuple[int, int, int, int, int]  # far, mid, near, splash, flash
    snow_chars: tuple[str, str, str, str]  # far, mid, near, pile_ramp
    snow_colors: tuple[int, int, int, int]  # far, mid, near, pile
    fire_ramp: str
    fire_colors: tuple[int, ...]
    spark_chars: str
    spark_color: int
    hud_fg: int
    hud_accent: int


def fg_ansi(color_id: int) -> str:
    """Devuelve la secuencia ANSI 256-color para color de primer plano."""
    return f"\x1b[38;5;{color_id}m"


RESET_ANSI = "\x1b[0m"


STYLES: dict[str, StyleConfig] = {
    "classic": StyleConfig(
        name="classic",
        label="Clásico",
        description="ASCII tradicional con colores naturales",
        use_color=True,
        density_mult=1.0,
        speed_mult=1.0,
        wind_bias=0.0,
        storm_lightning=False,
        rain_chars=(".", ":", "|", "/", ".,~"),
        rain_colors=(33, 39, 81, 159, 231),
        snow_chars=(".", "*", "+", "._-=*#"),
        snow_colors=(246, 153, 231, 195),
        fire_ramp=" .:-=+*#%@",
        fire_colors=(52, 88, 124, 160, 196, 202, 208, 214, 220, 226, 231),
        spark_chars=".*'+",
        spark_color=220,
        hud_fg=252,
        hud_accent=81,
    ),
    "storm": StyleConfig(
        name="storm",
        label="Tormenta",
        description="Ráfagas intensas, relámpagos y llamas altas",
        use_color=True,
        density_mult=1.65,
        speed_mult=1.45,
        wind_bias=1.1,
        storm_lightning=True,
        rain_chars=(":", "|", "!", "/", ",~^*"),
        rain_colors=(24, 32, 39, 195, 231),
        snow_chars=("-", "*", "o", "._~=*#@"),
        snow_colors=(248, 159, 231, 255),
        fire_ramp=" .,:;!+*#%&$@",
        fire_colors=(52, 88, 160, 196, 202, 208, 214, 220, 226, 231),
        spark_chars="*+^'",
        spark_color=226,
        hud_fg=255,
        hud_accent=214,
    ),
    "calm": StyleConfig(
        name="calm",
        label="Brisa",
        description="Caída suave, atmósfera tranquila y fogata baja",
        use_color=True,
        density_mult=0.55,
        speed_mult=0.65,
        wind_bias=-0.15,
        storm_lightning=False,
        rain_chars=(".", ",", "`", "/", ".-"),
        rain_colors=(67, 73, 109, 152, 231),
        snow_chars=(".", "+", "*", "._~"),
        snow_colors=(244, 189, 255, 195),
        fire_ramp=" .'`:-~+=*#",
        fire_colors=(52, 94, 130, 166, 202, 208, 214, 221),
        spark_chars=".'",
        spark_color=214,
        hud_fg=250,
        hud_accent=109,
    ),
    "neon": StyleConfig(
        name="neon",
        label="Neón",
        description="Paleta cyberpunk de alto contraste",
        use_color=True,
        density_mult=1.2,
        speed_mult=1.15,
        wind_bias=0.25,
        storm_lightning=True,
        rain_chars=(":", ";", "!", "/", "+x*"),
        rain_colors=(135, 198, 51, 201, 231),
        snow_chars=("+", "x", "*", ".-+*X#"),
        snow_colors=(141, 51, 213, 123),
        fire_ramp=" .:;+=xX%#@",
        fire_colors=(54, 93, 129, 165, 201, 198, 213, 51, 123, 231),
        spark_chars="+x*",
        spark_color=51,
        hud_fg=255,
        hud_accent=201,
    ),
    "matrix": StyleConfig(
        name="matrix",
        label="Matrix",
        description="Fósforo verde digital con dígitos y glifos",
        use_color=True,
        density_mult=1.25,
        speed_mult=1.1,
        wind_bias=0.0,
        storm_lightning=False,
        rain_chars=(".", "0", "1", "|", ".:*"),
        rain_colors=(22, 28, 34, 46, 193),
        snow_chars=("0", "1", "*", "._01*#"),
        snow_colors=(28, 34, 46, 118),
        fire_ramp=" .,:;01+*#%@",
        fire_colors=(22, 22, 28, 34, 40, 46, 82, 118, 154, 193),
        spark_chars="01*",
        spark_color=154,
        hud_fg=46,
        hud_accent=154,
    ),
    "mono": StyleConfig(
        name="mono",
        label="Monocromo",
        description="ASCII puro sin códigos de color ANSI",
        use_color=False,
        density_mult=1.0,
        speed_mult=1.0,
        wind_bias=0.0,
        storm_lightning=False,
        rain_chars=(".", ":", "|", "/", ".-~"),
        rain_colors=(7, 7, 7, 7, 7),
        snow_chars=(".", "*", "+", "._-=*#"),
        snow_colors=(7, 7, 7, 7),
        fire_ramp=" .:-=+*#%@",
        fire_colors=(7,),
        spark_chars=".*'+",
        spark_color=7,
        hud_fg=7,
        hud_accent=7,
    ),
}

STYLE_ORDER: tuple[str, ...] = tuple(STYLES.keys())


def get_style(name: str) -> StyleConfig:
    """Obtiene un estilo por nombre (insensible a mayúsculas)."""
    key = name.strip().lower()
    aliases = {
        "clasico": "classic",
        "clásico": "classic",
        "natural": "classic",
        "intenso": "storm",
        "lluvia_fuerte": "storm",
        "suave": "calm",
        "brisa": "calm",
        "cyber": "neon",
        "cyberpunk": "neon",
        "retro": "matrix",
        "monocromo": "mono",
        "bw": "mono",
    }
    key = aliases.get(key, key)
    if key not in STYLES:
        available = ", ".join(STYLE_ORDER)
        raise ValueError(f"Estilo desconocido '{name}'. Disponibles: {available}")
    return STYLES[key]
