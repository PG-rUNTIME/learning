/**
 * Road-scene animations for lessons. Keep the preset names in step with SCENARIOS in
 * backend/app/services/course_builder.py.
 *
 * Top-down view, 800 x 450. Zimbabwe drives on the LEFT, so on a horizontal road eastbound traffic uses the
 * upper lane (y=195) and westbound the lower lane (y=255); on a vertical road northbound traffic uses the
 * left lane (x=370) and southbound the right lane (x=430). Traffic circles run clockwise.
 *
 * Times are fractions (0..1) of one loop of the scene.
 */

export type Kf = [t: number, x: number, y: number, rot?: number];
export type ActorKind =
  | 'car'
  | 'truck'
  | 'bus'
  | 'bike'
  | 'pedestrian'
  | 'cow'
  | 'train'
  | 'officer'
  | 'ambulance'
  | 'police_car';

export type Actor = {
  kind: ActorKind;
  color?: string;
  label?: string;
  path: Kf[];
  /** indicator windows: [from, to, 'L' | 'R' | 'H' (hazards)] */
  signals?: [number, number, 'L' | 'R' | 'H'][];
  /** headlights: [from, to, 'high' | 'dipped'] */
  beams?: [number, number, 'high' | 'dipped'][];
  flashing?: boolean;
};

export type Layout = 'straight' | 'narrow' | 'dual' | 'crossroads' | 't_up' | 't_down' | 'circle' | 'rail';

export type Prop =
  | { kind: 'zebra'; x: number }
  | { kind: 'stopline'; x?: number; y?: number; w?: number; h?: number }
  | { kind: 'lights'; x: number; y: number; timeline: [number, 'red' | 'amber' | 'green'][] }
  | { kind: 'stopsign'; x: number; y: number }
  | { kind: 'yieldsign'; x: number; y: number }
  | { kind: 'cones'; points: [number, number][] }
  | { kind: 'triangle'; x: number; y: number; from: number }
  | { kind: 'flagman'; x: number; y: number }
  | { kind: 'box' }
  | { kind: 'boom'; x: number; timeline: [number, 'down' | 'up'][] }
  | { kind: 'night' }
  | { kind: 'speedsign'; x: number; y: number; value: string }
  | { kind: 'kerbparking' }
  | { kind: 'trees'; x: number; y: number; w: number; h: number }
  | { kind: 'school'; x: number; y: number }
  | { kind: 'warning'; x: number; y: number; symbol: string }
  | { kind: 'busstop'; x: number };

export type Callout = { from: number; to: number; text: string; x: number; y: number; tone?: 'good' | 'bad' | 'info' };
export type Gap = { a: number; b: number; from: number; to: number; label: string };

export type Scenario = { layout: Layout; actors: Actor[]; props?: Prop[]; callouts?: Callout[]; gaps?: Gap[] };

/** Scenes whose props carry readable text (STOP, speed numbers) are never shown rotated. */
export const NO_ROTATE = new Set(['stop_sign', 'speed_zone', 'road_works', 'railway_crossing', 'school_zone', 'traffic_lights']);

const E = 195; // eastbound lane
const W = 255; // westbound lane
const N = 370; // northbound lane
const S = 430; // southbound lane

/** Points along a clockwise arc of the traffic circle (centre 400,225). Angles in degrees, 0 = east. */
function arc(t0: number, t1: number, a0: number, a1: number, r = 92, steps = 10): Kf[] {
  const out: Kf[] = [];
  for (let i = 0; i <= steps; i++) {
    const a = ((a0 + ((a1 - a0) * i) / steps) * Math.PI) / 180;
    out.push([t0 + ((t1 - t0) * i) / steps, 400 + r * Math.cos(a), 225 + r * Math.sin(a)]);
  }
  return out;
}

