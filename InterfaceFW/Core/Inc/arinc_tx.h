#ifndef ARINC_TX_H
#define ARINC_TX_H

#include <stdint.h>

typedef enum
{
  ARINC_L001,
  ARINC_L002,
  ARINC_L004,
  ARINC_LABELS
} arinc_label_t;

void ArincTx_Init(void);
void ArincTx_Send(arinc_label_t label, uint32_t payload);

#endif