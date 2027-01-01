#include <string.h>
#include "main.h"
#include "tim.h"
#include "arinc_rx.h"
#include "arinc_tx.h"
#include "board_in.h"
#include "cdu_hid.h"
#include "usbd_customhid.h"

#define RID_CDU 1U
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

/* Key codes of label 001 */
#define KEY_TEST 0x10U
#define KEY_0 0x20U
#define KEY_9 0x29U

/* Reports 1, 4 and 5 repeat at this rate, so a host that opens the device late gets the state */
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

/* Payload of label 001 to input report 1. Returns 1 on change */
static uint8_t cdu_update(uint8_t *report, uint32_t payload)
{
  uint32_t key = (payload >> 14) & 0x3FU;
  uint32_t wpt = (payload >> 9) & 0x0FU;
  uint32_t bits = 0;
  uint8_t data[3];

  if (key >= KEY_0 && key <= KEY_9)
  {
    bits = 1UL << (key - KEY_0);
  }
  else if (key == KEY_TEST)
  {
    bits = 1UL << 10;
  }
  bits |= ((payload >> 3) & 1U) << 11;  /* HOLD */
  bits |= (payload & 1U) << 12;         /* REMOTE */
  bits |= ((payload >> 13) & 1U) << 13; /* WPT_CHG */
  bits |= ((payload >> 5) & 1U) << 14;  /* AUTO_MAN */

  /* Not a digit: keep the last position */
  if (wpt > 9U)
  {
    wpt = report[3] & 0x0FU;
  }
  data[0] = (uint8_t)bits;
  data[1] = (uint8_t)(bits >> 8);
  data[2] = (uint8_t)(wpt | (((payload >> 6) & 7U) << 4)); /* DATA SEL */

  if (memcmp(&report[1], data, sizeof(data)) == 0)
  {
    return 0;
  }
  memcpy(&report[1], data, sizeof(data));
  return 1;
}

/* CDU status and switches go out on change, all reports every STATUS_MS. A busy endpoint is retried.
 * No CDU status before the first ARINC word */
static void inputs_poll(void)
{
  static uint8_t cdu[4] = {RID_CDU};
  static uint8_t cdu_due;
  static uint8_t switches[2] = {RID_SWITCHES};
  static uint8_t fan[3] = {RID_FAN};
  static uint8_t switches_due;
  static uint8_t fan_due;
  static uint32_t last;
  uint8_t state = BoardIn_Switches();
  uint32_t payload;
  uint8_t cdu_valid = ArincRx_Control(&payload);

  if (cdu_valid && cdu_update(cdu, payload))
  {
    cdu_due = 1;
  }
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
    cdu_due = cdu_valid;
    switches_due = 1;
    fan_due = 1;
  }
  if (cdu_due && send_report(cdu, sizeof(cdu)))
  {
    cdu_due = 0;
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
