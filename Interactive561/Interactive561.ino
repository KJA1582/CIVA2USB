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
 * KNOWN LABELS:
 *
 *   001
 *   002
 *   004
 *
 *   These are entered field-by-field.
 *
 * EXPLICIT MODE:
 *
 *   Prefix any label with e/E:
 *
 *       e001
 *       e004
 *       e377
 *
 *   This bypasses structured decoding and requests a raw 24-bit payload.
 *
 * EMPTY FIELD:
 *
 *   ENTER alone = zero for the current field.
 *
 * CYCLE:
 *
 *   CYCLE scans labels whose LABEL bits 0,1,2 are all zero.
 *
 *   In other words, only labels ending in octal 0:
 *
 *       000
 *       010
 *       020
 *       ...
 *       370
 *
 *   Labels with any of label bits 0,1,2 set are skipped.
 *
 *   For each tested label:
 *
 *       0xFFFFFF for 1 second
 *       0x000000 for 1 second
 *
 *   ALL 24 DATA BITS participate in the F/0 test.
 *
 *   CTRL+C aborts the cycle.
 *
 * LOOP:
 *
 *   LOOP asks for a label and payload using the normal entry options, then
 *   retransmits that exact word continuously until CTRL+C.
 *
 * TERMINAL:
 *
 *   Input is echoed locally by this sketch for monitors without local echo.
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

#define VERSION "4.8"
#define SERIAL_BAUD 115200

#define CLK_561_PIN 10
#define DTA_561_PIN 11
#define SYN_561_PIN 12

#define CLK_561 PB2
#define DTA_561 PB3
#define SYN_561 PB4

#define TIMER1_COMPARE 86

#define LABEL_CYCLE_INTERVAL 1000UL

#define LABEL_CYCLE_ONES_PAYLOAD 0xFFFFFFUL
#define LABEL_CYCLE_ZERO_PAYLOAD 0x000000UL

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
 * LABEL CYCLE STATE
 *
 ******************************************************************************/

bool labelCycleActive = false;

/******************************************************************************
 *
 * CONTINUOUS WORD LOOP STATE
 *
 ******************************************************************************/

bool wordLoopActive = false;
bool wordLoopCapture = false;
uint8_t wordLoopLabel = 0;
uint32_t wordLoopPayload = 0;

/*
 * Logical label value before bit reversal.
 *
 * During CYCLE this will be:
 *
 *   000, 010, 020 ... 370 octal
 *
 * because label bits 0,1,2 must all be zero.
 */
uint16_t labelCycleLabel = 0;

/*
 * true  = 0xFFFFFF
 * false = 0x000000
 *
 * F is deliberately sent first.
 */
bool labelCycleOnes = true;

unsigned long labelCycleLastTime = 0;

/******************************************************************************
 *
 * SERIAL INPUT BUFFER
 *
 ******************************************************************************/

#define INPUT_LENGTH 48

char inputBuffer[INPUT_LENGTH];
uint8_t inputPosition = 0;

bool lastTerminatorWasCR = false;

/******************************************************************************
 *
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
 ******************************************************************************/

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

/******************************************************************************
 *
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
 *
 ******************************************************************************/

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

