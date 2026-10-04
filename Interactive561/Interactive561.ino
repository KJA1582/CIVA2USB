/******************************************************************************
 *
 * CIVA / ARINC 561 INTERACTIVE TRANSMITTER
 *
 * Target:
 *   ATmega328P @ 16 MHz
 *   Arduino Pro Mini 5 V
 *
 * Pins:
 *   D10 / PB2 = CLOCK
 *   D11 / PB3 = DATA
 *   D12 / PB4 = SYNC
 *
 * SERIAL:
 *   115200 baud
 *
 * CLOCK:
 *   Runs continuously at approximately 11.494 kHz using Timer1.
 *
 * BIT ORDER:
 *
 *   Complete uint32_t is clocked LSB-first.
 *
 *   Label byte is stored bit-reversed so the observed order is:
 *
 *       label 7,6,5,4,3,2,1,0,
 *       data  0,1,2,3,...
 *
 * INPUT:
 *
 *   Known labels:
 *
 *       001
 *       002
 *       004
 *
 *   are entered field-by-field.
 *
 *   Prefix ANY label with 'e' or 'E' to force explicit raw 24-bit mode:
 *
 *       e001
 *       e002
 *       e004
 *       e377
 *
 *   Unknown labels automatically request a raw 24-bit payload.
 *
 *   Pressing ENTER without entering anything sets the current FIELD to zero.
 *   At the label prompt, an empty ENTER simply repeats the label prompt.
 *
 * NUMERIC FIELD INPUT:
 *
 *   Hex:
 *       F
 *       A
 *       B
 *       1FF
 *       0x123456
 *
 *   Binary:
 *       b1010
 *       0b1010
 *
 * BCD:
 *
 *       0..9 = digits
 *       A    = L, where supported
 *       B    = R, where supported
 *       F    = blank
 *
 ******************************************************************************/

#include <Arduino.h>
#include <avr/interrupt.h>
#include <avr/io.h>
#include <string.h>

/******************************************************************************
 *
 * CONFIGURATION
 *
 ******************************************************************************/

#define VERSION "4.3"
#define SERIAL_BAUD 115200

#define CLK_561_PIN 10
#define DTA_561_PIN 11
#define SYN_561_PIN 12

#define CLK_561 PB2
#define DTA_561 PB3
#define SYN_561 PB4

/******************************************************************************
 *
 * TIMER1
 *
 * 16 MHz CPU
 * /8 prescaler
 *
 * Timer frequency:
 *
 *      16 MHz / 8 = 2 MHz
 *
 * One timer count:
 *
 *      0.5 us
 *
 * OCR1A = 86:
 *
 *      87 counts * 0.5 us = 43.5 us per interrupt
 *
 * Two interrupts per ARINC clock:
 *
 *      87 us period
 *      ~11.494 kHz
 *
 ******************************************************************************/

#define TIMER1_COMPARE 86

/******************************************************************************
 *
 * ARINC TRANSMITTER STATE
 *
 ******************************************************************************/

volatile bool txActive = false;
volatile bool txFinishing = false;

volatile uint32_t txShift = 0;
volatile uint8_t txBit = 0;

volatile bool clkState = true;

volatile bool pendingWord = false;
volatile uint32_t pendingData = 0;

/******************************************************************************
 *
 * SERIAL INPUT BUFFER
 *
 ******************************************************************************/

#define INPUT_LENGTH 48

char inputBuffer[INPUT_LENGTH];
uint8_t inputPosition = 0;

/*
 * Used so CR+LF is treated as ONE ENTER.
 *
 * Otherwise a blank-field feature would interpret:
 *
 *     CR -> current field
 *     LF -> zero for NEXT field
 */
bool lastTerminatorWasCR = false;

/******************************************************************************
 *
 * LABEL FIELD STORAGE
 *
 ******************************************************************************/

/*
 * LABEL 001
 *
 * DATA bits:
 *
 *   0       U1[0]
 *   1       U1[1]
 *   2       U1[2]
 *   3       U1[3]
 *   4       U1[4]
 *   5       U1[5]
 *   6       U1[6]
 *   7       U1[7]
 *   8       U1[8]
 *   9       REMOTE
 *   10      BLOCK_INSERT_IN_POS
 *   11      EXIT_INSERT
 *   12      HOLD
 *   13      INSERT
 *   14..17  TO
 *   18..21  FROM
 *   22      PAD3
 *   23      ALERT
 *
 * The source description uses U1 repeatedly for bits 0..8.
 * C/C++ cannot have duplicate member names, so the monitor stores
 * them as U1[0] through U1[8].
 */

struct Label001Fields {
  uint8_t U1[9];

  uint8_t REMOTE;
  uint8_t BLOCK_INSERT_IN_POS;
  uint8_t EXIT_INSERT;
  uint8_t HOLD;
  uint8_t INSERT;

  uint8_t TO;
  uint8_t FROM;

  uint8_t PAD3;
  uint8_t ALERT;
};

Label001Fields label001;

/*
 * LABEL 002
 *
 * DATA bits:
 *
 *   0..3    DIGIT6
 *   4..7    DIGIT5
 *   8..11   DIGIT4
 *   12..15  DIGIT3
 *   16..19  DIGIT2
 *   20..21  DIGIT1
 *   22      EAST
 *   23      WEST
 */

struct Label002Fields {
  uint8_t DIGIT6;
  uint8_t DIGIT5;
  uint8_t DIGIT4;
  uint8_t DIGIT3;
  uint8_t DIGIT2;
  uint8_t DIGIT1;

