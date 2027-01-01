#ifndef ARINC_RX_H
#define ARINC_RX_H

#include <stdint.h>

void ArincRx_Clock(void);
uint8_t ArincRx_Control(uint32_t *payload);

#endif
