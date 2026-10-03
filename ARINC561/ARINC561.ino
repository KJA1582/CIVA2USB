/******************************************************************************
**
** Project: ARINC 568 DME (DME-40) Simulator
**
** File:    ARINC568TX.INO
**
** Purpose: Main SW File
**
** (C) 2019 by Daniele Sgroi - daniele.sgroi@gmail.com
**
** Modified:
**  - Cycle through all ARINC labels 000..377 octal
**  - Advance label once per second
**  - Keep payload unchanged
**
** TARGET HW:
**
** - ATMEGA 328P @ 16 MHz / 5V (Arduino Pro Mini)
**
******************************************************************************/

// #define _DEBUG_

/******************************************************************************
**
** DEFINES
**
******************************************************************************/

#define VERSION "1.1"
#define DEBUG_BAUD 115200

// 1 cycle @ 16 MHz = 62.5 nSec
#define DELAY_CYCLES(n) __builtin_avr_delay_cycles(n)

/******************************************************************************
**
** HW DEFINES - ARDUINO PRO MINI PINOUT
**
******************************************************************************/

#define RXD 0
#define TXD 1

#define CLK_561_PIN 10 // PB2
#define DTA_561_PIN 11 // PB3
#define SYN_561_PIN 12 // PB4

#define I2C_SDA A4
#define I2C_SCL A5

/******************************************************************************
**
** ARINC 561/568 DEFINES AND TYPES
**
******************************************************************************/

#define CLK_561 PB2 // Pin 10
#define DTA_561 PB3 // Pin 11
#define SYN_561 PB4 // Pin 12

union t56xWord {
  struct {
    unsigned char ucLabel : 8;
    unsigned char ucDigit6 : 4;
    unsigned char ucDigit5 : 4;
    unsigned char ucDigit4 : 4;
    unsigned char ucDigit3 : 4;
    unsigned char ucDigit2 : 4;
    unsigned char ucDigit1 : 4;
  } tFields;

  unsigned long int ul56xData : 32;
};

// Label 001
union civa001 {
  struct {
    uint8_t label: 8; // 001
    uint8_t PAD1: 9; // 0 - 8
    uint8_t REMOTE: 1; // 9
    uint8_t PAD2: 2; // 10 - 11;
    uint8_t HOLD: 1; // 12;
    uint8_t INSERT: 1; // 13;
    uint8_t TO: 4; // 14 - 17, BCD
    uint8_t FROM: 4; // 18 - 21, BCD
    uint8_t PAD3: 1; // 22
    uint8_t ALERT: 1; // 23
  } fields;

  uint32_t data;
};

/******************************************************************************
**
** GLOBALS
**
******************************************************************************/

t56xWord DataWord;
civa001 label001;

/*
 * Logical ARINC label.
 *
 * This is kept in normal human-readable ARINC order:
 *
 *   000, 001, 002 ... 007, 010 ... 377
 *
 * ucLabel itself receives the bit-reversed representation because
 * A56xOut() shifts the complete 32-bit value LSB first, while the
 * ARINC label is transmitted MSB first.
 */
uint8_t currentLabel = 0;

/******************************************************************************
**
** reverse8
**
** Reverse all 8 bits in a byte.
**
******************************************************************************/

uint8_t reverse8(uint8_t x) {
  x = (x >> 4) | (x << 4);
  x = ((x & 0xCC) >> 2) | ((x & 0x33) << 2);
  x = ((x & 0xAA) >> 1) | ((x & 0x55) << 1);

  return x;
}

/******************************************************************************
**
** setLabel
**
** Set logical ARINC label and print it to the serial console.
**
******************************************************************************/

void setLabel(uint8_t label) {
  currentLabel = label;

  /*
   * A56xOut() sends bit 0 first.
   *
   * ARINC label bits are sent MSB first, therefore reverse the
   * label byte before putting it into the 32-bit word.
   */
  DataWord.tFields.ucLabel = reverse8(label);

  Serial.print(F("ARINC label: "));

  /*
   * Display conventional three-digit octal ARINC label.
   */
  if (label < 0100)
    Serial.print('0');

  if (label < 0010)
    Serial.print('0');

  Serial.print(label, OCT);

  Serial.print(F("   stored: 0x"));

  if (DataWord.tFields.ucLabel < 0x10)
    Serial.print('0');

  Serial.println(DataWord.tFields.ucLabel, HEX);
}

void setData(uint32_t data) {
  DataWord.tFields.ucDigit1 = (data & 0x00F00000) >> 20;
  DataWord.tFields.ucDigit2 = (data & 0x000F0000) >> 16;
  DataWord.tFields.ucDigit3 = (data & 0x0000F000) >> 12;
  DataWord.tFields.ucDigit4 = (data & 0x00000F00) >> 8;
  DataWord.tFields.ucDigit5 = (data & 0x000000F0) >> 4;
  DataWord.tFields.ucDigit6 = (data & 0x0000000F);

  Serial.print(F("ARINC data: "));

  Serial.print(DataWord.tFields.ucDigit1, HEX);
  Serial.print(DataWord.tFields.ucDigit2, HEX);
  Serial.print(DataWord.tFields.ucDigit3, HEX);
  Serial.print(DataWord.tFields.ucDigit4, HEX);
  Serial.print(DataWord.tFields.ucDigit5, HEX);
  Serial.println(DataWord.tFields.ucDigit6, HEX);
}