  uint8_t EAST;
  uint8_t WEST;
};

Label002Fields label002;

/*
 * LABEL 004
 *
 * DATA bits:
 *
 *   0..3    DIGIT5
 *   4..7    DIGIT4
 *   8..11   DIGIT3
 *   12..15  DIGIT2
 *   16..19  DIGIT1
 *   20..21  PAD = fixed zero
 *   22      NORTH
 *   23      SOUTH
 */

struct Label004Fields {
  uint8_t DIGIT5;
  uint8_t DIGIT4;
  uint8_t DIGIT3;
  uint8_t DIGIT2;
  uint8_t DIGIT1;

  uint8_t NORTH;
  uint8_t SOUTH;
};

Label004Fields label004;

/******************************************************************************
 *
 * INTERACTIVE INPUT STATE
 *
 ******************************************************************************/

enum InputState {
  INPUT_LABEL,

  /*
   * LABEL 001
   */
  INPUT_001_U1_0,
  INPUT_001_U1_1,
  INPUT_001_U1_2,
  INPUT_001_U1_3,
  INPUT_001_U1_4,
  INPUT_001_U1_5,
  INPUT_001_U1_6,
  INPUT_001_U1_7,
  INPUT_001_U1_8,

  INPUT_001_REMOTE,
  INPUT_001_BLOCK_INSERT_IN_POS,
  INPUT_001_EXIT_INSERT,
  INPUT_001_HOLD,
  INPUT_001_INSERT,
  INPUT_001_TO,
  INPUT_001_FROM,
  INPUT_001_PAD3,
  INPUT_001_ALERT,

  /*
   * LABEL 002
   */
  INPUT_002_DIGIT6,
  INPUT_002_DIGIT5,
  INPUT_002_DIGIT4,
  INPUT_002_DIGIT3,
  INPUT_002_DIGIT2,
  INPUT_002_DIGIT1,
  INPUT_002_EAST,
  INPUT_002_WEST,

  /*
   * LABEL 004
   */
  INPUT_004_DIGIT5,
  INPUT_004_DIGIT4,
  INPUT_004_DIGIT3,
  INPUT_004_DIGIT2,
  INPUT_004_DIGIT1,
  INPUT_004_NORTH,
  INPUT_004_SOUTH,

  /*
   * Explicit / unknown label
   */
  INPUT_RAW24
};

InputState inputState = INPUT_LABEL;

uint8_t currentLabel = 0;

/******************************************************************************
 *
 * REVERSE LABEL BYTE
 *
 ******************************************************************************/

uint8_t reverse8(uint8_t x) {
  x = (x >> 4) | (x << 4);
  x = ((x & 0xCC) >> 2) | ((x & 0x33) << 2);
  x = ((x & 0xAA) >> 1) | ((x & 0x55) << 1);

  return x;
}

/******************************************************************************
 *
 * TIMER1 ISR
 *
 ******************************************************************************/

ISR(TIMER1_COMPA_vect) {
  /*
   * AVR CLOCK HIGH -> LOW
   *
   * Start of a bit cell.
   */
  if (clkState) {
    PORTB &= ~_BV(CLK_561);
    clkState = false;

    /*
     * Final data bit has already completed.
     *
     * Only NOW, on the following falling CLOCK edge,
     * return DATA/SYNC to idle.
     */
    if (txFinishing) {
      txFinishing = false;
      txActive = false;

      PORTB |= _BV(DTA_561);
      PORTB |= _BV(SYN_561);

      return;
    }

    /*
     * Start pending word on a clean falling edge.
     */
    if (!txActive && pendingWord) {
      txShift = pendingData;
      txBit = 0;

      txActive = true;
      pendingWord = false;

      PORTB &= ~_BV(SYN_561);
    }

    if (txActive) {
      /*
       * SYNC LOW during active data except for second half
       * of label bit 8.
       *
       * The falling edge immediately after label bit 8
       * returns SYNC LOW for data bit 0.
       */
      PORTB &= ~_BV(SYN_561);

      /*
       * DATA polarity at AVR output:
       *
       * logical 1 -> AVR LOW
       * logical 0 -> AVR HIGH
       */
      if (txShift & 0x00000001UL) {
        PORTB &= ~_BV(DTA_561);
      } else {
        PORTB |= _BV(DTA_561);
      }
    } else {
      /*
       * Idle.
       *
       * CLOCK continues running.
       */
      PORTB |= _BV(DTA_561);
      PORTB |= _BV(SYN_561);
    }
  }

  /*
   * AVR CLOCK LOW -> HIGH
   *
   * Middle of current bit cell.
   */
  else {
    PORTB |= _BV(CLK_561);
    clkState = true;

    if (txActive) {
      /*
       * txBit 7 = eighth label bit.
       *
       * SYNC rises with CLOCK and remains high for
       * the complete second half of label bit 8.
       */
      if (txBit == 7) {
        PORTB |= _BV(SYN_561);
      }

      /*
       * Current bit completed.
       */
      txShift >>= 1;

      /*
       * Do not terminate final data bit here.
       *
       * Hold DATA/SYNC until the NEXT falling CLOCK edge.
       */
      if (txBit == 31) {
        txFinishing = true;
      } else {
        txBit++;
      }
    }
  }
}

/******************************************************************************
 *
 * TIMER1 SETUP
 *
 ******************************************************************************/

