import type { ReactNode } from "react";
import { formatCount, formatPercent, type Lang } from "@/lib/lang";
import { reportCopy, type ReportCopy } from "@/lib/report-copy";
import { formatPrice, formatUtc, formatUsd, shortMint } from "./format";
import type { Report } from "./report-types";

/* ------------------------------------------------------------------ */
/* Primitives                                                          */
/* ------------------------------------------------------------------ */

/** Module status pill: colour is always paired with explicit text + glyph. */
function StatusPill({ status }: { status: string }) {
  const normalized = status.toLowerCase();
  if (normalized === "ok") {
    return (
      <span className="pill pill-ok">
        <span aria-hidden="true">✓</span> OK
      </span>
    );
  }
  // Anything that is not "ok" renders as UNKNOWN: never green, never "clear".
  return (
    <span className="pill pill-unknown">
      <span aria-hidden="true">!</span> UNKNOWN
    </span>
  );
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="row">
      <dt className="row-label">{label}</dt>
      <dd className="row-value">{children}</dd>
    </div>
  );
}

/** Explicit UNKNOWN placeholder: dashed, striped, labelled "not verified". */
function Unknown({ lang, note }: { lang: Lang; note?: string }) {
  return (
    <span className="unknown">
      <span className="unknown-tag">{reportCopy[lang].unknown.tag}</span>
      {note ? <span className="unknown-note">{note}</span> : null}
    </span>
  );
}

/**
 * Boolean on-chain state. null means the check did not run or was not
 * verified: it always renders UNKNOWN, never OK.
 */
function BooleanState({
  value,
  lang,
  copy,
}: {
  value: boolean | null;
  lang: Lang;
  copy: ReportCopy;
}) {
  if (value === null) {
    return <Unknown lang={lang} note={copy.unknown.authorityUnverified} />;
  }
  if (value) {
    return (
      <span className="state state-risk">
        <span aria-hidden="true">▲</span> {copy.state.present}
      </span>
    );
  }
  return (
    <span className="state state-ok">
      <span aria-hidden="true">✓</span> {copy.state.notPresent}
    </span>
  );
}

function LpState({ status, lang, copy }: { status: string; lang: Lang; copy: ReportCopy }) {
  const normalized = status.toLowerCase();
  if (normalized === "burned" || normalized === "locked") {
    return (
      <span className="state state-ok">
        <span aria-hidden="true">■</span> {status}
      </span>
    );
  }
  if (normalized === "unlocked") {
    return (
      <span className="state state-risk">
        <span aria-hidden="true">▲</span> {status}
      </span>
    );
  }
  return <Unknown lang={lang} />;
}

function formatUsdCell({ value, lang }: { value: string | null; lang: Lang }) {
  const formatted = formatUsd(value, lang);
  return formatted === null ? <Unknown lang={lang} /> : <span className="mono">{formatted}</span>;
}

function formatPriceCell({ value, lang }: { value: string | null; lang: Lang }) {
  const formatted = formatPrice(value, lang);
  return formatted === null ? <Unknown lang={lang} /> : <span className="mono">{formatted}</span>;
}

/* ------------------------------------------------------------------ */
/* Cards                                                               */
/* ------------------------------------------------------------------ */

function CardHeader({ id, title, status }: { id: string; title: string; status?: string }) {
  return (
    <header className="card-head">
      <h2 className="card-title" id={id}>
        {title}
      </h2>
      {status ? <StatusPill status={status} /> : null}
    </header>
  );
}

function PoolCard({ report, lang, copy }: { report: Report; lang: Lang; copy: ReportCopy }) {
  const pool = report.pool;
  return (
    <section className="card" aria-labelledby="card-pool">
      <CardHeader id="card-pool" title={copy.card.pool} status={report.modules.pool ?? "unknown"} />
      {pool ? (
        <dl className="card-body">
          <Row label={copy.row.address}>
            <span className="mono addr" title={pool.address}>
              {shortMint(pool.address)}
            </span>
          </Row>
          <Row label={copy.row.dex}>
            {pool.dex ?? <Unknown lang={lang} note={copy.unknown.dexNotReported} />}
          </Row>
          <Row label={copy.row.reserve}>{formatUsdCell({ value: pool.reserve_usd, lang })}</Row>
          <Row label={copy.row.price}>{formatPriceCell({ value: pool.price_usd, lang })}</Row>
          {typeof report.pool_count === "number" ? (
            <Row label={copy.row.poolsFound}>
              <span className="mono">{formatCount(report.pool_count, lang)}</span>
            </Row>
          ) : null}
        </dl>
      ) : (
        <div className="card-body">
          <div className="empty-state">
            <p className="empty-title">
              <span aria-hidden="true">!</span> {copy.empty.pool.title}
            </p>
            <p className="empty-note">{copy.empty.pool.note}</p>
          </div>
        </div>
      )}
    </section>
  );
}

