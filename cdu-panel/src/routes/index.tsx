import { createFileRoute } from '@tanstack/react-router';
import { useEffect, useRef, useState } from 'react';
import { EMPTY, REPORT_ID, allowed, report, type Label, type Panel } from '../arinc';
import { BOARD_ID, SYSTEM_ID, boardReport } from '../board';
import { Cdu, type Cursor } from '../Cdu';
import { CONTROLS, MSU, type Controls, type SetControls } from '../controls';
import { Msu } from '../Msu';
import { useHid } from '../useHid';
import { useInputs } from '../useInputs';

export const Route = createFileRoute('/')({ component: Home });

const LABELS: Label[] = ['001', '004', '002'];
const hex = (d: number[]) => d.map((b) => b.toString(16).padStart(2, '0').toUpperCase()).join(' ');

type Output = { name: string; id: number; data: number[] };
const outputs = (p: Panel, c: Controls): Output[] => [
  ...LABELS.map((l) => ({ name: `label ${l}`, id: REPORT_ID[l], data: report(l, p) })),
  { name: 'board outputs', id: BOARD_ID, data: boardReport(c) },
];

function Home() {
  const [panel, setPanel] = useState<Panel>(EMPTY);
  const [cursor, setCursor] = useState<Cursor>({ field: 'left', i: 0 });
  const [controls, setControls] = useState(CONTROLS);
  const set: SetControls = (c) => setControls((old) => ({ ...old, ...c }));
  const [auto, setAuto] = useState(true);
  const [repeat, setRepeat] = useState(false);
  const [log, setLog] = useState<string[]>([]);
  const { device, error, connect, send } = useHid();
  const inputs = useInputs(device);
  const [followMsu, setFollowMsu] = useState(true);
  // Without the MSU input the panel stays at the default position
  const shown = { ...controls, ...inputs.cdu, ...(followMsu && { msu: inputs.msu ?? controls.msu }) };
  const sent = useRef<Record<number, string>>({});
  const current = outputs(panel, controls);
  const latest = useRef(current);
  // eslint-disable-next-line react-hooks/refs
  latest.current = current;

  const sendOutput = async ({ name, id, data }: Output, quiet = false) => {
    if ((await send(id, data)) && !quiet) {
      const time = new Date().toLocaleTimeString('de-DE');
      setLog((l) => [`${time}  ${name}  ${hex(data)}`, ...l].slice(0, 8));
    }
  };

  useEffect(() => {
    sent.current = {};
  }, [device]);

  useEffect(() => {
    if (!auto || !device) {
      return;
    }
    for (const o of latest.current) {
      const key = hex(o.data);
      if (sent.current[o.id] !== key) {
        sent.current[o.id] = key;
        sendOutput(o);
      }
    }
  }, [panel, controls, auto, device]);

  useEffect(() => {
    if (!repeat) {
      return;
    }
    const t = setInterval(() => latest.current.forEach((o) => sendOutput(o, true)), 200);
    return () => clearInterval(t);
  }, [repeat, send]);

  const type = (c: string) => {
    const { field, i } = cursor;
    if (!allowed(field, i, c)) {
      return;
    }
    setPanel((p) => ({ ...p, [field]: p[field].map((old, n) => (n === i ? c : old)) }));
    setCursor({ field, i: Math.min(i + 1, panel[field].length - 1) });
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const c = e.key === 'Backspace' || e.key === 'Delete' ? ' ' : e.key.toUpperCase();
      if (c.length === 1 && !e.ctrlKey && !e.metaKey && '0123456789LR '.includes(c)) {
        e.preventDefault();
        type(c);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  });

  const check = (text: string, value: boolean, _set: (v: boolean) => void) => (
    <label>
      <input type="checkbox" checked={value} onChange={(e) => _set(e.target.checked)} /> {text}
    </label>
  );

  const slider = (text: string, value: number, max: number, _set: (v: number) => void) => (
    <label>
      {text}: {Math.round((value * 100) / max)} %
      <br />
      <input type="range" min={0} max={max} value={value} onChange={(e) => _set(Number(e.target.value))} />
    </label>
  );

  const bootloader = async () => {
    if (window.confirm('Restart the CDU in bootloader mode?')) {
      await send(SYSTEM_ID, [1], true);
    }
  };

  return (
    <main>
      <div className="panels">
        <Msu controls={shown} set={set} />
        <Cdu
          panel={panel}
          cursor={cursor}
          controls={shown}
          pressed={inputs.test ? [...inputs.pressed, 'test'] : inputs.pressed}
          set={set}
          select={setCursor}
          type={type}
          clear={() => {
            const { field } = cursor;
            setPanel((p) => ({ ...p, [field]: p[field].map(() => ' ') }));
            setCursor({ field, i: 0 });
          }}
          toggle={(k) => setPanel((p) => ({ ...p, [k]: !p[k] }))}
        />
      </div>
      <aside>
        <button onClick={connect}>{device ? 'Connected' : 'Connect CDU'}</button>
        {error && <p role="alert">{error}</p>}
        {['L', 'R', ' '].map((c) => (
          <button key={c} onClick={() => type(c)}>
            {c === ' ' ? 'Blank digit' : `Enter ${c}`}
          </button>
        ))}
        {check('PS_ON', controls.psOn, (psOn) => set({ psOn }))}
        {slider('Backlight', controls.backlight, 255, (backlight) => set({ backlight }))}
        {slider('Fan', controls.fan, 100, (fan) => set({ fan }))}
        <output>
          Fan speed: {inputs.rpm ?? '-'} RPM
          <br />
          MSU: {!inputs.msuValid ? 'invalid' : inputs.msu === null ? '-' : MSU[inputs.msu]}
          <br />
          TEST: {inputs.test ? 'pressed' : 'released'}
        </output>
        {check('Follow MSU selector', followMsu, setFollowMsu)}
        {check('Send on change', auto, setAuto)}
        {check('Repeat every 200 ms', repeat, setRepeat)}
        {check('Block insert in POS', panel.blockInsert, (v) => setPanel({ ...panel, blockInsert: v }))}
        {check('Exit insert', panel.exitInsert, (v) => setPanel({ ...panel, exitInsert: v }))}
        {current.map((o) => (
          <button key={o.id} disabled={!device} onClick={() => sendOutput(o)}>
            Send {o.name}
            <code>{hex(o.data)}</code>
          </button>
        ))}
        <button onClick={() => setPanel(EMPTY)}>Clear panel</button>
        <button disabled={!device} onClick={bootloader}>
          Enter bootloader
        </button>
        <pre>{log.join('\n')}</pre>
      </aside>
    </main>
  );
}
