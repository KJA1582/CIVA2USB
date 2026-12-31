import type { Controls } from './controls';

export const BOARD_ID = 9;
export const SYSTEM_ID = 10;

/* Report 9 without the report ID. bat is BAT1 (C/DU), msuBat is BAT2 (MSU) */
export function boardReport(c: Controls): number[] {
  const bits = [c.bat, c.msuBat, c.warn, c.readyNav, c.psOn].reduce((v, on, bit) => v | (Number(on) << bit), 0);
  return [bits, c.backlight, c.fan];
}
