import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { makeProjectDetail, makeRender } from "../test/renderFixtures";
import { health, mockFetch, renderApp } from "../test/utils";

const FILES = [
  { path: "Hatches/King.mp4", name: "King", group: "Hatches", size_bytes: 1e6, project_id: null },
  { path: "Chases/Run.mp4", name: "Run", group: "Chases", size_bytes: 2e6, project_id: "p9" },
];

describe("Rushes locaux", () => {
  beforeEach(() => localStorage.clear());

  it("liste un dossier, filtre, puis crée les shorts choisis", async () => {
    const calls = mockFetch((c) => {
      if (c.url === "/api/rushes/scan")
        return { body: { folder: "C:\\R", files: FILES, truncated: false } };
      if (c.url === "/api/music" || c.url === "/api/campaigns") return { body: [] };
      if (c.url === "/api/rushes/shorts")
        return {
          body: [
            {
              path: "Hatches/King.mp4",
              status: "created",
              message: null,
              project_id: "p1",
              render_id: "r1",
            },
          ],
        };
      return { body: health };
    });
    const user = userEvent.setup();
    renderApp("/rushes");
    await user.type(screen.getByLabelText(/Dossier des rushes/), "C:\\R");
    await user.click(screen.getByRole("button", { name: "Afficher les vidéos" }));

    expect(await screen.findByText("déjà importé")).toBeInTheDocument();
    await user.type(screen.getByRole("searchbox"), "king");
    expect(screen.queryByRole("checkbox", { name: /Run/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Créer 0 short(s)" })).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: /King/ }));
    await user.type(screen.getByLabelText("Jeu ou produit"), "Dragon");
    await user.type(screen.getByLabelText("Hashtags à ajouter à la fin"), "roblox, #ad");
    await user.click(screen.getByRole("button", { name: "Créer 1 short(s)" }));

    expect(await screen.findByRole("link", { name: "Voir le short" })).toHaveAttribute(
      "href",
      "/projets/p1",
    );
    const sent = calls.find((c) => c.url === "/api/rushes/shorts")?.body;
    expect(sent).toMatchObject({
      folder: "C:\\R",
      files: ["Hatches/King.mp4"],
      game: "Dragon",
      language: "en",
      hashtags: ["#roblox", "#ad"],
    });
  });

  it("affiche l'erreur d'un dossier introuvable", async () => {
    mockFetch((c) =>
      c.url === "/api/rushes/scan"
        ? { status: 404, body: { error: { code: "not_found", message: "Dossier introuvable" } } }
        : { body: health },
    );
    const user = userEvent.setup();
    renderApp("/rushes");
    await user.type(screen.getByLabelText(/Dossier des rushes/), "C:\\X");
    await user.click(screen.getByRole("button", { name: "Afficher les vidéos" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Dossier introuvable");
  });

  it("change le texte d'un short et masque les panneaux propres à YouTube", async () => {
    const detail = makeProjectDetail();
    const project = {
      ...detail,
      transcript: null,
      source: { ...detail.source!, source_type: "local", url: "", title: "King" },
    };
    const calls = mockFetch((c) => {
      if (c.url === "/api/projects/p1") return { body: project };
      if (c.url === "/api/projects/p1/renders")
        return { body: [makeRender({ style: "hook", profile_name: "Accroche simple" })] };
      if (c.url === "/api/renders/r1/hook") return { status: 201, body: makeRender({ id: "r2" }) };
      if (c.url === "/api/job-kinds") return { body: [] };
      if (c.url === "/api/music")
        return {
          body: [
            { id: "m1", title: "Fonk", artist: "DJ", file_name: "f.mp3", usable: true },
            { id: "m2", title: "Sans licence", artist: null, file_name: "g.mp3", usable: false },
          ],
        };
      return { body: health };
    });
    const user = userEvent.setup();
    renderApp("/projets/p1");
    const card = await screen.findByRole("article");
    const redo = within(card).getByRole("button", { name: "Refaire le short" });
    expect(redo).toBeDisabled();
    const input = within(card).getByLabelText("Texte à l'écran");
    await user.clear(input);
    await user.type(input, "My line");
    await user.click(redo);
    expect(await within(card).findByText(/Nouvelle version/)).toBeInTheDocument();
    expect(calls.find((c) => c.url === "/api/renders/r1/hook")?.body).toEqual({
      hook_text: "My line",
      music: null,
    });
    await user.selectOptions(within(card).getByLabelText("Musique"), "Fonk — DJ");
    await user.click(redo);
    expect(calls.filter((c) => c.url === "/api/renders/r1/hook")[1]?.body).toEqual({
      hook_text: "My line",
      music: "m1",
    });
    expect(screen.getByText("King (fichier local)")).toBeInTheDocument();
    expect(screen.queryByText("Transcription source")).not.toBeInTheDocument();
    expect(screen.queryByText("Licence indiquée par YouTube")).not.toBeInTheDocument();
  });
});
