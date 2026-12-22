#include "main.h"
#include "tim.h"
#include "arinc_tx.h"

#define SET(pin) ((uint32_t)(pin))
#define CLR(pin) ((uint32_t)(pin) << 16)

/* Labels 001, 002, 004, bit reversed (sent MSB first) */
static const uint8_t label_rev[ARINC_LABELS] = {0x80, 0x40, 0x20};

static volatile uint32_t word[ARINC_LABELS];
static volatile uint8_t pending;

/* Half bit tick. GPIO is inverted by the FET: line = !pin */
static void tx_tick(TIM_HandleTypeDef *htim)
{
  static uint32_t shift;
  static uint8_t left;
  static uint8_t active;
  static uint8_t clk = 1;

  (void)htim;
  clk ^= 1U;

  if (clk == 0)
  {
    if (active && left == 0)
    {
      active = 0;
    }
    else if (!active && pending)
    {
      for (uint32_t i = 0; i < ARINC_LABELS; i++)
      {
        if (pending & (1U << i))
        {
          pending &= (uint8_t)~(1U << i);
          shift = word[i];
          left = 32;
          active = 1;
          break;
        }
      }
    }

    if (active)
    {
      GPIOB->BSRR = CLR(CLOCK_OUT_Pin) | CLR(SYNC_OUT_Pin)
                    | ((shift & 1U) ? CLR(DATA_OUT_Pin) : SET(DATA_OUT_Pin));
    }
    else
    {
      GPIOB->BSRR = CLR(CLOCK_OUT_Pin) | SET(SYNC_OUT_Pin) | SET(DATA_OUT_Pin);
    }
  }
  else
  {
    uint32_t bsrr = SET(CLOCK_OUT_Pin);

    if (active)
    {
      /* SYNC marker on the 8th label bit */
      if (left == 25)
      {
        bsrr |= SET(SYNC_OUT_Pin);
      }
      shift >>= 1;
      left--;
    }
    GPIOB->BSRR = bsrr;
  }
}

void ArincTx_Init(void)
{
  if (HAL_TIM_RegisterCallback(&htim14, HAL_TIM_PERIOD_ELAPSED_CB_ID, tx_tick) != HAL_OK)
  {
    Error_Handler();
  }
  if (HAL_TIM_Base_Start_IT(&htim14) != HAL_OK)
  {
    Error_Handler();
  }
}

/* A newer payload replaces an unsent one of the same label */
void ArincTx_Send(arinc_label_t label, uint32_t payload)
{
  word[label] = (payload << 8) | label_rev[label];
  __disable_irq();
  pending |= (uint8_t)(1U << label);
  __enable_irq();
}