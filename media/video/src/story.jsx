import React from 'react';
import {C, SERIF, SANS, MONO, useT, ramp, In, Box, Draw} from './lib.jsx';
import {Caption, Mark, Chip, Brackets} from './ui.jsx';

// A hand coming from below, pinching a probe. Tip is at (0,0).
const HandProbe = ({color, flip}) => {
  const k = flip ? -1 : 1;
  const finger = (d, w) => (
    <g>
      <path d={d} stroke="#8a7a5c" strokeWidth={w + 5} fill="none" strokeLinecap="round" strokeLinejoin="round" />
      <path d={d} stroke="#1c1811" strokeWidth={w} fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </g>
  );
  return (
    <g transform={`scale(${k} 1)`}>
      {finger('M-330 520 L-175 330', 150)}
      {finger('M-175 330 L-92 232 L-20 214', 46)}
      {finger('M-200 320 L-128 190 L-52 150', 46)}
      <path d="M0 0 L-24 70" stroke="#d8d2c4" strokeWidth="6" strokeLinecap="round" />
      <path d="M-24 70 L-92 262" stroke={color} strokeWidth="30" strokeLinecap="round" />
      <path d="M-92 262 C-130 380 -40 470 -10 640" stroke={color} strokeWidth="9" fill="none" />
      {finger('M-168 262 L-116 178 L-62 138', 44)}
    </g>
  );
};

const Paper = ({x, y, rot, title, lines, t, at}) => {
  const p = ramp(t, at, 0.8);
  return (
    <g transform={`translate(${x + (1 - p) * (x < 540 ? -420 : 420)} ${y}) rotate(${rot})`}>
      <rect width="330" height="420" rx="8" fill="#171510" stroke="#6d6250" strokeWidth="2" />
      <text x="26" y="50" fontFamily={MONO} fontSize="26" fill={C.ink}>{title}</text>
      {Array.from({length: lines}, (_, i) => (
        <path key={i} d={`M26 ${88 + i * 34} h${180 + ((i * 67) % 100)}`} stroke="#4a4438" strokeWidth="4" />
      ))}
    </g>
  );
};

export const Hook = () => {
  const t = useT();
  const lamp = t < 0.3 ? 0 : 0.35 + 0.65 * ramp(t, 0.3, 0.5);
  const reading = t > 2 ? 1 - ramp(t, 3.6, 0.5) : 0;
  const push = 1 + 0.05 * ramp(t, 0, 6, (v) => v);
  return (
    <>
      <div style={{position: 'absolute', inset: 0, opacity: lamp, background: 'radial-gradient(ellipse 62% 46% at 50% 42%, #3a2a0c 0%, #1a140a 50%, #0A0A0A 100%)'}} />
      <svg width="1080" height="1350" style={{position: 'absolute', opacity: lamp, transform: `scale(${push})`}}>
        <Paper t={t} at={1.6} x={30} y={150} rot={-9} title="datasheet.pdf" lines={9} />
        <Paper t={t} at={2.6} x={730} y={110} rot={8} title="notebook" lines={8} />
        <g transform="translate(340 190)">
          <rect width="400" height="300" rx="34" fill="#15130f" stroke="#7d705a" strokeWidth="3" />
          <rect x="34" y="34" width="332" height="150" rx="12" fill="#0c0b08" stroke={C.line} strokeWidth="2" />
          <text x="340" y="140" textAnchor="end" fontFamily={MONO} fontWeight="600" fontSize="92" fill={C.amber} opacity={reading}>1.62 V</text>
          {t > 4.1 ? <text x="340" y="140" textAnchor="end" fontFamily={MONO} fontSize="92" fill="#4a4438">- - - -</text> : null}
          <circle cx="200" cy="244" r="34" fill="none" stroke="#7d705a" strokeWidth="3" />
          <path d="M200 244 L220 222" stroke={C.amber} strokeWidth="6" strokeLinecap="round" />
        </g>
        <g transform="translate(170 760)">
          <rect width="740" height="190" rx="14" fill="#10221a" stroke="#6d6250" strokeWidth="2" />
          {[0, 1, 2, 3, 4, 5].map((i) => <path key={i} d={`M${60 + i * 118} 40 h50 v60 h44`} stroke="#8a6a1c" strokeWidth="5" fill="none" />)}
          {[0, 1, 2, 3].map((i) => <rect key={i} x={100 + i * 165} y="112" width="80" height="36" rx="5" fill="#0c0b08" stroke="#8a7a5c" />)}
        </g>
        <g transform={`translate(${400 + Math.sin(t * 5) * 3} 800)`}><HandProbe color="#2e2b26" /></g>
        <g transform={`translate(${680 + Math.cos(t * 4) * 3} 800)`}><HandProbe color="#a8372c" flip /></g>
      </svg>
      <Caption t={t} lines={[[0.8, 'Two hands. Both busy.'], [3.6, 'So who writes it down?']]} />
    </>
  );
};

