# General

All BCD encoded values map `0xF` to a blank display

L/R is encoded as follows

|Binary|Display|
|-|-
|1010|L|
|1011|R|

Labels (first 8 bits) **must** be stored MSB first.
Data bits are stored LSB first.
Code shall clock out all bits LSB first.
This results in bit order `7, 6, 5, 4, 3, 2, 1, 0, 8, 9, 10, ...` as seen on an oscilloscope.

Insert mode in WPT CHG does not shift data into the FROM-TO display.
Insert mode in POS/WPT however does shift data into the left display (excl. NS).
Pressing insert in POWS/WPT causes left display to zero.
Further inputs appear in left display, insert does not reset to zero.
Label 004 is ignored when in insert mode.
label 002 is not ignored.

Issues:
- N/S should light
- Cannot switch to right display

# Labels

## Input

### Label 001

`PADx` bits are zero only

```c++
union label001 {
  struct {
    uint8_t label: 8; // 001
    uint8_t U1: 1; // 0
    uint8_t U1: 1; // 1
    uint8_t U1: 1; // 2
    uint8_t U1: 1; // 3
    uint8_t U1: 1; // 4
    uint8_t U1: 1; // 5
    uint8_t U1: 1; // 6
    uint8_t U1: 1; // 7
    uint8_t U1: 1; // 8
    uint8_t REMOTE: 1; // 9
    uint8_t BLOCK_INSERT_IN_POS: 1; // 10
    uint8_t EXIT_INSERT: 1; // 11
    uint8_t HOLD: 1; // 12
    uint8_t INSERT: 1; // 13
    uint8_t TO: 4; // 14 - 17, BCD
    uint8_t FROM: 4; // 18 - 21, BCD
    uint8_t PAD3: 1; // 22
    uint8_t ALERT: 1; // 23
  } fields;

  uint32_t data;
};
```


### Label 002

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

```c++
union label004 {
  struct {
    uint8_t label: 8; // 004
    uint8_t DIGIT5: 4; // 0 - 3, BCD, L/R supported
    uint8_t DIGIT4: 4; // 4 - 7, BCD
    uint8_t DIGIT3: 4; // 8 - 11, BCD
    uint8_t DIGIT2: 4; // 12 - 15, BCD
    uint8_t DIGIT1: 4; // 16 - 19, BCD
    uint8_t PAD: 2; // 20 - 12
    uint8_t NORTH: 1; // 22
    uint8_t SOUTH: 1; // 23
  } fields;

  uint32_t data;
};
```