void setupTimer1() {
  uint8_t oldSREG = SREG;

  cli();

  TCCR1A = 0;
  TCCR1B = 0;
  TCNT1 = 0;

  OCR1A = TIMER1_COMPARE;

  /*
   * CTC mode.
   */
  TCCR1B |= _BV(WGM12);

  /*
   * Prescaler /8.
   */
  TCCR1B |= _BV(CS11);

  /*
   * Compare A interrupt.
   */
  TIMSK1 |= _BV(OCIE1A);

  SREG = oldSREG;
}

/******************************************************************************
 *
 * QUEUE ARINC WORD
 *
 ******************************************************************************/

bool queueWord(uint8_t label, uint32_t payload) {
  payload &= 0x00FFFFFFUL;

  /*
   * Complete word:
   *
   * bits 0..7   = reversed label
   * bits 8..31  = 24-bit data payload
   */
  uint32_t word = ((uint32_t)payload << 8) | (uint32_t)reverse8(label);

  /*
   * Protect 32-bit write against Timer1 ISR.
   */
  uint8_t oldSREG = SREG;

  cli();

  if (pendingWord) {
    SREG = oldSREG;
    return false;
  }

  pendingData = word;
  pendingWord = true;

  SREG = oldSREG;

  /**************************************************************************
   *
   * Diagnostics
   *
   **************************************************************************/

  Serial.println();
  Serial.println(F("Queued ARINC 561 word"));

  Serial.print(F("  Label:   "));

  if (label < 0100)
    Serial.print('0');

  if (label < 0010)
    Serial.print('0');

  Serial.println(label, OCT);

  Serial.print(F("  Payload: 0x"));

  if (payload < 0x100000UL)
    Serial.print('0');
  if (payload < 0x010000UL)
    Serial.print('0');
  if (payload < 0x001000UL)
    Serial.print('0');
  if (payload < 0x000100UL)
    Serial.print('0');
  if (payload < 0x000010UL)
    Serial.print('0');

  Serial.println(payload, HEX);

  Serial.print(F("  Raw32:   0x"));

  if (word < 0x10000000UL)
    Serial.print('0');
  if (word < 0x01000000UL)
    Serial.print('0');
  if (word < 0x00100000UL)
    Serial.print('0');
  if (word < 0x00010000UL)
    Serial.print('0');
  if (word < 0x00001000UL)
    Serial.print('0');
  if (word < 0x00000100UL)
    Serial.print('0');
  if (word < 0x00000010UL)
    Serial.print('0');

  Serial.println(word, HEX);

  return true;
}

/******************************************************************************
 *
 * PAYLOAD PACKERS
 *
 ******************************************************************************/

uint32_t buildLabel001Payload() {
  uint32_t p = 0;

  /*
   * U1 bits 0..8.
   */
  for (uint8_t i = 0; i < 9; i++) {
    if (label001.U1[i]) {
      p |= (1UL << i);
    }
  }

  p |= ((uint32_t)label001.REMOTE & 0x01UL) << 9;
  p |= ((uint32_t)label001.BLOCK_INSERT_IN_POS & 0x01UL) << 10;
  p |= ((uint32_t)label001.EXIT_INSERT & 0x01UL) << 11;
  p |= ((uint32_t)label001.HOLD & 0x01UL) << 12;
  p |= ((uint32_t)label001.INSERT & 0x01UL) << 13;

  p |= ((uint32_t)label001.TO & 0x0FUL) << 14;
  p |= ((uint32_t)label001.FROM & 0x0FUL) << 18;

  p |= ((uint32_t)label001.PAD3 & 0x01UL) << 22;
  p |= ((uint32_t)label001.ALERT & 0x01UL) << 23;

  return p & 0x00FFFFFFUL;
}

uint32_t buildLabel002Payload() {
  uint32_t p = 0;

  p |= ((uint32_t)label002.DIGIT6 & 0x0FUL) << 0;
  p |= ((uint32_t)label002.DIGIT5 & 0x0FUL) << 4;
  p |= ((uint32_t)label002.DIGIT4 & 0x0FUL) << 8;
  p |= ((uint32_t)label002.DIGIT3 & 0x0FUL) << 12;
  p |= ((uint32_t)label002.DIGIT2 & 0x0FUL) << 16;
  p |= ((uint32_t)label002.DIGIT1 & 0x03UL) << 20;

  p |= ((uint32_t)label002.EAST & 0x01UL) << 22;
  p |= ((uint32_t)label002.WEST & 0x01UL) << 23;

  return p & 0x00FFFFFFUL;
}

uint32_t buildLabel004Payload() {
  uint32_t p = 0;

  p |= ((uint32_t)label004.DIGIT5 & 0x0FUL) << 0;
  p |= ((uint32_t)label004.DIGIT4 & 0x0FUL) << 4;
  p |= ((uint32_t)label004.DIGIT3 & 0x0FUL) << 8;
  p |= ((uint32_t)label004.DIGIT2 & 0x0FUL) << 12;
  p |= ((uint32_t)label004.DIGIT1 & 0x0FUL) << 16;

  /*
   * Label 004 bits 20..21 remain zero.
   */

  p |= ((uint32_t)label004.NORTH & 0x01UL) << 22;
  p |= ((uint32_t)label004.SOUTH & 0x01UL) << 23;

  return p & 0x00FFFFFFUL;
}

/******************************************************************************
 *
 * VALUE PARSER
 *
 * Accepted:
 *
 *   Hex:
 *
 *       A
 *       B
 *       F
 *       123456
 *       0x123456
 *
 *   Binary:
 *
 *       b1010
 *       0b1010
 *
 * Important:
 *
 *   "B" by itself is hexadecimal 0xB, so it can be used for R.
 *
 ******************************************************************************/

