import { useMemo, useState } from "react";
import { Link } from "react-router";

import { CampaignSelect } from "./CampaignSelect";
import { MusicSelect } from "./MusicSelect";
import { errorMessage } from "../../services/api";
import { formatBytes, RIGHTS_LABELS } from "../../services/format";
import {
  type RushFile,
  type RushOptions,
  useCreateShorts,
  useScanFolder,
} from "../../services/rushApi";
import type { RightsStatus } from "../../services/types";

const MAX_SELECTION = 20;
const STORAGE_KEY = "gsa.rushes";
const LANGUAGES = {
  en: "Anglais",
  fr: "Français",
  es: "Espagnol",
  de: "Allemand",
  pt: "Portugais",
};

type Saved = Omit<RushOptions, "hashtags"> & { folder: string; hashtags: string };

const DEFAULTS: Saved = {
  folder: "",
  game: "",
  cta: "",
  mention: "",
  hashtags: "",
  language: "en",
  max_seconds: 60,
  progress_bar: true,
  music: "auto",
  music_style: "phonk / funk, Spanish vocals",
  game_under_db: 9,
  rights_status: "unknown",
  campaign_id: null,
};

/** Derniers réglages utilisés, propres à ce navigateur (simple confort). */
function load(): Saved {
  try {
    return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}") };
  } catch {
    return DEFAULTS;
  }
}

function save(value: Saved) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(value));
  } catch {
    // Stockage indisponible : les réglages ne seront pas mémorisés.
  }
}

