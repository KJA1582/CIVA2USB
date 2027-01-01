import type { Field, Flag, Panel } from './arinc';
import type { Controls, SetControls } from './controls';
import { Face, Knob, type Position } from './parts';
import { press } from './press';

export type Cursor = { field: Field; i: number };

type Props = {
  panel: Panel;
  cursor: Cursor;
  controls: Controls;
  pressed: string[]; // buttons held on the unit
  set: SetControls;
  select: (c: Cursor) => void;
  toggle: (k: Flag | 'north' | 'south' | 'east' | 'west') => void;
  type: (c: string) => void;
  clear: () => void;
};

const DATA: Position[] = [
  [['TK/GS'], 79, 656, -145],
  [['HDG', 'DA'], 42, 598, -108],
  [['XTK', 'TKE'], 46, 555, -72],
  [['POS'], 68, 532, -36],
  [['WAY', 'PT'], 123, 494, 0],
  [['DIS/TIME'], 199, 532, 36],
  [['WIND'], 208, 567, 72],
  [['DSRTK/STS'], 231, 609, 108],
];
// Hard wired marks, lit by the data selector, not by the data. CIVASEG . has zero width. ° is the same dot, moved up
const MARKS: Record<Field, Record<number, string>> = {
  left: { 1: '°', 2: '.', 3: '.', 4: '°' },
  right: { 2: '°', 4: '.', 5: '°' },
  fromTo: {},
};
const RAISE = { dx: '0.11em', dy: '-0.88em' };
// Lit mark positions (digit index) per data selector position, same order as DATA
const POS = { left: [1, 3], right: [2, 4] };
const LIT: Record<'left' | 'right', number[]>[] = [
  { left: [3, 4], right: [] }, // TK/GS
  { left: [3, 4], right: [5] }, // HDG/DA
  { left: [2], right: [5] }, // XTK/TKE
  POS, // POS
  POS, // WAY PT
  { left: [], right: [4] }, // DIS/TIME
  { left: [4], right: [] }, // WIND
  { left: [4], right: [] }, // DSRTK/STS
];
const X = { left: [83, 122, 161, 200, 239], right: [321, 360, 399, 438, 477, 516], fromTo: [261, 297] };
// key, x, y, main text, small text, small dx, small dy
const KEYS: [string, number, number, string, string?, number?, number?][] = [
  ['1', 358, 417, '1'],
  ['2', 432, 417, '2', 'N', 0, -14],
  ['3', 506, 417, '3'],
  ['4', 358, 491, '4', 'W', -16, 5],
  ['5', 432, 491, '5'],
  ['6', 506, 491, '6', 'E', 16, 5],
  ['7', 358, 565, '7', 'L/L', 0, 21],
  ['8', 432, 565, '8', 'S', 0, 21],
  ['9', 506, 565, '9', 'DME', 0, 21],
  ['0', 357, 639, '0'],
];

