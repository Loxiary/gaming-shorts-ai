import { useState } from "react";

import { MusicSelect } from "./MusicSelect";
import { errorMessage } from "../../services/api";
import { useChangeHook } from "../../services/rushApi";

/** Change la phrase ou la musique d'un short « accroche simple » : même montage, sans nouvel appel à l'IA. */
export function HookTextForm({ renderId, text }: { renderId: string; text: string }) {
  const [value, setValue] = useState(text);
  const [music, setMusic] = useState("");
  const change = useChangeHook();
  const clean = value.trim();
  return (
    <form
      className="hook-form"
      onSubmit={(e) => {
        e.preventDefault();
        change.mutate({ renderId, text: clean, music: music || null });
      }}
    >
      <label>
        Texte à l'écran
        <input value={value} maxLength={60} onChange={(e) => setValue(e.target.value)} />
      </label>
      <label>
        Musique
        <MusicSelect value={music} onChange={setMusic} keep />
      </label>
      <button
        type="submit"
        className="btn btn-small"
        disabled={change.isPending || !clean || (clean === text && !music)}
      >
        Refaire le short
      </button>
      {change.isSuccess && <span className="hint">Nouvelle version ajoutée à la file.</span>}
      {change.isError && <span className="job-error">{errorMessage(change.error)}</span>}
    </form>
  );
}
