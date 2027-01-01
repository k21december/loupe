import React from 'react';
import {C, SERIF, SANS, MONO, In, Box, ramp} from './lib.jsx';

// Bottom caption. `lines` = [[startSeconds, text, smallText?]]; the latest started one shows.
export const Caption = ({t, lines}) => {
  const cur = [...lines].reverse().find((l) => t >= l[0]);
  if (!cur) return null;
  return (
    <>
    <Box x={0} y={1110} w={1080} h={240} style={{background: 'linear-gradient(rgba(10,10,10,0), #0A0A0A 32%)'}} />
    <Box x={60} y={1160} w={960} h={170} style={{textAlign: 'center'}}>
      <In key={cur[0]} t={t} at={cur[0]} dur={0.35} y={12}>
        <div style={{fontFamily: SANS, fontSize: 46, lineHeight: 1.22, color: C.ink, fontWeight: 500}}>{cur[1]}</div>
        {cur[2] ? <div style={{fontFamily: SANS, fontSize: 28, lineHeight: 1.35, color: C.muted, marginTop: 10}}>{cur[2]}</div> : null}
      </In>
    </Box>
    </>
  );
};

export const Brackets = ({w, h, len = 36, color = C.amber}) => (
  <svg width={w} height={h} style={{position: 'absolute', left: 0, top: 0}}>
    <path d={`M2 ${len}V2H${len} M${w - len} 2H${w - 2}V${len} M${w - 2} ${h - len}V${h - 2}H${w - len} M${len} ${h - 2}H2V${h - len}`}
      fill="none" stroke={color} strokeWidth="3" />
  </svg>
);

// What the glasses see (top), 960 x 620.
export const View = ({t, label = 'GLASSES VIEW', says = [], children}) => {
  const cur = [...says].reverse().find((s) => t >= s[0]);
  return (
    <Box x={60} y={100} w={960} h={620} style={{borderRadius: 26, overflow: 'hidden', background: 'radial-gradient(ellipse 70% 65% at 50% 38%, #2a1f0d 0%, #14110b 55%, #0d0c0a 100%)'}}>
      {children}
      <Brackets w={960} h={620} />
      <Box x={32} y={24} style={{fontFamily: MONO, fontSize: 22, letterSpacing: 3, color: C.muted, display: 'flex', alignItems: 'center', gap: 12}}>
        <span style={{width: 12, height: 12, borderRadius: 6, background: C.amber}} />{label}
      </Box>
      {cur ? (
        <Box x={32} y={510} w={896} style={{display: 'flex', justifyContent: 'center'}}>
          <In key={cur[0]} t={t} at={cur[0]} dur={0.3} y={14}>
            <div style={{background: 'rgba(10,10,10,0.9)', border: `1.5px solid ${cur[1] === 'You' ? C.line : C.amber}`, borderRadius: 18, padding: '14px 26px', display: 'flex', gap: 18, alignItems: 'baseline', maxWidth: 850}}>
              <span style={{fontFamily: MONO, fontSize: 22, color: C.amber, whiteSpace: 'nowrap'}}>{cur[1]}</span>
              <span style={{fontFamily: SERIF, fontSize: 32, color: C.ink, fontStyle: cur[1] === 'You' ? 'italic' : 'normal'}}>{cur[2]}</span>
            </div>
          </In>
        </Box>
      ) : null}
    </Box>
  );
};

// ---- the dashboard, drawn like the real one (friday/dashboard/static: index.html, style.css, app.js) ----
const TABS = ['Map', 'Readings', 'Calculations', 'Parts', 'Files', 'PCB'];
const LINE = `1.5px solid ${C.line}`;

const Brand = ({size = 30}) => (
  <span style={{display: 'flex', alignItems: 'center', gap: 10, fontFamily: SERIF, fontWeight: 600, fontSize: size, color: C.ink}}>
    <Mark size={size + 8} />Loupe
  </span>
);

export const Btn = ({children, primary, style}) => (
  <span style={{alignSelf: 'center', fontFamily: SANS, fontSize: 22, padding: '8px 18px', borderRadius: 11, whiteSpace: 'nowrap',
    border: primary ? `1.5px solid ${C.amber}` : LINE, background: primary ? C.amber : C.panel, color: primary ? C.bg : C.ink,
    fontWeight: primary ? 600 : 400, ...style}}>{children}</span>
);

export const Status = ({name, state, live}) => {
  const color = live ? C.amber : C.muted;
  return (
    <span style={{alignSelf: 'center', fontFamily: MONO, fontSize: 19, padding: '7px 16px', borderRadius: 30, whiteSpace: 'nowrap', color,
      border: `1.5px solid ${live ? C.amber : C.line}`}}>
      {name}
      <span style={{display: 'inline-block', width: 10, height: 10, borderRadius: 6, border: `1.5px solid ${color}`, margin: '0 9px', background: live ? C.amber : 'transparent'}} />
      {state}
    </span>
  );
};

