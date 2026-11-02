"""Enkaz düdüğü sesi üretir: mobile/assets/sounds/duduk.wav (uygulamadaki SOS / "Ses çıkar" düğmesi).

Arama kurtarma düdükleri ~3 kHz civarındadır (insan kulağının en duyarlı olduğu bölge, enkaz boşluklarından iyi
geçer). Uluslararası tehlike işareti: 3 kısa düdük + ara. Dosya bir döngüdür: 3 × 0,4 sn ses (0,2 sn arayla) + 0,8 sn
sessizlik = 2,4 sn. Hafif titreşim (vibrato) gerçek düdüğe benzetir ve sabit bir tondan daha dikkat çekicidir.
    python scripts/build_whistle.py
"""
import math
import os
import struct
import wave

RATE, FREQ, VIBRATO_HZ, VIBRATO_DEPTH = 22050, 3150.0, 7.0, 0.02
BLAST, GAP, PAUSE = 0.4, 0.2, 0.8
FADE = 0.01                                   # tık sesi olmasın diye kenarlarda kısa geçiş
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mobile", "assets", "sounds",
                   "duduk.wav")


def tone(sec: float) -> list:
    n, phase, out = int(RATE * sec), 0.0, []
    for i in range(n):
        t = i / RATE
        f = FREQ * (1 + VIBRATO_DEPTH * math.sin(2 * math.pi * VIBRATO_HZ * t))
        phase += 2 * math.pi * f / RATE
        env = min(1.0, i / (FADE * RATE), (n - i) / (FADE * RATE))
        out.append(0.95 * env * math.sin(phase))
    return out


def silence(sec: float) -> list:
    return [0.0] * int(RATE * sec)


def main():
    samples = tone(BLAST) + silence(GAP) + tone(BLAST) + silence(GAP) + tone(BLAST) + silence(PAUSE)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with wave.open(OUT, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(s * 32767)) for s in samples))
    print(f"{OUT} ({len(samples) / RATE:.1f} sn)")


if __name__ == "__main__":
    main()
