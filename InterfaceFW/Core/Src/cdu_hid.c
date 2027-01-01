#include "main.h"
#include "tim.h"
#include "arinc_tx.h"
#include "board_in.h"
#include "cdu_hid.h"
#include "usbd_customhid.h"

#define RID_SWITCHES 4U
#define RID_FAN 5U
#define RID_LABEL_001 6U
#define RID_LABEL_004 7U
#define RID_LABEL_002 8U
#define RID_BOARD 9U
#define RID_SYSTEM 10U

#define DFU_MAGIC 0xB007DF00UL

/* Counts per ms, 0 to 100 % in about 150 ms (cold lamp inrush) */
#define BACKLIGHT_STEP 7U

/* Reports 4 and 5 repeat at this rate, so a host that opens the device late gets the state */
#define STATUS_MS 500U

extern USBD_HandleTypeDef hUsbDeviceFS;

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

static uint8_t send_report(uint8_t *report, uint16_t len)
{
  uint8_t sent = 0;

  /* The USB interrupt changes the same endpoint state */
  HAL_NVIC_DisableIRQ(USB_IRQn);
  if (hUsbDeviceFS.dev_state == USBD_STATE_CONFIGURED)
  {
    sent = USBD_CUSTOM_HID_SendReport(&hUsbDeviceFS, report, len) == (uint8_t)USBD_OK;
  }
  HAL_NVIC_EnableIRQ(USB_IRQn);
  return sent;
}

/* Switches go out on change, both reports every STATUS_MS. A busy endpoint is retried */
static void inputs_poll(void)
{
  static uint8_t switches[2] = {RID_SWITCHES};
  static uint8_t fan[3] = {RID_FAN};
  static uint8_t switches_due;
  static uint8_t fan_due;
  static uint32_t last;
  uint8_t state = BoardIn_Switches();

  if (state != switches[1])
  {
    switches[1] = state;
    switches_due = 1;
  }
  if (HAL_GetTick() - last >= STATUS_MS)
  {
    uint32_t rpm = BoardIn_FanRpm();

    last = HAL_GetTick();
    fan[1] = (uint8_t)rpm;
    fan[2] = (uint8_t)(rpm >> 8);
    switches_due = 1;
    fan_due = 1;
  }
  if (switches_due && send_report(switches, sizeof(switches)))
  {
    switches_due = 0;
  }
  if (fan_due && send_report(fan, sizeof(fan)))
  {
    fan_due = 0;
  }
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
  inputs_poll();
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
