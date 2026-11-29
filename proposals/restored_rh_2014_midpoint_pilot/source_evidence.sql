-- Frozen-evidence reproducibility query. Run in Weather MCP with SELECT-only access.
-- Exact target + immediate endpoints across all six known archives; no DB mutation.
WITH t AS (
 SELECT 1401550500 AS ts UNION ALL SELECT 1401550800 UNION ALL SELECT 1401551100
)
SELECT t.ts,
 r.dateTime reconstruction_row,r.usUnits reconstruction_units,r.interval reconstruction_interval,r.outTemp reconstruction_T,r.outHumidity reconstruction_RH,r.rain reconstruction_rain,r.rainRate reconstruction_rainRate,r.windSpeed reconstruction_windSpeed,
 e.dateTime eu_row,e.usUnits eu_units,e.interval eu_interval,e.outTemp eu_T,e.outHumidity eu_RH,e.rain eu_rain,e.rainRate eu_rainRate,e.windSpeed eu_windSpeed,
 g.dateTime gw_row,g.usUnits gw_units,g.interval gw_interval,g.outTemp gw_T,g.outHumidity gw_RH,g.rain gw_rain,g.rainRate gw_rainRate,g.windSpeed gw_windSpeed,
 eo.dateTime euold_row,eo.usUnits euold_units,eo.interval euold_interval,eo.outTemp euold_T,eo.outHumidity euold_RH,eo.rain euold_rain,eo.rainRate euold_rainRate,eo.windSpeed euold_windSpeed,
 o.dateTime old_row,o.usUnits old_units,o.interval old_interval,o.outTemp old_T,o.outHumidity old_RH,o.rain old_rain,o.rainRate old_rainRate,o.windSpeed old_windSpeed,
 w.dateTime wh_row,w.usUnits wh_units,w.interval wh_interval,w.outTemp wh_T,w.outHumidity wh_RH,w.rain wh_rain,w.rainRate wh_rainRate,w.windSpeed wh_windSpeed
FROM t
LEFT JOIN loucka_reconstruction.archive r ON r.dateTime=t.ts
LEFT JOIN `pocasi-loucka.eu`.archive e ON e.dateTime=t.ts
LEFT JOIN `pocasi-loucka.eu_GW1000`.archive g ON g.dateTime=t.ts
LEFT JOIN `pocasi-loucka.eu_old`.archive eo ON eo.dateTime=t.ts
LEFT JOIN old_weewx.archive o ON o.dateTime=t.ts
LEFT JOIN weewx_WH1080.archive w ON w.dateTime=t.ts
ORDER BY t.ts;

-- All relevant input-variable change events at these exact source/context timestamps.
SELECT c.target_time,c.variable,c.state,COUNT(*) event_count
FROM loucka_reconstruction.reconstruction_changes c
WHERE c.target_time IN (1401550500,1401550800,1401551100)
  AND c.variable IN ('outTemp','outHumidity','rain','rainRate','windSpeed')
GROUP BY c.target_time,c.variable,c.state
ORDER BY c.target_time,c.variable,c.state;

-- Regional RH availability check (zero rows means no exact-time observation).
SELECT r.observed_at_utc,r.relative_humidity_pct,r.temperature_c,r.quality_status,r.source_resolution
FROM loucka_reconstruction.reference_observations r
WHERE r.station_id='luhamet_sehradice'
  AND r.observed_at_utc=1401550800;


-- Bounded alternatives with all-six exact RH endpoints; all four remain REVIEW_REQUIRED.
SELECT o.dateTime AS target_time,o.outHumidity AS source_rh,o.outTemp AS source_temp,
 rp.outHumidity AS recon_left,ep.outHumidity AS eu_left,gp.outHumidity AS gw_left,eop.outHumidity AS euold_left,op.outHumidity AS old_left,wp.outHumidity AS wh_left,
 rn.outHumidity AS recon_right,en.outHumidity AS eu_right,gn.outHumidity AS gw_right,eon.outHumidity AS euold_right,onr.outHumidity AS old_right,wn.outHumidity AS wh_right,
 rp.outTemp AS temp_left,rn.outTemp AS temp_right,r.outTemp AS target_temp
FROM old_weewx.archive o
JOIN weewx_WH1080.archive w ON w.dateTime=o.dateTime AND w.outHumidity=o.outHumidity
JOIN `pocasi-loucka.eu_old`.archive eo ON eo.dateTime=o.dateTime AND eo.outHumidity=o.outHumidity
JOIN loucka_reconstruction.archive r ON r.dateTime=o.dateTime AND r.outHumidity IS NULL
LEFT JOIN loucka_reconstruction.archive rp ON rp.dateTime=o.dateTime-300
LEFT JOIN `pocasi-loucka.eu`.archive ep ON ep.dateTime=o.dateTime-300
LEFT JOIN `pocasi-loucka.eu_GW1000`.archive gp ON gp.dateTime=o.dateTime-300
LEFT JOIN `pocasi-loucka.eu_old`.archive eop ON eop.dateTime=o.dateTime-300
LEFT JOIN old_weewx.archive op ON op.dateTime=o.dateTime-300
LEFT JOIN weewx_WH1080.archive wp ON wp.dateTime=o.dateTime-300
LEFT JOIN loucka_reconstruction.archive rn ON rn.dateTime=o.dateTime+300
LEFT JOIN `pocasi-loucka.eu`.archive en ON en.dateTime=o.dateTime+300
LEFT JOIN `pocasi-loucka.eu_GW1000`.archive gn ON gn.dateTime=o.dateTime+300
LEFT JOIN `pocasi-loucka.eu_old`.archive eon ON eon.dateTime=o.dateTime+300
LEFT JOIN old_weewx.archive onr ON onr.dateTime=o.dateTime+300
LEFT JOIN weewx_WH1080.archive wn ON wn.dateTime=o.dateTime+300
WHERE o.dateTime IN (1401534900,1401535800,1401545400,1401551400)
ORDER BY o.dateTime;
