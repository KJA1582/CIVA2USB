/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : usbd_custom_hid_if.c
  * @version        : v2.0_Cube
  * @brief          : USB Device Custom HID interface file.
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */

/* Includes ------------------------------------------------------------------*/
#include "usbd_custom_hid_if.h"

/* USER CODE BEGIN INCLUDE */
#include "cdu_hid.h"
/* USER CODE END INCLUDE */

/* Private typedef -----------------------------------------------------------*/
/* Private define ------------------------------------------------------------*/
/* Private macro -------------------------------------------------------------*/

/* USER CODE BEGIN PV */
/* Private variables ---------------------------------------------------------*/

/* USER CODE END PV */

/** @addtogroup STM32_USB_OTG_DEVICE_LIBRARY
  * @brief Usb device.
  * @{
  */

/** @addtogroup USBD_CUSTOM_HID
  * @{
  */

/** @defgroup USBD_CUSTOM_HID_Private_TypesDefinitions USBD_CUSTOM_HID_Private_TypesDefinitions
  * @brief Private types.
  * @{
  */

/* USER CODE BEGIN PRIVATE_TYPES */

/* USER CODE END PRIVATE_TYPES */

/**
  * @}
  */

/** @defgroup USBD_CUSTOM_HID_Private_Defines USBD_CUSTOM_HID_Private_Defines
  * @brief Private defines.
  * @{
  */

/* USER CODE BEGIN PRIVATE_DEFINES */

/* USER CODE END PRIVATE_DEFINES */

/**
  * @}
  */

/** @defgroup USBD_CUSTOM_HID_Private_Macros USBD_CUSTOM_HID_Private_Macros
  * @brief Private macros.
  * @{
  */

/* USER CODE BEGIN PRIVATE_MACRO */

/* USER CODE END PRIVATE_MACRO */

/**
  * @}
  */

/** @defgroup USBD_CUSTOM_HID_Private_Variables USBD_CUSTOM_HID_Private_Variables
  * @brief Private variables.
  * @{
  */

