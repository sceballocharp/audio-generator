"""Read MATLAB cell-array sounds without creating any Tk widgets."""

import numpy as np


def read_mat_cells(path):
    """Return {MATLAB-style cell label: numeric array}, optional global rate.

    Cell coordinates are one-based; row/column vectors become mono sounds.
    Nested cell arrays are traversed. Numeric metadata outside cells is ignored.
    """
    try:
        from scipy.io import loadmat
    except ImportError:
        raise ValueError("MAT import requires SciPy. Run setup_python_env.bat, then restart the app.") from None

    try:
        data = loadmat(path, struct_as_record=False)
    except NotImplementedError:
        raise ValueError("MATLAB v7.3 files are not supported. In MATLAB, save the file with save('sounds.mat', 'sounds', 'Fs', '-v7').") from None
    cells = {}

    def visit(value, label):
        if not isinstance(value, np.ndarray):
            return
        if value.dtype == object:
            # MATLAB linear order: first dimension varies fastest.
            for flat in range(value.size):
                index = np.unravel_index(flat, value.shape, order="F")
                coordinates = ",".join(str(i + 1) for i in index)
                visit(value[index], f"{label}{{{coordinates}}}")
        elif value.dtype.kind in "iuf" and value.size >= 2:
            array = np.squeeze(value)
            if array.ndim in (1, 2):
                cells[label] = array

    for name, value in data.items():
        if not name.startswith("__") and isinstance(value, np.ndarray) and value.dtype == object:
            visit(value, name)
    if not cells:
        raise ValueError("No numeric sounds found in MATLAB cell arrays. Each cell should contain a sample vector or a samples-by-channels matrix.")
    rate = None
    for name in ("Fs", "fs", "sample_rate", "sampling_rate", "SampleRate", "sr"):
        value = np.asarray(data.get(name, []))
        if value.size == 1 and value.dtype.kind in "iuf":
            candidate = float(value.item())
            if np.isfinite(candidate) and candidate > 0 and candidate.is_integer():
                rate = int(candidate)
                break
    return cells, rate


def prepare_mat_sound(value, rate, max_seconds=300):
    """Convert one cell to bounded float32 audio for playback and plotting."""
    if not 1 <= rate <= 768000:
        raise ValueError("Enter a sample rate between 1 and 768000 Hz.")
    audio = np.squeeze(value)
    if audio.ndim == 2:
        # MATLAB audio is normally samples x channels; also accept channels x samples.
        if audio.shape[0] <= 32 and audio.shape[1] > audio.shape[0]:
            audio = audio.T
        if audio.shape[1] > 32:
            raise ValueError("This cell is not a sample vector or an audio matrix with up to 32 channels.")
    if audio.ndim not in (1, 2) or len(audio) < 2:
        raise ValueError("Select a cell containing at least two audio samples.")
    if len(audio) / rate > max_seconds or audio.size * 4 > 256 * 1024 * 1024:
        raise ValueError(f"Select a sound up to {max_seconds} seconds and 256 MiB decoded.")
    if not np.isfinite(audio).all():
        raise ValueError("This cell contains NaN or infinite samples.")
    if audio.dtype.kind == "u":
        midpoint = 2 ** (audio.dtype.itemsize * 8 - 1)
        audio = (audio.astype(np.float32) - midpoint) / midpoint
    elif audio.dtype.kind == "i":
        audio = audio.astype(np.float32) / 2 ** (audio.dtype.itemsize * 8 - 1)
    else:
        audio = audio.astype(np.float32)
    peak = float(np.max(np.abs(audio)))
    normalized = peak > 1
    if normalized:
        audio = audio / peak
    return audio, normalized