function SecurityCard({ report, lang, copy }: { report: Report; lang: Lang; copy: ReportCopy }) {
  const sec = report.security;
  return (
    <section className="card" aria-labelledby="card-security">
      <CardHeader id="card-security" title={copy.card.security} status={report.modules.security ?? "unknown"} />
      {sec ? (
        <dl className="card-body">
          {report.meta?.chain_type === "EVM" ? (
            <>
              <Row label={copy.row.honeypot}>
                <BooleanState value={sec.is_honeypot ?? null} lang={lang} copy={copy} />
              </Row>
              <Row label={copy.row.buyTax}>
                {sec.buy_tax !== null && sec.buy_tax !== undefined ? (
                  <span className="mono">{formatPercent(String(Number(sec.buy_tax) * 100), lang)}</span>
                ) : (
                  <Unknown lang={lang} />
                )}
              </Row>
              <Row label={copy.row.sellTax}>
                {sec.sell_tax !== null && sec.sell_tax !== undefined ? (
                  <span className="mono">{formatPercent(String(Number(sec.sell_tax) * 100), lang)}</span>
                ) : (
                  <Unknown lang={lang} />
                )}
              </Row>
              <Row label={copy.row.mintable}>
                <BooleanState value={sec.is_mintable ?? null} lang={lang} copy={copy} />
              </Row>
              <Row label={copy.row.owner}>
                {sec.owner_address ? (
                  <span className="mono">{shortMint(sec.owner_address)}</span>
                ) : sec.owner_renounced ? (
                  <span className="state state-ok">
                    <span aria-hidden="true">✓</span> {copy.state.notPresent}
                  </span>
                ) : (
                  <Unknown lang={lang} />
                )}
              </Row>
              <Row label={copy.row.proxy}>
                <BooleanState value={sec.is_proxy ?? null} lang={lang} copy={copy} />
              </Row>
              <Row label={copy.row.transferPausable}>
                <BooleanState value={sec.transfer_pausable ?? null} lang={lang} copy={copy} />
              </Row>
              <Row label={copy.row.blacklisted}>
                <BooleanState value={sec.is_blacklisted ?? null} lang={lang} copy={copy} />
              </Row>
              <Row label={copy.row.cannotSellAll}>
                <BooleanState value={sec.cannot_sell_all ?? null} lang={lang} copy={copy} />
              </Row>
              <Row label={copy.row.slippageModifiable}>
                <BooleanState value={sec.slippage_modifiable ?? null} lang={lang} copy={copy} />
              </Row>
            </>
          ) : (
            <>
              <Row label={copy.row.mintAuthority}>
                <BooleanState value={sec.mint_authority_present} lang={lang} copy={copy} />
              </Row>
              <Row label={copy.row.freezeAuthority}>
                <BooleanState value={sec.freeze_authority_present} lang={lang} copy={copy} />
              </Row>
            </>
          )}
          <Row label={copy.row.lpStatus}>
            <LpState status={sec.lp_status} lang={lang} copy={copy} />
          </Row>
          <Row label={copy.row.lpLocked}>
            {sec.lp_pct_locked !== null ? (
              <span className="mono">{formatPercent(sec.lp_pct_locked, lang)}</span>
            ) : (
              <Unknown lang={lang} note={copy.unknown.lockPctUnavailable} />
            )}
          </Row>
        </dl>
      ) : (
        <div className="card-body">
          <div className="empty-state">
            <p className="empty-title">
              <span aria-hidden="true">!</span> {copy.empty.security.title}
            </p>
            <p className="empty-note">{copy.empty.security.note}</p>
          </div>
        </div>
      )}
    </section>
  );
}