/******************************************************************************
 *
 * LABEL 004
 *
 * DATA bits:
 *
 *   0..3    DIGIT5
 *   4..7    DIGIT4
 *   8..11   DIGIT3
 *   12..15  DIGIT2
 *   16..19  DIGIT1
 *   20..21  PAD = zero
 *   22      NORTH
 *   23      SOUTH
 *
 ******************************************************************************/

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

  INPUT_002_DIGIT6,
  INPUT_002_DIGIT5,
  INPUT_002_DIGIT4,
  INPUT_002_DIGIT3,
  INPUT_002_DIGIT2,
  INPUT_002_DIGIT1,
  INPUT_002_EAST,
  INPUT_002_WEST,

  INPUT_004_DIGIT5,
  INPUT_004_DIGIT4,
  INPUT_004_DIGIT3,
  INPUT_004_DIGIT2,
  INPUT_004_DIGIT1,
  INPUT_004_NORTH,
  INPUT_004_SOUTH,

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
   */
  if (clkState) {
    PORTB &= ~_BV(CLK_561);
    clkState = false;

    /*
     * Final data bit has already completed.
     *
     * Return to idle on the falling edge AFTER that bit.
     */
    if (txFinishing) {
      txFinishing = false;
      txActive = false;

      PORTB |= _BV(DTA_561);
      PORTB |= _BV(SYN_561);

      return;
    }

    /*
     * Start pending word.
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
       * SYNC LOW at beginning of active bit.
       */
      PORTB &= ~_BV(SYN_561);

      /*
       * DATA polarity:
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
      PORTB |= _BV(DTA_561);
      PORTB |= _BV(SYN_561);
    }
  }

  /*
   * AVR CLOCK LOW -> HIGH
   */
  else {
    PORTB |= _BV(CLK_561);
    clkState = true;

    if (txActive) {
      /*
       * Eighth label bit:
       *
       * SYNC rises with CLOCK.
       */
      if (txBit == 7) {
        PORTB |= _BV(SYN_561);
      }

      /*
       * Advance shift register.
       */
      txShift >>= 1;

      /*
       * Keep final data state until next falling edge.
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
 * TRANSMITTER BUSY
 *
 ******************************************************************************/

bool transmitterBusy() {
  uint8_t oldSREG = SREG;

  cli();

  bool busy = txActive || txFinishing || pendingWord;

  SREG = oldSREG;

  return busy;
}

/******************************************************************************
 *
 * QUEUE WORD
 *
 ******************************************************************************/

bool queueWord(uint8_t label, uint32_t payload, bool printDiagnostics = true) {
  payload &= 0x00FFFFFFUL;

  uint32_t word = ((uint32_t)payload << 8) | (uint32_t)reverse8(label);

  uint8_t oldSREG = SREG;

  cli();

  if (pendingWord) {
    SREG = oldSREG;
    return false;
  }

  pendingData = word;
  pendingWord = true;

  SREG = oldSREG;

  if (printDiagnostics) {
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
  }

  return true;
}

void promptForState();

/******************************************************************************
 *
 * LABEL CYCLE
 *
 * Label bits 0,1,2 must all be zero.
 *
 * Therefore:
 *
 *     label & 0x07 == 0
 *
 * Since one octal digit represents exactly 3 bits, this means all tested
 * labels end in octal zero:
 *
 *     000
 *     010
 *     020
 *     ...
 *     370
 *
 ******************************************************************************/

bool labelAllowedInCycle(uint16_t label) { return ((label & 0x07) == 0); }

void printCycleLabel(uint8_t label) {
  if (label < 0100)
    Serial.print('0');

  if (label < 0010)
    Serial.print('0');

  Serial.print(label, OCT);
}

/*
 * Advance to next label with bits 0,1,2 all zero.
 *
 * Because these are exactly the labels ending in octal 0,
 * the next eligible label is +010 octal.
 */
bool advanceCycleLabel() {
  labelCycleLabel += 0010;

  if (labelCycleLabel > 0377) {
    return false;
  }

  return true;
}

void startLabelCycle() {
  labelCycleActive = true;

  /*
   * First valid label = 000.
   */
  labelCycleLabel = 0000;

  /*
   * Start with all DATA bits high.
   */
  labelCycleOnes = true;

  /*
   * Cause first transmission immediately.
   */
  labelCycleLastTime = millis() - LABEL_CYCLE_INTERVAL;

  inputState = INPUT_LABEL;

  Serial.println();
  Serial.println(F("========================================"));
  Serial.println(F(" LABEL CYCLE STARTED"));
  Serial.println(F("========================================"));
  Serial.println();
  Serial.println(F("Label bits 0,1,2 must be ZERO."));
  Serial.println();
  Serial.println(F("Testing:"));
  Serial.println(F("  000"));
  Serial.println(F("  010"));
  Serial.println(F("  020"));
  Serial.println(F("  ..."));
  Serial.println(F("  370"));
  Serial.println();
  Serial.println(F("Skipping every label with bits 0,1 or 2 set."));
  Serial.println();
  Serial.println(F("Per label:"));
  Serial.println(F("  0xFFFFFF for 1 second"));
  Serial.println(F("  0x000000 for 1 second"));
  Serial.println();
  Serial.println(F("Press CTRL+C to abort."));
  Serial.println();
}

void stopLabelCycle() {
  if (!labelCycleActive)
    return;

  labelCycleActive = false;

  Serial.println(F("Label cycle stopped."));

  inputState = INPUT_LABEL;
}

void finishLabelCycle() {
  labelCycleActive = false;

  Serial.println();
  Serial.println(F("========================================"));
  Serial.println(F(" LABEL CYCLE COMPLETE"));
  Serial.println(F("========================================"));

  inputState = INPUT_LABEL;

  promptForState();
}

void serviceLabelCycle() {
  if (!labelCycleActive)
    return;

  unsigned long now = millis();

  if ((unsigned long)(now - labelCycleLastTime) < LABEL_CYCLE_INTERVAL) {
    return;
  }

  /*
   * Don't queue the next state until transmitter is completely idle.
   */
  if (transmitterBusy())
    return;

  /*
   * Safety check.
   *
   * Normally labelCycleLabel is always already valid because we
   * advance it in steps of octal 010.
   */
  if (!labelAllowedInCycle(labelCycleLabel)) {
    while (labelCycleLabel <= 0377 && !labelAllowedInCycle(labelCycleLabel)) {
      labelCycleLabel++;
    }

    if (labelCycleLabel > 0377) {
      finishLabelCycle();
      return;
    }
  }

  uint8_t label = (uint8_t)labelCycleLabel;

  /*
   * ALL 24 DATA BITS are either F or 0.
   *
   * No data bits are masked out.
   */
  uint32_t payload =
      labelCycleOnes ? LABEL_CYCLE_ONES_PAYLOAD : LABEL_CYCLE_ZERO_PAYLOAD;

  if (!queueWord(label, payload, false))
    return;

  Serial.print(F("Cycle label "));

  printCycleLabel(label);

  Serial.print(F("  data = "));

  if (labelCycleOnes) {
    Serial.println(F("0xFFFFFF"));
  } else {
    Serial.println(F("0x000000"));
  }

  labelCycleLastTime = now;

  /*
   * F just sent:
   *
   * stay on same label and send 0 next.
   */
  if (labelCycleOnes) {
    labelCycleOnes = false;

    return;
  }

  /*
   * 0 just sent:
   *
   * advance to next valid label and start again with F.
   */
  labelCycleOnes = true;

  if (!advanceCycleLabel()) {
    finishLabelCycle();
    return;
  }
}

/******************************************************************************
 *
 * CONTINUOUS WORD LOOP
 *
 ******************************************************************************/

void startWordLoopCapture() {
  if (labelCycleActive || wordLoopActive) {
    Serial.println(F("ERROR: another loop is already active."));
    return;
  }

  wordLoopCapture = true;
  inputState = INPUT_LABEL;

  Serial.println();
  Serial.println(F("========================================"));
  Serial.println(F(" WORD LOOP SETUP"));
  Serial.println(F("========================================"));
  Serial.println(F("Enter label and payload normally."));
  Serial.println(F("The completed word will repeat until CTRL+C."));
  Serial.println();

  promptForState();
}

void beginWordLoop(uint8_t label, uint32_t payload) {
  wordLoopLabel = label;
  wordLoopPayload = payload & 0x00FFFFFFUL;
  wordLoopCapture = false;
  wordLoopActive = true;
  inputState = INPUT_LABEL;

  Serial.println();
  Serial.println(F("========================================"));
  Serial.println(F(" WORD LOOP STARTED"));
  Serial.println(F("========================================"));
  Serial.print(F("Label:   "));
  printCycleLabel(wordLoopLabel);
  Serial.println();
  Serial.print(F("Payload: 0x"));
  if (wordLoopPayload < 0x100000UL) Serial.print('0');
  if (wordLoopPayload < 0x010000UL) Serial.print('0');
  if (wordLoopPayload < 0x001000UL) Serial.print('0');
  if (wordLoopPayload < 0x000100UL) Serial.print('0');
  if (wordLoopPayload < 0x000010UL) Serial.print('0');
  Serial.println(wordLoopPayload, HEX);
  Serial.println(F("Press CTRL+C to stop."));
}

void stopWordLoop() {
  if (!wordLoopActive && !wordLoopCapture)
    return;

  bool wasActive = wordLoopActive;
  wordLoopActive = false;
  wordLoopCapture = false;
  inputState = INPUT_LABEL;

  if (wasActive)
    Serial.println(F("Word loop stopped."));
  else
    Serial.println(F("Word loop setup cancelled."));
}

void serviceWordLoop() {
  if (!wordLoopActive)
    return;

  if (transmitterBusy())
    return;

  queueWord(wordLoopLabel, wordLoopPayload, false);
}

bool submitWord(uint8_t label, uint32_t payload) {
  payload &= 0x00FFFFFFUL;

  if (wordLoopCapture) {
    beginWordLoop(label, payload);
    return true;
  }

  return queueWord(label, payload);
}

/******************************************************************************
 *
 * PAYLOAD PACKERS
 *
 ******************************************************************************/

uint32_t buildLabel001Payload() {
  uint32_t p = 0;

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
   * bits 20..21 remain zero.
   */

  p |= ((uint32_t)label004.NORTH & 0x01UL) << 22;
  p |= ((uint32_t)label004.SOUTH & 0x01UL) << 23;

  return p & 0x00FFFFFFUL;
}

/******************************************************************************
 *
 * VALUE PARSER
 *
 ******************************************************************************/

bool parseValue(const char *s, uint32_t &value) {
  while (*s == ' ' || *s == '\t')
    s++;

  if (*s == '\0')
    return false;

  uint8_t base = 16;

  /*
   * 0b1010
   */
  if (s[0] == '0' && (s[1] == 'b' || s[1] == 'B')) {
    base = 2;
    s += 2;
  }

  /*
   * b1010
   *
   * "B" alone remains hexadecimal B.
   */
  else if ((s[0] == 'b' || s[0] == 'B') && s[1] != '\0') {
    base = 2;
    s++;
  }

  /*
   * 0x123456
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
 * PROMPTS
 *
 ******************************************************************************/

void promptForState() {
  switch (inputState) {
  case INPUT_LABEL:

    Serial.println();
    Serial.println(F("Enter ARINC 561 label in OCTAL (000..377)."));
    Serial.println(F("Prefix with e for explicit raw 24-bit mode."));
    Serial.println(F("Commands: LOOP, CYCLE, HELP"));
    Serial.println(F("Examples: 001, 004, e001, e377"));
    if (wordLoopCapture)
      Serial.print(F("loop label> "));
    else
      Serial.print(F("label> "));
    break;

  case INPUT_001_U1_0:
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
 * FINISH ENTRY
 *
 ******************************************************************************/

void finishEntry() {
  inputState = INPUT_LABEL;

  if (!wordLoopActive)
    promptForState();
}

/******************************************************************************
 *
 * PROCESS LABEL
 *
 ******************************************************************************/

void processLabel(const char *line) {
  while (*line == ' ' || *line == '\t')
    line++;

  bool explicitRaw = false;

  if (*line == 'e' || *line == 'E') {
    explicitRaw = true;
    line++;

    while (*line == ' ' || *line == '\t')
      line++;
  }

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
    promptForState();
    return;
  }

  currentLabel = (uint8_t)label;

  if (explicitRaw) {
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

  while (*line == ' ' || *line == '\t')
    line++;

  /*
   * Empty ENTER = zero.
   */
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
     * LABEL 001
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

    if (!submitWord(currentLabel, buildLabel001Payload())) {
      Serial.println(F("ERROR: transmitter queue busy."));
    }

    finishEntry();
    return;

    /**********************************************************************
     * LABEL 002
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
      Serial.println(F("ERROR: DIGIT1 is 2 bits."));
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

    if (!submitWord(currentLabel, buildLabel002Payload())) {
      Serial.println(F("ERROR: transmitter queue busy."));
    }

    finishEntry();
    return;

    /**********************************************************************
     * LABEL 004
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

    if (!submitWord(currentLabel, buildLabel004Payload())) {
      Serial.println(F("ERROR: transmitter queue busy."));
    }

    finishEntry();
    return;

    /**********************************************************************
     * RAW
     **********************************************************************/

  case INPUT_RAW24:

    if (v > 0xFFFFFFUL) {
      Serial.println(F("ERROR: value exceeds 24 bits."));
      promptForState();
      return;
    }

    if (!submitWord(currentLabel, v)) {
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

  Serial.println(F("Explicit raw mode:"));
  Serial.println(F("  e001"));
  Serial.println(F("  e004"));
  Serial.println(F("  e377"));
  Serial.println();

  Serial.println(F("ENTER alone = zero for current field."));
  Serial.println();

  Serial.println(F("CYCLE:"));
  Serial.println(F("  Only labels with bits 0,1,2 = 0."));
  Serial.println(F("  Equivalent octal labels:"));
  Serial.println(F("  000,010,020,...,370"));
  Serial.println();
  Serial.println(F("  Each receives:"));
  Serial.println(F("  0xFFFFFF for 1 second"));
  Serial.println(F("  0x000000 for 1 second"));
  Serial.println();

  Serial.println(F("LOOP:"));
  Serial.println(F("  Prompts for label and payload using the normal options."));
  Serial.println(F("  Repeats that word continuously until CTRL+C."));
  Serial.println();

  Serial.println(F("Commands:"));
  Serial.println(F("  HELP"));
  Serial.println(F("  RESET"));
  Serial.println(F("  LOOP"));
  Serial.println(F("  CYCLE"));
  Serial.println(F("  CTRL+C stops CYCLE/LOOP"));
}

/******************************************************************************
 *
 * PROCESS LINE
 *
 ******************************************************************************/

void processLine(char *line) {
  char *p = line;

  while (*p == ' ' || *p == '\t')
    p++;

  if (*p == '\0') {
    if (labelCycleActive || wordLoopActive)
      return;

    if (inputState == INPUT_LABEL) {
      promptForState();
    } else {
      processField("");
    }

    return;
  }

  if (strcmp(p, "LOOP") == 0 || strcmp(p, "loop") == 0) {
    if (!labelCycleActive && !wordLoopActive && !wordLoopCapture) {
      startWordLoopCapture();
    } else {
      Serial.println(F("A loop/cycle is already active."));
    }
    return;
  }

  if (strcmp(p, "CYCLE") == 0 || strcmp(p, "cycle") == 0) {
    if (!labelCycleActive && !wordLoopActive && !wordLoopCapture) {
      startLabelCycle();
    } else {
      Serial.println(F("A loop/cycle is already active."));
    }

    return;
  }

  if (strcmp(p, "RESET") == 0 || strcmp(p, "reset") == 0) {
    labelCycleActive = false;
    wordLoopActive = false;
    wordLoopCapture = false;

    inputState = INPUT_LABEL;

    Serial.println(F("Input reset."));

    promptForState();

    return;
  }

  if (strcmp(p, "?") == 0 || strcmp(p, "HELP") == 0 || strcmp(p, "help") == 0) {
    printHelp();

    if (!labelCycleActive && !wordLoopActive)
      promptForState();

    return;
  }

  if (labelCycleActive) {
    Serial.println(F("Label cycle active. Press CTRL+C to abort."));
    return;
  }

  if (wordLoopActive) {
    Serial.println(F("Word loop active. Press CTRL+C to stop."));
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
 * SERIAL
 *
 ******************************************************************************/

void handleLineTerminator() {
  inputBuffer[inputPosition] = '\0';

  processLine(inputBuffer);

  inputPosition = 0;
}

void serviceSerial() {
  while (Serial.available()) {
    char c = Serial.read();

    /*
     * CTRL+C (ETX) aborts CYCLE, continuous LOOP, or LOOP setup.
     */
    if ((uint8_t)c == 0x03) {
      inputPosition = 0;
      lastTerminatorWasCR = false;

      Serial.println(F("^C"));

      bool stoppedSomething = labelCycleActive || wordLoopActive || wordLoopCapture;

      stopLabelCycle();
      stopWordLoop();

      if (!stoppedSomething) {
        inputState = INPUT_LABEL;
        Serial.println(F("Input cancelled."));
      }

      promptForState();
      continue;
    }

    if (c == '\r') {
      Serial.println();
      handleLineTerminator();

      lastTerminatorWasCR = true;
      continue;
    }

    if (c == '\n') {
      if (lastTerminatorWasCR) {
        lastTerminatorWasCR = false;
        continue;
      }

      Serial.println();
      handleLineTerminator();
      continue;
    }

    lastTerminatorWasCR = false;

    if (c == 8 || c == 127) {
      if (inputPosition != 0) {
        inputPosition--;
        Serial.print(F("\b \b"));
      }
      continue;
    }

    if (inputPosition < INPUT_LENGTH - 1) {
      inputBuffer[inputPosition++] = c;
      Serial.write(c); // local echo for monitors that do not echo input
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

  digitalWrite(CLK_561_PIN, HIGH);

  digitalWrite(DTA_561_PIN, HIGH);

  digitalWrite(SYN_561_PIN, HIGH);

  clkState = true;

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

  Serial.println(F("CLOCK continuously ~11.494 kHz."));
  Serial.println();

  Serial.println(F("CYCLE tests only labels ending in octal 0:"));
  Serial.println(F("000, 010, 020 ... 370"));
  Serial.println(F("with FFFFFF first, then 000000."));
  Serial.println();

  Serial.println(F("LOOP repeats one entered word until CTRL+C."));
  Serial.println(F("CYCLE is also aborted with CTRL+C."));
  Serial.println();
  Serial.println(F("Enter ? for help."));

  inputState = INPUT_LABEL;

  promptForState();
}

/******************************************************************************
 *
 * LOOP
 *
 ******************************************************************************/

void loop() {
  serviceSerial();
  serviceLabelCycle();
  serviceWordLoop();
}