export const SCENARIOS: Record<string, Scenario> = {
  keep_left: {
    layout: 'straight',
    actors: [
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, -60, E], [1, 860, E]] },
      { kind: 'truck', color: '#64748b', path: [[0, 900, W], [1, -100, W]] },
      { kind: 'car', color: '#16a34a', path: [[0.35, -60, E], [1, 560, E]] }
    ],
    callouts: [{ from: 0.1, to: 0.9, text: 'Drive on the left', x: 400, y: 120, tone: 'good' }]
  },
  meeting_oncoming: {
    layout: 'narrow',
    actors: [
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, -60, 208], [0.35, 300, 208], [0.65, 480, 200], [1, 860, 208]] },
      { kind: 'car', color: '#dc2626', path: [[0, 860, 242], [0.35, 500, 242], [0.65, 320, 250], [1, -60, 242]] }
    ],
    callouts: [{ from: 0.25, to: 0.8, text: 'Slow down and keep well to the left', x: 400, y: 110, tone: 'good' }]
  },
  following_distance: {
    layout: 'straight',
    actors: [
      { kind: 'car', color: '#dc2626', path: [[0, 260, E], [1, 900, E]] },
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, 40, E], [1, 680, E]] }
    ],
    gaps: [{ a: 1, b: 0, from: 0.08, to: 0.9, label: 'Safe following distance' }]
  },
  lane_change: {
    layout: 'dual',
    actors: [
      { kind: 'truck', color: '#64748b', path: [[0, 300, 180], [1, 620, 180]] },
      {
        kind: 'car',
        color: '#2563eb',
        label: 'You',
        path: [[0, -40, 180], [0.35, 180, 180], [0.55, 330, 240], [1, 860, 240]],
        signals: [[0.15, 0.55, 'R']]
      }
    ],
    callouts: [{ from: 0.1, to: 0.5, text: 'Mirror, signal, then move over', x: 420, y: 100, tone: 'info' }]
  },
  being_overtaken: {
    layout: 'straight',
    actors: [
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, 120, E], [1, 600, E]] },
      {
        kind: 'car',
        color: '#f97316',
        path: [[0, -60, E], [0.3, 60, E], [0.45, 200, W], [0.7, 470, W], [0.85, 650, E], [1, 860, E]],
        signals: [[0.2, 0.42, 'R'], [0.66, 0.84, 'L']]
      }
    ],
    callouts: [{ from: 0.3, to: 0.85, text: 'Keep left — do not speed up', x: 400, y: 110, tone: 'good' }]
  },
  overtaking: {
    layout: 'straight',
    actors: [
      { kind: 'truck', color: '#64748b', path: [[0, 260, E], [1, 520, E]] },
      {
        kind: 'car',
        color: '#2563eb',
        label: 'You',
        path: [[0, 20, E], [0.25, 160, E], [0.4, 260, W], [0.68, 560, W], [0.82, 690, E], [1, 860, E]],
        signals: [[0.12, 0.38, 'R'], [0.62, 0.8, 'L']]
      }
    ],
    callouts: [
      { from: 0.05, to: 0.3, text: 'Check the road ahead is clear', x: 400, y: 110, tone: 'info' },
      { from: 0.62, to: 0.95, text: 'Return to the left in good time', x: 400, y: 110, tone: 'good' }
    ]
  },
  crossroads_yield_right: {
    layout: 'crossroads',
    actors: [
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, -40, E], [0.25, 300, E], [0.6, 300, E], [1, 860, E]] },
      { kind: 'car', color: '#dc2626', label: 'B', path: [[0, N, 520], [0.15, N, 420], [0.6, N, -60]] }
    ],
    callouts: [{ from: 0.2, to: 0.6, text: 'Give way to traffic from your right', x: 560, y: 90, tone: 'info' }]
  },
  turn_left: {
    layout: 't_up',
    actors: [
      {
        kind: 'car',
        color: '#2563eb',
        label: 'You',
        path: [[0, -40, 185], [0.45, 330, 185], [0.55, 355, 160], [0.62, N, 110], [1, N, -60]],
        signals: [[0.15, 0.6, 'L']]
      }
    ],
    callouts: [{ from: 0.05, to: 0.5, text: 'Keep to the far left and signal', x: 400, y: 42, tone: 'info' }]
  },
  turn_right: {
    layout: 't_down',
    actors: [
      {
        kind: 'car',
        color: '#2563eb',
        label: 'You',
        path: [[0, -40, 210], [0.25, 395, 212], [0.55, 395, 212], [0.65, S, 280], [1, S, 520]],
        signals: [[0.1, 0.65, 'R']]
      },
      { kind: 'car', color: '#dc2626', path: [[0, 860, W], [0.55, -60, W]] }
    ],
    callouts: [{ from: 0.2, to: 0.55, text: 'Never turn right in front of oncoming traffic', x: 400, y: 110, tone: 'bad' }]
  },
  major_minor: {
    layout: 't_down',
    props: [{ kind: 'stopline', x: N - 30, y: 292, w: 60, h: 6 }],
    actors: [
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, N, 520], [0.2, N, 320], [0.62, N, 320], [0.72, 360, 270], [0.8, 310, W], [1, -60, W]], signals: [[0.15, 0.75, 'L']] },
      { kind: 'car', color: '#dc2626', path: [[0.05, -60, E], [0.45, 860, E]] },
      { kind: 'truck', color: '#64748b', path: [[0.15, 900, W], [0.6, -100, W]] }
    ],
    callouts: [{ from: 0.15, to: 0.62, text: 'Minor road: wait for all cross traffic', x: 600, y: 42, tone: 'info' }]
  },
  traffic_circle: {
    layout: 'circle',
    actors: [
      { kind: 'car', color: '#dc2626', label: 'B', path: [...arc(0, 0.55, 90, 300)] },
      {
        kind: 'car',
        color: '#2563eb',
        label: 'You',
        path: [[0, -40, E], [0.25, 280, E], [0.5, 280, E], ...arc(0.58, 0.9, 200, 360), [1, 860, E]]
      }
    ],
    callouts: [{ from: 0.2, to: 0.55, text: 'Traffic already in the circle goes first', x: 400, y: 40, tone: 'info' }]
  },
  box_junction: {
    layout: 'crossroads',
    props: [{ kind: 'box' }],
    actors: [
      { kind: 'car', color: '#64748b', path: [[0, 560, E], [0.5, 560, E], [0.8, 860, E]] },
      { kind: 'car', color: '#a855f7', path: [[0, 500, E], [0.52, 500, E], [0.85, 860, E]] },
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, -40, E], [0.2, 300, E], [0.58, 300, E], [1, 700, E]] }
    ],
    callouts: [{ from: 0.15, to: 0.58, text: 'Wait until your exit is clear', x: 400, y: 90, tone: 'info' }]
  },
  stop_sign: {
    layout: 'crossroads',
    props: [{ kind: 'stopsign', x: 300, y: 140 }, { kind: 'stopline', x: 322, y: 168, w: 6, h: 58 }],
    actors: [{ kind: 'car', color: '#2563eb', label: 'You', path: [[0, -40, E], [0.3, 296, E], [0.6, 296, E], [1, 860, E]] }],
    callouts: [
      { from: 0.3, to: 0.48, text: 'Stop completely', x: 300, y: 42, tone: 'bad' },
      { from: 0.45, to: 0.62, text: 'Look right, left, right', x: 300, y: 42, tone: 'info' }
    ]
  },
  traffic_lights: {
    layout: 'crossroads',
    props: [
      { kind: 'lights', x: 318, y: 130, timeline: [[0, 'red'], [0.5, 'green'], [0.88, 'amber']] },
      { kind: 'stopline', x: 322, y: 168, w: 6, h: 58 }
    ],
    actors: [
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, -40, E], [0.28, 296, E], [0.52, 296, E], [0.9, 860, E]] },
      { kind: 'car', color: '#dc2626', path: [[0, N, 520], [0.45, N, -60]] }
    ]
  },
  pedestrian_crossing: {
    layout: 'straight',
    props: [{ kind: 'zebra', x: 430 }],
    actors: [
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, -40, E], [0.25, 370, E], [0.68, 370, E], [1, 860, E]] },
      { kind: 'car', color: '#dc2626', path: [[0, 860, W], [0.25, 500, W], [0.7, 500, W], [1, -60, W]] },
      { kind: 'pedestrian', color: '#f59e0b', path: [[0.2, 420, 330], [0.65, 420, 120]] },
      { kind: 'pedestrian', color: '#10b981', path: [[0.25, 442, 340], [0.7, 442, 112]] }
    ],
    callouts: [{ from: 0.25, to: 0.68, text: 'Stop for people on the crossing', x: 400, y: 42, tone: 'good' }]
  },
  emergency_vehicle: {
    layout: 'straight',
    actors: [
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, 150, E], [0.25, 340, 172], [0.75, 340, 172], [1, 620, E]], signals: [[0.15, 0.3, 'L']] },
      { kind: 'car', color: '#16a34a', path: [[0, 20, E], [0.25, 200, 172], [0.8, 200, 172], [1, 450, E]] },
      { kind: 'ambulance', path: [[0.2, -80, E], [0.5, 360, 205], [0.8, 900, E]], flashing: true }
    ],
    callouts: [{ from: 0.25, to: 0.75, text: 'Move left, stop and let it pass', x: 400, y: 42, tone: 'good' }]
  },
  motorcade: {
    layout: 'straight',
    actors: [
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, 160, E], [0.25, 360, 135], [0.85, 360, 135], [1, 560, E]] },
      { kind: 'police_car', path: [[0.25, -80, E], [0.75, 900, E]], flashing: true },
      { kind: 'car', color: '#111827', path: [[0.3, -80, E], [0.8, 900, E]] },
      { kind: 'car', color: '#111827', path: [[0.35, -80, E], [0.85, 900, E]] }
    ],
    callouts: [{ from: 0.25, to: 0.85, text: 'Pull off the road and stop', x: 400, y: 42, tone: 'good' }]
  },
  cyclist: {
    layout: 'straight',
    actors: [
      { kind: 'bike', color: '#f59e0b', label: 'Cyclist', path: [[0, 160, 182], [1, 420, 182]] },
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, -60, E], [0.3, 120, E], [0.45, 260, 238], [0.65, 470, 238], [0.78, 600, E], [1, 860, E]], signals: [[0.22, 0.42, 'R']] }
    ],
    callouts: [{ from: 0.3, to: 0.75, text: 'Slow down and give plenty of room', x: 400, y: 42, tone: 'good' }]
  },
  animals: {
    layout: 'straight',
    actors: [
      { kind: 'cow', color: '#92400e', path: [[0.15, 430, 330], [0.7, 430, 110]] },
      { kind: 'cow', color: '#1f2937', path: [[0.22, 470, 345], [0.78, 470, 120]] },
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, -40, E], [0.3, 300, E], [0.8, 330, E], [1, 860, E]] }
    ],
    callouts: [{ from: 0.2, to: 0.8, text: 'Slow down and be ready to stop', x: 400, y: 42, tone: 'info' }]
  },
  railway_crossing: {
    layout: 'rail',
    props: [{ kind: 'boom', x: 448, timeline: [[0, 'up'], [0.12, 'down'], [0.78, 'up']] }, { kind: 'stopsign', x: 445, y: 105 }],
    actors: [
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, -40, E], [0.25, 400, E], [0.82, 400, E], [1, 860, E]] },
      { kind: 'train', path: [[0.15, 500, -260], [0.72, 500, 720]] }
    ],
    callouts: [{ from: 0.2, to: 0.78, text: 'Stop. Wait for the train to pass', x: 250, y: 42, tone: 'bad' }]
  },
  road_works: {
    layout: 'straight',
    props: [
      { kind: 'cones', points: [[360, 240], [400, 236], [440, 232], [480, 232], [520, 236], [560, 240]] },
      { kind: 'flagman', x: 330, y: 300 },
      { kind: 'speedsign', x: 200, y: 120, value: '40' }
    ],
    actors: [{ kind: 'car', color: '#2563eb', label: 'You', path: [[0, -40, E], [0.25, 230, E], [0.8, 620, E], [1, 860, E]] }],
    callouts: [{ from: 0.2, to: 0.85, text: 'Slow down and follow the signs', x: 400, y: 42, tone: 'info' }]
  },
  breakdown: {
    layout: 'straight',
    props: [{ kind: 'triangle', x: 300, y: 152, from: 0.3 }],
    actors: [
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, 450, 140], [1, 450, 140]], signals: [[0, 1, 'H']] },
      { kind: 'pedestrian', color: '#f59e0b', path: [[0.05, 420, 118], [0.28, 300, 118], [0.5, 410, 112]] },
      { kind: 'car', color: '#dc2626', path: [[0.4, -60, E], [1, 860, E]] }
    ],
    callouts: [{ from: 0.3, to: 0.95, text: 'Hazard lights on, triangle behind', x: 400, y: 42, tone: 'good' }]
  },
  parallel_parking: {
    layout: 'straight',
    props: [{ kind: 'kerbparking' }],
    actors: [
      { kind: 'car', color: '#64748b', path: [[0, 250, 138], [1, 250, 138]] },
      { kind: 'car', color: '#a855f7', path: [[0, 470, 138], [1, 470, 138]] },
      {
        kind: 'car',
        color: '#2563eb',
        label: 'You',
        path: [[0, -40, E], [0.3, 470, 190, 0], [0.38, 470, 190, 0], [0.55, 400, 172, -25], [0.7, 350, 145, 0], [0.8, 362, 138, 0], [1, 362, 138, 0]],
        signals: [[0.2, 0.75, 'L']]
      }
    ],
    callouts: [{ from: 0.35, to: 0.85, text: 'Reverse in slowly, close to the kerb', x: 400, y: 42, tone: 'info' }]
  },
  night_driving: {
    layout: 'straight',
    props: [{ kind: 'night' }],
    actors: [
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, -40, E], [1, 760, E]], beams: [[0, 0.28, 'high'], [0.28, 0.66, 'dipped'], [0.66, 1, 'high']] },
      { kind: 'car', color: '#dc2626', path: [[0.05, 900, W], [0.7, -60, W]], beams: [[0, 1, 'dipped']] }
    ],
    callouts: [{ from: 0.28, to: 0.66, text: 'Dip your lights for oncoming traffic', x: 400, y: 42, tone: 'good' }]
  },
  speed_zone: {
    layout: 'straight',
    props: [{ kind: 'speedsign', x: 420, y: 120, value: '60' }],
    actors: [{ kind: 'car', color: '#2563eb', label: 'You', path: [[0, -40, E], [0.35, 380, E], [1, 700, E]] }],
    callouts: [{ from: 0.35, to: 0.95, text: 'Slow down to the new limit', x: 400, y: 42, tone: 'info' }]
  },
  police_control: {
    layout: 'crossroads',
    actors: [
      { kind: 'officer', path: [[0, 400, 225], [1, 400, 225]] },
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, -40, E], [0.25, 300, E], [1, 300, E]] },
      { kind: 'car', color: '#dc2626', path: [[0.05, N, 520], [0.55, N, -60]] },
      { kind: 'car', color: '#16a34a', path: [[0.3, N, 520], [0.85, N, -60]] }
    ],
    callouts: [{ from: 0.15, to: 0.95, text: "Obey the officer's signals", x: 600, y: 90, tone: 'info' }]
  },
  no_overtaking_bend: {
    layout: 'straight',
    props: [{ kind: 'trees', x: 600, y: 0, w: 200, h: 450 }],
    actors: [
      { kind: 'truck', color: '#64748b', path: [[0, 240, E], [1, 620, E]] },
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, 60, E], [0.45, 160, E], [1, 500, E]] },
      { kind: 'car', color: '#dc2626', path: [[0.3, 820, W], [0.75, -60, W]] }
    ],
    callouts: [{ from: 0.15, to: 0.9, text: "Can't see ahead? Don't overtake", x: 330, y: 110, tone: 'bad' }]
  },
  school_zone: {
    layout: 'straight',
    props: [{ kind: 'school', x: 660, y: 100 }, { kind: 'warning', x: 260, y: 112, symbol: 'children' }],
    actors: [
      { kind: 'pedestrian', color: '#0ea5e9', path: [[0.18, 470, 340], [0.62, 470, 112]] },
      { kind: 'pedestrian', color: '#f43f5e', path: [[0.24, 492, 350], [0.68, 492, 118]] },
      { kind: 'pedestrian', color: '#22c55e', path: [[0.3, 452, 356], [0.72, 452, 116]] },
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, -40, E], [0.3, 330, E], [0.76, 390, E], [1, 860, E]] }
    ],
    callouts: [{ from: 0.2, to: 0.75, text: 'Children about: slow right down', x: 400, y: 42, tone: 'info' }]
  },
  bus_stop: {
    layout: 'straight',
    props: [{ kind: 'busstop', x: 470 }],
    actors: [
      { kind: 'bus', color: '#eab308', path: [[0, 470, 146], [1, 470, 146]] },
      { kind: 'pedestrian', color: '#a855f7', path: [[0.1, 440, 122], [0.5, 380, 104]] },
      { kind: 'pedestrian', color: '#0ea5e9', path: [[0.25, 452, 124], [0.7, 560, 102]] },
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, -40, E], [0.35, 320, E], [0.7, 560, 205], [1, 860, E]] }
    ],
    callouts: [{ from: 0.25, to: 0.75, text: 'Slow down near a stopped bus', x: 400, y: 42, tone: 'info' }]
  },
  heavy_vehicle: {
    layout: 't_down',
    actors: [
      { kind: 'truck', color: '#64748b', path: [[0, -100, E], [0.35, 300, E], [0.55, 420, 250], [0.75, S, 330], [1, S, 560]], signals: [[0.15, 0.6, 'R']] },
      { kind: 'car', color: '#2563eb', label: 'You', path: [[0, -200, E], [0.35, 150, E], [0.6, 160, E], [1, 860, E]] }
    ],
    callouts: [{ from: 0.3, to: 0.7, text: 'Long vehicles need extra room', x: 400, y: 110, tone: 'info' }]
  }
};

