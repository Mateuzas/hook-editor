import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { CAPTION_FONT, EMPHASIS_FONT } from "./fonts";
import type { Caption, Interstitial, Timeline } from "./timeline/types";

const NORMAL_SHADOW = "0 3px 12px rgba(0,0,0,0.55), 0 1px 3px rgba(0,0,0,0.6)";
const GLOW = "0 0 18px rgba(255,255,255,0.55), 0 0 44px rgba(255,255,255,0.35), 0 6px 20px rgba(0,0,0,0.45)";
const ON_LIGHT_Y = 0.9; // during the light timeline interstitial captions move under the ruler, dark

/** One word at a time, centred. Emphasis words: bigger, bold, glow, springy pop. */
export const WordCaption: React.FC<{
  captions: Caption[];
  interstitials: Interstitial[];
  style: Timeline["style"]["captions"];
}> = ({ captions, interstitials, style }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const c = captions.find((x) => x.startFrame <= frame && frame < x.endFrame);
  if (!c) return null;
  const onLight = interstitials.some((it) => it.startFrame <= frame && frame < it.startFrame + it.durationFrames);
  const pop = spring({ frame: frame - c.startFrame, fps, config: { damping: 13, stiffness: 190, mass: 0.6 } });
  const scale = interpolate(pop, [0, 1], c.emphasis ? [0.55, 1] : [0.86, 1]);
  const size = style.sizePx * (c.emphasis ? style.emphasisScale : 1) * (onLight ? 0.8 : 1);
  return (
    <div
      style={{
        position: "absolute",
        left: "6%",
        right: "6%",
        top: `${(onLight ? ON_LIGHT_Y : style.positionY) * 100}%`,
        transform: `translateY(-50%) scale(${scale})`,
        textAlign: "center",
        fontFamily: c.emphasis ? EMPHASIS_FONT : CAPTION_FONT,
        fontSize: size,
        lineHeight: 1.05,
        letterSpacing: "-0.01em",
        color: onLight ? "#111111" : style.color,
        textShadow: onLight || !style.shadow ? "none" : c.emphasis ? GLOW : NORMAL_SHADOW,
        overflowWrap: "break-word",
      }}
    >
      {c.text}
    </div>
  );
};
