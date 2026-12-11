'use client';

import {
  IconAlertTriangle,
  IconBadgeCc,
  IconBike,
  IconBottle,
  IconBus,
  IconCar,
  IconCheck,
  IconClock,
  IconCloudRain,
  IconEye,
  IconFirstAidKit,
  IconGauge,
  IconHandStop,
  IconInfoCircle,
  IconLicense,
  IconMoodKid,
  IconMoon,
  IconMotorbike,
  IconParking,
  IconPaw,
  IconPhone,
  IconPlayerPauseFilled,
  IconPlayerPlayFilled,
  IconPlayerSkipBack,
  IconPlayerSkipForward,
  IconQuote,
  IconRoad,
  IconShieldCheck,
  IconSignRight,
  IconTool,
  IconTrafficLights,
  IconTrain,
  IconTruck,
  IconUserShield,
  IconVolume,
  IconVolumeOff,
  IconWalk,
  IconX
} from '@tabler/icons-react';
import { type CSSProperties, useCallback, useEffect, useRef, useState } from 'react';

import { Button } from '@/components/ui/button';
import { ScenarioView } from '@/features/learn/components/scenario-view';
import type { Scene } from '@/lib/types';
import { cn } from '@/lib/utils';

const ICONS: Record<string, typeof IconCar> = {
  check: IconCheck,
  x: IconX,
  warning: IconAlertTriangle,
  car: IconCar,
  truck: IconTruck,
  bus: IconBus,
  bike: IconBike,
  motorbike: IconMotorbike,
  pedestrian: IconWalk,
  child: IconMoodKid,
  animal: IconPaw,
  clock: IconClock,
  speed: IconGauge,
  light: IconTrafficLights,
  phone: IconPhone,
  alcohol: IconBottle,
  seatbelt: IconShieldCheck,
  eye: IconEye,
  hand: IconHandStop,
  road: IconRoad,
  sign: IconSignRight,
  info: IconInfoCircle,
  licence: IconLicense,
  first_aid: IconFirstAidKit,
  parking: IconParking,
  train: IconTrain,
  night: IconMoon,
  rain: IconCloudRain,
  tool: IconTool,
  police: IconUserShield
};

/**
 * Plays a narrated lesson: each scene shows while its voiceover plays, items appear in step with the voice,
 * and the next scene starts when the voice finishes. Without audio it falls back to a timer.
 */
type Phase = 'main' | 'think' | 'reveal';

