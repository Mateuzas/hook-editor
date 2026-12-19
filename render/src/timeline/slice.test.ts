import { describe, expect, it } from "vitest";
import sample from "../../fixtures/timeline.sample.json";
import { sliceTimeline } from "./slice";
import type { Timeline } from "./types";

const t = sample as unknown as Timeline;

describe("sliceTimeline (Studio previews)", () => {
  it("rebases shots so they tile the window and keep source sync", () => {
    const s = sliceTimeline(t, 40, 120);
    expect(s.durationFrames).toBe(80);
    expect(s.shots[0]!.startFrame).toBe(0);
    let cursor = 0;
    for (const shot of s.shots) {
      expect(shot.startFrame).toBe(cursor);
      cursor += shot.durationFrames;
    }
    expect(cursor).toBe(80);
    // s02 starts at 24 with source 24: at frame 40 its source must be 40
    expect(s.shots[0]!.sourceStartFrame).toBe(40);
  });
  it("keeps only transitions inside the window", () => {
    expect(sliceTimeline(t, 90, 120).transitions.map((x) => x.atFrame)).toEqual([15]);
  });
});
