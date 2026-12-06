#ifndef BOOT_CFG_H
#define BOOT_CFG_H

#define FLASH_BASE_ADDR   0x08000000UL
#define FLASH_TOTAL       0x20000UL
#define BL_SIZE           0x7000UL
#define APP_BASE          (FLASH_BASE_ADDR + BL_SIZE)
#define APP_SIZE          (FLASH_TOTAL - BL_SIZE)
#define APP_PAGE_SIZE     0x800UL

#define SRAM_BASE_ADDR    0x20000000UL
#define SRAM_END_ADDR     0x20004000UL

#define DFU_MAGIC         0xB007DF00UL

#define BL_RESET_QUIET_MS 500UL
#define BL_PIN_LOW_MS     200UL

_Static_assert((BL_SIZE % 0x1000UL) == 0, "BL_SIZE must be a multiple of 4 KB");

#endif