/** The sentence being spoken, estimated from how far through the clip we are (by length of text). */
function currentSentence(text: string, progress: number) {
  const parts = text.match(/[^.!?]+[.!?]*["')]?\s*/g)?.map((x) => x.trim()).filter(Boolean) ?? [text];
  const total = parts.reduce((n, x) => n + x.length, 0);
  let acc = 0;
  for (const part of parts) {
    acc += part.length;
    if (progress * total <= acc) return part;
  }
  return parts[parts.length - 1];
}

/**
 * Plays a narrated lesson. Each scene shows while its voiceover plays; items appear in step with the voice and
 * the next scene starts when it ends. Question scenes pause so the learner can answer, then reveal the answer
 * with a second voice clip. Without audio, a timer stands in.
 */
export function LessonPlayer({
  scenes,
  onFinished,
  pause = 6,
  autoPlay = false,
  overlay
}: {
  scenes: Scene[];
  onFinished: () => void;
  pause?: number;
  autoPlay?: boolean;
  overlay?: React.ReactNode;
}) {
  const [index, setIndex] = useState(0);
  const [phase, setPhase] = useState<Phase>('main');
  const [playing, setPlaying] = useState(autoPlay);
  const [started, setStarted] = useState(autoPlay);
  const [captions, setCaptions] = useState(true);
  const [muted, setMuted] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [chosen, setChosen] = useState<number | null>(null);
  const audio = useRef<HTMLAudioElement | null>(null);
  const scene = scenes[index];
  const isQuestion = scene.type === 'question';

  const mainLen = scene.duration ?? Math.max(5, scene.narration.split(' ').length / 2.6);
  const revealLen = isQuestion ? (scene.reveal_duration ?? Math.max(4, scene.reveal_narration.split(' ').length / 2.6)) : 0;
  const segLen = phase === 'main' ? mainLen : phase === 'think' ? pause : revealLen;
  const segAudio = phase === 'main' ? scene.audio_url : phase === 'reveal' ? scene.reveal_audio_url : undefined;

  const goTo = useCallback((i: number) => {
    setElapsed(0);
    setPhase('main');
    setChosen(null);
    setIndex(i);
  }, []);

  const advance = useCallback(() => {
    setElapsed(0);
    if (isQuestion && phase === 'main') return setPhase('think');
    if (isQuestion && phase === 'think') return setPhase('reveal');
    if (index + 1 < scenes.length) goTo(index + 1);
    else {
      setPlaying(false);
      onFinished();
    }
  }, [isQuestion, phase, index, scenes.length, goTo, onFinished]);

  // Load and play the current segment's audio.
  useEffect(() => {
    const a = audio.current;
    if (!a || !started) return;
    if (!segAudio) {
      a.pause();
      return;
    }
    if (!a.src.endsWith(segAudio)) {
      a.src = segAudio;
      a.currentTime = 0;
    }
    if (playing)
      a.play().catch(() => {
        // The browser blocked autoplay: show the big play button instead.
        setPlaying(false);
        setStarted(false);
      });
    else a.pause();
  }, [segAudio, playing, started]);

  useEffect(() => {
    if (audio.current) audio.current.muted = muted;
  }, [muted]);

  // Clock: the audio's position, or a timer for silent segments (and scenes without audio).
  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    const t0 = performance.now() - elapsed * 1000;
    const tick = () => {
      const a = audio.current;
      const t = segAudio && a && !a.paused ? a.currentTime : (performance.now() - t0) / 1000;
      setElapsed(t);
      if (!segAudio && t >= segLen + (phase === 'think' ? 0 : 0.6)) {
        advance();
        return;
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, index, phase]);

  // Preload the next clips.
  useEffect(() => {
    for (const u of [scene.reveal_audio_url, scenes[index + 1]?.audio_url]) {
      if (u) {
        const pre = new Audio();
        pre.preload = 'auto';
        pre.src = u;
      }
    }
  }, [index, scene, scenes]);

  const toggle = useCallback(() => {
    setStarted(true);
    setPlaying((p) => !p);
  }, []);

  const choose = useCallback(
    (k: number) => {
      if (phase === 'reveal' || chosen !== null) return;
      setChosen(k);
      setElapsed(0);
      setPhase('reveal');
      setStarted(true);
      setPlaying(true);
    },
    [phase, chosen]
  );

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.closest('input, textarea, button, [role="radio"]')) return;
      if (e.key === ' ') {
        e.preventDefault();
        toggle();
      } else if (e.key === 'ArrowRight') goTo(Math.min(scenes.length - 1, index + 1));
      else if (e.key === 'ArrowLeft') goTo(Math.max(0, index - 1));
      else if (e.key.toLowerCase() === 'c') setCaptions((c) => !c);
      else if (isQuestion && phase !== 'reveal' && ['a', 'b', 'c'].includes(e.key.toLowerCase())) choose(e.key.toLowerCase().charCodeAt(0) - 97);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [toggle, goTo, index, scenes.length, isQuestion, phase, choose]);

  const total = mainLen + (isQuestion ? pause + revealLen : 0);
  const done = phase === 'main' ? 0 : phase === 'think' ? mainLen : mainLen + pause;
  const sceneProgress = Math.min(1, (done + Math.min(elapsed, segLen)) / total);
  const mainProgress = phase === 'main' ? Math.min(1, elapsed / mainLen) : 1;
  const captionText = phase === 'reveal' && isQuestion ? scene.reveal_narration : phase === 'think' ? null : scene.narration;
  const caption = captionText ? currentSentence(captionText, phase === 'reveal' ? elapsed / revealLen : mainProgress) : null;

  return (
    <div className='space-y-3'>
      <div className='bg-card relative aspect-video w-full overflow-hidden rounded-xl border shadow-sm'>
        <SceneView
          key={index}
          scene={scene}
          progress={started ? mainProgress : 1}
          playing={playing}
          duration={mainLen}
          phase={phase}
          chosen={chosen}
          onChoose={choose}
          thinkLeft={phase === 'think' ? Math.max(0, Math.ceil(pause - elapsed)) : null}
        />
        {captions && started && caption && !overlay && (
          <div className='pointer-events-none absolute inset-x-0 bottom-0 hidden justify-center p-5 sm:flex'>
            <p className='max-w-3xl rounded-lg bg-black/75 px-3 py-1.5 text-center text-sm leading-snug text-white sm:text-base'>
              {caption}
            </p>
          </div>
        )}
        {!started && (
          <button
            type='button'
            onClick={toggle}
            className='absolute inset-0 flex flex-col items-center justify-center gap-3 bg-black/60 text-white transition hover:bg-black/50'
            aria-label='Play lesson'
          >
            <span className='bg-primary flex size-16 items-center justify-center rounded-full shadow-lg sm:size-20'>
              <IconPlayerPlayFilled className='size-8 sm:size-10' />
            </span>
            <span className='text-sm font-medium sm:text-base'>Play lesson · sound on</span>
          </button>
        )}
        {overlay}
        {/* eslint-disable-next-line jsx-a11y/media-has-caption -- captions are rendered above */}
        <audio ref={audio} onEnded={() => setTimeout(advance, phase === 'main' && !isQuestion ? 600 : 150)} preload='auto' />
      </div>

      {captions && started && caption && (
        <p className='bg-muted rounded-lg px-3 py-2 text-sm leading-snug sm:hidden' aria-live='polite'>
          {caption}
        </p>
      )}
      <div className='flex items-center gap-2'>
        <Button size='icon' variant='outline' onClick={() => goTo(Math.max(0, index - 1))} disabled={index === 0} aria-label='Previous scene'>
          <IconPlayerSkipBack />
        </Button>
        <Button size='icon' onClick={toggle} aria-label={playing ? 'Pause' : 'Play'}>
          {playing ? <IconPlayerPauseFilled /> : <IconPlayerPlayFilled />}
        </Button>
        <Button
          size='icon'
          variant='outline'
          onClick={() => {
            if (index + 1 < scenes.length) goTo(index + 1);
            else {
              setPlaying(false);
              audio.current?.pause();
              onFinished();
            }
          }}
          aria-label='Next scene'
        >
          <IconPlayerSkipForward />
        </Button>
        <div className='flex flex-1 gap-1' aria-label={`Scene ${index + 1} of ${scenes.length}`}>
          {scenes.map((_, i) => (
            <button
              key={i}
              type='button'
              onClick={() => goTo(i)}
              className='bg-muted relative h-2 flex-1 overflow-hidden rounded-full'
              aria-label={`Go to scene ${i + 1}`}
            >
              <span
                className='bg-primary absolute inset-y-0 left-0 rounded-full'
                style={{ width: `${i < index ? 100 : i === index ? sceneProgress * 100 : 0}%` }}
              />
            </button>
          ))}
        </div>
        <Button size='icon' variant={captions ? 'secondary' : 'ghost'} onClick={() => setCaptions((c) => !c)} aria-label='Captions' aria-pressed={captions}>
          <IconBadgeCc />
        </Button>
        <Button size='icon' variant='ghost' onClick={() => setMuted((m) => !m)} aria-label={muted ? 'Unmute' : 'Mute'}>
          {muted ? <IconVolumeOff /> : <IconVolume />}
        </Button>
      </div>
    </div>
  );
}