bool parseValue(const char *s, uint32_t &value) {
  while (*s == ' ' || *s == '\t')
    s++;

  if (*s == '\0')
    return false;

  uint8_t base = 16;

  /*
   * Explicit 0b binary.
   */
  if (s[0] == '0' && (s[1] == 'b' || s[1] == 'B')) {
    base = 2;
    s += 2;
  }

  /*
   * Short binary form:
   *
   *     b1010
   *
   * A single "B" is NOT treated as the binary prefix,
   * because B is needed as hexadecimal 0xB = R.
   */
  else if ((s[0] == 'b' || s[0] == 'B') && s[1] != '\0') {
    base = 2;
    s++;
  }

  /*
   * Explicit hexadecimal.
   */
  else if (s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) {
    base = 16;
    s += 2;
  }

  if (*s == '\0')
    return false;

  char *end;

  unsigned long v = strtoul(s, &end, base);

  while (*end == ' ' || *end == '\t')
    end++;

  if (*end != '\0')
    return false;

  value = v;

  return true;
}

/******************************************************************************
 *
 * VALIDATION
 *
 ******************************************************************************/

bool validBit(uint32_t v) { return v <= 1; }

bool validBCD(uint32_t v) { return (v <= 9 || v == 0xF); }

bool validBCDLR(uint32_t v) {
  return (v <= 9 || v == 0xA || v == 0xB || v == 0xF);
}

/******************************************************************************
 *
 * FIELD HELP
 *
 ******************************************************************************/

void printBCDHelp(bool allowLR) {
  Serial.println();

  Serial.println(F("BCD:"));
  Serial.println(F("  0..9 = digit"));
  Serial.println(F("  F    = blank"));

  if (allowLR) {
    Serial.println(F("  A    = L"));
    Serial.println(F("  B    = R"));
  }

  Serial.println(F("ENTER alone = 0"));
}

/******************************************************************************
 *
 * INTERACTIVE PROMPTS
 *
 ******************************************************************************/

