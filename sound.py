import tkinter as tk
from tkinter import ttk, messagebox
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
import threading
import time
try:
    import sounddevice as sd
except ImportError:
    print("sounddevice not installed. Install with: pip install sounddevice")
    sd = None

class AudioGenerator(ttk.Frame):
    def __init__(self, root):
        super().__init__(root)
        self.root = self
        
        # Audio parameters
        self.sample_rate = 44100
        self.duration = 2.0  # seconds
        self.amplitude = 0.5
        self.frequency = 440
        self.is_playing = False
        self.current_audio = None
        self.animation_running = False
        self.start_time = None
        
        # Setup GUI
        self.setup_gui()
        
        # Initialize visualization
        self.update_visualization()
    
    def setup_gui(self):
        # Main frame
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Control Panel
        control_frame = ttk.LabelFrame(main_frame, text="Audio Controls", padding="10")
        control_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), padx=(0, 10))
        
        # Frequency Control
        ttk.Label(control_frame, text="Frequency (Hz)").grid(row=0, column=0, sticky=tk.W, pady=5)
        ttk.Label(control_frame, text="Range: 7 - 22050 Hz", font=("Arial", 8)).grid(row=0, column=1, sticky=tk.W, padx=(10, 0))
        
        self.freq_var = tk.StringVar(value="440")
        self.freq_entry = ttk.Entry(control_frame, textvariable=self.freq_var, width=10)
        self.freq_entry.grid(row=1, column=0, sticky=tk.W, pady=5)
        self.freq_entry.bind('<KeyRelease>', self.on_parameter_change)
        
        # Frequency Slider
        self.freq_slider = ttk.Scale(control_frame, from_=7, to=22050, orient=tk.HORIZONTAL, length=200)
        self.freq_slider.set(440)
        self.freq_slider.grid(row=1, column=1, columnspan=2, sticky=(tk.W, tk.E), padx=(10, 0), pady=5)
        self.freq_slider.bind('<Motion>', self.on_slider_change)
        self.freq_slider.bind('<Button-1>', self.on_slider_change)
        
        # Waveform Selection
        ttk.Label(control_frame, text="Waveform").grid(row=2, column=0, sticky=tk.W, pady=5)
        self.waveform_var = tk.StringVar(value="sine")
        waveform_combo = ttk.Combobox(control_frame, textvariable=self.waveform_var, 
                                     values=["sine", "square", "sawtooth", "triangle"], 
                                     state="readonly", width=12)
        waveform_combo.grid(row=3, column=0, sticky=tk.W, pady=5)
        waveform_combo.bind('<<ComboboxSelected>>', self.on_parameter_change)
        
        # Noise Types
        ttk.Label(control_frame, text="Noise Type").grid(row=2, column=1, sticky=tk.W, padx=(10, 0), pady=5)
        self.noise_var = tk.StringVar(value="none")
        noise_combo = ttk.Combobox(control_frame, textvariable=self.noise_var,
                                  values=["none", "white", "pink", "brown", "blue", "violet", "grey"],
                                  state="readonly", width=12)
        noise_combo.grid(row=3, column=1, sticky=tk.W, padx=(10, 0), pady=5)
        noise_combo.bind('<<ComboboxSelected>>', self.on_parameter_change)
        
        # Volume Control
        ttk.Label(control_frame, text="Volume").grid(row=4, column=0, sticky=tk.W, pady=5)
        self.volume_var = tk.DoubleVar(value=0.5)
        volume_slider = ttk.Scale(control_frame, from_=0.0, to=1.0, orient=tk.HORIZONTAL, 
                                 variable=self.volume_var, length=200)
        volume_slider.grid(row=5, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=5)
        volume_slider.bind('<Motion>', self.on_parameter_change)
        
        # Duration Control
        ttk.Label(control_frame, text="Duration (seconds)").grid(row=6, column=0, sticky=tk.W, pady=5)
        ttk.Label(control_frame, text="Range: 0.1 - 18000 seconds", font=("Arial", 8)).grid(row=6, column=1, sticky=tk.W, padx=(10, 0))
        
        self.duration_var = tk.StringVar(value="2.0")
        self.duration_entry = ttk.Entry(control_frame, textvariable=self.duration_var, width=10)
        self.duration_entry.grid(row=7, column=0, sticky=tk.W, pady=5)
        self.duration_entry.bind('<KeyRelease>', self.on_parameter_change)
        
        duration_slider = ttk.Scale(control_frame, from_=0.1, to=60.0, orient=tk.HORIZONTAL, length=200)
        duration_slider.set(2.0)
        duration_slider.grid(row=7, column=1, columnspan=2, sticky=(tk.W, tk.E), padx=(10, 0), pady=5)
        duration_slider.bind('<Motion>', self.on_duration_slider_change)
        duration_slider.bind('<Button-1>', self.on_duration_slider_change)
        self.duration_slider = duration_slider
        
        # Play/Stop Buttons
        button_frame = ttk.Frame(control_frame)
        button_frame.grid(row=8, column=0, columnspan=3, pady=20)
        
        self.play_button = ttk.Button(button_frame, text="Play Audio", command=self.play_audio)
        self.play_button.pack(side=tk.LEFT, padx=5)
        
        self.stop_button = ttk.Button(button_frame, text="Stop Audio", command=self.stop_audio, state=tk.DISABLED)
        self.stop_button.pack(side=tk.LEFT, padx=5)
        
        # Visualization Panel
        viz_frame = ttk.LabelFrame(main_frame, text="Audio Visualization", padding="10")
        viz_frame.grid(row=0, column=1, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Create matplotlib figure
        self.fig = Figure(figsize=(8, 6), dpi=100)
        self.ax1 = self.fig.add_subplot(211)
        self.ax2 = self.fig.add_subplot(212)
        
        self.canvas = FigureCanvasTkAgg(self.fig, master=viz_frame)
        self.canvas.draw()
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        
        # Configure grid weights
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(0, weight=1)
    
    def validate_duration(self):
        try:
            duration = float(self.duration_var.get())
            if not np.isfinite(duration) or duration < 0.1 or duration > 18000:
                self.duration_entry.configure(style="Error.TEntry")
                return False
            else:
                self.duration_entry.configure(style="TEntry")
                return True
        except ValueError:
            self.duration_entry.configure(style="Error.TEntry")
            return False
    
    def validate_frequency(self):
        try:
            freq = float(self.freq_var.get())
            if not np.isfinite(freq) or freq < 7 or freq > 22050:
                self.freq_entry.configure(style="Error.TEntry")
                return False
            else:
                self.freq_entry.configure(style="TEntry")
                return True
        except ValueError:
            self.freq_entry.configure(style="Error.TEntry")
            return False
    
    def on_parameter_change(self, event=None):
        if self.validate_frequency():
            self.frequency = float(self.freq_var.get())
            self.freq_slider.set(self.frequency)
        if self.validate_duration():
            self.duration = float(self.duration_var.get())
            self.duration_slider.set(self.duration)
        self.amplitude = self.volume_var.get()
        self.update_visualization()
    
    def on_duration_slider_change(self, event=None):
        duration = self.duration_slider.get()
        self.duration_var.set(f"{duration:.1f}")
        self.duration = duration
        self.update_visualization()
    
    def on_slider_change(self, event=None):
        freq = self.freq_slider.get()
        self.freq_var.set(f"{freq:.1f}")
        self.frequency = freq
        self.update_visualization()
    
    def generate_waveform(self, waveform_type, frequency, duration, sample_rate, amplitude):
        t = np.linspace(0, duration, int(sample_rate * duration), False)
        
        if waveform_type == "sine":
            return amplitude * np.sin(2 * np.pi * frequency * t)
        elif waveform_type == "square":
            return amplitude * np.sign(np.sin(2 * np.pi * frequency * t))
        elif waveform_type == "sawtooth":
            return amplitude * (2 * (t * frequency - np.floor(t * frequency + 0.5)))
        elif waveform_type == "triangle":
            return amplitude * (2 * np.abs(2 * (t * frequency - np.floor(t * frequency + 0.5))) - 1)
        else:
            return np.zeros_like(t)
    
    def generate_noise(self, noise_type, duration, sample_rate, amplitude):
        samples = int(sample_rate * duration)
        
        if noise_type == "white":
            return amplitude * np.random.normal(0, 1, samples)
        elif noise_type == "pink":
            # Generate pink noise using the Voss algorithm
            white = np.random.normal(0, 1, samples)
            # Simple pink noise approximation
            b = np.array([0.049922035, -0.095993537, 0.050612699, -0.004408786])
            a = np.array([1, -2.494956002, 2.017265875, -0.522189400])
            pink = np.convolve(white, b, mode='same')
            return amplitude * pink / np.max(np.abs(pink))
        elif noise_type == "brown":
            # Brown noise (Brownian/red noise)
            white = np.random.normal(0, 1, samples)
            brown = np.cumsum(white)
            return amplitude * brown / np.max(np.abs(brown))
        elif noise_type == "blue":
            # Blue noise (differenced white noise)
            white = np.random.normal(0, 1, samples)
            blue = np.diff(white, prepend=0)
            return amplitude * blue / np.max(np.abs(blue))
        elif noise_type == "violet":
            # Violet noise (double-differenced white noise)
            white = np.random.normal(0, 1, samples)
            violet = np.diff(np.diff(white, prepend=0), prepend=0)
            return amplitude * violet / np.max(np.abs(violet))
        elif noise_type == "grey":
            # Grey noise (psychoacoustically flat)
            # Simplified implementation
            freqs = np.fft.fftfreq(samples, 1/sample_rate)
            # A-weighting approximation for grey noise
            white_fft = np.fft.fft(np.random.normal(0, 1, samples))
            # Simple A-weighting curve approximation
            a_weight = 1 / (1 + (freqs / 1000) ** 2)
            grey_fft = white_fft * a_weight
            grey = np.real(np.fft.ifft(grey_fft))
            return amplitude * grey / np.max(np.abs(grey))
        else:
            return np.zeros(samples)
    
    def generate_audio(self):
        if self.noise_var.get() != "none":
            return self.generate_noise(self.noise_var.get(), self.duration, self.sample_rate, self.amplitude)
        else:
            return self.generate_waveform(self.waveform_var.get(), self.frequency, self.duration, 
                                        self.sample_rate, self.amplitude)
    
    def update_visualization(self, current_time=0):
        # Generate audio for visualization
        if self.noise_var.get() != "none":
            # For noise, generate a short sample for visualization
            viz_duration = min(0.5, self.duration)  # Show max 0.5 seconds of noise
            audio = self.generate_noise(self.noise_var.get(), viz_duration, self.sample_rate, self.amplitude)
        else:
            # For waveforms, show a continuous wave
            viz_duration = 0.1  # Show 0.1 seconds for clarity
            audio = self.generate_waveform(self.waveform_var.get(), self.frequency, viz_duration, 
                                         self.sample_rate, self.amplitude)
        
        # Time domain plot with animation effect
        self.ax1.clear()
        t = np.linspace(current_time, current_time + len(audio)/self.sample_rate, len(audio))
        
        # Add phase shift for animation when playing
        if self.is_playing and self.noise_var.get() == "none":
            phase_shift = 2 * np.pi * self.frequency * current_time
            if self.waveform_var.get() == "sine":
                audio = self.amplitude * np.sin(2 * np.pi * self.frequency * (t - current_time) + phase_shift)
            elif self.waveform_var.get() == "square":
                audio = self.amplitude * np.sign(np.sin(2 * np.pi * self.frequency * (t - current_time) + phase_shift))
            elif self.waveform_var.get() == "sawtooth":
                shifted_t = (t - current_time) + phase_shift / (2 * np.pi * self.frequency)
                audio = self.amplitude * (2 * (shifted_t * self.frequency - np.floor(shifted_t * self.frequency + 0.5)))
            elif self.waveform_var.get() == "triangle":
                shifted_t = (t - current_time) + phase_shift / (2 * np.pi * self.frequency)
                audio = self.amplitude * (2 * np.abs(2 * (shifted_t * self.frequency - np.floor(shifted_t * self.frequency + 0.5))) - 1)
        
        self.ax1.plot(t, audio, 'b-', linewidth=1.5)
        self.ax1.set_title(f"Waveform (Time Domain) - {self.waveform_var.get().title() if self.noise_var.get() == 'none' else self.noise_var.get().title() + ' Noise'}")
        self.ax1.set_xlabel("Time (s)")
        self.ax1.set_ylabel("Amplitude")
        self.ax1.grid(True, alpha=0.3)
        self.ax1.set_ylim(-1.1 * self.amplitude, 1.1 * self.amplitude)
        
        # Frequency domain plot (FFT)
        self.ax2.clear()
        fft = np.fft.fft(audio)
        freqs = np.fft.fftfreq(len(audio), 1/self.sample_rate)
        # Only show positive frequencies up to 5kHz for clarity
        positive_freqs = freqs[:len(freqs)//2]
        positive_fft = np.abs(fft[:len(fft)//2])
        
        # Limit to 5kHz for better visualization
        freq_limit = min(int(5000 * len(positive_freqs) / (self.sample_rate/2)), len(positive_freqs))
        self.ax2.plot(positive_freqs[:freq_limit], positive_fft[:freq_limit], 'r-', linewidth=1.5)
        self.ax2.set_title("Frequency Spectrum")
        self.ax2.set_xlabel("Frequency (Hz)")
        self.ax2.set_ylabel("Magnitude")
        self.ax2.grid(True, alpha=0.3)
        
        # Highlight the fundamental frequency for waveforms
        if self.noise_var.get() == "none" and self.frequency <= 5000:
            self.ax2.axvline(x=self.frequency, color='red', linestyle='--', alpha=0.7, 
                           label=f'Fundamental: {self.frequency:.1f} Hz')
            self.ax2.legend()
        
        self.fig.tight_layout()
        self.canvas.draw()
    
    def animate_visualization(self):
        """Animate the visualization while audio is playing"""
        if self.animation_running and self.is_playing:
            current_time = time.time() - self.start_time
            if current_time < self.duration:
                self.update_visualization(current_time)
                # Schedule next frame
                self.root.after(50, self.animate_visualization)  # 20 FPS
            else:
                self.animation_running = False
    
    def play_audio(self):
        if not sd:
            messagebox.showerror("Error", "sounddevice not installed. Install with: pip install sounddevice")
            return
            
        if not self.validate_frequency():
            messagebox.showerror("Error", "Please enter a valid frequency between 7 and 22050 Hz")
            return
            
        if not self.validate_duration():
            messagebox.showerror("Error", "Please enter a valid duration between 0.1 and 300 seconds")
            return
        
        self.is_playing = True
        self.animation_running = True
        self.start_time = time.time()
        self.play_button.configure(state=tk.DISABLED)
        self.stop_button.configure(state=tk.NORMAL)
        
        # Start animation
        self.animate_visualization()
        
        # Generate and play audio in a separate thread
        def play_thread():
            try:
                self.current_audio = self.generate_audio()
                sd.play(self.current_audio, samplerate=self.sample_rate)
                sd.wait()  # Wait until playback is finished
            except Exception as e:
                messagebox.showerror("Error", f"Could not play audio: {str(e)}")
            finally:
                self.is_playing = False
                self.animation_running = False
                self.play_button.configure(state=tk.NORMAL)
                self.stop_button.configure(state=tk.DISABLED)
                # Update visualization to static state
                self.root.after(0, lambda: self.update_visualization())
        
        threading.Thread(target=play_thread, daemon=True).start()
    
    def stop_audio(self):
        if sd and self.is_playing:
            sd.stop()
        self.is_playing = False
        self.animation_running = False
        self.play_button.configure(state=tk.NORMAL)
        self.stop_button.configure(state=tk.DISABLED)
        # Update visualization to static state
        self.update_visualization()

def main():
    root = tk.Tk()
    root.title("Audio Generator by Dr. Mosab Hawarey")
    root.geometry("1100x750")
    
    # Configure error style for entry validation
    style = ttk.Style()
    style.configure("Error.TEntry", fieldbackground="pink")
    
    app = AudioGenerator(root)
    app.pack(fill=tk.BOTH, expand=True)
    root.mainloop()

if __name__ == "__main__":
    main()
