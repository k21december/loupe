import React from 'react';
import {registerRoot, Composition, AbsoluteFill, Sequence, Audio, staticFile, useCurrentFrame, interpolate, Easing} from 'remotion';
import {C, MONO, useFonts} from './lib.jsx';
import {Hook, Meet, Start, Safety, Close} from './story.jsx';
import {Camera, Draft, Wiring, Logging, MathShot, Pcb, Board, Export} from './usecases.jsx';

// [component, start second, end second, loupe sweep on entry]
const SHOTS = [
  [Hook, 0, 6], [Meet, 6, 10, true], [Start, 10, 17, true],
  [Camera, 17, 25, true], [Draft, 25, 32], [Wiring, 32, 40], [Logging, 40, 52], [MathShot, 52, 57],
  [Pcb, 57, 62], [Board, 62, 67], [Export, 67, 76],
  [Safety, 76, 82, true], [Close, 82, 86, true],
];
const OVER = 18; // frames the incoming shot overlaps the outgoing one

// The signature move: a loupe ring opens the next scene. Other cuts are short dissolves.
const Enter = ({sweep, children}) => {
  const f = useCurrentFrame();
  const p = interpolate(f, [0, OVER], [0, 1], {extrapolateRight: 'clamp', easing: Easing.inOut(Easing.cubic)});
  if (!sweep) return <AbsoluteFill style={{background: C.bg, opacity: Math.min(1, f / 8)}}>{children}</AbsoluteFill>;
  const r = p * 920;
  return (
    <>
      <AbsoluteFill style={{background: C.bg, clipPath: `circle(${r}px at 540px 620px)`}}>
        <AbsoluteFill style={{transform: `scale(${1.12 - 0.12 * p})`}}>{children}</AbsoluteFill>
      </AbsoluteFill>
      {p < 1 ? (
        <svg width="1080" height="1350" style={{position: 'absolute'}}>
          <circle cx="540" cy="620" r={r} fill="none" stroke={C.amber} strokeWidth="10" />
          <circle cx="540" cy="620" r={r + 16} fill="none" stroke={C.ink} strokeWidth="2" />
        </svg>
      ) : null}
    </>
  );
};

const Film = () => {
  useFonts();
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{background: C.bg}}>
      {SHOTS.map(([Shot, a, b, sweep], i) => (
        <Sequence key={i} from={a * 30} durationInFrames={(b - a) * 30 + (i < SHOTS.length - 1 ? OVER : 0)}>
          {i === 0 ? <Shot /> : <Enter sweep={sweep}><Shot /></Enter>}
        </Sequence>
      ))}
      <div style={{position: 'absolute', inset: 0, backgroundImage: `url(${staticFile('grain.png')})`, opacity: 0.035, mixBlendMode: 'screen'}} />
      <div style={{position: 'absolute', top: 34, right: 60, fontFamily: MONO, fontSize: 24, letterSpacing: 4, color: C.amber, border: `1.5px solid ${C.amber}`, borderRadius: 8, padding: '6px 16px', background: C.bg, fontWeight: 600}}>CONCEPT</div>
      <Audio src={staticFile('track.wav')} />
    </AbsoluteFill>
  );
};

registerRoot(() => <Composition id="Loupe" component={Film} durationInFrames={86 * 30} fps={30} width={1080} height={1350} />);