void promptForState() {
  switch (inputState) {
    /**********************************************************************
     *
     * LABEL
     *
     **********************************************************************/

  case INPUT_LABEL:

    Serial.println();
    Serial.println(F("Enter ARINC 561 label in OCTAL (000..377)."));
    Serial.println(F("Prefix with e for explicit raw 24-bit mode."));
    Serial.println(F("Examples: 001, 004, e001, e377"));
    Serial.print(F("label> "));
    break;

    /**********************************************************************
     *
     * LABEL 001
     *
     **********************************************************************/

  case INPUT_001_U1_0:
    Serial.println();
    Serial.println(F("U1 bit 0 [0/1]  (ENTER = 0)"));
    Serial.print(F("U1[0]> "));
    break;

  case INPUT_001_U1_1:
    Serial.println(F("U1 bit 1 [0/1]  (ENTER = 0)"));
    Serial.print(F("U1[1]> "));
    break;

  case INPUT_001_U1_2:
    Serial.println(F("U1 bit 2 [0/1]  (ENTER = 0)"));
    Serial.print(F("U1[2]> "));
    break;

  case INPUT_001_U1_3:
    Serial.println(F("U1 bit 3 [0/1]  (ENTER = 0)"));
    Serial.print(F("U1[3]> "));
    break;

  case INPUT_001_U1_4:
    Serial.println(F("U1 bit 4 [0/1]  (ENTER = 0)"));
    Serial.print(F("U1[4]> "));
    break;

  case INPUT_001_U1_5:
    Serial.println(F("U1 bit 5 [0/1]  (ENTER = 0)"));
    Serial.print(F("U1[5]> "));
    break;

  case INPUT_001_U1_6:
    Serial.println(F("U1 bit 6 [0/1]  (ENTER = 0)"));
    Serial.print(F("U1[6]> "));
    break;

  case INPUT_001_U1_7:
    Serial.println(F("U1 bit 7 [0/1]  (ENTER = 0)"));
    Serial.print(F("U1[7]> "));
    break;

  case INPUT_001_U1_8:
    Serial.println(F("U1 bit 8 [0/1]  (ENTER = 0)"));
    Serial.print(F("U1[8]> "));
    break;

  case INPUT_001_REMOTE:

    Serial.println(F("REMOTE: bit 9 [0/1]  (ENTER = 0)"));
    Serial.print(F("REMOTE> "));
    break;

  case INPUT_001_BLOCK_INSERT_IN_POS:

    Serial.println(F("BLOCK_INSERT_IN_POS: bit 10 [0/1]"));
    Serial.println(F("ENTER = 0"));
    Serial.print(F("BLOCK_INSERT_IN_POS> "));
    break;

  case INPUT_001_EXIT_INSERT:

    Serial.println(F("EXIT_INSERT: bit 11 [0/1]  (ENTER = 0)"));
    Serial.print(F("EXIT_INSERT> "));
    break;

  case INPUT_001_HOLD:

    Serial.println(F("HOLD: bit 12 [0/1]  (ENTER = 0)"));
    Serial.print(F("HOLD> "));
    break;

  case INPUT_001_INSERT:

    Serial.println(F("INSERT: bit 13 [0/1]  (ENTER = 0)"));
    Serial.print(F("INSERT> "));
    break;

  case INPUT_001_TO:

    printBCDHelp(false);
    Serial.println(F("TO: bits 14..17"));
    Serial.print(F("TO> "));
    break;

  case INPUT_001_FROM:

    printBCDHelp(false);
    Serial.println(F("FROM: bits 18..21"));
    Serial.print(F("FROM> "));
    break;

  case INPUT_001_PAD3:

    Serial.println(F("PAD3: bit 22 [0/1]  (ENTER = 0)"));
    Serial.print(F("PAD3> "));
    break;

  case INPUT_001_ALERT:

    Serial.println(F("ALERT: bit 23 [0/1]  (ENTER = 0)"));
    Serial.print(F("ALERT> "));
    break;

    /**********************************************************************
     *
     * LABEL 002
     *
     **********************************************************************/

  case INPUT_002_DIGIT6:

    printBCDHelp(true);
    Serial.println(F("DIGIT6: bits 0..3"));
    Serial.print(F("DIGIT6> "));
    break;

  case INPUT_002_DIGIT5:

    printBCDHelp(false);
    Serial.println(F("DIGIT5: bits 4..7"));
    Serial.print(F("DIGIT5> "));
    break;

  case INPUT_002_DIGIT4:

    Serial.println(F("DIGIT4: 0..9 or F  (ENTER = 0)"));
    Serial.print(F("DIGIT4> "));
    break;

  case INPUT_002_DIGIT3:

    Serial.println(F("DIGIT3: 0..9 or F  (ENTER = 0)"));
    Serial.print(F("DIGIT3> "));
    break;

  case INPUT_002_DIGIT2:

    Serial.println(F("DIGIT2: 0..9 or F  (ENTER = 0)"));
    Serial.print(F("DIGIT2> "));
    break;

  case INPUT_002_DIGIT1:

    Serial.println();
    Serial.println(F("DIGIT1: bits 20..21"));
    Serial.println(F("  00 = 0"));
    Serial.println(F("  01 = 1"));
    Serial.println(F("  10 = 8"));
    Serial.println(F("  11 = blank"));
    Serial.println(F("  ENTER = 00"));
    Serial.print(F("DIGIT1> "));
    break;

  case INPUT_002_EAST:

    Serial.println(F("EAST: bit 22 [0/1]  (ENTER = 0)"));
    Serial.print(F("EAST> "));
    break;

  case INPUT_002_WEST:

    Serial.println(F("WEST: bit 23 [0/1]  (ENTER = 0)"));
    Serial.print(F("WEST> "));
    break;

    /**********************************************************************
     *
     * LABEL 004
     *
     **********************************************************************/

  case INPUT_004_DIGIT5:

    printBCDHelp(true);
    Serial.println(F("DIGIT5: bits 0..3"));
    Serial.print(F("DIGIT5> "));
    break;

  case INPUT_004_DIGIT4:

    printBCDHelp(false);
    Serial.println(F("DIGIT4: bits 4..7"));
    Serial.print(F("DIGIT4> "));
    break;

  case INPUT_004_DIGIT3:

    Serial.println(F("DIGIT3: 0..9 or F  (ENTER = 0)"));
    Serial.print(F("DIGIT3> "));
    break;

  case INPUT_004_DIGIT2:

    Serial.println(F("DIGIT2: 0..9 or F  (ENTER = 0)"));
    Serial.print(F("DIGIT2> "));
    break;

  case INPUT_004_DIGIT1:

    Serial.println(F("DIGIT1: 0..9 or F  (ENTER = 0)"));
    Serial.print(F("DIGIT1> "));
    break;

  case INPUT_004_NORTH:

    Serial.println(F("NORTH: bit 22 [0/1]  (ENTER = 0)"));
    Serial.print(F("NORTH> "));
    break;

  case INPUT_004_SOUTH:

    Serial.println(F("SOUTH: bit 23 [0/1]  (ENTER = 0)"));
    Serial.print(F("SOUTH> "));
    break;

    /**********************************************************************
     *
     * RAW 24 BIT
     *
     **********************************************************************/

  case INPUT_RAW24:

    Serial.println();
    Serial.println(F("Enter raw 24-bit payload."));
    Serial.println(F("ENTER alone = 0x000000"));
    Serial.println(F("Examples:"));
    Serial.println(F("  123456"));
    Serial.println(F("  0x123456"));
    Serial.println(F("  b000100100011010001010110"));
    Serial.print(F("data> "));
    break;
  }
}

/******************************************************************************
 *
 * RETURN TO LABEL PROMPT
 *
 ******************************************************************************/

void finishEntry() {
  inputState = INPUT_LABEL;
  promptForState();
}

/******************************************************************************
 *
 * SELECT LABEL
 *
 ******************************************************************************/

void processLabel(const char *line) {
  while (*line == ' ' || *line == '\t')
    line++;

  bool explicitRaw = false;

  /*
   * e001 / E001:
   *
   * force raw 24-bit entry even for known labels.
   */
  if (*line == 'e' || *line == 'E') {
    explicitRaw = true;
    line++;

    while (*line == ' ' || *line == '\t')
      line++;
  }

  /*
   * Empty ENTER does NOT select label 000.
   */
  if (*line == '\0') {
    promptForState();
    return;
  }

  char *end;

  unsigned long label = strtoul(line, &end, 8);

  while (*end == ' ' || *end == '\t')
    end++;

  if (*end != '\0' || label > 0377) {
    Serial.println(F("ERROR: label must be OCTAL 000..377."));
    Serial.println(F("       Use e001 etc. for explicit raw mode."));
    promptForState();
    return;
  }

  currentLabel = (uint8_t)label;

  Serial.println();

  Serial.print(F("Selected label "));

  if (currentLabel < 0100)
    Serial.print('0');

  if (currentLabel < 0010)
    Serial.print('0');

  Serial.println(currentLabel, OCT);

  /*
   * Explicit mode overrides structured label handling.
   */
  if (explicitRaw) {
    Serial.println(F("Explicit raw 24-bit mode."));

    inputState = INPUT_RAW24;
    promptForState();

    return;
  }

  switch (currentLabel) {
  case 0001:

    memset(&label001, 0, sizeof(label001));

    inputState = INPUT_001_U1_0;
    break;

  case 0002:

    memset(&label002, 0, sizeof(label002));

    inputState = INPUT_002_DIGIT6;
    break;

  case 0004:

    memset(&label004, 0, sizeof(label004));

    inputState = INPUT_004_DIGIT5;
    break;

  default:

    inputState = INPUT_RAW24;
    break;
  }

  promptForState();
}

