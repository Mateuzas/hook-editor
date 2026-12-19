import { AbsoluteFill, Sequence } from "remotion";
import { EndCard } from "./EndCard";
import { useFonts } from "./fonts";
import { Shot } from "./Shot";
import { TimelineInterstitial } from "./TimelineInterstitial";
import type { Timeline } from "./timeline/types";
import { Vignette } from "./Vignette";
import { WhipTransition } from "./WhipTransition";
import { Subtitle } from "./Subtitle";
import { WordCaption } from "./WordCaption";

/** Pure layout of timeline.json: every decision was made by the Python pipeline. */
export const Main: React.FC<{ timeline: Timeline }> = ({ timeline }) => {
  const { shots, media, transitions, interstitials, captions, endCard, style } = timeline;
  useFonts(style.captions);
  const contentEnd = endCard ? endCard.startFrame : timeline.durationFrames;
  return (
    <AbsoluteFill style={{ backgroundColor: "black" }}>
      {shots.map((s) => (
        <Sequence key={s.id} from={s.startFrame} durationInFrames={s.durationFrames} premountFor={15}>
          <WhipTransition
            id={s.id}
            durationFrames={s.durationFrames}
            out={transitions.find((t) => t.atFrame === s.startFrame + s.durationFrames)}
            in={transitions.find((t) => t.atFrame === s.startFrame)}
          >
            <Shot shot={s} media={media[s.mediaId]} />
          </WhipTransition>
        </Sequence>
      ))}
      {style.vignette && (
        <Sequence durationInFrames={contentEnd}>
          <Vignette />
        </Sequence>
      )}
      {interstitials.map((it, i) => (
        <Sequence key={`it${i}`} from={it.startFrame} durationInFrames={it.durationFrames}>
          <TimelineInterstitial it={it} />
        </Sequence>
      ))}
      {style.captions.mode === "subtitles" ? (
        <Subtitle captions={captions} style={style.captions} />
      ) : (
        <WordCaption captions={captions} interstitials={interstitials} style={style.captions} />
      )}
      {endCard && (
        <Sequence from={endCard.startFrame} durationInFrames={endCard.durationFrames}>
          <EndCard card={endCard} />
        </Sequence>
      )}
    </AbsoluteFill>
  );
};
