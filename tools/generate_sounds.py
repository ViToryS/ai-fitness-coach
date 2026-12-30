import math
import struct
import wave
from pathlib import Path

RATE = 44100
FOLDER = Path(__file__).resolve().parents[1] / "assets" / "sounds"


def tone(frequency, duration, level=0.6):
    count = int(RATE * duration)
    fade = int(RATE * 0.01)
    samples = []

    for index in range(count):
        envelope = min(1.0, index / fade, (count - index) / fade)
        value = math.sin(2 * math.pi * frequency * index / RATE)
        samples.append(value * envelope * level)

    return samples


def pause(duration):
    return [0.0] * int(RATE * duration)


def save(name, samples):
    with wave.open(str(FOLDER / name), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(
            b"".join(
                struct.pack("<h", int(sample * 32767)) for sample in samples
            )
        )


if __name__ == "__main__":
    FOLDER.mkdir(parents=True, exist_ok=True)
    save("error.wav", tone(330, 0.14) + pause(0.02) + tone(247, 0.2))
    save("rep_ok.wav", tone(880, 0.09) + pause(0.05) + tone(1175, 0.12))
    save("rep_warning.wav", tone(587, 0.16, 0.45))
    print(f"Звуки сохранены в {FOLDER}")
