# General

All BCD encoded values map `0xF` to a blank display

Labels (first 8 bits) **must** be stored MSB first.
Data bits are stored LSB first.
Code shall clock out all bits LSB first.
This results in bit order `7, 6, 5, 4, 3, 2, 1, 0, 8, 9, 10, ...` as seen on an oscilloscope.

# Labels

## Input

### Label 001

`PADx` bits are zero only

```c++
union label001 {
  struct {
    uint8_t label: 8; // 001
    uint8_t PAD1: 9; // 0 - 8
    uint8_t REMOTE: 1; // 9
    uint8_t PAD2: 2; // 10 - 11;
    uint8_t HOLD: 1; // 12;
    uint8_t INSERT: 1; // 13;
    uint8_t TO: 4; // 14 - 17, BCD
    uint8_t FROM: 4; // 18 - 21, BCD
    uint8_t PAD3: 1; // 22
    uint8_t ALERT: 1; // 23
  } fields;

  uint32_t data;
};
```


### Label 002

`DIGIT6` maps L/R as follows

|Binary|Display|
|-|-
|1010|L|
|1011|R|


`DIGIT1` maps binary values as follows

|Binary|Display|
|-|-|
|00|0|
|01|1|
|10|8|
|11|Blank|

```c++
union label002 {
  struct {
    uint8_t label: 8; // 002
    uint8_t DIGIT6: 4; // 0 - 3, BCD, L/R supported
    uint8_t DIGIT5: 4; // 4 - 7, BCD
    uint8_t DIGIT4: 4; // 8 - 11, BCD
    uint8_t DIGIT3: 4; // 12 - 15, BCD
    uint8_t DIGIT2: 4; // 16 - 19, BCD
    uint8_t DIGIT1: 2; // 20 - 21
    uint8_t EAST: 1; // 22
    uint8_t WEST: 1; // 23
  } fields;

  uint32_t data;
};
```


### Label 004

All low: Left display all zero, NS off
All high: Left display blanked, NS on
