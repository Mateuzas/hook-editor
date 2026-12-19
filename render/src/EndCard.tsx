import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { CAPTION_FONT } from "./fonts";
import type { EndCard as EndCardT } from "./timeline/types";

/** Brand colour, logo springs in, tagline fades up. */
export const EndCard: React.FC<{ card: EndCardT }> = ({ card }) => {
  const f = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const unit = Math.min(width, height); // scale with the short side so every format looks the same
  const logo = spring({ frame: f, fps, config: { damping: 12, stiffness: 140 } });
  const tag = interpolate(f, [10, 22], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ backgroundColor: card.background, justifyContent: "center", alignItems: "center" }}>
      {card.logo && (
        <Img
          src={staticFile(card.logo)}
          style={{ width: unit * 0.34, transform: `scale(${interpolate(logo, [0, 1], [0.6, 1])})`, opacity: logo }}
        />
      )}
      {card.tagline && (
        <div
          style={{
            marginTop: 56,
            fontFamily: CAPTION_FONT,
            fontSize: unit * 0.05,
            color: "white",
            opacity: tag,
            transform: `translateY(${(1 - tag) * 24}px)`,
            textAlign: "center",
            padding: "0 8%",
          }}
        >
          {card.tagline}
        </div>
      )}
    </AbsoluteFill>
  );
};
