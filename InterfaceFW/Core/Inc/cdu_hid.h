#ifndef CDU_HID_H
#define CDU_HID_H

#include <stdint.h>

void CduHid_Init(void);
void CduHid_Receive(const uint8_t *report);
void CduHid_Poll(void);

#endif
