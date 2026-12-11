'use client';

/* oxlint-disable shadcn/no-raw-colors -- an illustration of real roads: signs, lights and markings keep their
   real-world colours in light and dark mode, so they deliberately do not follow the theme. */

import { useEffect, useRef, useState } from 'react';

import {
  type Actor,
  type Layout,
  NO_ROTATE,
  pose,
  type Prop,
  type Scenario,
  SCENARIOS,
  stateAt
} from '@/features/learn/scenarios';

const ROAD = '#3f4652';
const VERGE = '#9bc27f';
const MARK = '#f8fafc';

/** Plays a road-scene animation on a loop. `playing` pauses it with the narration. */
export type Beat = { at: number; text: string; tone: 'good' | 'bad' | 'info' };
export type SceneLook = { beats?: Beat[]; weather?: 'day' | 'dusk' | 'rain' | 'night'; rotated?: boolean };

export function ScenarioView({
  preset,
  loopSeconds,
  playing,
  look
}: {
  preset: string;
  loopSeconds: number;
  playing: boolean;
  look?: SceneLook;
}) {
  const [p, setP] = useState(0);
  const elapsed = useRef(0);
  const last = useRef<number | null>(null);
  const reduced = useRef(false);

  useEffect(() => {
    reduced.current = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  }, []);

  useEffect(() => {
    let raf = 0;
    const tick = (now: number) => {
      if (last.current !== null && playing) elapsed.current += (now - last.current) / 1000;
      last.current = now;
      const period = Math.max(6, loopSeconds);
      setP(reduced.current ? 0.5 : (elapsed.current % period) / period);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      last.current = null;
    };
  }, [playing, loopSeconds]);

  return <ScenarioFrame preset={preset} p={p} look={look} />;
}

/** One frame of a scene at time p (0..1). */
export function ScenarioFrame({ preset, p, look }: { preset: string; p: number; look?: SceneLook }) {
  const sc: Scenario = SCENARIOS[preset] ?? SCENARIOS.keep_left;
  const weather = look?.weather ?? 'day';
  const night = weather === 'night' || sc.props?.some((x) => x.kind === 'night');
  const rotated = !!look?.rotated && !NO_ROTATE.has(preset);
  // When rotated 180 degrees the traffic still drives on the left; text is drawn upright on top.
  const flip = (x: number, y: number) => (rotated ? [800 - x, 450 - y] : [x, y]);
  // Captions: the lesson's own beats (each shown until the next one) or the preset's defaults.
  const beats = look?.beats?.length
    ? look.beats.map((b, i, all) => ({ from: b.at, to: all[i + 1]?.at ?? 1, text: b.text, tone: b.tone, x: 400, y: 42 }))
    : (sc.callouts ?? []);
  return (
    <svg viewBox='0 0 800 450' className='h-full w-full' role='img' aria-label={`Animation: ${preset.replaceAll('_', ' ')}`}>
      <g transform={rotated ? 'rotate(180 400 225)' : undefined}>
        <rect width='800' height='450' fill={VERGE} />
        <Road layout={sc.layout} />
        {sc.props?.filter((x) => x.kind !== 'night').map((x, i) => <PropView key={i} prop={x} p={p} />)}
        {night && <rect width='800' height='450' fill='#020617' opacity={0.72} />}
        {weather === 'dusk' && <rect width='800' height='450' fill='#f97316' opacity={0.16} />}
        {sc.actors.map((a, i) => (
          <ActorView key={i} actor={a} p={p} night={!!night} />
        ))}
        {sc.gaps?.map((g, i) => {
          if (p < g.from || p > g.to) return null;
          const a = pose(sc.actors[g.a], p);
          const b = pose(sc.actors[g.b], p);
          const x1 = Math.min(a.x, b.x) + 26;
          const x2 = Math.max(a.x, b.x) - 26;
          const y = Math.min(a.y, b.y) - 56;
          return (
            <line key={i} x1={x1} x2={x2} y1={y} y2={y} stroke='#22c55e' strokeWidth='4' markerStart='url(#arr)' markerEnd='url(#arr)' />
          );
        })}
      </g>
      {weather === 'rain' && <Rain p={p} />}
      {sc.actors.map((a, i) => {
        if (!a.label) return null;
        const ps = pose(a, p);
        if (!ps.visible) return null;
        const [x, y] = flip(ps.x, ps.y);
        return <Tag key={i} x={x} y={y - 30} text={a.label} />;
      })}
      {sc.gaps?.map((g, i) => {
        if (p < g.from || p > g.to) return null;
        const a = pose(sc.actors[g.a], p);
        const b = pose(sc.actors[g.b], p);
        const [x, y] = flip((a.x + b.x) / 2, Math.min(a.y, b.y) - (rotated ? -56 : 78));
        return <Pill key={i} x={x} y={y} text={g.label} tone='good' />;
      })}
      {beats.map((c, i) =>
        p >= c.from && p <= c.to ? <Pill key={i} x={c.x} y={c.y} text={c.text} tone={c.tone ?? 'info'} big /> : null
      )}
      <defs>
        <marker id='arr' viewBox='0 0 10 10' refX='5' refY='5' markerWidth='4' markerHeight='4' orient='auto-start-reverse'>
          <path d='M0,0 L10,5 L0,10 z' fill='#22c55e' />
        </marker>
        <pattern id='hatch' width='14' height='14' patternUnits='userSpaceOnUse' patternTransform='rotate(45)'>
          <line x1='0' y1='0' x2='0' y2='14' stroke='#facc15' strokeWidth='4' />
        </pattern>
      </defs>
    </svg>
  );
}

