"""Per-sound mixing table for AudioStudio."""

from dataclasses import dataclass
from pathlib import Path
import re
import wave
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import numpy as np

from audio_mix import mix_audio
from mat_audio import prepare_mat_sound


@dataclass
class MixRow:
    name: str
    audio: np.ndarray
    rate: int
    b: tuple | None = None
    gain_a: float = .5
    gain_b: float = .5
    status: str = "Ready"
    is_mat: bool = False

    def render(self):
        if self.b is None:
            raise ValueError("Assign a B sound first.")
        a = prepare_mat_sound(self.audio, self.rate)[0] if self.is_mat else self.audio
        return mix_audio(a, self.rate, self.b[0], self.b[1], self.gain_a, self.gain_b)


def export_rows(rows, folder):
    """Export independently, retaining successful rows if another row fails."""
    results = []
    for iid, row in rows:
        try:
            audio, rate, normalized = row.render()
            name = re.sub(r"[^\w.-]+", "_", row.name)[:100].strip("._") or "sound"
            path = Path(folder) / f"{name}_mix.wav"
            suffix = 2
            while path.exists():
                path = Path(folder) / f"{name}_mix_{suffix}.wav"
                suffix += 1
            # Exclusive creation avoids replacing an existing export.
            with path.open("xb") as stream:
                with wave.open(stream, "wb") as output:
                    output.setparams((1 if audio.ndim == 1 else audio.shape[1], 2, rate, 0, "NONE", "not compressed"))
                    for offset in range(0, len(audio), rate):
                        output.writeframesraw(np.rint(audio[offset:offset + rate] * 32767).astype("<i2").tobytes())
            results.append((iid, f"Saved: {path.name}" + (" (normalized)" if normalized else ""), True))
        except Exception as error:
            results.append((iid, f"Error: {error}", False))
    return results


