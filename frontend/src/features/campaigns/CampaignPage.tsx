import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { STATUS } from "./status";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { ErrorBox, Loading } from "../../components/Feedback";
import { errorMessage } from "../../services/api";
import {
  type AssetKind,
  assetUrl,
  type Brief,
  type Campaign,
  type Rule,
  type RuleKind,
  useCampaign,
  useDeleteCampaign,
  useSaveCampaign,
  useUploadAsset,
} from "../../services/campaignApi";

const LANGUAGES = {
  en: "Anglais",
  fr: "Français",
  es: "Espagnol",
  de: "Allemand",
  pt: "Portugais",
};

const KINDS: { id: RuleKind; title: string }[] = [
  { id: "required", title: "Obligatoire" },
  { id: "rejection", title: "Motifs de refus" },
  { id: "recommended", title: "Conseillé" },
];

const lines = (text: string) =>
  text
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean);

export function CampaignPage() {
  const { id = "" } = useParams();
  const campaign = useCampaign(id);
  if (campaign.isPending) return <Loading />;
  if (campaign.isError) return <ErrorBox error={campaign.error} />;
  const c = campaign.data;
  return (
    <section>
      <p>
        <Link to="/campagnes">← Campagnes</Link>
      </p>
      <div className="page-header">
        <h1>{c.name}</h1>
        <span className={STATUS[c.status].className}>{STATUS[c.status].label}</span>
      </div>
      {c.status === "extracting" ? (
        <p role="status">L'IA lit le brief. Cela prend en général moins d'une minute…</p>
      ) : (
        <CampaignForm key={`${c.id}-${c.status === "failed"}`} campaign={c} />
      )}
    </section>
  );
}

