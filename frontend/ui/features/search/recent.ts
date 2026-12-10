// Recent searches, kept only in this browser on this computer.
const RECENT_KEY = "nexusai.recentSearches";
const MOST_RECENT = 5;

export function recentSearches(): string[] {
  try {
    return JSON.parse(localStorage.getItem(RECENT_KEY) ?? "[]");
  } catch {
    return [];
  }
}

function keep(items: readonly string[]) {
  try {
    localStorage.setItem(RECENT_KEY, JSON.stringify(items.slice(0, MOST_RECENT)));
  } catch {
    // A blocked store only means no recent searches.
  }
}

export const rememberSearch = (text: string) => keep([text, ...recentSearches().filter((item) => item !== text)]);
export const forgetSearch = (text: string) => keep(recentSearches().filter((item) => item !== text));
export const clearSearches = () => keep([]);
