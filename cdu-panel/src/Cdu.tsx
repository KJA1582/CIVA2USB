import type { Field, Flag, Panel } from './arinc';

export type Cursor = { field: Field; i: number };

type Props = {
  panel: Panel;
  cursor: Cursor;
  select: (c: Cursor) => void;
  toggle: (k: Flag | 'north' | 'south' | 'east' | 'west') => void;
  type: (c: string) => void;
};

// segments a..g
const SEG: Record<string, string> = {
  '0': 'abcdef',
  '1': 'bc',
  '2': 'abged',
  '3': 'abgcd',
  '4': 'fgbc',
  '5': 'afgcd',
  '6': 'afgedc',
  '7': 'abc',
  '8': 'abcdefg',
  '9': 'abcdfg',
  L: 'fed',
  R: 'efabg',
  ' ': '',
};
const PATH: Record<string, string> = {
  a: 'M6 4H24',
  b: 'M26 6V23',
  c: 'M26 27V44',
  d: 'M6 46H24',
  e: 'M4 27V44',
  f: 'M4 6V23',
  g: 'M6 25H24',
};
const KEYS = [
  ['1', '2 N', '3'],
  ['4 W', '5', '6 E'],
  ['7', '8 S', '9'],
  ['L', '0', 'R'],
];

function press(fn: () => void, label: string) {
  return {
    role: 'button',
    tabIndex: 0,
    'aria-label': label,
    onClick: fn,
    onKeyDown: (e: React.KeyboardEvent) => {
      if (e.key === 'Enter') {
        fn();
      }
    },
  };
}

export function Cdu({ panel, cursor, select, toggle, type }: Props) {
  const digits = (field: Field, x: number, y: number, gap = 0) =>
    panel[field].map((c, i) => (
      <g
        key={field + i}
        transform={`translate(${x + i * 40 + (i ? gap : 0)} ${y})`}
        {...press(() => select({ field, i }), `${field} digit ${i + 1}: ${c}`)}
      >
        <rect
          x="-4"
          y="-4"
          width="38"
          height="58"
          rx="3"
          className={cursor.field === field && cursor.i === i ? 'cell active' : 'cell'}
        />
        {Object.keys(PATH).map((s) => (
          <path key={s} d={PATH[s]} className={SEG[c]?.includes(s) ? 'seg on' : 'seg'} />
        ))}
      </g>
    ));

  const lamp = (k: Parameters<Props['toggle']>[0], text: string, x: number, y: number, w = 76) => (
    <g className={panel[k] ? 'lamp lit' : 'lamp'} {...press(() => toggle(k), `${text} ${panel[k] ? 'on' : 'off'}`)}>
      <rect x={x} y={y} width={w} height="30" rx="3" />
      <text x={x + w / 2} y={y + 21}>
        {text}
      </text>
    </g>
  );

  return (
    <svg viewBox="0 0 600 620" className="cdu">
      <rect x="4" y="4" width="592" height="612" rx="14" className="face" />
      {[
        [22, 22],
        [578, 22],
        [22, 598],
        [578, 598],
      ].map(([x, y]) => (
        <g key={`${x}${y}`} className="screw">
          <circle cx={x} cy={y} r="8" />
          <path d={`M${x - 5} ${y - 5}l10 10`} />
        </g>
      ))}

      <rect x="30" y="46" width="240" height="78" rx="6" className="window" />
      <rect x="290" y="46" width="280" height="78" rx="6" className="window" />
      {digits('left', 53, 60)}
      {digits('right', 313, 60)}
      {lamp('north', 'N', 90, 134, 50)}
      {lamp('south', 'S', 160, 134, 50)}
      {lamp('east', 'E', 370, 134, 50)}
      {lamp('west', 'W', 440, 134, 50)}

      <rect x="236" y="182" width="128" height="78" rx="6" className="window" />
      <text x="256" y="278">
        FROM
      </text>
      <text x="340" y="278">
        TO
      </text>
      {digits('fromTo', 251, 196, 24)}
      {lamp('insert', 'INSERT', 40, 190)}
      {lamp('alert', 'ALERT', 130, 190)}
      {lamp('hold', 'HOLD', 394, 190)}
      {lamp('remote', 'REMOTE', 484, 190)}

      {KEYS.flatMap((row, r) =>
        row.map((k, col) => (
          <g key={k} className="key" {...press(() => type(k[0]), `Key ${k}`)}>
            <rect x={198 + col * 70} y={298 + r * 70} width="62" height="62" rx="7" />
            <text x={229 + col * 70} y={337 + r * 70}>
              {k}
            </text>
          </g>
        ))
      )}
      <g className="key" {...press(() => type(' '), 'Blank digit')}>
        <rect x="420" y="508" width="100" height="62" rx="7" />
        <text x="470" y="547">
          BLANK
        </text>
      </g>
    </svg>
  );
}
