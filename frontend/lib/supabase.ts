import { createClient } from '@supabase/supabase-js';

const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL || 'https://ikgsahbuhaucueffphxs.supabase.co';
const supabaseAnonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY || 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImlrZ3NhaGJ1aGF1Y3VlZmZwaHhzIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTI2NDM3OTcsImV4cCI6MjEwODIxOTc5N30.b0zsdmhPRIcU2ILFEUGBSW3jOQIIrRwKlkH_j5rC6Ks';

export const supabase = createClient(supabaseUrl, supabaseAnonKey, {
  auth: {
    persistSession: true,
    autoRefreshToken: true,
  },
});
