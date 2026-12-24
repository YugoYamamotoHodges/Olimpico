/* Public-safe: is the father prompt still a draft (so it can wait for Father's Day)? */
import { createClient } from "@supabase/supabase-js";
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
const { data } = await sb.from("prompts").select("status,day").eq("id", "bank-player-father-intl").single();
console.log("father-intl:", data.status, data.day ? (data.day >= "2026-12-24" ? "scheduled ahead" : "already played") : "no day");