export function Cdu({ panel, cursor, controls: c, pressed, set, select, toggle, type, clear }: Props) {
  // MSU OFF cuts CDU power. Only BAT and WARN can light then.
  const power = c.msu !== 0;
  const digits = (field: Field, y: number) =>
    panel[field].map((d, i) => {
      const x = X[field][i];
      const active = cursor.field === field && cursor.i === i;
      const lit = power && field !== 'fromTo' && LIT[c.data][field].includes(i);
      return (
        <g key={field + i} {...press(() => select({ field, i }), `${field} digit ${i + 1}: ${d}`)}>
          <rect x={x - 15} y={y - 43} width="30" height="50" className={active ? 'cell active' : 'cell'} />
          <text x={x} y={y} className="digit ghost">
            8
          </text>
          <text x={x} y={y} className="digit">
            {power ? d : ''}
          </text>
          {MARKS[field][i] && (
            <text x={x} y={y} className={lit ? 'digit' : 'digit ghost'}>
              <tspan fillOpacity="0">8</tspan>
              {MARKS[field][i] === '°' ? (
                // dx follows the italic slant
                <tspan dx={RAISE.dx} dy={RAISE.dy}>
                  .
                </tspan>
              ) : (
                '.'
              )}
            </text>
          )}
        </g>
      );
    });

  const mark = (text: string, x: number, y: number, lit: boolean) => (
    <text x={x} y={y} className={power && lit ? 'mark lit' : 'mark'}>
      {text}
    </text>
  );
  const hemi = (k: 'north' | 'south' | 'east' | 'west', text: string, x: number, y: number) => (
    <g {...press(() => toggle(k), text)}>
      <rect x={x - 11} y={y - 17} width="22" height="22" className="cell" />
      {mark(text, x, y, panel[k])}
    </g>
  );

  const held = (key: string) => (pressed.includes(key) ? 'pressed' : '');
  const test = pressed.includes('test');

  const button = (
    label: string,
    x: number,
    y: number,
    w: number,
    lit: boolean,
    fn: () => void,
    lines: string[],
    state = ''
  ) => (
    <g className={`btn ${state} ${lit ? 'lit' : ''}`} {...press(fn, label)}>
      <rect x={x} y={y} width={w} height="55" />
      {lines.map((l, n) => (
        <text key={l} x={x + w / 2} y={y + 34 + (n - (lines.length - 1) / 2) * 17}>
          {l}
        </text>
      ))}
    </g>
  );

  return (
    <svg viewBox="8 218 605 500" className="cdu">
      <Face
        y={218}
        h={500}
        screws={[
          [26, 281],
          [594, 281],
          [26, 654],
          [594, 654],
        ]}
      />

      <rect x="58" y="236" width="228" height="77" className="window" />
      <rect x="300" y="236" width="266" height="77" className="window" />
      {digits('left', 292)}
      {digits('right', 292)}
      {hemi('north', 'N', 272, 266)}
      {hemi('south', 'S', 272, 293)}
      {hemi('east', 'E', 550, 266)}
      {hemi('west', 'W', 550, 293)}

      {button('Hold', 66, 332, 53, power && panel.hold, () => toggle('hold'), ['HOLD'], held('hold'))}
      {button('Remote', 141, 332, 53, power && panel.remote, () => toggle('remote'), ['RE-', 'MOTE'], held('remote'))}
      {button('Insert', 236, 332, 80, power && panel.insert, () => toggle('insert'), ['INSERT'])}
      {button('Alert', 358, 332, 53, power && panel.alert, () => toggle('alert'), ['ALERT'])}
      {button('Battery', 432, 332, 53, c.bat, () => set({ bat: !c.bat }), ['BAT'], 'red')}
      {button('Warn', 506, 332, 53, c.warn, () => set({ warn: !c.warn }), ['WARN'], 'red')}

      <g role="img" aria-label={`Waypoint selector: ${c.wpt}`}>
        <rect x="78" y="401" width="109" height="60" className="window" />
        <text x="132" y="422" className="wheel">
          {c.wpt}
        </text>
        <path d="M103 431h58" stroke="#8d8e96" strokeWidth="6" />
      </g>

      {[...'FROM'].map((l, n) => (
        <text key={l} x="219" y={421 + n * 16}>
          {l}
        </text>
      ))}
      <rect x="234" y="402" width="89" height="76" className="window" />
      {digits('fromTo', 461)}
      <text x="333" y="437">
        T
      </text>
      <text x="333" y="453">
        O
      </text>
      {button('Waypoint change', 272, 493, 53, power && c.wptChg, () => set({ wptChg: !c.wptChg }), ['WY PT', 'CHG'])}

      {KEYS.map(([k, x, y, main, small, dx = 0, dy = 0]) => (
        <g key={k} className={`btn ${held(k)}`} {...press(() => type(k), `Key ${k}`)}>
          <rect x={x} y={y} width="53" height="56" />
          <text x={x + 26 - dx / 3} y={y + 37 - dy / 3} className="big">
            {main}
          </text>
          {small && (
            <text x={x + 26 + dx} y={y + 29 + dy} className="small">
              {small}
            </text>
          )}
        </g>
      ))}
      {button('Clear', 446, 640, 80, false, clear, ['CLEAR'])}

      <Knob x={118} y={581} positions={DATA} value={c.data} cap="DIM" />

      {['AUTO', 'MAN'].map((l, i) => (
        <g key={l}>
          <text x={i ? 292 : 170} y="652">
            {l}
          </text>
        </g>
      ))}
      <path d="M238 657v16" className="pointer" transform={`rotate(${c.mode ? 48 : -48} 238 687)`} />
      <g role="img" aria-label={`Test button: ${test ? 'pressed' : 'released'}`}>
        <circle cx="238" cy="687" r="22" className={test ? 'knob pressed' : 'knob'} />
        <text x="238" y="691" style={{ fontSize: 11 }}>
          TEST
        </text>
      </g>
    </svg>
  );
}
