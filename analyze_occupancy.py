# DCC Multi-Channel Log Analyzer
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

import os
import glob
import csv
from datetime import datetime

def list_log_files():
    # Search in the script's directory
    script_dir = os.path.dirname(os.path.abspath(__file__))
    pattern = os.path.join(script_dir, "occupancy_log_*.csv")
    files = sorted(glob.glob(pattern), key=os.path.getmtime)
    
    # Also search in the current working directory if different
    cwd_pattern = os.path.join(os.getcwd(), "occupancy_log_*.csv")
    for f in glob.glob(cwd_pattern):
        f_abs = os.path.abspath(f)
        if f_abs not in [os.path.abspath(x) for x in files]:
            files.append(f_abs)
            
    # Sort again by modification time (newest last)
    files = sorted(list(set(files)), key=os.path.getmtime)
    return files

def analyze_file(filepath):
    print(f"\n==================================================")
    print(f"Analyzing: {os.path.basename(filepath)}")
    print(f"Full Path: {filepath}")
    print(f"Size: {os.path.getsize(filepath):,} bytes")
    print(f"==================================================")
    
    rows = []
    has_channel = False
    
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            headers = reader.fieldnames if reader.fieldnames else []
            if 'Channel' in headers:
                has_channel = True
            
            for idx, r in enumerate(reader, 2):
                rows.append((idx, r))
    except Exception as e:
        print(f"Error reading file: {e}")
        return

    if not rows:
        print("Log file is empty.")
        return

    # Group data by channel
    channel_data = {}
    if has_channel:
        for idx, r in rows:
            ch = r['Channel']
            if ch not in channel_data:
                channel_data[ch] = []
            channel_data[ch].append((idx, r))
    else:
        # Legacy single-channel log
        channel_data['CH 0'] = rows

    # Sort channels by name
    for ch in sorted(channel_data.keys()):
        print(f"\n>>> Channel: {ch} <<<")
        ch_rows = channel_data[ch]
        
        is_occupied = False
        occupied_periods = []
        start_time = None
        start_row = None
        
        for idx, r in ch_rows:
            try:
                count = int(r['Count'])
                timestamp = r['Timestamp']
            except (KeyError, ValueError):
                continue
            
            # Reconstruct raw accumulator (0 to 15) from Count (0 to 20)
            acc = round((count * 15) / 20)
            
            if acc >= 15:
                if not is_occupied:
                    is_occupied = True
                    start_time = timestamp
                    start_row = idx
            elif acc == 0:
                if is_occupied:
                    is_occupied = False
                    occupied_periods.append((start_row, idx, start_time, timestamp))
                    
        # Handle case where block is still occupied at the end of the log
        if is_occupied:
            occupied_periods.append((start_row, ch_rows[-1][0], start_time, ch_rows[-1][1]['Timestamp']))

        print(f"  Total Data Points: {len(ch_rows)}")
        if not occupied_periods:
            print("  [CLEAN] No occupancy events detected.")
        else:
            print(f"  Detected {len(occupied_periods)} occupancy event(s):")
            for num, (s_row, e_row, s_time, e_time) in enumerate(occupied_periods, 1):
                duration_str = ""
                try:
                    # Parse timestamps to find exact duration
                    t1 = datetime.strptime(s_time.split('.')[0], "%Y-%m-%d %H:%M:%S")
                    t2 = datetime.strptime(e_time.split('.')[0], "%Y-%m-%d %H:%M:%S")
                    diff = (t2 - t1).total_seconds()
                    duration_str = f" ({diff:.1f} seconds)"
                except Exception:
                    # Fallback to row counts (100ms per row)
                    diff = (e_row - s_row) * 0.1
                    duration_str = f" (~{diff:.1f} seconds)"
                
                print(f"    Event {num}: Rows {s_row} -> {e_row} | {s_time} to {e_time}{duration_str}")

def main():
    print("DCC Occupancy Log Analyzer")
    print("--------------------------")
    
    files = list_log_files()
    if not files:
        print("No occupancy log files found (occupancy_log_*.csv) in this directory.")
        return
        
    print("Available log files (newest last):")
    for i, f in enumerate(files, 1):
        mtime = datetime.fromtimestamp(os.path.getmtime(f)).strftime('%Y-%m-%d %H:%M:%S')
        print(f"  [{i}] {os.path.basename(f)}  (Modified: {mtime}, Size: {os.path.getsize(f)} bytes)")
        
    while True:
        try:
            choice = input(f"\nSelect a file number (1-{len(files)}) or 'q' to quit: ").strip()
            if choice.lower() == 'q':
                break
            num = int(choice)
            if 1 <= num <= len(files):
                analyze_file(files[num - 1])
            else:
                print(f"Please enter a number between 1 and {len(files)}.")
        except ValueError:
            print("Invalid input. Please enter a number or 'q'.")

if __name__ == "__main__":
    main()