function CampaignForm({ campaign: c }: { campaign: Campaign }) {
  const save = useSaveCampaign(c.id);
  const remove = useDeleteCampaign();
  const navigate = useNavigate();
  const [deleting, setDeleting] = useState(false);
  const [name, setName] = useState(c.name);
  const [brief, setBrief] = useState(c.brief);
  const [tags, setTags] = useState(c.brief.hashtags.join(" "));
  const [lists, setLists] = useState({
    hook_ideas: c.brief.hook_ideas.join("\n"),
    facts: c.brief.facts.join("\n"),
    forbidden: c.brief.forbidden.join("\n"),
  });
  const [secret, setSecret] = useState(c.links.filter((l) => l.private).map((l) => l.id));
  const set = <K extends keyof Brief>(key: K, value: Brief[K]) =>
    setBrief((b) => ({ ...b, [key]: value }));

  const submit = (validated: boolean) =>
    save.mutate({
      name: name.trim(),
      brief: {
        ...brief,
        hashtags: tags.split(/[\s,]+/).filter(Boolean),
        hook_ideas: lines(lists.hook_ideas),
        facts: lines(lists.facts),
        forbidden: lines(lists.forbidden),
      },
      private_links: secret,
      validated,
    });

  const text = (key: TextKey, label: string, max: number, hint?: string) => (
    <label>
      {label}
      <input value={brief[key]} maxLength={max} onChange={(e) => set(key, e.target.value)} />
      {hint && <span className="hint">{hint}</span>}
    </label>
  );
  const list = (key: keyof typeof lists, label: string) => (
    <label>
      {label} (une ligne chacun)
      <textarea
        rows={Math.min(8, lists[key].split("\n").length + 1)}
        value={lists[key]}
        onChange={(e) => setLists((l) => ({ ...l, [key]: e.target.value }))}
      />
    </label>
  );

  return (
    <>
      {c.error_message && (
        <p className="alert alert-warn" role="alert">
          {c.error_message} Vous pouvez aussi remplir la fiche à la main.
        </p>
      )}
      {!c.brief.video_needed && (
        <p className="alert alert-warn" role="note">
          Cette marque fournit des publications déjà prêtes : aucun montage n'est demandé.
        </p>
      )}
      {c.missing.length > 0 && (
        <p className="alert alert-warn" role="note">
          Il manque : {c.missing.join(" ")}
        </p>
      )}
      {(brief.payout || brief.deadline) && (
        <div className="card">
          {brief.payout && <p>💰 {brief.payout}</p>}
          {brief.deadline && <p>⏱ {brief.deadline}</p>}
        </div>
      )}

      <form
        className="card form form-wide"
        onSubmit={(e) => {
          e.preventDefault();
          submit(true);
        }}
      >
        <h2>1. Textes à publier</h2>
        <label>
          Nom de la campagne
          <input value={name} maxLength={200} required onChange={(e) => setName(e.target.value)} />
        </label>
        {text("product_name", "Nom exact du produit ou du jeu", 120)}
        {text("cta", "Appel à l'action", 150)}
        {text("mention", "Mention obligatoire dans la légende", 150)}
        {text("tiktok_first_line", "Première ligne sur TikTok", 100)}
        {text("youtube_first_line", "Première ligne sur YouTube Shorts", 100)}
        {text("instagram_first_line", "Première ligne sur Instagram", 100)}
        <label>
          Hashtags exigés
          <input value={tags} onChange={(e) => setTags(e.target.value)} />
        </label>
        {text("last_hashtag", "Dernier hashtag", 60, "Toujours placé en dernier, par exemple #ad.")}
        {text("youtube_link", "Lien à mettre dans la description YouTube", 1000)}
        <label>
          Langue des vidéos
          <select value={brief.language} onChange={(e) => set("language", e.target.value)}>
            {Object.entries(LANGUAGES).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </select>
        </label>

        <h2>2. Éléments de la marque</h2>
        <label className="checkbox">
          <input
            type="checkbox"
            checked={brief.logo_required}
            onChange={(e) => set("logo_required", e.target.checked)}
          />{" "}
          Le logo est obligatoire pendant toute la vidéo
        </label>
        <AssetField campaign={c} kind="logo" label="Image du logo" present={c.has_logo} />
        <label>
          Durée de l'écran de fin exigée (secondes, 0 si aucun)
          <input
            type="number"
            min={0}
            max={10}
            step={0.5}
            value={brief.end_card_seconds}
            onChange={(e) => set("end_card_seconds", Number(e.target.value))}
          />
        </label>
        <AssetField
          campaign={c}
          kind="end_card"
          label="Image de l'écran de fin (QR code)"
          present={c.has_end_card}
        />

        <h2>3. Consignes pour l'IA</h2>
        {text("goal", "Objectif", 600)}
        {text("audience", "Public", 300)}
        {list("facts", "Ce que le produit propose vraiment")}
        {list("forbidden", "À ne jamais montrer ni dire")}
        {list("hook_ideas", "Exemples d'accroches")}

        {c.links.length > 0 && (
          <fieldset>
            <legend>Liens réservés, à ne jamais publier</legend>
            {c.links.map((l) => (
              <label key={l.id} className="checkbox">
                <input
                  type="checkbox"
                  checked={secret.includes(l.id)}
                  onChange={() =>
                    setSecret((s) =>
                      s.includes(l.id) ? s.filter((x) => x !== l.id) : [...s, l.id],
                    )
                  }
                />{" "}
                {l.label} <span className="muted url">{l.url}</span>
              </label>
            ))}
          </fieldset>
        )}

        <h2>4. Règles du brief ({brief.rules.length})</h2>
        <p className="hint">Comparez avec la citation. Retirez une règle qui ne convient pas.</p>
        {KINDS.map(({ id, title }) => {
          const rules = brief.rules.filter((r) => r.kind === id);
          return (
            rules.length > 0 && (
              <section key={id}>
                <h3>{title}</h3>
                <ul className="plain rule-list">
                  {rules.map((r) => (
                    <RuleItem
                      key={`${r.page}-${r.text}`}
                      rule={r}
                      onRemove={() =>
                        set(
                          "rules",
                          brief.rules.filter((x) => x !== r),
                        )
                      }
                    />
                  ))}
                </ul>
              </section>
            )
          );
        })}

        {save.isError && (
          <p className="job-error" role="alert">
            {errorMessage(save.error)}
          </p>
        )}
        {save.isSuccess && (
          <p role="status">
            {save.data.status === "validated" ? (
              <>
                Fiche validée. <Link to="/rushes">Créer des shorts</Link>
              </>
            ) : (
              "Brouillon enregistré."
            )}
          </p>
        )}
        <div className="form-actions">
          <button type="button" className="btn btn-danger" onClick={() => setDeleting(true)}>
            Supprimer
          </button>
          <button
            type="button"
            className="btn"
            disabled={save.isPending}
            onClick={() => submit(false)}
          >
            Garder en brouillon
          </button>
          <button type="submit" className="btn btn-primary" disabled={save.isPending}>
            Valider la campagne
          </button>
        </div>
      </form>

      {deleting && (
        <ConfirmDialog
          title="Supprimer cette campagne ?"
          danger
          confirmLabel="Supprimer"
          pending={remove.isPending}
          onCancel={() => setDeleting(false)}
          onConfirm={() =>
            remove.mutate(c.id, { onSuccess: () => navigate("/campagnes", { replace: true }) })
          }
          message={
            <p>
              La fiche et ses images seront effacées. Vos shorts sont conservés. Déposer à nouveau
              le même PDF relancera une lecture payante.
            </p>
          }
        />
      )}
    </>
  );
}

type TextKey = {
  [K in keyof Brief]: Brief[K] extends string ? K : never;
}[keyof Brief];

function RuleItem({ rule, onRemove }: { rule: Rule; onRemove: () => void }) {
  return (
    <li>
      <div className="page-header">
        <span>{rule.text}</span>
        <button
          type="button"
          className="btn btn-small"
          onClick={onRemove}
          aria-label={`Retirer la règle : ${rule.text}`}
        >
          Retirer
        </button>
      </div>
      {rule.quote && (
        <p className="hint">
          « {rule.quote} »{rule.page > 0 && ` — page ${rule.page}`}
          {!rule.quote_found && <strong> ⚠ citation introuvable dans le PDF : à vérifier</strong>}
        </p>
      )}
    </li>
  );
}

function AssetField({
  campaign,
  kind,
  label,
  present,
}: {
  campaign: Campaign;
  kind: AssetKind;
  label: string;
  present: boolean;
}) {
  const upload = useUploadAsset(campaign.id);
  return (
    <div className="asset-field">
      <label>
        {label}
        <input
          type="file"
          accept="image/png,image/jpeg,image/webp"
          disabled={upload.isPending}
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) upload.mutate({ kind, file });
            e.target.value = "";
          }}
        />
      </label>
      {present && <img src={assetUrl(campaign, kind)} alt={`${label} enregistrée`} />}
      {upload.isError && <p className="job-error">{errorMessage(upload.error)}</p>}
    </div>
  );
}
