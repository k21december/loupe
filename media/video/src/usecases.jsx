import React from 'react';
import {C, SERIF, SANS, MONO, useT, ramp, In, Box, Draw} from './lib.jsx';
import {Caption, View, Dash, Card, Row, Chip, Tick, Btn, Status, Tag, Eyebrow, Banner, Brackets, fade} from './ui.jsx';
import {SHARPER_VISION} from './config.js';

const Svg = ({children, w = 960, h = 620}) => <svg width={w} height={h} style={{position: 'absolute', left: 0, top: 0}}>{children}</svg>;

// ---- two camera modes -------------------------------------------------
const ChipArt = ({blur, noise}) => (
  <svg width="520" height="300" viewBox="0 0 520 300">
    <defs>
      <filter id="n"><feTurbulence baseFrequency="0.8" numOctaves="2" seed="4" /><feColorMatrix type="saturate" values="0" /></filter>
    </defs>
    <g style={{filter: `blur(${blur}px)`}}>
      {[0, 1, 2, 3, 4, 5, 6].map((i) => <g key={i}><rect x={70 + i * 58} y="20" width="28" height="60" fill="#b9b2a2" /><rect x={70 + i * 58} y="220" width="28" height="60" fill="#b9b2a2" /></g>)}
      <rect x="40" y="65" width="440" height="170" rx="10" fill="#1b1a17" stroke="#6d6250" strokeWidth="3" />
      <circle cx="78" cy="200" r="11" fill="#4a4438" />
      <text x="260" y="145" textAnchor="middle" fontFamily={MONO} fontWeight="600" fontSize="58" fill="#cfc8b8">NE555P</text>
      <text x="260" y="200" textAnchor="middle" fontFamily={MONO} fontSize="34" fill="#9d9686">TI 61A8 K</text>
    </g>
    <rect width="520" height="300" filter="url(#n)" opacity={noise} style={{mixBlendMode: 'overlay'}} />
  </svg>
);

export const Camera = () => {
  const t = useT();
  const stack = SHARPER_VISION ? ramp(t, 1.4, 1.4) : 0;
  const hi = t >= 3.4;
  const arrived = t >= 6;
  return (
    <>
      <View t={t} label={arrived ? 'PHOTO  HI-RES' : 'LIVE LOOK'} says={[[0.4, 'You', 'What chip is this?'], [2.2, 'Friday', 'Too soft to read. Get closer?'], [3.6, 'You', 'I\u2019ll take a photo.'], [6.3, 'Friday', 'NE555P. A 555 timer.']]}>
        <Box x={220} y={120}><ChipArt blur={arrived ? 0 : 7 - 2 * stack} noise={arrived ? 0 : 0.9 - 0.6 * stack} /></Box>
        {SHARPER_VISION && !arrived ? <Box x={32} y={70} style={{opacity: fade(t, 1.3, 3.3)}}><Chip>Stacking 8 live frames</Chip></Box> : null}
        {hi && !arrived ? (
          <Box x={780} y={50}>
            <Svg w={130} h={130}>
              <circle cx="65" cy="65" r="44" fill="#0A0A0A" stroke={C.line} strokeWidth="8" />
              <Draw t={t} at={4} dur={2} d="M65 21 A44 44 0 1 1 64.9 21" width={8} />
              <path d={`M65 65 L65 34`} stroke={C.ink} strokeWidth="5" transform={`rotate(${(t - 4) * 360} 65 65)`} />
            </Svg>
          </Box>
        ) : null}
      </View>
      <Dash button={<Btn style={{borderColor: C.amber}}>Settings</Btn>}>
        <Card>
          <div style={{padding: '18px 28px 0', fontFamily: SERIF, fontWeight: 600, fontSize: 32, color: C.ink}}>Settings</div>
          <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '12px 28px 8px', fontFamily: SANS, fontSize: 32, color: C.ink}}>
            High-res photo mode
            <span style={{width: 88, height: 50, borderRadius: 30, background: hi ? C.amber : C.line, position: 'relative'}}>
              <span style={{position: 'absolute', top: 6, left: 6 + 38 * ramp(t, 3.4, 0.3), width: 38, height: 38, borderRadius: 20, background: C.ink}} />
            </span>
          </div>
          <div style={{padding: '0 28px', fontFamily: SANS, fontSize: 22, lineHeight: 1.4, color: C.muted}}>
            Friday uses the 12 MP photos you take with the glasses{'\u2019'} capture button, once iCloud Photos brings them to this Mac.
          </div>
          <div style={{padding: '14px 28px 18px', fontFamily: MONO, fontSize: 23, color: arrived ? C.amber : C.muted}}>
            {arrived ? 'High-res photo added to the project' : hi ? 'Press the capture button. Waiting for iCloud' : 'Off: using the live stream'}
          </div>
        </Card>
      </Dash>
      <Caption t={t} lines={SHARPER_VISION
        ? [[0.2, 'Quick live look.', 'Live frames are stacked to cut noise.'], [3.5, 'Need detail? 12 MP photo mode, via iCloud.']]
        : [[0.2, 'Quick live look.'], [3.5, 'Need detail? 12 MP photo mode, via iCloud.']]} />
    </>
  );
};

