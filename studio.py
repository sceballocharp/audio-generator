"""Embeddable audio workspace. Run with: python studio.py."""

import queue
import threading
import wave
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from sound import AudioGenerator, sd
from mat_audio import read_mat_cells, prepare_mat_sound
from audio_mix import mix_audio
from mixing_table import MixingTable


def read_wav(path, max_seconds=300):
    """Read integer PCM WAV as normalized float32, preserving channels."""
    with wave.open(str(path), "rb") as source:
        channels = source.getnchannels()
        width = source.getsampwidth()
        rate = source.getframerate()
        frames = source.getnframes()
        if source.getcomptype() != "NONE" or width not in (1, 2, 3, 4):
            raise ValueError("Choose an uncompressed 8, 16, 24, or 32-bit integer PCM WAV.")
        if frames < 2 or rate <= 0:
            raise ValueError("The WAV must contain at least two audio samples.")
        if frames / rate > max_seconds:
            raise ValueError(f"Choose a WAV no longer than {max_seconds} seconds.")
        if frames * channels * max(width, 4) > 256 * 1024 * 1024:
            raise ValueError("This WAV is too large to load (256 MiB decoded limit).")
        raw = source.readframes(frames)
    if len(raw) != frames * channels * width:
        raise ValueError("The WAV is truncated or incomplete.")
    if width == 1:
        audio = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128) / 128
    elif width == 3:
        octets = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        values = octets[:, 0] | (octets[:, 1] << 8) | (octets[:, 2] << 16)
        values = (values ^ 0x800000) - 0x800000
        audio = values.astype(np.float32) / 8388608
    else:
        audio = np.frombuffer(raw, dtype="<i2" if width == 2 else "<i4").astype(np.float32)
        audio /= 2 ** (width * 8 - 1)
    audio = audio.reshape(-1, channels)
    return (audio[:, 0] if channels == 1 else audio), rate