export function RushesPage() {
  const [form, setForm] = useState(load);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const scan = useScanFolder();
  const create = useCreateShorts();
  const set = <K extends keyof Saved>(key: K, value: Saved[K]) =>
    setForm((f) => ({ ...f, [key]: value }));

  const groups = useMemo(() => {
    const words = search.toLowerCase().split(/\s+/).filter(Boolean);
    const map = new Map<string, RushFile[]>();
    for (const file of scan.data?.files ?? []) {
      const text = file.path.toLowerCase();
      if (words.every((w) => text.includes(w)))
        map.set(file.group, [...(map.get(file.group) ?? []), file]);
    }
    return [...map];
  }, [scan.data, search]);

  const toggle = (path: string) =>
    setSelected((s) => (s.includes(path) ? s.filter((p) => p !== path) : [...s, path]));

  const openFolder = (e: React.FormEvent) => {
    e.preventDefault();
    save(form);
    setSelected([]);
    create.reset();
    scan.mutate(form.folder);
  };

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!scan.data) return;
    save(form);
    create.mutate(
      {
        ...form,
        folder: scan.data.folder,
        files: selected,
        hashtags: form.hashtags
          .split(/[\s,]+/)
          .filter(Boolean)
          .map((t) => (t.startsWith("#") ? t : `#${t}`)),
      },
      { onSuccess: () => setSelected([]) },
    );
  };

  return (
    <section>
      <h1>Shorts à partir de rushes</h1>
      <p className="muted">
        Choisissez des clips sur votre PC. Pour chacun, l'IA écrit une accroche, garde les meilleurs
        passages et monte un short vertical. Vos fichiers d'origine ne sont jamais modifiés.
      </p>

      <form className="card form form-wide" onSubmit={openFolder}>
        <label>
          Dossier des rushes (chemin complet)
          <input
            value={form.folder}
            onChange={(e) => set("folder", e.target.value)}
            placeholder="Ex. C:\Vidéos\Dragon Egg Escape"
            spellCheck={false}
            required
          />
        </label>
        {scan.isError && (
          <p className="job-error" role="alert">
            {errorMessage(scan.error)}
          </p>
        )}
        <div className="form-actions">
          <button type="submit" className="btn btn-primary" disabled={scan.isPending}>
            {scan.isPending ? "Lecture…" : "Afficher les vidéos"}
          </button>
        </div>
      </form>

      {scan.data && (
        <form className="card form form-wide" onSubmit={submit}>
          <h2>1. Choisir les rushes</h2>
          <label>
            Filtrer {scan.data.files.length} vidéo(s)
            <input value={search} onChange={(e) => setSearch(e.target.value)} type="search" />
          </label>
          {scan.data.truncated && (
            <p className="hint">
              Dossier très volumineux : seules les premières vidéos s'affichent.
            </p>
          )}
          {groups.length === 0 && <p className="muted">Aucune vidéo trouvée.</p>}
          <div className="rush-list">
            {groups.map(([group, files]) => (
              <fieldset key={group}>
                <legend>{group || "Dossier principal"}</legend>
                {files.map((f) => (
                  <label key={f.path} className="checkbox">
                    <input
                      type="checkbox"
                      checked={selected.includes(f.path)}
                      disabled={!selected.includes(f.path) && selected.length >= MAX_SELECTION}
                      onChange={() => toggle(f.path)}
                    />{" "}
                    {f.name} <span className="muted">({formatBytes(f.size_bytes)})</span>
                    {f.project_id && <span className="badge badge-completed">déjà importé</span>}
                  </label>
                ))}
              </fieldset>
            ))}
          </div>

          <h2>2. Campagne</h2>
          <CampaignSelect
            value={form.campaign_id}
            onChange={(campaign) => set("campaign_id", campaign)}
          />
          {!form.campaign_id && (
            <>
              <label>
                Jeu ou produit
                <input
                  value={form.game}
                  maxLength={120}
                  onChange={(e) => set("game", e.target.value)}
                  placeholder="Ex. Dragon Egg Escape"
                />
              </label>
              <label>
                Mention obligatoire dans la légende
                <input
                  value={form.mention}
                  maxLength={150}
                  onChange={(e) => set("mention", e.target.value)}
                  placeholder="Ex. Game name: Dragon Egg Escape"
                />
              </label>
              <label>
                Appel à l'action
                <input
                  value={form.cta}
                  maxLength={150}
                  onChange={(e) => set("cta", e.target.value)}
                  placeholder="Ex. Play Dragon Egg Escape on Roblox!"
                />
                <span className="hint">
                  Ces deux textes sont publics : n'y mettez pas de lien réservé aux participants.
                </span>
              </label>
              <label>
                Hashtags à ajouter à la fin
                <input
                  value={form.hashtags}
                  onChange={(e) => set("hashtags", e.target.value)}
                  placeholder="Ex. #roblox #ad"
                />
              </label>
            </>
          )}
          <label>
            Droits sur ces vidéos (déclaration informative)
            <select
              value={form.rights_status}
              onChange={(e) => set("rights_status", e.target.value as RightsStatus)}
            >
              {(Object.keys(RIGHTS_LABELS) as RightsStatus[]).map((r) => (
                <option key={r} value={r}>
                  {RIGHTS_LABELS[r]}
                </option>
              ))}
            </select>
          </label>

          <h2>3. Vidéo</h2>
          {!form.campaign_id && (
            <label>
              Langue
              <select value={form.language} onChange={(e) => set("language", e.target.value)}>
                {Object.entries(LANGUAGES).map(([code, label]) => (
                  <option key={code} value={code}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label>
            Durée maximale (7 à 60 s)
            <input
              type="number"
              min={7}
              max={60}
              value={form.max_seconds}
              onChange={(e) => set("max_seconds", Number(e.target.value))}
            />
          </label>
          <label className="checkbox">
            <input
              type="checkbox"
              checked={form.progress_bar}
              onChange={(e) => set("progress_bar", e.target.checked)}
            />{" "}
            Barre de progression
          </label>

          <h2>4. Musique</h2>
          <label>
            Musique du short
            <MusicSelect value={form.music} onChange={(v) => set("music", v)} />
          </label>
          <p className="hint">
            Le drop est calé sur la révélation. Ajoutez vos morceaux dans la{" "}
            <Link to="/musique">page Musique</Link>, avec leur licence.
          </p>
          <label>
            Volume du jeu sous la musique : -{form.game_under_db} dB
            <input
              type="range"
              min={0}
              max={24}
              value={form.game_under_db}
              onChange={(e) => set("game_under_db", Number(e.target.value))}
            />
          </label>
          <label>
            Style à conseiller pour la bibliothèque de TikTok
            <input
              value={form.music_style}
              maxLength={100}
              onChange={(e) => set("music_style", e.target.value)}
            />
          </label>

          {create.isError && (
            <p className="job-error" role="alert">
              {errorMessage(create.error)}
            </p>
          )}
          <div className="form-actions">
            <button
              type="submit"
              className="btn btn-primary"
              disabled={create.isPending || selected.length === 0}
            >
              {create.isPending ? "Envoi…" : `Créer ${selected.length} short(s)`}
            </button>
          </div>
        </form>
      )}

      {create.data && (
        <div className="card" role="status">
          <h2>Résultat</h2>
          <ul className="plain">
            {create.data.map((r) => (
              <li key={r.path} className="import-result">
                <span
                  className={`badge ${r.status === "created" ? "badge-completed" : "badge-failed"}`}
                >
                  {r.status === "created" ? "Ajouté à la file" : "Refusé"}
                </span>{" "}
                {r.path} {r.message && <span className="muted">— {r.message}</span>}{" "}
                {r.project_id && <Link to={`/projets/${r.project_id}`}>Voir le short</Link>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
