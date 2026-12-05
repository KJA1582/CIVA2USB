#include <string.h>
#include "main.h"
#include "boot_cfg.h"
#include "vdisk.h"

#define FILE_NAME   "FIRMWAREBIN"          /* 8.3 name, FIRMWARE.BIN */
#define QUIET_MS    500UL

#define APP_SECTORS (APP_SIZE / SEC_SZ)
#define APP_PAGES   (APP_SIZE / PAGE_SZ)

static uint32_t secmap[(APP_SECTORS + 31) / 32];
static uint32_t pagemap[(APP_PAGES + 31) / 32];
static uint32_t file_size;
static uint32_t last_ms;
static uint8_t started, err, done;

static int bget(const uint32_t *m, uint32_t i)
{
  return (m[i >> 5] >> (i & 31)) & 1;
}

static void bset(uint32_t *m, uint32_t i)
{
  m[i >> 5] |= 1UL << (i & 31);
}

static void put16(uint8_t *p, uint16_t v)
{
  p[0] = (uint8_t)v;
  p[1] = (uint8_t)(v >> 8);
}

static uint16_t rd16(const uint8_t *p)
{
  return (uint16_t)(p[0] | (p[1] << 8));
}

static uint32_t rd32(const uint8_t *p)
{
  return rd16(p) | ((uint32_t)rd16(p + 2) << 16);
}

static int erase_raw(uint32_t addr)
{
  FLASH_EraseInitTypeDef e = { .TypeErase = FLASH_TYPEERASE_PAGES, .PageAddress = addr, .NbPages = 1 };
  uint32_t pe;
  return HAL_FLASHEx_Erase(&e, &pe) == HAL_OK;
}

static int touch_page(uint32_t page)
{
  if (bget(pagemap, page))
  {
    return 1;
  }
  if (!erase_raw(APP_BASE + page * PAGE_SZ))
  {
    return 0;
  }
  bset(pagemap, page);
  return 1;
}

static int prog_sector(uint32_t idx, const uint8_t *b)
{
  uint32_t addr = APP_BASE + idx * SEC_SZ;
  for (uint32_t i = 0; i < SEC_SZ; i += 2)
  {
    uint16_t hw = rd16(b + i);
    if (hw == 0xFFFF)
    {
      continue;
    }
    if (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, addr + i, hw) != HAL_OK)
    {
      return 0;
    }
  }
  return 1;
}

/* erase the vector page so a broken image is never started */
static void fail(void)
{
  if (err)
  {
    return;
  }
  err = 1;
  HAL_FLASH_Unlock();
  erase_raw(APP_BASE);
  HAL_FLASH_Lock();
}

static void check_done(void)
{
  if (done || err || !file_size)
  {
    return;
  }
  uint32_t n = (file_size + SEC_SZ - 1) / SEC_SZ;
  for (uint32_t i = 0; i < n; i++)
  {
    if (!bget(secmap, i))
    {
      return;
    }
  }
  done = 1;
}

static void data_write(uint32_t idx, const uint8_t *b)
{
  if (err || idx >= APP_SECTORS)
  {
    return;
  }
  if (bget(secmap, idx))
  {
    if (memcmp((const void *)(APP_BASE + idx * SEC_SZ), b, SEC_SZ))
    {
      fail();
    }
    return;
  }
  HAL_FLASH_Unlock();
  int ok = 1;
  if (!started)
  {
    started = 1;
    ok = touch_page(0);
  }
  if (ok)
  {
    ok = touch_page(idx * SEC_SZ / PAGE_SZ) && prog_sector(idx, b);
  }
  HAL_FLASH_Lock();
  if (ok)
  {
    bset(secmap, idx);
  }
  else
  {
    fail();
  }
}

static void root_write(const uint8_t *b)
{
  for (uint32_t i = 0; i < SEC_SZ; i += 32)
  {
    const uint8_t *e = b + i;
    if (memcmp(e, FILE_NAME, 11) != 0 || (e[11] & 0x18))
    {
      continue;
    }
    uint32_t sz = rd32(e + 28);
    if (sz == 0)
    {
      continue;
    }
    if (rd16(e + 26) != 2 || sz > APP_SIZE)
    {
      fail();
    }
    else
    {
      file_size = sz;
    }
  }
}

static void boot_sector(uint8_t *b)
{
  static const uint8_t head[11] = { 0xEB, 0x3C, 0x90, 'C', 'D', 'U', 'B', 'O', 'O', 'T', ' ' };
  memcpy(b, head, sizeof head);
  put16(b + 11, SEC_SZ);
  b[13] = SPC;
  put16(b + 14, RSVD);
  b[16] = NFATS;
  put16(b + 17, ROOT_ENT);
  put16(b + 19, VDISK_TOTAL);
  b[21] = 0xF8;
  put16(b + 22, FATSZ);
  put16(b + 24, 32);
  put16(b + 26, 64);
  b[36] = 0x80;
  b[38] = 0x29;
  put16(b + 39, 0x1234);
  put16(b + 41, 0x5678);
  memcpy(b + 43, "CDU BOOT   ", 11);
  memcpy(b + 54, "FAT12   ", 8);
  b[510] = 0x55;
  b[511] = 0xAA;
}

void vdisk_read(uint32_t lba, uint8_t *buf, uint32_t cnt)
{
  for (; cnt; cnt--, lba++, buf += SEC_SZ)
  {
    memset(buf, 0, SEC_SZ);
    if (lba == 0)
    {
      boot_sector(buf);
    }
    else if (lba < ROOT0)
    {
      if (((lba - FAT0) % FATSZ) == 0)
      {
        buf[0] = 0xF8;
        buf[1] = 0xFF;
        buf[2] = 0xFF;
      }
    }
    else if (lba == ROOT0)
    {
      memcpy(buf, "CDU BOOT   ", 11);
      buf[11] = 0x08;
    }
    else if (lba >= DATA0)
    {
      uint32_t idx = lba - DATA0;
      if (idx < APP_SECTORS && bget(secmap, idx))
      {
        memcpy(buf, (const void *)(APP_BASE + idx * SEC_SZ), SEC_SZ);
      }
    }
  }
}

void vdisk_write(uint32_t lba, const uint8_t *buf, uint32_t cnt)
{
  for (; cnt; cnt--, lba++, buf += SEC_SZ)
  {
    last_ms = HAL_GetTick();
    if (lba >= DATA0)
    {
      data_write(lba - DATA0, buf);
    }
    else if (lba >= ROOT0)
    {
      root_write(buf);
    }
    check_done();
  }
}

void vdisk_poll(void)
{
  if (done && (HAL_GetTick() - last_ms) > QUIET_MS)
  {
    HAL_GPIO_WritePin(USB_PIN_GPIO_Port, USB_PIN_Pin, GPIO_PIN_RESET);
    HAL_Delay(200);
    NVIC_SystemReset();
  }
}