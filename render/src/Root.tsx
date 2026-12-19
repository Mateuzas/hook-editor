import { Composition } from "remotion";
import sample from "../fixtures/timeline.sample.json";
import { Main } from "./Main";
import type { Timeline } from "./timeline/types";
import { validateTimeline } from "./timeline/validate";

export const RemotionRoot: React.FC = () => (
  <Composition
    id="Main"
    component={Main}
    defaultProps={{ timeline: sample as unknown as Timeline }}
    // Size, fps and length all come from the timeline the pipeline passes as input props.
    calculateMetadata={({ props }) => {
      const timeline = validateTimeline(props.timeline);
      return {
        durationInFrames: timeline.durationFrames,
        fps: timeline.fps,
        width: timeline.width,
        height: timeline.height,
        props: { timeline },
      };
    }}
    durationInFrames={1}
    fps={30}
    width={1080}
    height={1920}
  />
);
