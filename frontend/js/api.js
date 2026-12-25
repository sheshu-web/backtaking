const DEFAULT_LOCAL_API = "http://127.0.0.1:8000";

function resolveApiBase() {
  const params = new URLSearchParams(window.location.search);
  const override = params.get("api");
  if (override) {
    return override.replace(/\/+$/, "");
  }

  const { protocol, port, origin } = window.location;
  // Same-origin when served directly from FastAPI on port 8000
  if ((protocol === "http:" || protocol === "https:") && (port === "8000" || port === "")) {
    return origin;
  }
  return DEFAULT_LOCAL_API;
}

export const API_BASE = resolveApiBase();

async function parseErrorDetail(response) {
  try {
    const data = await response.json();
    if (data && typeof data.detail === "string") {
      return data.detail;
    }
    if (data && Array.isArray(data.detail)) {
      return data.detail.map((item) => item.msg || JSON.stringify(item)).join("; ");
    }
  } catch {
    // Non-JSON error body
  }
  return `Request failed with HTTP ${response.status}.`;
}

export async function checkHealth() {
  const response = await fetch(`${API_BASE}/api/health`, {
    method: "GET",
    headers: { Accept: "application/json" },
  });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
}

export async function analyzeApp({ inputType, value, signal }) {
  let response;
  try {
    response = await fetch(`${API_BASE}/api/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ input_type: inputType, value }),
      signal,
    });
  } catch (err) {
    if (err.name === "AbortError") {
      throw err;
    }
    const error = new Error(
      `Cannot reach the backend at ${API_BASE}. Make sure FastAPI/uvicorn is running on port 8000.`
    );
    error.code = "NETWORK";
    throw error;
  }

  if (!response.ok) {
    const detail = await parseErrorDetail(response);
    const error = new Error(detail);
    error.code = `HTTP ${response.status}`;
    error.status = response.status;
    throw error;
  }

  return response.json();
}

function parseFilenameFromHeader(disposition, fallback) {
  if (!disposition) return fallback;
  const match = disposition.match(/filename="?([^";]+)"?/i);
  return match && match[1] ? match[1] : fallback;
}

export function slugifyAppName(name) {
  return (
    String(name || "blueprint")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 64) || "deconstruct-blueprint"
  );
}

export async function exportBlueprintZip(blueprint) {
  const response = await fetch(`${API_BASE}/api/export-zip`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(blueprint),
  });

  if (!response.ok) {
    const detail = await parseErrorDetail(response);
    throw new Error(detail);
  }

  const blob = await response.blob();
  const fallbackName = `${slugifyAppName(blueprint.app_name)}-blueprint.zip`;
  const filename = parseFilenameFromHeader(
    response.headers.get("Content-Disposition"),
    fallbackName
  );

  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1500);

  return filename;
}
