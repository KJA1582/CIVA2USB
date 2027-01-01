#include "main.h"
#include "arinc_rx.h"

/* Labels bit reversed (sent MSB first). The CDU switches from 001 to 003 after INSERT, same layout */
#define LABEL_001_REV 0x80U
#define LABEL_003_REV 0xC0U

#define WORD_BITS 32U
/* SYNC may drop during the 8th label bit, as in our own output */
#define MARKER_BIT 7U

#define VALID (1UL << 31)

static volatile uint32_t control;

/* Called on the falling line edge of CLOCK_IN. GPIO is inverted by the FET: line = !pin */
void ArincRx_Clock(void)
{
  static uint32_t shift;
  static uint32_t count;
  uint32_t line = ~GPIOB->IDR;

  if (!(line & SYNC_IN_Pin) && count != MARKER_BIT)
  {
    count = 0;
    return;
  }
  /* Word complete, wait for the gap */
  if (count == WORD_BITS)
    return;

  shift >>= 1;
  if (line & DATA_IN_Pin)
  {
    shift |= 1UL << 31;
  }
  count++;

  if (count == WORD_BITS)
  {
    uint32_t label = shift & 0xFFU;

    if (label == LABEL_001_REV || label == LABEL_003_REV)
    {
      control = (shift >> 8) | VALID;
    }
  }
}

/* Latest 24 bit payload of label 001 or 003. Returns 0 until the first word */
uint8_t ArincRx_Control(uint32_t *payload)
{
  uint32_t value = control;

  *payload = value & 0xFFFFFFUL;
  return (value & VALID) != 0U;
}
