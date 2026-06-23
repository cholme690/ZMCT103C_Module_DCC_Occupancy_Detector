# DCC Multi-Channel Diagnostic Plotter
# Copyright (C) 2026 Chris
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

import tkinter as tk
import serial
import threading
import queue
import time
import re

class SerialPlotter:
    def __init__(self, root, port='COM12', baud=115200):
        self.root = root
        self.root.title("DCC Occupancy Detector - Real-Time Waveform Area Plotter")
        self.root.configure(bg="#121212")
        
        self.port = port
        self.baud = baud
        
        # Data storage for plotting (sliding window of 250 points)
        self.max_points = 250
        self.area_data = []
        self.dev_data = []
        self.count_data = []
        
        self.running = True
        self.paused = False
        self.queue = queue.Queue()
        
        # Setup Logging File
        self.log_filename = f"occupancy_log_{int(time.time())}.csv"
        try:
            self.log_file = open(self.log_filename, "w", encoding="utf-8")
            self.log_file.write("Timestamp,Channel,Current Area,Deviation,Count\n")
            self.log_file.flush()
            self.logging_enabled = True
        except Exception as e:
            print(f"Failed to initialize log file: {e}")
            self.logging_enabled = False
            self.log_filename = "Logging Failed"
            
        # Setup UI
        self.setup_ui()
        
        # Start Serial Reader Thread
        self.serial_thread = threading.Thread(target=self.read_serial, daemon=True)
        self.serial_thread.start()
        
        # Start GUI Update Loop
        self.update_gui()
        
    def setup_ui(self):
        # Frame for controls
        control_frame = tk.Frame(self.root, bg="#1a1a1a", height=50)
        control_frame.pack(fill=tk.X, padx=10, pady=5)
        
        self.port_label = tk.Label(
            control_frame, 
            text=f"Port: {self.port} ({self.baud} baud)", 
            fg="#00ff66", 
            bg="#1a1a1a",
            font=("Consolas", 11, "bold")
        )
        self.port_label.pack(side=tk.LEFT, padx=10, pady=10)
        
        # Pause/Resume Button
        self.btn_pause = tk.Button(
            control_frame,
            text="Pause Plotter",
            command=self.toggle_pause,
            bg="#333333",
            fg="white",
            activebackground="#555555",
            activeforeground="white",
            relief=tk.FLAT,
            font=("Arial", 9, "bold"),
            padx=10
        )
        self.btn_pause.pack(side=tk.LEFT, padx=10)
        
        # Channel Selector Dropdown
        self.channel_var = tk.StringVar(self.root)
        self.channel_var.set("CH 0")  # Default selected channel
        
        channel_label = tk.Label(
            control_frame,
            text="Plot Channel:",
            fg="white",
            bg="#1a1a1a",
            font=("Arial", 9, "bold")
        )
        channel_label.pack(side=tk.LEFT, padx=(20, 2))
        
        channel_options = [f"CH {i}" for i in range(8)]
        self.channel_menu = tk.OptionMenu(
            control_frame,
            self.channel_var,
            *channel_options,
            command=self.on_channel_change
        )
        self.channel_menu.config(
            bg="#333333",
            fg="white",
            activebackground="#555555",
            activeforeground="white",
            relief=tk.FLAT,
            font=("Arial", 9, "bold"),
            highlightthickness=0
        )
        self.channel_menu["menu"].config(
            bg="#333333",
            fg="white",
            activebackground="#555555",
            activeforeground="white"
        )
        self.channel_menu.pack(side=tk.LEFT, padx=5)
        
        # Logging Label
        self.log_label = tk.Label(
            control_frame,
            text=f"Log: {self.log_filename}",
            fg="#ffaa00",
            bg="#1a1a1a",
            font=("Consolas", 10)
        )
        self.log_label.pack(side=tk.LEFT, padx=20)
        
        # Info labels
        self.info_label = tk.Label(
            control_frame, 
            text="Initializing serial interface...", 
            fg="#ffffff", 
            bg="#1a1a1a",
            font=("Consolas", 11)
        )
        self.info_label.pack(side=tk.RIGHT, padx=15)
        
        # Main layout frame to split Canvas and Console side-by-side
        main_layout = tk.Frame(self.root, bg="#121212")
        main_layout.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        
        # Canvas for drawing the plot (on the left)
        self.canvas_width = 650
        self.canvas_height = 450
        self.canvas = tk.Canvas(
            main_layout, 
            width=self.canvas_width, 
            height=self.canvas_height, 
            bg="#0d0d0d", 
            highlightthickness=1,
            highlightbackground="#2d2d2d"
        )
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10), pady=5)
        
        # Console output container (on the right)
        console_frame = tk.Frame(main_layout, bg="#121212")
        console_frame.pack(side=tk.RIGHT, fill=tk.Y, pady=5)
        
        console_title = tk.Label(
            console_frame, 
            text="RAW SERIAL MONITOR", 
            fg="#888888", 
            bg="#121212", 
            font=("Consolas", 9, "bold")
        )
        console_title.pack(anchor=tk.W, pady=(0, 2))
        
        # Scrolling text box
        self.console = tk.Text(
            console_frame,
            width=45,
            height=25,
            bg="#080808",
            fg="#00ff66",
            insertbackground="white",
            relief=tk.FLAT,
            font=("Consolas", 9)
        )
        self.console.pack(fill=tk.Y, expand=True)
        
        # Add scrollbar to console
        scrollbar = tk.Scrollbar(self.console)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.console.config(yscrollcommand=scrollbar.set)
        scrollbar.config(command=self.console.yview)
        
    def toggle_pause(self):
        self.paused = not self.paused
        if self.paused:
            self.btn_pause.config(text="Resume Plotter", bg="#00aa33")
        else:
            self.btn_pause.config(text="Pause Plotter", bg="#333333")

    def on_channel_change(self, value):
        self.area_data.clear()
        self.dev_data.clear()
        self.count_data.clear()
        self.canvas.delete("all")

    def read_serial(self):
        while self.running:
            try:
                ser = serial.Serial()
                ser.port = self.port
                ser.baudrate = self.baud
                ser.timeout = 1
                ser.dsrdtr = False
                ser.rtscts = False
                ser.open()
                ser.dtr = False
                ser.rts = False
                ser.reset_input_buffer()
                self.queue.put(f"CONNECTED: Connected to {self.port}")
                
                while self.running:
                    if ser.in_waiting:
                        line = ser.readline().decode('utf-8', errors='ignore').strip()
                        if line:
                            self.queue.put(line)
                    else:
                        time.sleep(0.005)
            except Exception as e:
                self.queue.put(f"ERROR: Cannot open {self.port}. Is the Arduino Serial Monitor open in VS Code? Retrying in 2s...")
                time.sleep(2.0)

    def update_gui(self):
        while not self.queue.empty():
            line = self.queue.get()
            
            # Print raw line to GUI console
            self.console.insert(tk.END, line + "\n")
            self.console.see(tk.END)  # scroll to bottom
            
            # Limit console text backlog size to 150 lines
            console_lines = int(self.console.index('end-1c').split('.')[0])
            if console_lines > 150:
                self.console.delete('1.0', f"{console_lines - 150}.0")
            
            if line.startswith("ERROR:"):
                self.port_label.config(text="Port Error", fg="#ff3333")
                self.info_label.config(text=line[7:], fg="#ff3333")
                continue
            elif line.startswith("CONNECTED:"):
                self.port_label.config(text=f"Port: {self.port} ({self.baud} baud)", fg="#00ff66")
                self.info_label.config(text="Receiving data...", fg="#ffffff")
                continue
                
            if self.paused:
                continue
                
            # Parse Arduino output line: "CH <num> | Current Area: <val> | Deviation: <val> | Power: ... | Count: <val> | Occupied: <val>"
            match = re.search(r"CH\s*(\d+)\s*\|\s*Current Area:\s*(\d+)\s*\|\s*Deviation:\s*(-?\d+).*?Count:\s*(\d+).*?Occupied:\s*(\w+)", line)
            if match:
                ch_num = int(match.group(1))
                area = int(match.group(2))
                dev = int(match.group(3))
                count = int(match.group(4))
                occupied_str = match.group(5)
                
                # Log to CSV file (all channels logged)
                if self.logging_enabled:
                    timestamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
                    t_frac = f"{time.time() % 1:.3f}"[1:]
                    self.log_file.write(f"{timestamp}{t_frac},CH {ch_num},{area},{dev},{count}\n")
                    self.log_file.flush()
                
                # Only buffer and plot if this matches the currently selected channel
                selected_ch = f"CH {ch_num}"
                if self.channel_var.get() == selected_ch:
                    self.area_data.append(area)
                    self.dev_data.append(dev)
                    self.count_data.append(count)
                    
                    if len(self.area_data) > self.max_points:
                        self.area_data.pop(0)
                        self.dev_data.pop(0)
                        self.count_data.pop(0)
                        
                    self.info_label.config(
                        text=f"{selected_ch} - Area: {area} | Dev: {dev} | Count: {count} | Occupied: {occupied_str}", 
                        fg="#ffffff"
                    )
                    self.draw_plot()
                
        # Schedule next GUI update
        self.root.after(15, self.update_gui)

    def draw_plot(self):
        self.canvas.delete("all")
        if not self.area_data:
            return
            
        # Draw horizontal grid lines
        for y_grid in range(50, self.canvas_height, 50):
            self.canvas.create_line(0, y_grid, self.canvas_width, y_grid, fill="#1c1c1c", dash=(2, 4))
            
        # Compute min/max for dynamic scaling of Area & Deviation
        all_vals = self.area_data + self.dev_data
        min_val = min(all_vals)
        max_val = max(all_vals)
        val_range = max_val - min_val
        if val_range == 0:
            val_range = 1
            
        # Add 15% padding top and bottom for visual breathing room
        padding = val_range * 0.15
        min_val -= padding
        max_val += padding
        val_range = max_val - min_val
        
        # Draw a dotted reference zero line if it falls within the current range
        if min_val <= 0 <= max_val:
            zero_y = self.canvas_height - int(((0 - min_val) / val_range) * self.canvas_height)
            self.canvas.create_line(0, zero_y, self.canvas_width, zero_y, fill="#444444", dash=(4, 4))
            self.canvas.create_text(12, zero_y - 10, text="Virtual Zero Bias (Calibration Baseline)", fill="#888888", anchor=tk.W, font=("Consolas", 8))

        # Plot Area line (Cyan) and Deviation line (Coral)
        self.plot_line(self.area_data, min_val, val_range, "#00d2ff", "Current Area")
        self.plot_line(self.dev_data, min_val, val_range, "#ff4b4b", "Deviation")
        
        # Plot Count line on secondary Y-axis (Dotted Yellow)
        self.plot_count_line(self.count_data, "#ffff00", "Debounce Count")
        
        # Draw Y-axis labels (min/max values) on the left side
        self.canvas.create_text(10, 20, text=f"Max Value: {int(max_val)}", fill="#aaaaaa", anchor=tk.W, font=("Consolas", 9))
        self.canvas.create_text(10, self.canvas_height - 20, text=f"Min Value: {int(min_val)}", fill="#aaaaaa", anchor=tk.W, font=("Consolas", 9))
        
        # Draw secondary Y-axis labels for Count (0 to 20) on the right side
        self.canvas.create_text(self.canvas_width - 10, 20, text="Count 20", fill="#ffff00", anchor=tk.E, font=("Consolas", 9, "bold"))
        self.canvas.create_text(self.canvas_width - 10, self.canvas_height - 20, text="Count 0", fill="#ffff00", anchor=tk.E, font=("Consolas", 9, "bold"))

    def plot_line(self, data, min_val, val_range, color, label):
        n = len(data)
        if n < 2:
            return
            
        x_step = (self.canvas_width - 30) / (self.max_points - 1)
        points = []
        for i, val in enumerate(data):
            start_offset = self.max_points - n
            x = (i + start_offset) * x_step + 10
            y = self.canvas_height - int(((val - min_val) / val_range) * self.canvas_height)
            points.extend([x, y])
            
        self.canvas.create_line(points, fill=color, width=2, smooth=True)
        
        # Draw legend label
        legend_x = self.canvas_width - 180
        legend_y = 25 if label == "Current Area" else 50
        self.canvas.create_rectangle(legend_x - 15, legend_y - 5, legend_x - 5, legend_y + 5, fill=color, outline="")
        self.canvas.create_text(legend_x, legend_y, text=label, fill="#cccccc", anchor=tk.W, font=("Arial", 9, "bold"))

    def plot_count_line(self, data, color, label):
        n = len(data)
        if n < 2:
            return
            
        x_step = (self.canvas_width - 30) / (self.max_points - 1)
        points = []
        for i, val in enumerate(data):
            start_offset = self.max_points - n
            x = (i + start_offset) * x_step + 10
            # Map val (0 to 20) to canvas height with 20px margins top and bottom
            y = (self.canvas_height - 20) - int((val / 20.0) * (self.canvas_height - 40))
            points.extend([x, y])
            
        self.canvas.create_line(points, fill=color, width=2, dash=(3, 3))
        
        # Draw legend label
        legend_x = self.canvas_width - 180
        legend_y = 75
        self.canvas.create_rectangle(legend_x - 15, legend_y - 5, legend_x - 5, legend_y + 5, fill=color, outline="")
        self.canvas.create_text(legend_x, legend_y, text=label, fill="#cccccc", anchor=tk.W, font=("Arial", 9, "bold"))

    def close(self):
        self.running = False
        if hasattr(self, 'log_file') and self.log_file:
            try:
                self.log_file.close()
            except:
                pass
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app = SerialPlotter(root)
    root.protocol("WM_DELETE_WINDOW", app.close)
    root.mainloop()
