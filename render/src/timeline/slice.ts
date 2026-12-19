import type { Timeline } from "./types";

/**
 * Cut a timeline down to frames [from, to) and rebase it to 0 - used by the Studio component
 * previews so each one shows a short, real section of the sample timeline.
 */
export const sliceTimeline = (t: Timeline, from: number, to: number): Timeline => {
  const inWin = (a: number, b: number) => a < to && b > from;
  const shots = t.shots
    .filter((s) => inWin(s.startFrame, s.startFrame + s.durationFrames))
    .map((s) => {
      const start = Math.max(s.startFrame, from);
      const end = Math.min(s.startFrame + s.durationFrames, to);
      return { ...s, startFrame: start - from, durationFrames: end - start, sourceStartFrame: s.sourceStartFrame + (start - s.startFrame) };
    });
  const endCard = t.endCard && inWin(t.endCard.startFrame, t.endCard.startFrame + t.endCard.durationFrames)
    ? { ...t.endCard, startFrame: Math.max(0, t.endCard.startFrame - from) } : null;
  return {
    ...t,
    durationFrames: to - from,
    shots: shots as Timeline["shots"],
    captions: t.captions.filter((c) => inWin(c.startFrame, c.endFrame))
      .map((c) => ({ ...c, startFrame: Math.max(0, c.startFrame - from), endFrame: Math.min(to, c.endFrame) - from })),
    interstitials: t.interstitials.filter((i) => inWin(i.startFrame, i.startFrame + i.durationFrames))
      .map((i) => ({ ...i, startFrame: i.startFrame - from })) as Timeline["interstitials"],
    transitions: t.transitions.filter((x) => x.atFrame > from && x.atFrame < to).map((x) => ({ ...x, atFrame: x.atFrame - from })),
    audio: { ...t.audio, sfx: [] },
    endCard,
  };
};
