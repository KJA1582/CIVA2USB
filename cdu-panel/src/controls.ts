// bat, msuBat, warn, readyNav, psOn, backlight and fan are sent in report 9. The rest is local only.
// data, mode, wpt and wptChg are replaced by the CDU status once it arrives.
export const CONTROLS = {
  data: 3, // index into DATA
  mode: 0, // index into MODES
  msu: 3, // index into MSU, replaced by the board input while connected
  wpt: 0,
  wptChg: false,
  bat: false,
  warn: false,
  msuBat: false,
  readyNav: false,
  psOn: false,
  backlight: 0, // 0..255
  fan: 100, // percent
};
export type Controls = typeof CONTROLS;
export type SetControls = (c: Partial<Controls>) => void;

export const DATA = ['TK/GS', 'HDG/DA', 'XTK/TKE', 'POS', 'WAY PT', 'DIS/TIME', 'WIND', 'DSRTK/STS'];
export const MODES = ['AUTO', 'MAN'];
export const MSU = ['OFF', 'STBY', 'ALIGN', 'NAV', 'ATT'];
