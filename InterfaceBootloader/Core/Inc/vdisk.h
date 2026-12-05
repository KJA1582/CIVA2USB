#ifndef VDISK_H
#define VDISK_H

#include <stdint.h>
#include "boot_cfg.h"

/* volume geometry: data area equals the app region */
#define SEC_SZ      512UL
#define SPC         4UL
#define RSVD        1UL
#define NFATS       2UL
#define ROOT_ENT    32UL
#define NCLUST      (APP_SIZE / (SPC * SEC_SZ))
#define FATSZ       ((((NCLUST + 2UL) * 3UL + 1UL) / 2UL + SEC_SZ - 1UL) / SEC_SZ)
#define ROOT_SECT   (ROOT_ENT * 32UL / SEC_SZ)
#define FAT0        RSVD
#define ROOT0       (RSVD + NFATS * FATSZ)
#define DATA0       (ROOT0 + ROOT_SECT)
#define VDISK_TOTAL (DATA0 + NCLUST * SPC)

void vdisk_read(uint32_t lba, uint8_t *buf, uint32_t cnt);
void vdisk_write(uint32_t lba, const uint8_t *buf, uint32_t cnt);
void vdisk_poll(void);       /* call from the main loop */

#endif /* VDISK_H */