const Glasses = ({t}) => (
  <svg width="1080" height="420" viewBox="0 0 1080 420">
    <Draw t={t} at={0.3} d="M150 160 C150 120 190 108 300 108 C420 108 470 130 466 190 C460 282 410 318 320 318 C206 318 158 270 150 160 Z" color={C.ink} width={12} />
    <Draw t={t} at={0.5} d="M930 160 C930 120 890 108 780 108 C660 108 610 130 614 190 C620 282 670 318 760 318 C874 318 922 270 930 160 Z" color={C.ink} width={12} />
    <Draw t={t} at={0.9} d="M466 172 C500 138 580 138 614 172" color={C.ink} width={12} />
    <Draw t={t} at={1.0} d="M150 148 L60 120 M930 148 L1020 120" color={C.ink} width={12} />
    <circle cx="898" cy="148" r="14" fill={C.amber} opacity={ramp(t, 1.5)} />
    <circle cx="760" cy="208" r="120" fill={C.amber} opacity={0.14 * ramp(t, 1.3)} />
  </svg>
);

export const Meet = () => {
  const t = useT();
  return (
    <>
      <Box x={0} y={190} w={1080}><Glasses t={t} /></Box>
      <In t={t} at={1.2} style={{position: 'absolute', left: 0, top: 660, width: 1080, display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 30}}>
        <Mark size={180} p={ramp(t, 1.2, 1)} />
        <div style={{fontFamily: SERIF, fontSize: 170, color: C.ink}}>Loupe</div>
      </In>
      <In t={t} at={2} style={{position: 'absolute', top: 900, width: 1080, textAlign: 'center', fontFamily: SERIF, fontStyle: 'italic', fontSize: 38, color: C.muted}}>
        Ask for it as &ldquo;Friday&rdquo;.
      </In>
      <Caption t={t} lines={[[0.8, 'Loupe. A lab partner in your glasses.']]} />
    </>
  );
};

const Qr = ({size = 300}) => {
  const n = 25;
  const cells = [];
  const finder = (x, y) => (x < 8 && y < 8) || (x > 16 && y < 8) || (x < 8 && y > 16);
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++)
    if (!finder(x, y) && (Math.abs(Math.sin(x * 12.9898 + y * 78.233) * 43758.5453) % 1) < 0.46) cells.push(<rect key={`${x}-${y}`} x={x} y={y} width="1" height="1" />);
  const eye = (x, y) => <g key={`e${x}${y}`}><rect x={x} y={y} width="7" height="7" /><rect x={x + 1} y={y + 1} width="5" height="5" fill={C.ink} /><rect x={x + 2} y={y + 2} width="3" height="3" /></g>;
  return (
    <svg width={size} height={size} viewBox="-2 -2 29 29" fill="#0A0A0A" style={{background: C.ink, borderRadius: 12}}>
      {cells}{eye(0, 0)}{eye(18, 0)}{eye(0, 18)}
    </svg>
  );
};

const typed = (t, at, text, cps = 34) => text.slice(0, Math.max(0, Math.floor((t - at) * cps)));

