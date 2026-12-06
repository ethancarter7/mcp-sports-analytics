-- Existing databases have raw.bout_stats from the earlier migration.
-- Migration 003 now creates raw.bout_summary on new installations. Copy any
-- existing rows before removing the historical table, in one transaction.
DO $$
BEGIN
    IF to_regclass('raw.bout_stats') IS NOT NULL THEN
        INSERT INTO raw.bout_summary
        SELECT * FROM raw.bout_stats
        ON CONFLICT (fight_id) DO NOTHING;

        IF EXISTS (
            SELECT fight_id FROM raw.bout_stats
            EXCEPT
            SELECT fight_id FROM raw.bout_summary
        ) THEN
            RAISE EXCEPTION 'bout_summary migration left unmatched fight IDs';
        END IF;

        DROP TABLE raw.bout_stats;
    END IF;
END $$;
