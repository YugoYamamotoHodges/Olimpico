/* dry run of the maint tidy (reads the schedule, saves nothing) */
import { createClient } from "@supabase/supabase-js";
import { maint } from "../maint.mjs";
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
await maint(sb, { DRY: true, say: s => console.log(s) });