/** Usb HID report descriptor. */
__ALIGN_BEGIN static uint8_t CUSTOM_HID_ReportDesc_FS[USBD_CUSTOM_HID_REPORT_DESC_SIZE] __ALIGN_END =
{
  /* USER CODE BEGIN 0 */
    /* CDU interface */
  0x06, 0x00, 0xFF,             /* Usage Page (0xFF00 Vendor Defined) */
  0x09, 0x01,                   /* Usage (0x01) */
  0xA1, 0x01,                   /* Collection (Application) */

    /* Input report ID 1 - CDU status, 4 bytes */
    0x85, 0x01,                   /* Report ID (1) */

    /* Keypad 0-9 and TEST key (ARINC) (Button 1..11) (1 bit x 11) */
    0x05, 0x09,                   /* Usage Page (0x09 Button) */
    0x19, 0x01,                   /* Usage Minimum (0x01 Button 1) */
    0x29, 0x0B,                   /* Usage Maximum (0x0B Button 11) */
    0x15, 0x00,                   /* Logical Minimum (0) */
    0x25, 0x01,                   /* Logical Maximum (1) */
    0x75, 0x01,                   /* Report Size (1) */
    0x95, 0x0B,                   /* Report Count (11) */
    0x81, 0x02,                   /* Input (Data,Var,Abs) */

    /* HOLD REMOTE WPT_CHG AUTO_MAN (Button 12..15) (1 bit x 4) */
    0x19, 0x0C,                   /* Usage Minimum (0x0C Button 12) */
    0x29, 0x0F,                   /* Usage Maximum (0x0F Button 15) */
    0x95, 0x04,                   /* Report Count (4) */
    0x81, 0x02,                   /* Input (Data,Var,Abs) */

    /* Pad (1 bit) */
    0x25, 0x00,                   /* Logical Maximum (0) */
    0x95, 0x01,                   /* Report Count (1) */
    0x81, 0x03,                   /* Input (Const,Var,Abs) */

    /* WPT SEL (0-9) (4 bit x 1) */
    0x06, 0x00, 0xFF,             /* Usage Page (0xFF00 Vendor Defined) */
    0x09, 0x15,                   /* Usage (0x15) */
    0x25, 0x09,                   /* Logical Maximum (9) */
    0x75, 0x04,                   /* Report Size (4) */
    0x81, 0x02,                   /* Input (Data,Var,Abs) */

    /* DATA SEL (0-7) (3 bit x 1) */
    0x09, 0x16,                   /* Usage (0x16) */
    0x25, 0x07,                   /* Logical Maximum (7) */
    0x75, 0x03,                   /* Report Size (3) */
    0x81, 0x02,                   /* Input (Data,Var,Abs) */

    /* Auto padding (1 bit) */
    0x25, 0x00,                   /* Logical Maximum (0) */
    0x75, 0x01,                   /* Report Size (1) */
    0x81, 0x03,                   /* Input (Const,Var,Abs) */

    /* Input report ID 2 - ARINC label 004 left insert display, 4 bytes */
    0x85, 0x02,                   /* Report ID (2) */

    /* Digits 5..1 (nibble 0 = digit 5) (4 bit x 5) */
    0x09, 0x21,                   /* Usage (0x21) */
    0x25, 0x0F,                   /* Logical Maximum (15) */
    0x75, 0x04,                   /* Report Size (4) */
    0x95, 0x05,                   /* Report Count (5) */
    0x81, 0x02,                   /* Input (Data,Var,Abs) */

    /* Pad (2 bit) */
    0x25, 0x00,                   /* Logical Maximum (0) */
    0x75, 0x01,                   /* Report Size (1) */
    0x95, 0x02,                   /* Report Count (2) */
    0x81, 0x03,                   /* Input (Const,Var,Abs) */

    /* NORTH SOUTH (1 bit x 2) */
    0x19, 0x22,                   /* Usage Minimum (0x22) */
    0x29, 0x23,                   /* Usage Maximum (0x23) */
    0x25, 0x01,                   /* Logical Maximum (1) */
    0x81, 0x02,                   /* Input (Data,Var,Abs) */

    /* Input report ID 3 - ARINC label 002 right insert display, 4 bytes */
    0x85, 0x03,                   /* Report ID (3) */

    /* Digits 6..2 (nibble 0 = digit 6) (4 bit x 5) */
    0x09, 0x31,                   /* Usage (0x31) */
    0x25, 0x0F,                   /* Logical Maximum (15) */
    0x75, 0x04,                   /* Report Size (4) */
    0x95, 0x05,                   /* Report Count (5) */
    0x81, 0x02,                   /* Input (Data,Var,Abs) */

    /* Digit 1 (0 1 8 blank) (2 bit x 1) */
    0x09, 0x32,                   /* Usage (0x32) */
    0x25, 0x03,                   /* Logical Maximum (3) */
    0x75, 0x02,                   /* Report Size (2) */
    0x95, 0x01,                   /* Report Count (1) */
    0x81, 0x02,                   /* Input (Data,Var,Abs) */

    /* EAST WEST (1 bit x 2) */
    0x19, 0x33,                   /* Usage Minimum (0x33) */
    0x29, 0x34,                   /* Usage Maximum (0x34) */
    0x25, 0x01,                   /* Logical Maximum (1) */
    0x75, 0x01,                   /* Report Size (1) */
    0x95, 0x02,                   /* Report Count (2) */
    0x81, 0x02,                   /* Input (Data,Var,Abs) */

    /* Input report ID 4 - Board switches, 2 bytes */
    0x85, 0x04,                   /* Report ID (4) */

    /* TEST switch (28 V line) (1 bit x 1) */
    0x09, 0x41,                   /* Usage (0x41) */
    0x95, 0x01,                   /* Report Count (1) */
    0x81, 0x02,                   /* Input (Data,Var,Abs) */

    /* MSU position (0 OFF .. 4 ATT, 5-7 invalid) (3 bit x 1) */
    0x09, 0x42,                   /* Usage (0x42) */
    0x25, 0x07,                   /* Logical Maximum (7) */
    0x75, 0x03,                   /* Report Size (3) */
    0x81, 0x02,                   /* Input (Data,Var,Abs) */

    /* Auto padding (4 bit) */
    0x25, 0x00,                   /* Logical Maximum (0) */
    0x75, 0x01,                   /* Report Size (1) */
    0x95, 0x04,                   /* Report Count (4) */
    0x81, 0x03,                   /* Input (Const,Var,Abs) */

    /* Input report ID 5 - Fan status, 3 bytes */
    0x85, 0x05,                   /* Report ID (5) */

    /* Fan RPM (16 bit x 1) */
    0x09, 0x51,                   /* Usage (0x51) */
    0x27, 0xFF, 0xFF, 0x00, 0x00, /* Logical Maximum (65535) */
    0x75, 0x10,                   /* Report Size (16) */
    0x95, 0x01,                   /* Report Count (1) */
    0x81, 0x02,                   /* Input (Data,Var,Abs) */

    /* Output report ID 6 - ARINC label 001, 3 bytes */
    0x85, 0x06,                   /* Report ID (6) */

    /* REMOTE BLOCK_INSERT_IN_POS EXIT_INSERT HOLD INSERT ALERT (1 bit x 6) */
    0x19, 0x61,                   /* Usage Minimum (0x61) */
    0x29, 0x66,                   /* Usage Maximum (0x66) */
    0x25, 0x01,                   /* Logical Maximum (1) */
    0x75, 0x01,                   /* Report Size (1) */
    0x95, 0x06,                   /* Report Count (6) */
    0x91, 0x02,                   /* Output (Data,Var,Abs) */

    /* Pad (2 bit) */
    0x25, 0x00,                   /* Logical Maximum (0) */
    0x95, 0x02,                   /* Report Count (2) */
    0x91, 0x03,                   /* Output (Const,Var,Abs) */

    /* TO digit (4 bit x 1) */
    0x09, 0x67,                   /* Usage (0x67) */
    0x25, 0x0F,                   /* Logical Maximum (15) */
    0x75, 0x04,                   /* Report Size (4) */
    0x95, 0x01,                   /* Report Count (1) */
    0x91, 0x02,                   /* Output (Data,Var,Abs) */

    /* FROM digit (4 bit x 1) */
    0x09, 0x68,                   /* Usage (0x68) */
    0x91, 0x02,                   /* Output (Data,Var,Abs) */

    /* Output report ID 7 - ARINC label 004 left display, 4 bytes */
    0x85, 0x07,                   /* Report ID (7) */

    /* Digits 5..1 (nibble 0 = digit 5) (4 bit x 5) */
    0x09, 0x71,                   /* Usage (0x71) */
    0x95, 0x05,                   /* Report Count (5) */
    0x91, 0x02,                   /* Output (Data,Var,Abs) */

    /* Pad (2 bit) */
    0x25, 0x00,                   /* Logical Maximum (0) */
    0x75, 0x01,                   /* Report Size (1) */
    0x95, 0x02,                   /* Report Count (2) */
    0x91, 0x03,                   /* Output (Const,Var,Abs) */

    /* NORTH SOUTH (1 bit x 2) */
    0x19, 0x72,                   /* Usage Minimum (0x72) */
    0x29, 0x73,                   /* Usage Maximum (0x73) */
    0x25, 0x01,                   /* Logical Maximum (1) */
    0x91, 0x02,                   /* Output (Data,Var,Abs) */

    /* Output report ID 8 - ARINC label 002 right display, 4 bytes */
    0x85, 0x08,                   /* Report ID (8) */

    /* Digits 6..2 (nibble 0 = digit 6) (4 bit x 5) */
    0x09, 0x81,                   /* Usage (0x81) */
    0x25, 0x0F,                   /* Logical Maximum (15) */
    0x75, 0x04,                   /* Report Size (4) */
    0x95, 0x05,                   /* Report Count (5) */
    0x91, 0x02,                   /* Output (Data,Var,Abs) */

    /* Digit 1 (0 1 8 blank) (2 bit x 1) */
    0x09, 0x82,                   /* Usage (0x82) */
    0x25, 0x03,                   /* Logical Maximum (3) */
    0x75, 0x02,                   /* Report Size (2) */
    0x95, 0x01,                   /* Report Count (1) */
    0x91, 0x02,                   /* Output (Data,Var,Abs) */

    /* EAST WEST (1 bit x 2) */
    0x19, 0x83,                   /* Usage Minimum (0x83) */
    0x29, 0x84,                   /* Usage Maximum (0x84) */
    0x25, 0x01,                   /* Logical Maximum (1) */
    0x75, 0x01,                   /* Report Size (1) */
    0x95, 0x02,                   /* Report Count (2) */
    0x91, 0x02,                   /* Output (Data,Var,Abs) */

    /* Output report ID 9 - Board outputs, 4 bytes */
    0x85, 0x09,                   /* Report ID (9) */

    /* BAT1 BAT2 WARN READY_NAV (1 bit x 4) */
    0x19, 0x91,                   /* Usage Minimum (0x91) */
    0x29, 0x94,                   /* Usage Maximum (0x94) */
    0x95, 0x04,                   /* Report Count (4) */
    0x91, 0x02,                   /* Output (Data,Var,Abs) */

    /* PS_ON (1 bit x 1) */
    0x09, 0x95,                   /* Usage (0x95) */
    0x95, 0x01,                   /* Report Count (1) */
    0x91, 0x02,                   /* Output (Data,Var,Abs) */

    /* Pad (3 bit) */
    0x25, 0x00,                   /* Logical Maximum (0) */
    0x95, 0x03,                   /* Report Count (3) */
    0x91, 0x03,                   /* Output (Const,Var,Abs) */

    /* Backlight (8 bit x 1) */
    0x09, 0x96,                   /* Usage (0x96) */
    0x26, 0xFF, 0x00,             /* Logical Maximum (255) */
    0x75, 0x08,                   /* Report Size (8) */
    0x95, 0x01,                   /* Report Count (1) */
    0x91, 0x02,                   /* Output (Data,Var,Abs) */

    /* Fan PWM (0-100 %) (8 bit x 1) */
    0x09, 0x97,                   /* Usage (0x97) */
    0x25, 0x64,                   /* Logical Maximum (100) */
    0x91, 0x02,                   /* Output (Data,Var,Abs) */

    /* Feature report ID 10 - System, 2 bytes */
    0x85, 0x0A,                   /* Report ID (10) */

    /* Enter bootloader (1 bit x 1) */
    0x09, 0xA1,                   /* Usage (0xA1) */
    0x25, 0x01,                   /* Logical Maximum (1) */
    0x75, 0x01,                   /* Report Size (1) */
    0xB1, 0x02,                   /* Feature (Data,Var,Abs) */

    /* Auto padding (7 bit) */
    0x25, 0x00,                   /* Logical Maximum (0) */
    0x95, 0x07,                   /* Report Count (7) */
    0xB1, 0x03,                   /* Feature (Const,Var,Abs) */
  /* USER CODE END 0 */
  0xC0    /*     END_COLLECTION	             */
};