// `status` adds the full header row; without it the brand sits in the tab row (the panel under the glasses view).
export const Dash = ({active, children, y = 745, h = 390, button, status}) => {
  const bar = {display: 'flex', alignItems: 'stretch', padding: '0 26px', borderBottom: LINE, fontFamily: SANS, fontSize: 24};
  return (
    <Box x={60} y={y} w={960} h={h} style={{background: C.bg, border: LINE, borderRadius: 22, overflow: 'hidden'}}>
      {status ? <div style={{...bar, gap: 14, height: 80}}><Brand size={36} /><span style={{flex: 1}} />{status}</div> : null}
      <div style={{...bar, gap: 25, height: 62}}>
        {status ? null : <Brand />}
        {TABS.map((n) => (
          <span key={n} style={{display: 'flex', alignItems: 'center', color: n === active ? C.amber : C.muted, boxShadow: n === active ? `inset 0 -3px ${C.amber}` : 'none'}}>{n}</span>
        ))}
        {button ? <><span style={{flex: 1}} />{button}</> : null}
      </div>
      <div style={{position: 'relative', height: h - (status ? 146 : 65)}}>{children}</div>
    </Box>
  );
};

export const Card = ({children, style}) => (
  <div style={{margin: '16px 20px', background: C.panel, border: LINE, borderRadius: 16, overflow: 'hidden', ...style}}>{children}</div>
);

export const Eyebrow = ({children, dot, style}) => (
  <div style={{fontFamily: MONO, fontSize: 18, letterSpacing: 2.6, textTransform: 'uppercase', color: C.muted, display: 'flex', alignItems: 'center', gap: 10, ...style}}>
    {dot ? <span style={{width: 9, height: 9, borderRadius: 5, background: C.amber}} /> : null}{children}
  </div>
);

export const Tag = ({children}) => (
  <span style={{border: `1.5px solid ${C.amber}`, borderRadius: 7, padding: '2px 10px', fontFamily: MONO, fontWeight: 600, fontSize: 18, letterSpacing: 2, color: C.amber}}>{children}</span>
);

// The page's amber strip for a message, with its button.
export const Banner = ({children, button, style}) => (
  <div style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between', border: `1.5px solid ${C.amber}`, borderRadius: 13, padding: '6px 8px 6px 20px', minHeight: 40, fontFamily: MONO, fontSize: 23, color: C.amber, ...style}}>
    {children}{button ? <Btn style={{padding: '4px 16px'}}>{button}</Btn> : null}
  </div>
);

// Readings columns by default: Label, Part, Name, Value, Unit.
export const Row = ({cells, widths = [130, 110, 370, 150, 90], bold = [0, 3], color = C.ink, size = 28, head, style}) => (
  <div style={{display: 'flex', alignItems: 'baseline', padding: '10px 28px', borderTop: head ? 'none' : `1px solid ${C.line}`, fontFamily: head ? MONO : SANS, fontSize: head ? 20 : size, color: head ? C.muted : color, ...style}}>
    {cells.map((c, i) => <span key={i} style={{width: widths[i], fontWeight: !head && bold.includes(i) ? 600 : 400}}>{c}</span>)}
  </div>
);

export const Tick = ({size = 32, color = C.amber}) => (
  <svg width={size} height={size} viewBox="0 0 32 32" style={{verticalAlign: 'middle'}}>
    <path d="M6 17 L13 24 L27 8" fill="none" stroke={color} strokeWidth="4.5" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

export const Chip = ({children, on = true, style}) => (
  <span style={{display: 'inline-block', fontFamily: MONO, fontSize: 24, padding: '8px 18px', borderRadius: 30, border: `1.5px solid ${on ? C.amber : C.line}`, color: on ? C.amber : C.muted, ...style}}>{children}</span>
);

// The mark: a jeweler's loupe with an amber lens. `p` draws it in.
export const Mark = ({size = 200, p = 1}) => (
  <svg width={size} height={size} viewBox="0 0 200 200">
    <defs>
      <radialGradient id="lens" cx="40%" cy="35%" r="70%">
        <stop offset="0" stopColor="#FFD98A" /><stop offset="0.45" stopColor={C.amber} /><stop offset="1" stopColor="#5a3d00" />
      </radialGradient>
    </defs>
    <circle cx="88" cy="88" r="52" fill="url(#lens)" opacity={p} />
    <circle cx="88" cy="88" r="68" fill="none" stroke={C.ink} strokeWidth="9" pathLength="1" strokeDasharray="1 1" strokeDashoffset={1 - p} transform="rotate(45 88 88)" />
    <path d="M136 136 L178 178" stroke={C.ink} strokeWidth="14" strokeLinecap="round" opacity={p} />
    <path d="M58 76 A32 32 0 0 1 86 56" fill="none" stroke="#FFF3D6" strokeWidth="6" strokeLinecap="round" opacity={p * 0.8} />
  </svg>
);

export const fade = (t, a, b) => ramp(t, a, 0.3) * (1 - ramp(t, b, 0.25));
