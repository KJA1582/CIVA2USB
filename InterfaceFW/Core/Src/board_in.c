#include "main.h"
#include "tim.h"
#include "arinc_rx.h"
#include "board_in.h"

#define MSU_PINS (MSU_V_Pin | MSU_W_Pin | MSU_e_Pin | MSU_f_Pin)
#define MSU_OFF 0U
#define MSU_STBY 1U
#define MSU_INVALID 7U

/* TIM2 counts us. 2 pulses per revolution */
#define TACH_US_RPM 30000000UL
/* Shorter periods are noise. Limits the reading to 7500 RPM */
#define TACH_MIN_US 4000UL

static volatile uint8_t msu;
/* STBY was touched since the last ALIGN, NAV or ATT. Only then can the selector be at OFF */
static volatile uint8_t off_possible = 1;
static volatile uint8_t test;
static volatile uint32_t tach_edge;
static volatile uint32_t tach_count;

/* Inputs are inverted by the FET: low = 28 V present */
static uint8_t read_msu(void)
{
  switch (~GPIOA->IDR & MSU_PINS)
  {
    case 0:
      return MSU_OFF;
    case MSU_V_Pin | MSU_W_Pin | MSU_e_Pin:
      return MSU_STBY;
    case MSU_W_Pin | MSU_e_Pin:
      return 2; /* ALIGN */
    case MSU_W_Pin:
      return 3; /* NAV */
    case MSU_W_Pin | MSU_f_Pin:
      return 4; /* ATT */
    default:
      return MSU_INVALID;
  }
}

static uint8_t read_test(void)
{
  return (GPIOA->IDR & TEST_Pin) ? 0U : 1U;
}

/* An edge during the callback has restarted the timer. That run decides then.
 * All contacts are open at OFF, but also between two positions or with a broken wire */
static void msu_stable(TIM_HandleTypeDef *htim)
{
  uint8_t value = read_msu();

  if (htim->Instance->CR1 & TIM_CR1_CEN)
    return;

  if (value == MSU_OFF && !off_possible)
  {
    value = MSU_INVALID;
  }
  else if (value > MSU_STBY && value != MSU_INVALID)
  {
    off_possible = 0;
  }
  msu = value;
}

static void test_stable(TIM_HandleTypeDef *htim)
{
  uint8_t value = read_test();

  if (!(htim->Instance->CR1 & TIM_CR1_CEN))
  {
    test = value;
  }
}

static void tach_capture(TIM_HandleTypeDef *htim)
{
  uint32_t edge = HAL_TIM_ReadCapturedValue(htim, TIM_CHANNEL_1);

  if (edge - tach_edge >= TACH_MIN_US)
  {
    tach_edge = edge;
    tach_count++;
  }
}

/* One pulse mode: the timer stops itself after the debounce time */
static void debounce_init(TIM_HandleTypeDef *htim, pTIM_CallbackTypeDef callback)
{
  if (HAL_TIM_RegisterCallback(htim, HAL_TIM_PERIOD_ELAPSED_CB_ID, callback) != HAL_OK)
  {
    Error_Handler();
  }
  SET_BIT(htim->Instance->CR1, TIM_CR1_OPM);
  __HAL_TIM_CLEAR_FLAG(htim, TIM_FLAG_UPDATE);
  __HAL_TIM_ENABLE_IT(htim, TIM_IT_UPDATE);
}

/* No HAL handle here: edges can arrive before MX_TIM6_Init has set it */
static void debounce_restart(TIM_TypeDef *tim)
{
  tim->CNT = 0;
  tim->CR1 |= TIM_CR1_CEN;
}

/* TIM6 debounces the selector, TIM7 the TEST button. Every edge restarts the time */
void HAL_GPIO_EXTI_Callback(uint16_t pin)
{
  if (pin == CLOCK_IN_Pin)
  {
    ArincRx_Clock();
  }
  else if (pin & MSU_PINS)
  {
    /* Contact V is closed at STBY only. Seen here even if the selector is turned fast */
    if (!(GPIOA->IDR & MSU_V_Pin))
    {
      off_possible = 1;
    }
    debounce_restart(TIM6);
  }
  else if (pin == TEST_Pin)
  {
    debounce_restart(TIM7);
  }
}

void BoardIn_Init(void)
{
  debounce_init(&htim6, msu_stable);
  debounce_init(&htim7, test_stable);
  msu = read_msu();
  test = read_test();
  debounce_restart(TIM6);
  debounce_restart(TIM7);

  /* Longest input filter, about 5 us */
  SET_BIT(htim2.Instance->CCMR1, TIM_CCMR1_IC1F);
  if (HAL_TIM_RegisterCallback(&htim2, HAL_TIM_IC_CAPTURE_CB_ID, tach_capture) != HAL_OK)
  {
    Error_Handler();
  }
  if (HAL_TIM_IC_Start_IT(&htim2, TIM_CHANNEL_1) != HAL_OK)
  {
    Error_Handler();
  }
}

/* Data byte of input report 4 */
uint8_t BoardIn_Switches(void)
{
  return (uint8_t)(test | (msu << 1));
}

/* Average since the last call. 0 if there was no pulse */
uint32_t BoardIn_FanRpm(void)
{
  static uint32_t last_edge;
  static uint32_t last_count;
  static uint8_t running;
  uint32_t edge;
  uint32_t span;
  uint32_t pulses;
  uint32_t rpm = 0;

  __disable_irq();
  edge = tach_edge;
  pulses = tach_count - last_count;
  __enable_irq();

  span = edge - last_edge;
  last_edge = edge;
  last_count += pulses;

  /* The first pulses after a standstill only set the start */
  if (running && pulses)
  {
    rpm = TACH_US_RPM / (span / pulses);
  }
  running = pulses != 0U;
  return rpm;
}