// ---- schematic ----------------------------------------------------------
// The Map tab: the schematic in its frame, with a pool of light on the part being talked about.
const MapTab = ({t, light}) => (
  <Box x={20} y={16} w={917} h={293} style={{background: 'radial-gradient(ellipse 70% 65% at 50% 38%, #2a1f0d 0%, #14110b 55%, #0d0c0a 100%)'}}>
    <svg width="917" height="293" viewBox="0 36 960 450" style={{position: 'absolute', left: 0, top: 0}}>
      {light ? <circle cx={light[0]} cy={light[1]} r="82" fill={C.amber} opacity="0.2" /> : null}
      <Schematic t={t} />
    </svg>
    <Brackets w={917} h={293} len={26} />
    <Eyebrow dot style={{position: 'absolute', left: 22, top: 18}}>Schematic</Eyebrow>
  </Box>
);

const Schematic = ({t, scale = 1}) => (
  <g transform={`scale(${scale})`}>
    <Draw t={t} at={1.2} d="M200 250 V130 H330" />
    <Draw t={t} at={2.0} d="M330 130 l15 -26 30 52 30 -52 30 52 30 -52 15 26" />
    <Draw t={t} at={2.8} d="M480 130 H700 V210" />
    <Draw t={t} at={3.4} d="M664 210 H736 L700 272 Z M664 274 H736" />
    <Draw t={t} at={3.6} d="M748 218 l30 -24 M756 250 l30 -24" width={2} />
    <Draw t={t} at={4.0} d="M700 274 V400 H200 V310" />
    <Draw t={t} at={0.8} d="M160 252 H240 M178 280 H222 M160 308 H240" />
    <Draw t={t} at={4.6} d="M450 400 v30 M420 430 h60 M432 444 h36 M444 458 h12" />
    <g fontFamily={MONO} fontSize="32" fill={C.ink}>
      <text x="60" y="290" opacity={ramp(t, 1.4)}>5 V</text>
      <text x="355" y="80" opacity={ramp(t, 2.6)}>R1 330 &#937;</text>
      <text x="780" y="286" opacity={ramp(t, 3.8)}>D1</text>
    </g>
  </g>
);

export const Draft = () => {
  const t = useT();
  return (
    <>
      <View t={t} says={[[0.3, 'You', 'Draw it: 5 volts, 330 ohms, one LED.'], [5, 'Friday', 'Drawn. It\u2019s on your Map.']]}>
        <Svg><g fill="#3a3428">{Array.from({length: 120}, (_, i) => <circle key={i} cx={90 + (i % 15) * 56} cy={90 + Math.floor(i / 15) * 54} r="3" />)}</g><g transform="translate(42 50)"><Schematic t={t} scale={0.95} /></g></Svg>
      </View>
      <Dash active="Map"><MapTab t={t} /></Dash>
      <Caption t={t} lines={[[0.3, 'A schematic from scratch, by voice.']]} />
    </>
  );
};

// ---- guided wiring ------------------------------------------------------
const STEPS = [
  [1.0, 'LED: long leg row 15, short leg row 17'],
  [2.6, 'R1: from row 10 to row 15'],
  [4.2, 'Black wire: row 17 to ground'],
  [5.8, 'Last, the red wire: 5 V to row 10'],
];
const col = (row) => 120 + (row - 6) * 56;

