import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from ttkthemes import ThemedTk
import os
import random
import threading
import subprocess
import time
from queue import Queue
from datetime import datetime
import sys

# --- PUSTAKA BARU UNTUK KALENDER ---
try:
    from tkcalendar import DateEntry
except ImportError:
    print("Mencoba menginstal 'tkcalendar' yang diperlukan...")
    subprocess.run([sys.executable, '-m', 'pip', 'install', 'tkcalendar'], check=True, capture_output=True, text=True)
    from tkcalendar import DateEntry

# --- PUSTAKA FFmpeg ---
try:
    import imageio_ffmpeg
except ImportError:
    print("Mencoba menginstal 'imageio-ffmpeg'...")
    subprocess.run([sys.executable, '-m', 'pip', 'install', 'imageio-ffmpeg'], check=True, capture_output=True, text=True)
    import imageio_ffmpeg

# --- Definisi Warna ---
BG_COLOR = "#2E2E2E"
FG_COLOR = "#FFFFFF"
FIELD_BG = "#3E3E3E"
SUCCESS_BG = "#28A745"
ERROR_BG = "#DC3545"
WARN_BG = "#FFA500"
INFO_BG = "#007BFF"

class StreamPanel(ttk.Frame):
    """Sebuah panel yang berisi semua kontrol untuk SATU stream, kini dengan penjadwalan tanggal."""
    
    _panel_count = 0

    def __init__(self, parent, ffmpeg_path, log_queue, on_delete):
        super().__init__(parent, style='Card.TFrame')
        
        StreamPanel._panel_count += 1
        self.panel_id = StreamPanel._panel_count
        
        self.ffmpeg_path = ffmpeg_path
        self.log_queue = log_queue
        self.on_delete_callback = on_delete

        # --- Variabel Internal Stream ---
        self.video_folder = ""
        self.video_files = []
        self.is_streaming = False
        self.streaming_thread = None
        self.ffmpeg_process = None

        # --- Variabel untuk UI ---
        self.schedule_enabled_var = tk.BooleanVar(value=False)
        self.hours_list = [f"{h:02d}" for h in range(24)]
        self.minutes_list = [f"{m:02d}" for m in range(0, 60, 5)]

        self.grid_columnconfigure(1, weight=1)
        self.create_widgets()

    def create_widgets(self):
        """Membuat semua widget di dalam panel ini."""
        
        # --- Baris 0: Judul Panel & Tombol Hapus ---
        title_label = ttk.Label(self, text=f"Stream #{self.panel_id}", style='CardTitle.TLabel')
        title_label.grid(row=0, column=0, columnspan=2, sticky='w', padx=10, pady=(10, 5))
        
        delete_button = ttk.Button(self, text="X", command=self.on_delete, style='Delete.TButton', width=3)
        delete_button.grid(row=0, column=2, sticky='e', padx=10, pady=(10, 5))

        # --- Baris 1: RTMP URL ---
        ttk.Label(self, text="RTMP URL:", style='CardText.TLabel').grid(row=1, column=0, sticky='w', padx=10, pady=2)
        self.rtmp_url_entry = ttk.Entry(self, style='Dark.TEntry', width=60)
        self.rtmp_url_entry.grid(row=1, column=1, columnspan=2, sticky='we', padx=10, pady=2)
        self.rtmp_url_entry.insert(0, "rtmp://a.rtmp.youtube.com/live2")

        # --- Baris 2: Stream Key ---
        ttk.Label(self, text="Stream Key:", style='CardText.TLabel').grid(row=2, column=0, sticky='w', padx=10, pady=2)
        self.stream_key_entry = ttk.Entry(self, style='Dark.TEntry', show="*", width=60)
        self.stream_key_entry.grid(row=2, column=1, columnspan=2, sticky='we', padx=10, pady=2)

        # --- Baris 3: Folder ---
        self.folder_button = ttk.Button(self, text="Pilih Folder Video", command=self.select_folder, style='Light.TButton')
        self.folder_button.grid(row=3, column=0, sticky='we', padx=10, pady=5)
        
        self.folder_label = ttk.Label(self, text="Folder belum dipilih", style='Folder.TLabel', anchor='w')
        self.folder_label.grid(row=3, column=1, columnspan=2, sticky='we', padx=10, pady=5)
        
        # --- Baris 4: Frame Penjadwalan ---
        self.create_schedule_widgets()

        # --- Baris 5: Tombol Start/Stop ---
        self.stream_button = ttk.Button(self, text="Mulai Manajer Stream", command=self.toggle_streaming, style='Success.TButton', state="disabled")
        self.stream_button.grid(row=5, column=0, columnspan=3, sticky='we', padx=10, pady=5, ipady=5)

        # --- Baris 6: Status ---
        self.status_label = ttk.Label(self, text="Idle", style='Status.Warn.TLabel', anchor='center', font=('Helvetica', 12, 'bold'))
        self.status_label.grid(row=6, column=0, columnspan=3, sticky='we', padx=10, pady=5, ipady=2)

        # --- Baris 7: Sedang Tayang ---
        self.now_playing_label = ttk.Label(self, text="N/A", style='NowPlaying.TLabel', anchor='w', wraplength=450)
        self.now_playing_label.grid(row=7, column=0, columnspan=3, sticky='we', padx=10, pady=(5, 10))

    def create_schedule_widgets(self):
        """Membuat bagian UI khusus untuk penjadwalan."""
        schedule_frame = ttk.Labelframe(self, text=" Penjadwalan (Opsional) ", style='Card.TLabelframe')
        schedule_frame.grid(row=4, column=0, columnspan=3, sticky='we', padx=10, pady=5)
        
        # Checkbox
        schedule_check = ttk.Checkbutton(schedule_frame, text="Aktifkan Jadwal", variable=self.schedule_enabled_var, style='Card.TCheckbutton')
        schedule_check.grid(row=0, column=0, columnspan=4, sticky='w', padx=10, pady=5)
        
        # --- Mulai ---
        ttk.Label(schedule_frame, text="Mulai:", style='CardText.TLabel').grid(row=1, column=0, sticky='w', padx=(10, 5), pady=5)
        
        self.start_date_entry = DateEntry(schedule_frame, width=12, date_pattern='dd/MM/yyyy',
                                          background=INFO_BG, foreground=FG_COLOR, borderwidth=2)
        self.start_date_entry.grid(row=1, column=1, pady=5, padx=5)
        
        self.start_hour_cb = ttk.Combobox(schedule_frame, values=self.hours_list, state="readonly", width=3)
        self.start_hour_cb.current(9) # Default 09
        self.start_hour_cb.grid(row=1, column=2, padx=(5,0), pady=5)
        
        ttk.Label(schedule_frame, text=":", style='CardText.TLabel').grid(row=1, column=3, sticky='w', padx=(0,0))

        self.start_min_cb = ttk.Combobox(schedule_frame, values=self.minutes_list, state="readonly", width=3)
        self.start_min_cb.current(0) # Default 00
        self.start_min_cb.grid(row=1, column=4, padx=(0,10), pady=5)
        
        # --- Selesai ---
        ttk.Label(schedule_frame, text="Selesai:", style='CardText.TLabel').grid(row=2, column=0, sticky='w', padx=(10, 5), pady=5)

        self.end_date_entry = DateEntry(schedule_frame, width=12, date_pattern='dd/MM/yyyy',
                                        background=INFO_BG, foreground=FG_COLOR, borderwidth=2)
        self.end_date_entry.grid(row=2, column=1, pady=5, padx=5)
        
        self.end_hour_cb = ttk.Combobox(schedule_frame, values=self.hours_list, state="readonly", width=3)
        self.end_hour_cb.current(17) # Default 17
        self.end_hour_cb.grid(row=2, column=2, padx=(5,0), pady=5)
        
        ttk.Label(schedule_frame, text=":", style='CardText.TLabel').grid(row=2, column=3, sticky='w', padx=(0,0))
        
        self.end_min_cb = ttk.Combobox(schedule_frame, values=self.minutes_list, state="readonly", width=3)
        self.end_min_cb.current(0) # Default 00
        self.end_min_cb.grid(row=2, column=4, padx=(0,10), pady=5)

    def log(self, message):
        """Mengirim pesan log ke antrian utama."""
        self.log_queue.put(f"[Stream {self.panel_id}] {message}")

    def select_folder(self):
        folder_path = filedialog.askdirectory(title="Pilih Folder Video")
        if not folder_path: return

        self.video_folder = folder_path
        try:
            valid_extensions = ('.mp4', '.mkv', '.avi', '.mov', '.flv', '.webm')
            self.video_files = [
                os.path.join(self.video_folder, f) 
                for f in os.listdir(self.video_folder) 
                if f.lower().endswith(valid_extensions)
            ]
            
            if not self.video_files:
                self.folder_label.config(text="Folder dipilih, tapi tidak ada video!")
                self.stream_button.config(state="disabled")
                self.log("ERROR: Folder dipilih, tapi tidak ada file video yang didukung.")
            else:
                self.folder_label.config(text=f"Siap: {len(self.video_files)} video ditemukan.")
                self.stream_button.config(state="normal")
                self.log(f"Folder dipilih: {folder_path} ({len(self.video_files)} video).")
        
        except Exception as e:
            self.folder_label.config(text=f"Error: {e}")
            self.stream_button.config(state="disabled")
            self.log(f"ERROR saat membaca folder: {e}")

    def toggle_streaming(self):
        if self.is_streaming:
            # --- STOP STREAMING ---
            self.log("User meminta manajer stream berhenti...")
            self.is_streaming = False
            self.stream_button.config(text="Menghentikan...", state="disabled")
            # Thread akan mendeteksi self.is_streaming=False dan berhenti sendiri
        else:
            # --- MULAI STREAMING ---
            rtmp_url = self.rtmp_url_entry.get().strip()
            stream_key = self.stream_key_entry.get().strip()
            
            if not rtmp_url or not stream_key:
                messagebox.showerror("Error", "RTMP URL dan Stream Key tidak boleh kosong!")
                return
            if not self.video_files:
                messagebox.showerror("Error", "Pilih folder video terlebih dahulu!")
                return

            self.full_stream_url = f"{rtmp_url.rstrip('/')}/{stream_key}"
            self.is_streaming = True
            
            self.streaming_thread = threading.Thread(target=self.schedule_and_stream_manager, daemon=True)
            self.streaming_thread.start()
            
            self.stream_button.config(text="STOP Manajer Stream", style='Error.TButton')
            self.update_status("Manajer Aktif...", "info") # <-- INI PANGGILANNYA

    def schedule_and_stream_manager(self):
        """
        Manajer utama yang berjalan di thread.
        Loop ini memeriksa jadwal dan mengontrol ffmpeg.
        """
        self.log("Manajer jadwal dimulai.")
        
        while self.is_streaming: # Loop utama, aktif selama user belum klik "STOP"
            try:
                is_schedule_enabled = self.schedule_enabled_var.get()
                is_time_to_stream = self.check_if_time_to_stream()
                is_ffmpeg_running = self.ffmpeg_process is not None and self.ffmpeg_process.poll() is None

                if (not is_schedule_enabled or is_time_to_stream):
                    # --- KONDISI: WAKTUNYA STREAMING (atau jadwal non-aktif) ---
                    
                    if not is_ffmpeg_running:
                        # ffmpeg belum jalan, saatnya memulai video baru
                        self.log("Waktu siaran tiba. Memulai ffmpeg...")
                        
                        video_path = random.choice(self.video_files)
                        video_name = os.path.basename(video_path)
                        
                        self.after(0, self.update_now_playing, video_name) # <-- PANGGILAN
                        self.after(0, self.update_status, "Streaming... (Sinyal OK)", "success") # <-- PANGGILAN
                        self.log(f"Memulai streaming video: {video_name}")

                        command = [
                            self.ffmpeg_path,
                            '-re', '-i', video_path,
                            '-c:v', 'copy',
                            '-c:a', 'aac', '-ar', '44100', '-b:a', '128k',
                            '-maxrate', '3000k', '-bufsize', '6000k',
                            '-f', 'flv',
                            self.full_stream_url
                        ]
                        
                        self.ffmpeg_process = subprocess.Popen(
                            command,
                            stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.STDOUT
                        )
                        
                        self.ffmpeg_process.wait() # Menunggu video ini selesai
                        self.ffmpeg_process = None

                        if self.is_streaming:
                            self.log(f"Video '{video_name}' selesai. Memeriksa video berikutnya.")
                        else:
                            self.log(f"Video '{video_name}' selesai, user menekan stop.")
                    
                else:
                    # --- KONDISI: JADWAL AKTIF, TAPI BUKAN WAKTUNYA STREAMING ---
                    
                    if is_ffmpeg_running:
                        self.log("Waktu siaran berakhir. Menghentikan ffmpeg.")
                        self.stop_ffmpeg_process() # Hentikan ffmpeg baik-baik
                        self.after(0, self.update_status, "Dijadwalkan (Idle)", "warn") # <-- PANGGILAN
                        self.after(0, self.update_now_playing, "N/A") # <-- PANGGILAN
                    
                    self.after(0, self.update_status, "Dijadwalkan (Idle)", "warn") # <-- PANGGILAN
                    
                    for _ in range(30):
                        if not self.is_streaming: break 
                        time.sleep(1)

            except Exception as e:
                self.log(f"FATAL ERROR di Manajer Stream: {e}")
                if self.is_streaming:
                    self.after(0, self.update_status, f"Error: {e}. Mencoba lagi 5d...", "error") # <-- PANGGILAN
                    time.sleep(5)
            
            if not self.is_streaming:
                break 
        
        # --- Loop Selesai (User menekan "STOP") ---
        self.log("Manajer jadwal dihentikan oleh user.")
        if self.ffmpeg_process is not None and self.ffmpeg_process.poll() is None:
            self.log("Menghentikan ffmpeg karena user klik STOP.")
            self.stop_ffmpeg_process()

        self.after(0, self.update_status, "Idle", "warn") # <-- PANGGILAN
        self.after(0, self.update_now_playing, "N/A") # <-- PANGGILAN
        self.after(0, self.stream_button.config, {'text': 'Mulai Manajer Stream', 'style': 'Success.TButton', 'state': 'normal'})

    def check_if_time_to_stream(self):
        """Memeriksa apakah waktu saat ini masuk dalam rentang tanggal-waktu."""
        try:
            start_date = self.start_date_entry.get_date()
            end_date = self.end_date_entry.get_date()
            
            start_hour = int(self.start_hour_cb.get())
            start_min = int(self.start_min_cb.get())
            end_hour = int(self.end_hour_cb.get())
            end_min = int(self.end_min_cb.get())

            start_datetime = datetime.combine(start_date, datetime.min.time()).replace(hour=start_hour, minute=start_min)
            end_datetime = datetime.combine(end_date, datetime.min.time()).replace(hour=end_hour, minute=end_min)
            
            now = datetime.now()

            return start_datetime <= now < end_datetime
            
        except Exception as e:
            self.log(f"Error saat cek jadwal: {e}. Asumsi: jangan streaming.")
            return False

    def stop_ffmpeg_process(self):
        """Menghentikan proses ffmpeg yang sedang berjalan (gracefully)."""
        if self.ffmpeg_process and self.ffmpeg_process.poll() is None:
            self.log("Mengirim sinyal 'q' ke ffmpeg untuk berhenti...")
            try:
                self.ffmpeg_process.communicate(input=b'q', timeout=5) # Beri 5 detik
            except (subprocess.TimeoutExpired, Exception):
                 self.log("Gagal 'graceful shutdown', memaksa kill...")
                 self.ffmpeg_process.kill()
        self.ffmpeg_process = None

    # --- INI FUNGSI YANG HILANG ---
    def update_status(self, text, status_type):
        """Mengupdate label status dengan warna yang sesuai."""
        style_map = {
            "success": "Status.Success.TLabel",
            "error": "Status.Error.TLabel",
            "warn": "Status.Warn.TLabel",
            "info": "Status.Info.TLabel",
        }
        # Cek jika widget masih ada sebelum update
        if self.winfo_exists():
            self.status_label.config(text=text, style=style_map.get(status_type, "Status.Warn.TLabel"))

    def update_now_playing(self, text):
        """Mengupdate label 'Sedang Tayang'."""
        # Cek jika widget masih ada sebelum update
        if self.winfo_exists():
            self.now_playing_label.config(text=f"Sedang Tayang: {text}")
    # --- AKHIR FUNGSI YANG HILANG ---

    def on_delete(self):
        """Dipanggil saat tombol 'X' (hapus) diklik."""
        if self.is_streaming:
            if not messagebox.askyesno("Hapus Stream?", "Manajer stream ini sedang aktif. Apakah Anda yakin ingin menghentikan dan menghapusnya?"):
                return
        
        self.stop_stream_and_thread_force()
        self.log("Panel stream dihapus.")
        self.on_delete_callback(self)
    
    def stop_stream_and_thread_force(self):
        """Menghentikan semua secara paksa (thread & ffmpeg)."""
        self.is_streaming = False # Sinyal untuk thread berhenti
        
        if self.ffmpeg_process and self.ffmpeg_process.poll() is None:
            self.log("Memaksa menghentikan proses ffmpeg.")
            self.ffmpeg_process.kill()
            self.ffmpeg_process = None