/* USER CODE BEGIN PRIVATE_VARIABLES */

/* USER CODE END PRIVATE_VARIABLES */

/**
  * @}
  */

/** @defgroup USBD_CUSTOM_HID_Exported_Variables USBD_CUSTOM_HID_Exported_Variables
  * @brief Public variables.
  * @{
  */
extern USBD_HandleTypeDef hUsbDeviceFS;

/* USER CODE BEGIN EXPORTED_VARIABLES */

/* USER CODE END EXPORTED_VARIABLES */
/**
  * @}
  */

/** @defgroup USBD_CUSTOM_HID_Private_FunctionPrototypes USBD_CUSTOM_HID_Private_FunctionPrototypes
  * @brief Private functions declaration.
  * @{
  */

static int8_t CUSTOM_HID_Init_FS(void);
static int8_t CUSTOM_HID_DeInit_FS(void);
static int8_t CUSTOM_HID_OutEvent_FS(uint8_t *report);

/**
  * @}
  */

USBD_CUSTOM_HID_ItfTypeDef USBD_CustomHID_fops_FS =
{
  CUSTOM_HID_ReportDesc_FS,
  CUSTOM_HID_Init_FS,
  CUSTOM_HID_DeInit_FS,
  CUSTOM_HID_OutEvent_FS
};

