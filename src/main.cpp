// DCC Multi-Channel Occupancy Detection (8 Channels)
// Copyright (C) 2026 Chris
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.

#include <Arduino.h>
#include <EEPROM.h>

const int NUM_CHANNELS = 8;

// Pin Definitions
const int CT_PINS[NUM_CHANNELS] = {A0, A1, A2, A3, A4, A5, A6, A7};
const int OUT_PINS[NUM_CHANNELS] = {2, 3, 4, 5, 6, 7, 8, 9};
const int CAL_BUTTON_PIN = 12;
const int STATUS_LED_PIN = 13;

// Thresholds & Constants
const int SAMPLES = 250;               // Number of samples to collect per window (~6.5ms at 38kHz)
const int NOISE_THRESHOLD = 100;       // Deviation above baseline to trigger accumulator charging
const int POWER_ON_THRESHOLD = 1500;   // Threshold to detect active DCC track power
const int EEPROM_MAGIC_ADDR = 0;       // Address for the EEPROM calibration check byte
const byte EEPROM_MAGIC_VAL = 0xAA;    // Magic signature value indicating calibration exists
const int EEPROM_BASELINES_ADDR = 4;   // Start address for baseline float array storage

// System States per channel
float baselineAreas[NUM_CHANNELS];
float smoothedAreas[NUM_CHANNELS];
int occupancyAccumulators[NUM_CHANNELS];
bool isOccupiedStates[NUM_CHANNELS];
bool wasPowerOnStates[NUM_CHANNELS];
unsigned long powerOnSettleTimers[NUM_CHANNELS];

int rawSamples[SAMPLES];
int buttonPressedCycles = 0;           // Polling counter to detect 2-second hold

// Function Prototypes
void calibrateAll();
long measureArea(int pin);
void loadBaselines();
void saveBaselines();

void setup() {
  Serial.begin(115200);
  
  // Configure Output pins
  for (int ch = 0; ch < NUM_CHANNELS; ch++) {
    pinMode(OUT_PINS[ch], OUTPUT);
    digitalWrite(OUT_PINS[ch], LOW);
    
    // Initialize state arrays
    smoothedAreas[ch] = -1.0;
    occupancyAccumulators[ch] = 0;
    isOccupiedStates[ch] = false;
    wasPowerOnStates[ch] = false;
    powerOnSettleTimers[ch] = 0;
  }
  
  // Configure Calibration button and Status LED
  pinMode(CAL_BUTTON_PIN, INPUT_PULLUP);
  pinMode(STATUS_LED_PIN, OUTPUT);
  digitalWrite(STATUS_LED_PIN, LOW);
  
  // Speed up ADC: Set ADC Prescaler to 32 (ADPS2=1, ADPS1=0, ADPS0=1)
  ADCSRA &= ~(1 << ADPS1);                // Clear ADPS1
  ADCSRA |= (1 << ADPS2) | (1 << ADPS0);  // Set ADPS2 and ADPS0
  
  // Check if board has been calibrated previously
  byte magic = EEPROM.read(EEPROM_MAGIC_ADDR);
  if (magic == EEPROM_MAGIC_VAL) {
    Serial.println("Loading calibrated baselines from EEPROM...");
    loadBaselines();
  } else {
    Serial.println("No calibration found in EEPROM. Starting auto-calibration...");
    calibrateAll();
  }
  
  Serial.println("System initialized. 8 Channels Active.");
}

void loadBaselines() {
  for (int ch = 0; ch < NUM_CHANNELS; ch++) {
    int addr = EEPROM_BASELINES_ADDR + (ch * sizeof(float));
    EEPROM.get(addr, baselineAreas[ch]);
    Serial.print("  CH ");
    Serial.print(ch);
    Serial.print(" Baseline: ");
    Serial.println(baselineAreas[ch]);
  }
}

void saveBaselines() {
  for (int ch = 0; ch < NUM_CHANNELS; ch++) {
    int addr = EEPROM_BASELINES_ADDR + (ch * sizeof(float));
    EEPROM.put(addr, baselineAreas[ch]);
  }
  EEPROM.update(EEPROM_MAGIC_ADDR, EEPROM_MAGIC_VAL);
  Serial.println("Baselines saved to EEPROM.");
}

void calibrateAll() {
  Serial.println("Calibrating all 8 channels...");
  digitalWrite(STATUS_LED_PIN, HIGH); // Light up LED to indicate active calibration
  
  // Let the user know to keep tracks clear
  delay(1000); 
  
  const int calibrationCycles = 30;
  
  // Initialize baseline totals
  float totals[NUM_CHANNELS];
  for (int ch = 0; ch < NUM_CHANNELS; ch++) {
    totals[ch] = 0;
  }
  
  // Accumulate average areas
  for (int cycle = 0; cycle < calibrationCycles; cycle++) {
    for (int ch = 0; ch < NUM_CHANNELS; ch++) {
      totals[ch] += measureArea(CT_PINS[ch]);
      delay(5);
    }
  }
  
  // Calculate average baselines
  for (int ch = 0; ch < NUM_CHANNELS; ch++) {
    baselineAreas[ch] = totals[ch] / calibrationCycles;
    smoothedAreas[ch] = baselineAreas[ch]; // Seed EMA
    Serial.print("  CH ");
    Serial.print(ch);
    Serial.print(" Calibrated Baseline: ");
    Serial.println(baselineAreas[ch]);
  }
  
  saveBaselines();
  
  // Blink status LED to signal completion
  for (int i = 0; i < 5; i++) {
    digitalWrite(STATUS_LED_PIN, LOW);
    delay(100);
    digitalWrite(STATUS_LED_PIN, HIGH);
    delay(100);
  }
  digitalWrite(STATUS_LED_PIN, LOW);
  Serial.println("Calibration complete!");
}

