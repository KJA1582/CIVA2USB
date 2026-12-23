export const FLAGS = ['remote', 'blockInsert', 'exitInsert', 'hold', 'insert', 'alert'] as const;
export type Flag = (typeof FLAGS)[number];

export type Panel = {
  left: string[]; // DIGIT1..DIGIT5
  right: string[]; // DIGIT1..DIGIT6
  fromTo: string[]; // FROM, TO
  north: boolean;
  south: boolean;
  east: boolean;
  west: boolean;
} & Record<Flag, boolean>;

export type Field = 'left' | 'right' | 'fromTo';

export const EMPTY: Panel = {
  left: Array(5).fill(' '),
  right: Array(6).fill(' '),
  fromTo: [' ', ' '],
  north: false,
  south: false,
  east: false,
  west: false,
  remote: false,
  blockInsert: false,
  exitInsert: false,
  hold: false,
  insert: false,
  alert: false,
};

export function allowed(field: Field, i: number, c: string) {
  if (field === 'right' && i === 0) {
    return '018 '.includes(c);
  }
  const lr = (field === 'left' && i === 4) || (field === 'right' && i === 5);
  return '0123456789 '.includes(c) || (lr && 'LR'.includes(c));
}

const nibble = (c: string) => (c === ' ' ? 0xf : c === 'L' ? 0xa : c === 'R' ? 0xb : Number(c));
const bytes = (v: number) => [v & 0xff, (v >> 8) & 0xff, (v >> 16) & 0xff];

// digits[0] is the leftmost digit and sits in the highest nibble
const pack = (digits: string[]) => digits.reduce((v, c) => (v << 4) | nibble(c), 0);

export type Label = '001' | '002' | '004';
export const REPORT_ID: Record<Label, number> = { '001': 6, '004': 7, '002': 8 };

/* HID report data without the report ID, see cdu_hid_desc.h */
export function report(label: Label, p: Panel): number[] {
  if (label === '001') {
    const flags = FLAGS.reduce((v, f, bit) => v | (Number(p[f]) << bit), 0);
    return [flags, nibble(p.fromTo[1]) | (nibble(p.fromTo[0]) << 4)];
  }
  if (label === '004') {
    return bytes(pack(p.left) | (Number(p.north) << 22) | (Number(p.south) << 23));
  }
  const first = { '0': 0, '1': 1, '8': 2, ' ': 3 }[p.right[0]] ?? 3;
  return bytes(pack(p.right.slice(1)) | (first << 20) | (Number(p.east) << 22) | (Number(p.west) << 23));
}
