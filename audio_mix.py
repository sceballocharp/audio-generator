"""Mix two signals from time zero, resampling to the higher sample rate."""

from math import gcd

import numpy as np


def mix_audio(audio_a, rate_a, audio_b, rate_b, gain_a=0.5, gain_b=0.5):
    for audio, rate in ((audio_a, rate_a), (audio_b, rate_b)):
        if audio.ndim not in (1, 2) or len(audio) < 2 or rate <= 0:
            raise ValueError("Both sources must contain valid audio and a positive sample rate.")
        if not np.isfinite(audio).all():
            raise ValueError("Audio contains non-finite samples.")
    if not all(np.isfinite(gain) and 0 <= gain <= 2 for gain in (gain_a, gain_b)):
        raise ValueError("Set each level between 0 and 2 (1 = original level).")
    rate = max(rate_a, rate_b)
    channels_a = 1 if audio_a.ndim == 1 else audio_a.shape[1]
    channels_b = 1 if audio_b.ndim == 1 else audio_b.shape[1]
    channels = max(channels_a, channels_b)
    if channels_a != channels_b and min(channels_a, channels_b) != 1:
        raise ValueError("Use matching channel counts, or mix mono with multichannel audio.")
    frames = max((len(audio_a) * rate + rate_a - 1) // rate_a,
                 (len(audio_b) * rate + rate_b - 1) // rate_b)
    if frames > rate * 300 or frames * channels * 4 > 256 * 1024 * 1024:
        raise ValueError("The mixed sound exceeds the 300-second or 256 MiB limit.")
    mixed = np.zeros((frames, channels), dtype=np.float32)
    for audio, source_rate, gain in ((audio_a, rate_a, gain_a), (audio_b, rate_b, gain_b)):
        if gain == 0:
            continue
        signal = audio.astype(np.float32, copy=False)
        if source_rate != rate:
            from scipy.signal import resample_poly
            divisor = gcd(rate, source_rate)
            signal = resample_poly(signal, rate // divisor, source_rate // divisor, axis=0)
        if signal.ndim == 1:
            signal = signal[:, None]
        # Mono broadcasts to every output channel; shorter sounds end in silence.
        mixed[:len(signal)] += signal * gain
    peak = float(np.max(np.abs(mixed)))
    normalized = peak > 1
    if normalized:
        mixed /= peak
    return (mixed[:, 0] if channels == 1 else mixed), rate, normalized
