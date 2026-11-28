import {
  auditedFeatures,
  auditFindings,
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
  const strong = auditedFeatures.filter(
    (feature) => feature.grade === "strong",
  ).length;
  const partial = auditedFeatures.filter(
    (feature) => feature.grade === "partial",
  ).length;
  const absent = auditedFeatures.filter(
    (feature) => feature.grade === "absent",
  ).length;
  const substantial = auditedFeatures.filter(
    (feature) => feature.implementation === "Substantial",
  ).length;
  const percentage = (count: number) =>
    `${((count / auditedFeatures.length) * 100).toFixed(1)}%`;

  return (
    <section
      id="implementation-audit"
      className={`product-container ${styles.audit}`}
      aria-labelledby="implementation-audit-title"
    >
      <header className={styles.heading}>
        <div>
          <p className={styles.eyebrow}>
            IMPLEMENTATION &amp; PRODUCTION READINESS
          </p>
          <h2 id="implementation-audit-title">What the code actually delivers.</h2>
          <p className={styles.lead}>
            Substantial implementation. Production readiness is not established.
            A strict source audit separates implemented features, visible
            safeguards and the work still required for launch.
          </p>
        </div>
        <p className={styles.snapshot}>
          <time dateTime={auditSnapshot.date}>{auditSnapshot.displayDate}</time>
          <span>
            Source snapshot{" "}
            <a href={`${auditSnapshot.repository}/tree/${auditSnapshot.revision}`}>
              {auditSnapshot.revision.slice(0, 7)}
            </a>
          </span>
          <strong>Static review · runtime unverified</strong>
        </p>
      </header>

      <dl className={styles.metrics}>
        <div>
          <dt>Feature areas assessed</dt>
          <dd>{auditedFeatures.length}</dd>
        </div>
        <div>
          <dt>Substantial implementation</dt>
          <dd>
            {percentage(substantial)}
            <small>
              {substantial} of {auditedFeatures.length} areas
            </small>
          </dd>
        </div>
        <div>
          <dt>Strong source safeguards</dt>
          <dd>
            {percentage(strong)}
            <small>
              {strong} of {auditedFeatures.length} areas
            </small>
          </dd>
        </div>
        <div>
          <dt>Partial / absent safeguards</dt>
          <dd>
            {percentage(partial + absent)}
            <small>
              {partial + absent} of {auditedFeatures.length} areas ({partial}{" "}
              partial, {absent} absent)
            </small>
          </dd>
        </div>
      </dl>
      <p className={styles.inventory}>
        <span>
          <strong>{auditSnapshot.sourceFiles}</strong> source files
        </span>
        <span>
          <strong>{auditSnapshot.testFiles}</strong> test files
        </span>
        <span>
          <strong>{auditSnapshot.migrations}</strong> migrations
        </span>
        <span>
          <strong>{auditFindings.length}</strong> audit findings
        </span>
      </p>
      <p className={styles.metricNote}>
        Percentages show the share of assessed feature areas at the audited
        snapshot. They do not measure test coverage or production readiness.
      </p>

      <div className={styles.sectionHeading}>
        <p>
          Confirmed code behavior, explicit scope limits and missing evidence are
          labeled separately.
        </p>
      </div>
      <div className={styles.findings}>
        {auditFindings.map((finding) => (
          <details
            key={finding.id}
            className={styles.finding}
            open={finding.id === "AUD-02"}
          >
            <summary>
              <span className={styles.findingMeta}>
                <span
                  className={
                    finding.priority === "High" ? styles.high : styles.medium
                  }
                >
                  {finding.priority}
                </span>
                {finding.id} · {finding.kind}
              </span>
              <span className={styles.findingTitle}>{finding.title}</span>
            </summary>
            <div className={styles.detailBody}>
              <p>{finding.detail}</p>
              <p>
                <strong>Required next step:</strong> {finding.action}
              </p>
              <EvidenceLinks evidence={finding.evidence} />
            </div>
          </details>
        ))}
      </div>

      <div className={styles.sectionHeading}>
        <h3>Feature-by-feature assessment</h3>
        <p>
          Open any area for its implementation, safeguards, release limits and
          pinned source evidence.
        </p>
      </div>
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

      <details className={styles.method}>
        <summary>How to read this audit</summary>
        <div className={styles.detailBody}>
          <p>
            This is a dated, risk-based source review of routes, services,
            identity and provider boundaries, database models/migrations, client
            flows, regression specifications and release configuration. It is
            not a line-by-line certification of the repository or a penetration
            test. Later changes require a new assessment.
          </p>
          <dl className={styles.featureDetails}>
            {Object.entries(sourceGrades).map(([grade, value]) => (
              <div key={grade}>
                <dt>{value.label}</dt>
                <dd>{value.explanation}</dd>
              </div>
            ))}
          </dl>
          <p>
            Baseline inventory: {auditSnapshot.sourceFiles} Python/TypeScript
            implementation files, {auditSnapshot.testFiles} test files and{" "}
            {auditSnapshot.migrations} migration files. These counts describe
            source scope, not test coverage, passed tests or the fraction of code
            suitable for production. “Substantial” means a meaningful business
            flow exists in source; “Partial” means the stated area is incomplete.
          </p>
          <p>
            No tests, builds, linters, type checks, migrations, services, provider
            calls, dependency vulnerability scans or live deployment checks ran
            for this audit. Historical verification notes were treated as
            historical evidence. All current runtime, security, visual and
            operational acceptance remains unverified.
          </p>
        </div>
      </details>
    </section>
  );
}
