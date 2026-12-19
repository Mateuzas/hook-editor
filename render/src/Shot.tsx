import { AbsoluteFill, OffthreadVideo, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { cropGeometry } from "./timeline/crop";
import type { Media, Shot as ShotT } from "./timeline/types";

/** One shot: source footage at its offset, cropped around `focus`, punch-in zoom + slow Ken Burns push. */
export const Shot: React.FC<{ shot: ShotT; media: Media }> = ({ shot, media }) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const progress = frame / Math.max(1, shot.durationFrames - 1);
  const scale = shot.zoom * (1 + shot.kenBurns * progress);
  const g = cropGeometry(media.width, media.height, width, height, shot.focus);
  return (
    <AbsoluteFill style={{ overflow: "hidden", backgroundColor: "black" }}>
      <AbsoluteFill style={{ transform: `scale(${scale})`, transformOrigin: `${g.originX * 100}% ${g.originY * 100}%` }}>
        <OffthreadVideo
          src={staticFile(media.path)}
          trimBefore={shot.sourceStartFrame}
          muted
          style={{ width: "100%", height: "100%", objectFit: "cover", objectPosition: `${g.posX * 100}% ${g.posY * 100}%` }}
        />
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
