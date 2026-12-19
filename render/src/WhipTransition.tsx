import { Easing, interpolate, useCurrentFrame } from "remotion";
import type { Transition } from "./timeline/types";

const TRAVEL = 0.22;   // share of the frame the picture travels at the cut (scale below keeps edges covered)
const MAX_BLUR = 70;   // px of directional blur at the cut

const vector = (d: Transition["direction"]) =>
  ({ left: [-1, 0], right: [1, 0], up: [0, -1], down: [0, 1] })[d];

/**
 * Wraps a shot. If a whip sits on its last cut, the picture accelerates out with directional blur;
 * if one sits on its first cut, it decelerates in from the opposite side. Frames are shot-relative.
 */
export const WhipTransition: React.FC<{
  id: string;
  durationFrames: number;
  out?: Transition;
  in?: Transition;
  children: React.ReactNode;
}> = ({ id, durationFrames, out, in: inn, children }) => {
  const f = useCurrentFrame();
  let t = 0;
  let dir: Transition["direction"] = "left";
  let sign = 1;
  if (out && f >= durationFrames - out.durationFrames / 2) {
    t = interpolate(f, [durationFrames - out.durationFrames / 2, durationFrames], [0, 1], { easing: Easing.in(Easing.quad) });
    dir = out.direction;
  } else if (inn && f < inn.durationFrames / 2) {
    t = interpolate(f, [0, inn.durationFrames / 2], [1, 0], { easing: Easing.out(Easing.quad) });
    dir = inn.direction;
    sign = -1;
  }
  if (t <= 0) return <>{children}</>;
  const [vx, vy] = vector(dir);
  const blur = MAX_BLUR * t;
  const filterId = `whip-${id}`;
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
        {children}
      </div>
    </div>
  );
};
