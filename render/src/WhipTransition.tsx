import { CameraMotionBlur } from "@remotion/motion-blur";
import { Easing, interpolate, useCurrentFrame } from "remotion";
import type { Transition } from "./timeline/types";

const TRAVEL = 0.22;     // share of the frame the picture travels at the cut (scale keeps edges covered)
const MAX_BLUR = 40;     // px of extra directional blur at the cut, on top of the motion blur
const SAMPLES = 6;       // motion-blur sub-frames (render cost only on whip frames)
const SHUTTER = 300;     // degrees

const vector = (d: Transition["direction"]) =>
  ({ left: [-1, 0], right: [1, 0], up: [0, -1], down: [0, 1] })[d];

type Props = { id: string; durationFrames: number; out?: Transition; in?: Transition; children: React.ReactNode };

/** 0 outside the whip window, rising to 1 at the cut. Frames are shot-relative. */
const whipAmount = (f: number, { durationFrames, out, in: inn }: Props): [number, Transition | undefined, number] => {
  if (out && f >= durationFrames - out.durationFrames / 2) {
    const t = interpolate(f, [durationFrames - out.durationFrames / 2, durationFrames], [0, 1], {
      easing: Easing.in(Easing.quad), extrapolateRight: "clamp",
    });
    return [t, out, 1];
  }
  if (inn && f < inn.durationFrames / 2) {
    const t = interpolate(f, [0, inn.durationFrames / 2], [1, 0], { easing: Easing.out(Easing.quad), extrapolateLeft: "clamp" });
    return [t, inn, -1];
  }
  return [0, undefined, 1];
};

/** Moves the picture; re-evaluated by CameraMotionBlur at each sub-frame, which creates the smear. */
const Mover: React.FC<Props> = (props) => {
  const f = useCurrentFrame();
  const [t, tr, sign] = whipAmount(f, props);
  if (!tr || t <= 0) return <>{props.children}</>;
  const [vx, vy] = vector(tr.direction);
  const blur = MAX_BLUR * t;
  const filterId = `whip-${props.id}`;
  return (
    <div style={{ position: "absolute", inset: 0, overflow: "hidden" }}>
      <svg width="0" height="0" style={{ position: "absolute" }}>
        <filter id={filterId} x="-20%" y="-20%" width="140%" height="140%">
          <feGaussianBlur stdDeviation={`${vx ? blur : 0} ${vy ? blur : 0}`} />
        </filter>
      </svg>
      <div
        style={{
          position: "absolute",
          inset: 0,
          transform: `translate(${sign * vx * TRAVEL * t * 100}%, ${sign * vy * TRAVEL * t * 100}%) scale(${1 + (2 * TRAVEL + 0.05) * t})`,
          filter: `url(#${filterId})`,
        }}
      >
        {props.children}
      </div>
    </div>
  );
};

/**
 * Whip/blur transition around a cut. The outgoing shot accelerates away, the incoming one
 * decelerates in from the opposite side; @remotion/motion-blur smears the movement.
 */
export const WhipTransition: React.FC<Props> = (props) => {
  const f = useCurrentFrame();
  const [t] = whipAmount(f, props);
  // include the frame just before the window so the blur trail starts smoothly
  const [tNext] = whipAmount(f + 1, props);
  if (t <= 0 && tNext <= 0) return <>{props.children}</>;
  return (
    <CameraMotionBlur shutterAngle={SHUTTER} samples={SAMPLES}>
      <Mover {...props} />
    </CameraMotionBlur>
  );
};
