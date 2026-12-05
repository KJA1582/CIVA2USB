#ifndef BOOT_CFG_H
#define BOOT_CFG_H

#define FLASH_BASE_ADDR  0x08000000UL
#define FLASH_TOTAL      0x20000UL      /* F072CB, 128 KB */
#define BL_SIZE          0x6000UL       /* 24 KB, adjust in 4 KB steps after the first build */
#define APP_BASE         (FLASH_BASE_ADDR + BL_SIZE)
#define APP_SIZE         (FLASH_TOTAL - BL_SIZE)
#define PAGE_SZ          2048UL
#define SRAM_START_ADDR  0x20000000UL
#define SRAM_END_ADDR    0x20004000UL   /* 16 KB */
#define DFU_MAGIC        0xB007DF00UL   /* in RTC->BKP0R, written by the app */

#endif /* BOOT_CFG_H */