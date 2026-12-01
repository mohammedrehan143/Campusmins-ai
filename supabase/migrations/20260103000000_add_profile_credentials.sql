-- Add persistent password hash column to campusmind.profiles for database-backed credential verification
ALTER TABLE campusmind.profiles
ADD COLUMN IF NOT EXISTS hashed_password TEXT;
