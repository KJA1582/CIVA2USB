/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.h
  * @brief          : Header for main.c file.
  *                   This file contains the common defines of the application.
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

/* Define to prevent recursive inclusion -------------------------------------*/
#ifndef __MAIN_H
#define __MAIN_H

#ifdef __cplusplus
extern "C" {
#endif

/* Includes ------------------------------------------------------------------*/
#include "stm32f0xx_hal.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */

/* USER CODE END Includes */

/* Exported types ------------------------------------------------------------*/
/* USER CODE BEGIN ET */

/* USER CODE END ET */

/* Exported constants --------------------------------------------------------*/
/* USER CODE BEGIN EC */

/* USER CODE END EC */

/* Exported macro ------------------------------------------------------------*/
/* USER CODE BEGIN EM */

/* USER CODE END EM */

/* Exported functions prototypes ---------------------------------------------*/
void Error_Handler(void);

/* USER CODE BEGIN EFP */

/* USER CODE END EFP */

/* Private defines -----------------------------------------------------------*/
#define FAN_TACH_Pin GPIO_PIN_0
#define FAN_TACH_GPIO_Port GPIOA
#define MSU_V_Pin GPIO_PIN_1
#define MSU_V_GPIO_Port GPIOA
#define MSU_V_EXTI_IRQn EXTI0_1_IRQn
#define MSU_W_Pin GPIO_PIN_2
#define MSU_W_GPIO_Port GPIOA
#define MSU_W_EXTI_IRQn EXTI2_3_IRQn
#define MSU_e_Pin GPIO_PIN_3
#define MSU_e_GPIO_Port GPIOA
#define MSU_e_EXTI_IRQn EXTI2_3_IRQn
#define MSU_f_Pin GPIO_PIN_4
#define MSU_f_GPIO_Port GPIOA
#define MSU_f_EXTI_IRQn EXTI4_15_IRQn
#define TEST_Pin GPIO_PIN_5
#define TEST_GPIO_Port GPIOA
#define TEST_EXTI_IRQn EXTI4_15_IRQn
#define BACKLIGHT_Pin GPIO_PIN_6
#define BACKLIGHT_GPIO_Port GPIOA
#define BAT1_Pin GPIO_PIN_0
#define BAT1_GPIO_Port GPIOB
#define BAT2_Pin GPIO_PIN_1
#define BAT2_GPIO_Port GPIOB
#define WARN_Pin GPIO_PIN_2
#define WARN_GPIO_Port GPIOB
#define READY_NAV_Pin GPIO_PIN_10
#define READY_NAV_GPIO_Port GPIOB
#define PS_ON_Pin GPIO_PIN_11
#define PS_ON_GPIO_Port GPIOB
#define CLOCK_OUT_Pin GPIO_PIN_12
#define CLOCK_OUT_GPIO_Port GPIOB
#define SYNC_OUT_Pin GPIO_PIN_13
#define SYNC_OUT_GPIO_Port GPIOB
#define DATA_OUT_Pin GPIO_PIN_14
#define DATA_OUT_GPIO_Port GPIOB
#define CLOCK_IN_Pin GPIO_PIN_15
#define CLOCK_IN_GPIO_Port GPIOB
#define CLOCK_IN_EXTI_IRQn EXTI4_15_IRQn
#define FAN_PWM_Pin GPIO_PIN_8
#define FAN_PWM_GPIO_Port GPIOA
#define SYNC_IN_Pin GPIO_PIN_6
#define SYNC_IN_GPIO_Port GPIOB
#define DATA_IN_Pin GPIO_PIN_7
#define DATA_IN_GPIO_Port GPIOB
#define USB_PIN_Pin GPIO_PIN_8
#define USB_PIN_GPIO_Port GPIOB
#define DFU_BTN_Pin GPIO_PIN_9
#define DFU_BTN_GPIO_Port GPIOB

/* USER CODE BEGIN Private defines */

/* USER CODE END Private defines */

#ifdef __cplusplus
}
#endif

#endif /* __MAIN_H */
