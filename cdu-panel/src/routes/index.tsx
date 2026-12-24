import { createFileRoute } from '@tanstack/react-router';
import { useEffect, useRef, useState } from 'react';
import { EMPTY, REPORT_ID, allowed, report, type Label, type Panel } from '../arinc';
import { Cdu, type Cursor } from '../Cdu';
import { CONTROLS, type SetControls } from '../controls';
import { Msu } from '../Msu';
import { useHid } from '../useHid';

export const Route = createFileRoute('/')({ component: Home });

const LABELS: Label[] = ['001', '004', '002'];
const hex = (d: number[]) => d.map((b) => b.toString(16).padStart(2, '0').toUpperCase()).join(' ');

function Home() {
  const [panel, setPanel] = useState<Panel>(EMPTY);
  const [cursor, setCursor] = useState<Cursor>({ field: 'left', i: 0 });
  const [controls, setControls] = useState(CONTROLS);
  const set: SetControls = (c) => setControls((old) => ({ ...old, ...c }));
  const [auto, setAuto] = useState(true);
  const [repeat, setRepeat] = useState(false);
  const [log, setLog] = useState<string[]>([]);
  const { device, error, connect, send } = useHid();
  const sent = useRef<Partial<Record<Label, string>>>({});
  const latest = useRef(panel);
  // eslint-disable-next-line react-hooks/refs
  latest.current = panel;

  const sendLabel = async (label: Label, quiet = false) => {
    const data = report(label, latest.current);
    if ((await send(REPORT_ID[label], data)) && !quiet) {
      const time = new Date().toLocaleTimeString('de-DE');
      setLog((l) => [`${time}  Label ${label}  ${hex(data)}`, ...l].slice(0, 8));
    }
  };

  useEffect(() => {
    sent.current = {};
  }, [device]);

  useEffect(() => {
    if (!auto || !device) {
      return;
    }
    for (const label of LABELS) {
      const key = hex(report(label, panel));
      if (sent.current[label] !== key) {
        sent.current[label] = key;
        sendLabel(label);
      }
    }
  }, [panel, auto, device]);

  useEffect(() => {
    if (!repeat) {
      return;
    }
    const t = setInterval(() => LABELS.forEach((l) => sendLabel(l, true)), 200);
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

  return (
    <main>
      <div className="panels">
        <Msu controls={controls} set={set} />
        <Cdu
          panel={panel}
          cursor={cursor}
          controls={controls}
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
        {check('Send on change', auto, setAuto)}
        {check('Repeat every 200 ms', repeat, setRepeat)}
        {check('Block insert in POS', panel.blockInsert, (v) => setPanel({ ...panel, blockInsert: v }))}
        {check('Exit insert', panel.exitInsert, (v) => setPanel({ ...panel, exitInsert: v }))}
        {LABELS.map((l) => (
          <button key={l} disabled={!device} onClick={() => sendLabel(l)}>
            Send label {l}
            <code>{hex(report(l, panel))}</code>
          </button>
        ))}
        <button onClick={() => setPanel(EMPTY)}>Clear panel</button>
        <pre>{log.join('\n')}</pre>
      </aside>
    </main>
  );
}
