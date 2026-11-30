@echo off
setlocal

rem Startar X-ray detector (TASK-204). Genvägen på skrivbordet går via
rem xray-detector.vbs, som kör den här filen i en dold konsol.
rem
rem Arbetskatalogen sätts till projektroten, eftersom appen letar config.yaml
rem i cwd. Projektroten räknas ut från skriptets egen plats, så startlogiken
rem inte behöver veta var repot ligger.

chcp 65001 >nul

for %%I in ("%~dp0..") do set "PROJEKT=%%~fI"
pushd "%PROJEKT%" || (
    echo Projektroten hittades inte: "%PROJEKT%"
    exit /b 1
)

where uv >nul 2>nul || (
    echo uv saknas. Installera uv: https://docs.astral.sh/uv/
    popd
    exit /b 1
)

rem En ny klon saknar .venv. uv sync hämtar då PyTorch med CUDA 12.8, som i
rem README; när katalogen finns hoppas steget över och starten tar en sekund.
if not exist ".venv\Scripts\python.exe" (
    echo Första starten: installerar beroenden med uv sync --extra cu128...
    uv sync --extra cu128
    if errorlevel 1 (
        echo Installationen misslyckades; se utskriften ovan.
        popd
        exit /b 1
    )
)

uv run python -m xray_detector.app
set "KOD=%ERRORLEVEL%"

popd
exit /b %KOD%
