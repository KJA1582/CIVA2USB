import type { Controls, SetControls } from './controls';
import { Face, Knob, type Position } from './parts';
import { press } from './press';

const POSITIONS: Position[] = [
  [['OFF'], 85, 115, -76],
  [['STBY'], 113, 66, -37],
  [['ALIGN'], 166, 46, 0],
  [['NAV'], 217, 66, 37],
  [['ATT'], 245, 115, 76],
];

export function Msu({ controls: c, set }: { controls: Controls; set: SetControls }) {
  const lamp = (key: 'readyNav' | 'msuBat', text: string, x: number, color = '') => (
    <g className={`lamp ${color} ${c[key] ? 'lit' : ''}`} {...press(() => set({ [key]: !c[key] }), text)}>
      <circle cx={x} cy="122" r="32" />
      <text x={x} y="173">
        {text}
      </text>
    </g>
  );
  return (
    <svg viewBox="8 12 605 199" className="cdu">
      <Face
        y={12}
        h={199}
        screws={[
          [26, 148],
          [594, 75],
        ]}
      />
      <Knob x={166} y={127} positions={POSITIONS} value={c.msu} cap="" />
      {lamp('readyNav', 'READY NAV', 401)}
      {lamp('msuBat', 'BAT', 515, 'red')}
    </svg>
  );
}
