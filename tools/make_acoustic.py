"""Original soft acoustic track: fingerpicked guitar (Karplus-Strong), felt piano, soft pad, shaker.
Free to use (generated here). python tools/make_acoustic.py out.m4a [seconds]
"""
import subprocess, sys
import numpy as np

OUT = sys.argv[1]
SECS = float(sys.argv[2]) if len(sys.argv) > 2 else 95
SR = 44100
rng = np.random.default_rng(21)
BPM = 76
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
    env = np.exp(-t * 1.6) * np.minimum(1, t / 0.02)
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


# key of D major; chords as (root midi, voicing intervals) — an ordinary I–vi–IV–V-family loop with colour notes
D = 50
PROG = [(D, [0, 7, 11, 16, 19]),        # Dmaj7
        (D + 7, [0, 7, 12, 16, 21]),    # A add6
        (D - 1, [0, 7, 10, 15, 19]),    # Bm7
        (D + 5, [0, 7, 11, 16, 19])]    # Gmaj7
PATTERN = [0, 2, 1, 3, 2, 4, 3, 2]       # fingerpicking order over eighth notes
# original melody, scale degrees in semitones above D4 (62); None = rest; 8 eighths per bar
MEL = [[None, None, 9, 7, 4, None, 2, 4],
       [7, None, None, 4, 2, None, None, None],
       [None, 2, 4, 6, 7, None, 6, 4],
       [2, None, None, None, None, None, None, None],
       [None, None, 9, 11, 12, None, 11, 9],
       [7, None, 9, None, 7, 4, None, None],
       [None, 4, 6, 7, 9, None, 7, 6],
       [7, None, None, None, None, None, None, None]]

bar = 8 * EIGHTH
t, k = 0.0, 0
while t < SECS - 2:
    root, voice = PROG[k % 4]
    swing = lambda i: i * EIGHTH + (0.018 if i % 2 else 0)  # a little human feel
    for i, idx in enumerate(PATTERN):
        note = root + voice[idx]
        grow = min(1.0, 0.45 + 0.28 * k)  # the guitar swells in over the first bars
        add(pluck(midi(note), amp=(0.13 if i == 0 else 0.11) * grow, bright=0.38 + 0.06 * (i % 2)), t + swing(i) + rng.uniform(0, 0.012))
    if k >= 1:
        add(soft_bass(midi(root - 24), 3.0, 0.1), t)  # a round bass on the downbeat
    if k < 4:
        add(pad([midi(root + v) for v in voice[:3]], bar + 1.0, amp=0.03), t)
    if k >= 4:
        add(pad([midi(root + v) for v in voice[:3]], bar + 1.0), t)
    if k >= 2:  # piano melody enters on bar 3
        phrase = MEL[(k - 2) % len(MEL)]
        lift = 12 if (k - 2) // len(MEL) % 2 == 1 else 0  # second time round an octave up, softer
        for i, n in enumerate(phrase):
            if n is not None:
                add(piano(midi(62 + n + lift), amp=0.1 if lift else 0.13), t + i * EIGHTH + 0.01)
    if k >= 6:
        for i in range(8):
            add(shaker(0.03 if i % 2 else 0.018), t + swing(i))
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
