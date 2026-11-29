"""Original guitar-led track: steady fingerpicking, a soft round bass, a gentle piano tune; opens quietly on a pad.
Free to use (generated here). python tools/make_acoustic.py out.m4a [seconds]
"""
import subprocess, sys
import numpy as np

OUT = sys.argv[1]
SECS = float(sys.argv[2]) if len(sys.argv) > 2 else 95
SR = 44100
rng = np.random.default_rng(21)
BPM = 92
BEAT = 60 / BPM
EIGHTH = BEAT / 2
out = np.zeros(int(SR * (SECS + 4)))


def midi(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def add(sig, t, pan=0.0):
    i = int(t * SR)
    j = min(len(out), i + len(sig))
    if 0 <= i < len(out):
        out[i:j] += sig[: j - i]


def pluck(freq, dur=2.6, amp=0.22, bright=0.5):
    """Karplus-Strong guitar string."""
    n = int(SR / freq)
    noise = rng.uniform(-1, 1, n + 8)
    noise = np.convolve(noise, np.ones(6) / 6, mode='same')[:n]  # a softer pick: less hiss
    buf = noise * (1 - bright) * 1.8 + np.sin(np.linspace(0, 2 * np.pi, n)) * bright
    total = int(SR * dur)
    y = np.zeros(total)
    for k in range(total):
        y[k] = buf[k % n]
        buf[k % n] = 0.996 * 0.5 * (buf[k % n] + buf[(k + 1) % n])
    env = np.minimum(1, np.arange(total) / (SR * 0.003))
    return amp * y * env


def piano(freq, dur=3.0, amp=0.12):
    t = np.arange(int(SR * dur)) / SR
    env = np.exp(-t * 1.6) * np.minimum(1, t * 300)
    sig = sum(np.sin(2 * np.pi * freq * h * t) * a * np.exp(-t * h * 0.8) for h, a in ((1, 1), (2, 0.35), (3, 0.12), (4, 0.05)))
    # felt: soften the attack with a short low-pass (moving average)
    k = 18
    sig = np.convolve(sig, np.ones(k) / k, mode='same')
    return amp * env * sig


def soft_bass(freq, dur, amp):
    """A round, low bass note (sine + a little second harmonic), no string twang."""
    t = np.arange(int(SR * dur)) / SR
    env = np.exp(-t * 2.2) * np.minimum(1, t / 0.02)
    return amp * env * (np.sin(2 * np.pi * freq * t) + 0.25 * np.sin(4 * np.pi * freq * t))


def pad(freqs, dur, amp=0.035):
    t = np.arange(int(SR * dur)) / SR
    env = np.minimum(1, t / 1.2) * np.minimum(1, (dur - t) / 1.2)
    return amp * env * sum(np.sin(2 * np.pi * f * t) + 0.2 * np.sin(2 * np.pi * f * 2.003 * t) for f in freqs) / len(freqs)


def shaker(amp=0.035):
    t = np.arange(int(SR * 0.09)) / SR
    noise = rng.standard_normal(len(t))
    noise = noise - np.convolve(noise, np.ones(6) / 6, mode='same')  # high-passed
    return amp * noise * np.exp(-t * 55) * np.minimum(1, t * 900)



SIX = BEAT / 4  # sixteenth note
# key of G; ordinary open-chord shapes: G, Em7, Cadd9, Dsus4 -> D
G = 43
PROG = [(G, [12, 19, 24, 28]),          # G     (strings: D G B e)
        (G - 3, [12, 19, 22, 26]),      # Em7
        (G + 5, [7, 14, 19, 21]),       # Cadd9
        (G + 7, [7, 12, 19, 22])]       # Dsus4
# fingers over sixteenths (index into the voicing); the thumb plays bass on 1 and 3
FINGERS = [1, 2, 3, 2, 0, 2, 3, 2, 1, 2, 3, 2, 0, 3, 2, 1]
# original top-string tune, semitones above G4 (67), one value per eighth (None = rest), 4 bars
MEL = [[None, None, None, 4, 7, None, 4, 2],
       [None, 0, 2, None, 4, None, None, None],
       [None, None, 7, 9, 7, None, 4, 2],
       [4, None, 2, None, 0, None, None, None]]

bar = 16 * SIX
t, k = 0.0, 0
while t < SECS - 2:
    root, voice = PROG[k % 4]
    if k % 4 == 3:  # Dsus4 resolves to D halfway
        voice2 = [7, 12, 19, 21]
    for i, idx in enumerate(FINGERS):
        v = voice2 if (k % 4 == 3 and i >= 8) else voice
        note = root + v[idx]
        accent = 1.0 if i % 4 == 0 else 0.72
        if k == 0 and i % 4:  # bar 1: only a few notes, the picking comes in gently
            continue
        grow = min(1.0, 0.45 + 0.28 * k)  # the guitar swells in over the first bars
        add(pluck(midi(note), dur=1.6, amp=0.085 * accent * grow, bright=0.4), t + i * SIX + rng.uniform(0, 0.008))
    if k >= 1:
        for b in (0, 8):  # soft round bass, alternating root and fifth
            add(soft_bass(midi(root + (0 if b == 0 else 7) - 12), 2.0, 0.09), t + b * SIX)
    add(pad([midi(root + 12 + x) for x in (0, 7, 12)], bar + 0.8, amp=0.03 if k < 2 else 0.018), t)
    if k >= 4:  # soft shaker on the off-beats (2 and 4)
        for b in (4, 12):
            add(shaker(0.028), t + b * SIX)
    if k >= 4:  # the tune on a soft piano, an octave lower than the old top string
        phrase = MEL[(k - 4) % len(MEL)]
        for i, n in enumerate(phrase):
            if n is not None:
                add(piano(midi(67 + n), amp=0.075), t + i * 2 * SIX + 0.005)
    if k >= 8:
        for i in range(16):
            if i % 2:
                add(shaker(0.015), t + i * SIX)
    t += bar
    k += 1

# room: a few soft reflections
wet = np.zeros_like(out)
for d, g in ((0.029, 0.30), (0.043, 0.24), (0.067, 0.19), (0.101, 0.14), (0.151, 0.10), (0.223, 0.07)):
    n = int(d * SR)
    wet[n:] += out[:-n] * g
mix = (out + wet)[: int(SECS * SR)]
f = int(4 * SR)
mix[-f:] *= np.linspace(1, 0, f)
fi = int(2.5 * SR)  # a slow fade-in so the video opens softly
mix[:fi] *= np.linspace(0, 1, fi) ** 1.5
mix = mix / (np.percentile(np.abs(mix), 99.5) + 1e-9)
mix = 0.8 * np.tanh(mix * 0.9)  # gentle limiter: no single note jumps out
right = np.roll(mix, int(0.011 * SR)) * 0.96
pcm = (np.stack([mix, right], 1) * 32767).astype('<i2').tobytes()
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 's16le', '-ar', str(SR), '-ac', '2', '-i', '-',
                '-af', 'lowpass=f=7000,treble=g=-3', '-c:a', 'aac', '-b:a', '160k', OUT], input=pcm, check=True)
print('wrote', OUT)