/******************************************************************************
 *
 * PROCESS FIELD
 *
 ******************************************************************************/

void processField(const char *line) {
  uint32_t v;

  /*
   * Empty field = zero.
   */
  while (*line == ' ' || *line == '\t')
    line++;

  if (*line == '\0') {
    v = 0;
  } else {
    if (!parseValue(line, v)) {
      Serial.println(F("ERROR: invalid binary/hex value."));
      promptForState();
      return;
    }
  }

  switch (inputState) {
    /**********************************************************************
     *
     * LABEL 001 U1 BITS
     *
     **********************************************************************/

  case INPUT_001_U1_0:

    if (!validBit(v))
      goto INVALID_BIT;

    label001.U1[0] = v;
    inputState = INPUT_001_U1_1;
    break;

  case INPUT_001_U1_1:

    if (!validBit(v))
      goto INVALID_BIT;

    label001.U1[1] = v;
    inputState = INPUT_001_U1_2;
    break;

  case INPUT_001_U1_2:

    if (!validBit(v))
      goto INVALID_BIT;

    label001.U1[2] = v;
    inputState = INPUT_001_U1_3;
    break;

  case INPUT_001_U1_3:

    if (!validBit(v))
      goto INVALID_BIT;

    label001.U1[3] = v;
    inputState = INPUT_001_U1_4;
    break;

  case INPUT_001_U1_4:

    if (!validBit(v))
      goto INVALID_BIT;

    label001.U1[4] = v;
    inputState = INPUT_001_U1_5;
    break;

  case INPUT_001_U1_5:

    if (!validBit(v))
      goto INVALID_BIT;

    label001.U1[5] = v;
    inputState = INPUT_001_U1_6;
    break;

  case INPUT_001_U1_6:

    if (!validBit(v))
      goto INVALID_BIT;

    label001.U1[6] = v;
    inputState = INPUT_001_U1_7;
    break;

  case INPUT_001_U1_7:

    if (!validBit(v))
      goto INVALID_BIT;

    label001.U1[7] = v;
    inputState = INPUT_001_U1_8;
    break;

  case INPUT_001_U1_8:

    if (!validBit(v))
      goto INVALID_BIT;

    label001.U1[8] = v;
    inputState = INPUT_001_REMOTE;
    break;

    /**********************************************************************
     *
     * LABEL 001 CONTROL / DISPLAY FIELDS
     *
     **********************************************************************/

  case INPUT_001_REMOTE:

    if (!validBit(v))
      goto INVALID_BIT;

    label001.REMOTE = v;
    inputState = INPUT_001_BLOCK_INSERT_IN_POS;
    break;

  case INPUT_001_BLOCK_INSERT_IN_POS:

    if (!validBit(v))
      goto INVALID_BIT;

    label001.BLOCK_INSERT_IN_POS = v;
    inputState = INPUT_001_EXIT_INSERT;
    break;

  case INPUT_001_EXIT_INSERT:

    if (!validBit(v))
      goto INVALID_BIT;

    label001.EXIT_INSERT = v;
    inputState = INPUT_001_HOLD;
    break;

  case INPUT_001_HOLD:

    if (!validBit(v))
      goto INVALID_BIT;

    label001.HOLD = v;
    inputState = INPUT_001_INSERT;
    break;

  case INPUT_001_INSERT:

    if (!validBit(v))
      goto INVALID_BIT;

    label001.INSERT = v;
    inputState = INPUT_001_TO;
    break;

  case INPUT_001_TO:

    if (!validBCD(v))
      goto INVALID_BCD;

    label001.TO = v;
    inputState = INPUT_001_FROM;
    break;

  case INPUT_001_FROM:

    if (!validBCD(v))
      goto INVALID_BCD;

    label001.FROM = v;
    inputState = INPUT_001_PAD3;
    break;

  case INPUT_001_PAD3:

    if (!validBit(v))
      goto INVALID_BIT;

    label001.PAD3 = v;
    inputState = INPUT_001_ALERT;
    break;

  case INPUT_001_ALERT:

    if (!validBit(v))
      goto INVALID_BIT;

    label001.ALERT = v;

    if (!queueWord(currentLabel, buildLabel001Payload())) {
      Serial.println(F("ERROR: transmitter queue busy."));
    }

    finishEntry();
    return;

    /**********************************************************************
     *
     * LABEL 002
     *
     **********************************************************************/

  case INPUT_002_DIGIT6:

    if (!validBCDLR(v))
      goto INVALID_BCDLR;

    label002.DIGIT6 = v;
    inputState = INPUT_002_DIGIT5;
    break;

  case INPUT_002_DIGIT5:

    if (!validBCD(v))
      goto INVALID_BCD;

    label002.DIGIT5 = v;
    inputState = INPUT_002_DIGIT4;
    break;

  case INPUT_002_DIGIT4:

    if (!validBCD(v))
      goto INVALID_BCD;

    label002.DIGIT4 = v;
    inputState = INPUT_002_DIGIT3;
    break;

  case INPUT_002_DIGIT3:

    if (!validBCD(v))
      goto INVALID_BCD;

    label002.DIGIT3 = v;
    inputState = INPUT_002_DIGIT2;
    break;

  case INPUT_002_DIGIT2:

    if (!validBCD(v))
      goto INVALID_BCD;

    label002.DIGIT2 = v;
    inputState = INPUT_002_DIGIT1;
    break;

  case INPUT_002_DIGIT1:

    if (v > 3) {
      Serial.println(F("ERROR: DIGIT1 is 2 bits, value 0..3."));
      promptForState();
      return;
    }

    label002.DIGIT1 = v;
    inputState = INPUT_002_EAST;
    break;

  case INPUT_002_EAST:

    if (!validBit(v))
      goto INVALID_BIT;

    label002.EAST = v;
    inputState = INPUT_002_WEST;
    break;

  case INPUT_002_WEST:

    if (!validBit(v))
      goto INVALID_BIT;

    label002.WEST = v;

    if (!queueWord(currentLabel, buildLabel002Payload())) {
      Serial.println(F("ERROR: transmitter queue busy."));
    }

    finishEntry();
    return;

    /**********************************************************************
     *
     * LABEL 004
     *
     **********************************************************************/

  case INPUT_004_DIGIT5:

    if (!validBCDLR(v))
      goto INVALID_BCDLR;

    label004.DIGIT5 = v;
    inputState = INPUT_004_DIGIT4;
    break;

  case INPUT_004_DIGIT4:

    if (!validBCD(v))
      goto INVALID_BCD;

    label004.DIGIT4 = v;
    inputState = INPUT_004_DIGIT3;
    break;

  case INPUT_004_DIGIT3:

    if (!validBCD(v))
      goto INVALID_BCD;

    label004.DIGIT3 = v;
    inputState = INPUT_004_DIGIT2;
    break;

  case INPUT_004_DIGIT2:

    if (!validBCD(v))
      goto INVALID_BCD;

    label004.DIGIT2 = v;
    inputState = INPUT_004_DIGIT1;
    break;

  case INPUT_004_DIGIT1:

    if (!validBCD(v))
      goto INVALID_BCD;

    label004.DIGIT1 = v;
    inputState = INPUT_004_NORTH;
    break;

  case INPUT_004_NORTH:

    if (!validBit(v))
      goto INVALID_BIT;

    label004.NORTH = v;
    inputState = INPUT_004_SOUTH;
    break;

  case INPUT_004_SOUTH:

    if (!validBit(v))
      goto INVALID_BIT;

    label004.SOUTH = v;

    if (!queueWord(currentLabel, buildLabel004Payload())) {
      Serial.println(F("ERROR: transmitter queue busy."));
    }

    finishEntry();
    return;

    /**********************************************************************
     *
     * RAW 24-BIT PAYLOAD
     *
     **********************************************************************/

  case INPUT_RAW24:

    if (v > 0xFFFFFFUL) {
      Serial.println(F("ERROR: value exceeds 24 bits."));
      promptForState();
      return;
    }

    if (!queueWord(currentLabel, v)) {
      Serial.println(F("ERROR: transmitter queue busy."));
    }

    finishEntry();
    return;

  default:
    return;
  }

  promptForState();
  return;

INVALID_BIT:

  Serial.println(F("ERROR: value must be 0 or 1."));
  promptForState();
  return;

INVALID_BCD:

  Serial.println(F("ERROR: use 0..9 or F for blank."));
  promptForState();
  return;

INVALID_BCDLR:

  Serial.println(F("ERROR: use 0..9, A=L, B=R, or F=blank."));
  promptForState();
}