class MixingTable(ttk.Frame):
    def __init__(self, parent, studio):
        super().__init__(parent, padding=4)
        self.studio = studio
        self.rows = {}
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x")
        for label, command in (("Add MAT cells", self.add_mat),
                               ("Add current sound", self.add_current),
                               ("Capture current as B", lambda: studio.capture_mix_source("B")),
                               ("Apply B to selected", lambda: self.assign_b(False)),
                               ("Apply B to all", lambda: self.assign_b(True)),
                               ("Preview row", self.preview),
                               ("Export selected", self.export),
                               ("Remove selected", self.remove)):
            button = ttk.Button(toolbar, text=label, command=command)
            button.pack(side="left", padx=3)
            studio.actions.append(button)
        grid = ttk.Frame(self)
        grid.pack(fill="both", expand=True)
        columns = ("a", "rate", "b", "gain_a", "gain_b", "status")
        self.tree = ttk.Treeview(grid, columns=columns, show="headings", height=5, selectmode="extended")
        for column, title, width in zip(columns, ("Sound A", "A rate (Hz)", "Sound B", "A level", "B level", "Result"), (250, 90, 250, 70, 70, 250)):
            self.tree.heading(column, text=title)
            self.tree.column(column, width=width, minwidth=50)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(grid, orient="vertical", command=self.tree.yview)
        scroll.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.tree.bind("<Double-1>", lambda event: self.preview())
        editor = ttk.Frame(self)
        editor.pack(fill="x", pady=3)
        self.gain_a, self.gain_b = tk.StringVar(value="0.5"), tk.StringVar(value="0.5")
        for label, variable in (("A level (0–2)", self.gain_a), ("B level (0–2)", self.gain_b)):
            ttk.Label(editor, text=label).pack(side="left", padx=4)
            entry = ttk.Entry(editor, textvariable=variable, width=8)
            entry.pack(side="left")
            entry.bind("<Return>", lambda event: self.apply_levels())
        button = ttk.Button(editor, text="Apply levels to selected", command=self.apply_levels)
        button.pack(side="left", padx=8)
        studio.actions.append(button)
        ttk.Label(editor, text="Ctrl/Shift: select rows. Apply levels before previewing or exporting.").pack(side="left")

    def update_row(self, iid):
        row = self.rows[iid]
        self.tree.item(iid, values=(row.name, row.rate, row.b[2] if row.b else "Not assigned",
                                   f"{row.gain_a:g}", f"{row.gain_b:g}", row.status))

    def insert(self, row):
        iid = self.tree.insert("", "end")
        self.rows[iid] = row
        self.update_row(iid)

    def add_mat(self):
        s = self.studio
        if s.busy:
            return
        try:
            rate = int(s.mat_rate.get())
            if not s.mat_cells or not 1 <= rate <= 768000:
                raise ValueError
        except ValueError:
            messagebox.showerror("Mixing table", "Browse a MAT file first and enter its sample rate.", parent=self)
            return
        for label, value in s.mat_cells.items():
            self.insert(MixRow(f"{Path(s.mat_path).stem} — {label}", value, rate,
                               b=s.mix_sources.get("B"), is_mat=True))
        s.status.set(f"Added {len(s.mat_cells)} MAT sounds to the mixing table.")

    def add_current(self):
        def capture():
            s = self.studio
            name = (Path(s.loaded_path).name if s.loaded_path else f"{s.audio_key[0]} {s.audio_key[2]:g} Hz")
            if s.loaded_label:
                name += f" — {s.loaded_label}"
            self.insert(MixRow(name, s.audio, s.audio_key[4], b=s.mix_sources.get("B")))
        self.studio.ensure_audio(capture)

    def assign_b(self, all_rows=False):
        if self.studio.busy:
            return
        b = self.studio.mix_sources.get("B")
        if b is None:
            messagebox.showerror("Mixing table", "Load or generate B, then use 'Use current sound as B' in the two-sound mixer.", parent=self)
            return
        for iid in (self.rows if all_rows else self.tree.selection()):
            self.rows[iid].b = b
            self.rows[iid].status = "Ready"
            self.update_row(iid)

    def on_select(self, event=None):
        selected = self.tree.selection()
        if selected:
            row = self.rows[selected[0]]
            self.gain_a.set(f"{row.gain_a:g}")
            self.gain_b.set(f"{row.gain_b:g}")

    def apply_levels(self):
        if self.studio.busy:
            return
        try:
            a, b = float(self.gain_a.get()), float(self.gain_b.get())
            if not all(np.isfinite(g) and 0 <= g <= 2 for g in (a, b)):
                raise ValueError
        except ValueError:
            messagebox.showerror("Mixing table", "Enter levels between 0 and 2 (1 = original level).", parent=self)
            return
        for iid in self.tree.selection():
            row = self.rows[iid]
            row.gain_a, row.gain_b, row.status = a, b, "Ready"
            self.update_row(iid)

    def preview(self):
        if self.studio.busy or not self.tree.selection():
            return
        iid = self.tree.selection()[0]
        row = self.rows[iid]
        s = self.studio
        s.stop()

        def ready(result):
            audio, rate, normalized = result
            s.audio = audio
            s.audio_key = ("mix", "none", 0, len(audio) / rate, rate, 1)
            s.loaded_path, s.loaded_label = "Table mix", row.name
            s.draw_spectrogram()
            row.status = "Preview (normalized)" if normalized else "Preview ready"
            self.update_row(iid)
        s.submit(row.render, ready, f"Mixing {row.name}…")

    def export(self):
        if self.studio.busy or not self.tree.selection():
            return
        folder = filedialog.askdirectory(parent=self, title="Export selected mixes")
        if not folder:
            return
        rows = [(iid, self.rows[iid]) for iid in self.tree.selection()]

        def ready(results):
            for iid, status, success in results:
                self.rows[iid].status = status
                self.update_row(iid)
            count = sum(success for _, _, success in results)
            self.studio.status.set(f"Exported {count}/{len(results)} mixes to {folder}. See Result column for details.")
            if count != len(results):
                messagebox.showwarning("Mix export", "Some rows could not be exported. See the Result column for details.", parent=self)
        self.studio.submit(lambda: export_rows(rows, folder), ready, "Exporting selected mixes…")

    def remove(self):
        if not self.studio.busy:
            for iid in self.tree.selection():
                self.tree.delete(iid)
                del self.rows[iid]
