/** The model sent with Make default (2026-12-05). ChatGPT keeps its own choice on the backend, so
 *  none is sent for it: the app status's model is the current default's, and with Claude as the
 *  default it was Claude's ("haiku"), which ChatGPT refused. The provider that already is the
 *  default keeps its model; another starts on its first (its best). */
export function modelForDefault(provider: string, models: readonly { id: string }[], current: string | null): string | null {
  if (provider === "chatgpt") return null;
  const plain = (ref: string) => {
    const [, ...rest] = ref.split("/");
    return rest.length ? rest.join("/") : null;
  };
  if (current && current.split("/")[0] === provider) return plain(current);
  const first = models[0];
  return first ? plain(first.id) : null;
}
