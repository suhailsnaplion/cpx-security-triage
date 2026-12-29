// Holds the OpenAI key and passes requests on to OpenAI.
// Only our own server can call it, using the Supabase secret key.
// The OpenAI key never leaves Supabase.

const DEFAULT_DAILY_LIMIT = 1000; // AI calls per day. One alert uses 1 to 3 calls.

function refuse(status: number, code: string, message: string) {
  return Response.json(
    { error: { code, message } },
    { status, headers: { "x-should-retry": "false" } },
  );
}

function secretKeys(): Record<string, string> {
  return JSON.parse(Deno.env.get("SUPABASE_SECRET_KEYS") ?? "{}");
}

async function withinDailyLimit() {
  const limit = Number(Deno.env.get("DAILY_CALL_LIMIT")) || DEFAULT_DAILY_LIMIT;
  const response = await fetch(`${Deno.env.get("SUPABASE_URL")}/rest/v1/rpc/count_ai_call`, {
    method: "POST",
    headers: { apikey: secretKeys()["default"], "Content-Type": "application/json" },
    body: JSON.stringify({ daily_limit: limit }),
  });
  if (!response.ok) throw new Error(`Could not check the daily limit (${response.status})`);
  return (await response.json()) === true;
}

Deno.serve(async (request) => {
  const caller = request.headers.get("apikey");
  if (!caller || !Object.values(secretKeys()).includes(caller)) {
    return refuse(401, "wrong_supabase_key", "This function needs the Supabase secret key.");
  }

  const openaiKey = Deno.env.get("OPENAI_API_KEY");
  if (!openaiKey) return refuse(503, "no_openai_key", "OPENAI_API_KEY is not set in Supabase.");

  // Only two things are allowed: asking a model, and checking that a model exists (free).
  const path = new URL(request.url).pathname.replace(/^.*\/openai\//, "/");
  const asking = request.method === "POST" && path === "/responses";
  const checking = request.method === "GET" && /^\/models\/[\w.-]+$/.test(path);
  if (!asking && !checking) return refuse(404, "not_allowed", "Not allowed.");

  try {
    if (asking && !(await withinDailyLimit())) {
      return refuse(429, "daily_limit", "The daily limit is used up.");
    }
    const answer = await fetch(`https://api.openai.com/v1${path}`, {
      method: request.method,
      headers: { Authorization: `Bearer ${openaiKey.trim()}`, "Content-Type": "application/json" },
      body: asking ? await request.text() : undefined,
    });
    return new Response(answer.body, {
      status: answer.status,
      headers: { "Content-Type": answer.headers.get("Content-Type") ?? "application/json" },
    });
  } catch (error) {
    console.error(error instanceof Error ? error.message : "Unknown error");
    return refuse(502, "relay_failed", "Could not complete the request.");
  }
});
