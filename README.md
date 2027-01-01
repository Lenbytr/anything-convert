# Anything Convert

Conversor universal local para Windows con estética oscura **Apple Liquid Glass**: convierte **imágenes (incluyendo DNG/RAW), video, audio, documentos y archivos comprimidos** directamente en tu procesador, sin subir archivos a internet ni límites de peso.

## ¿Por qué Anything Convert?

**Todo formato, en un solo lugar.**

Anything Convert nace de una necesidad cotidiana: hacer que los archivos sean compatibles con las herramientas y dispositivos que utilizamos, sin interrumpir el flujo de trabajo. Su creador utiliza un iPhone para tomar fotografías en DNG/RAW y trabaja con Windows, donde estos archivos no siempre se pueden abrir en todas las aplicaciones sin instalar complementos o adquirir extensiones.

Los conversores en línea añaden otra dificultad: los DNG suelen ser pesados y subirlos a internet consume tiempo y ancho de banda. Por eso Anything Convert reúne en una sola aplicación de escritorio la conversión local de imágenes, video, audio, documentos y archivos comprimidos. Busca simplificar estas tareas, aprovechar los recursos del equipo y mantener el procesamiento de archivos en el dispositivo, sin depender de una subida a la nube. Su propósito es que la compatibilidad no sea un obstáculo para crear, trabajar y compartir.

## Categorías y formatos

- **Imagen (+80 de entrada / 38 de salida):** `PNG`, `JPG`, `WEBP`, `AVIF`, `HEIC`, `SVG` (vectorización real en curvas), `PSD`, `TIFF`, `ICO`, `ICNS`, `GIF`, `DNG`, `CR2`, `CR3`, `NEF`, `ARW`, `JXL`, `JP2`, `EXR`, `HDR`, `DDS`, `TGA`, `CUR`, `PCX`, `XBM`, `XPM`, `WBMP`, `PDF`, etc.
- **Video (FFmpeg):** `MP4`, `MKV`, `MOV`, `WEBM`, `AVI`, `WMV`, `FLV`, `M4V`, `MPG`, `3GP`, `TS`, `GIF` animado y extracción directa de audio.
- **Audio (FFmpeg):** `MP3`, `WAV`, `FLAC`, `AAC`, `M4A`, `OGG`, `OPUS`, `WMA`, `AIFF`, `AC3`.
- **Documento (PyMuPDF):** `PDF`, `TXT`, `HTML`, `MD` (Markdown), `CBZ` y exportación de páginas a imagen (`PNG`, `JPG`, `WEBP`, `TIFF`, `SVG`).
- **Archivo comprimido:** `ZIP`, `7Z`, `TAR`, `TAR.GZ`, `TAR.BZ2`, `TAR.XZ`.

---

## Instalación en cualquier PC con Windows

### Opción 1: Descarga directa del instalador `.exe` (recomendado)
Descarga y ejecuta **[AnythingConvert-Setup-1.1.0.exe](https://github.com/Lenbytr/anything-convert/releases/latest)** desde el último Release. No requiere Python ni permisos de administrador.

## Novedades v1.1.0
- **Actualizador integrado:** comprueba automáticamente si hay nuevas versiones en GitHub Releases al iniciar y añade el botón **`Buscar actualizaciones`** en *Preferencias* (descarga e instala el `.exe` y reinicia la app).
- **Cadenas de bloques (Pipelines):** combina `Redimensionar → Convertir → Renombrar → Extraer audio → Unir PDF / Empaquetar ZIP o 7Z` en recetas reutilizables de 1 clic.
- **Carpetas vigiladas (Watch Folders):** deposita archivos en una carpeta y Anything Convert los procesa automáticamente.
- **Video más rápido y seguro:** remux instantáneo (`-c copy`) cuando ya es H.264/AAC, detección de GPU (`NVENC`/`QSV`/`AMF` con respaldo `libx264`), botón **`Cancelar`** en vivo y protección contra *Zip Slip*.

### Opción 2: Winget (tras aprobarse el PR en `microsoft/winget-pkgs`)
```powershell
winget install anythingconvert
```
*(También funciona por identificador completo: `winget install Lenbytr.AnythingConvert`.)*

### Opción 3: Instalación rápida en 1 línea (PowerShell)
Descarga el último release standalone (`AnythingConvert-*-win64.zip`), lo instala en `%LOCALAPPDATA%\Programs\AnythingConvert`, agrega el alias `anythingconvert` a tu `PATH` y crea el acceso directo en el Escritorio:
```powershell
irm https://raw.githubusercontent.com/Lenbytr/anything-convert/main/install.ps1 | iex
```

### Opción 4: Validar o instalar localmente con el manifiesto de Winget
```powershell
winget validate --manifest .\winget\manifests\l\Lenbytr\AnythingConvert\1.0.0
winget install --manifest .\winget\manifests\l\Lenbytr\AnythingConvert\1.0.0
```

### Opción 5: Ejecutar desde el código fuente
```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\pythonw.exe app.py
```
O haz doble clic en **`Iniciar Anything Convert.vbs`**.

---

## Uso rápido por línea de comandos
Con el ejecutable instalado (o usando `python engine.py`):
```powershell
anythingconvert --cli foto.dng -f JPG -q 93
anythingconvert --cli video.mkv -f MP4
anythingconvert --cli audio.wav -f MP3
```

## Compilar el release portable (`.exe` + `.zip` + `SHA256`)
```powershell
.\.venv\Scripts\pip install pyinstaller
.\.venv\Scripts\python.exe build_release.py
```
Los manifiestos para `microsoft/winget-pkgs` están listos en `winget/manifests/l/Lenbytr/AnythingConvert/1.0.0/`.
