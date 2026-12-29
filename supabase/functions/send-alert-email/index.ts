// Sends one alert email through Resend.
// Only our own server can call it, using the Supabase secret key.
// The recipient is fixed in a secret, so nobody can use this to email other people.

const DEFAULT_DAILY_LIMIT = 20;
const DEFAULT_FROM = "alert-helper <onboarding@resend.dev>"; // Resend's test sender

function refuse(status: number, code: string) {
  return Response.json({ code }, { status });
}

function secretKeys(): Record<string, string> {
  return JSON.parse(Deno.env.get("SUPABASE_SECRET_KEYS") ?? "{}");
}

async function withinDailyLimit() {
  const limit = Number(Deno.env.get("DAILY_EMAIL_LIMIT")) || DEFAULT_DAILY_LIMIT;
  const response = await fetch(`${Deno.env.get("SUPABASE_URL")}/rest/v1/rpc/count_email`, {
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
    return refuse(401, "wrong_supabase_key");
  }
  const resendKey = Deno.env.get("RESEND_API_KEY")?.trim();
  const to = Deno.env.get("ALERT_EMAIL_TO")?.trim();
  if (!resendKey || !to) return refuse(503, "not_set_up");

  try {
    const { subject, html } = await request.json();
    if (typeof subject !== "string" || typeof html !== "string") return refuse(400, "bad_request");
    if (!(await withinDailyLimit())) return refuse(429, "daily_limit");

    const answer = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: { Authorization: `Bearer ${resendKey}`, "Content-Type": "application/json" },
      body: JSON.stringify({
        from: Deno.env.get("ALERT_EMAIL_FROM")?.trim() || DEFAULT_FROM,
        to: [to],
        subject,
        html,
      }),
    });
    if (answer.ok) return Response.json({ code: "sent" });
    const problem = await answer.json().catch(() => ({}));
    console.error(`Resend refused the email: ${answer.status} ${problem.name ?? ""}`);
    return refuse(502, answer.status === 401 ? "wrong_resend_key" : "resend_refused");
  } catch (error) {
    console.error(error instanceof Error ? error.message : "Unknown error");
    return refuse(502, "failed");
  }
});
