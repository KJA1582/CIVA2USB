#ifndef VDISK_H
#define VDISK_H

#include <stdint.h>
#include "boot_cfg.h"

#define VD_SECTOR_SIZE    512UL
#define VD_SECTORS        4096UL
#define VD_SPC            4UL
#define VD_FATS           2UL
#define VD_FAT_SECTORS    3UL
#define VD_ROOT_ENTRIES   64UL
#define VD_FAT_START      1UL
#define VD_ROOT_START     (VD_FAT_START + VD_FATS * VD_FAT_SECTORS)
#define VD_ROOT_SECTORS   (VD_ROOT_ENTRIES * 32UL / VD_SECTOR_SIZE)
#define VD_DATA_START     (VD_ROOT_START + VD_ROOT_SECTORS)
#define VD_CLUSTERS       ((VD_SECTORS - VD_DATA_START) / VD_SPC)

_Static_assert(VD_CLUSTERS < 4085UL, "volume must stay FAT12");
_Static_assert(((VD_CLUSTERS + 2UL) * 3UL + 1UL) / 2UL <= VD_FAT_SECTORS * VD_SECTOR_SIZE,
               "FAT too small");

extern volatile uint32_t vd_err;
extern volatile uint32_t vd_seen;
extern volatile uint32_t vd_total;
extern volatile uint8_t vd_complete;

void vdisk_read(uint8_t *buf, uint32_t lba, uint16_t count);
void vdisk_write(const uint8_t *buf, uint32_t lba, uint16_t count);
void vdisk_poll(void);
uint8_t vdisk_vector_ok(uint32_t sp, uint32_t rv);

#endif