/** @defgroup USBD_CUSTOM_HID_Private_Functions USBD_CUSTOM_HID_Private_Functions
  * @brief Private functions.
  * @{
  */

/* Private functions ---------------------------------------------------------*/

/**
  * @brief  Initializes the CUSTOM HID media low layer
  * @retval USBD_OK if all operations are OK else USBD_FAIL
  */
static int8_t CUSTOM_HID_Init_FS(void)
{
  /* USER CODE BEGIN 4 */
  return (USBD_OK);
  /* USER CODE END 4 */
}

/**
  * @brief  DeInitializes the CUSTOM HID media low layer
  * @retval USBD_OK if all operations are OK else USBD_FAIL
  */
static int8_t CUSTOM_HID_DeInit_FS(void)
{
  /* USER CODE BEGIN 5 */
  return (USBD_OK);
  /* USER CODE END 5 */
}

/**
  * @brief  Manage the CUSTOM HID class events
  * @param  report: The received report
  * @retval USBD_OK if all operations are OK else USBD_FAIL
  */
static int8_t CUSTOM_HID_OutEvent_FS(uint8_t *report)
{
  /* USER CODE BEGIN 6 */
  CduHid_Receive(report);
  if (USBD_CUSTOM_HID_ReceivePacket(&hUsbDeviceFS) != (uint8_t)USBD_OK)
  {
    return -1;
  }
  return (USBD_OK);
  /* USER CODE END 6 */
}

/* USER CODE BEGIN 7 */
/**
  * @brief  Send the report to the Host
  * @param  report: The report to be sent
  * @param  len: The report length
  * @retval USBD_OK if all operations are OK else USBD_FAIL
  */
/*
static int8_t USBD_CUSTOM_HID_SendReport_FS(uint8_t *report, uint16_t len)
{
  return USBD_CUSTOM_HID_SendReport(&hUsbDeviceFS, report, len);
}
*/
/* USER CODE END 7 */

/* USER CODE BEGIN PRIVATE_FUNCTIONS_IMPLEMENTATION */

/* USER CODE END PRIVATE_FUNCTIONS_IMPLEMENTATION */
/**
  * @}
  */

/**
  * @}
  */

/**
  * @}
  */