// Measures absolute area between current and block average
// Includes a dummy read to avoid channel crosstalk when switching multiplexer input pins
long measureArea(int pin) {
  // Perform a dummy read to discharge/charge the ADC sample-and-hold capacitor
  analogRead(pin);
  
  // Capture samples as fast as possible in a tight loop
  noInterrupts();
  for (int i = 0; i < SAMPLES; i++) {
    rawSamples[i] = analogRead(pin);
  }
  interrupts();
  
  // Calculate the DC average of this specific block of samples
  long sum = 0;
  for (int i = 0; i < SAMPLES; i++) {
    sum += rawSamples[i];
  }
  int blockAverage = sum / SAMPLES;
  
  // Sum absolute deviations from block average to completely ignore DC offset drift
  long areaSum = 0;
  for (int i = 0; i < SAMPLES; i++) {
    areaSum += abs(rawSamples[i] - blockAverage);
  }
  return areaSum;
}

void loop() {
  // Poll Calibration Button (D12, active LOW)
  if (digitalRead(CAL_BUTTON_PIN) == LOW) {
    buttonPressedCycles++;
    if (buttonPressedCycles >= 20) { // 20 * 100ms cycle target = 2.0 seconds hold
      calibrateAll();
      buttonPressedCycles = 0;
    }
  } else {
    buttonPressedCycles = 0;
  }
  
  // Process all 8 channels
  for (int ch = 0; ch < NUM_CHANNELS; ch++) {
    long currentArea = measureArea(CT_PINS[ch]);
    bool isPowerOn = (currentArea >= POWER_ON_THRESHOLD);
    
    // Detect Power-Off Transition (DCC power lost)
    if (!isPowerOn && wasPowerOnStates[ch]) {
      wasPowerOnStates[ch] = false;
      isOccupiedStates[ch] = false;
      smoothedAreas[ch] = -1.0;
      occupancyAccumulators[ch] = 0;
    }
    
    // Detect Power-On Transition (DCC power turned on)
    if (isPowerOn && !wasPowerOnStates[ch]) {
      wasPowerOnStates[ch] = true;
      smoothedAreas[ch] = currentArea; // seed EMA
      powerOnSettleTimers[ch] = millis(); // start settle delay
    }
    
    long deviation = 0;
    
    if (isPowerOn) {
      // Apply Exponential Moving Average
      if (smoothedAreas[ch] < 0) {
        smoothedAreas[ch] = currentArea;
      } else {
        smoothedAreas[ch] = (smoothedAreas[ch] * (1.0 - 0.25)) + (currentArea * 0.25);
      }
      
      deviation = (long)(smoothedAreas[ch] - baselineAreas[ch]);
      
      // Run occupancy state machine only if power-on settling timer has passed (1.5 seconds)
      if (millis() - powerOnSettleTimers[ch] > 1500) {
        if (deviation > NOISE_THRESHOLD) {
          occupancyAccumulators[ch] += 3;
          if (occupancyAccumulators[ch] > 15) occupancyAccumulators[ch] = 15;
        } else {
          occupancyAccumulators[ch] -= 1;
          if (occupancyAccumulators[ch] < 0) occupancyAccumulators[ch] = 0;
        }
        
        // Schmitt Latching
        if (occupancyAccumulators[ch] >= 15) {
          isOccupiedStates[ch] = true;
        } else if (occupancyAccumulators[ch] == 0) {
          isOccupiedStates[ch] = false;
        }
      } else {
        // Hold states during settling time
        isOccupiedStates[ch] = false;
        occupancyAccumulators[ch] = 0;
      }
      
      // Slow Automatic Baseline Tracking (ABT) only when track is vacant, settled, and below noise threshold
      if (!isOccupiedStates[ch] && (deviation <= NOISE_THRESHOLD) && (millis() - powerOnSettleTimers[ch] > 1500)) {
        baselineAreas[ch] = (baselineAreas[ch] * 0.99) + (smoothedAreas[ch] * 0.01);
      }
    } else {
      deviation = 0;
      isOccupiedStates[ch] = false;
    }
    
    // Set digital output (Active HIGH to drive open-drain transistor)
    if (isOccupiedStates[ch]) {
      digitalWrite(OUT_PINS[ch], HIGH);
    } else {
      digitalWrite(OUT_PINS[ch], LOW);
    }
    
    // Print telemetry in plotter-compatible channel prefixed format
    Serial.print("CH ");
    Serial.print(ch);
    Serial.print(" | Current Area: ");
    Serial.print(currentArea);
    Serial.print(" | Deviation: ");
    Serial.print(deviation);
    Serial.print(" | Power: ");
    Serial.print(isPowerOn ? "ON" : "OFF");
    Serial.print(" | Count: ");
    Serial.print((occupancyAccumulators[ch] * 20) / 15);
    Serial.print(" | Occupied: ");
    Serial.println(isOccupiedStates[ch] ? "YES" : "NO");
  }
  
  delay(50); // 50ms delay + ~53ms read/process time = ~100ms total loop time (10Hz)
}
