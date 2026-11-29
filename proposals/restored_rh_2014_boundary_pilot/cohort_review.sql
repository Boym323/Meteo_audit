-- READ-ONLY 2014 RH cohort; target RH NULL, source pair non-NULL/equal,
-- eu_old RH retained, no recorded target RH event. All timestamps are UTC Unix seconds.
WITH cohort AS (
 SELECT o.dateTime, o.outHumidity rh, o.outTemp, o.rain,
        o.usUnits old_units, o.interval old_interval,
        w.outHumidity wh_rh, w.usUnits wh_units, w.interval wh_interval,
        e.outHumidity eu_old_rh, e.usUnits eu_old_units, e.interval eu_old_interval,
        r.outTemp target_temp, r.outHumidity target_rh,
        LAG(o.dateTime) OVER (ORDER BY o.dateTime) prev_time,
        LAG(o.outHumidity) OVER (ORDER BY o.dateTime) prev_rh
 FROM old_weewx.archive o
 JOIN weewx_WH1080.archive w ON w.dateTime=o.dateTime
 JOIN `pocasi-loucka.eu_old`.archive e ON e.dateTime=o.dateTime
 JOIN loucka_reconstruction.archive r ON r.dateTime=o.dateTime
 WHERE o.dateTime>=1388534400 AND o.dateTime<1420070400
   AND o.outHumidity IS NOT NULL AND w.outHumidity IS NOT NULL
   AND e.outHumidity IS NOT NULL AND r.outHumidity IS NULL
   AND o.outHumidity=w.outHumidity AND o.outHumidity=e.outHumidity
   AND NOT EXISTS (SELECT 1 FROM loucka_reconstruction.reconstruction_changes c
                   WHERE c.target_time=o.dateTime AND c.variable='outHumidity')
), marked AS (
 SELECT *, CASE WHEN dateTime=prev_time+300 AND rh=prev_rh THEN 0 ELSE 1 END run_break
 FROM cohort
), grouped AS (
 SELECT *, SUM(run_break) OVER (ORDER BY dateTime ROWS UNBOUNDED PRECEDING) run_id
 FROM marked
), runs AS (
 SELECT rh,run_id,COUNT(*) run_rows,MIN(dateTime) start_utc,MAX(dateTime) end_utc,
        MIN(outTemp) min_outTemp,MAX(outTemp) max_outTemp
 FROM grouped GROUP BY rh,run_id
)
SELECT rh,COUNT(*) candidate_rows,COUNT(DISTINCT run_id) runs,
       MAX(run_rows) longest_contiguous_300s_run,
       MAX((end_utc-start_utc)/3600.0) longest_run_hours,
       MIN(start_utc) first_candidate_utc,MAX(end_utc) last_candidate_utc
FROM runs GROUP BY rh ORDER BY candidate_rows DESC;
