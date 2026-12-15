# clitd

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Linux](https://img.shields.io/badge/Platform-Linux-lightgrey.svg)](https://github.com/WLDluv-stack/clitd)
[![No dependencies](https://img.shields.io/badge/Dependencias-ninguna-green.svg)](https://github.com/WLDluv-stack/clitd)

Simulador ASCII de **lluvia, nieve, fuego y música** en la terminal, en Python puro. Sin dependencias externas: solo la biblioteca estándar.

## 🎬 Demo

🌧️ **Lluvia** — `python3 simulador.py -m rain`

![Demo lluvia](assets/demo-rain.gif)

[Ver el video completo (mp4)](assets/demo-rain.mp4)

🔥 **Fuego** — `python3 simulador.py -m fire`

![Demo fuego](assets/demo-fire.gif)

[Ver el video completo (mp4)](assets/demo-fire.mp4)

❄️ **Nieve** — `python3 simulador.py -m snow`

![Demo nieve](assets/demo-snow.gif)

[Ver el video completo (mp4)](assets/demo-snow.mp4)

## Modos

| Modo | Qué hace |
| --- | --- |
| 🌧️ `rain` | Lluvia con gotas en 3 planos de profundidad, salpicaduras y relámpagos en tormenta |
| ❄️ `snow` | Nieve que cae, se acumula en el suelo y se adapta al redimensionar la terminal |
| 🔥 `fire` | Fuego con brasas, chispas y rampa de calor animada |
| 🎵 `music` | Visualización de audio en tiempo real (barras por bandas de frecuencia) |

## Estilos

Seis paletas visuales: `classic`, `storm`, `calm`, `neon`, `matrix` y `mono`. Cada una cambia glifos, colores, densidad, velocidad y comportamiento (por ejemplo, `storm` añade relámpagos).

## 📦 Instalación

Como herramienta global, para ejecutar `clitd` desde cualquier carpeta sin estar en el proyecto. Con [pipx](https://pipx.pypa.io/):

```bash
pipx install git+https://github.com/WLDluv-stack/clitd.git
```

O con [uv](https://docs.astral.sh/uv/):

```bash
uv tool install git+https://github.com/WLDluv-stack/clitd.git
```

Desde un clon local:

```bash
git clone https://github.com/WLDluv-stack/clitd.git
cd clitd
pipx install .
```

No hay dependencias que gestionar: es solo la biblioteca estándar de Python (3.10+). pipx y uv lo instalan en su propio entorno aislado, sin tocar el Python del sistema.

Sin instalar nada también funciona desde el clon:

```bash
git clone https://github.com/WLDluv-stack/clitd.git
cd clitd
python3 simulador.py
```

## ▶️ Uso

Ya instalado como herramienta global, desde cualquier carpeta:

```bash
clitd
clitd -m fire -s neon
```

Desde el clon, sin instalar:

```bash
python3 simulador.py
```

O como módulo:

```bash
python3 -m ascii_sim
```

### Opciones

```bash
python3 simulador.py -m fire -s neon --intensity 1.5 --wind 0.5
```

| Opción | Descripción |
| --- | --- |
| `-m, --mode` | Modo inicial: `rain`, `snow`, `fire`, `music` (por defecto: `rain`) |
| `-s, --style` | Estilo visual (por defecto: `classic`) |
| `--fps` | Cuadros por segundo objetivo (por defecto: 30) |
| `--intensity` | Intensidad inicial, de 0.3 a 2.5 (por defecto: 1.0) |
| `--wind` | Viento inicial, de -3.0 a 3.0 (por defecto: 0.0) |
| `--no-hud` | Oculta la barra superior de controles |
| `--no-color` | Fuerza el estilo monocromo sin secuencias de color ANSI |
| `--audio-source` | Fuente de audio para el modo música: `auto`, `monitor`, `mic`, `demo` (por defecto: `demo`) |
| `--duration SEG` | Ejecuta durante N segundos y sale automáticamente (0 = infinito) |

### Controles en vivo

| Tecla | Acción |
| --- | --- |
| `1`–`4` / `m` | Cambiar de modo |
| `s` | Cambiar de estilo |
| `+` / `-` | Subir / bajar intensidad |
| `<` / `>` | Viento a la izquierda / derecha |
| `o` | Activar / desactivar audio (modo música) |
| `p` | Pausa |
| `h` | Mostrar / ocultar el HUD |
| `q` | Salir |

## 🎵 Modo música

El modo música analiza el audio en tiempo real con el algoritmo de Goertzel (14 bandas de frecuencia) y dibuja la visualización en ASCII. La captura usa las herramientas del sistema, en este orden: `parec` (PulseAudio), `pw-record` (PipeWire) o `arecord` (ALSA). Sin micrófono ni audio del sistema, usa la fuente `demo` (señal generada).

```bash
python3 simulador.py -m music --audio-source auto
```

## 🧪 Pruebas

```bash
python3 -m unittest discover -s tests
```

17 pruebas unitarias: simulaciones, estilos, redimensionado de terminal, audio y argumentos de línea de comandos.

## 📄 Licencia

GPL-3.0. Ver [LICENSE](LICENSE).
