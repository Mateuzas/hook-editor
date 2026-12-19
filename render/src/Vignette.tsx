import { AbsoluteFill } from "remotion";

/** Drawn on top of the footage (not baked in) so punch-ins never zoom it out of frame. */
export const Vignette: React.FC = () => (
  <AbsoluteFill
    style={{ background: "radial-gradient(ellipse 75% 65% at 50% 48%, rgba(0,0,0,0) 55%, rgba(0,0,0,0.55) 100%)" }}
  />
);
