import {
  auditedFeatures,
  auditSnapshot,
  auditSourceUrl,
  sourceGrades,
  type AuditEvidence,
} from "./audit";
import styles from "./implementation-audit.module.css";

function EvidenceLinks({ evidence }: { evidence: readonly AuditEvidence[] }) {
  return (
    <ul className={styles.evidence} aria-label="Source evidence">
      {evidence.map(({ path, label }) => (
        <li key={path}>
          <a href={auditSourceUrl(path)}>{label}</a>
        </li>
      ))}
    </ul>
  );
}

export function ImplementationAudit() {
  return (
    <section
      id="implementation-audit"
      className={`product-container ${styles.audit}`}
      aria-labelledby="implementation-audit-title"
    >
      <header className={styles.heading}>
        <p className={styles.attribution}>
          <strong>
            Code audit conducted by Codex · GPT-6.1 Sol · High reasoning
          </strong>
        </p>
        <h2 id="implementation-audit-title">Feature-by-feature assessment</h2>
        <p className={styles.updated}>
          Top {auditedFeatures.length} features · Updated{" "}
          <time dateTime={auditSnapshot.date}>{auditSnapshot.displayDate}</time>
        </p>
        <p>
          Open any area for its implementation, safeguards, release limits and
          pinned source evidence. Source review; live behavior remains
          unverified.
        </p>
      </header>
      <div className={styles.featureList}>
        {auditedFeatures.map((feature) => (
          <details
            id={`audit-${feature.id}`}
            key={feature.id}
            className={styles.feature}
          >
            <summary>
              <span className={styles.featureName}>{feature.name}</span>
              <span className={styles.implementation}>
                {feature.implementation}
              </span>
              <span className={styles[feature.grade]}>
                {sourceGrades[feature.grade].label}
              </span>
            </summary>
            <div className={styles.detailBody}>
              <dl className={styles.featureDetails}>
                <div>
                  <dt>Implemented</dt>
                  <dd>{feature.implemented}</dd>
                </div>
                <div>
                  <dt>Code safeguards</dt>
                  <dd>{feature.safeguards}</dd>
                </div>
                <div>
                  <dt>Production limit</dt>
                  <dd>{feature.limitation}</dd>
                </div>
              </dl>
              <EvidenceLinks evidence={feature.evidence} />
            </div>
          </details>
        ))}
      </div>
    </section>
  );
}
