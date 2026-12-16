# Audio Generator

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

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

On Windows, run `setup_python_env.bat` to create a local `.venv`, install
`requirements.txt`, and check the dependencies. Python 3 with Tcl/Tk support
must be installed. Then start the program from the project directory:

```bat
.venv\Scripts\python.exe studio.py
```

Alternatively, install the dependencies in your own Python environment:

```bash
pip install -r requirements.txt
python sound.py
```

## Audio Studio

### Mixing table

Open the **Mixing table** tab to mix a list of sounds with individual levels:

1. Use **Browse MAT**, confirm the sample rate, then **Add MAT cells** in the
   table. Each cell becomes a separate A row. **Add current sound** also adds
   a generated sound, WAV, or selected MAT sound.
2. Load or generate the background sound, then click **Capture current as B**.
   Click **Apply B to all**, or select particular rows and **Apply B to selected**.
   Rows retain their assigned B even if you later capture a different one.
3. Select a row, edit **A level** and **B level** (0–2; 1 is the original level),
   then **Apply levels to selected** or press Enter. Ctrl/Shift selection lets
   you adjust several rows together. Levels stay independent for other rows.
4. Click **Preview row** (or double-click a row) to plot its mix; use the main
   **Play sound** button to listen.
5. Select the rows to save and click **Export selected**. Each becomes a WAV
   named after its source cell. Existing files are preserved with numbered
   suffixes. The Result column reports successful exports, normalization, or
   errors for individual rows.

The table uses the same simultaneous-start mixing, sample-rate conversion,
silence padding, channel handling, and peak normalization as the two-sound mixer.
For MAT files without a stored sample rate, enter it before adding rows; the
table retains that rate even if the MAT sample-rate field changes later.

To mix two sounds, generate or load the first sound and click **Use current sound
as A**. Generate or load the second (including a different MAT cell) and click
**Use current sound as B**. Set their levels (0 = mute, 1 = original level), then
click **Mix A + B**. Both start together; the shorter sound is padded with silence.
Different sample rates are resampled to the higher rate, and mono is duplicated
when mixed with stereo. Other multichannel inputs must have matching channel
counts. Peaks above full scale are normalized to prevent clipping. The mix
becomes the active sound for the spectrogram, playback, and WAV export.
Captured A/B sounds are retained when loading another sound or changing levels;
click **Mix A + B** again to apply new levels.

Run `python studio.py` for the integrated workspace. Choose the sound parameters
in the generator panel, then click **Generate / refresh**. The spectrogram canvas
is visible beside the generator, with a draggable divider and FFT window,
overlap, and color map settings. An initial spectrogram is generated on startup.
Set **Y min (Hz)** and **Y max (Hz)**, then click **Apply Y limits** or press
Enter to change the frequency range. **Auto Y limits** restores the full range
from zero to half the sample rate. Applied limits are retained when redrawing
and in saved plots; loading audio at a lower rate clamps the range or resets it
if the selected range is no longer available.
**Save WAV** exports the
complete generated sound as mono 16-bit PCM; **Save spectrogram** exports the
displayed plot as PNG or PDF. Playback and exports share the same cached sound,
including for noise. Changing sound parameters generates a new sound on the
next playback or export; Generate / refresh always creates a fresh sound.

Click **Browse WAV** to load an uncompressed integer PCM WAV (8, 16, 24, or
32-bit, up to 300 seconds and 256 MiB decoded). The spectrogram updates after
loading and displays the channel average for multichannel files. Playback and
WAV export preserve channels and the original sample rate; WAV export uses
16-bit PCM. The loaded file stays active until **Generate / refresh** is clicked.
Floating-point and compressed WAV formats are not supported.

**Browse MAT** opens MATLAB cell arrays containing sounds. Choose a cell from
**MAT sound cell** to display, play, or export it. Labels use MATLAB's one-based
coordinates, for example `sounds{1,2}`; nested cells are supported. Each sound
can be a row/column vector or a samples-by-channels matrix (up to 32 channels).
The app detects a scalar `Fs`, `fs`, `sample_rate`, `sampling_rate`, `SampleRate`,
or `sr` variable. If none exists, enter the recording's sample rate and click
**Load selected cell**. You can also edit a detected rate and reload the cell.
Floating samples above full scale are peak-normalized; integer PCM samples are
scaled by their data type. The selected cell stays active until another file or
cell is loaded, or **Generate / refresh** is clicked.

Rerun `setup_python_env.bat` to install SciPy for MAT import. MATLAB v7.3 files
are not supported; save them in MATLAB with, for example,
`save('sounds.mat', 'sounds', 'Fs', '-v7')`. Each loaded sound has the same
300-second and 256 MiB decoded limits as WAV imports.

The workspace supports sounds up to 300 seconds and plots the first 30 seconds
at the original sample rate. Generation and WAV saving run in the background;
the complete sound is held in memory. The original standalone generator remains
available through `python sound.py`.

To embed the workspace in another Tkinter application:

```python
import tkinter as tk
from studio import AudioStudio

root = tk.Tk()
studio = AudioStudio(root)
studio.pack(fill="both", expand=True)
root.mainloop()
```

The original `AudioGenerator` in `sound.py` is also an embeddable `ttk.Frame`.

## Author

**Dr. Mosab Hawarey**
>
PhD, Geodetic & Photogrammetric Engineering (ITU) | MSc, Geomatics (Purdue) | MBA (Wales) | BSc, MSc (METU)

- GitHub: https://github.com/mhawarey
- Personal: https://hawarey.org/mosab
- ORCID: https://orcid.org/0000-0001-7846-951X

## License

MIT License