/******************************************************************************
 *
 * HELP
 *
 ******************************************************************************/

void printHelp() {
  Serial.println();
  Serial.println(F("CIVA / ARINC 561 interactive sender"));
  Serial.println();

  Serial.println(F("Labels are OCTAL."));
  Serial.println();

  Serial.println(F("Structured labels:"));
  Serial.println(F("  001"));
  Serial.println(F("  002"));
  Serial.println(F("  004"));
  Serial.println();

  Serial.println(F("Explicit raw 24-bit mode:"));
  Serial.println(F("  e001"));
  Serial.println(F("  e002"));
  Serial.println(F("  e004"));
  Serial.println(F("  e377"));
  Serial.println();

  Serial.println(F("Unknown labels automatically use raw mode."));
  Serial.println();

  Serial.println(F("ENTER alone sets the current FIELD to zero."));
  Serial.println(F("At label> an empty ENTER only repeats the prompt."));
  Serial.println();

  Serial.println(F("Hex examples:"));
  Serial.println(F("  0"));
  Serial.println(F("  9"));
  Serial.println(F("  A"));
  Serial.println(F("  B"));
  Serial.println(F("  F"));
  Serial.println(F("  1FF"));
  Serial.println(F("  0x123456"));
  Serial.println();

  Serial.println(F("Binary examples:"));
  Serial.println(F("  b1"));
  Serial.println(F("  b1010"));
  Serial.println(F("  0b111111111"));
  Serial.println();

  Serial.println(F("BCD:"));
  Serial.println(F("  0..9 = digit"));
  Serial.println(F("  F    = blank"));
  Serial.println(F("  A    = L where supported"));
  Serial.println(F("  B    = R where supported"));
  Serial.println();

  Serial.println(F("Label 001:"));
  Serial.println(F("  U1[0]              = bit 0"));
  Serial.println(F("  U1[1]              = bit 1"));
  Serial.println(F("  U1[2]              = bit 2"));
  Serial.println(F("  U1[3]              = bit 3"));
  Serial.println(F("  U1[4]              = bit 4"));
  Serial.println(F("  U1[5]              = bit 5"));
  Serial.println(F("  U1[6]              = bit 6"));
  Serial.println(F("  U1[7]              = bit 7"));
  Serial.println(F("  U1[8]              = bit 8"));
  Serial.println(F("  REMOTE             = bit 9"));
  Serial.println(F("  BLOCK_INSERT_IN_POS= bit 10"));
  Serial.println(F("  EXIT_INSERT        = bit 11"));
  Serial.println(F("  HOLD               = bit 12"));
  Serial.println(F("  INSERT             = bit 13"));
  Serial.println(F("  TO                 = bits 14..17"));
  Serial.println(F("  FROM               = bits 18..21"));
  Serial.println(F("  PAD3               = bit 22"));
  Serial.println(F("  ALERT              = bit 23"));
  Serial.println();

  Serial.println(F("Commands:"));
  Serial.println(F("  ? / HELP"));
  Serial.println(F("  RESET"));
  Serial.println();
}