/******************************************************************************
**
** A56xOut
**
** Shift Out 32 bit data in ARINC 561/568 format
**
** LSB first
**
** sync @ b8
**
** clock @ 11.5 kHz nominal bitrate (87 usec bit time)
**
** CLK_561  10 // PB2
** DTA_561  11 // PB3
** SYN_561  12 // PB4
**
******************************************************************************/

void A56xOut(uint32_t val, bool gated) {
  noInterrupts(); // Begin time critical section

  /*
   * Main 32-bit ARINC word
   */
  for (uint8_t i = 0; i < 32; i++) {
    /*
     * Physical SYN/CLK High after BC548 inversion.
     */
    PORTB &= ~_BV(CLK_561);
    if (!gated) PORTB &= ~_BV(SYN_561);

    /*
     * Physical DATA after BC548 inversion.
     */
    (!gated && val & 0x1) ? PORTB &= ~_BV(DTA_561) : PORTB |= _BV(DTA_561);

    /*
     * Experimental fine tuning.
     * 1 CPU cycle @ 16 MHz = 0.0625 us.
     */
    DELAY_CYCLES(685);

    /*
     * At bit 8, change SYNC state.
     *
     * Physical SYN/CLK Low after BC548 inversion.
     */
    (!gated && i == 7) ? PORTB |= _BV(SYN_561) | _BV(CLK_561) : PORTB |= _BV(CLK_561);

    DELAY_CYCLES(680);

    /*
     * Shift next bit into bit zero position.
     */
    val >>= 1;
  }

  /*
   * End-of-word / extra clock sequence from original transmitter.
   */

  DELAY_CYCLES(5);

  /*
   * Physical SYN/DATA low after BC548 inversion.
   */
  PORTB |= _BV(SYN_561) | _BV(DTA_561);
  PORTB &= ~_BV(CLK_561);
  DELAY_CYCLES(685);

  PORTB |= _BV(CLK_561);
  DELAY_CYCLES(685);

  PORTB &= ~_BV(CLK_561);
  DELAY_CYCLES(685);

  PORTB |= _BV(CLK_561);
  DELAY_CYCLES(685);

  PORTB &= ~_BV(CLK_561);
  DELAY_CYCLES(685);

  PORTB |= _BV(CLK_561);
  DELAY_CYCLES(685);

  PORTB &= ~_BV(CLK_561);
  DELAY_CYCLES(685);

  PORTB |= _BV(CLK_561);
  DELAY_CYCLES(685);

  interrupts(); // End time critical section
}

/******************************************************************************
**
** setup
**
******************************************************************************/

void setup() {
  /*
   * Debug serial port
   */
  Serial.begin(DEBUG_BAUD, SERIAL_8N1);

  while (!Serial)
    ;

  Serial.print(F("ARINC568TX - V"));
  Serial.print(VERSION);
  Serial.println(F(" - label test"));

  /*
   * Initialise outputs
   */
  pinMode(LED_BUILTIN, OUTPUT);

  pinMode(CLK_561_PIN, OUTPUT);
  pinMode(DTA_561_PIN, OUTPUT);
  pinMode(SYN_561_PIN, OUTPUT);

  /*
   * Output defaults.
   *
   * BC548 output stages invert these signals, therefore HIGH
   * at the AVR gives LOW at the physical ARINC output.
   */
  digitalWrite(LED_BUILTIN, LOW);

  digitalWrite(CLK_561_PIN, HIGH);
  digitalWrite(DTA_561_PIN, HIGH);
  digitalWrite(SYN_561_PIN, HIGH);

  setLabel(1);
  setData(0);

  label001.fields.label = reverse8(1);

  label001.fields.TO = 1;
  label001.fields.FROM = 0;
  label001.fields.REMOTE = 1;
  label001.fields.ALERT = 1;
}

void loop() {
  static unsigned int clearing = 0;
  static bool cleared = false;
  static bool gated = false;
  static unsigned int label = 1;
  static uint32_t data = 0;
  static unsigned long lastLabelChange = 0;

  A56xOut(DataWord.ul56xData, gated);
  //A56xOut(label001.data, gated);

  // During clearing, no gating occurs
  gated = cleared;

  if (millis() - lastLabelChange >= 1000) {
    //label = label == 4 ? 1 : label << 1;
    
    if (cleared) setData((++data) << 16);

    if (!cleared && clearing == 2) {
      Serial.println(F("Clearing done"));

      setLabel(2);

      cleared = true;
    } else if (!cleared) {
      Serial.println(F("Advancing label"));

      setLabel(++label);

      clearing++;
    }
    
    gated = false;
    lastLabelChange += 1000;
  }
}

/******************************************************************************
**
** EOF
**
******************************************************************************/