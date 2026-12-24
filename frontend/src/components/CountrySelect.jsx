import { useEffect, useMemo, useRef, useState } from "react";
import { Check, ChevronDown, Search, X } from "lucide-react";
import { MAX_COMPARE } from "../utils/constants.js";

export default function CountrySelect({ countries, selected, onChange, colorFor }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const rootRef = useRef(null);
  const inputRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    inputRef.current?.focus();
    const onDown = (e) => rootRef.current && !rootRef.current.contains(e.target) && setOpen(false);
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return countries;
    return countries.filter((c) => c.name.toLowerCase().includes(q) || c.code.toLowerCase().includes(q));
  }, [countries, query]);

  const byCode = useMemo(() => new Map(countries.map((c) => [c.code, c])), [countries]);
  const atLimit = selected.length >= MAX_COMPARE;

  const toggle = (code) => {
    if (selected.includes(code)) onChange(selected.filter((c) => c !== code));
    else if (!atLimit) onChange([...selected, code]);
  };

  return (
    <div ref={rootRef} className="relative">
      <div className="flex flex-wrap items-center gap-1.5">
        {selected.map((code) => (
          <span
            key={code}
            className="tabular inline-flex items-center gap-1.5 rounded-md border border-slate-600/60 bg-slate-900/60 py-0.5 pl-2 pr-1 text-xs text-slate-200"
          >
            <span className="h-2 w-2 rounded-full" style={{ background: colorFor(code) }} />
            {code}
            <button
              type="button"
              aria-label={`Remove ${byCode.get(code)?.name ?? code}`}
              onClick={() => toggle(code)}
              className="rounded p-0.5 text-slate-400 hover:bg-slate-700 hover:text-white"
            >
              <X className="h-3 w-3" />
            </button>
          </span>
        ))}
        <button
          type="button"
          className="btn"
          aria-haspopup="listbox"
          aria-expanded={open}
          onClick={() => setOpen((o) => !o)}
        >
          {selected.length ? "Edit countries" : "Select countries"}
          <ChevronDown className={`h-3.5 w-3.5 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden="true" />
        </button>
      </div>

      {open && (
        <div className="glass-strong absolute left-0 z-40 mt-2 w-[min(22rem,90vw)] rounded-xl p-2">
          <div className="relative mb-2">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" aria-hidden="true" />
            <input
              ref={inputRef}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search country or code"
              aria-label="Search countries"
              className="w-full rounded-lg border border-slate-700 bg-slate-900/80 py-2 pl-8 pr-3 text-xs text-slate-100 placeholder:text-slate-500"
            />
          </div>
          <ul role="listbox" aria-multiselectable="true" className="scroll-thin max-h-64 overflow-y-auto">
            {filtered.map((c) => {
              const checked = selected.includes(c.code);
              const disabled = !checked && atLimit;
              return (
                <li key={c.code} role="option" aria-selected={checked}>
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => toggle(c.code)}
                    className="flex w-full items-center justify-between gap-3 rounded-md px-2.5 py-1.5 text-left text-xs text-slate-200 hover:bg-slate-700/50 disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    <span className="truncate">{c.name}</span>
                    <span className="flex items-center gap-2">
                      <span className="tabular text-slate-500">{c.code}</span>
                      {checked && <Check className="h-3.5 w-3.5 text-accent-cyan" aria-hidden="true" />}
                    </span>
                  </button>
                </li>
              );
            })}
            {!filtered.length && <li className="px-3 py-4 text-center text-xs text-slate-500">No countries match “{query}”.</li>}
          </ul>
          <p className="mt-2 border-t border-slate-700/50 px-2 pt-2 text-xs text-slate-500">
            {selected.length}/{MAX_COMPARE} selected{atLimit ? " — remove one to add another" : ""}
          </p>
        </div>
      )}
    </div>
  );
}
