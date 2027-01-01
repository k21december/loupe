import React, {useEffect, useState} from 'react';
import {useCurrentFrame, interpolate, Easing, staticFile, delayRender, continueRender} from 'remotion';

export const C = {bg: '#0A0A0A', panel: '#121110', amber: '#FFB000', ink: '#ECE7DC', muted: '#A29C91', line: '#2B2824'};
export const SERIF = 'Fraunces';
export const SANS = 'PlexSans';
export const MONO = 'PlexMono';

export const useFonts = () => {
  const [handle] = useState(() => delayRender('fonts'));
  useEffect(() => {
    const faces = [
      new FontFace(SERIF, `url(${staticFile('Fraunces.ttf')})`, {weight: '100 900'}),
      new FontFace(SANS, `url(${staticFile('PlexSans.ttf')})`, {weight: '100 700'}),
      new FontFace(MONO, `url(${staticFile('PlexMono-Regular.ttf')})`, {weight: '400'}),
      new FontFace(MONO, `url(${staticFile('PlexMono-SemiBold.ttf')})`, {weight: '600'}),
    ];
    Promise.all(faces.map((f) => f.load())).then((loaded) => {
      loaded.forEach((f) => document.fonts.add(f));
      continueRender(handle);
    });
  }, [handle]);
};

// Time inside a shot, in seconds.
export const useT = () => useCurrentFrame() / 30;

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'};
// 0 -> 1 between `at` and `at + dur` seconds.
export const ramp = (t, at, dur = 0.5, easing = Easing.bezier(0.16, 1, 0.3, 1)) =>
  interpolate(t, [at, at + dur], [0, 1], {...clamp, easing});

export const In = ({t, at, dur = 0.5, y = 18, children, style}) => {
  const p = ramp(t, at, dur);
  return <div style={{opacity: p, transform: `translateY(${(1 - p) * y}px)`, ...style}}>{children}</div>;
};

export const Box = ({x, y, w, h, children, style}) => (
  <div style={{position: 'absolute', left: x, top: y, width: w, height: h, ...style}}>{children}</div>
);

// SVG path that draws itself.
export const Draw = ({t, at, dur = 0.7, d, color = C.amber, width = 3, ...rest}) => {
  const p = ramp(t, at, dur, Easing.inOut(Easing.cubic));
  return p <= 0 ? null : (
    <path d={d} fill="none" stroke={color} strokeWidth={width} strokeLinecap="round" strokeLinejoin="round"
      pathLength="1" strokeDasharray="1 1" strokeDashoffset={1 - p} {...rest} />
  );
};
