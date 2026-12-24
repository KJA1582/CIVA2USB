export function Face({ y, h, screws }: { y: number; h: number; screws: number[][] }) {
  return (
    <>
      <rect x="8" y={y} width="605" height={h} className="face" />
      <rect x="8" y={y} width="38" height={h} className="rail" />
      <rect x="574" y={y} width="39" height={h} className="rail" />
      {screws.map(([cx, cy]) => (
        <g key={`${cx}-${cy}`} className="screw">
          <circle cx={cx} cy={cy} r="11" />
          <path d={`M${cx} ${cy - 8}v16`} />
        </g>
      ))}
    </>
  );
}

// text lines, label x, label y, angle (degrees clockwise from top)
export type Position = [string[], number, number, number];
type KnobProps = { x: number; y: number; positions: Position[]; value: number; cap: string };

export function Knob({ x, y, positions, value, cap }: KnobProps) {
  return (
    <g>
      <g role="img" aria-label={`Selector: ${positions[value][0].join(' ')}`}>
        <circle cx={x} cy={y} r="49" className="knob" />
        <circle cx={x} cy={y} r="31" className="knob" />
        <path d={`M${x} ${y - 47}v13`} className="pointer" transform={`rotate(${positions[value][3]} ${x} ${y})`} />
        <text x={x} y={y + 6}>
          {cap}
        </text>
      </g>
      {positions.map(([lines, lx, ly, angle]) => (
        <g key={lines.join()}>
          <circle cx={x} cy={y - 61} r="2" transform={`rotate(${angle} ${x} ${y})`} />
          {lines.map((l, n) => (
            <text key={l} x={lx} y={ly + n * 15}>
              {l}
            </text>
          ))}
        </g>
      ))}
    </g>
  );
}
