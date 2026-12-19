-- Les chiffres affichés par Grafana, calculés à partir de la base de DefectDojo.
-- Grafana lit seulement ce schéma : il ne voit ni les comptes ni les mots de passe.
\set ON_ERROR_STOP on
SET client_min_messages = warning;
BEGIN;
SELECT 'CREATE ROLE grafana LOGIN' WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'grafana') \gexec
ALTER ROLE grafana PASSWORD :'mot_de_passe';
ALTER ROLE grafana SET default_transaction_read_only = on;
ALTER ROLE grafana SET statement_timeout = '15s';

CREATE SCHEMA IF NOT EXISTS mesures;

CREATE TABLE IF NOT EXISTS mesures.executions (
    id bigint PRIMARY KEY,
    numero integer NOT NULL,
    debut timestamptz NOT NULL,
    fin timestamptz NOT NULL,
    resultat text NOT NULL,
    branche text NOT NULL
);

DROP VIEW IF EXISTS mesures.failles;
-- Trouvée : première exécution qui la signale. Corrigée : exécution où elle a disparu.
CREATE VIEW mesures.failles AS
WITH etapes AS (
    SELECT a.finding_id,
           min(e.debut) FILTER (WHERE a.action = 'N') AS trouvee,
           max(e.debut) FILTER (WHERE a.action = 'C') AS corrigee
    FROM dojo_test_import_finding_action a
    JOIN dojo_test_import i ON i.id = a.test_import_id
    JOIN mesures.executions e ON e.id::text = i.build_id
    GROUP BY a.finding_id
)
SELECT f.id,
       t.title AS outil,
       f.title AS titre,
       f.severity AS severite,
       f.active AS ouverte,
       f.is_mitigated AND NOT f.false_p AS corrigee,
       f.false_p AS faux_positif,
       s.trouvee AS trouvee_le,
       CASE WHEN f.is_mitigated THEN s.corrigee END AS corrigee_le,
       CASE WHEN f.is_mitigated
            THEN extract(epoch FROM s.corrigee - s.trouvee)::float8 END AS secondes
FROM dojo_finding f
JOIN dojo_test t ON t.id = f.test_id
LEFT JOIN etapes s ON s.finding_id = f.id;

GRANT USAGE ON SCHEMA mesures TO grafana;
GRANT SELECT ON ALL TABLES IN SCHEMA mesures TO grafana;
COMMIT;
