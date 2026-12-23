/**
 * FOLD2 (23 December 2026): a Create is one request per step, and the editor reads its source request (with the folder,
 * FOLDER1) once, when Create starts. The folder id the first step answered with was saved in outputs.json, but the later
 * steps of the same Create still sent the name only, so each step looked the folder up by name again (and a listing that
 * did not show the folder made a moment ago sent a step's items to the top of the workspace). Now every later step of
 * the Create sends the id the earlier step answered with; the engine checks it is still there (Get Folder) and falls back
 * to the name otherwise.
 *
 * Pure function, no React and no Fabric client (folderStep.test.ts).
 */
import type { SourceRequest } from "./engineClient";

export interface KeptFolder {
  id?: string | null;
  name?: string;
}

/** The step's source request with the folder id of this Create's earlier step (or the one outputs.json kept). A request
 * without a folder (no display name) stays without one; an id already in the request is kept. */
export function stepSource(src: SourceRequest, kept?: KeptFolder | null): SourceRequest {
  if (!src.folder || src.folder.id || !kept || typeof kept.id !== "string" || !kept.id) return src;
  return { ...src, folder: { ...src.folder, id: kept.id } };
}