function ModulesCard({ report, lang, copy }: { report: Report; lang: Lang; copy: ReportCopy }) {
  const entries = Object.entries(report.modules);
  const unknownCount = entries.filter(([, v]) => v.toLowerCase() !== "ok").length;
  return (
    <section className="card card-modules" aria-labelledby="card-modules">
      <CardHeader id="card-modules" title={copy.card.modules} />
      <div className="card-body">
        {entries.length === 0 ? (
          <Unknown lang={lang} note={copy.unknown.noModuleStatus} />
        ) : (
          <ul className="module-list">
            {entries.map(([name, status]) => (
              <li className="module-item" key={name}>
                <span className="module-name mono">{name}</span>
                <StatusPill status={status} />
              </li>
            ))}
          </ul>
        )}
        {unknownCount > 0 ? (
          <p className="module-foot">{copy.moduleFoot(unknownCount, entries.length)}</p>
        ) : null}
      </div>
    </section>
  );
}

const BAND_CLASS: Record<string, string> = {
  low: "band-low",
  moderate: "band-moderate",
  elevated: "band-elevated",
  critical: "band-critical",
  unknown: "band-unknown",
  partial: "band-unknown",
};

function bandLabel(band: string, copy: ReportCopy): string {
  switch (band) {
    case "low":
      return copy.risk.bandLow;
    case "moderate":
      return copy.risk.bandModerate;
    case "elevated":
      return copy.risk.bandElevated;
    case "critical":
      return copy.risk.bandCritical;
    case "partial":
      return copy.risk.bandPartial;
    default:
      return copy.risk.bandUnknown;
  }
}

/**
 * Risk Index card. A missing assessment, a null index, or an unknown band is
 * rendered as UNKNOWN; it is never silently dropped or shown as safe.
 */
