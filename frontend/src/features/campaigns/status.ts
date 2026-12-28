import type { Campaign } from "../../services/campaignApi";

export const STATUS: Record<Campaign["status"], { label: string; className: string }> = {
  extracting: { label: "Lecture en cours…", className: "badge badge-running" },
  draft: { label: "À relire et valider", className: "badge badge-queued" },
  validated: { label: "Validée", className: "badge badge-completed" },
  failed: { label: "Lecture échouée", className: "badge badge-failed" },
};
