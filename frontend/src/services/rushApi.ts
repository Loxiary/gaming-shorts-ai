import { useMutation, useQueryClient } from "@tanstack/react-query";

import { request } from "./api";
import type { Render } from "./renderApi";
import type { RightsStatus } from "./types";

export interface RushFile {
  path: string;
  name: string;
  group: string;
  size_bytes: number;
  project_id: string | null;
}

export interface RushFolder {
  folder: string;
  files: RushFile[];
  truncated: boolean;
}

export interface RushOptions {
  game: string;
  cta: string;
  mention: string;
  hashtags: string[];
  language: string;
  max_seconds: number;
  progress_bar: boolean;
  music: string;
  music_style: string;
  game_under_db: number;
  rights_status: RightsStatus;
  campaign_id: string | null;
}

export interface RushResult {
  path: string;
  status: "created" | "rejected";
  message: string | null;
  project_id: string | null;
  render_id: string | null;
}

export const useScanFolder = () =>
  useMutation({
    mutationFn: (folder: string) => request<RushFolder>("POST", "/api/rushes/scan", { folder }),
  });

function useRefresh() {
  const qc = useQueryClient();
  return () =>
    Promise.all(
      ["projects", "jobs", "renders"].map((key) => qc.invalidateQueries({ queryKey: [key] })),
    );
}

export function useCreateShorts() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (data: RushOptions & { folder: string; files: string[] }) =>
      request<RushResult[]>("POST", "/api/rushes/shorts", data),
    onSuccess: refresh,
  });
}

export function useChangeHook() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: ({
      renderId,
      text,
      music,
    }: {
      renderId: string;
      text: string;
      music: string | null;
    }) =>
      request<Render>("POST", `/api/renders/${encodeURIComponent(renderId)}/hook`, {
        hook_text: text,
        music,
      }),
    onSuccess: refresh,
  });
}