/******************************************************************************
 *
 * PROCESS COMPLETE INPUT LINE
 *
 ******************************************************************************/

void processLine(char *line) {
  /*
   * Preserve empty input because empty field means zero.
   */
  char *p = line;

  while (*p == ' ' || *p == '\t')
    p++;

  /*
   * Empty line.
   */
  if (*p == '\0') {
    if (inputState == INPUT_LABEL) {
      promptForState();
    } else {
      /*
       * ENTER alone = zero for current field.
       */
      processField("");
    }

    return;
  }

  /*
   * RESET command.
   */
  if (strcmp(p, "RESET") == 0 || strcmp(p, "reset") == 0) {
    inputState = INPUT_LABEL;

    Serial.println(F("Input reset."));
    promptForState();

    return;
  }

  /*
   * HELP command.
   */
  if (strcmp(p, "?") == 0 || strcmp(p, "HELP") == 0 || strcmp(p, "help") == 0) {
    printHelp();
    promptForState();

    return;
  }

  if (inputState == INPUT_LABEL) {
    processLabel(p);
  } else {
    processField(p);
  }
}

/******************************************************************************
 *
 * HANDLE LINE TERMINATOR
 *
 ******************************************************************************/

void handleLineTerminator() {
  inputBuffer[inputPosition] = '\0';

  processLine(inputBuffer);

  inputPosition = 0;
}

/******************************************************************************
 *
 * SERIAL SERVICE
 *
 ******************************************************************************/

void serviceSerial() {
  while (Serial.available()) {
    char c = Serial.read();

    /*
     * CR
     */
    if (c == '\r') {
      handleLineTerminator();

      lastTerminatorWasCR = true;

      continue;
    }

    /*
     * LF
     *
     * If immediately preceded by CR, ignore it so CRLF is
     * treated as one ENTER.
     */
    if (c == '\n') {
      if (lastTerminatorWasCR) {
        lastTerminatorWasCR = false;
        continue;
      }

      handleLineTerminator();

      continue;
    }

    /*
     * Any ordinary character breaks CR/LF pairing.
     */
    lastTerminatorWasCR = false;

    /*
     * Backspace / Delete.
     */
    if (c == 8 || c == 127) {
      if (inputPosition != 0) {
        inputPosition--;
      }

      continue;
    }

    /*
     * Store character.
     */
    if (inputPosition < INPUT_LENGTH - 1) {
      inputBuffer[inputPosition++] = c;
    }
  }
}

/******************************************************************************
 *
 * SETUP
 *
 ******************************************************************************/

void setup() {
  Serial.begin(SERIAL_BAUD, SERIAL_8N1);

  pinMode(CLK_561_PIN, OUTPUT);
  pinMode(DTA_561_PIN, OUTPUT);
  pinMode(SYN_561_PIN, OUTPUT);

  /*
   * Initial AVR-side idle levels.
   */
  digitalWrite(CLK_561_PIN, HIGH);
  digitalWrite(DTA_561_PIN, HIGH);
  digitalWrite(SYN_561_PIN, HIGH);

  clkState = true;

  /*
   * Continuous ARINC clock.
   */
  setupTimer1();

  Serial.println();
  Serial.println(F("========================================"));
  Serial.println(F(" CIVA / ARINC 561 Interactive Sender"));
  Serial.print(F(" Version "));
  Serial.println(VERSION);
  Serial.println(F("========================================"));
  Serial.println();

  Serial.println(F("D10 = CLOCK"));
  Serial.println(F("D11 = DATA"));
  Serial.println(F("D12 = SYNC"));
  Serial.println();

  Serial.println(F("CLOCK runs continuously at ~11.494 kHz."));
  Serial.println(F("ENTER alone = 0 for the current field."));
  Serial.println(F("Enter ? for help."));

  inputState = INPUT_LABEL;

  promptForState();
}

/******************************************************************************
 *
 * LOOP
 *
 ******************************************************************************/

void loop() { serviceSerial(); }