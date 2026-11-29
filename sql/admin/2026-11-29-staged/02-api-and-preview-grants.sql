-- Stage 2: web API and RH preview read-only grants. DBA fills host and provisions secrets privately.
-- No application user receives GRANT OPTION.
CREATE USER 'loucka_api_ro'@'<api-source-host>' IDENTIFIED BY '<PLACEHOLDER>';
CREATE USER 'loucka_rh_preview_ro'@'<rh-preview-source-host>' IDENTIFIED BY '<PLACEHOLDER>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive` TO 'loucka_rh_preview_ro'@'<rh-preview-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_ET` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_ET24` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_UV` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_altimeter` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_appTemp` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_barometer` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_cloudbase` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_dayET` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_dewpoint` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_extraHumid1` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_extraHumid2` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_extraTemp1` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_extraTemp2` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_heatindex` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_humidex` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_inDewpoint` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_inHumidity` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_inTemp` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_lightning_distance` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_lightning_disturber_count` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_lightning_noise_count` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_lightning_strike_count` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_luminosity` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_maxSolarRad` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_outEquiTemp` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_outHumidity` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_outTemp` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_pm25_1` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_pressure` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_radiation` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_rain` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_rainRate` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_soilTemp1` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_soilTemp2` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_soilTemp3` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_soilTemp4` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_soilTemp5` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_soilTemp6` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_wbgt` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_wind` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_windDir` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_windGust` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_windGustDir` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_windchill` TO 'loucka_api_ro'@'<api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_windrun` TO 'loucka_api_ro'@'<api-source-host>';
-- These are the 45 archive_day_* tables required by API routes. RH preview reads archive only.
-- Pressure preview is file-backed and requires no MariaDB identity.
-- Retain the legacy identity until API and RH sidecar separately pass cutover checks.
