import { useState } from "react";

import type { Compliance } from "./ComplianceView";

export interface MusicSuggestion {
  mood: string;
  genre: string;
  tempo: string;
  search_keywords: string[];
  why: string;
  note: string;
}

export interface Publication {
  generated_by_ai: boolean;
  tiktok: { caption: string };
  instagram?: { caption: string };
  disclosure?: string;
  compliance?: Compliance | null;
  youtube: { title: string; description: string };
  context: string;
  question: string;
  pinned_comment?: string;
  hashtags: string[];
  credits: string[];
  music_suggestion: MusicSuggestion | null;
  censored_words: number;
}

/** Bandeau : musique à ajouter soi-même à l'upload (jamais incrustée dans la vidéo). */
export function MusicBanner({ music }: { music: MusicSuggestion }) {
  return (
    <div className="alert music-banner" role="note" aria-label="Musique à ajouter à l'upload">
      <strong>🎵 Musique à ajouter à l'upload :</strong> {music.mood} · {music.genre} · tempo{" "}
      {music.tempo}. Rechercher : {music.search_keywords.map((k) => `« ${k} »`).join(", ")}.
      <span className="muted"> {music.why}</span>
      <p className="hint">{music.note}</p>
    </div>
  );
}

function CopyField({
  label,
  value,
  multiline,
}: {
  label: string;
  value: string;
  multiline?: boolean;
}) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="copy-field">
      <div className="page-header">
        <strong>{label}</strong>
        <button
          type="button"
          className="btn btn-small"
          onClick={() => {
            void navigator.clipboard?.writeText(value).then(() => {
              setCopied(true);
              setTimeout(() => setCopied(false), 1500);
            });
          }}
        >
          {copied ? "Copié ✓" : "Copier"}
        </button>
      </div>
      {multiline ? (
        <textarea
          readOnly
          value={value}
          rows={Math.min(10, value.split("\n").length + 1)}
          aria-label={label}
        />
      ) : (
        <input readOnly value={value} aria-label={label} />
      )}
    </div>
  );
}

type Platform = "tiktok" | "youtube" | "instagram";

const PLATFORMS: { id: Platform; label: string; disclosure: string }[] = [
  {
    id: "tiktok",
    label: "TikTok",
    disclosure: "Publication rémunérée : activez « Contenu de marque » avant de publier.",
  },
  {
    id: "youtube",
    label: "YouTube Shorts",
    disclosure: "Publication rémunérée : cochez la déclaration de promotion payée.",
  },
  {
    id: "instagram",
    label: "Instagram",
    disclosure: "Publication rémunérée : ajoutez le label de partenariat rémunéré.",
  },
];

function PlatformTexts({ pub, platform }: { pub: Publication; platform: Platform }) {
  if (platform === "youtube")
    return (
      <>
        <CopyField label="Titre" value={pub.youtube.title} />
        <CopyField label="Description" value={pub.youtube.description} multiline />
      </>
    );
  // Shorts créés avant l'ajout d'Instagram : la légende TikTok convient aussi.
  const texts = platform === "instagram" ? (pub.instagram ?? pub.tiktok) : pub.tiktok;
  return <CopyField label="Légende" value={texts.caption} multiline />;
}

/** Textes à copier, rangés par plateforme : un seul groupe visible à la fois. */
export function PublicationView({ pub }: { pub: Publication }) {
  const [platform, setPlatform] = useState<Platform>("tiktok");
  const current = PLATFORMS.find((p) => p.id === platform)!;
  return (
    <div className="publication">
      {!pub.generated_by_ai && (
        <p className="alert alert-warn" role="note">
          Textes minimaux construits sans IA : relisez-les avant de publier.
        </p>
      )}
      <div className="platform-tabs" role="tablist" aria-label="Plateforme">
        {PLATFORMS.map((p) => (
          <button
            key={p.id}
            type="button"
            role="tab"
            aria-selected={platform === p.id}
            className={platform === p.id ? "platform-tab active" : "platform-tab"}
            onClick={() => setPlatform(p.id)}
          >
            {p.label}
          </button>
        ))}
      </div>
      <section key={platform} className="platform-panel" role="tabpanel" aria-label={current.label}>
        <PlatformTexts pub={pub} platform={platform} />
        {pub.pinned_comment && (
          <CopyField label="Commentaire à épingler" value={pub.pinned_comment} />
        )}
        {pub.disclosure && <p className="alert alert-warn">{current.disclosure}</p>}
      </section>
      {(pub.credits.length > 0 || pub.censored_words > 0) && (
        <p className="hint">
          {pub.credits.length > 0 &&
            `Crédits déjà inclus dans les textes (${pub.credits.length}) : ne les retirez pas. `}
          {pub.censored_words > 0 && `${pub.censored_words} mot(s) grossier(s) masqué(s).`}
        </p>
      )}
    </div>
  );
}
