#include "main.h"
#include "tim.h"
#include "arinc_tx.h"
#include "cdu_hid.h"

#define RID_LABEL_001 6U
#define RID_LABEL_004 7U
#define RID_LABEL_002 8U
#define RID_BOARD 9U
#define RID_SYSTEM 10U

#define DFU_MAGIC 0xB007DF00UL

/* Counts per ms, 0 to 100 % in about 150 ms (cold lamp inrush) */
#define BACKLIGHT_STEP 7U

static volatile uint8_t dfu_request;
static volatile uint32_t backlight_target;

static void set_output(uint16_t pin, uint32_t on)
{
  /* All outputs are on GPIOB. BSRR write, safe against the ARINC ISR */
  HAL_GPIO_WritePin(GPIOB, pin, on ? GPIO_PIN_SET : GPIO_PIN_RESET);
}

/* TIM1 output polarity is low, so the compare value is the duty at the fan pin */
static void set_fan(uint32_t percent)
{
  if (percent > 100U)
  {
    percent = 100U;
  }
  __HAL_TIM_SET_COMPARE(&htim1, TIM_CHANNEL_1, percent * (__HAL_TIM_GET_AUTORELOAD(&htim1) + 1U) / 100U);
}

static void set_board(const uint8_t *report)
{
  set_output(BAT1_Pin, report[1] & 0x01U);
  set_output(BAT2_Pin, report[1] & 0x02U);
  set_output(WARN_Pin, report[1] & 0x04U);
  set_output(READY_NAV_Pin, report[1] & 0x08U);
  set_output(PS_ON_Pin, report[1] & 0x10U);
  backlight_target = report[2] * (__HAL_TIM_GET_AUTORELOAD(&htim3) + 1U) / 255U;
  set_fan(report[3]);
}

/* Ramps up, switches down immediately */
static void backlight_poll(void)
{
  static uint32_t last;
  uint32_t now = HAL_GetTick();
  uint32_t duty;
  uint32_t target;

  if (now == last)
  {
    return;
  }
  last = now;
  duty = __HAL_TIM_GET_COMPARE(&htim3, TIM_CHANNEL_1);
  target = backlight_target;
  if (target > duty + BACKLIGHT_STEP)
  {
    duty += BACKLIGHT_STEP;
  }
  else
  {
    duty = target;
  }
  __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_1, duty);
}

/* Fan starts at full speed, backlight off */
void CduHid_Init(void)
{
  set_fan(100U);
  __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_1, 0U);
  if (HAL_TIM_PWM_Start(&htim1, TIM_CHANNEL_1) != HAL_OK)
  {
    Error_Handler();
  }
  if (HAL_TIM_PWM_Start(&htim3, TIM_CHANNEL_1) != HAL_OK)
  {
    Error_Handler();
  }
}

/* Called in USB interrupt. report[0] is the report ID */
void CduHid_Receive(const uint8_t *report)
{
  uint32_t data = (uint32_t)report[1] | ((uint32_t)report[2] << 8) | ((uint32_t)report[3] << 16);

  switch (report[0])
  {
  case RID_LABEL_001:
    ArincTx_Send(ARINC_L001, ((uint32_t)(report[1] & 0x1FU) << 9)          /* REMOTE .. INSERT */
                                 | ((uint32_t)report[2] << 14)             /* TO, FROM */
                                 | ((uint32_t)(report[1] & 0x20U) << 18)); /* ALERT */
    break;

  case RID_LABEL_002:
    ArincTx_Send(ARINC_L002, data);
    break;

  case RID_LABEL_004:
    ArincTx_Send(ARINC_L004, data & 0xCFFFFFUL);
    break;

  case RID_BOARD:
    set_board(report);
    break;

  case RID_SYSTEM:
    if (report[1] & 0x01U)
    {
      dfu_request = 1;
    }
    break;

  default:
    break;
  }
}

void CduHid_Poll(void)
{
  backlight_poll();
  if (!dfu_request)
  {
    return;
  }
  HAL_Delay(50); /* let the control transfer finish */
  HAL_GPIO_WritePin(USB_PIN_GPIO_Port, USB_PIN_Pin, GPIO_PIN_RESET);
  HAL_Delay(200);
  HAL_PWR_EnableBkUpAccess();
  RTC->BKP0R = DFU_MAGIC;
  NVIC_SystemReset();
}
