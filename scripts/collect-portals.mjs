// Put both portal builds into web/: patient portal at /, clinical portal at /clinical/.
// web/ is committed, so the hosted server can send the pages without a build step.
// After changing either portal, build both portals (`npm run build` in each) then run this script, and commit web/.
import { cpSync, rmSync } from "node:fs";

rmSync("web", { recursive: true, force: true });
cpSync("frontend/patient-portal/dist", "web", { recursive: true });
cpSync("frontend/clinical-portal/dist", "web/clinical", { recursive: true });
console.log("portals collected into web/");
