import { AbsoluteFill, OffthreadVideo, staticFile, useCurrentFrame } from "remotion";
import type { Media, Shot as ShotT } from "./timeline/types";

/** One shot: source footage at its offset, punch-in zoom plus a slow Ken Burns push. */
export const Shot: React.FC<{ shot: ShotT; media: Media }> = ({ shot, media }) => {
  const frame = useCurrentFrame();
  const progress = frame / Math.max(1, shot.durationFrames - 1);
  const scale = shot.zoom * (1 + shot.kenBurns * progress);
  const origin = `${shot.focus.x * 100}% ${shot.focus.y * 100}%`;
  return (
    <AbsoluteFill style={{ overflow: "hidden", backgroundColor: "black" }}>
      <AbsoluteFill style={{ transform: `scale(${scale})`, transformOrigin: origin }}>
        <OffthreadVideo
          src={staticFile(media.path)}
          trimBefore={shot.sourceStartFrame}
          muted
          style={{ width: "100%", height: "100%", objectFit: "cover", objectPosition: origin }}
        />
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
