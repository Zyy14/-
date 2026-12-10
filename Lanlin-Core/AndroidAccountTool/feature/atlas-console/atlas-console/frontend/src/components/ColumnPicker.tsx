import { Check, RotateCcw, Search, SlidersHorizontal, X } from "lucide-react";
import { useRef, useState } from "react";
import { useOutsideClick } from "../hooks/useOutsideClick";
import type { ModuleMeta } from "../types";

interface ColumnPickerProps {
  meta: ModuleMeta;
  selected: string[];
  onChange: (columns: string[]) => void;
}

export function ColumnPicker({ meta, selected, onChange }: ColumnPickerProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const rootRef = useRef<HTMLDivElement>(null);
  useOutsideClick(rootRef, () => setOpen(false), open);

  const toggle = (name: string) => {
    if (selected.includes(name)) {
      if (selected.length === 1) return;
      onChange(selected.filter((field) => field !== name));
    } else {
      onChange([...selected, name]);
    }
  };

  return (
    <div className="column-picker" ref={rootRef}>
      <button
        type="button"
        className={`ghost-button column-picker__trigger${open ? " is-open" : ""}`}
        onClick={() => setOpen((previous) => !previous)}
        aria-expanded={open}
        aria-haspopup="dialog"
      >
        <SlidersHorizontal size={15} strokeWidth={1.8} />
        字段
        <span className="column-picker__badge">
          {selected.length}/{meta.fields.length}
        </span>
      </button>

      {open ? (
        <div className="column-popover" role="dialog" aria-label="自定义表格字段">
          <div className="column-popover__head">
            <div>
              <strong>显示字段</strong>
              <span>选择需要在表格中展示的列</span>
            </div>
            <button
              type="button"
              className="mini-icon-button"
              onClick={() => setOpen(false)}
              aria-label="关闭字段设置"
            >
              <X size={15} />
            </button>
          </div>

          <div className="column-popover__search">
            <Search size={14} strokeWidth={1.8} />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="搜索字段"
              aria-label="搜索字段"
            />
          </div>

          <div className="column-popover__list">
            {meta.field_groups.map((group) => {
              const groupFields = meta.fields.filter(
                (field) =>
                  field.group === group &&
                  (!query.trim() ||
                    `${field.label} ${field.name}`
                      .toLocaleLowerCase()
                      .includes(query.trim().toLocaleLowerCase())),
              );
              if (!groupFields.length) return null;
              return (
                <div className="column-group" key={group}>
                  <span className="column-group__label">{group}</span>
                  {groupFields.map((field) => {
                    const checked = selected.includes(field.name);
                    return (
                      <button
                        type="button"
                        key={field.name}
                        className={`column-option${checked ? " is-checked" : ""}`}
                        onClick={() => toggle(field.name)}
                        aria-pressed={checked}
                      >
                        <span className="column-option__check" aria-hidden="true">
                          {checked ? <Check size={12} strokeWidth={2.3} /> : null}
                        </span>
                        <span className="column-option__label">{field.label}</span>
                        <span className="column-option__type">{field.type}</span>
                      </button>
                    );
                  })}
                </div>
              );
            })}
          </div>

          <div className="column-popover__footer">
            <button
              type="button"
              className="text-button"
              onClick={() => onChange(meta.default_columns)}
            >
              <RotateCcw size={13} />
              恢复默认
            </button>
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
