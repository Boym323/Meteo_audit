-- READ-ONLY row-level disposition input for the full 2020 exact source-only cohort.
SELECT a0.dateTime,a0.usUnits,a0.interval,a1.usUnits AS wh_units,a1.interval AS wh_interval,
       MOD(a0.dateTime,300) AS remainder_seconds,
       (r.dateTime IS NOT NULL) AS projected_target_present,
       a0.outTemp AS old_temp,a1.outTemp AS wh_temp,
       a0.outHumidity AS old_rh,a1.outHumidity AS wh_rh,
       p.outTemp AS target_prev_temp,n.outTemp AS target_next_temp,
       o.temperature_c AS luhamet_temp,
       op.outTemp AS source_prev_temp,onx.outTemp AS source_next_temp
FROM old_weewx.archive a0 JOIN weewx_WH1080.archive a1 ON a1.dateTime=a0.dateTime
LEFT JOIN loucka_reconstruction.archive x ON x.dateTime=a0.dateTime
LEFT JOIN loucka_reconstruction.archive r ON r.dateTime=(a0.dateTime-MOD(a0.dateTime,300)+CASE WHEN MOD(a0.dateTime,300)<=150 THEN 0 ELSE 300 END)
LEFT JOIN loucka_reconstruction.archive p ON p.dateTime=a0.dateTime-300
LEFT JOIN loucka_reconstruction.archive n ON n.dateTime=a0.dateTime+300
LEFT JOIN old_weewx.archive op ON op.dateTime=a0.dateTime-300
LEFT JOIN old_weewx.archive onx ON onx.dateTime=a0.dateTime+300
LEFT JOIN loucka_reconstruction.reference_observations o ON o.station_id='luhamet_sehradice' AND o.observed_at_utc=a0.dateTime
WHERE a0.dateTime>=1577836800 AND a0.dateTime<1609459200 AND x.dateTime IS NULL ORDER BY a0.dateTime;