function Rain({ p }: { p: number }) {
  const shift = (p * 4000) % 60;
  return (
    <g opacity={0.45}>
      <rect width='800' height='450' fill='#334155' opacity={0.25} />
      {Array.from({ length: 70 }, (_, i) => {
        const x = (i * 97) % 820;
        const y = ((i * 53) % 470) + shift - 30;
        return <line key={i} x1={x} y1={y} x2={x - 6} y2={y + 18} stroke='#e2e8f0' strokeWidth='1.5' />;
      })}
    </g>
  );
}

function Tag({ x, y, text }: { x: number; y: number; text: string }) {
  return (
    <g transform={`translate(${x} ${y})`}>
      <rect x={-text.length * 4 - 8} y='-11' width={text.length * 8 + 16} height='20' rx='10' fill='#0f172a' opacity={0.85} />
      <text y='4' textAnchor='middle' fontSize='12' fontWeight='700' fill='white'>
        {text}
      </text>
    </g>
  );
}

function Pill({ x, y, text, tone, big }: { x: number; y: number; text: string; tone: 'good' | 'bad' | 'info'; big?: boolean }) {
  const fill = tone === 'good' ? '#15803d' : tone === 'bad' ? '#b91c1c' : '#1e293b';
  const size = big ? 20 : 15;
  const w = text.length * size * 0.56 + 28;
  return (
    <g>
      <rect x={x - w / 2} y={y - size} width={w} height={size * 1.9} rx={size} fill={fill} opacity={0.92} />
      <text x={x} y={y + size * 0.3} textAnchor='middle' fontSize={size} fontWeight='600' fill='white' fontFamily='inherit'>
        {text}
      </text>
    </g>
  );
}

function HRoad({ y = 225, h = 120, dashed = true }: { y?: number; h?: number; dashed?: boolean }) {
  return (
    <g>
      <rect x='0' y={y - h / 2} width='800' height={h} fill={ROAD} />
      <line x1='0' x2='800' y1={y - h / 2 + 4} y2={y - h / 2 + 4} stroke={MARK} strokeWidth='3' />
      <line x1='0' x2='800' y1={y + h / 2 - 4} y2={y + h / 2 - 4} stroke={MARK} strokeWidth='3' />
      {dashed && <line x1='0' x2='800' y1={y} y2={y} stroke={MARK} strokeWidth='4' strokeDasharray='28 22' />}
    </g>
  );
}

function VRoad({ from = 0, to = 450 }: { from?: number; to?: number }) {
  return (
    <g>
      <rect x='340' y={from} width='120' height={to - from} fill={ROAD} />
      <line x1='400' x2='400' y1={from} y2={to} stroke={MARK} strokeWidth='4' strokeDasharray='28 22' />
    </g>
  );
}

