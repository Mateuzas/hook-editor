import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { CAPTION_FONT } from "./fonts";
import type { Caption, Timeline } from "./timeline/types";

/** Tutorial subtitles: 1-2 calm lines anchored at the bottom (positionY = bottom edge), quick fade. */
export const Subtitle: React.FC<{ captions: Caption[]; style: Timeline["style"]["captions"] }> = ({ captions, style }) => {
  const frame = useCurrentFrame();
  const { height } = useVideoConfig();
  const c = captions.find((x) => x.startFrame <= frame && frame < x.endFrame);
  if (!c) return null;
  const fade = interpolate(frame - c.startFrame, [0, 3], [0, 1], { extrapolateRight: "clamp" });
  return (
    <div
      style={{
        position: "absolute",
        left: "8%",
        right: "8%",
        bottom: `${(1 - style.positionY) * 100}%`,
        display: "flex",
        justifyContent: "center",
        opacity: fade,
      }}
    >
      <div
        style={{
          fontFamily: CAPTION_FONT,
          fontSize: style.sizePx,
          lineHeight: 1.25,
          color: style.color,
          textAlign: "center",
          whiteSpace: "pre-line",
          padding: style.background ? `${style.sizePx * 0.22}px ${style.sizePx * 0.5}px` : 0,
          borderRadius: style.sizePx * 0.25,
          backgroundColor: style.background ? "rgba(0,0,0,0.62)" : "transparent",
          textShadow: style.shadow && !style.background ? "0 2px 8px rgba(0,0,0,0.7), 0 1px 2px rgba(0,0,0,0.8)" : "none",
          maxHeight: height * 0.3,
        }}
      >
        {c.text}
      </div>
    </div>
  );
};
