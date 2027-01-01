import { useEffect, useState } from 'react';
import { MSU, type Controls } from './controls';

const CDU_ID = 1;
const SWITCHES_ID = 4;
const FAN_ID = 5;

// ARINC data selector code to index into DATA
const DATA_INDEX = [3, 4, 1, 6, 7, 0, 5, 2];
// Report 1 button bits. Bits 0 to 9 are the digits
const PRESS_BITS = { test: 10, hold: 11, remote: 12 };

export type CduControls = Pick<Controls, 'data' | 'mode' | 'wpt' | 'wptChg'>;
export type Inputs = {
  cdu: CduControls | null;
  pressed: string[]; // '0'..'9', 'test', 'hold', 'remote'
  test: boolean;
  msu: number | null; // last valid position, index into MSU
  msuValid: boolean;
  rpm: number | null;
};
const NONE: Inputs = { cdu: null, pressed: [], test: false, msu: null, msuValid: true, rpm: null };

/* Input reports 1, 4 and 5, see cdu_hid_desc.h. null until the first report */
function parse(old: Inputs, id: number, data: DataView): Inputs {
  if (id === CDU_ID) {
    const buttons = data.getUint16(0, true);
    const selectors = data.getUint8(2);
    const on = (bit: number) => ((buttons >> bit) & 1) !== 0;
    return {
      ...old,
      cdu: {
        data: DATA_INDEX[(selectors >> 4) & 7],
        mode: on(14) ? 0 : 1,
        wpt: selectors & 15,
        wptChg: on(13),
      },
      pressed: [
        ...[...'0123456789'].filter((_, bit) => on(bit)),
        ...Object.entries(PRESS_BITS).flatMap(([name, bit]) => (on(bit) ? [name] : [])),
      ],
    };
  }
  if (id === SWITCHES_ID) {
    const bits = data.getUint8(0);
    const msu = (bits >> 1) & 7;
    const msuValid = msu < MSU.length;
    return { ...old, test: (bits & 1) !== 0, msu: msuValid ? msu : old.msu, msuValid };
  }
  if (id === FAN_ID) {
    return { ...old, rpm: data.getUint16(0, true) };
  }
  return old;
}

export function useInputs(device: HIDDevice | null) {
  const [inputs, setInputs] = useState(NONE);

  useEffect(() => {
    if (!device) {
      return;
    }
    const onReport = (e: HIDInputReportEvent) => setInputs((old) => parse(old, e.reportId, e.data));
    device.addEventListener('inputreport', onReport);
    return () => {
      device.removeEventListener('inputreport', onReport);
      setInputs(NONE);
    };
  }, [device]);

  return inputs;
}
