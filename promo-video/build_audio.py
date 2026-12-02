import json
import wave
from pathlib import Path
import numpy as np
from scipy.signal import butter, lfilter

SR = 48000
DUR = 28.0
OUT_DIR = Path(r"E:\Drive\Project\Sticker Keyboard\promo-video\audio")
SFX_DIR = OUT_DIR / "sfx"
SFX_DIR.mkdir(parents=True, exist_ok=True)


def write_wav(path: Path, data: np.ndarray):
    if data.ndim == 1:
        data = np.stack([data, data], axis=-1)
    peak = float(np.max(np.abs(data)))
    if peak > 0.98:
        data = data * (0.95 / peak)
    pcm = np.clip(data * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def lowpass(sig: np.ndarray, cutoff_hz: float, order: int = 2) -> np.ndarray:
    b, a = butter(order, cutoff_hz / (0.5 * SR), btype="low")
    return lfilter(b, a, sig)


def highpass(sig: np.ndarray, cutoff_hz: float, order: int = 2) -> np.ndarray:
    b, a = butter(order, cutoff_hz / (0.5 * SR), btype="high")
    return lfilter(b, a, sig)


def epiano_note(freq: float, dur_s: float, vel: float = 0.6, decay: float = 2.0) -> np.ndarray:
    n = int(SR * dur_s)
    t = np.arange(n) / SR
    attack = np.minimum(1.0, t / 0.012)
    body_env = np.exp(-t * decay)
    bell_env = np.exp(-t * 14.0)
    wave_sig = (
        0.72 * np.sin(2 * np.pi * freq * t)
        + 0.22 * np.sin(2 * np.pi * 2 * freq * t) * np.exp(-t * (decay * 1.6))
        + 0.14 * np.sin(2 * np.pi * 3 * freq * t) * bell_env
    )
    fade_out = np.minimum(1.0, np.maximum(0.0, (dur_s - t) / 0.06))
    return wave_sig * attack * body_env * fade_out * vel


def build_music():
    n_total = int(SR * DUR)
    rng = np.random.default_rng(42)
    L = np.zeros(n_total, dtype=np.float64)
    R = np.zeros(n_total, dtype=np.float64)

    # 120 BPM: 1 beat = 0.50s, 1 bar = 2.00s -> 14 bars (0..28s)
    chords = [
        (0.0,  2.0, [174.61, 220.00, 261.63, 329.63], 0.20),
        (2.0,  2.0, [174.61, 220.00, 261.63, 329.63], 0.20),
        (4.0,  2.0, [146.83, 174.61, 220.00, 261.63, 329.63], 0.22),
        (6.0,  2.0, [146.83, 174.61, 220.00, 261.63, 329.63], 0.22),
        (8.0,  2.0, [116.54, 146.83, 174.61, 220.00], 0.22),
        (10.0, 2.0, [116.54, 146.83, 174.61, 220.00], 0.22),
        (12.0, 2.0, [130.81, 164.81, 196.00, 233.08, 293.66], 0.22),
        (14.0, 2.0, [174.61, 220.00, 261.63, 329.63], 0.22),
        (16.0, 2.0, [146.83, 174.61, 220.00, 261.63, 329.63], 0.22),
        (18.0, 2.0, [116.54, 146.83, 174.61, 220.00], 0.22),
        (20.0, 2.0, [130.81, 164.81, 196.00, 233.08, 293.66], 0.24),
        (22.0, 2.0, [130.81, 164.81, 196.00, 261.63, 329.63], 0.25),
        (24.0, 1.2, [174.61, 220.00, 261.63], 0.16),
        (25.2, 2.68,[174.61, 220.00, 261.63, 329.63, 392.00], 0.26),
    ]

    for idx_c, (start_s, dur_s, freqs, amp) in enumerate(chords):
        s0 = int(start_s * SR)
        dec = 0.70 if idx_c == len(chords) - 1 else 2.0
        for i, f in enumerate(freqs):
            note = epiano_note(f, dur_s, vel=amp / max(2.2, len(freqs) * 0.55), decay=dec)
            pan = 0.5 + ((i % 3) - 1) * 0.15
            e0 = min(n_total, s0 + len(note))
            L[s0:e0] += note[:e0 - s0] * (1.0 - pan * 0.35)
            R[s0:e0] += note[:e0 - s0] * (0.65 + pan * 0.35)

    # Closing shimmer so tail stays audible until ~27.70s
    for k, freq in enumerate([659.25, 880.00]):
        s0 = int((26.70 + k * 0.32) * SR)
        n = int(1.1 * SR)
        tt = np.arange(n) / SR
        sh = np.sin(2 * np.pi * freq * tt) * np.minimum(1.0, tt / 0.02) * np.exp(-tt * 2.2) * 0.09
        e0 = min(n_total, s0 + n)
        L[s0:e0] += sh[:e0 - s0]
        R[s0:e0] += sh[:e0 - s0]

    # Gentle pluck arpeggio during active sections (2.8s..24.8s)
    pent = [523.25, 587.33, 659.25, 783.99, 880.00, 1046.50]
    t_pluck = 2.8
    step_idx = 0
    while t_pluck < 24.8:
        f = pent[(step_idx * 2 + (step_idx // 4)) % len(pent)]
        s0 = int(t_pluck * SR)
        n = int(0.24 * SR)
        tt = np.arange(n) / SR
        sig = np.sin(2 * np.pi * f * tt) * np.exp(-tt * 16.0) * 0.08
        pan = 0.35 if (step_idx % 2 == 0) else 0.65
        e0 = min(n_total, s0 + n)
        L[s0:e0] += sig[:e0 - s0] * (1.0 - pan * 0.4)
        R[s0:e0] += sig[:e0 - s0] * (0.6 + pan * 0.4)
        t_pluck += 0.25
        step_idx += 1

    # Soft kick on beats (0.0..24.5s) + light shaker on off-beats
    beat = 0.0
    b_idx = 0
    while beat < 24.7:
        s0 = int(beat * SR)
        kn = int(0.18 * SR)
        kt = np.arange(kn) / SR
        kf = 52.0 + 78.0 * np.exp(-kt * 28.0)
        phase = 2 * np.pi * np.cumsum(kf) / SR
        kick = np.sin(phase) * np.exp(-kt * 13.0) * (0.33 if b_idx % 2 == 0 else 0.25)
        e0 = min(n_total, s0 + kn)
        L[s0:e0] += kick[:e0 - s0]
        R[s0:e0] += kick[:e0 - s0]

        if beat + 0.25 < 24.7:
            sh0 = int((beat + 0.25) * SR)
            sn = int(0.055 * SR)
            st = np.arange(sn) / SR
            noise = highpass(rng.normal(0, 1, sn), 5500.0) * np.exp(-st * 65.0) * 0.052
            se0 = min(n_total, sh0 + sn)
            L[sh0:se0] += noise[:se0 - sh0] * 0.9
            R[sh0:se0] += noise[:se0 - sh0] * 1.1
        beat += 0.5
        b_idx += 1

    fade_start = int(27.55 * SR)
    fade_end = int(27.88 * SR)
    env = np.ones(n_total)
    env[fade_start:fade_end] = np.linspace(1.0, 0.0, fade_end - fade_start)
    env[fade_end:] = 0.0
    write_wav(OUT_DIR / "music.wav", np.stack([L * env, R * env], axis=-1))
    print("OK: music.wav (28s)")


def build_sfx():
    rng = np.random.default_rng(7)

    # peel.wav
    n = int(0.12 * SR)
    t = np.arange(n) / SR
    f = 340.0 + 520.0 * np.exp(-t * 32.0)
    pop = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 38.0) * 0.6
    rustle = lowpass(highpass(rng.normal(0, 1, n), 1800), 6500) * np.exp(-t * 45.0) * 0.18
    write_wav(SFX_DIR / "peel.wav", pop + rustle)

    # key.wav
    n = int(0.045 * SR)
    t = np.arange(n) / SR
    click = np.sin(2 * np.pi * 1150 * t) * np.exp(-t * 140.0) * 0.45
    thump = np.sin(2 * np.pi * 240 * t) * np.exp(-t * 95.0) * 0.35
    write_wav(SFX_DIR / "key.wav", click + thump)

    # swap.wav
    n = int(0.18 * SR)
    t = np.arange(n) / SR
    s1 = np.sin(2 * np.pi * 523.25 * t) * np.exp(-t * 22.0) * 0.45
    s2 = np.sin(2 * np.pi * 783.99 * np.maximum(0, t - 0.035)) * np.exp(-np.maximum(0, t - 0.035) * 20.0) * 0.45 * (t >= 0.035)
    write_wav(SFX_DIR / "swap.wav", s1 + s2)

    # stick.wav
    n = int(0.14 * SR)
    t = np.arange(n) / SR
    f = 420.0 * np.exp(-t * 18.0) + 140.0
    slap = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 26.0) * 0.75
    snap = highpass(rng.normal(0, 1, n), 2400) * np.exp(-t * 90.0) * 0.15
    write_wav(SFX_DIR / "stick.wav", slap + snap)

    # zip_import.wav (rising warm unzip sweep)
    n = int(0.55 * SR)
    t = np.arange(n) / SR
    f = 280.0 + 420.0 * (t / 0.55)
    sweep = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.minimum(1.0, t / 0.03) * np.exp(-t * 3.5) * 0.35
    write_wav(SFX_DIR / "zip_import.wav", sweep)

    # delete_pop.wav (soft descending swoosh)
    n = int(0.16 * SR)
    t = np.arange(n) / SR
    f = 540.0 * np.exp(-t * 14.0) + 180.0
    dpop = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 22.0) * 0.5
    write_wav(SFX_DIR / "delete_pop.wav", dpop)

    # theme1..4.wav
    for i, tf in enumerate([523.25, 587.33, 659.25, 783.99], 1):
        n = int(0.16 * SR)
        t = np.arange(n) / SR
        sig = (np.sin(2 * np.pi * tf * t) + 0.25 * np.sin(2 * np.pi * tf * 2 * t)) * np.exp(-t * 20.0) * 0.55
        write_wav(SFX_DIR / f"theme{i}.wav", sig)

    # chime.wav
    n = int(0.45 * SR)
    t = np.arange(n) / SR
    ch = np.zeros(n)
    for k, freq in enumerate([523.25, 659.25, 783.99, 1046.50]):
        dt = np.maximum(0.0, t - k * 0.045)
        mask = (t >= k * 0.045).astype(float)
        ch += np.sin(2 * np.pi * freq * dt) * np.exp(-dt * 10.0) * mask * 0.26
    write_wav(SFX_DIR / "chime.wav", ch)

    # resolve.wav
    n = int(0.65 * SR)
    t = np.arange(n) / SR
    sub = np.sin(2 * np.pi * (110.0 * np.exp(-t * 9.0) + 55.0) * t) * np.exp(-t * 7.5) * 0.5
    chord = (
        np.sin(2 * np.pi * 349.23 * t) * 0.22
        + np.sin(2 * np.pi * 523.25 * t) * 0.20
        + np.sin(2 * np.pi * 659.25 * t) * 0.18
    ) * np.exp(-t * 5.0)
    write_wav(SFX_DIR / "resolve.wav", sub + chord)
    print("OK: 12 SFX files")


def build_events():
    fps = 30.0
    ev = [
        # Act 1
        {"t": round(2 / fps, 3),   "sfx": "audio/sfx/peel.wav",       "gain": -9},
        {"t": round(10 / fps, 3),  "sfx": "audio/sfx/peel.wav",       "gain": -9},
        {"t": round(18 / fps, 3),  "sfx": "audio/sfx/peel.wav",       "gain": -9},
        {"t": round(40 / fps, 3),  "sfx": "audio/sfx/swap.wav",       "gain": -11},
        # Act 2
        {"t": round(94 / fps, 3),  "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(98 / fps, 3),  "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(102 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(106 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(110 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(114 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(120 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(126 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(132 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(136 / fps, 3), "sfx": "audio/sfx/swap.wav",       "gain": -8},
        {"t": round(179 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -10},
        {"t": round(186 / fps, 3), "sfx": "audio/sfx/stick.wav",      "gain": -7},
        # Act 3
        {"t": round(246 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(250 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(254 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(258 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(264 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(272 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(278 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(286 / fps, 3), "sfx": "audio/sfx/swap.wav",       "gain": -8},
        {"t": round(313 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -10},
        {"t": round(318 / fps, 3), "sfx": "audio/sfx/stick.wav",      "gain": -7},
        # Act 4 (ZIP import + delete pack)
        {"t": round(378 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -9},
        {"t": round(386 / fps, 3), "sfx": "audio/sfx/zip_import.wav", "gain": -11},
        {"t": round(418 / fps, 3), "sfx": "audio/sfx/chime.wav",      "gain": -9},
        {"t": round(466 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -9},
        {"t": round(472 / fps, 3), "sfx": "audio/sfx/delete_pop.wav", "gain": -8},
        # Act 5 (Edit tags)
        {"t": round(510 / fps, 3), "sfx": "audio/sfx/swap.wav",       "gain": -10},
        {"t": round(530 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(536 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(542 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(548 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(554 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(560 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(566 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -12},
        {"t": round(586 / fps, 3), "sfx": "audio/sfx/key.wav",        "gain": -9},
        {"t": round(592 / fps, 3), "sfx": "audio/sfx/chime.wav",      "gain": -8},
        # Act 6A (Themes)
        {"t": round(630 / fps, 3), "sfx": "audio/sfx/theme1.wav",     "gain": -9},
        {"t": round(645 / fps, 3), "sfx": "audio/sfx/theme2.wav",     "gain": -9},
        {"t": round(660 / fps, 3), "sfx": "audio/sfx/theme3.wav",     "gain": -9},
        {"t": round(675 / fps, 3), "sfx": "audio/sfx/theme4.wav",     "gain": -9},
        # Act 6B (30 + 200)
        {"t": round(690 / fps, 3), "sfx": "audio/sfx/chime.wav",      "gain": -8},
        # Act 7 (CTA)
        {"t": round(758 / fps, 3), "sfx": "audio/sfx/resolve.wav",    "gain": -6},
    ]
    with open(OUT_DIR / "events.json", "w", encoding="utf-8") as f:
        json.dump(ev, f, indent=2)
    print(f"OK: events.json ({len(ev)} events)")


if __name__ == "__main__":
    build_music()
    build_sfx()
    build_events()
