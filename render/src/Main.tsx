import { AbsoluteFill } from "remotion";
import type { Timeline } from "./timeline/types";

// Phase 0 placeholder. Shots, captions, transitions, interstitial and end card arrive in Phase 3.
export const Main: React.FC<{ timeline: Timeline }> = ({ timeline }) => (
  <AbsoluteFill style={{ backgroundColor: "#111", color: "#fff", justifyContent: "center", alignItems: "center", fontSize: 48 }}>
    {timeline.shots.length} shots · {timeline.captions.length} words
  </AbsoluteFill>
);