function RiskCard({ report, lang, copy }: { report: Report; lang: Lang; copy: ReportCopy }) {
  const risk = report.risk;
  const rawIndex = risk?.risk_index ?? null;
  const parsedIndex = rawIndex === null ? null : Number(rawIndex);
  const index = parsedIndex !== null && Number.isFinite(parsedIndex) ? parsedIndex : null;
  const band = index === null ? "unknown" : (risk?.band ?? "unknown");
  const bandClass = BAND_CLASS[band] ?? "band-unknown";

  const parsedConfidence = risk ? Number(risk.confidence) : null;
  const confidencePct =
    parsedConfidence !== null && Number.isFinite(parsedConfidence)
      ? Math.round(parsedConfidence * 100)
      : null;
  const gradeLabel =
    risk?.confidence_grade === "high"
      ? copy.risk.confHigh
      : risk?.confidence_grade === "medium"
        ? copy.risk.confMedium
        : risk?.confidence_grade === "low"
          ? copy.risk.confLow
          : null;

  const components = risk?.components ?? [];
  const penalties = risk?.penalties ?? [];

  const scoredWeight = components.reduce((sum, c) => {
    const w = Number(c.weight);
    return sum + (c.score !== null && Number.isFinite(Number(c.score)) && Number.isFinite(w) ? w : 0);
  }, 0);
  const totalWeight = components.reduce((sum, c) => {
    const w = Number(c.weight);
    return sum + (Number.isFinite(w) ? w : 0);
  }, 0);
  const scoredPct = totalWeight > 0 ? Math.round((scoredWeight / totalWeight) * 100) : 0;
  const missingLabels = components
    .filter((c) => c.score === null || !Number.isFinite(Number(c.score)))
    .map((c) => copy.risk.componentLabels[c.name] ?? c.name);

  return (
    <section className={`card card-risk ${bandClass}`} aria-labelledby="card-risk-title" id="card-risk" tabIndex={-1}>
      <header className="card-head">
        <h2 className="card-title" id="card-risk-title">
          {copy.card.risk}
        </h2>
        <span className={`band-badge ${bandClass}`}>{bandLabel(band, copy)}</span>
      </header>
      <div className="card-body risk-body">
        <div className="risk-score">
          <p className="risk-index mono">
            {index === null ? (
              <Unknown lang={lang} />
            ) : risk?.partial && risk.index_min != null && risk.index_max != null ? (
              `${Number(risk.index_min).toFixed(1)}–${Number(risk.index_max).toFixed(1)}`
            ) : (
              index.toFixed(1)
            )}
          </p>
          <p className="risk-scale">
            {copy.risk.indexLabel}
            {risk?.partial ? ` · ${copy.risk.partialRange}` : ""}
          </p>
          {risk?.partial && missingLabels.length > 0 ? (
            <p className="risk-partial-note">
              {copy.risk.partialNote(scoredPct, missingLabels.join(", "))}
            </p>
          ) : null}
        </div>

        <dl className="risk-meta">
          <Row label={copy.risk.confidenceLabel}>
            {confidencePct === null ? (
              <Unknown lang={lang} note={risk ? undefined : copy.risk.notReturned} />
            ) : (
              <span className="mono">
                {confidencePct}%
                {gradeLabel ? ` · ${gradeLabel}` : ""}
              </span>
            )}
          </Row>
        </dl>

        {components.length > 0 ? (
          <div className="risk-block">
            <p className="risk-subtitle">{copy.risk.componentsTitle}</p>
            <ul className="risk-list">
              {components.map((component) => {
                const score = component.score === null ? null : Number(component.score);
                const weight = Number(component.weight);
                return (
                  <li className="risk-item" key={component.name}>
                    <span className="risk-item-name">
                      {copy.risk.componentLabels[component.name] ?? component.name}
                      {component.reason ? (
                        <span className="risk-item-reason">
                          {copy.risk.reasonLabels[component.reason] ?? component.reason}
                        </span>
                      ) : null}
                    </span>
                    {score === null || !Number.isFinite(score) ? (
                      <span className="risk-item-score risk-item-unknown mono">UNKNOWN</span>
                    ) : (
                      <span className="risk-item-score mono">{Math.round(score)}</span>
                    )}
                    <span className="risk-item-weight mono">
                      {Number.isFinite(weight) ? `${Math.round(weight * 100)}%` : "?"}
                    </span>
                  </li>
                );
              })}
            </ul>
          </div>
        ) : null}

        {risk ? (
          <div className="risk-block">
            <p className="risk-subtitle">{copy.risk.penaltiesTitle}</p>
            {penalties.length === 0 ? (
              <p className="risk-empty">{copy.risk.noPenalties}</p>
            ) : (
              <ul className="risk-penalties">
                {penalties.map((penalty) => {
                  const value = Number(penalty.penalty);
                  return (
                    <li className="risk-penalty" key={penalty.reason}>
                      <span>{copy.risk.penaltyLabels[penalty.reason] ?? penalty.reason}</span>
                      <span className="risk-penalty-value mono">
                        {Number.isFinite(value) ? `-${Math.round(value * 100)}` : "-?"}
                      </span>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        ) : (
          <p className="risk-empty risk-empty-missing">
            <Unknown lang={lang} note={copy.risk.notReturned} />
          </p>
        )}
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* Plain-language reading guide                                        */
/* ------------------------------------------------------------------ */

type Reading = { text: string; advice: string };

function poolReading(report: Report, copy: ReportCopy, lang: Lang): Reading {
  const pool = report.pool;
  if (!pool) return copy.reading.pool.noData;

  const where = pool.dex ? copy.reading.pool.withData.where(pool.dex) : copy.reading.pool.withData.whereNoDex;
  const reserve = formatUsd(pool.reserve_usd, lang);
  const price = formatPrice(pool.price_usd, lang);

  let figures: string;
  if (reserve && price) {
    figures = copy.reading.pool.withData.figuresBoth(reserve, price);
  } else if (reserve) {
    figures = copy.reading.pool.withData.figuresReserve(reserve);
  } else if (price) {
    figures = copy.reading.pool.withData.figuresPrice(price);
  } else {
    figures = copy.reading.pool.withData.figuresNone;
  }

  return {
    text: `${where}. ${figures} ${copy.reading.pool.withData.snapshot}`,
    advice: copy.reading.pool.advice,
  };
}

function securityReading(report: Report, copy: ReportCopy, lang: Lang): Reading {
  const sec = report.security;
  if (!sec) return copy.reading.security.noData;

  const mintState =
    sec.mint_authority_present === null
      ? "unknown"
      : sec.mint_authority_present
        ? "present"
        : "absent";
  const freezeState =
    sec.freeze_authority_present === null
      ? "unknown"
      : sec.freeze_authority_present
        ? "present"
        : "absent";

  const lpStatus = sec.lp_status.toLowerCase();
  const lpKind =
    lpStatus === "burned"
      ? "burned"
      : lpStatus === "locked"
        ? "locked"
        : lpStatus === "unlocked"
          ? "unlocked"
          : "unknown";

  return {
    text:
      `${copy.reading.security.withData.mint(mintState)} ` +
      `${copy.reading.security.withData.freeze(freezeState)} ` +
      `${copy.reading.security.withData.lp(lpKind, sec.lp_status)} ` +
      `${copy.reading.security.withData.lockPct(
        sec.lp_pct_locked === null ? null : formatPercent(sec.lp_pct_locked, lang),
      )} ` +
      copy.reading.security.withData.snapshot,
    advice: copy.reading.security.advice,
  };
}

function modulesReading(report: Report, copy: ReportCopy): Reading {
  const entries = Object.entries(report.modules);
  const total = entries.length;
  const ok = entries.filter(([, v]) => v.toLowerCase() === "ok").length;
  const unknown = total - ok;

  if (total === 0) return copy.reading.modules.none;
  if (unknown === 0) return copy.reading.modules.allOk(total);
  if (ok === 0) return copy.reading.modules.noneOk(total);
  return copy.reading.modules.mixed(ok, unknown, total);
}

function ReadingGuide({ report, lang, copy }: { report: Report; lang: Lang; copy: ReportCopy }) {
  const blocks: Array<{ title: string; reading: Reading }> = [
    { title: copy.card.pool, reading: poolReading(report, copy, lang) },
    { title: copy.card.security, reading: securityReading(report, copy, lang) },
    { title: copy.card.modules, reading: modulesReading(report, copy) },
  ];

  return (
    <section className="reading" aria-labelledby="reading-title">
      <div className="reading-head">
        <p className="reading-eyebrow">{copy.reading.eyebrow}</p>
        <h2 className="reading-title" id="reading-title">
          {copy.reading.title}
        </h2>
      </div>
      <div className="reading-grid">
        {blocks.map(({ title, reading }) => (
          <article className="reading-item" key={title}>
            <h3 className="reading-item-title">{title}</h3>
            <p className="reading-text">{reading.text}</p>
            <p className="reading-advice">
              <span className="advice-label">{copy.reading.whatToDo}</span>
              <span className="advice-text">{reading.advice}</span>
            </p>
          </article>
        ))}
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* Public surface                                                      */
/* ------------------------------------------------------------------ */

export function ReportCards({ report, lang }: { report: Report; lang: Lang }) {
  const copy = reportCopy[lang];
  const stamped = formatUtc(report.meta?.generated_at);
  const unknownModules = Object.entries(report.modules).filter(
    ([, v]) => v.toLowerCase() !== "ok",
  ).length;

  return (
    <div className="report report-live">
      <div className="report-meta">
        {unknownModules > 0 ? (
          <p className="partial-banner" role="status">
            <span aria-hidden="true">▲</span> {copy.meta.partial(unknownModules)}
          </p>
        ) : null}
        <div className="report-meta-row">
          <p className="snapshot mono">
            {stamped ? copy.meta.snapshot(stamped) : copy.meta.snapshotUnavailable}
            {report.meta?.depth ? ` · ${copy.meta.depth(report.meta.depth)}` : ""}
          </p>
        </div>
      </div>

      <div className="card-grid">
        <RiskCard report={report} lang={lang} copy={copy} />
        <PoolCard report={report} lang={lang} copy={copy} />
        <SecurityCard report={report} lang={lang} copy={copy} />
        <ModulesCard report={report} lang={lang} copy={copy} />
      </div>

      <ReadingGuide report={report} lang={lang} copy={copy} />
    </div>
  );
}

/** Per-card skeletons: shown while the report request is in flight. */
export function ReportSkeleton({ lang }: { lang: Lang }) {
  const copy = reportCopy[lang];
  const cards = [
    { id: "risk", title: copy.card.risk },
    { id: "pool", title: copy.card.pool },
    { id: "security", title: copy.card.security },
    { id: "modules", title: copy.card.modules },
  ];
  return (
    <div className="report" aria-hidden="true">
      <div className="card-grid">
        {cards.map(({ id, title }) => (
          <section
            className={`card skeleton${id === "modules" ? " card-modules" : ""}`}
            key={id}
          >
            <header className="card-head">
              <h2 className="card-title">{title}</h2>
              <span className="pill pill-ghost">…</span>
            </header>
            <div className="card-body">
              {[0, 1, 2, 3].map((i) => (
                <div className="sk-row" key={i}>
                  <span className="sk sk-label" />
                  <span className="sk sk-value" />
                </div>
              ))}
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
