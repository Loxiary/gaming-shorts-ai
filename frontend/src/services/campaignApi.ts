import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError, BACKEND_UNREACHABLE, request } from "./api";

export type RuleKind = "required" | "recommended" | "rejection";

export interface Rule {
  text: string;
  kind: RuleKind;
  quote: string;
  page: number;
  check: string;
  quote_found: boolean;
}

export interface Brief {
  product_name: string;
  goal: string;
  audience: string;
  video_needed: boolean;
  language: string;
  cta: string;
  mention: string;
  tiktok_first_line: string;
  instagram_first_line: string;
  youtube_first_line: string;
  hashtags: string[];
  last_hashtag: string;
  youtube_link: string;
  logo_required: boolean;
  end_card_seconds: number;
  max_seconds: number;
  payout: string;
  deadline: string;
  hook_ideas: string[];
  facts: string[];
  forbidden: string[];
  rules: Rule[];
}

export interface CampaignLink {
  id: string;
  label: string;
  url: string;
  page: number;
  private: boolean;
}

export interface Campaign {
  id: string;
  name: string;
  status: "extracting" | "draft" | "validated" | "failed";
  error_message: string | null;
  file_name: string | null;
  brief: Brief;
  links: CampaignLink[];
  has_logo: boolean;
  has_end_card: boolean;
  missing: string[];
  cost_usd: number;
  created_at: string;
  updated_at: string;
}

export interface CampaignUpdate {
  name: string;
  brief: Brief;
  private_links: string[];
  validated: boolean;
}

export type AssetKind = "logo" | "end_card";

const BASE = "/api/campaigns";
const one = (id: string) => `${BASE}/${encodeURIComponent(id)}`;
export const assetUrl = (c: Campaign, kind: AssetKind) =>
  `${one(c.id)}/assets/${kind}?v=${encodeURIComponent(c.updated_at)}`;

/** Envoie un fichier tel quel (PDF ou image). */
async function sendFile(method: string, path: string, file: File): Promise<Campaign> {
  let response: Response;
  try {
    response = await fetch(path, {
      method,
      headers: { "Content-Type": file.type },
      body: file,
    });
  } catch {
    throw new ApiError("network", BACKEND_UNREACHABLE, null, null);
  }
  const body = (await response.json().catch(() => null)) as
    (Campaign & { error?: { message?: string } }) | null;
  if (!response.ok || !body)
    throw new ApiError(
      "http",
      body?.error?.message ?? `Erreur HTTP ${response.status}`,
      response.status,
      null,
    );
  return body;
}

const extracting = (c: Campaign | undefined) => c?.status === "extracting";

export const useCampaigns = () =>
  useQuery({
    queryKey: ["campaigns"],
    queryFn: () => request<Campaign[]>("GET", BASE),
    refetchInterval: (q) => (q.state.data?.some(extracting) ? 2000 : false),
  });

export const useCampaign = (id: string) =>
  useQuery({
    queryKey: ["campaigns", id],
    queryFn: () => request<Campaign>("GET", one(id)),
    refetchInterval: (q) => (extracting(q.state.data) ? 2000 : false),
  });

function useRefresh() {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ queryKey: ["campaigns"] });
}

export function useUploadBrief() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (file: File) =>
      sendFile("POST", `${BASE}/pdf?file_name=${encodeURIComponent(file.name)}`, file),
    onSuccess: refresh,
  });
}

export function useCreateCampaign() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (name: string) => request<Campaign>("POST", BASE, { name }),
    onSuccess: refresh,
  });
}

export function useSaveCampaign(id: string) {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (data: CampaignUpdate) => request<Campaign>("PUT", one(id), data),
    onSuccess: refresh,
  });
}

export function useUploadAsset(id: string) {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: ({ kind, file }: { kind: AssetKind; file: File }) =>
      sendFile("PUT", `${one(id)}/assets/${kind}`, file),
    onSuccess: refresh,
  });
}

export function useDeleteCampaign() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (id: string) => request<void>("DELETE", `${one(id)}?confirm=true`),
    onSuccess: refresh,
  });
}
