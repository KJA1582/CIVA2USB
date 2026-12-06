#include <string.h>
#include "main.h"
#include "vdisk.h"

#define UF2_MAGIC0    0x0A324655UL
#define UF2_MAGIC1    0x9E5D5157UL
#define UF2_MAGICE    0x0AB16F30UL
#define UF2_FLAG_FAM  0x00002000UL
#define UF2_FAMILY    0x647824B6UL
#define UF2_PAYLOAD   256UL
#define UF2_MAXBLK    (APP_SIZE / UF2_PAYLOAD)
#define UF2_PER_PAGE  (APP_PAGE_SIZE / UF2_PAYLOAD)
#define APP_PAGES     (APP_SIZE / APP_PAGE_SIZE)

volatile uint32_t vd_err;
volatile uint32_t vd_seen;
volatile uint32_t vd_total;
volatile uint8_t vd_complete;

static uint8_t seen[(UF2_MAXBLK + 7UL) / 8UL];
static uint8_t page_done[APP_PAGES];
static uint8_t first_blk[UF2_PAYLOAD];
static uint32_t seen_n;
static uint32_t total;
static uint8_t started;
static uint8_t page0_blank;
static uint32_t last_write_tick;

uint8_t vdisk_vector_ok(uint32_t sp, uint32_t rv)
{
  if (sp <= SRAM_BASE_ADDR || sp > SRAM_END_ADDR)
  {
    return 0;
  }
  if ((rv & 1UL) == 0)
  {
    return 0;
  }
  if (rv < APP_BASE || rv >= APP_BASE + APP_SIZE)
  {
    return 0;
  }
  return 1;
}

static int flash_erase_page(uint32_t addr)
{
  FLASH_EraseInitTypeDef e;
  uint32_t page_err = 0;
  HAL_StatusTypeDef st;

  e.TypeErase = FLASH_TYPEERASE_PAGES;
  e.PageAddress = addr;
  e.NbPages = 1;
  HAL_FLASH_Unlock();
  st = HAL_FLASHEx_Erase(&e, &page_err);
  HAL_FLASH_Lock();
  return (st == HAL_OK) ? 0 : -1;
}

static int flash_program(uint32_t addr, const uint8_t *src, uint32_t len)
{
  int rc = 0;

  HAL_FLASH_Unlock();
  for (uint32_t i = 0; i < len; i += 2)
  {
    uint16_t hw = (uint16_t)(src[i] | ((uint16_t)src[i + 1] << 8));

    if (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, addr + i, hw) != HAL_OK)
    {
      rc = -1;
      break;
    }
  }
  HAL_FLASH_Lock();
  return rc;
}

static int erase_page0(void)
{
  if (page0_blank)
  {
    return 0;
  }
  if (flash_erase_page(APP_BASE) != 0)
  {
    return -1;
  }
  page0_blank = 1;
  return 0;
}

static void uf2_reset(void)
{
  memset(seen, 0, sizeof(seen));
  memset(page_done, 0, sizeof(page_done));
  seen_n = 0;
  total = 0;
  started = 0;
  vd_seen = 0;
  vd_total = 0;
}

static void uf2_abort(uint32_t code)
{
  erase_page0();
  uf2_reset();
  vd_err = code;
}

static void uf2_finish(void)
{
  uint32_t sp;
  uint32_t rv;

  memcpy(&sp, first_blk, 4);
  memcpy(&rv, first_blk + 4, 4);
  if (!vdisk_vector_ok(sp, rv))
  {
    uf2_abort(4);
    return;
  }
  page0_blank = 0;
  if (flash_program(APP_BASE, first_blk, UF2_PAYLOAD) != 0)
  {
    uf2_abort(3);
    return;
  }
  vd_complete = 1;
}

