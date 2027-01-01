import { useEffect, useState } from 'react';
import { MSU } from './controls';

const SWITCHES_ID = 4;
const FAN_ID = 5;

export type Inputs = {
  test: boolean;
  msu: number | null; // last valid position, index into MSU
  msuValid: boolean;
  rpm: number | null;
};
const NONE: Inputs = { test: false, msu: null, msuValid: true, rpm: null };

/* Input reports 4 and 5, see cdu_hid_desc.h. null until the first report */
function parse(old: Inputs, id: number, data: DataView): Inputs {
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
