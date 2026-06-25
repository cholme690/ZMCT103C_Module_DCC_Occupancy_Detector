# 8-Channel DCC Current Transformer Occupancy Detector

A high-performance, low-cost, 8-channel Digital Command Control (DCC) layout occupancy detector built for model railroads. It utilizes an **Arduino Nano (ATmega328P)** and standard **ZMCT103C Current Transformer (CT)** modules to perform real-time waveform analysis.

Features include non-volatile EEPROM storage, an interactive real-time Tkinter diagnostic plotter, an automatic log analyzer, and an intelligent software noise filter that guarantees zero false triggers on empty tracks while maintaining high sensitivity.

---

## 1. How It Works

### The Hardware Principles
* **Current Sensing:** Instead of using standard diode-drop detectors that cut track voltage, this design uses **ZMCT103C Current Transformers**. Your DCC track feeder wire passes through the sensor's core, acting as the primary winding. The secondary winding converts current flow on the track into a tiny AC signal.
* **Amplification:** The CT module contains an LM358 op-amp. The second stage of the op-amp is configured to amplify the AC current waveform.
* **Motherboard Pull-Up SIP Network:** To allow slots to be hot-swappable/unconnected without introducing floating analog pin jitter:
  * Connect an **8-resistor SIP network (10k to 47k)** with its common pin tied to **5V** on the motherboard.
  * When a CT module is unplugged, the pull-up holds the pin steady at 5V. 
  * When plugged in, the op-amp's low output impedance ($\le 1\,\Omega$) easily overpowers the pull-up with zero signal loss.

### The Software Principles
* **High-Speed Sampling:** Standard Arduino ADC sampling runs at ~9.6kHz, which is too slow and causes aliasing on 5–10kHz DCC track signals. This sketch speeds up the ADC prescaler to 32, achieving a **~38kHz sampling rate**.
* **Self-Centering Block Math:** Heavy motor transients charge the CT coupling capacitors and cause baseline DC drift. The sketch calculates the average of *each individual 250-sample block* and subtracts it, making the signal entirely immune to baseline DC drift.
* **Exponential Moving Average (EMA):** Telemetry data packet preambles from command stations generate natural high-frequency noise spikes. An EMA filter ($\alpha = 0.25$) is applied to smooth this noise.
* **Asymmetric Accumulator & Schmitt Latching:** Rather than triggering instantly on transient spikes, the code uses a software integrator:
  * When a channel's deviation exceeds the threshold, the accumulator increments by `+3` (latching ON at `15`, requiring $\approx 500\text{ ms}$).
  * When vacant, it decrements by `-1` (releasing to `0` at `1.5` seconds).
  * This merges rail dropout flickers caused by dirty wheels/track while remaining immune to isolated noise spikes.
* **Frozen Baseline Drift (ABT):** Automatic Baseline Tracking (ABT) drifts the baseline to account for thermal shifts, but is **frozen** during power-on settle delay and when the deviation exceeds the noise threshold, preventing baseline corruption.

---

## 2. Hardware Connections

| Arduino Nano Pin | Connection | Function |
| :--- | :--- | :--- |
| **`A0` – `A7`** | CT Module Outputs | Analog inputs for Channels 0 to 7 |
| **`D2` – `D9`** | Transistor Gate Drives | Active HIGH digital outputs for Channels 0 to 7 |
| **`D12`** | Tactile Button (to GND) | Calibration Button (Press and hold 2 seconds) |
| **`D13`** | Onboard LED | Status indicator (lights solid during calibration) |
| **`5V` / `GND`** | Motherboard Rails | Powers the Nano and the 8 CT modules |

---

## 2.5 Hardware Modifications

* The ZMCT103C Modules include a band pass filter which makes them useless for block occupancy detection unless they are modified. 
* C5 is included in the feedback circuit for IC1B and creates a low pass filter. DCC frequencies are attenuated by around 16dB which is not good for our purposes.
* C5 needs to be removed before detection becomes possible. Simply take a pair of side cutters and carefully chop it in half or, if you have the equipment, remove it properly.
* A 100pF capacitor may be put in its place if ringing occurs.

---

## 2.6 Alternative Passive Diode-Clipped Sensor

For a simpler, more cost-effective build (especially if you have raw ZMCT103C current transformers without driver boards), you can construct a passive, diode-clipped sensor circuit.