// Where the Map's light sits for each step: LED, R1, ground, 5 V.
const LIGHTS = [[700, 240], [405, 130], [450, 425], [200, 280]];

export const Wiring = () => {
  const t = useT();
  const lit = ramp(t, 6.8, 0.4);
  const n = STEPS.filter((s) => t >= s[0]).length;
  return (
    <>
      <View t={t} says={[[0.2, 'You', 'Walk me through wiring it.'], ...STEPS.map(([at, s]) => [at, 'Friday', s])]}>
        <Svg>
          <rect x="60" y="90" width="840" height="390" rx="16" fill="#1d1a14" stroke="#6d6250" strokeWidth="2" />
          <path d="M90 118 H870" stroke="#a8372c" strokeWidth="3" /><path d="M90 456 H870" stroke="#4a5a8a" strokeWidth="3" />
          {Array.from({length: 14 * 6}, (_, i) => <rect key={i} x={col(6 + (i % 14)) - 5} y={170 + Math.floor(i / 14) * 50} width="10" height="10" rx="2" fill="#060605" />)}
          {[10, 15, 17].map((r) => <text key={r} x={col(r)} y="152" textAnchor="middle" fontFamily={MONO} fontSize="22" fill={C.muted}>{r}</text>)}
          <circle cx={col(16)} cy="270" r={130 * lit} fill={C.amber} opacity={0.22 * lit} />
          <Draw t={t} at={1.2} d={`M${col(15)} 275 V250 Q${col(15)} 215 ${col(16)} 215 Q${col(17)} 215 ${col(17)} 250 V275`} color="#cfc8b8" width={5} />
          <circle cx={col(16)} cy="240" r="34" fill={lit > 0 ? C.amber : '#4a3a12'} opacity={ramp(t, 1.0)} />
          <Draw t={t} at={2.8} d={`M${col(10)} 225 H${col(15)}`} color="#cfc8b8" width={6} />
          <g opacity={ramp(t, 3.2)}>
            <rect x={col(11)} y="208" width="168" height="34" rx="16" fill="#8d7750" />
            {[20, 48, 76].map((x, i) => <rect key={x} x={col(11) + x} y="208" width="12" height="34" fill={['#c96f1f', '#c96f1f', '#5a3a1a'][i]} />)}
          </g>
          <Draw t={t} at={4.4} d={`M${col(17)} 325 C${col(18)} 370 ${col(17)} 420 ${col(17)} 456`} color="#77736a" width={9} />
          <Draw t={t} at={6.0} d={`M${col(10)} 118 C${col(9)} 160 ${col(10)} 180 ${col(10)} 225`} color="#d0483a" width={9} />
        </Svg>
      </View>
      <Dash active="Map"><MapTab t={99} light={lit > 0 ? LIGHTS[0] : LIGHTS[n - 1]} /></Dash>
      <Caption t={t} lines={[[0.3, 'Guided wiring, one connection at a time.'], [5.6, 'Power goes in last.']]} />
    </>
  );
};

