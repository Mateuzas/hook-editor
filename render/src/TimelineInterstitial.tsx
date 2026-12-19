import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { EMPHASIS_FONT } from "./fonts";
import type { Interstitial } from "./timeline/types";

// Must match COUNTER_FRACTION in pipeline/hook_editor/stages/build_timeline.py (tick SFX timing).
export const COUNTER_FRACTION = 0.7;

// card layout: centre x/y (% of frame), width (% of the frame's short side), base tilt (deg), depth (px)
const TALL = [
  { x: 27, y: 26, w: 40, r: -7, z: 60 },
  { x: 73, y: 21, w: 34, r: 8, z: -40 },
  { x: 52, y: 41, w: 46, r: -2, z: 120 },
  { x: 22, y: 51, w: 30, r: 6, z: -80 },
  { x: 79, y: 49, w: 32, r: -6, z: 20 },
  { x: 50, y: 13, w: 26, r: 3, z: -120 },
];
// landscape (16:9): spread the collage sideways across the top 55% of the frame
const WIDE = [
  { x: 22, y: 29, w: 50, r: -7, z: 60 },
  { x: 78, y: 25, w: 46, r: 8, z: -40 },
  { x: 50, y: 33, w: 58, r: -2, z: 120 },
  { x: 9, y: 44, w: 40, r: 6, z: -80 },
  { x: 91, y: 44, w: 40, r: -6, z: 20 },
  { x: 63, y: 16, w: 34, r: 3, z: -120 },
];
const DRAW_ORDER = [5, 1, 3, 0, 4, 2]; // back to front

/** Light-grey "timeline" card: floating photo collage, scrolling ruler, year counter. */
export const TimelineInterstitial: React.FC<{ it: Interstitial }> = ({ it }) => {
  const f = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const unit = Math.min(width, height);
  const wide = width > height * 1.2;
  const LAYOUT = wide ? WIDE : TALL;
  // squarish frames (1:1, 4:5) have less room above the counter: smaller cards, nudged up
  const fit = wide ? 1 : Math.min(1, Math.max(0.75, height / width / (16 / 9)));
  const lift = fit < 1 ? 0.92 : 1;
  const D = it.durationFrames;
  const enter = interpolate(f, [0, 5], [0, 1], { extrapolateRight: "clamp" });
  const exit = interpolate(f, [D - 4, D], [1, 0], { extrapolateLeft: "clamp" });
  const counter = interpolate(f, [0, D * COUNTER_FRACTION], [0, 1], { extrapolateRight: "clamp" });
  const year = Math.round(it.fromYear + (it.toYear - it.fromYear) * counter);
  const cards = it.cards.slice(0, LAYOUT.length);

  return (
    <AbsoluteFill
      style={{
        opacity: enter * exit,
        transform: `scale(${interpolate(enter, [0, 1], [1.04, 1])})`,
        background: "radial-gradient(ellipse at 50% 40%, #FAFAFA 0%, #E6E6E6 70%, #D9D9D9 100%)",
      }}
    >
      <AbsoluteFill style={{ perspective: 1400 }}>
        {DRAW_ORDER.filter((i) => i < cards.length).map((i) => {
          const L = LAYOUT[i];
          const s = spring({ frame: f - i * 2, fps, config: { damping: 16, stiffness: 120 } });
          const drift = interpolate(f, [0, D], [-1, 1]);
          const w = (L.w / 100) * unit * fit;
          return (
            <div
              key={i}
              style={{
                position: "absolute",
                left: `${L.x}%`,
                top: `${L.y * lift}%`,
                width: w,
                height: w * 0.75,
                transform: [
                  "translate(-50%, -50%)",
                  `translate3d(${drift * (i % 2 ? 18 : -18)}px, ${drift * -12 + (1 - s) * 80}px, ${L.z}px)`,
                  `rotateY(${(i % 2 ? 1 : -1) * (8 + drift * 10)}deg)`,
                  `rotateZ(${L.r}deg)`,
                  `scale(${interpolate(s, [0, 1], [0.8, 1])})`,
                ].join(" "),
                opacity: s,
                borderRadius: 26,
                overflow: "hidden",
                border: "6px solid white",
                boxShadow: "0 30px 60px rgba(0,0,0,0.28), 0 8px 18px rgba(0,0,0,0.18)",
                backgroundColor: "#ccc",
              }}
            >
              <Img src={staticFile(cards[i])} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
            </div>
          );
        })}
      </AbsoluteFill>

      <div
        style={{
          position: "absolute",
          top: "66%",
          width: "100%",
          textAlign: "center",
          fontFamily: EMPHASIS_FONT,
          fontSize: unit * 0.16,
          letterSpacing: "-0.03em",
          color: "#111",
          fontVariantNumeric: "tabular-nums",
          transform: "translateY(-50%)",
        }}
      >
        {year}
      </div>

      {/* ruler / scrubber */}
      <div style={{ position: "absolute", top: "78%", left: 0, right: 0, height: 64 }}>
        <div
          style={{
            position: "absolute",
            inset: 0,
            backgroundImage:
              "repeating-linear-gradient(90deg, #222 0 4px, transparent 4px 160px), repeating-linear-gradient(90deg, #666 0 2px, transparent 2px 32px)",
            backgroundSize: "160px 64px, 32px 32px",
            backgroundRepeat: "repeat-x",
            backgroundPosition: `${-f * 9}px 0, ${-f * 9}px 32px`,
          }}
        />
        <div style={{ position: "absolute", left: "50%", top: -14, bottom: -14, width: 6, marginLeft: -3, background: "#FF3B30", borderRadius: 3 }} />
      </div>
    </AbsoluteFill>
  );
};
