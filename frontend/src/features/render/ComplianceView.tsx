export interface ComplianceItem {
  text: string;
  kind: "required" | "recommended" | "rejection";
  quote: string;
  page: number;
  status: "ok" | "fixed" | "failed" | "todo" | "review" | "unverifiable" | "refused";
  detail: string;
}

export interface Compliance {
  campaign: string;
  items: ComplianceItem[];
}

const GROUPS: { title: string; statuses: ComplianceItem["status"][]; icon: string }[] = [
  { title: "Non respecté", statuses: ["failed"], icon: "✗" },
  { title: "À faire par vous", statuses: ["todo"], icon: "☐" },
  { title: "À vérifier en regardant la vidéo", statuses: ["review"], icon: "👁" },
  { title: "Demandé, mais non exécuté par l'outil", statuses: ["refused"], icon: "⛔" },
  { title: "Dépend des résultats", statuses: ["unverifiable"], icon: "…" },
  { title: "Respecté", statuses: ["fixed", "ok"], icon: "✓" },
];

/** Liste de contrôle du short face au brief. Elle informe : elle ne bloque jamais l'export. */
export function ComplianceView({ compliance }: { compliance: Compliance }) {
  const failed = compliance.items.filter((i) => i.status === "failed").length;
  return (
    <div className="compliance">
      <p className={failed ? "alert alert-warn" : "hint"} role="note">
        Campagne « {compliance.campaign} » :{" "}
        {failed
          ? `${failed} règle(s) non respectée(s). Vous pouvez exporter quand même.`
          : "aucune règle vérifiable n'est enfreinte. Le reste dépend de vous."}
      </p>
      {GROUPS.map((group) => {
        const items = compliance.items.filter((i) => group.statuses.includes(i.status));
        if (items.length === 0) return null;
        return (
          <section key={group.title}>
            <h4>
              {group.title} ({items.length})
            </h4>
            <ul className="plain">
              {items.map((item, i) => (
                <li key={`${item.text}-${i}`}>
                  <span aria-hidden="true">{group.icon}</span> {item.text}{" "}
                  <span className="muted">— {item.detail}</span>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