// ---- hands-free logging -------------------------------------------------
export const Logging = () => {
  const t = useT();
  const rows = [
    [1.6, 'R1', 'resistance', '330 \u03A9'],
    [3.4, 'V1', 'voltage on R1', '3.02 V'],
    [5.2, 'I1', 'current', '9.1 mA'],
  ];
  const gone = ramp(t, 9.3, 0.35) * (1 - ramp(t, 10.6, 0.35));
  const probe = t < 2.6 ? '330 \u03A9' : t < 4.4 ? '3.02 V' : '9.1 mA';
  return (
    <>
      <View t={t} says={[
        [0.4, 'You', 'Log it. That\u2019s my resistor.'], [1.7, 'Friday', 'R1, 330 ohms.'],
        [3.1, 'You', 'Log that voltage.'], [3.8, 'Friday', 'V1, 3.02 volts.'],
        [4.9, 'You', 'And the current.'], [5.6, 'Friday', 'I1, 9.1 milliamps.'],
        [6.6, 'You', 'Delete the last reading.'], [7.6, 'Friday', 'Delete I1, 9.1 mA. Yes?'],
        [8.9, 'You', 'Yes.'], [10.2, 'You', 'Undo that.'],
      ]}>
        <Svg>
          <rect x="300" y="90" width="360" height="370" rx="36" fill="#15130f" stroke="#7d705a" strokeWidth="3" />
          <rect x="332" y="124" width="296" height="150" rx="12" fill="#0c0b08" />
          <text x="480" y="225" textAnchor="middle" fontFamily={MONO} fontWeight="600" fontSize="68" fill={C.amber}>{probe}</text>
          <circle cx="480" cy="368" r="48" fill="none" stroke="#7d705a" strokeWidth="3" />
          <path d="M480 368 L508 340" stroke={C.amber} strokeWidth="7" strokeLinecap="round" />
          <path d="M360 440 C280 520 180 420 60 520" stroke="#2e2b26" strokeWidth="10" fill="none" />
          <path d="M600 440 C680 520 780 420 900 520" stroke="#a8372c" strokeWidth="10" fill="none" />
        </Svg>
      </View>
      <Dash active="Readings">
        <Card>
          <Row head cells={['Label', 'Part', 'Name', 'Value', 'Unit']} />
          {rows.map(([at, id, what, val]) => {
            const del = id === 'I1' ? gone : 0;
            return <Row key={id} cells={[id, 'R1', what, ...val.split(' ')]} style={{opacity: ramp(t, at) * (1 - del), transform: `translateX(${del * 200}px)`, background: id === 'I1' && t > 7.6 && t < 9.3 ? '#2a1c00' : 'transparent'}} />;
          })}
        </Card>
        <Box x={20} y={246} w={917} style={{opacity: ramp(t, 9.5)}}>
          <Banner button={t < 10.6 ? 'Undo' : null}>{t < 10.6 ? 'I1 moved to trash' : 'I1 restored'}</Banner>
        </Box>
      </Dash>
      <Caption t={t} lines={[[0.3, 'Log it. Hands stay on the probes.'], [3.2, 'Named for what you measured.'], [6.6, 'Delete asks first. Undo brings it back.']]} />
    </>
  );
};

