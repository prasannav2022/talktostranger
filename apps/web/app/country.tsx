import { memo } from "react";

const names = new Intl.DisplayNames(["en"], {
  type: "region",
  fallback: "none",
});
export const countryName = (code?: string) =>
  code ? names.of(code) || "Unknown region" : "Not set";

export const CountryOptions = memo(function CountryOptions({
  countries,
}: {
  countries: string[];
}) {
  return countries
    .map((code) => ({ code, name: countryName(code) }))
    .sort((a, b) => a.name.localeCompare(b.name, "en"))
    .map(({ code, name }) => (
      <option key={code} value={code}>
        {name}
      </option>
    ));
});
