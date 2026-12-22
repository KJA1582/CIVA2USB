#include "main.h"
#include "arinc_tx.h"
#include "cdu_hid.h"

#define RID_LABEL_001 6U
#define RID_LABEL_004 7U
#define RID_LABEL_002 8U
#define RID_SYSTEM 10U

#define DFU_MAGIC 0xB007DF00UL

static volatile uint8_t dfu_request;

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