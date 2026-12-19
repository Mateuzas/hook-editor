import { AbsoluteFill, Composition, Folder } from "remotion";
import sampleJson from "../fixtures/timeline.sample.json";
import { EndCard } from "./EndCard";
import { useFonts } from "./fonts";
import { Main } from "./Main";
import { TimelineInterstitial } from "./TimelineInterstitial";
import { sliceTimeline } from "./timeline/slice";
import type { Timeline } from "./timeline/types";
import { validateTimeline } from "./timeline/validate";
import { WordCaption } from "./WordCaption";

// Studio previews read media from render/public/ (run `make studio`, which prepares it).
const sample = sampleJson as unknown as Timeline;
const base = { fps: sample.fps, width: sample.width, height: sample.height };
const it = sample.interstitials[0]!;
const whip = sample.transitions[0];
const card = sample.endCard!;

const Captions: React.FC<{ timeline: Timeline }> = ({ timeline }) => {
  useFonts(timeline.style.captions);
  return (
    <AbsoluteFill style={{ background: "linear-gradient(160deg, #2b2b30, #0e0e10)" }}>
      <WordCaption captions={timeline.captions} interstitials={[]} style={timeline.style.captions} />
    </AbsoluteFill>
  );
};
const Interstitial: React.FC<{ timeline: Timeline }> = ({ timeline }) => {
  useFonts(timeline.style.captions);
  return <TimelineInterstitial it={timeline.interstitials[0]!} />;
};
const End: React.FC<{ timeline: Timeline }> = ({ timeline }) => {
  useFonts(timeline.style.captions);
  return <EndCard card={timeline.endCard!} />;
};

export const RemotionRoot: React.FC = () => (
  <>
    <Composition
      id="Main"
      component={Main}
      defaultProps={{ timeline: sample }}
      // Size, fps and length all come from the timeline the pipeline passes as input props.
      calculateMetadata={({ props }) => {
        const timeline = validateTimeline(props.timeline);
        return { durationInFrames: timeline.durationFrames, fps: timeline.fps, width: timeline.width, height: timeline.height, props: { timeline } };
      }}
      durationInFrames={sample.durationFrames}
      {...base}
    />
    <Folder name="Components">
      <Composition id="Shot-punch-in" component={Main} {...base}
        defaultProps={{ timeline: sliceTimeline({ ...sample, captions: [], interstitials: [] }, 24, 54) }} durationInFrames={30} />
      <Composition id="WordCaption" component={Captions} {...base}
        defaultProps={{ timeline: sample }} durationInFrames={270} />
      <Composition id="WhipTransition" component={Main} {...base}
        defaultProps={{ timeline: sliceTimeline({ ...sample, captions: [] }, whip.atFrame - 20, whip.atFrame + 20) }} durationInFrames={40} />
      <Composition id="TimelineInterstitial" component={Interstitial} {...base}
        defaultProps={{ timeline: { ...sample, interstitials: [{ ...it, startFrame: 0 }] } as Timeline }} durationInFrames={it.durationFrames} />
      <Composition id="EndCard" component={End} {...base}
        defaultProps={{ timeline: sample }} durationInFrames={card.durationFrames} />
    </Folder>
  </>
);
