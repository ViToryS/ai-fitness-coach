import base64
import platform
import subprocess
import sys
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / "assets" / "sounds" / "numbers"

SCRIPT = """
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Speech
$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voices = $speaker.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo } |
    Where-Object { $_.Culture.Name -eq 'ru-RU' }
if (-not $voices) { exit 2 }
$female = $voices | Where-Object { $_.Gender -eq 'Female' } | Select-Object -First 1
if (-not $female) { $female = $voices | Select-Object -First 1 }
$speaker.SelectVoice($female.Name)
foreach ($number in 1..99) {
    $speaker.SetOutputToWaveFile((Join-Path '__FOLDER__' "$number.wav"))
    $speaker.Speak("$number")
}
$speaker.Dispose()
Write-Output $female.Name
"""


def main():
    if platform.system() != "Windows":
        print("Скрипт работает только в Windows.")
        return 1

    FOLDER.mkdir(parents=True, exist_ok=True)
    script = SCRIPT.replace("__FOLDER__", str(FOLDER).replace("'", "''"))
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    result = subprocess.run(
        ["powershell", "-NoProfile", "-EncodedCommand", encoded]
    )

    if result.returncode == 2:
        print(
            "Русский голос не найден. Параметры Windows → Время и язык → "
            "Речь → Добавить голоса → Русский."
        )
    elif result.returncode == 0:
        print(f"Готово: файлы сохранены в {FOLDER}")

    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
