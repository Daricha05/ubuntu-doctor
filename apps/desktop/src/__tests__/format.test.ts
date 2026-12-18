import { formatBytes, formatValue } from "../services/format";
import { dictionaries } from "../i18n";

describe("format", () => {
  it("formate les octets", () => {
    expect(formatBytes(0)).toBe("0 o");
    expect(formatBytes(1536, "en")).toBe("1.5 KB");
    expect(formatBytes(undefined)).toBe("—");
  });
  it("affiche les unités et les valeurs absentes", () => {
    expect(formatValue(96, "degC", "en")).toBe("96 °C");
    expect(formatValue(null, "%")).toBe("—");
    expect(formatValue(true, "boolean", "fr")).toBe("oui");
    expect(formatValue(3, "count", "en")).toBe("3");
  });
});

describe("i18n", () => {
  it("fr et en ont exactement les mêmes clés", () => {
    expect(Object.keys(dictionaries.en).sort()).toEqual(Object.keys(dictionaries.fr).sort());
  });
});
