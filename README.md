# Audio Generator

An interactive audio waveform generator and visualizer with real-time time-domain and frequency-domain displays. Generate and play sine, square, sawtooth, and triangle waveforms, plus six types of noise (white, pink, brown, blue, violet, grey).

## Features

- **Waveform Generation** — Sine, square, sawtooth, triangle (7–22,050 Hz)
- **Noise Generation** — White, pink, brown, blue, violet, grey noise
- **Real-Time Visualization** — Animated time-domain waveform + FFT spectrum
- **Audio Playback** — Direct playback via sounddevice with play/stop controls
- **Adjustable Parameters** — Frequency, volume, duration (up to 5 hours), waveform type

## Requirements

```
numpy
matplotlib
sounddevice
tkinter (included with Python)
```

## Usage

```bash
pip install numpy matplotlib sounddevice
python sound.py
```

## Author

**Dr. Mosab Hawarey** — [github.com/mhawarey](https://github.com/mhawarey)

## License

MIT License