class AudioStudio(ttk.Frame):
    """Place this frame in any Tkinter application using pack or grid.

    Generation and WAV writing run in a worker. All Tk and plotting operations
    stay on the main thread. The cached signal is shared by playback and export.
    """

    PREVIEW_SECONDS = 30
    MAX_SECONDS = 300

    def __init__(self, parent):
        super().__init__(parent)
        self.results = queue.Queue()
        self.busy = False
        self.audio = None
        self.audio_key = None
        self.loaded_path = None
        self.loaded_label = None
        self.mat_cells = {}
        self.mat_path = None
        self.closed = False
        self.playing = False
        self.poll_id = None
        self.frequency_limits = None
        self.mix_sources = {}
        self.mix_levels = {}
        self.mix_labels = {}

        toolbar = ttk.Frame(self, padding=8)
        toolbar.pack(fill="x")
        self.actions = []
        for label, command in (("Generate / refresh", self.refresh),
                               ("Browse WAV", self.browse_wav),
                               ("Browse MAT", self.browse_mat),
                               ("Play sound", self.play),
                               ("Save WAV", self.save_wav),
                               ("Save spectrogram", self.save_plot)):
            button = ttk.Button(toolbar, text=label, command=command)
            button.pack(side="left", padx=4)
            self.actions.append(button)
        ttk.Button(toolbar, text="Stop", command=self.stop).pack(side="left", padx=4)

        mat_toolbar = ttk.Frame(self, padding=(8, 0, 8, 8))
        mat_toolbar.pack(fill="x")
        ttk.Label(mat_toolbar, text="MAT sound cell:").pack(side="left", padx=4)
        self.mat_selection = tk.StringVar()
        self.mat_selector = ttk.Combobox(mat_toolbar, textvariable=self.mat_selection,
                                        state="readonly", width=45)
        self.mat_selector.pack(side="left", padx=4)
        self.mat_selector.bind("<<ComboboxSelected>>", lambda event: self.select_mat_cell())
        ttk.Label(mat_toolbar, text="Sample rate (Hz):").pack(side="left", padx=4)
        self.mat_rate = tk.StringVar(value="44100")
        ttk.Entry(mat_toolbar, textvariable=self.mat_rate, width=10).pack(side="left", padx=4)
        button = ttk.Button(mat_toolbar, text="Load selected cell", command=self.select_mat_cell)
        button.pack(side="left", padx=4)
        self.actions.append(button)
        self.mat_hint = tk.StringVar(value="Browse a MAT file, then choose a sound cell.")
        ttk.Label(mat_toolbar, textvariable=self.mat_hint).pack(side="left", padx=8)

        mixing_tabs = ttk.Notebook(self)
        mixing_tabs.pack(fill="x", padx=8, pady=(0, 6))
        mixer = ttk.Frame(mixing_tabs, padding=4)
        mixing_tabs.add(mixer, text="Two-sound mixer")
        self.mixing_table = MixingTable(mixing_tabs, self)
        mixing_tabs.add(self.mixing_table, text="Mixing table")
        for row, slot in enumerate(("A", "B")):
            button = ttk.Button(mixer, text=f"Use current sound as {slot}",
                                command=lambda slot=slot: self.capture_mix_source(slot))
            button.grid(row=row, column=0, padx=4, pady=2, sticky="w")
            self.actions.append(button)
            self.mix_labels[slot] = tk.StringVar(value="No sound selected")
            ttk.Label(mixer, textvariable=self.mix_labels[slot]).grid(row=row, column=1, padx=8, sticky="w")
            ttk.Label(mixer, text="Level (0–2):").grid(row=row, column=2, padx=4)
            self.mix_levels[slot] = tk.StringVar(value="0.5")
            ttk.Entry(mixer, textvariable=self.mix_levels[slot], width=8).grid(row=row, column=3, padx=4)
        mixer.columnconfigure(1, weight=1)
        button = ttk.Button(mixer, text="Mix A + B", command=self.mix_sounds)
        button.grid(row=0, column=4, rowspan=2, padx=10)
        self.actions.append(button)

        self.panes = ttk.Panedwindow(self, orient="horizontal")
        self.panes.pack(fill="both", expand=True)
        self.generator = AudioGenerator(self.panes)
        self.panes.add(self.generator, weight=3)
        # Playback uses the workspace's cached signal instead of generating again.
        self.generator.play_button.configure(command=self.play)
        self.generator.stop_button.configure(command=self.stop, state="normal")
        self.generator.duration_slider.configure(to=self.MAX_SECONDS)
        self.generator.duration_entry.bind("<KeyRelease>", self.duration_changed, add="+")
        self.generator.duration_var.set("2.0")

        panel = ttk.LabelFrame(self.panes, text="Spectrogram", padding=8)
        self.panes.add(panel, weight=2)
        options = ttk.Frame(panel, padding=8)
        options.pack(fill="x")
        self.window = tk.StringVar(value="1024")
        self.overlap = tk.StringVar(value="75")
        self.cmap = tk.StringVar(value="viridis")
        for row, (label, variable, values) in enumerate((
            ("FFT window (samples)", self.window, (256, 512, 1024, 2048, 4096)),
            ("Overlap (%)", self.overlap, (0, 25, 50, 75)),
            ("Color map", self.cmap, ("viridis", "magma", "inferno", "plasma")),
        )):
            ttk.Label(options, text=label).grid(row=row, column=0, sticky="w", padx=5, pady=2)
            combo = ttk.Combobox(options, textvariable=variable, values=values,
                                 state="readonly", width=10)
            combo.grid(row=row, column=1, sticky="w", pady=2)
            combo.bind("<<ComboboxSelected>>", lambda event: self.draw_spectrogram())
        self.y_min = tk.StringVar(value="0")
        self.y_max = tk.StringVar(value="")
        for row, label, variable in ((3, "Y min (Hz)", self.y_min),
                                     (4, "Y max (Hz; blank = auto)", self.y_max)):
            ttk.Label(options, text=label).grid(row=row, column=0, sticky="w", padx=5, pady=2)
            entry = ttk.Entry(options, textvariable=variable, width=12)
            entry.grid(row=row, column=1, sticky="w", pady=2)
            entry.bind("<Return>", self.apply_y_limits)
        limits_buttons = ttk.Frame(options)
        limits_buttons.grid(row=5, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Button(limits_buttons, text="Apply Y limits", command=self.apply_y_limits).pack(side="left", padx=4)
        ttk.Button(limits_buttons, text="Auto Y limits", command=self.reset_y_limits).pack(side="left", padx=4)
        self.figure = Figure(figsize=(9, 5), dpi=100)
        self.canvas = FigureCanvasTkAgg(self.figure, master=panel)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self.status = tk.StringVar(value="Choose parameters, then Generate / refresh. Workspace limit: 300 seconds.")
        ttk.Label(self, textvariable=self.status, padding=8).pack(fill="x")
        self.bind("<Destroy>", self.on_destroy, add="+")
        self.poll_id = self.after(100, self.poll)
        # Show a real spectrogram immediately, without requiring a first click.
        self.after_idle(self.refresh)

    def capture_mix_source(self, slot):
        def capture():
            if self.loaded_path:
                name = Path(self.loaded_path).name
                if self.loaded_label:
                    name += f" — {self.loaded_label}"
            else:
                name = f"{self.audio_key[1] if self.audio_key[1] != 'none' else self.audio_key[0]} ({self.audio_key[2]:g} Hz)"
            rate = self.audio_key[4]
            # Signals are replaced rather than mutated, so this retains a snapshot.
            self.mix_sources[slot] = (self.audio, rate, name)
            self.mix_labels[slot].set(f"{name} | {len(self.audio) / rate:g} s | {rate} Hz")
            self.status.set(f"Sound captured as {slot}. Load or generate the other sound, then Mix A + B.")
        self.ensure_audio(capture)

    def mix_sounds(self):
        if self.busy:
            return
        if not all(slot in self.mix_sources for slot in ("A", "B")):
            messagebox.showerror("Mix sounds", "Capture a sound as A and another sound as B first.", parent=self)
            return
        try:
            gains = [float(self.mix_levels[slot].get()) for slot in ("A", "B")]
            if not all(np.isfinite(gain) and 0 <= gain <= 2 for gain in gains):
                raise ValueError
        except ValueError:
            messagebox.showerror("Mix sounds", "Enter levels between 0 and 2 (1 = original level).", parent=self)
            return
        a, rate_a, name_a = self.mix_sources["A"]
        b, rate_b, name_b = self.mix_sources["B"]
        self.stop()

        def ready(result):
            audio, rate, normalized = result
            self.audio = audio
            self.audio_key = ("mix", "none", 0, len(audio) / rate, rate, 1)
            self.loaded_path = "Mixed sound"
            self.loaded_label = f"A: {name_a} + B: {name_b}"
            self.draw_spectrogram()
            if normalized:
                self.status.set(self.status.get() + " Mix peak-normalized to prevent clipping.")

        self.submit(lambda: mix_audio(a, rate_a, b, rate_b, *gains), ready, "Mixing A + B…")

    def duration_changed(self, event=None):
        if self.generator.validate_duration() and self.generator.duration > self.MAX_SECONDS:
            self.status.set("The workspace supports up to 300 seconds per sound.")

    def parameters(self):
        g = self.generator
        if not g.validate_frequency() or not g.validate_duration():
            raise ValueError("Enter a frequency from 7 to 22050 Hz and a valid duration.")
        duration = float(g.duration_var.get())
        if duration > self.MAX_SECONDS:
            raise ValueError("The workspace supports 0.1 to 300 seconds per sound.")
        return (g.waveform_var.get(), g.noise_var.get(), float(g.freq_var.get()),
                duration, g.sample_rate, float(g.volume_var.get()))

    def submit(self, work, done, description):
        if self.busy:
            return
        self.busy = True
        self.status.set(description)
        for button in self.actions:
            button.configure(state="disabled")
        self.generator.play_button.configure(state="disabled")

        def worker():
            try:
                self.results.put((done, work(), None))
            except Exception as error:
                self.results.put((done, None, str(error)))
        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            done, result, error = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            for button in self.actions:
                button.configure(state="normal")
            self.generator.play_button.configure(state="normal")
            if error:
                self.status.set("Operation failed.")
                messagebox.showerror("Audio workspace", error, parent=self)
            else:
                try:
                    done(result)
                except Exception as failure:
                    self.status.set("Operation failed.")
                    messagebox.showerror("Audio workspace", str(failure), parent=self)
        if not self.closed:
            self.poll_id = self.after(100, self.poll)

    def ensure_audio(self, callback, force=False):
        if self.busy:
            return
        if self.loaded_path is not None and not force:
            try:
                callback()
            except Exception as error:
                self.status.set("Operation failed.")
                messagebox.showerror("Audio workspace", str(error), parent=self)
            return
        try:
            key = self.parameters()
        except ValueError as error:
            messagebox.showerror("Audio parameters", str(error), parent=self)
            return
        if self.audio_key == key and not force:
            try:
                callback()
            except Exception as error:
                self.status.set("Operation failed.")
                messagebox.showerror("Audio workspace", str(error), parent=self)
            return
        self.stop()
        waveform, noise, frequency, duration, rate, volume = key

        def generate():
            g = self.generator
            if noise == "none":
                audio = g.generate_waveform(waveform, frequency, duration, rate, volume)
            else:
                audio = g.generate_noise(noise, duration, rate, volume)
            # One bounded float32 signal feeds playback, spectrogram, and WAV.
            return np.clip(audio, -1, 1).astype(np.float32)

        def ready(audio):
            self.audio, self.audio_key = audio, key
            self.loaded_path = None
            self.loaded_label = None
            self.draw_spectrogram()
            callback()
        self.submit(generate, ready, "Generating audio…")

    def refresh(self):
        self.ensure_audio(lambda: None, force=True)

    def browse_wav(self):
        if self.busy:
            return
        path = filedialog.askopenfilename(parent=self, title="Open WAV audio",
                                          filetypes=[("WAV audio", "*.wav")])
        if not path:
            return
        self.stop()

        def loaded(result):
            audio, rate = result
            self.audio = audio
            self.audio_key = ("wav", "none", 0, len(audio) / rate, rate, 1)
            self.loaded_path = path
            self.loaded_label = None
            self.draw_spectrogram()

        self.submit(lambda: read_wav(path, self.MAX_SECONDS), loaded,
                    f"Loading WAV: {Path(path).name}…")

    def browse_mat(self):
        if self.busy:
            return
        path = filedialog.askopenfilename(parent=self, title="Open MATLAB sound cells",
                                          filetypes=[("MATLAB file", "*.mat")])
        if not path:
            return

        def loaded(result):
            cells, rate = result
            self.mat_cells, self.mat_path = cells, path
            self.mat_selector.configure(values=list(cells))
            self.mat_selection.set(next(iter(cells)))
            if rate is not None:
                self.mat_rate.set(str(rate))
            else:
                self.mat_rate.set("")
            self.mat_hint.set(f"{len(cells)} cells. " + ("Rate detected; editable." if rate else "Enter the recording sample rate, then load a cell."))
            if rate is not None:
                self.select_mat_cell()
            else:
                self.status.set("MAT file opened. Enter its sample rate and load a sound cell.")

        self.submit(lambda: read_mat_cells(path), loaded, f"Reading {Path(path).name}…")

    def select_mat_cell(self):
        if self.busy or not self.mat_cells:
            return
        label = self.mat_selection.get()
        try:
            rate = int(self.mat_rate.get())
            value = self.mat_cells[label]
        except (ValueError, KeyError):
            messagebox.showerror("MAT audio", "Choose a sound cell and enter its integer sample rate in Hz.", parent=self)
            return
        self.stop()
        path = self.mat_path

        def loaded(result):
            audio, normalized = result
            self.audio = audio
            self.audio_key = ("mat", "none", 0, len(audio) / rate, rate, 1)
            self.loaded_path, self.loaded_label = path, label
            self.draw_spectrogram()
            if normalized:
                self.status.set(self.status.get() + " Samples normalized to prevent clipping.")

        self.submit(lambda: prepare_mat_sound(value, rate, self.MAX_SECONDS), loaded,
                    f"Loading {label}…")

    def apply_y_limits(self, event=None):
        if self.audio is None:
            return
        nyquist = self.audio_key[4] / 2
        try:
            lower = float(self.y_min.get().strip() or "0")
            upper = float(self.y_max.get().strip() or str(nyquist))
            if not (np.isfinite(lower) and np.isfinite(upper) and 0 <= lower < upper <= nyquist):
                raise ValueError
        except ValueError:
            messagebox.showerror("Spectrogram Y limits",
                                 f"Enter limits satisfying 0 <= Y min < Y max <= {nyquist:g} Hz.",
                                 parent=self)
            return
        self.frequency_limits = (lower, upper)
        self.figure.axes[0].set_ylim(lower, upper)
        self.canvas.draw_idle()

    def reset_y_limits(self):
        self.frequency_limits = None
        self.y_min.set("0")
        self.y_max.set("")
        if self.audio is not None:
            self.figure.axes[0].set_ylim(0, self.audio_key[4] / 2)
            self.canvas.draw_idle()

    def draw_spectrogram(self):
        if self.audio is None:
            return
        rate = self.audio_key[4]
        preview = self.audio[:int(rate * self.PREVIEW_SECONDS)]
        if preview.ndim == 2:
            preview = preview.mean(axis=1)
        window = min(int(self.window.get()), len(preview))
        overlap = int(window * int(self.overlap.get()) / 100)
        self.figure.clear()
        axes = self.figure.add_subplot(111)
        # A tiny floor keeps a silent signal finite on the logarithmic scale.
        signal = preview.astype(np.float64) + np.finfo(float).eps
        if len(signal) < 256:
            signal = np.pad(signal, (0, 256 - len(signal)))
            window = min(int(self.window.get()), len(signal))
            overlap = int(window * int(self.overlap.get()) / 100)
        _, _, _, image = axes.specgram(signal, NFFT=window, Fs=rate,
                                      noverlap=overlap, cmap=self.cmap.get(),
                                      vmin=-120, vmax=0)
        seconds = len(preview) / rate
        axes.set(title=f"Spectrogram — first {seconds:g} seconds",
                 xlabel="Time (s)", ylabel="Frequency (Hz)")
        limits = self.frequency_limits
        if limits is not None:
            lower, upper = limits
            upper = min(upper, rate / 2)
            if lower >= upper:
                self.frequency_limits = None
                self.y_min.set("0")
                self.y_max.set("")
                limits = None
            else:
                limits = self.frequency_limits = (lower, upper)
                self.y_min.set(f"{lower:g}")
                self.y_max.set(f"{upper:g}")
        axes.set_ylim(*(limits if limits is not None else (0, rate / 2)))
        self.figure.colorbar(image, ax=axes, label="Power spectral density (dB/Hz)")
        self.figure.tight_layout()
        self.canvas.draw_idle()
        source = f"Loaded {Path(self.loaded_path).name}" if self.loaded_path else "Generated sound"
        if self.loaded_label:
            source += f" — {self.loaded_label}"
        self.status.set(f"{source}: {self.audio_key[3]:g} s at {rate} Hz. Spectrogram shows first {seconds:g} s.")

    def play(self):
        def start():
            if sd is None:
                raise RuntimeError("Install sounddevice to play audio.")
            sd.play(self.audio, self.audio_key[4])
            self.playing = True
            self.status.set("Playing sound.")
        self.ensure_audio(start)

    def stop(self):
        if sd is not None and self.playing:
            sd.stop()
        self.playing = False

    def save_wav(self):
        def choose():
            path = filedialog.asksaveasfilename(parent=self, defaultextension=".wav",
                                              filetypes=[("WAV audio", "*.wav")])
            if not path:
                return
            audio, rate = self.audio, self.audio_key[4]

            def write():
                with wave.open(path, "wb") as output:
                    channels = 1 if audio.ndim == 1 else audio.shape[1]
                    output.setparams((channels, 2, rate, 0, "NONE", "not compressed"))
                    for offset in range(0, len(audio), rate):
                        pcm = np.rint(audio[offset:offset + rate] * 32767).astype("<i2")
                        output.writeframesraw(pcm.tobytes())
                return path
            self.submit(write, lambda saved: self.status.set(f"Saved WAV: {saved}"), "Saving WAV…")
        self.ensure_audio(choose)

    def save_plot(self):
        def choose():
            path = filedialog.asksaveasfilename(parent=self, defaultextension=".png",
                                              filetypes=[("PNG image", "*.png"), ("PDF document", "*.pdf")])
            if path:
                self.figure.savefig(path, dpi=160)
                self.status.set(f"Saved spectrogram: {path}")
        self.ensure_audio(choose)

    def on_destroy(self, event):
        if event.widget is self:
            self.closed = True
            if self.poll_id is not None:
                self.after_cancel(self.poll_id)
            self.stop()


def main():
    root = tk.Tk()
    root.title("Audio Studio")
    root.geometry("1600x850")
    ttk.Style(root).configure("Error.TEntry", fieldbackground="pink")
    AudioStudio(root).pack(fill="both", expand=True)
    root.mainloop()


if __name__ == "__main__":
    main()
