// Put both portal builds into public/: patient portal at /, clinical portal at /clinical/.
import { cpSync, rmSync } from "node:fs";

rmSync("public", { recursive: true, force: true });
cpSync("frontend/patient-portal/dist", "public", { recursive: true });
cpSync("frontend/clinical-portal/dist", "public/clinical", { recursive: true });
console.log("portals collected into public/");
