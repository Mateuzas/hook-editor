import { describe, expect, it } from "vitest";
import sample from "../../fixtures/timeline.sample.json";
import { validateTimeline } from "./validate";

const fresh = () => structuredClone(sample) as any;

describe("validateTimeline (same rules as the Python side)", () => {
  it("accepts the shared sample", () => {
    expect(() => validateTimeline(fresh())).not.toThrow();
  });
  it("rejects a missing field", () => {
    const t = fresh();
    delete t.captions;
    expect(() => validateTimeline(t)).toThrow(/captions/);
  });
  it("rejects unknown fields", () => {
    const t = fresh();
    t.shots[0].opacity = 0.5;
    expect(() => validateTimeline(t)).toThrow(/additional properties/);
  });
  it("rejects gaps and overlaps between shots", () => {
    const gap = fresh();
    gap.shots[0].durationFrames -= 1;
    expect(() => validateTimeline(gap)).toThrow(/gap/);
    const overlap = fresh();
    overlap.shots[0].durationFrames += 1;
    expect(() => validateTimeline(overlap)).toThrow(/overlap/);
  });
  it("rejects unknown media and shots past media end", () => {
    const t = fresh();
    t.shots[2].mediaId = "nope";
    expect(() => validateTimeline(t)).toThrow(/unknown mediaId/);
    const u = fresh();
    u.shots[4].sourceStartFrame = 100;
    expect(() => validateTimeline(u)).toThrow(/past the end of media/);
  });
  it("rejects overlapping captions", () => {
    const t = fresh();
    t.captions[1].startFrame = 5;
    expect(() => validateTimeline(t)).toThrow(/overlaps/);
  });
});