function Road({ layout }: { layout: Layout }) {
  switch (layout) {
    case 'narrow':
      return <HRoad h={90} dashed={false} />;
    case 'dual':
      return (
        <g>
          <rect x='0' y='145' width='800' height='130' fill={ROAD} />
          <line x1='0' x2='800' y1='210' y2='210' stroke={MARK} strokeWidth='4' strokeDasharray='28 22' />
          <rect x='0' y='275' width='800' height='14' fill='#65a30d' />
          <rect x='0' y='289' width='800' height='120' fill={ROAD} />
        </g>
      );
    case 'crossroads':
      return (
        <g>
          <VRoad />
          <HRoad />
          <rect x='340' y='165' width='120' height='120' fill={ROAD} />
        </g>
      );
    case 't_up':
      return (
        <g>
          <VRoad from={0} to={225} />
          <HRoad />
          <rect x='340' y='165' width='120' height='60' fill={ROAD} />
        </g>
      );
    case 't_down':
      return (
        <g>
          <VRoad from={225} to={450} />
          <HRoad />
          <rect x='340' y='225' width='120' height='60' fill={ROAD} />
        </g>
      );
    case 'circle':
      return (
        <g>
          <HRoad />
          <VRoad />
          <circle cx='400' cy='225' r='130' fill={ROAD} />
          <circle cx='400' cy='225' r='55' fill={VERGE} stroke={MARK} strokeWidth='4' />
          <circle cx='400' cy='225' r='92' fill='none' stroke={MARK} strokeWidth='3' strokeDasharray='18 16' />
        </g>
      );
    case 'rail':
      return (
        <g>
          <HRoad />
          <rect x='478' y='0' width='44' height='450' fill='#a8a29e' opacity={0.5} />
          {Array.from({ length: 23 }, (_, i) => (
            <rect key={i} x='476' y={i * 20} width='48' height='6' fill='#78350f' />
          ))}
          <line x1='488' x2='488' y1='0' y2='450' stroke='#57534e' strokeWidth='4' />
          <line x1='512' x2='512' y1='0' y2='450' stroke='#57534e' strokeWidth='4' />
        </g>
      );
    default:
      return <HRoad />;
  }
}

