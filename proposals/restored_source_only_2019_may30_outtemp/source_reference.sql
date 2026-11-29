-- READ-ONLY exact-time and neighbor context for the temperature proposal and RH exclusion.
SELECT observed_at_utc, temperature_c, relative_humidity_pct, rain_interval_mm,
       wind_speed_ms, wind_gust_ms, source_resolution, quality_status
FROM loucka_reconstruction.reference_observations
WHERE station_id='luhamet_sehradice'
  AND observed_at_utc BETWEEN 1559239200 AND 1559240400
ORDER BY observed_at_utc;
