let snapshot: Promise<Record<string, unknown>> | null = null;

function load() {
  snapshot ??= fetch("/demo/snapshot.json").then((r) => r.json());
  return snapshot;
}

export async function demoResolve<T>(path: string): Promise<T> {
  const data = await load();
  const clean = path.split("?")[0];
  if (path in data) return data[path] as T;
  const status = new URLSearchParams(path.split("?")[1] ?? "").get("status");
  if (clean === "/drafts" && status) {
    const all = (data["/drafts"] as { status: string }[]) ?? [];
    return all.filter((d) => status.split(",").includes(d.status)) as T;
  }
  if (clean in data) return data[clean] as T;
  throw new Error(`Not available in the demo: ${clean}`);
}