// ---------------------------------------------------------------------- motion helpers
const ease = (t: number) => (t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2);

export type Pose = { x: number; y: number; rot: number; visible: boolean };

/** Where an actor is at time p (0..1), and which way it faces (degrees, 0 = east). */
export function pose(a: Actor, p: number): Pose {
  const k = a.path;
  if (p < k[0][0] && k[0][0] > 0) return { x: k[0][1], y: k[0][2], rot: heading(k, 0), visible: false };
  if (p >= k[k.length - 1][0]) {
    const last = k[k.length - 1];
    return { x: last[1], y: last[2], rot: last[3] ?? heading(k, Math.max(0, k.length - 2)), visible: !offscreen(last[1], last[2]) };
  }
  let i = 0;
  while (i < k.length - 2 && p >= k[i + 1][0]) i++;
  const [t0, x0, y0] = k[i];
  const [t1, x1, y1] = k[i + 1];
  const f = t1 === t0 ? 1 : ease((p - t0) / (t1 - t0));
  const r0 = k[i][3];
  const r1 = k[i + 1][3];
  const rot = r0 !== undefined && r1 !== undefined ? r0 + (r1 - r0) * f : heading(k, i);
  return { x: x0 + (x1 - x0) * f, y: y0 + (y1 - y0) * f, rot, visible: true };
}

function offscreen(x: number, y: number) {
  return x < -50 || x > 850 || y < -50 || y > 500;
}

/** Direction of travel on segment i; if the actor is standing still there, the nearest moving segment. */
function heading(k: Kf[], i: number): number {
  const dir = (j: number) => {
    const dx = k[j + 1][1] - k[j][1];
    const dy = k[j + 1][2] - k[j][2];
    return Math.hypot(dx, dy) < 1 ? null : (Math.atan2(dy, dx) * 180) / Math.PI;
  };
  for (let d = 0; d < k.length; d++) {
    for (const j of [i - d, i + d]) {
      if (j >= 0 && j < k.length - 1) {
        if (k[j][3] !== undefined) return k[j][3] as number;
        const h = dir(j);
        if (h !== null) return h;
      }
    }
  }
  return 0;
}

export function stateAt<T>(timeline: [number, T][], p: number): T {
  let s = timeline[0][1];
  for (const [t, v] of timeline) if (p >= t) s = v;
  return s;
}
