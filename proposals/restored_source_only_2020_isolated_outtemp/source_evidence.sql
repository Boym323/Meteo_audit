-- READ-ONLY source-first screen for the 35 exact-grid 2020 temperature context rows.
-- Return only old/WH1080 source rows with no exact row in reconstruction, immediate
-- reconstructed temperature boundaries, and exact-time LuhaMet observation.
SELECT a0.dateTime, a0.usUnits, a0.interval,
       a0.outTemp AS old_temp, a1.outTemp AS wh_temp,
       a0.outHumidity AS old_rh, a1.outHumidity AS wh_rh,
       op.outTemp AS source_prev_temp, onx.outTemp AS source_next_temp,
       p.outTemp AS target_prev_temp, n.outTemp AS target_next_temp,
       o.temperature_c AS luhamet_temp, o.relative_humidity_pct AS luhamet_rh,
       (e.dateTime IS NOT NULL) AS eu_row,
       (g.dateTime IS NOT NULL) AS gw1000_row,
       (z.dateTime IS NOT NULL) AS eu_old_row
FROM old_weewx.archive a0
JOIN weewx_WH1080.archive a1 ON a1.dateTime=a0.dateTime
LEFT JOIN loucka_reconstruction.archive x ON x.dateTime=a0.dateTime
JOIN loucka_reconstruction.archive p ON p.dateTime=a0.dateTime-300 AND p.outTemp IS NOT NULL
JOIN loucka_reconstruction.archive n ON n.dateTime=a0.dateTime+300 AND n.outTemp IS NOT NULL
JOIN loucka_reconstruction.reference_observations o
  ON o.station_id='luhamet_sehradice' AND o.observed_at_utc=a0.dateTime
LEFT JOIN old_weewx.archive op ON op.dateTime=a0.dateTime-300
LEFT JOIN old_weewx.archive onx ON onx.dateTime=a0.dateTime+300
LEFT JOIN `pocasi-loucka.eu`.archive e ON e.dateTime=a0.dateTime
LEFT JOIN `pocasi-loucka.eu_GW1000`.archive g ON g.dateTime=a0.dateTime
LEFT JOIN `pocasi-loucka.eu_old`.archive z ON z.dateTime=a0.dateTime
WHERE a0.dateTime>=1577836800 AND a0.dateTime<1609459200
  AND x.dateTime IS NULL AND MOD(a0.dateTime,300)=0 AND a0.outTemp=a1.outTemp
ORDER BY a0.dateTime;
