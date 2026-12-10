import { Check, ChevronDown, Search, X } from "lucide-react";
import { useId, useRef, useState } from "react";
import { useOutsideClick } from "../hooks/useOutsideClick";
import type { FilterOption } from "../types";

interface MultiSelectFilterProps {
  label: string;
  options: FilterOption[];
  selected: string[];
  onChange: (values: string[]) => void;
  allLabel?: string;
  onOpen?: () => void;
  loading?: boolean;
  showLabel?: boolean;
}

export function MultiSelectFilter({
  label,
  options,
  selected,
  onChange,
  allLabel = "全部",
  onOpen,
  loading = false,
  showLabel = true,
}: MultiSelectFilterProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const rootRef = useRef<HTMLDivElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const listId = useId();

  useOutsideClick(rootRef, () => setOpen(false), open);

  const selectedLabels = selected
    .map(
      (value) =>
        options.find((option) => option.value === value)?.label ??
        (value === "__empty__" ? "未填写" : value),
    )
    .filter(Boolean);
  const summary =
    selectedLabels.length === 0
      ? allLabel
      : selectedLabels.length <= 2
        ? selectedLabels.join("、")
        : `已选 ${selectedLabels.length} 项`;

  const visibleOptions = query.trim()
    ? options.filter((option) =>
        `${option.label} ${option.value}`
          .toLocaleLowerCase()
          .includes(query.trim().toLocaleLowerCase()),
      )
    : options;

  const toggle = (value: string) => {
    if (selected.includes(value)) {
      onChange(selected.filter((item) => item !== value));
    } else {
      onChange([...selected, value]);
    }
  };

  return (
    <div className="filter-select" ref={rootRef}>
      <button
        type="button"
        className={`filter-trigger${open ? " is-open" : ""}${
          selected.length > 0 ? " is-active" : ""
        }`}
        aria-expanded={open}
        aria-controls={listId}
        aria-haspopup="dialog"
        onClick={() => {
          const next = !open;
          if (next) onOpen?.();
          setOpen(next);
          window.setTimeout(() => searchRef.current?.focus(), 40);
        }}
      >
        {showLabel ? (
          <>
            <span className="filter-trigger__label">{label}</span>
            <span className="filter-trigger__divider" />
          </>
        ) : null}
        <span className="filter-trigger__value">{summary}</span>
        {selected.length > 0 ? (
          <span className="filter-trigger__count">{selected.length}</span>
        ) : null}
        <ChevronDown
          size={14}
          strokeWidth={1.8}
          className={`filter-trigger__chevron${open ? " is-open" : ""}`}
        />
      </button>

      {open ? (
        <div className="filter-popover" id={listId} role="dialog" aria-label={`${label}筛选`}>
          {options.length > 8 ? (
            <div className="filter-popover__search">
              <Search size={14} strokeWidth={1.8} />
              <input
                ref={searchRef}
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="搜索选项"
                aria-label={`搜索${label}选项`}
              />
              {query ? (
                <button
                  type="button"
                  className="mini-icon-button"
                  onClick={() => setQuery("")}
                  aria-label="清空搜索"
                >
                  <X size={12} />
                </button>
              ) : null}
            </div>
          ) : null}

          <div className="filter-popover__list" role="listbox" aria-multiselectable="true">
            {loading ? (
              <div className="filter-popover__empty">
                <span className="inline-loader" />
                正在加载选项…
              </div>
            ) : visibleOptions.length > 0 ? (
              visibleOptions.map((option) => {
                const isSelected = selected.includes(option.value);
                return (
                  <button
                    key={option.value}
                    type="button"
                    role="option"
                    aria-selected={isSelected}
                    className={`filter-option${isSelected ? " is-selected" : ""}`}
                    onClick={() => toggle(option.value)}
                  >
                    <span className="filter-option__check" aria-hidden="true">
                      {isSelected ? <Check size={12} strokeWidth={2.4} /> : null}
                    </span>
                    <span className="filter-option__label">{option.label}</span>
                    <span className="filter-option__count">{option.count}</span>
                  </button>
                );
              })
            ) : (
              <div className="filter-popover__empty">没有匹配的选项</div>
            )}
          </div>

          <div className="filter-popover__footer">
            <div className="filter-popover__footer-actions">
              <button
                type="button"
                className="text-button"
                onClick={() => onChange([])}
                disabled={selected.length === 0}
              >
                清除选择
              </button>
              {visibleOptions.length > 0 ? (
                <button
                  type="button"
                  className="text-button"
                  onClick={() =>
                    onChange(
                      Array.from(
                        new Set([
                          ...selected,
                          ...visibleOptions.map((option) => option.value),
                        ]),
                      ),
                    )
                  }
                >
                  全选当前
                </button>
              ) : null}
            </div>
            <button
              type="button"
              className="text-button text-button--strong"
              onClick={() => setOpen(false)}
            >
              完成
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