function PropView({ prop, p }: { prop: Prop; p: number }) {
  switch (prop.kind) {
    case 'zebra':
      return (
        <g>
          {Array.from({ length: 7 }, (_, i) => (
            <rect key={i} x={prop.x - 30} y={170 + i * 16} width='60' height='9' fill={MARK} />
          ))}
        </g>
      );
    case 'stopline':
      return <rect x={prop.x} y={prop.y} width={prop.w ?? 6} height={prop.h ?? 58} fill={MARK} />;
    case 'lights': {
      const s = stateAt(prop.timeline, p);
      return (
        <g transform={`translate(${prop.x} ${prop.y})`}>
          <rect x='-13' y='-40' width='26' height='72' rx='6' fill='#111827' />
          <circle cy='-26' r='8' fill={s === 'red' ? '#ef4444' : '#3f1d1d'} />
          <circle cy='-4' r='8' fill={s === 'amber' ? '#f59e0b' : '#3b2f12'} />
          <circle cy='18' r='8' fill={s === 'green' ? '#22c55e' : '#11331f'} />
        </g>
      );
    }
    case 'stopsign':
      return (
        <g transform={`translate(${prop.x} ${prop.y})`}>
          <rect x='-2' y='10' width='4' height='26' fill='#6b7280' />
          <polygon points='-9,-22 9,-22 22,-9 22,9 9,22 -9,22 -22,9 -22,-9' fill='#dc2626' stroke='white' strokeWidth='2' />
          <text y='5' textAnchor='middle' fontSize='12' fontWeight='800' fill='white'>STOP</text>
        </g>
      );
    case 'yieldsign':
      return (
        <polygon
          transform={`translate(${prop.x} ${prop.y})`}
          points='-20,-16 20,-16 0,18'
          fill='white'
          stroke='#dc2626'
          strokeWidth='6'
        />
      );
    case 'speedsign':
      return (
        <g transform={`translate(${prop.x} ${prop.y})`}>
          <rect x='-2' y='18' width='4' height='26' fill='#6b7280' />
          <circle r='24' fill='white' stroke='#dc2626' strokeWidth='7' />
          <text y='7' textAnchor='middle' fontSize='18' fontWeight='800' fill='#111827'>{prop.value}</text>
        </g>
      );
    case 'cones':
      return (
        <g>
          {prop.points.map(([x, y], i) => (
            <g key={i} transform={`translate(${x} ${y})`}>
              <polygon points='-8,8 8,8 0,-12' fill='#f97316' />
              <rect x='-5' y='-3' width='10' height='3' fill='white' />
            </g>
          ))}
        </g>
      );
    case 'triangle':
      return p >= prop.from ? (
        <polygon transform={`translate(${prop.x} ${prop.y})`} points='-12,9 12,9 0,-12' fill='none' stroke='#ef4444' strokeWidth='4' />
      ) : null;
    case 'flagman':
      return (
        <g transform={`translate(${prop.x} ${prop.y})`}>
          <circle r='9' fill='#f97316' />
          <circle r='5' fill='#fde68a' />
          <rect x='8' y='-22' width='3' height='22' fill='#374151' />
          <rect x='11' y='-22' width='16' height='11' fill={p % 0.2 < 0.1 ? '#ef4444' : '#f97316'} />
        </g>
      );
    case 'box':
      return <rect x='345' y='170' width='110' height='110' fill='url(#hatch)' stroke='#facc15' strokeWidth='4' />;
    case 'boom': {
      const down = stateAt(prop.timeline, p) === 'down';
      return (
        <g>
          <rect x={prop.x - 4} y='140' width='8' height='12' fill='#111827' />
          <rect
            x={prop.x - 3}
            y='145'
            width='6'
            height='120'
            fill={down ? 'url(#boomstripe)' : '#ef4444'}
            transform={down ? undefined : `rotate(-80 ${prop.x} 146)`}
          />
          <defs>
            <pattern id='boomstripe' width='6' height='20' patternUnits='userSpaceOnUse'>
              <rect width='6' height='10' fill='#ef4444' />
              <rect y='10' width='6' height='10' fill='white' />
            </pattern>
          </defs>
          {down && <circle cx={prop.x + 14} cy='132' r='6' fill={p % 0.1 < 0.05 ? '#ef4444' : '#450a0a'} />}
        </g>
      );
    }
    case 'trees':
      return (
        <g>
          <rect x={prop.x} y={prop.y} width={prop.w} height={prop.h} fill='#166534' />
          {Array.from({ length: 18 }, (_, i) => (
            <circle key={i} cx={prop.x + ((i * 47) % prop.w)} cy={prop.y + ((i * 71) % prop.h)} r={34 + (i % 3) * 8} fill={i % 2 ? '#15803d' : '#14532d'} />
          ))}
        </g>
      );
    case 'school':
      return (
        <g transform={`translate(${prop.x} ${prop.y})`}>
          <rect x='-70' y='-40' width='140' height='62' fill='#fde68a' stroke='#92400e' strokeWidth='3' />
          <polygon points='-80,-40 0,-70 80,-40' fill='#b45309' />
          <text y='-6' textAnchor='middle' fontSize='18' fontWeight='800' fill='#78350f'>SCHOOL</text>
        </g>
      );
    case 'warning':
      return (
        <g transform={`translate(${prop.x} ${prop.y})`}>
          <rect x='-2' y='14' width='4' height='26' fill='#6b7280' />
          <polygon points='0,-26 26,18 -26,18' fill='white' stroke='#dc2626' strokeWidth='6' strokeLinejoin='round' />
          <circle cx='-6' cy='-1' r='4' fill='#111827' />
          <circle cx='7' cy='2' r='3.5' fill='#111827' />
          <rect x='-9' y='3' width='6' height='10' fill='#111827' />
          <rect x='4' y='5' width='6' height='8' fill='#111827' />
        </g>
      );
    case 'busstop':
      return (
        <g>
          <path d={`M${prop.x - 110},165 Q${prop.x - 80},128 ${prop.x - 40},128 L${prop.x + 40},128 Q${prop.x + 80},128 ${prop.x + 110},165 Z`} fill={ROAD} />
          <rect x={prop.x - 30} y='86' width='60' height='14' rx='3' fill='#1d4ed8' />
          <text x={prop.x} y='97' textAnchor='middle' fontSize='10' fontWeight='800' fill='white'>BUS STOP</text>
        </g>
      );
    case 'kerbparking':
      return (
        <g>
          {[200, 300, 420, 520].map((x) => (
            <line key={x} x1={x} x2={x} y1='120' y2='158' stroke={MARK} strokeWidth='2' />
          ))}
          <rect x='0' y='112' width='800' height='6' fill='#d6d3d1' />
        </g>
      );
    default:
      return null;
  }
}

