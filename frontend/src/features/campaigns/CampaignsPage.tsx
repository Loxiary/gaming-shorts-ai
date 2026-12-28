import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { STATUS } from "./status";
import { EmptyState, ErrorBox, Loading } from "../../components/Feedback";
import { formatUsd } from "../../services/analysisApi";
import { errorMessage } from "../../services/api";
import { useCampaigns, useCreateCampaign, useUploadBrief } from "../../services/campaignApi";

export function CampaignsPage() {
  const campaigns = useCampaigns();
  const upload = useUploadBrief();
  const create = useCreateCampaign();
  const navigate = useNavigate();
  const [over, setOver] = useState(false);
  const [name, setName] = useState("");
  const error = upload.error ?? create.error;

  const send = (file: File | undefined) => {
    if (file) upload.mutate(file, { onSuccess: (c) => navigate(`/campagnes/${c.id}`) });
  };

  return (
    <section>
      <h1>Campagnes</h1>
      <p className="muted">
        Déposez le brief d'une marque : l'IA en tire les règles, vous les relisez et vous validez.
        Elles s'appliquent ensuite à chaque short.
      </p>

      <div
        className={over ? "card drop-zone over" : "card drop-zone"}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          send(e.dataTransfer.files[0]);
        }}
      >
        <label>
          <strong>Brief de la marque (PDF)</strong>
          <input
            type="file"
            accept="application/pdf,.pdf"
            disabled={upload.isPending}
            onChange={(e) => {
              send(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
        </label>
        <p className="hint">
          Environ 0,04 $ par brief, une seule fois : un PDF déjà lu n'est jamais payé de nouveau. Le
          texte est envoyé à l'IA, mais pas les adresses des liens.
        </p>
        {error && (
          <p className="job-error" role="alert">
            {errorMessage(error)}
          </p>
        )}
      </div>

      <form
        className="hook-form"
        onSubmit={(e) => {
          e.preventDefault();
          create.mutate(name.trim(), { onSuccess: (c) => navigate(`/campagnes/${c.id}`) });
        }}
      >
        <label>
          Pas de PDF ? Nom de la campagne
          <input value={name} maxLength={200} onChange={(e) => setName(e.target.value)} />
        </label>
        <button type="submit" className="btn" disabled={!name.trim() || create.isPending}>
          Créer une fiche vide
        </button>
      </form>

      <h2>Vos campagnes</h2>
      {campaigns.isPending && <Loading />}
      {campaigns.isError && <ErrorBox error={campaigns.error} />}
      {campaigns.data?.length === 0 && <EmptyState>Aucune campagne pour l'instant.</EmptyState>}
      <ul className="plain campaign-list">
        {campaigns.data?.map((c) => (
          <li key={c.id} className="card">
            <div className="page-header">
              <Link to={`/campagnes/${c.id}`}>
                <strong>{c.name}</strong>
              </Link>
              <span className={STATUS[c.status].className}>{STATUS[c.status].label}</span>
            </div>
            {c.brief.payout && <p>{c.brief.payout}</p>}
            {c.missing.length > 0 && <p className="hint">Il manque : {c.missing.join(" ")}</p>}
            {c.error_message && <p className="job-error">{c.error_message}</p>}
            <p className="hint">
              {c.brief.rules.length} règle(s) · lecture : {formatUsd(c.cost_usd)}
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}