### Circuit Schematic
The schematic diagram for this alternative sensor is located in the repository at [Docs/Alternate-possily better sensor.png](file:///z:/Documents/Arduino/CT_Occupancy/Docs/Alternate-possily%20better%20sensor.png).

### Design Principles:
* **No Active Amplification:** Bypasses the LM358 op-amp entirely, relying on the raw secondary output of the ZMCT103C transformer.
* **Anti-Parallel Diodes:** Two standard signal diodes (e.g., 1N4148) are mounted anti-parallel across the secondary terminals of the current transformer. This clamps the maximum voltage swing to $\approx \pm 0.7\text{ V}$, protecting the Arduino ADC pins and acting as a non-linear threshold switch.
* **DC Biasing (2.5V Offset):** One terminal of the secondary is biased to 2.5V using a voltage divider consisting of two $10\text{ k}\Omega$ resistors connected between **5V** and **GND**. This offsets the AC waveform so it sits centered at 2.5V, allowing the 0–5V Arduino ADC to read both halves of the DCC current cycle.
* **Direct Input:** The other secondary terminal is connected directly to the analog input channel (e.g. `A2` for Channel 2).
* **Damping Background Noise:** Adding a small capacitor accross the output of the CT may help when background noise or track capacitance is really high. Values in the order of 12 to 100 pF may be considered.


### Characteristics & Comparison:
* **Exceptional Signal-to-Noise Ratio (SNR):** Because there is no active amplifier to boost high-frequency background noise, the idle noise floor is extremely quiet (typical `Current Area` of $\approx 400$). Under load, the signal quickly sweeps the full $\pm 0.7\text{ V}$ clamped diode limit, resulting in a large signal area of $\approx 1850$ ($4.6\times$ signal-to-noise ratio).
* **Sharp Threshold Switching:** It behaves as a highly sensitive switch, responding reliably to tiny currents (such as $10\text{ k}\Omega$ wheelsets) while preventing ADC saturation during high current draws.

---


## 3. Calibration & Tuning Guide

The real-time plotter is designed to act as a **real-time diagnostic oscilloscope** for tuning the physical trim pots on the CT modules.

### Tuning Procedure:Only for Amplified Modules
1. **Initial Hardware Setup:**
   * Thread **4 turns** of the DCC track feeder wire through the CT module hole. Looping the wire 4 times increases the signal amplitude, making sensitivity adjustments much easier.
   * Turn the trim pot ($R_{12}$) on the CT module up for high gain (all the way counter clockwise).
2. **First Boot (Auto-Calibration):**
   * Ensure all tracks are vacant.
   * Turn on track power.
   * Power on the Nano. If no baseline is stored yet, the onboard LED (Pin 13) will light up solid, calibrate, and write the empty-track baselines to EEPROM (blinking 5 times on completion).
3. **Trim Pot Tuning:**
   * Launch `plotter.py` and set it to watch the channel you are tuning.
   * If the yellow dashed line (`Count` trace) is bouncing above halfway or staying at `20` on empty track, it means the hardware gain is too high for the background noise.
   * Turn the module's trim pot **down** until the yellow trace drops to a solid `0`.
   * You will notice that the red deviation trace has now dropped below the virtual zero baseline and is slowly creeping back towards it. Wait until it stop rising and then hold the button to force another calibration.
   * Check the count trace again and turn the trim pot down further if count is still bouncing too much or turn it back up if count is a solid zero and the 10 k resitor test fails.
   * Continue the cycle of adjusting the trimmer and recalibrating until the desired sensitivity is acheived.
   **The 10k Resistor Test:**
   * Place a $10\text{ k}\Omega$ resistor on the track. 
     * If the yellow trace rises to a solid `20`, the channel is perfectly tuned.
     * If the yellow trace bounces down from `20`, turn the gain slightly **up** until it remains stable at `20` when occupied, but drops to a solid `0` when empty.
4. **Subsequent Boots:**
   * On future boots, the Nano skips calibration, loading directly from EEPROM. It is instantly ready to report occupancy, even if a train was parked on the block when power was turned on.

---

## 4. Software Tools

### Diagnostic Plotter (`plotter.py`)
Provides real-time Tkinter graphing of selected channels and logs all 8 channels to a timestamped CSV.
* **Dependencies:** `pyserial`, `tkinter`
* **Run:**
  ```powershell
  python plotter.py
  ```
* Use the **Plot Channel** dropdown at the top to focus the graph on a specific track block.

### Log Analyzer (`analyze_occupancy.py`)
Processes diagnostic CSV logs, groups data by channel, and reconstructs the Schmitt latching state machine to report the exact start, end, and duration of every occupancy event.
* **Run:**
  ```powershell
  python analyze_occupancy.py
  ```
* Enter the number matching the log file you wish to summarize.

---

## 5. License

This project is licensed under the **GNU General Public License v3.0 (GPL-3.0)**. See the [LICENSE](LICENSE) file for the full text.