/** Items appear one by one across the narration. */
function useReveal(count: number, progress: number) {
  return (i: number) => progress < Math.min(0.85, ((i + 0.3) / (count + 0.5)) * 0.9);
}

function appear(shown: boolean, delay = 0): { className: string; style?: CSSProperties } {
  return {
    className: cn('transition-all duration-500 ease-out', shown ? 'translate-y-0 opacity-100' : 'translate-y-3 opacity-0'),
    style: delay ? { transitionDelay: `${delay}ms` } : undefined
  };
}

function SceneView({
  scene,
  progress,
  playing,
  duration,
  phase,
  chosen,
  onChoose,
  thinkLeft
}: {
  scene: Scene;
  progress: number;
  playing: boolean;
  duration: number;
  phase: Phase;
  chosen: number | null;
  onChoose: (k: number) => void;
  thinkLeft: number | null;
}) {
  const [entered, setEntered] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setEntered(true), 30);
    return () => clearTimeout(t);
  }, []);
  const hidden = useReveal(itemCount(scene), progress);

  switch (scene.type) {
    case 'scenario':
      return (
        <div className='relative h-full w-full'>
          <ScenarioView
            preset={scene.preset}
            loopSeconds={duration}
            playing={playing}
            look={{ beats: scene.beats, weather: scene.weather, rotated: scene.rotated }}
          />
        </div>
      );
    case 'title':
      return (
        <div className='bg-primary text-primary-foreground flex h-full flex-col items-center justify-center p-8 text-center'>
          <div {...appear(entered)}>
            <p className='mb-3 text-xs font-semibold tracking-[0.2em] uppercase opacity-80 sm:text-sm'>Lesson</p>
            <h2 className='text-2xl font-bold tracking-tight sm:text-5xl'>{scene.heading}</h2>
            {scene.subheading && <p className='mt-3 text-base opacity-90 sm:text-xl'>{scene.subheading}</p>}
          </div>
        </div>
      );
    case 'points':
      return (
        <Frame heading={scene.heading} entered={entered}>
          <ul className='grid gap-2 sm:gap-4'>
            {scene.items.map((it, i) => {
              const Icon = ICONS[it.icon] ?? IconInfoCircle;
              const a = appear(entered && !hidden(i));
              return (
                <li key={i} className={cn('flex items-center gap-3 sm:gap-4', a.className)}>
                  <span className='bg-primary/10 text-primary flex size-9 shrink-0 items-center justify-center rounded-xl sm:size-12'>
                    <Icon className='size-5 sm:size-7' />
                  </span>
                  <span className='text-sm font-medium sm:text-xl'>{it.text}</span>
                </li>
              );
            })}
          </ul>
        </Frame>
      );
    case 'rule':
      return (
        <div className='bg-muted/40 flex h-full flex-col justify-center p-6 sm:p-14 sm:pb-24'>
          <div {...appear(entered)}>
            <IconQuote className='text-primary mb-3 size-8 sm:size-12' />
            <blockquote className='text-lg leading-snug font-semibold sm:text-3xl'>{scene.quote}</blockquote>
            <p className='text-muted-foreground mt-4 text-xs sm:text-base'>Zimbabwe Highway Code · {scene.section}</p>
          </div>
        </div>
      );
    case 'dodont':
      return (
        <Frame heading={scene.heading} entered={entered}>
          <div className='grid grid-cols-2 gap-3 sm:gap-6'>
            {(['do', 'dont'] as const).map((k, col) => (
              <div key={k} className={cn('rounded-xl border-2 p-3 sm:p-5', k === 'do' ? 'border-success/50' : 'border-destructive/50')}>
                <p className={cn('mb-2 flex items-center gap-1.5 text-sm font-bold sm:mb-3 sm:text-xl', k === 'do' ? 'text-success' : 'text-destructive')}>
                  {k === 'do' ? <IconCheck className='size-5' /> : <IconX className='size-5' />}
                  {k === 'do' ? 'Do' : "Don't"}
                </p>
                <ul className='space-y-1.5 sm:space-y-2.5'>
                  {scene[k].map((t, i) => {
                    const a = appear(entered && !hidden(col * scene.do.length + i));
                    return (
                      <li key={i} className={cn('text-xs sm:text-lg', a.className)}>
                        {t}
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </div>
        </Frame>
      );
    case 'number':
      return (
        <div className='flex h-full flex-col items-center justify-center p-8 text-center'>
          <div {...appear(entered)}>
            <p className='text-primary text-6xl font-black tracking-tight tabular-nums sm:text-9xl'>
              {scene.value}
              {scene.unit && <span className='text-muted-foreground ml-2 text-2xl font-bold sm:text-5xl'>{scene.unit}</span>}
            </p>
            <p className='mt-3 text-base font-medium sm:text-2xl'>{scene.caption}</p>
          </div>
        </div>
      );
    case 'signs':
      return (
        <Frame heading={scene.heading} entered={entered}>
          <div className='flex flex-wrap items-start justify-center gap-4 sm:gap-8'>
            {scene.signs.map((sg, i) => {
              const a = appear(entered && !hidden(i));
              return (
                <figure key={sg.id} className={cn('flex w-24 flex-col items-center gap-2 text-center sm:w-40', a.className)}>
                  {sg.image_url && (
                    // eslint-disable-next-line @next/next/no-img-element -- pictures come from the backend
                    <img src={sg.image_url} alt={sg.name} className='h-20 w-auto object-contain sm:h-36' />
                  )}
                  <figcaption className='text-xs leading-tight font-medium sm:text-sm'>
                    {sg.name}
                    {sg.code && <span className='text-muted-foreground block'>{sg.code}</span>}
                  </figcaption>
                </figure>
              );
            })}
          </div>
        </Frame>
      );
    case 'question': {
      const revealed = phase === 'reveal';
      return (
        <div className='bg-muted/40 flex h-full flex-col justify-center gap-2 p-4 pb-14 sm:gap-4 sm:p-10 sm:pb-20'>
          <div className={cn('flex items-center gap-2', appear(entered).className)}>
            <span className='bg-primary text-primary-foreground rounded-full px-3 py-1 text-xs font-bold tracking-wide uppercase'>
              Your turn
            </span>
            {thinkLeft !== null && (
              <span className='text-muted-foreground text-xs font-medium sm:text-sm'>Tap an answer · {thinkLeft}s</span>
            )}
          </div>
          <h3 className={cn('text-sm leading-snug font-bold sm:text-2xl', appear(entered).className)}>{scene.question}</h3>
          <div className='grid gap-2 sm:gap-3'>
            {scene.options.map((o, k) => {
              const right = revealed && k === scene.answer_index;
              const wrong = revealed && k === chosen && k !== scene.answer_index;
              return (
                <button
                  key={k}
                  type='button'
                  onClick={() => onChoose(k)}
                  disabled={revealed}
                  className={cn(
                    'bg-card flex items-center gap-3 rounded-xl border-2 px-3 py-1.5 text-left text-xs font-medium transition sm:px-4 sm:py-2.5 sm:text-lg',
                    !revealed && 'hover:border-primary',
                    right && 'border-success bg-success/10',
                    wrong && 'border-destructive bg-destructive/10',
                    revealed && !right && !wrong && 'opacity-50',
                    appear(entered && !hidden(k)).className
                  )}
                >
                  <span className='text-muted-foreground font-bold'>{String.fromCharCode(65 + k)}</span>
                  <span className='flex-1'>{o}</span>
                  {right && <IconCheck className='text-success size-6' />}
                  {wrong && <IconX className='text-destructive size-6' />}
                </button>
              );
            })}
          </div>
        </div>
      );
    }
    case 'exam': {
      const q = scene.question;
      const show = progress >= 0.55;
      return (
        <div className='flex h-full gap-4 p-4 pb-14 sm:gap-6 sm:p-8 sm:pb-20'>
          {q.image_url && (
            <div className={cn('flex w-2/5 items-center justify-center', appear(entered).className)}>
              {/* eslint-disable-next-line @next/next/no-img-element -- pictures come from the backend */}
              <img src={q.image_url} alt='Diagram for this VID test question' className='max-h-full w-full rounded-lg border bg-white object-contain' />
            </div>
          )}
          <div className='flex flex-1 flex-col justify-center gap-2 sm:gap-4'>
            <span className={cn('w-fit bg-secondary text-secondary-foreground rounded-full px-3 py-1 text-xs font-bold tracking-wide uppercase', appear(entered).className)}>
              Real VID test question
            </span>
            <p className={cn('text-sm leading-snug font-bold sm:text-xl', appear(entered).className)}>{q.text}</p>
            <div className='grid gap-1.5 sm:gap-2'>
              {q.options.map((o, k) => (
                <div
                  key={k}
                  className={cn(
                    'rounded-lg border px-3 py-1 text-xs transition-all duration-500 sm:py-1.5 sm:text-base',
                    show && k === q.answer_index && 'border-success bg-success/10 font-semibold',
                    show && k !== q.answer_index && 'opacity-40'
                  )}
                >
                  <span className='text-muted-foreground mr-2 font-bold'>{String.fromCharCode(65 + k)}</span>
                  {o}
                </div>
              ))}
            </div>
          </div>
        </div>
      );
    }
    case 'sign_focus':
      return (
        <div className='flex h-full items-center gap-6 p-6 pb-16 sm:gap-12 sm:p-12 sm:pb-24'>
          <div className={cn('flex w-2/5 flex-col items-center gap-2', appear(entered).className)}>
            {scene.sign.image_url && (
              // eslint-disable-next-line @next/next/no-img-element -- pictures come from the backend
              <img src={scene.sign.image_url} alt={scene.sign.name} className='h-32 w-auto object-contain transition-transform duration-[3000ms] sm:h-64' style={{ transform: entered ? 'scale(1.06)' : 'scale(0.9)' }} />
            )}
            <p className='text-center text-sm font-bold sm:text-xl'>{scene.sign.name}</p>
            {scene.sign.code && <p className='text-muted-foreground text-xs sm:text-sm'>{scene.sign.code}</p>}
          </div>
          <ul className='flex flex-1 flex-col gap-2 sm:gap-4'>
            {scene.facts.map((f, i) => (
              <li key={i} className={cn('border-primary border-l-4 pl-3 text-sm font-medium sm:text-2xl', appear(entered && !hidden(i)).className)}>
                {f}
              </li>
            ))}
          </ul>
        </div>
      );
    case 'steps':
      return (
        <Frame heading={scene.heading} entered={entered}>
          <ol className='relative grid gap-2 sm:gap-4'>
            {scene.steps.map((t, i) => (
              <li key={i} className={cn('flex items-center gap-3 sm:gap-4', appear(entered && !hidden(i)).className)}>
                <span className='border-primary text-primary flex size-8 shrink-0 items-center justify-center rounded-full border-2 text-sm font-black sm:size-11 sm:text-lg'>
                  {i + 1}
                </span>
                <span className='text-sm font-medium sm:text-xl'>{t}</span>
              </li>
            ))}
          </ol>
        </Frame>
      );
    case 'compare':
      return (
        <Frame heading={scene.heading} entered={entered}>
          <div className='grid grid-cols-2 gap-3 sm:gap-6'>
            {(['wrong', 'right'] as const).map((k, i) => (
              <div
                key={k}
                className={cn(
                  'rounded-xl p-3 sm:p-6',
                  k === 'wrong' ? 'bg-destructive/10' : 'bg-success/10',
                  appear(entered && !hidden(i)).className
                )}
              >
                <p className={cn('mb-1 flex items-center gap-1.5 text-sm font-bold sm:mb-2 sm:text-2xl', k === 'wrong' ? 'text-destructive' : 'text-success')}>
                  {k === 'wrong' ? <IconX className='size-5 sm:size-7' /> : <IconCheck className='size-5 sm:size-7' />}
                  {scene[k].title}
                </p>
                <p className='text-xs sm:text-lg'>{scene[k].text}</p>
              </div>
            ))}
          </div>
        </Frame>
      );
    case 'recap':
      return (
        <Frame heading='Key points' entered={entered}>
          <ol className='grid gap-2 sm:gap-3'>
            {scene.items.map((t, i) => {
              const a = appear(entered && !hidden(i));
              return (
                <li key={i} className={cn('flex items-start gap-3', a.className)}>
                  <span className='bg-primary text-primary-foreground flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-bold sm:size-8 sm:text-sm'>
                    {i + 1}
                  </span>
                  <span className='text-sm font-medium sm:text-xl'>{t}</span>
                </li>
              );
            })}
          </ol>
        </Frame>
      );
  }
}

function itemCount(s: Scene) {
  switch (s.type) {
    case 'points':
      return s.items.length;
    case 'dodont':
      return s.do.length + s.dont.length;
    case 'signs':
      return s.signs.length;
    case 'recap':
      return s.items.length;
    case 'question':
      return s.options.length;
    case 'sign_focus':
      return s.facts.length;
    case 'steps':
      return s.steps.length;
    case 'compare':
      return 2;
    default:
      return 1;
  }
}

function Frame({ heading, entered, children }: { heading: string; entered: boolean; children: React.ReactNode }) {
  return (
    <div className='flex h-full flex-col p-5 pb-16 sm:p-10 sm:pb-20'>
      <h3 className={cn(appear(entered).className, 'mb-4 text-lg font-bold tracking-tight sm:mb-8 sm:text-3xl')}>
        {heading}
      </h3>
      <div className='flex flex-1 items-center'>
        <div className='w-full'>{children}</div>
      </div>
    </div>
  );
}