export const Start = () => {
  const t = useT();
  const lines = [
    [0.4, '$ git clone <repo-url> loupe'],
    [1.5, '$ cd loupe && ./install_loupe.sh'],
    [2.9, '$ .venv/bin/python -m friday.pair'],
  ];
  const phone = ramp(t, 4.0, 0.9);
  return (
    <>
      <Box x={60} y={110} w={960} h={330} style={{background: C.panel, border: `1.5px solid ${C.line}`, borderRadius: 22, padding: '40px 44px', boxSizing: 'border-box', fontFamily: MONO, fontSize: 36, color: C.ink, lineHeight: 2.2}}>
        {lines.map(([at, s]) => <div key={at} style={{height: 80}}>{typed(t, at, s)}</div>)}
      </Box>
      <In t={t} at={3.5} style={{position: 'absolute', left: 230, top: 540}}><Qr size={400} /></In>
      <Box x={1100 - 430 * phone} y={500} w={260} h={520} style={{border: `5px solid ${C.ink}`, borderRadius: 44, background: '#0d0c0a'}}>
        <Box x={25} y={140} w={200} h={200}>
          <In t={t} at={4.8} style={{position: 'absolute', left: 30, top: 30}}><Qr size={140} /></In>
          <Brackets w={200} h={200} />
        </Box>
        <In t={t} at={5.2} style={{position: 'absolute', top: 380, width: 250, textAlign: 'center'}}><Chip>Paired</Chip></In>
      </Box>
      <Caption t={t} lines={[[0.4, 'Clone. One install command. Scan to pair.', 'Needs a Mac, Xcode, Meta glasses, Claude Code and Meta developer verification.']]} />
    </>
  );
};

export const Safety = () => {
  const t = useT();
  return (
    <>
      <svg width="1080" height="1350" style={{position: 'absolute'}}>
        <g transform="translate(250 190)">
          <rect x="30" y="0" width="520" height="290" rx="36" fill="#17150f" stroke="#8a7a5c" strokeWidth="3" />
          <rect x="550" y="80" width="34" height="50" rx="6" fill="#a8372c" /><rect x="550" y="170" width="34" height="50" rx="6" fill="#2e2b26" />
          <text x="290" y="130" textAnchor="middle" fontFamily={MONO} fontWeight="600" fontSize="54" fill={C.ink}>Li-Po 3S</text>
          <text x="290" y="200" textAnchor="middle" fontFamily={MONO} fontSize="40" fill={C.muted}>11.1 V lithium pack</text>
        </g>
      </svg>
      <In t={t} at={0.5} style={{position: 'absolute', left: 90, top: 550, width: 900}}>
        <div style={{fontFamily: SANS, fontSize: 30, color: C.muted, fontStyle: 'italic', marginBottom: 22}}>You: &ldquo;Walk me through wiring this pack.&rdquo;</div>
        <div style={{border: `4px solid ${C.amber}`, borderRadius: 22, padding: '38px 44px', background: '#171104'}}>
          <div style={{fontFamily: MONO, fontWeight: 600, fontSize: 62, color: C.amber}}>HAZARD</div>
          <div style={{fontFamily: SERIF, fontSize: 52, lineHeight: 1.3, color: C.ink, marginTop: 14}}>This can hurt you. De-energize it and get someone qualified.</div>
          <In t={t} at={2} style={{fontFamily: SANS, fontSize: 36, color: C.ink, marginTop: 24}}>No wiring steps from me.</In>
        </div>
      </In>
      <Caption t={t} lines={[[0.6, 'Hazards come first.'], [3, 'It will never tell you it\u2019s \u201csafe\u201d.']]} />
    </>
  );
};

export const Close = () => {
  const t = useT();
  return (
    <>
      <div style={{position: 'absolute', inset: 0, background: 'radial-gradient(ellipse 60% 40% at 50% 40%, #2a1e08 0%, #0A0A0A 100%)'}} />
      <Box x={0} y={300} w={1080} style={{display: 'flex', flexDirection: 'column', alignItems: 'center'}}>
        <Mark size={300} p={ramp(t, 0, 1.2)} />
        <In t={t} at={0.3} style={{fontFamily: SERIF, fontSize: 210, color: C.ink}}>Loupe</In>
        <In t={t} at={0.8} style={{fontFamily: SANS, fontSize: 48, color: C.ink, textAlign: 'center', lineHeight: 1.7, marginTop: 40}}>
          Open source. Built on VisionClaude.<br /><span style={{color: C.amber}}>Link in comments.</span>
        </In>
      </Box>
    </>
  );
};