static void uf2_block(const uint8_t *b)
{
  uint32_t w[8];
  uint32_t endm;
  uint32_t addr;
  uint32_t idx;
  uint32_t pg;

  memcpy(w, b, sizeof(w));
  memcpy(&endm, b + 508, 4);
  if (w[0] != UF2_MAGIC0 || w[1] != UF2_MAGIC1 || endm != UF2_MAGICE)
  {
    return;
  }
  if ((w[2] & UF2_FLAG_FAM) == 0 || w[7] != UF2_FAMILY || w[4] != UF2_PAYLOAD)
  {
    return;
  }
  if (vd_complete)
  {
    return;
  }
  addr = w[3];
  if (addr < APP_BASE || addr >= APP_BASE + APP_SIZE ||
      ((addr - APP_BASE) % UF2_PAYLOAD) != 0)
  {
    uf2_abort(1);
    return;
  }
  if (w[6] == 0 || w[6] > UF2_MAXBLK)
  {
    uf2_abort(5);
    return;
  }
  if (started && w[6] != total)
  {
    uf2_reset();
  }
  if (!started)
  {
    if (erase_page0() != 0)
    {
      vd_err = 2;
      return;
    }
    started = 1;
    total = w[6];
    vd_total = total;
    page_done[0] = 1;
  }
  idx = (addr - APP_BASE) / UF2_PAYLOAD;
  if (idx >= total)
  {
    uf2_abort(6);
    return;
  }
  if (seen[idx / 8] & (1U << (idx % 8)))
  {
    return;
  }
  if (idx == 0)
  {
    memcpy(first_blk, b + 32, UF2_PAYLOAD);
  }
  else
  {
    pg = idx / UF2_PER_PAGE;
    if (!page_done[pg])
    {
      if (flash_erase_page(APP_BASE + pg * APP_PAGE_SIZE) != 0)
      {
        uf2_abort(2);
        return;
      }
      page_done[pg] = 1;
    }
    if (pg == 0)
    {
      page0_blank = 0;
    }
    if (flash_program(addr, b + 32, UF2_PAYLOAD) != 0)
    {
      uf2_abort(3);
      return;
    }
  }
  seen[idx / 8] |= (uint8_t)(1U << (idx % 8));
  seen_n++;
  vd_seen = seen_n;
  if (seen_n == total)
  {
    uf2_finish();
  }
}

static void put16(uint8_t *p, uint32_t off, uint16_t v)
{
  p[off] = (uint8_t)(v & 0xFF);
  p[off + 1] = (uint8_t)(v >> 8);
}

static void read_sector(uint8_t *p, uint32_t lba)
{
  memset(p, 0, VD_SECTOR_SIZE);
  if (lba == 0)
  {
    p[0] = 0xEB;
    p[1] = 0x3C;
    p[2] = 0x90;
    memcpy(p + 3, "CDUBOOT ", 8);
    put16(p, 11, (uint16_t)VD_SECTOR_SIZE);
    p[13] = (uint8_t)VD_SPC;
    put16(p, 14, 1);
    p[16] = (uint8_t)VD_FATS;
    put16(p, 17, (uint16_t)VD_ROOT_ENTRIES);
    put16(p, 19, (uint16_t)VD_SECTORS);
    p[21] = 0xF8;
    put16(p, 22, (uint16_t)VD_FAT_SECTORS);
    put16(p, 24, 63);
    put16(p, 26, 255);
    p[36] = 0x80;
    p[38] = 0x29;
    p[39] = 0x42;
    p[40] = 0x00;
    p[41] = 0x42;
    p[42] = 0x00;
    memcpy(p + 43, "CDU BOOT   ", 11);
    memcpy(p + 54, "FAT12   ", 8);
    p[510] = 0x55;
    p[511] = 0xAA;
  }
  else if (lba < VD_ROOT_START)
  {
    if (((lba - VD_FAT_START) % VD_FAT_SECTORS) == 0)
    {
      p[0] = 0xF8;
      p[1] = 0xFF;
      p[2] = 0xFF;
    }
  }
  else if (lba == VD_ROOT_START)
  {
    memcpy(p, "CDU BOOT   ", 11);
    p[11] = 0x08;
  }
}

void vdisk_read(uint8_t *buf, uint32_t lba, uint16_t count)
{
  for (uint32_t i = 0; i < count; i++)
  {
    read_sector(buf + i * VD_SECTOR_SIZE, lba + i);
  }
}

void vdisk_write(const uint8_t *buf, uint32_t lba, uint16_t count)
{
  last_write_tick = HAL_GetTick();
  for (uint32_t i = 0; i < count; i++)
  {
    if (lba + i >= VD_DATA_START)
    {
      uf2_block(buf + i * VD_SECTOR_SIZE);
    }
  }
}

void vdisk_poll(void)
{
  if (!vd_complete)
  {
    return;
  }
  if ((HAL_GetTick() - last_write_tick) < BL_RESET_QUIET_MS)
  {
    return;
  }
  HAL_GPIO_WritePin(USB_PIN_GPIO_Port, USB_PIN_Pin, GPIO_PIN_RESET);
  HAL_Delay(BL_PIN_LOW_MS);
  NVIC_SystemReset();
}