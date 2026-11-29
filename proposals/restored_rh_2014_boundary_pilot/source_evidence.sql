-- Exact read-only evidence for the one 2014 RH boundary pilot.
-- Execute only with the Weather MCP SELECT-only interface in loucka_reconstruction context.
SELECT t.ts, r.usUnits reconstruction_units, r.interval reconstruction_interval, r.outTemp reconstruction_T, r.outHumidity reconstruction_RH, e.dateTime eu_row, e.outTemp eu_T, e.outHumidity eu_RH, g.dateTime gw_row, g.outTemp gw_T, g.outHumidity gw_RH, eo.dateTime eu_old_row, eo.usUnits eu_old_units, eo.interval eu_old_interval, eo.outTemp eu_old_T, eo.outHumidity eu_old_RH, o.usUnits old_units, o.interval old_interval, o.outTemp old_T, o.outHumidity old_RH, w.usUnits wh_units, w.interval wh_interval, w.outTemp wh_T, w.outHumidity wh_RH, (SELECT COUNT(*) FROM loucka_reconstruction.reconstruction_changes c WHERE c.target_time=1401297300 AND c.variable='outHumidity') rh_events
FROM (SELECT 1401297300 ts) t
LEFT JOIN loucka_reconstruction.archive r ON r.dateTime=t.ts
LEFT JOIN `pocasi-loucka.eu`.archive e ON e.dateTime=t.ts
LEFT JOIN `pocasi-loucka.eu_GW1000`.archive g ON g.dateTime=t.ts
LEFT JOIN `pocasi-loucka.eu_old`.archive eo ON eo.dateTime=t.ts
LEFT JOIN old_weewx.archive o ON o.dateTime=t.ts
LEFT JOIN weewx_WH1080.archive w ON w.dateTime=t.ts;

SELECT t.ts, r.outHumidity reconstruction_RH, e.outHumidity eu_RH, g.outHumidity gw_RH, eo.outHumidity eu_old_RH, o.outHumidity old_RH, w.outHumidity wh_RH, r.outTemp reconstruction_T, e.outTemp eu_T, g.outTemp gw_T, eo.outTemp eu_old_T, o.outTemp old_T, w.outTemp wh_T
FROM (SELECT 1401297000 ts UNION ALL SELECT 1401297300 UNION ALL SELECT 1401297600) t
LEFT JOIN loucka_reconstruction.archive r ON r.dateTime=t.ts
LEFT JOIN `pocasi-loucka.eu`.archive e ON e.dateTime=t.ts
LEFT JOIN `pocasi-loucka.eu_GW1000`.archive g ON g.dateTime=t.ts
LEFT JOIN `pocasi-loucka.eu_old`.archive eo ON eo.dateTime=t.ts
LEFT JOIN old_weewx.archive o ON o.dateTime=t.ts
LEFT JOIN weewx_WH1080.archive w ON w.dateTime=t.ts
ORDER BY t.ts;