class MainApplication(ThemedTk):
    """Jendela utama aplikasi yang menampung semua StreamPanel."""
    
    def __init__(self):
        super().__init__(theme="equilux")
        
        self.title("Multi-Stream Dashboard (Python + FFmpeg)")
        self.geometry("800x700")
        self.configure(bg=BG_COLOR)

        self.ffmpeg_path = ""
        self.log_queue = Queue()
        self.stream_panels = []

        self.setup_styles()
        
        if not self.find_ffmpeg():
            return

        self.create_main_ui()
        self.process_log_queue()
        
        self.log("Aplikasi berhasil dimuat.")
        self.log(f"FFmpeg ditemukan di: {self.ffmpeg_path}")
        
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

    def setup_styles(self):
        """Mendefinisikan semua style custom."""
        style = ttk.Style()
        
        style.configure('.', background=BG_COLOR, foreground=FG_COLOR, fieldbackground=FIELD_BG)
        style.map('.', background=[('active', '#444')])

        style.configure('Card.TFrame', background=FIELD_BG, relief='raised', borderwidth=1)
        
        style.configure('Card.TLabelframe', background=FIELD_BG, foreground=FG_COLOR, borderwidth=1, relief='solid')
        style.configure('Card.TLabelframe.Label', background=FIELD_BG, foreground=FG_COLOR, font=('Helvetica', 9, 'bold'))

        style.configure('CardText.TLabel', background=FIELD_BG, foreground=FG_COLOR)
        style.configure('CardTitle.TLabel', background=FIELD_BG, foreground=FG_COLOR, font=('Helvetica', 12, 'bold'))
        style.configure('Folder.TLabel', background=FIELD_BG, foreground='#00FFFF') # Cyan
        style.configure('NowPlaying.TLabel', background=FIELD_BG, foreground=FG_COLOR, font=('Helvetica', 9, 'italic'))

        style.configure('Card.TCheckbutton', background=FIELD_BG, foreground=FG_COLOR)
        style.map('Card.TCheckbutton',
            background=[('active', FIELD_BG)],
            indicatorcolor=[('selected', SUCCESS_BG), ('!selected', BG_COLOR)],
            indicatorbackground=[('active', FIELD_BG)])

        style.configure('Dark.TEntry', fieldbackground=BG_COLOR, foreground=FG_COLOR, insertcolor=FG_COLOR)

        style.map('TCombobox',
                  fieldbackground=[('readonly', BG_COLOR)],
                  foreground=[('readonly', FG_COLOR)],
                  selectbackground=[('readonly', BG_COLOR)],
                  selectforeground=[('readonly', FG_COLOR)])

        style.configure('Light.TButton', background='#555', foreground=FG_COLOR)
        style.map('Light.TButton', background=[('active', '#666')])
        
        style.configure('Success.TButton', background=SUCCESS_BG, foreground=FG_COLOR, font=('Helvetica', 10, 'bold'))
        style.map('Success.TButton', background=[('active', '#39D961')])
        
        style.configure('Error.TButton', background=ERROR_BG, foreground=FG_COLOR, font=('Helvetica', 10, 'bold'))
        style.map('Error.TButton', background=[('active', '#F05064')])
        
        style.configure('Delete.TButton', background=ERROR_BG, foreground=FG_COLOR, font=('Helvetica', 8, 'bold'))
        style.map('Delete.TButton', background=[('active', '#F05064')])

        style.configure('Status.Success.TLabel', background=SUCCESS_BG, foreground=FG_COLOR, padding=5)
        style.configure('Status.Error.TLabel', background=ERROR_BG, foreground=FG_COLOR, padding=5)
        style.configure('Status.Warn.TLabel', background=WARN_BG, foreground="#000000", padding=5)
        style.configure('Status.Info.TLabel', background=INFO_BG, foreground=FG_COLOR, padding=5)

    def find_ffmpeg(self):
        try:
            self.ffmpeg_path = imageio_ffmpeg.get_ffmpeg_exe()
            return True
        except Exception as e:
            messagebox.showerror("Fatal Error", f"Gagal mendapatkan FFmpeg: {e}\nPastikan Anda terhubung ke internet untuk unduhan pertama kali.")
            self.destroy()
            return False

    def create_main_ui(self):
        top_frame = ttk.Frame(self, style='Card.TFrame')
        top_frame.pack(fill='x', padx=10, pady=10)
        
        add_button = ttk.Button(top_frame, text="[ + ] Tambah Stream Baru", command=self.add_new_stream, style='Success.TButton')
        add_button.pack(fill='x', expand=True, padx=10, pady=10, ipady=10)

        canvas_frame = ttk.Frame(self, style='Card.TFrame')
        canvas_frame.pack(fill='both', expand=True, padx=10, pady=0)
        
        self.canvas = tk.Canvas(canvas_frame, bg=BG_COLOR, highlightthickness=0)
        scrollbar = ttk.Scrollbar(canvas_frame, orient="vertical", command=self.canvas.yview)
        
        self.scrollable_frame = ttk.Frame(self.canvas, style='App.TFrame')
        style = ttk.Style()
        style.configure('App.TFrame', background=BG_COLOR)

        self.scrollable_frame_window = self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        
        self.canvas.configure(yscrollcommand=scrollbar.set)
        
        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        self.scrollable_frame.bind("<Configure>", self.on_frame_configure)
        self.canvas.bind("<Configure>", self.on_canvas_configure)

        log_frame = ttk.Labelframe(self, text="Panel Log Global", style='Card.TLabelframe')
        log_frame.pack(fill='x', expand=False, padx=10, pady=10)
        
        self.log_text = scrolledtext.ScrolledText(log_frame, height=10, state='disabled', bg=BG_COLOR, fg=FG_COLOR, font=("Consolas", 9))
        self.log_text.pack(fill='x', expand=True, padx=5, pady=5)
    
    def on_frame_configure(self, event):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def on_canvas_configure(self, event):
        self.canvas.itemconfig(self.scrollable_frame_window, width=event.width)

    def add_new_stream(self):
        self.log("Membuat panel stream baru...")
        
        panel = StreamPanel(self.scrollable_frame, self.ffmpeg_path, self.log_queue, self.remove_stream)
        panel.pack(fill='x', expand=True, padx=5, pady=5)
        
        self.stream_panels.append(panel)
        
        self.scrollable_frame.update_idletasks()
        self.on_frame_configure(None)
        self.canvas.yview_moveto(1.0)

    def remove_stream(self, panel_to_remove):
        panel_to_remove.pack_forget()
        panel_to_remove.destroy()
        
        if panel_to_remove in self.stream_panels:
            self.stream_panels.remove(panel_to_remove)
            
        self.log(f"Panel Stream {panel_to_remove.panel_id} telah dihapus.")
        
        self.scrollable_frame.update_idletasks()
        self.on_frame_configure(None)

    def process_log_queue(self):
        """Memeriksa antrian log dan menampilkannya di UI."""
        try:
            while not self.log_queue.empty():
                message = self.log_queue.get_nowait()
                
                self.log_text.config(state='normal')
                self.log_text.insert(tk.END, f"[{time.strftime('%H:%M:%S')}] {message}\n")
                self.log_text.config(state='disabled')
                self.log_text.see(tk.END) # Auto-scroll
        
        except Exception as e:
            print(f"Error di log queue: {e}")
            
        self.after(100, self.process_log_queue)

    def log(self, message):
        """Pesan log dari MainApp itu sendiri."""
        self.log_queue.put(f"[SYSTEM] {message}")

    def on_closing(self):
        """Dipanggil saat user menutup jendela utama."""
        active_streams = sum(1 for p in self.stream_panels if p.is_streaming)
        
        if active_streams > 0:
            if not messagebox.askyesno("Tutup Aplikasi?", f"{active_streams} manajer stream sedang aktif. Apakah Anda yakin ingin menghentikan semua dan keluar?"):
                return
        
        self.log("Aplikasi ditutup. Menghentikan semua stream...")
        
        for panel in self.stream_panels:
            panel.stop_stream_and_thread_force()
            
        self.destroy()

# --- Bagian Utama untuk Menjalankan Aplikasi ---
if __name__ == "__main__":
    app = MainApplication()
    app.mainloop()