// ---- math ---------------------------------------------------------------
export const MathShot = () => {
  const t = useT();
  const line = (at, s, color = C.ink, size = 64) => <In t={t} at={at} style={{fontFamily: SERIF, fontSize: size, color, textAlign: 'center', marginTop: 34}}>{s}</In>;
  return (
    <>
      <View t={t} says={[[0.2, 'You', 'What current should R1 carry?'], [3, 'Friday', '9.15 mA. You measured 9.1.']]}>
        <Box x={0} y={80} w={960}>
          {line(0.6, <>I = V<sub>1</sub> / R<sub>1</sub></>)}
          {line(1.4, <>= 3.02 V / 330 &#937;</>)}
          {line(2.2, <>= 9.15 mA</>, C.amber, 100)}
        </Box>
      </View>
      <Dash active="Calculations">
        <Card style={{padding: '18px 28px'}}>
          <div style={{fontFamily: SERIF, fontWeight: 600, fontSize: 28, color: C.ink}}><span style={{fontFamily: MONO}}>CALC1</span> current through R1</div>
          <div style={{fontFamily: SERIF, fontSize: 36, color: C.ink, margin: '6px 0 8px'}}>v / r</div>
          {[['v', '3.02 V (V1)'], ['r', '330 \u03A9 (R1)']].map(([k, v]) => (
            <div key={k} style={{fontFamily: MONO, fontSize: 22, lineHeight: 1.45, color: C.ink}}><span style={{display: 'inline-block', width: 50, color: C.muted}}>{k}</span>{v}</div>
          ))}
          <div style={{borderTop: `1px solid ${C.line}`, marginTop: 12, paddingTop: 8, fontFamily: SERIF, fontWeight: 600, fontSize: 44, color: C.amber}}><span style={{opacity: ramp(t, 2.4)}}>= 9.15 mA</span></div>
        </Card>
      </Dash>
      <Caption t={t} lines={[[0.3, 'Tested math, formula shown.']]} />
    </>
  );
};

// ---- PCB ------------------------------------------------------------------
export const Pcb = () => {
  const t = useT();
  const traces = ['M250 240 H330 L390 180 H560', 'M250 290 H360 L420 350 H560', 'M250 340 H300 L380 420 H650 V370', 'M610 180 H700 L750 230 V300', 'M610 350 H690 L720 320 H750', 'M250 190 H290 L330 150 H720 L780 210'];
  return (
    <>
      <View t={t} label="NEW BOARD: ESP32 DEMO" says={[[0.2, 'You', 'Design a PCB for an ESP32 board.'], [3.4, 'Friday', 'ERC and DRC pass. It\u2019s a draft.']]}>
        <Svg>
          <rect x="140" y="80" width="680" height="400" rx="22" fill="#0e2418" stroke="#8a7a5c" strokeWidth="3" />
          <rect x="160" y="150" width="90" height="220" rx="6" fill="#0c0b08" stroke="#8a7a5c" />
          <rect x="560" y="140" width="50" height="260" rx="4" fill="#0c0b08" stroke="#8a7a5c" />
          <rect x="750" y="210" width="44" height="130" rx="4" fill="#0c0b08" stroke="#8a7a5c" />
          <text x="205" y="268" textAnchor="middle" fontFamily={MONO} fontSize="22" fill={C.muted} transform="rotate(-90 205 262)">ESP32</text>
          {traces.map((d, i) => <Draw key={d} t={t} at={0.6 + i * 0.3} dur={0.8} d={d} width={6} />)}
          {[[180, 100], [780, 100], [180, 450], [780, 450]].map(([x, y]) => <circle key={`${x}${y}`} cx={x} cy={y} r="13" fill="#060605" stroke="#cfc8b8" strokeWidth="4" />)}
        </Svg>
      </View>
      <Dash active="PCB">
        <Card style={{padding: '18px 0 6px'}}>
          <div style={{padding: '0 28px', display: 'flex', alignItems: 'center', gap: 16, fontFamily: SERIF, fontWeight: 600, fontSize: 32, color: C.ink}}>ESP32 demo <Tag>DRAFT</Tag></div>
          <div style={{padding: '6px 28px 14px', fontFamily: SANS, fontSize: 22, color: C.muted}}>DRAFT for your review. Not ordered.</div>
          {[[2.8, 'ERC', 'Schematic check, 0 errors'], [3.3, 'DRC', 'Board rules check, 0 errors']].map(([at, id, s]) => (
            <Row key={id} size={26} widths={[110, 610, 140]} bold={[0]} cells={[id, <span style={{color: C.muted}}>{s}</span>, <><Tick size={24} /> pass</>]} style={{fontFamily: MONO, padding: '13px 28px', opacity: ramp(t, at)}} />
          ))}
        </Card>
      </Dash>
      <Caption t={t} lines={[[0.3, 'Design a PCB by asking.'], [3, 'ERC and DRC pass. Still marked DRAFT.']]} />
    </>
  );
};

// ---- full dashboard + chat ------------------------------------------------
const FEED = [
  [<><b>I1</b> <b style={{color: C.amber}}>9.1</b> mA</>, 'current', '14:32'],
  [<><b>V1</b> <b style={{color: C.amber}}>3.02</b> V</>, 'voltage on R1', '14:31'],
  [<span style={{fontFamily: SERIF, fontStyle: 'italic'}}>log that voltage</span>, 'heard', '14:31'],
  [<><b>CALC1</b> R1 current</>, 'calc', '14:30'],
  [<><b>R1</b> <b style={{color: C.amber}}>330</b> {'\u03A9'}</>, 'resistance', '14:28'],
];
export const Board = () => {
  const t = useT();
  const q = 'what\u2019s the current through R1';
  const busy = t > 2.6 && t < 3.2;
  const cols = [90, 240, 110, 60];
  return (
    <>
      <Dash active="Readings" y={100} h={1030} status={<>
        <Status name="Glasses" state="Connected" live />
        <Status name="Friday" state={busy ? 'Thinking' : 'Idle'} live={busy} />
        <Btn>Export</Btn><Btn>Settings</Btn>
      </>}>
        <Box x={0} y={0} w={632} h={884} style={{borderRight: `1.5px solid ${C.line}`}}>
          <Card style={{margin: '18px 18px 0 20px'}}>
            <Row head widths={cols} cells={['Label', 'Name', 'Value', 'Unit']} />
            <Row widths={cols} bold={[0, 2]} cells={['R1', 'resistance', '330', '\u03A9']} />
            <Row widths={cols} bold={[0, 2]} cells={['V1', 'voltage on R1', '3.02', 'V']} />
            <Row widths={cols} bold={[0, 2]} cells={['I1', 'current', '9.1', 'mA']} />
          </Card>
          <Box x={20} y={268} w={594} h={596} style={{border: `1.5px solid ${C.line}`, borderRadius: 16, background: C.panel}}>
            <div style={{display: 'flex', justifyContent: 'space-between', padding: '14px 22px', borderBottom: `1px solid ${C.line}`}}>
              <Eyebrow>Chat with Friday</Eyebrow>
              <Btn style={{fontSize: 18, padding: '4px 14px', borderRadius: 20, color: C.muted}}>New chat</Btn>
            </div>
            <div style={{margin: '26px 22px 0', textAlign: 'right', height: 60}}>
              {t > 2.6 ? <span style={{display: 'inline-block', background: '#2a1c00', borderRadius: 14, padding: '11px 20px', fontFamily: SANS, fontSize: 27, color: C.ink}}>{q}</span> : null}
            </div>
            <In t={t} at={3.2} style={{margin: '26px 22px', fontFamily: SANS, fontSize: 27, color: C.ink}}>
              <span style={{fontFamily: MONO, fontSize: 20, color: C.amber, marginRight: 18}}>Friday</span>I1, through R1: <b style={{color: C.amber}}>9.1 mA</b> measured.
            </In>
            <Box x={20} y={516} w={552} style={{display: 'flex', gap: 12}}>
              <span style={{flex: 1, border: `1.5px solid ${t > 1 && t < 2.6 ? C.amber : C.line}`, borderRadius: 11, padding: '10px 18px', fontFamily: SANS, fontSize: 25, background: C.bg, color: t > 1 && t < 2.6 ? C.ink : C.muted}}>
                {t > 1 && t < 2.6 ? q.slice(0, Math.floor((t - 1) * 22)) || '\u00A0' : 'Type to Friday\u2026'}
              </span>
              <Btn primary style={{fontSize: 25, padding: '10px 22px'}}>Send</Btn>
            </Box>
          </Box>
        </Box>
        <Box x={634} y={0} w={323} h={884}>
          <Eyebrow dot style={{padding: '24px 22px 12px'}}>Live feed</Eyebrow>
          {FEED.map(([main, sub, at], i) => (
            <In key={sub + at} t={t} at={0.3 + i * 0.18} style={{padding: '15px 22px', borderTop: i ? `1px solid ${C.line}` : 'none', fontFamily: SANS, fontSize: 25, color: C.ink}}>
              <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'baseline'}}><span>{main}</span><span style={{fontFamily: MONO, fontSize: 17, color: C.muted}}>{at}</span></div>
              <div style={{fontFamily: MONO, fontSize: 18, color: C.muted, marginTop: 5}}>{sub}</div>
            </In>
          ))}
        </Box>
      </Dash>
      <Caption t={t} lines={[[0.2, 'See it all. Or just type.']]} />
    </>
  );
};

