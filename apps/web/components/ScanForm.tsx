import type { FormEvent } from "react";
import type { Lang } from "@/lib/lang";
import { pageCopy } from "@/lib/i18n";

type Props = {
  value: string;
  onChange: (value: string) => void;
  onSubmit: (event: FormEvent) => void;
  loading: boolean;
  lang: Lang;
};

export function ScanForm({ value, onChange, onSubmit, loading, lang }: Props) {
  const copy = pageCopy[lang].form;
  const empty = value.trim() === "";
  // aria-disabled instead of disabled: the button keeps focus while scanning
  // and while the input is empty (double activation is guarded upstream).
  const blocked = loading || empty;

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    if (blocked) {
      event.preventDefault();
      return;
    }
    onSubmit(event);
  }

  return (
    <form className="scan" onSubmit={handleSubmit} noValidate>
      <label className="scan-label" htmlFor="mint">
        {copy.label}
      </label>
      <div className="scan-row">
        <input
          id="mint"
          className="input"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          placeholder={copy.placeholder}
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
          readOnly={loading}
          aria-describedby={empty ? "mint-hint mint-empty-hint" : "mint-hint"}
        />
        <button
          className="shiny-btn"
          type="submit"
          aria-disabled={blocked}
        >
          <span className="shiny-inner">{loading ? copy.submitting : copy.submit}</span>
        </button>
      </div>
      {empty ? (
        <p className="scan-empty-hint" id="mint-empty-hint">
          {copy.emptyHint}
        </p>
      ) : null}
      <p className="scan-hint" id="mint-hint">
        {copy.hint}
      </p>
    </form>
  );
}
