import { Link } from "react-router";

import { useCampaigns } from "../../services/campaignApi";

interface Props {
  value: string | null;
  onChange: (value: string | null) => void;
}

/** Campagne validée à appliquer aux shorts : ses règles remplacent la saisie manuelle. */
export function CampaignSelect({ value, onChange }: Props) {
  const campaigns = useCampaigns();
  const usable = campaigns.data?.filter((c) => c.status === "validated") ?? [];
  const chosen = usable.find((c) => c.id === value);
  const gone = Boolean(value && campaigns.data && !chosen);
  return (
    <>
      <label>
        Campagne à respecter
        <select value={value ?? ""} onChange={(e) => onChange(e.target.value || null)}>
          <option value="">Aucune : je saisis les règles moi-même</option>
          {gone && <option value={value!}>Campagne à valider ou supprimée</option>}
          {usable.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
      </label>
      {gone && (
        <p className="job-error" role="alert">
          Cette campagne n'est plus validée : choisissez-en une autre ou validez-la à nouveau.
        </p>
      )}
      {chosen ? (
        <p className="hint">
          Nom, mentions, appel à l'action, hashtags et langue viennent de la{" "}
          <Link to={`/campagnes/${chosen.id}`}>fiche de la campagne</Link>.
        </p>
      ) : (
        <p className="hint">
          Déposez le PDF d'une marque dans la <Link to="/campagnes">page Campagnes</Link> pour ne
          plus rien recopier.
        </p>
      )}
      {chosen && chosen.missing.length > 0 && (
        <p className="alert alert-warn" role="note">
          Il manque encore : {chosen.missing.join(" ")}
        </p>
      )}
      {chosen && !chosen.brief.video_needed && (
        <p className="alert alert-warn" role="note">
          Cette marque fournit des publications déjà prêtes : aucun montage n'est demandé.
        </p>
      )}
    </>
  );
}
