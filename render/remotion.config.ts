import { Config } from "@remotion/cli/config";

// Media (graded footage, stills, fonts, logo) is served from the job directory:
// the pipeline passes --public-dir work/<job> at render time.
Config.setVideoImageFormat("jpeg");
Config.setOverwriteOutput(true);
