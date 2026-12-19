import { loadFont } from "@remotion/fonts";
import { useState } from "react";
import { staticFile } from "remotion";
import type { Timeline } from "./timeline/types";

export const CAPTION_FONT = "HookCaption";
export const EMPHASIS_FONT = "HookCaptionEmphasis";

/** Load the caption fonts from the job's media folder once (loadFont delays rendering until ready). */
export const useFonts = (style: Timeline["style"]["captions"]) => {
  useState(() => {
    loadFont({ family: CAPTION_FONT, url: staticFile(style.font) });
    loadFont({ family: EMPHASIS_FONT, url: staticFile(style.emphasisFont) });
    return true;
  });
};
