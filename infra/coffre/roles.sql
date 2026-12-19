-- Exécuté une fois dans PostgreSQL par installer.py.
-- « api » : les seuls droits dont l'API a besoin. Elle ne peut ni supprimer, ni créer de table.
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'api') THEN
    CREATE ROLE api NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'vault_admin') THEN
    CREATE ROLE vault_admin LOGIN CREATEROLE;
  END IF;
END $$;

GRANT SELECT ON products TO api;
GRANT UPDATE (stock) ON products TO api;
GRANT SELECT, INSERT ON orders TO api;

-- « vault_admin » : crée les comptes temporaires, rien de plus. Vault change aussitôt ce mot de passe.
GRANT api TO vault_admin WITH ADMIN OPTION;
ALTER ROLE vault_admin PASSWORD :'mot_de_passe';
