#ifndef BOARD_IN_H
#define BOARD_IN_H

#include <stdint.h>

void BoardIn_Init(void);
uint8_t BoardIn_Switches(void);
uint32_t BoardIn_FanRpm(void);

#endif
