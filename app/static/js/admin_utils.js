/** Shared helpers for local Admin curation pages. */

export async function postJson(url, body, fallbackError = "Request failed") {
  const opts = { method: "POST" };
  if (body !== undefined) {
    opts.headers = { "Content-Type": "application/json" };
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || fallbackError);
  return data;
}

export function lichessEditorUrl(fen) {
  return `https://lichess.org/editor/${String(fen || "").replace(/ /g, "_")}`;
}
