# Delco Electronics Carousel IV C/DU Simulator Adaption Project

For Delco P/N 7891390-011


## Cards Front to back

Left display and FROM decoder driver (BCD to 7Seg)

Right display and TO decoder driver (BCD to 7Seg)

Logic, ARINC 561 out, Left/Right displays (C01A)

Logic, ARINC 561 in, FROM/TO Display, Indicators (C2R)


## Voltages

PSU Supply: 28V

PSU Output: 5V

Logic: 5V

Display and Indicators: 5V

BAT/WARN/Test button: 28V

Backlight: 5V

Dimmer: 2V to 5V


## Dimmer

The dimmer is a voltage divider between the red wire to the blue wire, with the yellow wire being
the tap.

To have the dimmest position read as zero on the yellow wire, conversely the brightest being at
supply voltage, connect the red wire to supply and the blue wire to ground.


## Data in

Via D1, D6, C8 on card C2R
ARINC 561, D1 is data, D6 clock and C8 sync.


## Data out

Via the two RM4341 on card C01A.
Clock is reused from the incoming ARINC.


## Pinouts


### Internal Connectors


#### J3 (Micro-D 25x2, male) from top left, top row

|Pin|Type|Usage|
|-|-|-|
|1|12V|V+ of UA710 on C2R Pin 3|
|2|NC||
|3|5V|Logic supply|
|4|5V|Logic supply|
|5|NC||
|6|5V|Display/indicator supply|
|7|5V|Display/indicator supply|
|8|5V|Display/indicator supply|
|9|GND|5V common ground|
|10|GND|5V common ground|
|11|GND|5V common ground|
|12|Dimmer, red|5V supply|
|13|GND|5V common ground|
|-|-|-|
|14|Dimmer, yellow|2V to 5V|
|15|GND|5V common ground|
|16|Dimmer, blue|ground|
|17|NC||
|18|-6V|V- of UA710 on C2R Pin 16|
|19|28V|Supply|
|20|28V|Supply|
|21|28V|Supply|
|22|GND|28V return|
|23|GND|28V return|
|24|GND|28V return|
|25|28V|PS_ON|


### Unit backside


#### J1 (KPT 18-32, N pos)

|Pin|Type|Usage|
|-|-|-|
|J|D2, pin 3 (DELCO), Signal|Input ARINC 56e11 DATA, Pin 5 on C2R-A before pin|
|K|D2, pin 6 (DELCO), GND for pin J|Pin 4 on C2R-A before pin|
|L|D8, pin 3 (DELCO), Signal|ARINC 561 SYNC, Pin 54 on C2R-A after pin|
|M|D8, pin 6 (DELCO), GND for pin L|Pin 55 on C2R-A after pin|
|N|D7, pin 3 (DELCO), Signal|Input ARINC 561 CLOCK, Pin 51 on C2R-A after pin|
|P|D7, pin 6 (DELCO), GND for pin N|Pin 50 on C2R-A after pin|
|U|D9, pin 2 (RM4341), Signal|Output ARINC 561 DATA, Pin 37 on C01A-B after pin|
|V|GND for pin U|Pin 35 on C01A-B after pin|
|W|E10, pin 2 (RM4341), Signal|Output ARINC 561 SYNC, Pin 8 on C01A-B after pin|
|X|GND for pin W|Pin 9 on C01A-B after pin|
|Y|D9, pin 10 (RM4341), Signal|Output ARINC 561 CLOCK, Pin 20 on C01A-B after pin|
|Z|GND for pin Y|Pin 21 on C01A-B after pin|
|f|GND|Test button, 28V|
|g|28V|PS_ON signal|


#### J2 (KPT 18-32, Z pos)

|Pin|Type|Usage|
|-|-|-|
|A|28V via FL1|Mains, fused|
|B|28V via FL1|Mains, fused|
|C|28V-GND via FL4|WARN|
|D|0-5V|Backlight|
|E|0-5V-GND|Backlight|
|K|28V via FL5|BAT/WARN/Test button|
|L|28V via FL5|BAT/WARN/Test button|
|X|28V-GND via FL3|BAT|
|a|28V via FL1|Mains, fused|
|b|28V-GND via FL2|Mains, fused|
|c|28V-GND via FL2|Mains, fused|
|d|28V-GND via FL2|Mains, fused|