# Delco Electronics Carousel IV C/DU|MSU Simulator Adaption Project

For Delco P/N 7891390-011 (C/DU) and 7883470-011 (MSU)


## C/DU


## Cards Front to back

Left display and FROM decoder driver (BCD to 7Seg)

Right display and TO decoder driver (BCD to 7Seg)

Logic, ARINC 561 out, Left/Right displays (C01A)

Logic, ARINC 561 in, FROM/TO Display, Indicators (C2R)


## Voltages

PSU Supply: 28V

PSU Output: 5V

Logic: 5V

Display and Indicators: 5V, dimmer regulates to ~2V on dim

BAT/WARN/Test button: 28V

Backlight: 5V

Dimmer: Unknown


## Dimmer

The dimmer is a voltage divider between the red wire to the blue wire, with the yellow wire being
the tap.

To have the dimmest position read as zero on the yellow wire, conversely the brightest being at
supply voltage, connect the red wire to supply and the blue wire to ground.

Actual voltages unknown, the replacement PSU uses 5V here.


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
|12|?|Dimmer, red|
|13|GND|5V common ground|
|-|-|-|
|14|?|Dimmer, yellow|
|15|GND|5V common ground|
|16|?|Dimmer, blue|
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
|J|Input Signal 12V|**Input ARINC 561 DATA**, D2, pin 3 (DELCO), Pin 5 on C2R-A before pin|
|K|GND for pin J|D2, pin 6 (DELCO), Pin 4 on C2R-A before pin|
|L|Input Signal 12V|**Input ARINC 561 SYNC**, D8, pin 3 (DELCO), Pin 54 on C2R-A after pin|
|M|GND for pin L|D8, pin 6 (DELCO), Pin 55 on C2R-A after pin|
|N|Input Signal 12V|**Input ARINC 561 CLOCK**, D7, pin 3 (DELCO), Pin 51 on C2R-A after pin|
|P|GND for pin N|D7, pin 6 (DELCO), Pin 50 on C2R-A after pin|
|U|Output Signal 12V|**Output ARINC 561 DATA**, D9, pin 2 (RM4341), Pin 37 on C01A-B after pin|
|V|GND for pin U|Pin 35 on C01A-B after pin|
|W|Output Signal 12V|**Output ARINC 561 SYNC**, E10, pin 2 (RM4341), Pin 8 on C01A-B after pin|
|X|GND for pin W|Pin 9 on C01A-B after pin|
|Y|Output Signal 12V|**Output ARINC 561 CLOCK**, D9, pin 10 (RM4341), Pin 20 on C01A-B after pin|
|Z|GND for pin Y|Pin 21 on C01A-B after pin|
|f|Output Signal 28V|Test button|
|g|Input Signal 28V|PS_ON signal|


#### J2 (KPT 18-32, Z pos)

|Pin|Type|Usage|
|-|-|-|
|A|28V|Mains, fused, FL1|
|B|28V|Mains, fused, FL1|
|C|GND|WARN, FL4|
|D|0-5V|Backlight|
|E|0-5V-GND|Backlight|
|K|28V|BAT/WARN, FL5|
|L|28V|BAT/WARN, FL5|
|X|GND|BAT, FL3|
|a|28V|Mains, fused, FL1|
|b|GND|Mains, fused, FL2|
|c|GND|Mains, fused, FL2|
|d|GND|Mains, fused, FL2|

Voltages for BAT/WARN and Backlight listed for low side FET driving.

# MSU


## Voltages

BAT/READY NAV/Selector: 28V

Backlight: 5V


## Pinout


#### J1 (KPT 18-32, N pos)

|Pin|Type|Usage|
|-|-|-|
|S|0-5V-GND|Backlight|
|T|0-5V|Backlight|
|U|28V|BAT/READY NAV/Selector|
|V|GND|Selector|
|W|GND|Selector|
|Y|GND|READY NAV|
|Z|GND|BAT|
|e|GND|Selector|
|f|GND|Selector|

Voltages listed for low side FET driving.


## Selector  Matrix

Selector ties following pins to pin U

|Position|Pins|
|-|-|
|OFF|-|
|STBY|V, W, e|
|ALIGN|W, e|
|NAV|W|
|ATT|W, f|