import { useMusic } from "../../services/musicApi";

interface Props {
  value: string;
  onChange: (value: string) => void;
  /** Ajoute « ne rien changer » (short existant). */
  keep?: boolean;
}

/** Morceaux dont la licence est renseignée et confirmée. */
export function MusicSelect({ value, onChange, keep }: Props) {
  const music = useMusic();
  const usable = music.data?.filter((t) => t.usable) ?? [];
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)}>
      {keep && <option value="">Ne pas changer</option>}
      <option value="auto">Automatique (morceaux autorisés : {usable.length})</option>
      <option value="none">Sans musique (à ajouter sur la plateforme)</option>
      {usable.map((t) => (
        <option key={t.id} value={t.id}>
          {t.title ?? t.file_name}
          {t.artist ? ` — ${t.artist}` : ""}
        </option>
      ))}
    </select>
  );
}
