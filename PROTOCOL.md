# General

All BCD encoded values map `0xF` to a blank display (`0x11` for the 2-Bit right display digit 1).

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
Insert mode in POS/WPT however does shift data into the displays.
Insert mode in DSRTK/STS clears right display
Pressing insert in POS/WPT causes display to zero.
Further inputs appear in display, insert does not reset to zero.
Label 004 and 002 are ignored when in insert mode.


# Labels


## Input


### Label 001

FROM-TO, Indicators, Control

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

Right display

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

Left display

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


## Output


### Label 001 and 003

Normal state 001, after INSERT switches to 003.


#### Packet

| 20 - 23 | 14 - 19 | 13      | 09 - 12 | 06 - 08  | 05       | 04  | 03   | 01 - 02 | 00     |
| ------- | ------- | ------- | ------- | -------- | -------- | --- | ---- | ------- | ------ |
| PAD     | Buttons | WPT CHG | WPT SEL | Data Sel | Auto/Man | PAD | HOLD | PAD     | REMOTE |

Bits 02 and 04 are set on label 003 after an Insert, function unknown.


#### Data Selector

| Bits | Position  |
| ---- | --------- |
| 000  | POS       |
| 001  | WAY PT    |
| 010  | HDG/DA    |
| 011  | WIND      |
| 100  | DSRTK/STS |
| 101  | TK/GS     |
| 111  | XTK/TKE   |
| 110  | DIS/TIME  |


#### Button Matrix

| Bits   | Key            |
| ------ | -------------- |
| 000000 | No key pressed |
| 010000 | TEST           |
| 100000 | 0              |
| 100001 | 1              |
| 100010 | 2              |
| 100011 | 3              |
| 100100 | 4              |
| 100101 | 5              |
| 100110 | 6              |
| 100111 | 7              |
| 101000 | 8              |
| 101001 | 9              |


### Label 002

Right display insert, format like input label 004.

Set to `555555` when TEST is held.


### Label 004

Left display insert, format like input label 004.

Set to `555555` when TEST is held.
