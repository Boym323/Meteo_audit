-- READ-ONLY exact per-target archive-presence reproduction for the 29 reviewed 2020 candidates.
-- Run as a SELECT-only account. This query reports row presence, not correctness or independence.
START TRANSACTION READ ONLY;
WITH target AS (
SELECT 1582349400 AS dateTime
UNION ALL
SELECT 1582354200 AS dateTime
UNION ALL
SELECT 1582362300 AS dateTime
UNION ALL
SELECT 1582365300 AS dateTime
UNION ALL
SELECT 1582366200 AS dateTime
UNION ALL
SELECT 1582367100 AS dateTime
UNION ALL
SELECT 1582368000 AS dateTime
UNION ALL
SELECT 1582373700 AS dateTime
UNION ALL
SELECT 1582380000 AS dateTime
UNION ALL
SELECT 1582389600 AS dateTime
UNION ALL
SELECT 1582390200 AS dateTime
UNION ALL
SELECT 1582410000 AS dateTime
UNION ALL
SELECT 1582410900 AS dateTime
UNION ALL
SELECT 1583098800 AS dateTime
UNION ALL
SELECT 1583103900 AS dateTime
UNION ALL
SELECT 1583143200 AS dateTime
UNION ALL
SELECT 1583143800 AS dateTime
UNION ALL
SELECT 1589361600 AS dateTime
UNION ALL
SELECT 1589367600 AS dateTime
UNION ALL
SELECT 1589368200 AS dateTime
UNION ALL
SELECT 1589377500 AS dateTime
UNION ALL
SELECT 1589378400 AS dateTime
UNION ALL
SELECT 1592301000 AS dateTime
UNION ALL
SELECT 1593123000 AS dateTime
UNION ALL
SELECT 1593794100 AS dateTime
UNION ALL
SELECT 1593795600 AS dateTime
UNION ALL
SELECT 1593796200 AS dateTime
UNION ALL
SELECT 1594410000 AS dateTime
UNION ALL
SELECT 1596384600 AS dateTime
)
SELECT t.dateTime,
       (r.dateTime IS NOT NULL) AS reconstruction_row,
       (e.dateTime IS NOT NULL) AS pocasi_loucka_eu_row,
       (g.dateTime IS NOT NULL) AS pocasi_loucka_eu_GW1000_row,
       (z.dateTime IS NOT NULL) AS pocasi_loucka_eu_old_row,
       (o.dateTime IS NOT NULL) AS old_weewx_row,
       (w.dateTime IS NOT NULL) AS weewx_WH1080_row,
       o.usUnits AS old_usUnits, o.interval AS old_interval, o.outTemp AS old_outTemp,
       w.usUnits AS wh_usUnits, w.interval AS wh_interval, w.outTemp AS wh_outTemp
FROM target t
LEFT JOIN loucka_reconstruction.archive r ON r.dateTime=t.dateTime
LEFT JOIN `pocasi-loucka.eu`.archive e ON e.dateTime=t.dateTime
LEFT JOIN `pocasi-loucka.eu_GW1000`.archive g ON g.dateTime=t.dateTime
LEFT JOIN `pocasi-loucka.eu_old`.archive z ON z.dateTime=t.dateTime
LEFT JOIN old_weewx.archive o ON o.dateTime=t.dateTime
LEFT JOIN weewx_WH1080.archive w ON w.dateTime=t.dateTime
ORDER BY t.dateTime;
COMMIT;
