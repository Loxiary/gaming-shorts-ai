import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Campaign } from "../services/campaignApi";
import { makeProjectDetail, makeRender } from "../test/renderFixtures";
import { health, mockFetch, renderApp } from "../test/utils";

const campaign: Campaign = {
  id: "k1",
  name: "Dragon",
  status: "draft",
  error_message: null,
  file_name: "Guide.pdf",
  brief: {
    product_name: "Dragon Demo",
    goal: "Faire jouer",
    audience: "",
    video_needed: true,
    language: "en",
    cta: "Play Dragon Demo!",
    mention: "Game name: Dragon Demo",
    tiktok_first_line: "",
    instagram_first_line: "",
    youtube_first_line: "",
    hashtags: ["#roblox"],
    last_hashtag: "#ad",
    youtube_link: "",
    logo_required: true,
    end_card_seconds: 0,
    max_seconds: 60,
    payout: "1 $ les 1000 vues",
    deadline: "",
    hook_ideas: [],
    facts: ["Steal eggs"],
    forbidden: [],
    rules: [
      {
        text: "Mettre le nom du jeu",
        kind: "required",
        quote: "Put the name",
        page: 1,
        check: "mention",
        quote_found: true,
      },
      {
        text: "Règle douteuse",
        kind: "rejection",
        quote: "nulle part",
        page: 2,
        check: "content",
        quote_found: false,
      },
    ],
  },
  links: [{ id: "L1", label: "Version privée", url: "https://x.test/a", page: 1, private: true }],
  has_logo: false,
  has_end_card: false,
  missing: ["Image du logo, exigée par le brief."],
  cost_usd: 0.03,
  created_at: "2026-12-28T10:00:00Z",
  updated_at: "2026-12-28T10:00:00Z",
};

describe("Campagnes", () => {
  beforeEach(() => localStorage.clear());

  it("dépose un PDF puis ouvre la fiche", async () => {
    const fetched: [string, RequestInit | undefined][] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        fetched.push([url, init]);
        const body = url === "/api/campaigns" ? [] : url === "/api/health" ? health : campaign;
        return new Response(JSON.stringify(body), { status: 200 });
      }),
    );
    const user = userEvent.setup();
    renderApp("/campagnes");
    const file = new File(["%PDF"], "Mon brief.pdf", { type: "application/pdf" });
    await user.upload(await screen.findByLabelText(/Brief de la marque/), file);
    expect(await screen.findByRole("heading", { level: 1, name: "Dragon" })).toBeInTheDocument();
    const sent = fetched.find(([url]) => url.startsWith("/api/campaigns/pdf"));
    expect(sent?.[0]).toContain("file_name=Mon%20brief.pdf");
    expect(sent?.[1]?.body).toBe(file);
  });

  it("montre les citations, retire une règle et valide", async () => {
    const calls = mockFetch((c) => {
      if (c.method === "PUT") return { body: { ...campaign, status: "validated" } };
      if (c.url === "/api/campaigns/k1") return { body: campaign };
      return { body: health };
    });
    const user = userEvent.setup();
    renderApp("/campagnes/k1");
    expect(await screen.findByText(/Put the name/)).toHaveTextContent("page 1");
    expect(screen.getByText(/citation introuvable/)).toBeInTheDocument();
    expect(screen.getByText(/Il manque : Image du logo/)).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: /Version privée/ })).toBeChecked();
    await user.click(screen.getByRole("button", { name: "Retirer la règle : Règle douteuse" }));
    await user.type(screen.getByLabelText("Première ligne sur TikTok"), "@demo");
    await user.click(screen.getByRole("button", { name: "Valider la campagne" }));
    expect(await screen.findByText(/Fiche validée/)).toBeInTheDocument();
    const body = calls.find((c) => c.method === "PUT")?.body as {
      brief: Campaign["brief"];
      private_links: string[];
      validated: boolean;
    };
    expect(body.validated).toBe(true);
    expect(body.private_links).toEqual(["L1"]);
    expect(body.brief.rules).toHaveLength(1);
    expect(body.brief.tiktok_first_line).toBe("@demo");
  });

  it("applique une campagne validée aux rushes, sans saisie manuelle", async () => {
    const calls = mockFetch((c) => {
      if (c.url === "/api/campaigns")
        return {
          body: [
            { ...campaign, status: "validated" },
            { ...campaign, id: "k2" },
          ],
        };
      if (c.url === "/api/rushes/scan")
        return {
          body: {
            folder: "C:\\R",
            truncated: false,
            files: [{ path: "a.mp4", name: "a", group: "", size_bytes: 1, project_id: null }],
          },
        };
      if (c.url === "/api/rushes/shorts" || c.url === "/api/music") return { body: [] };
      return { body: health };
    });
    const user = userEvent.setup();
    renderApp("/rushes");
    await user.type(screen.getByLabelText(/Dossier des rushes/), "C:\\R");
    await user.click(screen.getByRole("button", { name: "Afficher les vidéos" }));
    const select = await screen.findByLabelText("Campagne à respecter");
    await waitFor(() => expect(within(select).getAllByRole("option")).toHaveLength(2));
    expect(screen.getByLabelText("Jeu ou produit")).toBeInTheDocument();
    await user.selectOptions(select, "Dragon");
    expect(screen.queryByLabelText("Jeu ou produit")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Langue")).not.toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: /^a / }));
    await user.click(screen.getByRole("button", { name: "Créer 1 short(s)" }));
    await waitFor(() =>
      expect(calls.find((c) => c.url === "/api/rushes/shorts")?.body).toMatchObject({
        campaign_id: "k1",
      }),
    );
  });

  it("affiche la liste de contrôle d'un short", async () => {
    const rule = { kind: "required" as const, quote: "", page: 1 };
    const render = makeRender({
      style: "hook",
      publication: {
        generated_by_ai: true,
        tiktok: { caption: "x" },
        youtube: { title: "x", description: "x" },
        context: "",
        question: "",
        hashtags: [],
        credits: [],
        music_suggestion: null,
        censored_words: 0,
        compliance: {
          campaign: "Dragon",
          items: [
            { ...rule, text: "Logo visible", status: "failed", detail: "Logo absent." },
            { ...rule, text: "Soumettre vite", status: "todo", detail: "À faire." },
          ],
        },
      },
    });
    mockFetch((c) => {
      if (c.url === "/api/projects/p1") return { body: makeProjectDetail() };
      if (c.url === "/api/projects/p1/renders") return { body: [render] };
      if (/profiles|analyses|job-kinds|music/.test(c.url)) return { body: [] };
      return { body: health };
    });
    const user = userEvent.setup();
    renderApp("/projets/p1");
    await user.click(await screen.findByRole("tab", { name: "Règles du brief" }));
    expect(screen.getByRole("heading", { name: "Non respecté (1)" })).toBeInTheDocument();
    expect(screen.getByText(/Vous pouvez exporter quand même/)).toBeInTheDocument();
    expect(screen.getByText(/Soumettre vite/)).toBeInTheDocument();
  });
});