function ActorView({ actor, p, night }: { actor: Actor; p: number; night: boolean }) {
  const ps = pose(actor, p);
  if (!ps.visible) return null;
  const blink = p * 60 % 2 < 1;
  const signal = actor.signals?.find(([a, b]) => p >= a && p <= b)?.[2];
  const beam = actor.beams?.find(([a, b]) => p >= a && p <= b)?.[2];
  const body = (() => {
    switch (actor.kind) {
      case 'truck':
        return (
          <g>
            <rect x='-46' y='-15' width='66' height='30' rx='3' fill={actor.color ?? '#64748b'} />
            <rect x='22' y='-14' width='22' height='28' rx='4' fill='#334155' />
            <rect x='34' y='-11' width='7' height='22' rx='2' fill='#bae6fd' />
          </g>
        );
      case 'bus':
        return <rect x='-50' y='-15' width='100' height='30' rx='5' fill={actor.color ?? '#eab308'} />;
      case 'bike':
        return (
          <g>
            <rect x='-18' y='-3' width='36' height='6' rx='3' fill='#111827' />
            <rect x='-8' y='-9' width='16' height='18' rx='6' fill={actor.color ?? '#f59e0b'} />
            <circle cx='2' r='6' fill='#fde68a' stroke='#111827' strokeWidth='1.5' />
          </g>
        );
      case 'pedestrian':
        return (
          <g>
            <ellipse rx='7' ry='10' fill={actor.color ?? '#f59e0b'} />
            <circle r='5' fill='#7c2d12' />
          </g>
        );
      case 'cow':
        return (
          <g>
            <ellipse rx='18' ry='10' fill={actor.color ?? '#92400e'} />
            <ellipse cx='18' rx='7' ry='6' fill={actor.color ?? '#92400e'} />
            <circle cx='-4' cy='-2' r='4' fill='white' opacity={0.7} />
          </g>
        );
      case 'train':
        return (
          <g>
            {[0, 1, 2, 3].map((i) => (
              <rect key={i} x={-110 + i * 56} y='-17' width='52' height='34' rx='5' fill={i === 3 ? '#b91c1c' : '#1f2937'} />
            ))}
          </g>
        );
      case 'officer':
        return (
          <g>
            <circle r='14' fill='#1e3a8a' />
            <circle r='8' fill='#fde68a' />
            <rect x='-34' y='-4' width='68' height='8' rx='4' fill='#1e3a8a' transform={`rotate(${p < 0.5 ? 90 : 0})`} />
            <circle r='18' fill='none' stroke='#facc15' strokeWidth='3' />
            <rect x='-24' y='-3' width='6' height='6' fill='white' />
          </g>
        );
      default: {
        const fill = actor.kind === 'ambulance' ? '#f8fafc' : actor.kind === 'police_car' ? '#1d4ed8' : (actor.color ?? '#2563eb');
        return (
          <g>
            <rect x='-24' y='-13' width='48' height='26' rx='7' fill={fill} stroke='#0f172a' strokeWidth='1.5' />
            <rect x='6' y='-10' width='9' height='20' rx='3' fill='#bae6fd' />
            <rect x='-17' y='-10' width='7' height='20' rx='2' fill='#bae6fd' opacity={0.7} />
            {actor.kind === 'ambulance' && <path d='M-6,-6 h4 v-4 h4 v4 h4 v4 h-4 v4 h-4 v-4 h-4z' fill='#dc2626' />}
            {actor.flashing && (
              <rect x='-5' y='-11' width='8' height='22' rx='2' fill={blink ? (actor.kind === 'ambulance' ? '#ef4444' : '#3b82f6') : '#f8fafc'} />
            )}
            {(signal === 'L' || signal === 'H') && blink && (
              <>
                <circle cx='22' cy='-11' r='4' fill='#f59e0b' />
                <circle cx='-22' cy='-11' r='4' fill='#f59e0b' />
              </>
            )}
            {(signal === 'R' || signal === 'H') && blink && (
              <>
                <circle cx='22' cy='11' r='4' fill='#f59e0b' />
                <circle cx='-22' cy='11' r='4' fill='#f59e0b' />
              </>
            )}
          </g>
        );
      }
    }
  })();
  const len = beam === 'high' ? 260 : 110;
  return (
    <g>
      <g transform={`translate(${ps.x} ${ps.y}) rotate(${ps.rot})`}>
        {(beam || night) && (
          <polygon
            points={`24,-10 ${24 + len},${beam === 'high' ? -60 : -28} ${24 + len},${beam === 'high' ? 60 : 28} 24,10`}
            fill='#fef08a'
            opacity={0.35}
          />
        )}
        {body}
      </g>
    </g>
  );
}