// ---- export + send (9 s) ----------------------------------------------------
const Check = ({t, at, label}) => (
  <div style={{display: 'flex', alignItems: 'center', gap: 22, fontFamily: SANS, fontSize: 38, color: C.ink, marginTop: 26}}>
    <span style={{width: 44, height: 44, borderRadius: 8, border: `3px solid ${C.amber}`, background: t >= at ? C.amber : 'transparent', color: C.bg, fontSize: 34, lineHeight: '44px', textAlign: 'center', fontWeight: 700}}>{t >= at ? <Tick color={C.bg} size={38} /> : null}</span>
    {label}
  </div>
);
const File = ({name, sub, style}) => (
  <div style={{border: `2px solid ${C.amber}`, borderRadius: 16, padding: '22px 30px', background: '#171104', fontFamily: MONO, ...style}}>
    <div style={{fontSize: 34, color: C.ink}}>{name}</div>
    <div style={{fontSize: 24, color: C.muted, marginTop: 8}}>{sub}</div>
  </div>
);

export const Export = () => {
  const t = useT();
  const phase = t < 5 ? 0 : t < 7 ? 1 : 2;
  return (
    <>
      <Box x={60} y={100} w={960} h={130} style={{fontFamily: SERIF, fontStyle: 'italic', fontSize: 44, lineHeight: 1.35, color: C.ink, textAlign: 'center'}}>
        <span style={{fontFamily: MONO, fontStyle: 'normal', fontSize: 24, color: C.amber}}>You </span>
        &ldquo;Friday, export this project to Excel and send it to Ryan.&rdquo;
      </Box>
      {phase < 2 ? (
        <>
          <Box x={90} y={330} w={420}>
            <div style={{fontFamily: MONO, fontSize: 24, color: C.muted}}>INCLUDE</div>
            {['Readings', 'Calculations', 'Schematics', 'Photos'].map((s, i) => <Check key={s} t={t} at={1.6 + i * 0.4} label={s} />)}
          </Box>
          <Box x={540} y={330} w={450}>
            <In t={t} at={3.5}><File name="LED-test.xlsx" sub="readings + live formulas" /></In>
            <In t={t} at={4.1} style={{marginTop: 26}}><File name="LED-test.zip" sub="schematics + photos" /></In>
          </Box>
        </>
      ) : null}
      {phase === 1 ? (
        <In t={t} at={5} style={{position: 'absolute', left: 90, top: 720, width: 900, textAlign: 'center'}}>
          <div style={{fontFamily: SERIF, fontSize: 44, color: C.ink}}><span style={{fontFamily: MONO, fontSize: 24, color: C.amber}}>Friday </span>Send to Ryan, ryan@example.com?</div>
          <In t={t} at={5.9} style={{fontFamily: SERIF, fontStyle: 'italic', fontSize: 44, color: C.ink, marginTop: 34}}><span style={{fontFamily: MONO, fontStyle: 'normal', fontSize: 24, color: C.amber}}>You </span>&ldquo;Yes, send it.&rdquo;</In>
          <In t={t} at={6.4} style={{marginTop: 34}}><Chip>Then approve on your Mac</Chip></In>
        </In>
      ) : null}
      {phase === 2 ? (
        <>
          <In t={t} at={7} style={{position: 'absolute', left: 60, top: 270, width: 960}}>
            <div style={{border: `1.5px solid ${C.line}`, borderRadius: 22, background: C.panel, padding: '30px 36px'}}>
              <div style={{fontFamily: MONO, fontSize: 24, color: C.muted}}>RYAN&rsquo;S INBOX</div>
              <div style={{fontFamily: SANS, fontSize: 38, color: C.ink, marginTop: 20}}>LED test export</div>
              <div style={{fontFamily: MONO, fontSize: 28, color: C.amber, marginTop: 14}}>LED-test.xlsx &nbsp; LED-test.zip</div>
            </div>
          </In>
          <Dash active="Readings" y={610} h={460} button={<Btn style={t > 7.4 ? {borderColor: C.amber} : null}>Export</Btn>}>
            <In t={t} at={7.6}>
              <Card style={{margin: '36px 150px', padding: '22px 30px 26px'}}>
                <div style={{fontFamily: SERIF, fontWeight: 600, fontSize: 34, color: C.ink}}>Export</div>
                <div style={{fontFamily: SANS, fontSize: 23, lineHeight: 1.4, color: C.muted, margin: '8px 0 16px'}}>Sheets go in one Excel workbook. Adding files makes a zip.</div>
                <div style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between', height: 52, fontFamily: SANS, fontSize: 25, color: C.ink}}>
                  <span style={{opacity: ramp(t, 8.0, 0.3)}}>LED-test.zip <span style={{color: C.amber, textDecoration: 'underline', textUnderlineOffset: 5, marginLeft: 14}}>Download</span></span>
                  <Btn primary style={{fontSize: 24}}>Make export</Btn>
                </div>
              </Card>
            </In>
          </Dash>
        </>
      ) : null}
      <Caption t={t} lines={[[0.3, 'Export to Excel. Pick what goes in.'], [5, 'It confirms the recipient before sending.'], [7, 'Or use the Export button.']]} />
    </>
  );
};
