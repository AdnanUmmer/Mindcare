"use client";

/** A group of checkboxes for picking several values (languages, specialties). */
export function ChoiceList({
  legend,
  hint,
  options,
  value,
  onChange,
  errors,
  disabled,
}: {
  legend: string;
  hint?: string;
  options: { value: string; label: string }[];
  value: string[];
  onChange: (next: string[]) => void;
  errors?: string[];
  disabled?: boolean;
}) {
  function toggle(v: string, on: boolean) {
    onChange(on ? [...value, v] : value.filter((x) => x !== v));
  }
  return (
    <fieldset className="space-y-2" disabled={disabled}>
      <legend className="text-sm font-semibold text-navy-800">{legend}</legend>
      {hint && <p className="text-sm text-navy-600">{hint}</p>}
      {options.length === 0 ? (
        <p className="text-sm text-navy-600">None available yet.</p>
      ) : (
        <div className="flex flex-wrap gap-2">
          {options.map((o) => {
            const checked = value.includes(o.value);
            return (
              <label
                key={o.value}
                className={`cursor-pointer rounded-full border px-4 py-1.5 text-sm has-[:focus-visible]:outline has-[:focus-visible]:outline-3 has-[:focus-visible]:outline-teal-700 ${
                  checked
                    ? "border-teal-700 bg-teal-100 font-semibold text-navy-900"
                    : "border-line bg-white text-navy-800"
                }`}
              >
                <input
                  type="checkbox"
                  className="sr-only"
                  checked={checked}
                  onChange={(e) => toggle(o.value, e.target.checked)}
                />
                {o.label}
              </label>
            );
          })}
        </div>
      )}
      {errors?.length ? <p className="text-sm text-error-700">{errors.join(" ")}</p> : null}
    </fieldset>
  );
}
